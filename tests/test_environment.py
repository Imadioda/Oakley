import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oakley.__main__ import ROOT, probe


class DiagnosticTests(unittest.TestCase):
    def test_java_version_from_stderr(self):
        result = subprocess.CompletedProcess([], 0, "", 'java version "26"')
        with patch("subprocess.run", return_value=result):
            self.assertEqual(probe(["java", "-version"], r'version "([^"]+)"'), "26")

    def test_missing_tool(self):
        self.assertIsNone(probe(["oakley-no-such-tool"], r"(.*)"))

    def test_timeout(self):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("test", 30)):
            self.assertIsNone(probe(["test"], r"(.*)"))

    def test_unrecognized_output(self):
        result = subprocess.CompletedProcess([], 0, "unknown", "")
        with patch("subprocess.run", return_value=result):
            self.assertIsNone(probe(["test"], r"version ([\d.]+)"))


class LocalWorkflowTests(unittest.TestCase):
    def test_nextflow_local_offline(self):
        with tempfile.TemporaryDirectory(prefix="oakley-") as folder:
            result = subprocess.run(
                [str(ROOT / "scripts/nextflow"), "run", str(ROOT / "workflows/smoke/main.nf")],
                cwd=Path(folder).resolve(),
                env={**os.environ, "NXF_OFFLINE": "true"},
                capture_output=True, text=True, timeout=120,
            )
            logs = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, logs)
            self.assertIn("OAKLEY_LOCAL_OK", result.stdout.splitlines(), logs)
