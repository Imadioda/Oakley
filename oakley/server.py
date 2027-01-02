"""API de bureau sur une interface de bouclage, protégée par un jeton de session."""
import json
import os
import re
import secrets
import shutil
import socket
import time
import sys
from pathlib import Path

import uvicorn
from starlette.concurrency import run_in_threadpool
from fastapi import Body, FastAPI, Request, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from . import geneview, preferences, interop, studio, tasks, jobs, plans, report, resources, progress, workspace as local_state
from .bulk import Study, Options
from .demos import demo
from .workflow import ROOT

WEB=ROOT/"desktop/web"
TOKEN=os.environ.get("OAKLEY_TOKEN") or secrets.token_urlsafe(32)
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.include_router(studio.router)
app.include_router(interop.router)
app.include_router(preferences.router)


# Only one-time reload credentials reach tab storage. The bearer stays in memory.
# This map and its consumers run on the local server event loop.
reload_tickets = {}


@app.post("/api/session/refresh")
async def refresh_session():
    now=time.monotonic()
    for key,expiry in list(reload_tickets.items()):
        if expiry<=now:
            del reload_tickets[key]
    if len(reload_tickets)>=64:
        del reload_tickets[next(iter(reload_tickets))]
    ticket=secrets.token_urlsafe(32)
    reload_tickets[ticket]=now+3600
    return {"ticket":ticket,"token":TOKEN}


@app.middleware("http")
async def protect(req:Request, call_next):
    if req.url.path not in ("/","/ui.css","/ui.js","/v5.css","/v5.js","/studio.js","/comparison.js","/functional.js","/advanced.js","/workspace.js","/library.js","/editor.js","/drafts.js","/progress.js"):
        if not secrets.compare_digest(req.headers.get("authorization","").encode(),("Bearer "+TOKEN).encode()):
            ticket=req.headers.get("x-oakley-reload","")
            if (req.url.path!="/api/session/refresh" or req.method!="POST"
                    or reload_tickets.pop(ticket,0)<=time.monotonic()):
                return JSONResponse({"detail":"Session invalide"}, status_code=403,
                                    headers={"Cache-Control":"no-store"})
        result=await call_next(req)
    else:
        result=await run_in_threadpool(preferences.asset,WEB,req.url.path)
    result.headers["X-Content-Type-Options"]="nosniff"
    result.headers["Cache-Control"]="no-store"
    result.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    return result


@app.exception_handler(ValueError)
@app.exception_handler(OSError)
async def local_error(request, exc):
    message=str(exc)
    if preferences.settings()["language"]=="en":
        # Only translate known diagnostic sentences. Keep file names untouched.
        _,catalog=preferences.translations(WEB)
        prefix,separator,detail=message.partition(" · ")
        message=". ".join(catalog.get(s,s) for s in prefix.rstrip(".").split(". "))+separator+detail
    return JSONResponse({"detail":message},status_code=400)


@app.get("/")
def index():
    return FileResponse(WEB/"index.html")


@app.get("/ui.css")
def styles():
    return FileResponse(WEB/"ui.css")


@app.get("/ui.js")
def javascript():
    return FileResponse(WEB/"ui.js",media_type="application/javascript")


@app.get("/comparison.js")
def comparison_script():
    return FileResponse(WEB/"comparison.js", media_type="application/javascript")


@app.get("/advanced.js")
def advanced():
    return FileResponse(WEB/"advanced.js",media_type="application/javascript")


@app.get("/progress.js")
def progress_script():
    return FileResponse(WEB/"progress.js", media_type="application/javascript")


@app.get("/drafts.js")
def drafts_script():
    return FileResponse(WEB/"drafts.js", media_type="application/javascript")


@app.get("/api/workspace")
def workspace_state():
    return local_state.load()


@app.post("/api/workspace")
def update_workspace(change: local_state.Change):
    return local_state.save(change)


@app.get("/editor.js")
def editor_script():
    return FileResponse(WEB/"editor.js", media_type="application/javascript")


@app.get("/library.js")
def library_script():
    return FileResponse(WEB/"library.js", media_type="application/javascript")


@app.get("/workspace.js")
def workspace():
    return FileResponse(WEB/"workspace.js",media_type="application/javascript")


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
    library = jobs.listing()
    for study in library["studies"]:
        study["taxon"] = resources.taxon(study["spec"]["organism"])
    return {**library,"free":round(shutil.disk_usage(ROOT).free/2**30,1),
            "location":str(jobs.RUNS),"public":(ROOT/".oakley/pasilla/samples.csv").exists()}


