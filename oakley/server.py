"""API de bureau sur une interface de bouclage, protégée par un jeton de session."""
import csv
import json
import os
import secrets
import shutil
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse

from . import jobs, resources
from .bulk import Study, Options, prepare
from .demos import demo
from .workflow import ROOT

WEB=ROOT/"desktop/web"
TOKEN=os.environ.get("OAKLEY_TOKEN") or secrets.token_urlsafe(32)
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)


@app.middleware("http")
async def protect(req:Request, call_next):
    if req.url.path not in ("/","/ui.css","/ui.js","/advanced.js"):
        if not secrets.compare_digest(req.headers.get("authorization","").encode(),("Bearer "+TOKEN).encode()):
            return JSONResponse({"detail":"Session invalide"}, status_code=403)
    result=await call_next(req)
    result.headers["X-Content-Type-Options"]="nosniff"
    result.headers["Cache-Control"]="no-store"
    result.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    return result


@app.exception_handler(ValueError)
@app.exception_handler(OSError)
async def local_error(request, exc):
    return JSONResponse({"detail":str(exc)},status_code=400)


@app.get("/")
def index():
    return FileResponse(WEB/"index.html")


@app.get("/ui.css")
def styles():
    return FileResponse(WEB/"ui.css")


@app.get("/ui.js")
def javascript():
    return FileResponse(WEB/"ui.js",media_type="application/javascript")


@app.get("/advanced.js")
def advanced():
    return FileResponse(WEB/"advanced.js",media_type="application/javascript")


@app.get("/api/resources")
def catalog():
    return dict(items=resources.listing(),species=resources.SPECIES,libraries=resources.LIBRARIES)


@app.post("/api/resources",status_code=202)
def download_resource(req:resources.Resource):
    return {"id":resources.launch(req)}


@app.post("/api/resources/{key}/cancel")
def cancel_download(key:str):
    return resources.cancel(key)


@app.post("/api/resources/{key}/sheet")
def sheet(key:str,rows:dict[str,tuple[str,str,str]]):
    return {"samples_csv":resources.sample_sheet(key,rows)}


@app.get("/api/resources/{key}/file")
def network_file(key:str):
    folder=resources.directory(key)
    rec=json.loads((folder/"status.json").read_text())
    if rec["state"]!="completed" or rec["request"]["kind"]!="string":
        raise HTTPException(404,"Réseau indisponible")
    return FileResponse(folder/"network.tsv",filename="STRING-network.tsv")


@app.get("/api/home")
def home():
    return {**jobs.listing(),"free":round(shutil.disk_usage(ROOT).free/2**30,1),
            "location":str(jobs.RUNS),"public":(ROOT/".oakley/pasilla/samples.csv").exists()}


@app.get("/api/demo")
def example(public:bool=False,extended:bool=False):
    return demo(public,extended)


@app.post("/api/inspect")
def inspect(spec:Study):
    with tempfile.TemporaryDirectory(dir=jobs.HOME) as tmp:
        mode={"matrix":"explore","bam":"counts","fastq":"qc"}[spec.source]
        data=prepare(spec,mode,Path(tmp))
        return {"samples":[dict(id=s.sample_id,group=s.group,replicate=s.replicate,batch=s.batch) for s in data.samples],
                "warnings":data.warnings}


@app.post("/api/studies")
def save(spec:Study):
    inspect(spec)
    return {"id":jobs.create(spec)}


@app.post("/api/studies/{key}/launch",status_code=202)
def launch(key:str, options:Options):
    return {"id":jobs.launch(key,options)}


@app.post("/api/jobs/{key}/cancel")
def cancel(key:str):
    jobs.cancel(key)
    return {"status":jobs.status(key)}


def files(folder):
    for base,dirs,names in os.walk(folder):
        dirs[:]=[d for d in dirs if not d.startswith(".") and d not in ("inputs","work","reference")]
        for name in sorted(names):
            src=Path(base)/name
            if (not name.startswith(".") and not src.is_symlink() and src.is_file()
                    and src.resolve().is_relative_to(folder.resolve())):
                yield str(src.relative_to(folder)),src


@app.get("/api/jobs/{key}")
def detail(key:str):
    state=jobs.status(key)
    folder=jobs.RUNS/key
    output=folder/"results"
    logs=[]
    steps=[]
    for p in (folder/"runner.log", folder/"qc/workflow.log",output/"workflow.log"):
        if p.exists():
            logs.append(jobs.tail(p))
    for p in (folder/"qc/trace.tsv",output/"trace.tsv"):
        if p.exists():
            with p.open() as stream:
                steps.extend(dict(name=r.get("name"),status=r.get("status"),duration=r.get("duration"))
                             for r in csv.DictReader(stream,delimiter="\t"))
    data={"state":state,"steps":steps,"log":"\n".join(logs),"files":[],"path":str(folder)}
    if state not in jobs.ACTIVE:
        data["files"]=[dict(name=name,size=p.stat().st_size) for name,p in files(folder)]
    if state=="completed":
        data["run"]=json.loads((output/"run.json").read_text())
        summary=output/"analysis/summary.json"
        if summary.exists():
            data["stats"]=json.loads(summary.read_text())
    return data


@app.get("/api/jobs/{key}/file")
def download(key:str, name:str):
    jobs.status(key)
    path=dict(files(jobs.RUNS/key)).get(name)
    if not path:
        raise HTTPException(404,"Fichier indisponible")
    return FileResponse(path,filename=path.name)


@app.get("/api/jobs/{key}/genes")
def genes(key:str, contrast:int=Query(1,ge=1), search:str="",offset:int=Query(0,ge=0)):
    if jobs.status(key)!="completed":
        raise ValueError("Résultats indisponibles")
    path=jobs.RUNS/key/"results/analysis"/f"DEG-{contrast}.tsv"
    result=[]
    matched=0
    with path.open() as stream:
        for row in csv.DictReader(stream,delimiter="\t"):
            if search.casefold() in row["gene_id"].casefold() or search.casefold() in row.get("symbol","").casefold():
                if offset<=matched<offset+50:
                    result.append(row)
                matched+=1
    return {"rows":result,"total":matched}


if __name__=="__main__":
    jobs.init()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        class LocalServer(uvicorn.Server):
            async def startup(self,sockets=None):
                await super().startup(sockets)
                print(port,flush=True)
        LocalServer(uvicorn.Config(app,access_log=False,log_level="warning")).run(sockets=[sock])
