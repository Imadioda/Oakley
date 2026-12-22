import gzip
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from oakley.__main__ import ROOT, main
from oakley.importer import load_experiment, verify_manifest
from oakley.models import Manifest


class ImportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "essai avec espaces"
        shutil.copytree(ROOT / "examples/demo", self.root)
        self.config = self.root / "experiment.json"
        self.csv = self.root / "samples.csv"
        self.read = self.root / "reads/demo-1a.fastq"
        self.output = self.root / "out.oakley.json"

    def change_csv(self, old, new):
        content = self.csv.read_text()
        self.assertIn(old, content)
        self.csv.write_text(content.replace(old, new))

    def test_roundtrip_without_copy(self):
        before = set(self.root.rglob("*"))
        result = load_experiment(self.config)
        self.assertEqual(result.warnings, [])
        self.assertEqual(len(result.samples), 4)
        self.assertEqual(result.samples[0].covariates, {"source": "site_1"})
        self.assertEqual(len(result.files), 8)
        self.assertEqual(result.files[4].path, self.read)
        self.assertEqual(before, set(self.root.rglob("*")))
        self.assertEqual(Manifest.model_validate_json(result.model_dump_json()), result)

    def test_fastq_paired_and_gzip(self):
        mate = self.read.with_name("mate.fq.gz")
        mate.write_bytes(gzip.compress(self.read.read_bytes()))
        self.change_csv("1a.fastq,,", "1a.fastq,reads/mate.fq.gz,")
        result = load_experiment(self.config)
        self.assertEqual(result.files[5].role, "fastq_r2")
        self.assertTrue(any("appariées" in warning for warning in result.warnings))

    def test_csv_relative_to_its_own_directory(self):
        self.csv.rename(self.root / "reads/samples.csv")
        self.csv = self.root / "reads/samples.csv"
        self.change_csv("reads/", "")
        self.config.write_text(self.config.read_text().replace("samples.csv", "reads/samples.csv"))
        self.assertEqual(load_experiment(self.config).files[4].path, self.read)

    def test_invalid_csv(self):
        original = self.csv.read_text()
        for old, new, error in [
            ("sample_id,", "batch,", "double"),
            ("sample_id,", "id,", "manquantes"),
            ("batch,", "btch,", "inconnue"),
            ("A1,A,1", "A1,A", "nombre de champs"),
            ("A1,A,1", "A1, ,1", "ligne 2"),
            ("A1,A,1", "B1,A,1", "Identifiant"),
            ("A1,A,1", "A1,A,2", "Réplicat"),
            ("1a.fastq", "1b.fastq", "réutilisé"),
        ]:
            with self.subTest(error=error):
                self.csv.write_text(original)
                self.change_csv(old, new)
                with self.assertRaisesRegex(ValueError, error):
                    load_experiment(self.config)

    def test_empty_csv(self):
        self.csv.write_text(self.csv.read_text().splitlines()[0])
        with self.assertRaisesRegex(ValueError, "aucun échantillon"):
            load_experiment(self.config)

    def test_bad_contrast(self):
        doc = json.loads(self.config.read_text())
        for control in ("B", "absent"):
            doc["contrasts"][0]["control"] = control
            self.config.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "Contraste"):
                load_experiment(self.config)

    def test_single_replicate_and_batch(self):
        lines = self.csv.read_text().splitlines()
        self.csv.write_text("\n".join([lines[0], lines[1], lines[4]]))
        warnings = load_experiment(self.config).warnings
        self.assertEqual(sum("un seul réplicat" in w for w in warnings), 2)
        self.assertTrue(any("Confusion" in w for w in warnings))

    def test_partial_batch(self):
        self.change_csv("A1,A,1,X,", "A1,A,1,,")
        self.assertIn("Batch manquant", load_experiment(self.config).warnings[0])

    def test_invalid_files(self):
        for name in ("mock.fa", "mock.gtf", "reads/demo-1a.fastq"):
            path = self.root / name
            original = path.read_bytes()
            for content in (b"", b"invalid"):
                with self.subTest(name=name, content=content):
                    path.write_bytes(content)
                    with self.assertRaises(ValueError):
                        load_experiment(self.config)
            path.write_bytes(original)

    def test_invalid_gzip(self):
        self.read.rename(self.read.with_suffix(".fastq.gz"))
        self.change_csv("1a.fastq", "1a.fastq.gz")
        with self.assertRaisesRegex(ValueError, "gzip"):
            load_experiment(self.config)

    def test_symlink_reuse(self):
        (self.root / "alias.fq").symlink_to(self.read)
        self.change_csv("reads/demo-1b.fastq", "alias.fq")
        with self.assertRaisesRegex(ValueError, "réutilisé"):
            load_experiment(self.config)

    def test_modified_or_missing_input(self):
        self.output.write_text(load_experiment(self.config).model_dump_json())
        verify_manifest(self.output)
        self.read.write_bytes(self.read.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "modifié"):
            verify_manifest(self.output)
        self.read.unlink()
        with self.assertRaises(FileNotFoundError):
            verify_manifest(self.output)

    def test_tampered_manifest(self):
        result = load_experiment(self.config)
        result.samples[0].group = "autre"
        self.output.write_text(result.model_dump_json())
        with self.assertRaisesRegex(ValueError, "correspond"):
            verify_manifest(self.output)

    def test_cli_no_overwrite(self):
        args = ["import", str(self.config), "-o", str(self.output)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 0)
            self.assertEqual(main(["verify", str(self.output)]), 0)
            self.output.write_text("à conserver")
            self.assertEqual(main(args), 1)
            self.assertEqual(self.output.read_text(), "à conserver")

    def test_cli_failed_import_writes_nothing(self):
        self.read.unlink()
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["import", str(self.config), "-o", str(self.output)]), 1)
        self.assertFalse(self.output.exists())
        self.assertIn(self.read.name, err.getvalue())
