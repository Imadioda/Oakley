"""Editor compatibility, template isolation and hand-off to the local runner."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oakley import jobs, server
from oakley.bulk import Options, Study
from oakley.pipeline import Pipeline


class RouteTests(unittest.TestCase):
    def test_allowed_routes(self):
        for source, mode, clean, ids in (
            ("fastq", "qc", False, ["qc"]),
            ("fastq", "align", False, ["align"]),
            ("fastq", "align", True, ["qc", "align"]),
            ("fastq", "counts", False, ["qc", "align", "counts"]),
            ("bam", "explore", False, ["counts", "network", "explore"]),
            ("matrix", "de", False, ["de"]),
            ("matrix", "de", False, ["de", "splice", "sets", "explore", "network"]),
            ("matrix", "de", False, ["network", "explore", "de", "sets", "splice"]),
        ):
            with self.subTest(source=source, mode=mode, ids=ids):
                Pipeline(source=source, steps=["data", *ids, "report"]).check(mode, clean)

    def test_invalid_sequences(self):
        for ids in (["sets", "de"], ["de", "explore", "sets"], ["splice", "de"],
                    ["de", "de"], ["counts", "de"], ["align", "de"], ["explore"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                Pipeline(source="matrix", steps=["data", *ids, "report"]).check("de", False)
        with self.assertRaises(ValueError):
            Pipeline(source="fastq", steps=["data", "counts", "report"]).check("counts", False)
        with self.assertRaises(ValueError):
            Pipeline(source="matrix", steps=["data", "de", "report"], gsea=True).check("de", False)

    def test_salmon_route(self):
        route = Pipeline(source="fastq", steps=["data", "qc", "counts", "de", "report"],
                         quantifier="Salmon")
        route.check("de", True)
        with self.assertRaisesRegex(ValueError, "Salmon"):
            route.model_copy(update={"method": "edgeR"}).check("de", False)
        route.steps.insert(2, "align")
        with self.assertRaises(ValueError):
            route.check("de", False)

    def test_no_external_commands_or_paths_in_template(self):
        with self.assertRaises(ValueError):
            Pipeline(source="matrix", steps=["data", "script", "report"])
        with self.assertRaises(ValueError):
            Pipeline(source="matrix", steps=["data", "de", "report"], matrix="/tmp/counts.tsv")


class EditorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        scope = patch.multiple(jobs, HOME=home, RUNS=home/"runs")
        scope.start()
        self.addCleanup(scope.stop)
        jobs.init()
        self.csv = home/"samples.csv"
        self.csv.write_text("sample_id,group,replicate\na,A,1\nb,A,2\nc,B,1\nd,B,2\n")
        matrix = home/"counts.tsv"
        matrix.write_text("gene_id\ta\tb\tc\td\ng1\t1\t2\t3\t4\n")
        self.study = Study(project="Example", name="Test", organism="Fictif", source="matrix",
                           samples_csv=str(self.csv), matrix=str(matrix), raw_counts=True,
                           provenance="Simulation", contrasts=[dict(case="A", control="B")])
        self.key = jobs.create(self.study)
        self.opts = Options(mode="de", alpha=0.02, pipeline=dict(source="matrix", method="edgeR",
                            steps=["data", "de", "explore", "report"], pdf=False))

    def test_template_roundtrip_does_not_copy_data(self):
        server.save_template(self.key, "Essai", self.opts)
        jobs.init()
        template = server.templates()[0]
        self.assertNotIn(str(jobs.HOME), json.dumps(template))
        self.assertNotIn("contrasts", template["options"])
        with self.assertRaisesRegex(ValueError, "déjà"):
            jobs.save_template(" Essai ", self.opts)
        self.study.contrasts[0].case, self.study.contrasts[0].control = "B", "A"
        new = jobs.create(self.study)
        spec, _, _ = jobs.check_run(new, Options(**template["options"]))
        self.assertEqual(spec["contrasts"], [dict(case="B", control="A")])
        self.assertEqual(spec["analysis"]["method"], "edgeR")
        self.assertFalse(spec["analysis"]["pdf"])
        self.assertEqual(jobs.listing()["studies"][0]["spec"]["analysis"]["method"], "DESeq2")
        self.assertFalse(jobs.listing()["jobs"])

    def test_missing_inputs_and_incompatible_options_block_launch(self):
        for extra in ("sets", "splice", "network"):
            opts = self.opts.model_copy(deep=True)
            opts.pipeline.steps.insert(2, extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                jobs.launch(self.key, opts)
        with self.assertRaisesRegex(ValueError, "autre type"):
            jobs.check_run(self.key, Options(mode="qc", pipeline=dict(source="fastq",
                           steps=["data", "qc", "report"])))
        self.assertFalse(list(jobs.RUNS.iterdir()))

    def test_launch_rechecks_after_successful_validation(self):
        self.assertEqual(server.check_pipeline(self.key, self.opts), {"warnings": []})
        self.csv.write_text(self.csv.read_text().replace("a,A", "a,B"))
        with self.assertRaisesRegex(ValueError, "métadonnées"):
            jobs.launch(self.key, self.opts)
        self.assertFalse(jobs.listing()["jobs"])

    def test_launch_records_effective_options_only_for_run(self):
        with patch("oakley.jobs.subprocess.Popen") as popen:
            popen.return_value.pid = os.getpid()
            run = jobs.launch(self.key, self.opts)
        data = json.loads((jobs.RUNS/run/"job.json").read_text())
        self.assertEqual(data["study"]["analysis"]["method"], "edgeR")
        self.assertEqual(data["options"]["pipeline"]["steps"], self.opts.pipeline.steps)
        self.assertEqual(jobs.listing()["studies"][0]["spec"]["analysis"]["method"], "DESeq2")
