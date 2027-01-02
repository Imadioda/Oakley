"""Versioned, offline library snapshots. Restore only to a new directory."""
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tempfile
import time
import uuid
import zipfile

from . import jobs, plans
from .bulk import Study
from .extensions import digest
from .importer import load_experiment, read_samples, verify_manifest


def idle():
    if any(row["status"] in jobs.ACTIVE for row in jobs.listing()["jobs"]):
        raise ValueError("Attendez la fin des analyses avant de transférer la bibliothèque.")
    for kind in ("resources","native"):
        for record in (jobs.HOME/kind).glob("*/status.json"):
            if json.loads(record.read_text()).get("state" if kind=="resources" else "status") in (*jobs.ACTIVE,"downloading"):
                raise ValueError("Une tâche est en cours.")


def external_inputs():
    paths=set()
    alignments={}
    for item in jobs.listing()["studies"]:
        s=Study.model_validate(item["spec"])
        for name in (s.samples_csv,s.matrix,s.annotation,s.fasta,s.gmt,
                     s.analysis.transcriptome,s.analysis.gene_map,s.analysis.exon_table):
            if name:
                paths.add(Path(name).expanduser().absolute())
        if s.source=="fastq":
            csv_file=Path(s.samples_csv).expanduser().resolve(strict=True)
            for sample in read_samples(csv_file):
                for name in (sample.fastq_r1,sample.fastq_r2):
                    if name:
                        paths.add((csv_file.parent/name).resolve(strict=True))
        if s.source=="bam":
            folder=Path(s.bam_dir).resolve(strict=True)
            manifest=verify_manifest(folder/"manifest.oakley.json")
            paths.update(f.path for f in manifest.files if f.role!="experiment")
            if not folder.is_relative_to(jobs.HOME) and folder not in alignments:
                alignments[folder]=Path("transferred")/uuid.uuid4().hex
                paths.update([folder/"manifest.oakley.json",folder/"run.json"])
                paths.update(Path(p) for p in plans.input_hashes(s,manifest))
    return [p for p in paths if not p.is_relative_to(jobs.HOME)],alignments


def inventory(include_inputs=False):
    """Only prune known Oakley locations. A name inside a delivery is user data."""
    idle()
    external,alignments=external_inputs() if include_inputs else ([],{})
    excluded={}
    entries=[]
    def on_error(error):
        raise error
    for base,dirs,files in os.walk(jobs.HOME,onerror=on_error):
        root=Path(base)
        parts=root.relative_to(jobs.HOME).parts
        dirs.sort()
        file_names=set(files)
        for name in sorted(dirs+files):
            path=root/name
            reason=None
            if path.is_symlink():
                reason="links"
            elif name.startswith("."):
                reason="hidden"
            elif not parts and name in {"restored","history.sqlite","history.sqlite-journal",
                                        "history.sqlite-shm","history.sqlite-wal","machine.lock"}:
                reason="internal"
            elif (len(parts)==3 and parts[0]=="runs" and parts[2] in ("qc","results")
                  and name in ("inputs","work") and name in dirs):
                reason="cache"
            elif (len(parts)==3 and parts[0]=="native" and parts[2]=="outputs" and name=="work"
                  and (root/".nextflow").is_dir() and (root/"main.nf").is_file()
                  and not (root.parent/"managed-work").exists()):
                reason="cache"
            if reason:
                excluded.setdefault(reason,[]).append(path.relative_to(jobs.HOME).as_posix())
                if name in dirs:
                    dirs.remove(name)
            elif name in file_names:
                if not path.is_file():
                    raise ValueError(f"Fichier indisponible · {path}")
                entries.append(path)
    return entries,external,alignments,excluded


def preview(destination, include_inputs=False):
    folder=destination_folder(destination)
    entries,external,_,excluded=inventory(include_inputs)
    size=sum(p.stat().st_size for p in [jobs.HOME/"history.sqlite",*entries,*external])
    return {"size":size,"free":shutil.disk_usage(folder).free,"count":1+len(entries)+len(external),
            "excluded":{k:len(v) for k,v in excluded.items()},
            "examples":[name for names in excluded.values() for name in names[:4]]}


