import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from oakley import bulk, jobs, plans, report, resources, server
from oakley.bulk import Options, Study


class PlanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        paths = patch.multiple(jobs, HOME=home, RUNS=home / "runs")
        paths.start()
        self.addCleanup(paths.stop)
        jobs.init()
        self.csv = home / "samples.csv"
        self.csv.write_text("sample_id,group,replicate,cov_age\na,A,1,20\nb,A,2,21\nc,B,1,22\nd,B,2,23\n")
        matrix = home / "matrix.tsv"
        matrix.write_text("gene_id\td\tc\tb\ta\ng1\t1\t2\t3\t4\n")
        self.study = Study(project="Test", name="Plan", organism="Fictif", source="matrix",
                           samples_csv=str(self.csv), matrix=str(matrix), raw_counts=True,
                           provenance="Simulation", contrasts=[dict(case="B", control="A")])
        self.signature = server.inspect(self.study)["plan_signature"]

    def test_matrix_drift_and_staging(self):
        path = Path(self.study.matrix)
        key = jobs.create(self.study, self.signature)
        _, revision, _ = jobs.check_run(key, Options(mode="de"))
        stamp = path.stat().st_mtime_ns
        path.write_text(path.read_text().replace("g1\t1", "g1\t2"))
        os.utime(path, ns=(stamp, stamp))
        with self.assertRaisesRegex(ValueError, "comptages"):
            jobs.create(self.study, self.signature)
        with self.assertRaisesRegex(ValueError, "comptages"):
            jobs.launch(key, Options(mode="de"))
        dest = jobs.HOME / "counts.tsv"
        with self.assertRaisesRegex(ValueError, "comptages"):
            bulk.matrix_copy(path, dest, 4, expected=plans.matrix_hash(revision))
        self.assertFalse(dest.exists())
        self.assertIn("Comptages modifiés", server.inspect(self.study, key)["changes"])

    def test_invalid_last_row_rejected_at_inspection(self):
        path = Path(self.study.matrix)
        original = path.read_text()
        for row, error in [("g2\t2\t0.5\t1\t0", "ligne 3, échantillon c"),
                           ("g1\t0\t0\t0\t0", "dupliqué"), ("g2\t0", "colonnes")]:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, error):
                path.write_text(original + row)
                server.inspect(self.study)

    def test_legacy_revision_is_not_silently_trusted(self):
        with self.assertRaisesRegex(ValueError, "nouvelle version"):
            plans.matrix_hash({"plan": {}})

    def test_report_keeps_technical_provenance_local(self):
        home = jobs.HOME
        out = home / "results"
        out.mkdir()
        private = "/Users/sentinel/private sample.tsv"
        study = self.study.model_dump()
        study.update(matrix=private, provenance="Dossier " + private)
        (home/"request.json").write_text(json.dumps(dict(study=study, options={})))
        (out/"run.json").write_text(json.dumps(dict(samples={}, metrics={}, workflow="de",
            warnings=["Source " + private], versions={private:"1"}, parameters={"x":private})))
        (out/"manifest.oakley.json").write_text(json.dumps(dict(samples=[], inputs=[{"path":private}])))
        report.generate(home)
        html = (out/"report.html").read_text()
        self.assertNotIn("sentinel", html)
        self.assertIn("Fictif", html)
        self.assertIn(private, (out/"provenance-local.json").read_text())

    def test_filtered_download_covers_all_pages_and_matches_symbols(self):
        output = jobs.RUNS / "example" / "results" / "analysis"
        output.mkdir(parents=True)
        path = output / "DEG-1.tsv"
        path.write_text("gene_id\tsymbol\n" + "".join(f"G{i}\tSIM{i}\n" for i in range(120)))
        with patch.object(jobs, "status", return_value="completed"):
            page = server.genes("example", 1, "sim", 100)
            self.assertEqual(len(page["rows"]), 20)
            self.assertEqual(page["total"], 120)
            self.assertIsNone(page["identifiers"])
            self.assertEqual(server.genes("example", 1, "G119", 0)["identifiers"], ["SIM119"])
            self.assertEqual("".join(server.filtered_tsv(path, "sim")), path.read_text())
            self.assertEqual("".join(server.filtered_tsv(path, "missing")), "gene_id\tsymbol\n")

    def swap(self):
        stamp = self.csv.stat().st_mtime_ns
        self.csv.write_text(self.csv.read_text().translate(str.maketrans("AB", "BA")))
        os.utime(self.csv, ns=(stamp, stamp))

    def test_reinspection_reports_changed_assignments(self):
        key = jobs.create(self.study)
        self.swap()
        self.assertIn("a · groupe A → B", server.inspect(self.study, key)["changes"])

    def test_fastq_and_bam_use_original_sheet(self):
        demo = Path(__file__).resolve().parents[1] / "examples/demo"
        spec = Study(project="Test", name="Reads", organism="Fictif", source="fastq",
                     samples_csv=str(demo/"samples.csv"), fasta=str(demo/"mock.fa"),
                     annotation=str(demo/"mock.gtf"), genome_version="mock", annotation_version="mock")
        manifest = bulk.prepare(spec, "qc", jobs.HOME)
        sig = server.inspect(spec)["plan_signature"]
        server.save(spec, sig)
        self.assertEqual(len(manifest.samples), 4)
        folder = jobs.HOME / "align"
        folder.mkdir()
        (folder/"manifest.oakley.json").write_text(manifest.model_dump_json())
        aligned = Study(project="Test", name="BAM", organism="Fictif", source="bam", bam_dir=str(folder))
        original = plans.fingerprint(aligned)
        self.assertEqual(original["sha256"], plans.fingerprint(spec)["sha256"])
        with (folder/"manifest.oakley.json").open("a") as out:
            out.write(" ")
        self.assertNotEqual(plans.fingerprint(aligned), original)

    def test_archive_plot_is_updated_in_memory_only(self):
        folder = jobs.RUNS / "historical"
        output = folder / "results"
        (output/"analysis").mkdir(parents=True)
        (folder/"job.json").write_text('{"options":{"alpha":0.01}}')
        old = output / "volcano-1.svg"
        old.write_text("<svg/>")
        (output/"analysis/DEG-1.tsv").write_text(
            "gene_id\tpadj\tlog2FoldChange\nG1\t0.009\t2\nG2\t0.03\t1\n")
        with patch.object(jobs, "status", return_value="completed"):
            response = server.download("historical", "results/volcano-1.svg")
        self.assertEqual(ET.fromstring(response.body).get("data-hits"), "1")
        self.assertEqual(old.read_text(), "<svg/>")

    def test_change_between_inspect_and_save(self):
        self.swap()
        with self.assertRaisesRegex(ValueError, "métadonnées"):
            server.save(self.study, self.signature)
        self.assertFalse(jobs.listing()["studies"])

    def test_change_before_launch_with_identical_size_and_time(self):
        key = server.save(self.study, self.signature)["id"]
        self.swap()
        with self.assertRaisesRegex(ValueError, "métadonnées"):
            jobs.launch(key, Options())
        self.assertEqual(list(jobs.RUNS.iterdir()), [])
        self.assertFalse(jobs.listing()["jobs"])

    def test_covariate_change_after_queueing(self):
        key = jobs.create(self.study)
        with patch("oakley.jobs.subprocess.Popen") as popen:
            popen.return_value.pid = os.getpid()
            run = jobs.launch(key, Options())
        job = json.loads((jobs.RUNS / run / "job.json").read_text())
        self.assertEqual(job["revision"]["plan"]["samples"][0]["sample_id"], "d")
        self.csv.write_text(self.csv.read_text().replace(",20", ",25"))
        with self.assertRaisesRegex(ValueError, "métadonnées"):
            bulk.run(self.study, Options(), jobs.RUNS / run, job["revision"])

    def test_verify_actual_in_memory_groups(self):
        manifest, plan = jobs.review(self.study)
        manifest.samples[0].group = "A"
        with self.assertRaisesRegex(ValueError, "métadonnées"):
            plans.verify(self.study, {"plan": plan}, manifest)

    def test_revisions_survive_restart_and_branching(self):
        original = jobs.create(self.study)
        self.swap()
        second = jobs.create(self.study, parent_id=original)
        third = jobs.create(self.study, parent_id=original)
        jobs.init()
        records = {s["id"]: s for s in jobs.listing()["studies"]}
        self.assertEqual([records[k]["revision"] for k in (original, second, third)], [1, 2, 3])
        self.assertEqual(records[third]["parent_id"], original)
        self.assertEqual(records[second]["family"], original)
        with self.assertRaisesRegex(ValueError, "métadonnées"):
            jobs.launch(original, Options())

    def test_pin_follows_family_without_changing_plans(self):
        first = jobs.create(self.study)
        other = jobs.create(self.study)
        before = server.saved_samples(first)
        self.assertEqual(server.pin_study(first, True), {"family": first, "pinned": True})
        jobs.set_pinned(first, True)
        second = jobs.create(self.study, parent_id=first)
        jobs.init()
        flags = {s["id"]: s["pinned"] for s in jobs.listing()["studies"]}
        self.assertEqual(flags, {first: True, other: False, second: True})
        self.assertEqual(server.saved_samples(first), before)
        self.assertEqual(jobs.set_pinned(second, False), first)
        self.assertFalse(any(s["pinned"] for s in jobs.listing()["studies"]))

    def test_archive_pin_survives_first_revision(self):
        with jobs.db() as c:
            c.execute("INSERT INTO studies VALUES ('old', 1, ?)", (self.study.model_dump_json(),))
        jobs.set_pinned("old", True)
        jobs.create(self.study, parent_id="old")
        self.assertTrue(all(s["pinned"] for s in jobs.listing()["studies"]))
        with self.assertRaisesRegex(ValueError, "introuvable"):
            jobs.set_pinned("unknown", True)

    def test_displayed_samples_are_frozen_at_validation(self):
        key = jobs.create(self.study)
        self.swap()
        plan = server.saved_samples(key)
        self.assertIsNone(plan["run"])
        self.assertEqual([s["sample_id"] for s in plan["samples"]], ["d", "c", "b", "a"])
        self.assertEqual(plan["samples"][-1]["group"], "A")

    def test_archive_uses_only_the_last_completed_manifest(self):
        with jobs.db() as conn:
            conn.execute("INSERT INTO studies VALUES ('old', 1, ?)", (self.study.model_dump_json(),))
            for timestamp, state in enumerate(["completed", "completed", "failed"]):
                conn.execute("INSERT INTO jobs(id,study_id,created,status) VALUES (?, 'old', ?, ?)",
                             (str(timestamp), timestamp, state))
        self.assertEqual(server.saved_samples("old"), {"samples": [], "run": None})
        path = jobs.RUNS / "1/results/manifest.oakley.json"
        path.parent.mkdir(parents=True)
        path.write_text("{}")
        self.assertEqual(server.saved_samples("old"), {"samples": [], "run": None})
        samples = [{"sample_id": "archive", "group": "historical"}]
        path.write_text(json.dumps({"samples": samples}))
        self.assertEqual(server.saved_samples("old"), {"samples": samples, "run": "1"})

    def test_unversioned_study_remains_readable(self):
        with jobs.db() as conn:
            conn.execute("INSERT INTO studies VALUES ('old', 1, ?)", (self.study.model_dump_json(),))
        jobs.init()
        archive = server.home()["studies"][0]
        self.assertIsNone(archive["revision"])
        self.assertEqual(archive["spec"]["name"], "Plan")
        with self.assertRaisesRegex(ValueError, "nouvelle version"):
            jobs.launch("old", Options())
        new = server.save(self.study, self.signature, "old")["id"]
        self.assertEqual(server.home()["studies"][0]["id"], new)
        self.assertEqual(server.home()["studies"][0]["revision"], 2)

    def test_unknown_parent_does_not_save(self):
        with self.assertRaisesRegex(ValueError, "introuvable"):
            server.save(self.study, self.signature, "missing")
        self.assertFalse(jobs.listing()["studies"])


