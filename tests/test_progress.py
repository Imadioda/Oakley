import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from oakley import jobs, progress, server


class ProgressTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        scope = patch.multiple(jobs, HOME=home, RUNS=home/"runs")
        scope.start()
        self.addCleanup(scope.stop)
        jobs.init()
        with jobs.db() as conn:
            conn.execute("INSERT INTO jobs(id,created,status) VALUES('run',10,'queued')")
        self.folder = jobs.RUNS/"run"
        self.out = self.folder/"results"
        self.out.mkdir(parents=True)
        self.req = {"study": {"source": "fastq", "contrasts": [{}, {}]},
                    "options": {"mode": "de", "preprocess": True}}
        metrics = patch.object(progress, "resources", return_value={})
        self.metrics = metrics
        metrics.start()
        self.addCleanup(metrics.stop)

    def rows(self):
        (self.folder/"job.json").write_text(json.dumps(self.req))
        self.info = server.detail("run")["progress"]
        return {r["id"]: r for r in self.info["rows"]}

    def start(self):
        jobs.mark("run", "running")
        (self.out/"run.json").write_text(json.dumps({"samples": {"S0001": "control", "S0002": "test"}}))

    def test_queue_and_cancel_before_start(self):
        self.assertTrue(all(r["state"] == "waiting" for r in self.rows().values()))
        jobs.cancel("run")
        jobs.mark("run", "running")
        self.assertEqual(self.rows()["data"]["state"], "skipped")
        self.assertIsNone(self.info["elapsed"])
        self.assertEqual(server.activity(["run"]), [{"id": "run", "status": "cancelled"}])

    def test_concurrent_submissions_and_retry(self):
        self.start()
        (self.out/"workflow.log").write_text(
            "[cc/111111] Submitted process > STAR_INDEX\n"
            "[bc/111111] Submitted process > SAMPLE_QC (S0002)\n")
        (self.out/"trace.tsv").write_text(
            "hash\tname\tstatus\tduration\n"
            "aa/111111\tSAMPLE_QC (S0001)\tCOMPLETED\t4s\n"
            "bb/111111\tSAMPLE_QC (S0002)\tFAILED\t1s\n"
            "bc/111111\tSAMPLE_QC (S0002)\tCOMPLE")
        rows = self.rows()
        self.assertEqual(rows["SAMPLE_QC"]["done"], 1)
        self.assertEqual(rows["SAMPLE_QC"]["sample"], "test")
        self.assertEqual(rows["STAR_INDEX"]["state"], "submitted")
        self.assertEqual(rows["SAMPLE_QC"]["state"], "submitted")
        jobs.cancel("run")
        jobs.mark("run", "cancelled")
        self.assertEqual(self.rows()["SAMPLE_QC"]["state"], "stopped")
        self.assertEqual(self.rows()["MATRIX"]["state"], "skipped")

    def test_confirmed_local_start_and_pending_trace(self):
        self.start()
        folder = self.out/"work"/"aa"/"123abc99999"
        folder.mkdir(parents=True)
        (self.out/"workflow.log").write_text("[aa/123abc] Submitted process > MAP_READS (S0001)\n")
        self.assertEqual(self.rows()["MAP_READS"]["state"], "submitted")
        (folder/".command.begin").touch()
        self.assertEqual(self.rows()["MAP_READS"]["state"], "running")
        (folder/".exitcode").write_text("0")
        self.assertEqual(self.rows()["MAP_READS"]["done"], 0)
        self.assertFalse(progress.started_locally(self.out, "../file"))

    def test_failure_points_to_sample_and_log(self):
        self.start()
        (self.out/"trace.tsv").write_text("name\tstatus\nMAP_READS (S0002)\tFAILED\n")
        (self.out/"workflow.log").write_text("No space left on device")
        jobs.mark("run", "failed", "Erreur workflow")
        stage = self.rows()["MAP_READS"]
        self.assertEqual((stage["state"], stage["sample"]), ("failed", "test"))
        self.assertIn("stockage", self.info["advice"])
        self.assertIn("results/workflow.log", server.detail("run")["logs"])

    def test_incomplete_files_do_not_break_polling(self):
        self.start()
        (self.out/"run.json").write_text('{"status":')
        (self.out/"trace.tsv").write_text("name\tstatus\nSTATISTICS\t")
        self.assertEqual(self.rows()["prepare"]["state"], "waiting")

    def test_multi_contrast_r_events_and_failure(self):
        self.start()
        self.req["study"]["source"] = "matrix"
        self.req["options"]["pipeline"] = {"steps": ["data", "de", "sets", "explore", "report"]}
        (self.out/"trace.tsv").write_text("name\tstatus\nSTATISTICS\tFAILED\n")
        (self.out/"statistics.tsv").write_text(
            "prepare\tdone\t0\t10\nde\tstart\t0\t11\ncontrast\tdone\t1\t12\n"
            "sets\tdone\t1\t13\ncontrast\tdone\t2\t14\nsets\tstart\t2\t15\n")
        jobs.mark("run", "failed")
        rows = self.rows()
        self.assertEqual(list(rows), ["data", "prepare", "de", "sets", "explore", "report"])
        self.assertEqual(rows["sets"]["state"], "failed")
        self.assertEqual((rows["sets"]["done"], rows["sets"]["total"]), (1, 2))
        self.assertEqual(rows["explore"]["state"], "skipped")

    def test_archive_has_no_invented_modules_or_duration(self):
        self.req["study"]["source"] = "matrix"
        (self.out/"run.json").write_text("{}")
        (self.out/"trace.tsv").write_text("name\tstatus\nSTATISTICS\tCOMPLETED\n")
        with jobs.db() as conn:
            conn.execute("UPDATE jobs SET status='completed',updated=20")
        self.assertEqual(list(self.rows()), ["data", "STATISTICS", "report"])
        self.assertIsNone(self.info["elapsed"])
        self.assertEqual(self.rows()["report"]["state"], "unknown")

    def test_elapsed_survives_restart_and_excludes_queue(self):
        with patch("time.time", return_value=40):
            self.start()
        with patch("time.time", return_value=54):
            jobs.mark("run", "completed")
        jobs.init()
        self.rows()
        self.assertEqual(self.info["elapsed"], 14)

    def test_routes(self):
        self.req["options"]["mode"] = "align"
        self.assertEqual(progress.planned(self.req), ["SAMPLE_QC", "MULTIQC", "STAR_INDEX", "MAP_READS"])
        self.req["options"]["mode"] = "qc"
        self.assertEqual(progress.planned(self.req), ["SAMPLE_QC", "MULTIQC"])
        self.req["options"]["mode"] = "counts"
        self.req["study"]["analysis"] = {"quantifier": "Salmon"}
        self.assertIn("TXIMPORT", progress.planned(self.req))
        self.assertNotIn("MAP_READS", progress.planned(self.req))


class ResourceTests(unittest.TestCase):
    def test_low_disk_and_memory_without_cpu(self):
        memory = SimpleNamespace(available=5, total=100, percent=95)
        with patch("psutil.cpu_percent", side_effect=OSError), patch("psutil.virtual_memory", return_value=memory), \
                patch("shutil.disk_usage", return_value=SimpleNamespace(free=1000)):
            result = progress.resources()
        self.assertNotIn("cpu", result)
        self.assertEqual(len(result["alerts"]), 2)
