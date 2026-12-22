import gzip
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from oakley.__main__ import main
from oakley.importer import load_experiment
from oakley.qc import collect_reports, run_qc, stage_reads
from scripts.demo_qc import generate
from workflows.qc.bin.validate_reads import validate


class QCTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.demo = self.root / "données fictives"
        generate(self.demo)
        self.manifest = load_experiment(self.demo / "experiment.json")
        self.path = self.root / "test.oakley.json"
        self.path.write_text(self.manifest.model_dump_json())
        self.out = self.root / "résultats"

    def test_staging_uses_links_and_generated_names(self):
        self.manifest.samples[0].sample_id = "groupe A / test"
        self.manifest.files[4].sample_id = "groupe A / test"
        entries, labels = stage_reads(self.manifest, self.root / "inputs")
        self.assertEqual(labels["S0001"], "groupe A / test")
        self.assertEqual(len(entries[1]["reads"]), 2)
        alias = self.root / entries[0]["reads"][0]
        self.assertTrue(alias.is_symlink())
        self.assertEqual(alias.resolve(), self.demo / "single.fastq")

    def test_changed_input_blocks_launch(self):
        (self.demo / "single.fastq").write_text("modified")
        with self.assertRaisesRegex(ValueError, "modifié"):
            run_qc(self.path, self.out)
        self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.mkdir()
        with self.assertRaisesRegex(ValueError, "déjà présent"):
            run_qc(self.path, self.out)

    def test_min_length_requires_filtering(self):
        for args in (["--min-length", "20"], ["--preprocess", "--min-length", "0"]):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["qc", str(self.path), "-o", str(self.out), *args]), 1)
        self.assertFalse(self.out.exists())

    def test_invalid_last_record(self):
        path = self.demo / "single.fastq"
        with path.open("a") as stream:
            stream.write("@bad\nNN\n+\n!\n")
        with self.assertRaisesRegex(ValueError, "101"):
            validate([str(path)])

    def test_paired_validation(self):
        files = [str(self.demo / f"pair_R{n}.fastq.gz") for n in (1, 2)]
        validate(files)
        with self.assertRaisesRegex(ValueError, "numéro"):
            validate(files[::-1])
        for record in ("@demo0/2", "@other/2"):
            with gzip.open(files[1], "wt") as stream:
                stream.write(f"{record}\nNN\n+\nII\n")
            with self.assertRaisesRegex(ValueError, "discordantes"):
                validate(files)

    def test_failure_leaves_logs_and_status(self):
        with patch("oakley.qc.tool_versions", return_value={}), \
             patch("oakley.workflow.subprocess.run", return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaisesRegex(RuntimeError, "workflow.log"):
                run_qc(self.path, self.out)
        run = json.loads((self.out / "run.json").read_text())
        self.assertEqual(run["status"], "failed")
        self.assertTrue((self.out / "workflow.log").exists())

    def test_empty_filter_warning(self):
        samples = self.out / "samples"
        samples.mkdir(parents=True)
        (self.out / "multiqc_report.html").write_text("demo")
        (samples / "S0001.fastp.json").write_text('{"summary":{"after_filtering":{"total_reads":0}}}')
        params = {"samples": [{"key": "S0001", "reads": ["one"]}], "preprocess": True}
        warnings = []
        with patch("oakley.qc.fastqc_flags", return_value={"module": "FAIL"}):
            result = collect_reports(self.out, params, warnings)
        self.assertEqual(list(result["S0001"]["fastqc"]), ["S0001.raw.R1"])
        self.assertIn("aucune lecture", warnings[0])

    @unittest.skipUnless(os.getenv("OAKLEY_TEST_QC") == "1", "Outils QC locaux requis")
    def test_workflow_both_modes(self):
        before = {p: p.read_bytes() for p in self.demo.iterdir()}
        for filtering in (False, True):
            with self.subTest(filtering=filtering):
                folder = self.out / str(filtering)
                run_qc(self.path, folder, filtering)
                record = json.loads((folder / "run.json").read_text())
                self.assertEqual(record["status"], "completed")
                self.assertEqual(set(record["metrics"]), {"S0001", "S0002"})
                paired = record["metrics"]["S0002"]
                self.assertEqual(len(paired["fastqc"]), 4 if filtering else 2)
                self.assertEqual(len(list((folder / "samples").glob("*.fastq.gz"))), 3 if filtering else 0)
                if filtering:
                    self.assertEqual(paired["fastp"]["before_filtering"]["total_reads"], 200)
                    self.assertEqual(paired["fastp"]["after_filtering"]["total_reads"], 160)
                else:
                    self.assertNotIn("fastp", paired)
                self.assertTrue((folder / "multiqc_report.html").is_file())
                lines = (folder / "multiqc_data/multiqc_fastqc.txt").read_text().splitlines()
                self.assertEqual(len(lines) - 1, 6 if filtering else 3)
                self.assertTrue(all("Sanger" in line for line in lines[1:]))
                self.assertEqual(before, {p: p.read_bytes() for p in self.demo.iterdir()})
