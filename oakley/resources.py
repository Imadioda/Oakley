"""Public catalogs. Only provider-specific identifiers cross the network."""
import csv
import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode

from pydantic import Field, model_validator
from . import jobs
from .models import Model, Text
from .extensions import digest, readtext
from .workflow import ROOT

SPECIES={"homo_sapiens":"GRCh38","mus_musculus":"GRCm39","drosophila_melanogaster":"BDGP6.46",
         "caenorhabditis_elegans":"WBcel235","saccharomyces_cerevisiae":"R64-1-1"}
# Only infer an NCBI taxon from a complete, unambiguous scientific name.
TAXA = {"homo_sapiens": 9606, "mus_musculus": 10090, "drosophila_melanogaster": 7227,
        "caenorhabditis_elegans": 6239, "saccharomyces_cerevisiae": 4932}


def taxon(organism):
    return TAXA.get("_".join(organism.casefold().replace("_", " ").split()))


LIBRARIES=["GO_Biological_Process_2025","GO_Cellular_Component_2025",
           "GO_Molecular_Function_2025","KEGG_2021_Human","Reactome_Pathways_2024"]
RESERVE=2**30

class Resource(Model):
    kind: Literal["geo","reads","reference","pathways","string"]
    accession: Text
    filename: str = ""
    release: int = Field(default=113,ge=110,le=116)
    cdna: bool = False
    annotation_only: bool = False
    species: int | None = Field(default=None,ge=1,le=99999999)
    organism: str = ""
    score: int = Field(default=700,ge=0,le=1000)
    consent: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.kind=="reads":
            codes=self.accession.upper().replace(","," ").split()
            if len(codes)>24 or len(set(codes))!=len(codes) or any(
                    not re.fullmatch(r"[SED]RR\d{5,12}",n) for n in codes):
                raise ValueError("Indiquez 1 à 24 identifiants SRR, ERR ou DRR distincts.")
            self.accession=" ".join(codes)
        if self.kind=="geo":
            self.accession=self.accession.upper()
            if not re.fullmatch(r"GSE\d{3,10}",self.accession):
                raise ValueError("Identifiant GEO de type GSE attendu.")
            if self.filename and not re.fullmatch(r"[\w.-]+\.(?:csv|tsv|txt)(?:\.gz)?",self.filename,re.I):
                raise ValueError("Nom de matrice CSV, TSV ou TXT attendu.")
        if self.kind=="pathways" and self.accession not in LIBRARIES:
            raise ValueError("Collection inconnue.")
        if self.kind=="reference" and self.accession not in SPECIES:
            raise ValueError("Organisme inconnu.")
        if self.kind=="string":
            if self.species is None:
                raise ValueError("Indiquez le taxon NCBI avant l’envoi à STRING.")
            known = taxon(self.organism)
            if known and self.species != known:
                raise ValueError(f"Taxon incompatible avec {self.organism}. Taxon attendu : {known}.")
            ids=list(dict.fromkeys(self.accession.replace(","," ").split()))
            if not self.consent or not 2<=len(ids)<=100 or any(not re.fullmatch(r"[\w.-]{1,80}",x) for x in ids):
                raise ValueError("Confirmez l’envoi à STRING de 2 à 100 identifiants distincts.")
            self.accession=" ".join(ids)
        return self


def check_cancelled(folder):
    if (folder/".cancel").exists():
        raise InterruptedError("Import annulé.")


def cancel(key):
    folder=directory(key)
    record=json.loads((folder/"status.json").read_text())
    if record["state"] in ("running","queued"):
        (folder/".cancel").touch()
    return {"id":key}


