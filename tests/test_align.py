import gzip
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oakley.align import align_environment, check_qc, collect_alignment, reference_params, run_align
from oakley.importer import load_experiment
from scripts.demo_align import generate


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.inputs = self.root / "données fictives"
        generate(self.inputs)
        self.config = self.inputs / "experiment.json"
        self.fa = self.inputs / "mock.fa"
        self.gtf = self.inputs / "mock.gtf"
        self.path = self.root / "experiment.oakley.json"
        self.output = self.root / "results"
        self.manifest = load_experiment(self.config)
        self.path.write_text(self.manifest.model_dump_json())

    def compress_reference(self):
        fa = self.inputs / "mock.fa.gz"
        gff = self.inputs / "mock.gff3.gz"
        fa.write_bytes(gzip.compress(self.fa.read_bytes()))
        features = self.gtf.read_text().replace('gene_id "g1"; transcript_id "t1";', 'Parent=t1;gene_id=g1')
        gff.write_bytes(gzip.compress(("##gff-version 3\n" + features).encode()))
        return fa, gff

    def test_compressed_gff3(self):
        plain = reference_params(self.fa, self.gtf, 59)
        self.assertEqual((plain["sa_bases"], plain["exons"], plain["bases"]), (6, 2, 32768))
        self.assertEqual(reference_params(*self.compress_reference(), 59), plain)

    def test_incompatible_annotations(self):
        original = self.gtf.read_text()
        for old, new, error in [
            ("mock", "chr1", "absent"),
            ("2600", "99999", "hors référence"),
            ("transcript_id", "x", "parent"),
            ("exon", "gene", "sans exon"),
        ]:
            with self.subTest(error=error):
                self.gtf.write_text(original.replace(old, new))
                with self.assertRaisesRegex(ValueError, error):
                    reference_params(self.fa, self.gtf, 59)

    def test_duplicated_contig(self):
        self.fa.write_text(self.fa.read_text() * 2)
        with self.assertRaisesRegex(ValueError, "répété"):
            reference_params(self.fa, self.gtf, 59)

    def test_no_overwrite(self):
        self.output.mkdir()
        with self.assertRaisesRegex(ValueError, "déjà présent"):
            run_align(self.path, self.output)

    def test_invalid_budget_prevents_launch(self):
        with patch("oakley.align.INDEX_RAM", 10), self.assertRaisesRegex(ValueError, "volumineuse"):
            run_align(self.path, self.output)
        with patch("oakley.align.shutil.disk_usage") as usage:
            usage.return_value.free = 1
            with self.assertRaisesRegex(ValueError, "disque"):
                run_align(self.path, self.output)
        self.assertFalse(self.output.exists())

    def test_qc_from_other_experiment(self):
        qc = self.root / "qc"
        qc.mkdir()
        previous = self.manifest.model_copy(deep=True)
        previous.experiment.experiment_id = "OTHER"
        (qc / "manifest.oakley.json").write_text(previous.model_dump_json())
        with self.assertRaisesRegex(ValueError, "correspond"):
            run_align(self.path, self.output, qc)
        self.assertFalse(self.output.exists())

    def test_qc_missing_preprocessing_or_clean_files(self):
        qc = self.root / "qc"
        qc.mkdir()
        (qc / "manifest.oakley.json").write_bytes(self.path.read_bytes())
        record = {"status": "completed", "parameters": {"preprocess": False},
                  "samples": {"S0001": "simple", "S0002": "paire"},
                  "metrics": {"S0001": {"fastp": {"after_filtering": {"total_reads": 20}}}}}
        (qc / "run.json").write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "prétraitement"):
            check_qc(qc, self.manifest)
        record["parameters"]["preprocess"] = True
        (qc / "run.json").write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "manquant"):
            check_qc(qc, self.manifest)

    def test_fastp_star_mismatch(self):
        folder = self.output / "samples/S0001"
        folder.mkdir(parents=True)
        for file in ("aligned.bam", "aligned.bam.bai", "flagstat.txt", "idxstats.tsv"):
            (folder / file).write_text("test")
        (folder / "Log.final.out").write_text(
            "Number of input reads | 5\nUniquely mapped reads number | 4\n"
            "Number of reads mapped to multiple loci | 1\n")
        params = {"samples": [{"key": "S0001", "reads": ["raw"], "expected_count": 6}]}
        with self.assertRaisesRegex(ValueError, "fastp"):
            collect_alignment(self.output, params, [])

    @unittest.skipUnless(os.getenv("OAKLEY_TEST_ALIGN") == "1", "STAR et Samtools locaux requis")
    def test_real_star_and_indexed_bam(self):
        fa, gff = self.compress_reference()
        config = json.loads(self.config.read_text())
        config.update(fasta=fa.name, annotation=gff.name)
        self.config.write_text(json.dumps(config))
        self.path.write_text(load_experiment(self.config).model_dump_json())
        run_align(self.path, self.output, overhang=59)
        run = json.loads((self.output / "run.json").read_text())
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["metrics"]["S0001"]["unmapped"], 1)
        self.assertEqual(run["metrics"]["S0002"]["unique"], 12)
        self.assertEqual(run["metrics"]["S0002"]["unit"], "pairs")
        self.assertTrue((self.output / "reference/genome/SAindex").stat().st_size)
        self.assertEqual((self.output / "trace.tsv").read_text().count("STAR_INDEX"), 1)
        for key, region, n in [("S0001", "mock:1501-2000", 6), ("S0002", "mock:2001-2600", 24)]:
            bam = self.output / run["metrics"][key]["bam"]
            records = subprocess.check_output(["samtools", "view", str(bam), region],
                                              text=True, env=align_environment()).splitlines()
            self.assertEqual(len(records), n)
            if key == "S0001":
                self.assertTrue(all("500N" in row.split("\t")[5] for row in records))