@app.get("/api/demo")
def example(public:bool=False,extended:bool=False):
    return demo(public,extended)


@app.post("/api/inspect")
def inspect(spec:Study, parent_id:str | None=None):
    data, plan = jobs.review(spec)
    differences = []
    if parent_id:
        with jobs.db() as c:
            previous = c.execute("SELECT plan FROM study_versions WHERE study_id=?", (parent_id,)).fetchone()
        if previous:
            differences = plans.changes(json.loads(previous["plan"]), plan)
    return {"matrix_sha256":plan.get("matrix_sha256"), "samples":[dict(id=s.sample_id,group=s.group,replicate=s.replicate,batch=s.batch) for s in data.samples],
            "warnings":data.warnings, "plan_signature":plans.signature(plan), "changes":differences}


@app.post("/api/studio/validate", status_code=202)
def validate_inputs(spec: Study, parent_id: str | None = None):
    return tasks.submit(inspect, spec, parent_id)


@app.post("/api/studies")
def save(spec:Study, plan_signature:str, parent_id:str | None=None):
    return {"id":jobs.create(spec, plan_signature, parent_id)}


@app.post("/api/studio/save-study",status_code=202)
def save_task(spec:Study,plan_signature:str,parent_id:str|None=None):
    return tasks.submit(save,spec,plan_signature,parent_id)


@app.post("/api/studio/budget/{key}",status_code=202)
def budget_task(key:str,options:Options,launch:bool=False):
    return tasks.submit(studio.space,key,options,launch)


@app.post("/api/studio/submit/{key}",status_code=202)
def launch_task(key:str,options:Options):
    return tasks.submit(launch,key,options)


@app.post("/api/studies/{key}/pin")
def pin_study(key: str, pinned: bool = Body(embed=True, strict=True)):
    return {"family": jobs.set_pinned(key, pinned), "pinned": pinned}


@app.get("/api/studies/{key}/samples")
def saved_samples(key: str):
    """Only show a stored plan or a named historical run, never today's CSV."""
    with jobs.db() as c:
        row = c.execute("""SELECT v.plan FROM studies s LEFT JOIN study_versions v
                           ON v.study_id=s.id WHERE s.id=?""", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "Expérience introuvable")
        if row["plan"]:
            return {"samples": json.loads(row["plan"])["samples"], "run": None}
        last = c.execute("""SELECT id FROM jobs WHERE study_id=? AND status='completed'
                            ORDER BY created DESC LIMIT 1""", (key,)).fetchone()
    if last:
        path = jobs.RUNS / last["id"] / "results/manifest.oakley.json"
        if path.is_file():
            document = json.loads(path.read_text(encoding="utf-8"))
            samples = document.get("samples") if isinstance(document, dict) else None
            if isinstance(samples, list):
                return {"samples": samples, "run": last["id"]}
    return {"samples": [], "run": None}


@app.get("/api/templates")
def templates():
    return jobs.pipeline_templates()


@app.post("/api/studies/{key}/check")
def check_pipeline(key: str, options: Options):
    if not options.pipeline:
        raise ValueError("Étapes du pipeline manquantes.")
    _, _, warnings = jobs.check_run(key, options)
    return {"warnings": warnings}


@app.post("/api/studies/{key}/templates")
def save_template(key: str, name: str, options: Options):
    jobs.check_run(key, options)
    return {"id": jobs.save_template(name, options)}


@app.post("/api/studies/{key}/launch",status_code=202)
def launch(key:str, options:Options):
    return {"id":jobs.launch(key,options)}


@app.post("/api/jobs/{key}/resume",status_code=202)
def resume_job(key: str):
    return {"id":jobs.resume(key)}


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


@app.get("/api/activity")
def activity(watch: list[str] = Query(default=[])):
    # Include observed jobs even if the Mac slept during their completion.
    with jobs.db() as conn:
        placeholders = ",".join("?" for _ in watch) or "NULL"
        return [dict(row) for row in conn.execute(f"""
            SELECT id,status FROM jobs
            WHERE status IN ('queued','running','cancelling') OR id IN ({placeholders})
            ORDER BY created""", watch)]