class TaxonomyTests(unittest.TestCase):
    def test_scientific_names_only(self):
        self.assertEqual(resources.taxon("  Drosophila   melanogaster "), 7227)
        self.assertEqual(resources.taxon("mus_musculus"), 10090)
        self.assertIsNone(resources.taxon("Fictif"))
        self.assertIsNone(resources.taxon("Drosophila"))
        self.assertIsNone(resources.taxon("Homo sapiens / Mus musculus"))

    def test_preserve_resource_cache_without_reusing_wrong_taxon(self):
        old = dict(kind="geo", species=9606, accession="GSE1234")
        self.assertEqual(resources.cache_key(old), resources.cache_key(dict(old, species=None, organism="")))
        self.assertNotEqual(resources.cache_key(dict(kind="string", species=7227)),
                            resources.cache_key(dict(kind="string", species=9606)))

    def test_consent_and_matching_taxon_required(self):
        for species, consent in [(None, True), (9606, True), (7227, False)]:
            with self.assertRaises(ValueError):
                resources.Resource(kind="string", accession="A B", organism="Drosophila melanogaster",
                                   species=species, consent=consent)
        req = resources.Resource(kind="string", accession="A B", organism="Drosophila melanogaster",
                                 species=7227, consent=True)
        self.assertEqual(req.species, 7227)


