"""Local native workflow files. Reading or exporting a document never runs it."""
import base64
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import threading
from typing import Literal
import uuid

from fastapi import APIRouter
from pydantic import BaseModel, Field

from . import jobs
from .bulk import Options
from .qc import qc_environment
from .workflow import NEXTFLOW, ROOT

router = APIRouter(prefix="/api/native")
Engine = Literal["nextflow", "snakemake"]
names = {"nextflow": "main.nf", "snakemake": "Snakefile"}


def executable(engine):
    if engine == "nextflow":
        return str(NEXTFLOW) if os.access(ROOT/".oakley/bin"/("nextflow-"+(ROOT/".nextflow-version").read_text().strip()),os.X_OK) else shutil.which("nextflow")
    local = ROOT/".oakley/snakemake/bin/snakemake"
    return str(local) if os.access(local,os.X_OK) else shutil.which("snakemake")


class Script(BaseModel):
    engine: Engine
    text: str = Field(min_length=1, max_length=1048576)
    confirmed: bool = Field(default=False, strict=True)
    params: dict = Field(default_factory=dict)
    directory: str = ""


def adapter(engine, options):
    """Produce a native, executable entry point for a validated Oakley plan."""
    if not options.pipeline:
        raise ValueError("Pipeline manquant.")
    options.pipeline.check(options.mode,options.preprocess)
    token = base64.urlsafe_b64encode(options.model_dump_json().encode()).decode()
    comment = "//" if engine == "nextflow" else "#"
    header = f"{comment} Oakley/1 {token}\n{comment} Set OAKLEY_STUDY_ID and use the Oakley Python environment.\n"
    command = f"python -m oakley.interop submit {token}"
    if engine == "nextflow":
        return header + """nextflow.enable.dsl=2
process OAKLEY {
    output:
    stdout
    script:
    '''
    """ + command + """
    '''
}
workflow {
    OAKLEY().view()
}
"""
    return header + f'''rule oakley:
    shell:
        "{command}"
'''


@router.post("/export/{engine}")
def export(engine: Engine, options: Options):
    return {"text":adapter(engine,options),"name":names[engine]}


@router.post("/inspect")
def inspect(script: Script):
    match = re.match(r"(?:#|//) Oakley/1 ([a-zA-Z0-9_=-]+)\r?\n",script.text)
    if match:
        try:
            options = Options.model_validate_json(base64.urlsafe_b64decode(match[1]))
            if script.text.replace("\r\n","\n") == adapter(script.engine,options):
                return {"options":options.model_dump()}
        except ValueError:
            pass
    return {"options":None}


def directory(key):
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("Identifiant invalide.")
    return jobs.HOME/"native"/key


def write(folder, data):
    tmp = folder/".status.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(folder/"status.json")