def fetch(url, dest, limit=64*2**20, expected=None, md5=None):
    """Bound downloads before writing. Leave partial files out of the catalog."""
    check_cancelled(dest.parent)
    cap=min(shutil.disk_usage(dest.parent).free-RESERVE,limit)
    if cap<=0 or (expected is not None and expected>cap):
        raise ValueError("Espace disque insuffisant ou téléchargement trop volumineux. Réserve de 1 Gio.")
    # ENA serves public read files over HTTP. Require both checks from the HTTPS record.
    ena=url.startswith("http://ftp.sra.ebi.ac.uk/vol1/fastq/")
    if ena and (not md5 or not expected):raise ValueError("Empreinte ENA absente.")
    cmd=["curl","-q","--fail","--silent","--show-error","--proto","=http" if ena else "=https","--proto-redir","=https",
         "--location","--max-redirs","3","--connect-timeout","15","--speed-limit","1024","--speed-time","30","--max-time","1800","--",url]
    temp=dest.with_name(dest.name+".part")
    size=0
    check=hashlib.md5(usedforsecurity=False)
    try:
        with subprocess.Popen(cmd,stdout=subprocess.PIPE) as p,temp.open("wb") as stream:
            try:
                for chunk in iter(lambda:p.stdout.read(1024*1024),b""):
                    check_cancelled(dest.parent)
                    size+=len(chunk)
                    if size>cap or (size%(16*2**20)==0 and shutil.disk_usage(dest.parent).free<RESERVE):raise ValueError("Limite de téléchargement atteinte.")
                    check.update(chunk)
                    stream.write(chunk)
            except BaseException:
                p.kill()
                raise
            if p.wait() or not size:
                raise ValueError(f"Téléchargement impossible pour {dest.name}. Vérifier la disponibilité du fournisseur.")
        if (expected is not None and size!=expected) or (md5 and check.hexdigest()!=md5.lower()):
            raise ValueError("Taille ou empreinte du fichier incorrecte.")
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    return dest


def geo_file(accession, filename, listing):
    names=sorted(set(re.findall(r'href="([\w.-]+\.(?:csv|tsv|txt)(?:\.gz)?)"',listing,re.I)))
    if filename and filename in names:return filename
    counts=[n for n in names if re.search(r"count|raw",n,re.I) and not re.search("norm|tpm|fpkm",n,re.I)]
    if not filename and len(counts)==1:return counts[0]
    raise ValueError(f"{accession} · préciser le nom exact de la matrice brute parmi "+(", ".join(names[:20]) or "aucune matrice compatible"))


def convert_matrix(path, target):
    with readtext(path) as src,target.open("x") as output:
        reader=csv.reader(src,delimiter="," if ".csv" in path.name.lower() else "\t")
        header=next(reader,[])
        # Some GEO gene tables include a length column between Entrez IDs and samples.
        start=2 if len(header)>1 and header[1].casefold() in ("length","gene_length","genelength") else 1
        columns=header[start:]
        if not columns or len(set(columns))!=len(columns) or any(not n or re.search(r'[\t\r\n"]',n) for n in columns):
            raise ValueError("En-tête de matrice incompatible.")
        output.write("gene_id\t"+"\t".join(columns)+"\n")
        seen=set()
        for row in reader:
            row=row[:1]+row[start:]
            if len(row)!=len(columns)+1 or not row[0] or row[0] in seen or re.search(r'[\t\r\n"]',row[0]) or any(
                    not v.isascii() or not v.isdecimal() or len(v)>10 or int(v)>2147483647 for v in row[1:]):
                raise ValueError(f"Matrice brute incompatible à la ligne {reader.line_num}.")
            seen.add(row[0])
            if len(seen)%1000==0:check_cancelled(target.parent)
            if len(seen)%1000==0 and shutil.disk_usage(target.parent).free<RESERVE:
                raise ValueError("Espace insuffisant pour extraire la matrice.")
            output.write("\t".join(row)+"\n")
        if not seen:raise ValueError("Matrice vide.")
        return columns


def read_files(row, code):
    if row["run_accession"]!=code:raise ValueError("Accession ENA incohérente.")
    files=row["fastq_ftp"].split(";")
    sizes=row["fastq_bytes"].split(";")
    hashes=row["fastq_md5"].split(";")
    if len(files)!={"SINGLE":1,"PAIRED":2}.get(row["library_layout"]) or len(files)!=len(hashes) or len(files)!=len(sizes):
        raise ValueError("FASTQ ENA indisponibles ou disposition de lectures non prise en charge.")
    for i,(path,size,md5) in enumerate(zip(files,sizes,hashes),1):
        suffix=f"_{i}" if len(files)==2 else ""
        if not re.fullmatch(r"ftp\.sra\.ebi\.ac\.uk/vol1/fastq/[\w/]+/"+code+suffix+r"\.fastq\.gz",path) or not re.fullmatch("[a-fA-F0-9]{32}",md5):
            raise ValueError("Fichier ENA ou empreinte inattendus.")
        yield "http://"+path,int(size),md5


