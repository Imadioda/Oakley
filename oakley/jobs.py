"""Historique SQLite et exécuteur local détaché. Une seule analyse active."""
import fcntl
import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import plans, functional
from .bulk import Study, Options, prepare, validate_design, local, matrix_copy
from .models import Metadata, Sample
from .workflow import ROOT

BASE = Path(os.environ.get("OAKLEY_HOME", ROOT / ".oakley/library")).resolve()
def selected_library():
    marker=BASE/".active"
    if marker.is_file():
        key=marker.read_text().strip()
        if len(key)==32 and all(ch in "0123456789abcdef" for ch in key):
            location=BASE/"restored"/key
            if (location/"history.sqlite").is_file() and location.resolve()==location:
                return location
    return BASE


HOME = selected_library()
RUNS = HOME / "runs"
ACTIVE = ("queued", "running", "cancelling")


@contextmanager
def db():
    HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=HOME/"history.sqlite"
    # Set permissions at creation, never modify permissions on existing libraries.
    if not path.exists():
        try:
            os.close(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
        except FileExistsError:
            pass
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
    RUNS.mkdir(mode=0o700,parents=True,exist_ok=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS studies(
            id TEXT PRIMARY KEY, created REAL, spec TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS study_versions(
            study_id TEXT PRIMARY KEY REFERENCES studies(id),
            family TEXT NOT NULL, parent_id TEXT REFERENCES studies(id),
            number INTEGER NOT NULL, plan TEXT NOT NULL,
            UNIQUE(family, number));
        CREATE TABLE IF NOT EXISTS workspace_state(
            key TEXT PRIMARY KEY, version TEXT NOT NULL, updated REAL NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pipeline_templates(
            id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, created REAL, options TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pinned_studies(
            family TEXT PRIMARY KEY REFERENCES studies(id));
        CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, study_id TEXT REFERENCES studies(id),
            created REAL, updated REAL, status TEXT, options TEXT, error TEXT, pid INTEGER);
        """)
        if "started" not in {r["name"] for r in c.execute("PRAGMA table_info(jobs)")}:
            c.execute("ALTER TABLE jobs ADD COLUMN started REAL")
        interrupted=[]
        for r in c.execute("SELECT id,pid,COALESCE(updated,created,0) AS updated,status FROM jobs WHERE status IN (?,?,?)", ACTIVE):
            if time.time()-r["updated"] < 15:
                continue
            try:
                if not r["pid"]:
                    raise ProcessLookupError
                os.kill(r["pid"],0)
            except ProcessLookupError:
                folder=RUNS/r["id"]
                if r["status"]=="running" and (folder/"bulk.pid").is_file():
                    try:
                        pid=int((folder/"bulk.pid").read_text())
                        if pid>0:
                            os.kill(pid,0)
                            continue
                    except (OSError,ValueError):
                        pass
                changed=c.execute("UPDATE jobs SET status='failed',error='Exécuteur interrompu' WHERE id=? AND status=?",
                                  (r["id"],r["status"]))
                if changed.rowcount and r["status"]=="running" and can_resume(folder):
                    interrupted.append(r["id"])
    if interrupted:
        threading.Thread(target=recover,args=(interrupted,),daemon=True).start()


def recover(keys):
    for key in keys:
        marker=RUNS/key/".auto-resumed"
        try:
            marker.touch(exist_ok=False)
            resume(key)
        except FileExistsError:
            continue
        except (OSError,ValueError) as exc:
            with db() as c:
                c.execute("UPDATE jobs SET error=? WHERE id=? AND status='failed'",
                          ("Reprise impossible · "+str(exc),key))


def review(study):
    before = plans.fingerprint(study)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        mode = {"matrix": "explore", "bam": "counts", "fastq": "qc"}[study.source]
        data = prepare(study, mode, Path(tmp))
        plan = plans.snapshot(study, data, before)
        if study.source == "matrix":
            plan["matrix_sha256"] = matrix_copy(study.matrix, None, len(data.samples),
                                                columns=[s.sample_id for s in data.samples])
        return data, plan


def create(study, expected=None, parent_id=None):
    _, plan = review(study)
    if expected is not None and plans.signature(plan) != expected:
        raise ValueError(plans.CHANGED)
    # Optional resources are chosen after the sample review.
    plan["resource_hashes"] = plans.resources(study)
    key = uuid.uuid4().hex
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        family, number = key, 1
        if parent_id:
            parent = c.execute("""SELECT COALESCE(v.family,s.id) FROM studies s
                LEFT JOIN study_versions v ON v.study_id=s.id WHERE s.id=?""", (parent_id,)).fetchone()
            if not parent:
                raise ValueError("Version d’origine introuvable.")
            family = parent[0]
            number = c.execute("SELECT COALESCE(MAX(number),1)+1 FROM study_versions WHERE family=?",
                               (family,)).fetchone()[0]
        c.execute("INSERT INTO studies VALUES(?,?,?)", (key, time.time(), study.model_dump_json()))
        c.execute("INSERT INTO study_versions VALUES(?,?,?,?,?)",
                  (key, family, parent_id, number, json.dumps(plan)))
    return key


def set_pinned(key: str, pinned: bool):
    """Store a library preference independently of immutable study versions."""
    with db() as c:
        row = c.execute("""SELECT COALESCE(v.family,s.id) FROM studies s
                           LEFT JOIN study_versions v ON v.study_id=s.id WHERE s.id=?""",
                        (key,)).fetchone()
        if not row:
            raise ValueError("Expérience introuvable")
        if pinned:
            c.execute("INSERT OR IGNORE INTO pinned_studies(family) VALUES (?)", (row[0],))
        else:
            c.execute("DELETE FROM pinned_studies WHERE family=?", (row[0],))
        return row[0]


def listing():
    with db() as c:
        pins = {row[0] for row in c.execute("SELECT family FROM pinned_studies")}
        studies=[{**dict(r), "spec": json.loads(r["spec"]), "pinned": r["family"] in pins}
                 for r in c.execute("""
            SELECT s.id,s.created,s.spec,v.number AS revision,v.parent_id,COALESCE(v.family,s.id) AS family
            FROM studies s LEFT JOIN study_versions v ON v.study_id=s.id ORDER BY s.created DESC""")]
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
        now = time.time()
        c.execute("""UPDATE jobs SET started=CASE WHEN status='queued' AND ?='running'
                     THEN ? ELSE started END,
                     status=CASE WHEN status='cancelling' THEN 'cancelled' ELSE ? END,
                     error=?,updated=?,pid=? WHERE id=?""",
                  (state,now,state,error,now,os.getpid(),key))


def cancel(key):
    with db() as c:
        c.execute("UPDATE jobs SET status='cancelling',updated=? WHERE id=? AND status IN ('queued','running')",
                  (time.time(),key))


def pipeline_templates():
    with db() as c:
        return [{**dict(row), "options": json.loads(row["options"])} for row in
                c.execute("SELECT * FROM pipeline_templates ORDER BY created DESC")]


def save_template(name, options):
    if not options.pipeline:
        raise ValueError("Le modèle doit décrire les étapes.")
    options.pipeline.check(options.mode, options.preprocess)
    name = name.strip()
    if not 1 <= len(name) <= 80:
        raise ValueError("Le nom doit contenir de 1 à 80 caractères.")
    key = uuid.uuid4().hex
    with db() as c:
        try:
            c.execute("INSERT INTO pipeline_templates VALUES(?,?,?,?)",
                      (key, name, time.time(), options.model_dump_json()))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Un modèle porte déjà ce nom. Choisissez un autre nom.") from exc
    return key


def check_run(study_id, options, *, verify_inputs=True):
    with db() as c:
        found=c.execute("""SELECT s.spec, v.* FROM studies s
            LEFT JOIN study_versions v ON v.study_id=s.id WHERE s.id=?""",(study_id,)).fetchone()
        if not found:
            raise ValueError("Expérience introuvable")
        if found["number"] is None:
            raise ValueError("Expérience antérieure au versionnement. Vérifiez le plan dans une nouvelle version.")
        revision = dict(study_id=study_id, family=found["family"], number=found["number"],
                        parent_id=found["parent_id"], plan=json.loads(found["plan"]))
    study = Study.model_validate_json(found["spec"])
    plans.verify(study, revision)
    if verify_inputs:
        plans.verify_files(revision["plan"])
        if study.source == "matrix" and plans.matrix_hash(revision) != plans.digest(local(study.matrix)):
            raise ValueError(plans.CHANGED)
    warnings = []
    if options.pipeline:
        options.pipeline.check(options.mode, options.preprocess)
        study = options.pipeline.apply(study)
        model = Metadata if study.source == "matrix" else Sample
        samples = [model.model_validate(x) for x in revision["plan"]["samples"]]
        warnings = validate_design(study, samples, options.mode)
        if study.gmt:
            functional.validate_sets(local(study.gmt))
        if study.analysis.splicing and study.analysis.exon_table:
            local(study.analysis.exon_table)
    return study.model_dump(mode="json"), revision, warnings


def launch(study_id,options):
    key=uuid.uuid4().hex
    folder=RUNS/key
    spec, revision, _ = check_run(study_id, options)
    with db() as c:
        folder.mkdir(mode=0o700)
        request={"study":spec,"options":options.model_dump(),"revision":revision}
        (folder/"job.json").write_text(json.dumps(request,indent=2))
        c.execute("INSERT INTO jobs(id,study_id,created,updated,status,options,error,pid) VALUES(?,?,?,?,?,?,?,?)",
                  (key,study_id,time.time(),time.time(),"queued",options.model_dump_json(),None,None))
    return spawn(key)


def can_resume(folder):
    return all((folder/"results"/f).is_file() for f in ("run.json","params.json","checkpoint.json"))


def resume(key):
    with db() as c:
        row = c.execute("SELECT study_id,options FROM jobs WHERE id=? AND status IN ('failed','cancelled')", (key,)).fetchone()
    if not row or not can_resume(RUNS/key):
        raise ValueError("Aucun point de reprise disponible.")
    spec, revision, _ = check_run(row["study_id"], Options.model_validate_json(row["options"]))
    prior = json.loads((RUNS/key/"job.json").read_text())
    if spec != prior["study"] or revision != prior["revision"]:
        raise ValueError("Cette version a changé.")
    with db() as c:
        changed = c.execute("""UPDATE jobs SET status='queued', started=NULL, error=NULL, pid=NULL,
            updated=? WHERE id=? AND status IN ('failed','cancelled')""", (time.time(),key))
        if not changed.rowcount:
            raise ValueError("Reprise déjà en cours.")
    return spawn(key, True)


def spawn(key, retry=False):
    folder=RUNS/key
    env={k:v for k,v in os.environ.items() if k!="OAKLEY_TOKEN"}
    env["OAKLEY_HOME"]=str(HOME)
    try:
        with (folder/"runner.log").open("a") as log:
            worker=subprocess.Popen([sys.executable,"-u","-m","oakley.jobs",key,*(["--resume"] if retry else [])],cwd=ROOT,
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


def next_in_queue(key):
    # A worker may have disappeared while the app was open. Skip stale PIDs.
    with db() as c:
        rows = c.execute("SELECT id,pid,COALESCE(updated,created,0) AS updated FROM jobs WHERE status='queued' ORDER BY created,id").fetchall()
        for row in rows:
            if row["id"] == key:
                return True
            if time.time() - row["updated"] < 15:
                return False
            try:
                if not row["pid"]:
                    raise ProcessLookupError
                os.kill(row["pid"], 0)
                return False
            except ProcessLookupError:
                c.execute("UPDATE jobs SET status='failed',error='Exécuteur interrompu' WHERE id=? AND status='queued'",
                          (row["id"],))
    return False


def record_host(folder):
    """Optional host metrics. Failure to record must not interrupt a workflow."""
    from .progress import resources
    try:
        metrics = resources()
        with (folder / "host.tsv").open("a") as out:
            if out.tell() == 0:
                print("time_s", "cpu_pct", "ram_pct", "free_bytes", sep="\t", file=out)
            print(round(time.time()), metrics.get("cpu", ""), metrics.get("ram", ""),
                  metrics.get("free", ""), sep="\t", file=out)
    except OSError:
        pass


def work(key, retry=False):
    from .report import generate, print_pdf
    folder=RUNS/key
    with (HOME/"machine.lock").open("a") as lock:
        while status(key)=="queued":
            if not next_in_queue(key):
                time.sleep(.6)
                continue
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(.6)
        mark(key,"running")
        if status(key)!="running":
            return
        print("Démarrage du moteur local",flush=True)
        child=subprocess.Popen([sys.executable,"-u","-m","oakley.bulk",str(folder/"job.json"),str(folder),*(["--resume"] if retry else [])],
                               start_new_session=True,cwd=ROOT)
        (folder/"bulk.pid").write_text(str(child.pid))
        sample_at = 0
        while child.poll() is None:
            if time.monotonic() >= sample_at:
                record_host(folder)
                sample_at = time.monotonic() + 5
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
                print("Génération du rapport PDF",flush=True)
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
        work(sys.argv[1], "--resume" in sys.argv[2:])
    except Exception as exc:
        mark(sys.argv[1],"failed",str(exc))
        raise