@router.post("/launch",status_code=202)
def launch(script: Script):
    if not script.confirmed or not script.text.strip() or "\0" in script.text:
        raise ValueError("Confirmez l’exécution du code local.")
    if not executable(script.engine):
        raise ValueError("Moteur indisponible · "+script.engine)
    if inspect(script)["options"]:
        raise ValueError("Importez cet adaptateur dans le pipeline d’une expérience vérifiée.")
    if len(script.text.encode())>1048576:
        raise ValueError("Script > 1 MiB")
    if script.directory:
        root=Path(script.directory).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Dossier de travail introuvable.")
    key = uuid.uuid4().hex
    folder = directory(key)
    folder.mkdir(parents=True,mode=0o700)
    out = folder/"outputs"
    out.mkdir()
    (out/names[script.engine]).write_text(script.text)
    if script.params:
        (folder/"params.json").write_text(json.dumps(script.params,allow_nan=False))
    if script.directory:
        out = root
    info = dict(id=key,engine=script.engine,status="queued",created=time.time(),directory=str(out))
    write(folder,info)
    env = {k:v for k,v in os.environ.items() if k != "OAKLEY_TOKEN"}
    env["OAKLEY_HOME"]=str(jobs.HOME)
    with (folder/"runner.log").open("w") as log:
        proc = subprocess.Popen([sys.executable,"-m","oakley.interop","run",key], env=env, cwd=ROOT,
                                stdin=subprocess.DEVNULL, stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    (folder/"worker.pid").write_text(str(proc.pid))
    threading.Thread(target=proc.wait,daemon=True).start()
    return {"id":key}


@router.get("")
def history():
    data=[]
    for f in (jobs.HOME/"native").glob("*/status.json"):
        if not re.fullmatch("[a-f0-9]{32}",f.parent.name):
            continue
        try:
            row=json.loads(f.read_text())
            if row["id"]!=f.parent.name or row["engine"] not in names:
                continue
            if row["status"] in jobs.ACTIVE and time.time()-row["created"]>20:
                try:
                    os.kill(int((f.parent/"worker.pid").read_text()),0)
                except (FileNotFoundError,ProcessLookupError):
                    row.update(status="failed")
                    write(f.parent,row)
            data.append(row)
        except (OSError,ValueError,TypeError,KeyError):
            continue
    return {"engines":{k:bool(executable(k)) for k in names},
            "runs":sorted(data,key=lambda x:x["created"],reverse=True)}


@router.get("/{key}")
def detail(key:str):
    folder=directory(key)
    data=json.loads((folder/"status.json").read_text())
    data["params"]=json.loads((folder/"params.json").read_text()) if (folder/"params.json").exists() else {}
    data["log"]=jobs.tail(folder/"runner.log")
    data["text"]=(folder/"outputs"/names[data["engine"]]).read_text()
    return data


@router.post("/{key}/cancel")
def cancel(key:str):
    (directory(key)/"stop").touch()
    return {"id":key}


def run(key):
    folder=directory(key)
    info=json.loads((folder/"status.json").read_text())
    engine=info["engine"]
    out=Path(info["directory"])
    source=folder/"outputs"/names[engine]
    stop=folder/"stop"
    env=qc_environment()
    env["PATH"]=str(ROOT/".oakley/snakemake/bin")+os.pathsep+env["PATH"] if engine=="snakemake" else env["PATH"]
    env["PYTHONPATH"]=str(ROOT)
    binary=executable(engine)
    cmd=([binary,"run",str(source)] if engine=="nextflow" else
         [binary,"--snakefile",str(source),"--cores","1"])
    if engine=="nextflow" and out==folder/"outputs":
        # Separate Nextflow scratch space from user-created output directories.
        (folder/"managed-work").touch()
        cmd.extend(["-work-dir",str(folder/".nextflow-work")])
    if (folder/"params.json").exists():
        cmd.extend(["-params-file" if engine=="nextflow" else "--configfile", str(folder/"params.json")])
    try:
        with (jobs.HOME/"machine.lock").open("a") as lock:
            while not stop.exists():
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(.5)
            if stop.exists():
                info.update(status="cancelled")
                return
            info.update(status="running")
            write(folder,info)
            child=subprocess.Popen(cmd,cwd=out,env=env,start_new_session=True)
            while child.poll() is None:
                if stop.exists():
                    try:
                        os.killpg(child.pid,signal.SIGTERM)
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid,signal.SIGKILL)
                        child.wait()
                    except ProcessLookupError:
                        pass
                    break
                time.sleep(.4)
            info.update(status="cancelled" if stop.exists() else "failed" if child.returncode else "completed")
    except Exception:
        info.update(status="failed")
        raise
    finally:
        write(folder,info)


if __name__=="__main__":
    action, value = sys.argv[1:]
    if action=="run":
        run(value)
    elif action=="submit":
        study=os.environ.get("OAKLEY_STUDY_ID","")
        if not re.fullmatch("[a-f0-9]{32}",study):
            raise SystemExit("Set OAKLEY_STUDY_ID to the ID of a verified Oakley study.")
        job=jobs.launch(study,Options.model_validate_json(base64.urlsafe_b64decode(value)))
        print(jobs.RUNS/job,flush=True)
        while jobs.status(job) in jobs.ACTIVE:
            time.sleep(2)
        sys.exit(0 if jobs.status(job)=="completed" else 1)