def retrieve(req, folder):
    links=[]
    result={"files":{},"sources":links}
    def get(url,name,**kwargs):
        links.append(url)
        print(name,flush=True)
        return fetch(url,folder/name,**kwargs)
    code=req.accession
    if req.kind=="reads":
        samples={}
        for run in code.split():
            params=urlencode(dict(accession=run,result="read_run",fields="run_accession,fastq_ftp,fastq_md5,fastq_bytes,scientific_name,library_layout",format="json"),safe=",")
            meta=json.loads(get("https://www.ebi.ac.uk/ena/portal/api/filereport?"+params,run+".json").read_text())
            if len(meta)!=1:raise ValueError(f"Run indisponible sur ENA · {run}")
            org=meta[0]["scientific_name"]
            if result.setdefault("organism",org)!=org:raise ValueError("Plusieurs organismes dans le même import.")
            samples[run]=[]
            for url,size,md5 in read_files(meta[0],run):
                f=get(url,url.split("/")[-1],expected=size,md5=md5,limit=20*2**30)
                samples[run].append(str(f))
        result["samples"]=samples
    elif req.kind=="geo":
        prefix="https://ftp.ncbi.nlm.nih.gov/geo/series/"+code[:-3]+"nnn/"+code+"/suppl/"
        filename=geo_file(code,req.filename,get(prefix,"listing.html").read_text())
        src=get(prefix+filename,filename,limit=512*2**20)
        target=folder/"oakley-counts.tsv"
        if target==src:raise ValueError("Nom de matrice réservé.")
        result["samples"]={k:[] for k in convert_matrix(src,target)}
        result["files"]["matrix"]=str(target)
    elif req.kind=="reference":
        version=req.release
        assembly=SPECIES[code]
        base=f"https://ftp.ensembl.org/pub/release-{version}"
        stem=code.capitalize()+"."+assembly
        paths={"annotation":f"gtf/{code}/{stem}.{version}.gtf.gz"}
        if not req.annotation_only:paths["fasta"]=f"fasta/{code}/dna/{stem}.dna.toplevel.fa.gz"
        if req.cdna:paths["transcriptome"]=f"fasta/{code}/cdna/{stem}.cdna.all.fa.gz"
        result.update(organism=code.replace("_"," ").capitalize(),assembly=assembly,version=f"Ensembl {version}")
        for key,path in paths.items():
            f=get(base+"/"+path,path.split("/")[-1],limit=3*2**30)
            with gzip.open(f,"rb") as stream:
                header=stream.readline()
                if not header.startswith(b"#" if key=="annotation" else b">") and not (key=="annotation" and len(header.split(b"\t"))==9):
                    raise ValueError("Format Ensembl inattendu.")
                while stream.read(1024*1024):check_cancelled(folder)
            result["files"][key]=str(f)
    elif req.kind=="pathways":
        f=get("https://maayanlab.cloud/Enrichr/geneSetLibrary?mode=text&libraryName="+code,code+".gmt")
        if any(len(row.strip("\n").split("\t"))<3 for row in f.open()):
            raise ValueError("Format GMT inattendu.")
        result["files"]["gmt"]=str(f)
    else:
        def string(endpoint,ids,**kw):
            params=urlencode(dict(identifiers="\r".join(ids),species=req.species,caller_identity="oakley_rnaseq",**kw))
            return get("https://string-db.org/api/tsv/"+endpoint+"?"+params,endpoint+".tsv")
        ids=code.split()
        mapping=string("get_string_ids",ids,limit=1,echo_query=1)
        with mapping.open() as stream:
            resolved=list(dict.fromkeys(r["stringId"] for r in csv.DictReader(stream,delimiter="\t")))
        if len(resolved)<2:raise ValueError("Moins de deux identifiants reconnus par STRING.")
        time.sleep(1)
        edges=string("network",resolved,required_score=req.score,add_nodes=0)
        with edges.open() as stream:
            rows=csv.DictReader(stream,delimiter="\t")
            if not {"preferredName_A","preferredName_B","score"}.issubset(rows.fieldnames or []):
                raise ValueError("Réponse de STRING invalide.")
            result["edges"]=[[r["preferredName_A"],r["preferredName_B"],float(r["score"])] for r in rows]
        result["mapped"]=len(resolved)
        result["files"]["network"]=str(edges)
    result["hashes"]={f.name:digest(f) for f in folder.iterdir() if f.is_file() and f.name not in ("status.json","worker.log")}
    return result