def destination_folder(destination):
    folder=Path(destination).expanduser().resolve(strict=True)
    if not folder.is_dir() or folder.is_relative_to(jobs.HOME):
        raise ValueError("Choisissez un dossier en dehors de la bibliothèque.")
    return folder


def archive(destination, include_inputs=False):
    folder=destination_folder(destination)
    entries,external,alignments,excluded=inventory(include_inputs)
    required=sum(p.stat().st_size for p in [jobs.HOME/"history.sqlite",*entries,*external])
    if required+1024**2>shutil.disk_usage(folder).free:
        raise ValueError("Espace disque insuffisant.")
    name=f"Oakley-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.zip"
    target=folder/name
    index={"version":1,"home":str(jobs.HOME),"files":{},"sources":{}}
    index["excluded"]=excluded
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp=Path(temp)
        with jobs.db() as source, sqlite3.connect(tmp/"history.sqlite") as db:
            source.backup(db)
        db.close()
        os.close(os.open(tmp/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600))
        with zipfile.ZipFile(tmp/name,"w",allowZip64=True) as z:
            def add(path,member):
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Fichier indisponible · "+str(path))
                h=hashlib.sha256()
                with path.open("rb") as src, z.open(member,"w",force_zip64=True) as out:
                    while chunk:=src.read(1024*1024):
                        h.update(chunk)
                        out.write(chunk)
                index["files"][member]=h.hexdigest()
            add(tmp/"history.sqlite","history.sqlite")
            for path in entries:
                add(path,path.relative_to(jobs.HOME).as_posix())
            for path in sorted(external):
                member=f"transferred/{uuid.uuid4().hex}/{path.name}"
                for root,member_root in alignments.items():
                    if path.is_relative_to(root):
                        member=(member_root/path.relative_to(root)).as_posix()
                        break
                index["sources"][str(path)]=member
                index["sources"][str(path.resolve())]=member
                add(path,member)
            idle()
            data=json.dumps(index,ensure_ascii=False).encode()
            if len(data)>32*1024**2:
                raise ValueError("Inventaire trop volumineux.")
            z.writestr("oakley-backup.json",data)
        os.link(tmp/name,target)
    return {"path":str(target),"count":len(index["files"]),"excluded":sum(map(len,excluded.values()))}


