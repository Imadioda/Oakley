"""Read-only local checks, run on demand outside the HTTP request."""
import hashlib
from importlib import metadata
import os
import platform
import re
import shutil
import subprocess

from . import jobs, studio
from .workflow import ROOT


def command(args):
    env={**os.environ,"R_LIBS_USER":str(ROOT/".oakley/R")}
    env.pop("OAKLEY_TOKEN",None)
    try:
        proc=subprocess.run(args,env=env,capture_output=True,timeout=12,check=True,
                            text=True,errors="replace",stdin=subprocess.DEVNULL)
        return (proc.stdout+proc.stderr).strip()
    except (OSError,subprocess.SubprocessError):
        return ""


def verified(binary, script):
    try:
        expected=re.search(r"^digest=([a-f0-9]{64})$",script.read_text(),re.M)
        if not expected:
            return False
        digest=hashlib.sha256()
        with binary.open("rb") as stream:
            while chunk:=stream.read(1024*1024):
                digest.update(chunk)
        return digest.hexdigest()==expected[1]
    except OSError:
        return False


def inspect():
    checks=[]
    def record(label,ok,detail="",group="tools"):
        checks.append(dict(label=label,ok=bool(ok),detail=detail,group=group))

    tools=studio.diagnostics()
    version=(ROOT/".nextflow-version").read_text().strip()
    binary=ROOT/".oakley/bin"/("nextflow-"+version)
    record("Nextflow",tools.pop("nextflow",None) and verified(binary,ROOT/"scripts/setup.sh"),
           version+" · SHA-256","setup")
    java=tools.pop("java",None)
    match=re.search(r'version "([^"]+)"',command([java,"-version"]) if java else "")
    record("Java",match,match[1] if match else "")
    python_issues=[]
    for line in (ROOT/"requirements.txt").read_text().splitlines():
        if "==" not in line or line.startswith("#"):
            continue
        name,pin=line.strip().split("==")
        try:
            if metadata.version(name)==pin:
                continue
        except metadata.PackageNotFoundError:
            pass
        python_issues.append(line)
    record("Python",not python_issues,", ".join(python_issues) or platform.python_version(),"setup")
    r=tools.pop("Rscript",None)
    packages=["DESeq2","edgeR","limma","fgsea","tximport","WGCNA","jsonlite","statmod"]
    expr='cat("Rscript",as.character(getRversion()),"\\n"); for(p in commandArgs(TRUE)) try(cat(p,as.character(packageVersion(p)),"\\n"),silent=TRUE)'
    report=command([r,"--vanilla","-e",expr,*packages]) if r else ""
    versions=dict(re.findall(r"^(\w+) ([\d.-]+)",report,re.M))
    for name in ["Rscript",*packages]:
        record(name,name in versions,versions.get(name,""),"R")
    for name,path in tools.items():
        record(name,path,path or "",{"snakemake":"snakemake","multiqc":"qc"}.get(name,"tools"))
    browser=shutil.which("chromium") or shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    record("Chrome / Chromium · PDF",os.access(browser,os.X_OK),"","pdf")
    return {"checks":checks,"free":shutil.disk_usage(jobs.HOME).free,"root":str(ROOT),
            "managed":(ROOT/".oakley/runtime/conda-meta/history").is_file()}