def directory(key):
    if not re.fullmatch("[a-f0-9]{32}",key):raise ValueError("Ressource invalide.")
    return jobs.HOME/"resources"/key


def write(folder, record):
    tmp=folder/"status.tmp"
    tmp.write_text(json.dumps(record,ensure_ascii=False))
    tmp.replace(folder/"status.json")


def listing():
    records=[]
    for f in (jobs.HOME/"resources").glob("*/status.json"):
        rec=json.loads(f.read_text())
        if rec["state"] in ("running","queued"):
            try:os.kill(rec.get("pid",0),0)
            except ProcessLookupError:
                rec.update(state="failed",error="Import interrompu.")
            rec["progress"]=jobs.tail(f.parent/"worker.log").splitlines()[-1:] or []
            rec["bytes"]=0
            for path in f.parent.iterdir():
                try:rec["bytes"]+=path.stat().st_size
                except FileNotFoundError:pass
        records.append(rec)
    return sorted(records,key=lambda r:r["created"],reverse=True)


def cache_key(request):
    # Older non-STRING entries recorded the unused default human taxon.
    values = dict(request)
    values.pop("organism", None)
    if values["kind"] != "string":
        values.pop("species", None)
    return values


def launch(req):
    key_fields = cache_key(req.model_dump())
    for rec in listing():
        if cache_key(rec["request"]) == key_fields and rec["state"] in ("running","queued","completed"):
            paths=list(rec.get("files",{}).values())+[f for row in rec.get("samples",{}).values() for f in row]
            if all(Path(f).is_file() for f in paths):return rec["id"]
    key=uuid.uuid4().hex
    folder=directory(key)
    folder.mkdir(parents=True)
    record=dict(id=key,request=req.model_dump(),state="queued",created=time.time())
    write(folder,record)
    with (folder/"worker.log").open("w") as log:
        proc=subprocess.Popen([sys.executable,"-u","-m","oakley.resources",key],cwd=ROOT,
            stdout=log,stderr=subprocess.STDOUT,start_new_session=True,
            env={k:v for k,v in os.environ.items() if k!="OAKLEY_TOKEN"})
        threading.Thread(target=proc.wait,daemon=True).start()
    return key


def sample_sheet(key, assignments):
    folder=directory(key)
    rec=json.loads((folder/"status.json").read_text())
    samples=rec.get("samples",{})
    if not samples or set(samples)!=set(assignments):raise ValueError("Liste d’échantillons incohérente.")
    if any(not group.strip() or not rep.strip() for group,rep,batch in assignments.values()):
        raise ValueError("Renseigner groupe et réplicat pour chaque ligne.")
    path=folder/("samples-"+uuid.uuid4().hex+".csv")
    with path.open("x",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(["sample_id","group","replicate","batch"]+(["fastq_r1","fastq_r2"] if rec["request"]["kind"]=="reads" else []))
        for sample,files in samples.items():
            group,rep,batch=assignments[sample]
            writer.writerow([sample,group,rep,batch]+(files+[""]*(2-len(files)) if files else []))
    return str(path)


if __name__=="__main__":
    folder=directory(sys.argv[1])
    record=json.loads((folder/"status.json").read_text())
    record["pid"]=os.getpid()
    write(folder,record)
    try:
        with (folder.parent/"download.lock").open("a") as lock:
            while True:
                check_cancelled(folder)
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:time.sleep(.5)
            record["state"]="running"
            write(folder,record)
            result=retrieve(Resource(**record["request"]),folder)
            check_cancelled(folder)
            record.update(result,state="completed")
    except Exception as exc:
        record.update(state="cancelled" if isinstance(exc,InterruptedError) else "failed",error=str(exc))
        for path in folder.iterdir():
            if path.name not in ("worker.log","status.json"):path.unlink(missing_ok=True)
    write(folder,record)