class VolcanoTests(unittest.TestCase):
    def plot(self, hits, other):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "DEG-1.tsv"
            with table.open("w") as stream:
                stream.write("gene_id\tpadj\tlog2FoldChange\nmissing\tNA\t1\n")
                for i in range(other):
                    stream.write(f"background{i}\t0.05\t1\n")
                for i in range(hits):
                    stream.write(f"G{i}\t0.01\t-1\n")
            data, label = report.volcano_data(table, 0.05)
            svg = ET.fromstring(data)
            self.assertEqual(label, svg.get("aria-label"))
        marks = svg.findall("{*}circle")
        self.assertEqual(int(svg.get("data-total")), hits + other)
        self.assertEqual(int(svg.get("data-hits")), hits)
        ids = {m[0].text.split(" · ")[0] for m in marks if m.get("fill") != "#a5b5c4"}
        self.assertEqual(ids, {f"G{i}" for i in range(hits)})
        return len(marks)

    def test_pasilla_sized_unsorted_table(self):
        self.assertEqual(self.plot(1079, 7483), 5000)

    def test_significant_genes_alone_exceed_budget(self):
        self.assertEqual(self.plot(5001, 10), 5001)

    def test_threshold_equality_and_missing_values(self):
        self.assertEqual(self.plot(0, 3), 3)
        self.assertEqual(self.plot(0, 0), 0)
