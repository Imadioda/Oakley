"""Historique SQLite et exécuteur local détaché. Une seule analyse active."""
import fcntl
import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .bulk import Study, Options
from .workflow import ROOT

HOME = Path(os.environ.get("OAKLEY_HOME", ROOT / ".oakley/library")).resolve()
RUNS = HOME / "runs"
ACTIVE = ("queued", "running", "cancelling")


@contextmanager
def db():
    HOME.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(HOME/"history.sqlite", timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    RUNS.mkdir(parents=True,exist_ok=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS studies(
            id TEXT PRIMARY KEY, created REAL, spec TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, study_id TEXT REFERENCES studies(id),
            created REAL, updated REAL, status TEXT, options TEXT, error TEXT, pid INTEGER);
        """)
        for r in c.execute("SELECT id,pid,created FROM jobs WHERE status IN (?,?,?)", ACTIVE):
            if time.time()-r["created"] < 15:
                continue
            try:
                if not r["pid"]:
                    raise ProcessLookupError
                os.kill(r["pid"],0)
            except ProcessLookupError:
                c.execute("UPDATE jobs SET status='failed',error='Exécuteur interrompu' WHERE id=?",(r["id"],))


def create(study):
    key=uuid.uuid4().hex
    with db() as c:
        c.execute("INSERT INTO studies VALUES(?,?,?)",(key,time.time(),study.model_dump_json()))
    return key


def listing():
    with db() as c:
        studies=[dict(id=r["id"],created=r["created"],spec=json.loads(r["spec"]))
                 for r in c.execute("SELECT * FROM studies ORDER BY created DESC")]
        jobs=[{**dict(r),"options":json.loads(r["options"])} for r in c.execute(
            "SELECT id,study_id,created,updated,status,options,error FROM jobs ORDER BY created DESC")]
    return {"studies":studies,"jobs":jobs}


def status(key):
    with db() as c:
        r=c.execute("SELECT status FROM jobs WHERE id=?",(key,)).fetchone()
        if not r:
            raise ValueError("Exécution introuvable")
        return r["status"]


def mark(key,state,error=None):
    with db() as c:
        c.execute("""UPDATE jobs SET status=CASE WHEN status='cancelling' THEN 'cancelled'
                  ELSE ? END, error=?,updated=?,pid=? WHERE id=?""",
                  (state,error,time.time(),os.getpid(),key))


def cancel(key):
    with db() as c:
        c.execute("UPDATE jobs SET status='cancelling',updated=? WHERE id=? AND status IN ('queued','running')",
                  (time.time(),key))


def launch(study_id,options):
    key=uuid.uuid4().hex
    folder=RUNS/key
    with db() as c:
        found=c.execute("SELECT spec FROM studies WHERE id=?",(study_id,)).fetchone()
        if not found:
            raise ValueError("Expérience introuvable")
        folder.mkdir(mode=0o700)
        request={"study":json.loads(found["spec"]),"options":options.model_dump()}
        (folder/"job.json").write_text(json.dumps(request,indent=2))
        c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",
                  (key,study_id,time.time(),time.time(),"queued",options.model_dump_json(),None,None))
    env={k:v for k,v in os.environ.items() if k!="OAKLEY_TOKEN"}
    try:
        with (folder/"runner.log").open("w") as log:
            worker=subprocess.Popen([sys.executable,"-u","-m","oakley.jobs",key],cwd=ROOT,
                env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        threading.Thread(target=worker.wait,daemon=True).start()
        with db() as c:
            c.execute("UPDATE jobs SET pid=? WHERE id=?",(worker.pid,key))
    except OSError as exc:
        mark(key,"failed",str(exc))
        raise
    return key


def tail(path):
    if not path.is_file():
        return ""
    with path.open("rb") as f:
        f.seek(max(0,path.stat().st_size-12000))
        return f.read().decode("utf8","replace")


def work(key):
    from .report import generate, print_pdf
    folder=RUNS/key
    with (HOME/"machine.lock").open("a") as lock:
        while status(key)=="queued":
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(.6)
        mark(key,"running")
        if status(key)!="running":
            return
        print("Démarrage du moteur local",flush=True)
        child=subprocess.Popen([sys.executable,"-u","-m","oakley.bulk",str(folder/"job.json"),str(folder)],
                               start_new_session=True,cwd=ROOT)
        while child.poll() is None:
            if status(key)=="cancelling":
                try:
                    os.killpg(child.pid,signal.SIGTERM)
                    child.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid,signal.SIGKILL)
                    child.wait()
                except ProcessLookupError:
                    pass
                mark(key,"cancelled")
                return
            time.sleep(.6)
        if child.returncode:
            lines=tail(folder/"runner.log").strip().splitlines()
            raise ValueError(lines[-1][:600] if lines else "Erreur de calcul")
        print("Génération du rapport HTML",flush=True)
        generate(folder)
        if json.loads((folder/"job.json").read_text())["study"].get("analysis",{}).get("pdf",True):
            try:
                print_pdf(folder)
            except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
                print("PDF indisponible, rapport HTML conservé.",exc,flush=True)
                path=folder/"results/run.json"
                state=json.loads(path.read_text())
                state["warnings"].append("Export PDF indisponible. Vérifier Chrome ou imprimer le rapport HTML.")
                path.write_text(json.dumps(state,indent=2))
                generate(folder)
        mark(key,"completed")


if __name__=="__main__":
    try:
        work(sys.argv[1])
    except Exception as exc:
        mark(sys.argv[1],"failed",str(exc))
        raise
