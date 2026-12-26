import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from oakley import jobs, workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = Path(directory.name)
        paths = patch.multiple(jobs, HOME=home, RUNS=home / "runs")
        paths.start()
        self.addCleanup(paths.stop)
        jobs.init()
        self.form = "form:" + uuid4().hex

    def change(self, value, base=None, key=None):
        return workspace.Change(key=key or self.form, value=value, base=base, version=uuid4().hex)

    def test_incomplete_form_survives_restart_without_creating_study(self):
        value = {"spec": {"name": "Expérience"}, "fields": {"alpha": "", "batch": False}}
        workspace.save(self.change(value))
        jobs.init()
        self.assertEqual(workspace.load()[self.form]["value"], value)
        with jobs.db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM studies").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 0)

    def test_retry_conflict_and_deletion(self):
        first = self.change({"text": "a"})
        workspace.save(first)
        initial = workspace.load()
        workspace.save(first)
        self.assertEqual(workspace.load(), initial)
        second = self.change({"text": "b"}, first.version)
        workspace.save(second)
        for value in (None, {"text": "stale"}):
            with self.assertRaises(HTTPException) as conflict:
                workspace.save(self.change(value, first.version))
            self.assertEqual(conflict.exception.status_code, 409)
        self.assertEqual(workspace.load()[self.form]["value"], second.value)
        delete = self.change(None, second.version)
        workspace.save(delete)
        workspace.save(delete)
        with self.assertRaises(HTTPException):
            workspace.save(second)
        self.assertEqual(workspace.load(), {})

    def test_views_are_scoped_and_do_not_change_runs(self):
        with jobs.db() as conn:
            conn.execute("INSERT INTO studies VALUES('v1',1,'{}'),('old',2,'{}')")
            conn.execute("INSERT INTO study_versions VALUES('v1','v1',NULL,1,'{}')")
            conn.execute("INSERT INTO jobs(id,study_id,status) VALUES('run','v1','completed')")
        for key in ("pipeline:old", "pipeline:missing", "result:missing"):
            with self.assertRaises(ValueError):
                workspace.save(self.change({}, key=key))
        keys = ["pipeline:v1", "result:run", "library:home", "library:history"]
        for key in keys:
            workspace.save(self.change({"query": key}, key=key))
        self.assertEqual(set(workspace.load()), set(keys))
        with jobs.db() as conn:
            self.assertEqual(conn.execute("SELECT status FROM jobs").fetchone()[0], "completed")
            self.assertEqual(conn.execute("SELECT plan FROM study_versions").fetchone()[0], "{}")

    def test_rejects_bad_keys_types_and_oversized_values(self):
        for key in ("run:a", "form:abc", "pipeline:../bad", "library:"):
            with self.assertRaises(ValidationError):
                self.change({}, key=key)
        with self.assertRaises(ValidationError):
            self.change([])
        with self.assertRaises(ValueError):
            workspace.save(self.change({"text": "é" * 524288}))
        self.assertEqual(workspace.load(), {})
