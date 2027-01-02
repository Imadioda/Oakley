"""Per-installation preferences, local library switching and release notifications."""
from functools import lru_cache
import json
import re
import threading
from typing import Literal
from urllib.request import Request, urlopen
import uuid

from fastapi import APIRouter
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from . import jobs, library, tasks

VERSION = "5.1.0"
router = APIRouter()
lock = threading.Lock()


class Preferences(BaseModel):
    language: Literal["fr","en"] = "fr"
    theme: Literal["light","dark","system"] = "light"
    updates: bool = False


class Backup(BaseModel):
    path: str
    include_inputs: bool = False
    trusted: bool = False


def settings():
    try:
        return Preferences.model_validate_json((jobs.BASE/".preferences.json").read_text()).model_dump()
    except (OSError,ValueError):
        return Preferences().model_dump()


def atomic_save(name,text):
    jobs.BASE.mkdir(parents=True,exist_ok=True)
    file=jobs.BASE/("."+uuid.uuid4().hex)
    file.write_text(text)
    file.replace(jobs.BASE/name)


@router.get("/api/preferences")
def get():
    libraries=[{"key":"","path":str(jobs.BASE)}]
    for folder in sorted((jobs.BASE/"restored").glob("*"),key=lambda p:p.stat().st_mtime,reverse=True):
        if re.fullmatch("[0-9a-f]{32}",folder.name) and (folder/"history.sqlite").is_file() and folder.resolve()==folder:
            libraries.append({"key":folder.name,"path":str(folder)})
    return {**settings(),"version":VERSION,"libraries":libraries,"current":str(jobs.HOME),
            "next":str(jobs.selected_library())}


@router.post("/api/preferences")
def update(value:Preferences):
    with lock:
        atomic_save(".preferences.json",value.model_dump_json())
    return value


@router.post("/api/library/select")
def select(key:str):
    library.idle()
    if key not in {x["key"] for x in get()["libraries"]}:
        raise ValueError("Bibliothèque inconnue.")
    atomic_save(".active",key)
    return {"restart":True}


@router.post("/api/studio/diagnose",status_code=202)
def diagnose():
    from . import diagnostics
    return tasks.submit(diagnostics.inspect)


@router.post("/api/studio/backup-preview",status_code=202)
def backup_preview(req:Backup):
    return tasks.submit(library.preview,req.path,req.include_inputs)


@router.post("/api/studio/backup",status_code=202)
def backup(req:Backup):
    return tasks.submit(library.archive,req.path,req.include_inputs)


@router.post("/api/studio/restore-library",status_code=202)
def restore(req:Backup):
    if not req.trusted:
        raise ValueError("Confirmez l’origine de la sauvegarde.")
    return tasks.submit(library.restore,req.path)


def version(value):
    return tuple(map(int,(value.lstrip("v").split(".")+["0"])[:3]))


@router.get("/api/releases")
def releases():
    request=Request("https://api.github.com/repos/Imadioda/Oakley/tags?per_page=100",
                    headers={"User-Agent":"Oakley/"+VERSION})
    try:
        with urlopen(request,timeout=8) as response:
            tags=[x["name"] for x in json.loads(response.read(256*1024))
                  if re.fullmatch(r"v\d+\.\d+(?:\.\d+)?",x["name"])]
        latest=max(tags,key=version)
    except (KeyError,ValueError,TypeError,OSError) as exc:
        raise ValueError("GitHub indisponible · GitHub unavailable") from exc
    return {"latest":latest,"available":version(latest)>version(VERSION)}


@lru_cache(maxsize=2)
def translations(web):
    catalog=json.loads((web/"en.json").read_text())
    # Match the shipped static copy only, before any user data is inserted.
    for source,target in catalog.items():
        if any(c in source+target for c in "<>$`'\"\\\r\n"):
            raise ValueError("Invalid UI translation")
    # Group by first character to avoid testing every caption at every boundary.
    groups={}
    for phrase in sorted(catalog,key=len,reverse=True):
        groups.setdefault(phrase[0],[]).append(re.escape(phrase[1:]))
    alternatives=[re.escape(initial)+"(?:"+"|".join(tails)+")" for initial,tails in groups.items()]
    return re.compile(r"(?<![\w-])(?:"+"|".join(alternatives)+r")(?![\w-])"),catalog


@lru_cache(maxsize=40)
def localized(web,name,language):
    source=(web/name).read_text()
    if language=="en":
        pattern,catalog=translations(web)
        source=pattern.sub(lambda m:catalog[m[0]],source)
        source=source.replace('"fr-FR"','"en-GB"').replace('lang="fr"','lang="en"')
    return source


def asset(web,path):
    name=path[1:] or "index.html"
    if name.endswith(".css") or name=="v5.js":
        return FileResponse(web/name)
    prefs=settings()
    text=localized(web,name,prefs["language"])
    if name=="index.html":
        text=text.replace("<html ",f'<html data-mode="{prefs["theme"]}" ',1)
        return Response(text,media_type="text/html")
    return Response(text,media_type="application/javascript")