def relocate(home,index):
    old=index["home"]
    paths={k:str(home/v) for k,v in index["sources"].items()}
    for source,target in list(paths.items()):
        if Path(source).name=="manifest.oakley.json":
            paths[str(Path(source).parent)]=str(Path(target).parent)
    def move(value):
        if isinstance(value,str):
            if value.startswith(old+"/"):
                return str(home)+value[len(old):]
            return paths.get(value,value)
        if isinstance(value,dict):
            return {move(k):move(v) for k,v in value.items()}
        if isinstance(value,list):
            return [move(x) for x in value]
        return value

    relocated={}
    db=sqlite3.connect(home/"history.sqlite")
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok" or db.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view')").fetchone():
            raise ValueError("Base de données invalide.")
        if db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling')").fetchone():
            raise ValueError("Sauvegarde incomplète.")
        for key,payload in db.execute("SELECT id,spec FROM studies").fetchall():
            spec=move(json.loads(payload))
            row=db.execute("SELECT plan FROM study_versions WHERE study_id=?",(key,)).fetchone()
            if row:
                plan=move(json.loads(row[0]))
                is_bam=spec.get("source")=="bam"
                if is_bam or spec.get("source")=="fastq":
                    sheet=Path(plan["source"]["csv"])
                    if sheet.resolve().is_relative_to(home) and sheet.is_file():
                        old_sheet=Path(json.loads(row[0])["source"]["csv"])
                        if digest(sheet)!=plan["source"]["sha256"]:
                            raise ValueError("Le CSV de la version a changé depuis sa validation.")
                        with sheet.open(encoding="utf-8-sig",newline="") as src:
                            records=list(csv.reader(src))
                        for col,field in enumerate(records[0]):
                            if field.strip() in ("fastq_r1","fastq_r2"):
                                for entry in records[1:]:
                                    if entry and entry[col]:
                                        entry[col]=move(os.path.normpath(old_sheet.parent/entry[col]))
                        sheet=home/"sheets"/(uuid.uuid4().hex+".csv")
                        sheet.parent.mkdir(exist_ok=True)
                        with sheet.open("x",newline="") as dst:
                            csv.writer(dst).writerows(records)
                        if is_bam:
                            folder=Path(spec["bam_dir"]).resolve()
                            if not folder.is_relative_to(home):
                                raise ValueError("Alignement externe manquant.")
                            if folder not in relocated:
                                source=folder/"manifest.oakley.json"
                                if digest(source)!=plan["source"]["alignment_sha256"]:
                                    raise ValueError("Manifeste modifié.")
                                raw=json.loads(source.read_text())
                                refs={f["role"]:move(f["path"]) for f in raw["files"]}
                                config=home/"sheets"/(uuid.uuid4().hex+".json")
                                config.write_text(json.dumps({**raw["experiment"],"samples_csv":str(sheet),
                                                        "annotation":refs["annotation"],"fasta":refs["fasta"]}))
                                manifest=load_experiment(config)
                                source.write_text(manifest.model_dump_json(indent=2))
                                relocated[folder]=manifest
                            manifest=relocated[folder]
                            plan["source"]=plans.fingerprint(Study.model_validate(spec))
                            plan["samples"]=[s.model_dump(mode="json") for s in manifest.samples]
                        else:
                            spec["samples_csv"]=plan["source"]["csv"]=str(sheet)
                            plan["source"]["sha256"]=digest(sheet)
                            plan["samples"]=[s.model_dump(mode="json") for s in read_samples(sheet)]
                db.execute("UPDATE study_versions SET plan=? WHERE study_id=?",(json.dumps(plan),key))
            db.execute("UPDATE studies SET spec=? WHERE id=?",(json.dumps(spec),key))
        for key,payload in db.execute("SELECT key,payload FROM workspace_state").fetchall():
            db.execute("UPDATE workspace_state SET payload=? WHERE key=?",(json.dumps(move(json.loads(payload))),key))
        db.commit()
    finally:
        db.close()
    for kind in ("native","resources"):
        for p in (home/kind).glob("*/status.json"):
            p.write_text(json.dumps(move(json.loads(p.read_text()))))


def restore(source):
    idle()
    key=uuid.uuid4().hex
    new=jobs.BASE/"restored"/key
    new.mkdir(mode=0o700,parents=True)
    try:
        with zipfile.ZipFile(Path(source).expanduser()) as z:
            entries=z.infolist()
            if sum(i.file_size for i in entries)>shutil.disk_usage(new).free-64*1024**2:
                raise ValueError("Espace disque insuffisant.")
            if z.getinfo("oakley-backup.json").file_size>32*1024**2:
                raise ValueError("Inventaire trop volumineux.")
            index=json.loads(z.read("oakley-backup.json"))
            if (index["version"]!=1 or "history.sqlite" not in index["files"] or
                len(entries)!=len(index["files"])+1 or
                not set(index["sources"].values()).issubset(index["files"])):
                raise ValueError("Format de sauvegarde inconnu.")
            for member,expected in index["files"].items():
                name=PurePosixPath(member)
                if (not name.parts or name.is_absolute() or ".." in name.parts or "\\" in member or ":" in member or
                        str(name)!=member or name.parts[0] in ("restored",".active")):
                    raise ValueError("Chemin de sauvegarde interdit.")
                p=new/name
                p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(member) as src,open(p,"xb",opener=lambda path,flags:os.open(path,flags,0o600)) as out:
                    shutil.copyfileobj(src,out)
                if digest(p)!=expected:
                    raise ValueError("Fichier corrompu · "+member)
        relocate(new,index)
        return {"id":key,"path":str(new),"count":len(index["files"])}
    except Exception as exc:
        shutil.rmtree(new,ignore_errors=True)
        raise ValueError(f"Restauration impossible · {exc}") from exc
