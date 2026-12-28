"""V4 data, storage and comparative analysis contracts."""
import gzip
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from oakley import comparison, jobs, studio, tasks
from oakley.bulk import Options, Study
from oakley.pipeline import Pipeline


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = self.home = Path(temp.name).resolve()
        scope = patch.multiple(jobs, HOME=home, RUNS=home/"runs")
        scope.start()
        self.addCleanup(scope.stop)
        jobs.init()
        self.csv = home/"samples.csv"
        self.csv.write_text("sample_id,group,replicate\ns1,A,1\ns2,B,1\n")

    def test_preview_bounded_and_validated(self):
        path = self.home/"ref.fa.gz"
        path.write_bytes(gzip.compress(b">chr1\n" + b"A"*200000))
        result = studio.preview(studio.Preview(path=str(path)))
        self.assertTrue(result["clipped"])
        self.assertLessEqual(len(result["text"]), 16384)
        self.assertEqual(result["kind"], "fasta")
        path.write_bytes(gzip.compress(b"not a FASTA"))
        with self.assertRaises(ValueError):
            studio.preview(studio.Preview(path=str(path)))

    def test_edit_preserves_source_and_resolves_reads(self):
        original = self.csv.read_bytes()
        rows = studio.preview(studio.Preview(path=str(self.csv), sheet=True))["rows"]
        rows[0].append("fastq_r1")
        for r in rows[1:]:
            r.append("reads/"+r[0]+".fq")
        request = studio.Sheet(origin=str(self.csv), rows=rows, source="fastq")
        saved = Path(studio.save_sheet(request)["path"])
        self.assertEqual(self.csv.read_bytes(), original)
        self.assertIn(str(self.home/"reads/s1.fq"), saved.read_text())
        self.assertNotEqual(saved, Path(studio.save_sheet(request)["path"]))

    def test_reject_duplicate_and_irregular_rows(self):
        for row in [["x","A","2"], ["y","A","1"], ["y"]]:
            request = studio.Sheet(source="matrix", rows=[
                ["sample_id","group","replicate"], ["x","A","1"], row])
            with self.assertRaises(ValueError):
                studio.save_sheet(request)
        self.assertFalse(list(self.home.glob("sheets/*.csv")))

    def test_validated_portable_pipeline(self):
        matrix = self.home/"counts.tsv"
        matrix.write_text("gene_id\ts1\ts2\ng1\t1\t2\n")
        study = Study(name="private", project="project", source="matrix", organism="demo",
                      matrix=str(matrix), samples_csv=str(self.csv), raw_counts=True, provenance="demo")
        key = jobs.create(study)
        options = Options(mode="explore", pipeline=Pipeline(source="matrix", steps=["data","explore","report"]))
        data = studio.model(key, options)
        self.assertNotIn("private", json.dumps(data))
        self.assertNotIn(str(self.home), json.dumps(data))
        self.assertEqual(Options.model_validate(data["options"]), options)
        self.assertGreater(studio.space(key,options)["estimate"], matrix.stat().st_size)
        options.pipeline.source = "bam"
        with self.assertRaises(ValueError):
            studio.model(key, options)

    def run_folder(self, key, status="completed"):
        with jobs.db() as conn:
            conn.execute("INSERT INTO jobs(id,status,options) VALUES(?,?,?)",(key,status,"{}"))
        path = jobs.RUNS/key/"results"
        (path/"work").mkdir(parents=True)
        return path

    def test_cache_guards(self):
        key = "a"*32
        root = self.run_folder(key)
        cache = root/"work"
        (cache/"large").write_bytes(b"synthetic")
        (cache/"link").symlink_to(self.csv)
        (root/"result").symlink_to(cache/"large")
        self.assertEqual(studio.storage()["rows"][0]["size"],9)
        with self.assertRaises(ValueError):
            studio.clean(key,{"remove_work":key})
        (root/"result").unlink()
        with self.assertRaises(ValueError):
            studio.clean(key,{})
        studio.clean(key,{"remove_work":key})
        self.assertFalse(cache.exists())
        self.assertTrue(self.csv.exists())

    def test_cache_rejects_redirect_and_active_runs(self):
        key = "f"*32
        root = self.run_folder(key)
        self.run_folder("b"*32, "queued")
        with self.assertRaises(ValueError):
            studio.clean(key,{"remove_work":key})
        (root/"work").rmdir()
        (root/"work").symlink_to(self.home)
        with self.assertRaises(ValueError):
            studio.work_path(key)
        with self.assertRaises(ValueError):
            studio.work_path("../escape")

    def data(self, letter, rows, case="A", organism="demo"):
        key = letter*32
        root = self.run_folder(key)
        (root/"analysis").mkdir()
        (root/"analysis/DEG-1.tsv").write_text("gene_id\tlog2FoldChange\tpadj\n"+rows)
        (root/"design.json").write_text(json.dumps(dict(batch=False, contrasts=[dict(case=case,control="B")],
            samples=[dict(sample_id="s1",group="A"),dict(sample_id="s2",group="B")])))
        (root.parent/"job.json").write_text(json.dumps(dict(
            study=dict(organism=organism, name="demo", source="matrix", provenance="test"),
            options=dict(mode="de", alpha=.05))))
        return comparison.Selection(id=key,contrast=1)

    def test_comparison_missing_values_and_inversion(self):
        a = self.data("a","g1\t2\t0.001\ng2\t-2\t0.01\ng3\t1\tNA\ng4\t0.1\t0.001\n")
        b = self.data("b","g1\t-2\t0.01\ng2\t-3\t0.8\ng3\t1\t0.01\ng4\t0.2\t0.001\n")
        data = comparison.compare(comparison.Comparison(runs=[a,b],effect=1))
        self.assertEqual(data["tested"],3)
        self.assertEqual(data["patterns"],{"11":1,"10":1})
        self.assertEqual(data["opposite"],1)
        self.assertEqual(data["shared"],1)

    def test_pathway_comparison_uses_common_terms_and_same_collection(self):
        runs = [self.data(letter, "g1\t1\t.01\n") for letter in "ab"]
        query = comparison.Comparison(runs=runs)
        for run, p in zip(runs, [".001", ".05"]):
            root = jobs.RUNS/run.id/"results"
            (root/"sets.gmt").write_text("one\t.\tg1\ntwo\t.\tg1\n")
            (root/"analysis/gsea-1.tsv").write_text(
                "pathway\tpadj\tNES\tES\tsize\n" + f"one\t{p}\t2\t1\t1\ntwo\tNA\t1\t1\t1\n")
        result = comparison.compare(query)["pathways"][0]
        self.assertEqual((result["tested"], result["selected"], result["shared"]), (1, 1, 0))
        self.assertEqual(result["rows"][0]["values"], [[2, .001], [2, .05]])
        (root/"sets.gmt").write_text("one\t.\tg9\n")
        self.assertFalse(comparison.compare(query)["pathways"])
        (root/"sets.gmt").unlink()
        self.assertEqual(comparison.compare(query)["shared"], 1)

    def test_comparison_rejects_incompatible_results(self):
        a = self.data("a","g1\t2\t0.001\n")
        for b in [a, self.data("b","g1\t1\t.01\n",case="C"),
                  self.data("c","g1\t1\t.01\n",organism="other"),
                  self.data("d","g2\t1\t.01\n"), self.data("e","g1\t2\t.1\ng1\t2\t.1\n")]:
            with self.assertRaises(ValueError):
                comparison.compare(comparison.Comparison(runs=[a,b]))

    def test_pairs_use_all_comparable_genes_and_midrank_ties(self):
        a = self.data("a", "x\t1\t.01\ny\t1\t.03\nz\t3\t.9\nq\t4\tNA\n")
        b = self.data("b", "y\t-2\t.01\nz\t-3\t.9\nx\t-1\t.05\nq\t2\t.01\n")
        req = comparison.Comparison(runs=[a, b])
        pair = comparison.compare(req)["pairs"][0]
        self.assertAlmostEqual(pair["rho"], -(3 ** .5)/2)
        self.assertEqual((pair["union"], pair["shared"], pair["opposite"]), (2, 1, 1))
        self.assertEqual(pair["jaccard"], .5)
        req.effect = 5
        empty = comparison.compare(req)["pairs"][0]
        self.assertIsNone(empty["jaccard"])
        self.assertEqual(empty["rho"], pair["rho"])

    def test_four_series_and_pair_specific_directions(self):
        runs = [self.data(letter, f"x\t{x}\t.01\ny\t0\t.01\nz\t1\t{p}\n")
                for letter, x, p in zip("abcd", (3, 5, -3, 1), (.8, .8, .001, .8))]
        data = comparison.compare(comparison.Comparison(runs=runs))
        self.assertEqual(data["patterns"], {"1111": 2, "0010": 1})
        self.assertEqual(len(data["pairs"]), 6)
        ab, ac = data["pairs"][:2]
        self.assertEqual((ab["union"], ab["opposite"], ab["same"]), (2, 0, 1))
        self.assertEqual((ac["union"], ac["opposite"], ac["same"]), (3, 1, 0))
        self.assertEqual(data["opposite"], 1)

    def test_undefined_rank_correlations(self):
        a = self.data("a", "x\t1\t.01\ny\t1\t.01\nz\t1\t.01\n")
        b = self.data("b", "x\t2\t.01\ny\t1\t.01\nz\t0\t.01\n")
        c = self.data("c", "x\t1\t.01\ny\t2\t.01\n")
        for runs in ([a, b], [b, c]):
            pair = comparison.compare(comparison.Comparison(runs=runs))["pairs"][0]
            self.assertIsNone(pair["rho"])
            self.assertEqual(pair["jaccard"], 1)

    def test_expression_sample_order_and_task(self):
        a = self.data("a","g1\t2\t0.001\n")
        (jobs.RUNS/a.id/"results/analysis/normalized.tsv").write_text("gene_id\ts2\ts1\ng1\t2\t5\n")
        key = studio.lookup(studio.Expression(id=a.id,gene="g1"))["id"]
        for _ in range(100):
            res = tasks.poll(key)
            if res["done"]:
                break
            time.sleep(.01)
        self.assertTrue(res["done"])
        self.assertEqual(res["data"][0],dict(id="s2",group="B",batch=None,value=2))

    def test_fifo_skips_dead_workers(self):
        for key in ["a"*32,"b"*32,"c"*32]:
            self.run_folder(key, "queued")
        with jobs.db() as c:
            c.execute("UPDATE jobs SET created=1 WHERE id=?", ("a"*32,))
            c.execute("UPDATE jobs SET created=? WHERE id!=?",(time.time(),"a"*32))
        self.assertFalse(jobs.next_in_queue("c"*32))
        self.assertEqual(jobs.status("a"*32), "failed")
        self.assertTrue(jobs.next_in_queue("b"*32))

    def test_host_metrics_are_optional(self):
        from oakley import progress
        with patch.object(progress, "resources", return_value={"cpu":5,"ram":70,"free":800}):
            jobs.record_host(self.home)
        self.assertEqual(progress.host_history(self.home)[0][1:],(5,70,800))
        (self.home/"host.tsv").write_text("header\nnot a record\n")
        self.assertEqual(progress.host_history(self.home),[])


    def test_restore_copies_sheet_without_starting_or_overwriting(self):
        matrix = self.home/"counts.tsv"
        matrix.write_text("gene_id\ts1\ts2\ng1\t1\t2\n")
        study = Study(name="initial", project="project", source="matrix", organism="demo",
                      matrix=str(matrix), samples_csv=str(self.csv), raw_counts=True, provenance="demo")
        key = jobs.create(study)
        document = studio.export_study(key)
        restored = studio.restore_copy(document)
        self.assertNotEqual(restored.samples_csv, study.samples_csv)
        self.assertEqual(Path(restored.samples_csv).read_text(), self.csv.read_text())
        self.assertEqual(len(jobs.listing()["studies"]),1)
        self.assertEqual(jobs.listing()["jobs"],[])
        self.csv.write_text("changed")
        with self.assertRaises(ValueError):
            studio.export_study(key)