@app.get("/api/jobs/{key}")
def detail(key:str):
    with jobs.db() as conn:
        job = conn.execute("SELECT status,created,started,updated,error FROM jobs WHERE id=?", (key,)).fetchone()
    if not job:
        raise ValueError("Exécution introuvable")
    state = job["status"]
    folder=jobs.RUNS/key
    output=folder/"results"
    logs = {}
    for name in ("runner.log", "qc/workflow.log", "results/workflow.log"):
        path = folder / name
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(folder.resolve()):
            logs[name] = jobs.tail(path)
    log = "\n".join(logs.values())
    tracking, steps = progress.snapshot(folder, job, log)
    data = {"state":state, "steps":steps, "log":log, "logs":list(logs),
            "progress":tracking, "files":[], "path":str(folder)}
    data["resumable"] = state in ("failed","cancelled") and jobs.can_resume(folder)
    if state not in jobs.ACTIVE:
        data["files"]=[dict(name=name,size=p.stat().st_size) for name,p in files(folder)]
    if state=="completed":
        data["run"]=progress.read_record(output/"run.json")
        data["private_summary"]=bool((progress.read_record(folder/"job.json") or {}).get("revision"))
        summary=output/"analysis/summary.json"
        if summary.exists():
            data["stats"]=progress.read_record(summary) or None
    return data


@app.get("/api/jobs/{key}/file")
def download(key:str, name:str):
    state=jobs.status(key)
    if state=="completed" and name=="results/oakley-private.html":
        return Response(report.private_summary(jobs.RUNS/key,preferences.settings()["language"]),
                        media_type="text/html",headers={"Content-Disposition":"attachment; filename=oakley-private.html"})
    path=dict(files(jobs.RUNS/key)).get(name)
    if not path:
        raise HTTPException(404,"Fichier indisponible")
    # Serve a corrected view of historical plots without changing archived files.
    match = re.fullmatch(r"results/volcano-([1-9]\d*)\.svg", name)
    if match:
        table = path.parent / "analysis" / f"DEG-{match[1]}.tsv"
        request = path.parent.parent / "job.json"
        with path.open("rb") as stream:
            legacy = b"data-hits=" not in stream.read(256)
        if legacy and table.is_file() and request.is_file():
            alpha = json.loads(request.read_text())["options"]["alpha"]
            svg, _ = report.volcano_data(table, alpha)
            return Response(svg, media_type="image/svg+xml",
                            headers={"Content-Disposition": f'attachment; filename="{path.name}"'})
    return FileResponse(path,filename=path.name)


def gene_table(key, contrast):
    if jobs.status(key) != "completed":
        raise ValueError("Résultats indisponibles")
    root = jobs.RUNS/key
    path = root/"results/analysis"/f"DEG-{contrast}.tsv"
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise HTTPException(404, "Table de gènes indisponible pour ce contraste.")
    return path


def gene_options(key,search,significant,sort,descending,exact):
    if sort and sort not in geneview.FIELDS:
        raise ValueError("Colonne de tri inconnue.")
    alpha=None
    if significant:
        with jobs.db() as conn:
            row=conn.execute("SELECT options FROM jobs WHERE id=?",(key,)).fetchone()
        alpha=Options.model_validate_json(row["options"]).alpha
    return dict(search=search,alpha=alpha,sort=sort,descending=descending,exact=exact)


@app.get("/api/jobs/{key}/genes")
def genes(key:str,contrast:int=Query(1,ge=1),search:str="",offset:int=Query(0,ge=0),
          significant:bool=False,sort:str="",descending:bool=False,exact:bool=False):
    path=gene_table(key,contrast)
    return geneview.page(path,offset,**gene_options(key,search,significant,sort,descending,exact))


filtered_tsv=geneview.tsv


def gene_download(path,options,name):
    return StreamingResponse(filtered_tsv(path,**options),media_type="text/tab-separated-values",
                             headers={"Content-Disposition":f'attachment; filename="{name}"'})


@app.get("/api/jobs/{key}/genes/file")
def export_genes(key:str,contrast:int=Query(1,ge=1),search:str="",significant:bool=False,
                 sort:str="",descending:bool=False,exact:bool=False):
    path=gene_table(key,contrast)
    return gene_download(path,gene_options(key,search,significant,sort,descending,exact),"oakley-genes.tsv")


@app.post("/api/jobs/{key}/genes/file")
def export_selection(key:str,selected:list[int],contrast:int=Query(1,ge=1),sort:str="",descending:bool=False):
    path=gene_table(key,contrast)
    if not selected or min(selected)<1:
        raise ValueError("Sélection invalide.")
    options=gene_options(key,"",False,sort,descending,False)
    return gene_download(path,dict(options,chosen=set(selected)),"oakley-selected.tsv")


if __name__=="__main__":
    os.umask(0o077)
    jobs.init()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        class LocalServer(uvicorn.Server):
            async def startup(self,sockets=None):
                await super().startup(sockets)
                print(port,flush=True)
        LocalServer(uvicorn.Config(app,access_log=False,log_level="warning")).run(sockets=[sock])
