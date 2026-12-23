"""RNA-seq analysis configuration and local annotation, independent of WebKit."""
import csv
import gzip
import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field
from .models import Model

class Analysis(Model):
    method: Literal["DESeq2","edgeR","limma-voom"] = "DESeq2"
    factors: list[str] = Field(default_factory=list,max_length=8)
    numeric: list[str] = Field(default_factory=list,max_length=8)
    interaction: str = ""
    level: str = ""
    wgcna: bool = False
    power: int = Field(default=6,ge=1,le=30)
    symbols: bool = False
    gsea: bool = False
    splicing: bool = False
    exon_table: str = ""
    quantifier: Literal["featureCounts","Salmon"] = "featureCounts"
    transcriptome: str = ""
    gene_map: str = ""
    pdf: bool = True


def value(sample, name):
    return sample.covariates.get(name[4:]) if name.startswith("cov_") else getattr(sample,name,None)


def design_rows(study, samples, mode):
    a=study.analysis
    names=a.factors+a.numeric
    if mode=="de":
        if len(set(names))!=len(names):
            raise ValueError("Facteurs et variables numériques doivent être distincts.")
        for name in names:
            if not re.fullmatch(r"(?:dose|duration|tissue|cov_[a-zA-Z0-9_]+)",name):
                raise ValueError("Covariable invalide. Utiliser tissue, dose, duration ou cov_nom.")
            values=[value(s,name) for s in samples]
            if not all(values) or len(set(values))<2:
                raise ValueError(f"{name} doit être renseigné et variable.")
            if name in a.numeric and any(not re.fullmatch(r"[-+]?\d*\.?\d+(?:[Ee][+-]?\d+)?",v) for v in values):
                raise ValueError(f"{name} doit contenir uniquement des nombres.")
        if a.interaction:
            if a.interaction not in a.factors or not a.level:
                raise ValueError("Indiquez le facteur d’interaction et son niveau de comparaison.")
            for c in study.contrasts:
                for group in (c.case,c.control):
                    if sum(s.group==group and value(s,a.interaction)==a.level for s in samples)<2:
                        raise ValueError(f"Interaction non estimable avec réplication pour {group} au niveau choisi.")
        if a.gsea and not study.gmt:
            raise ValueError("GSEA requiert une collection GMT.")
    if mode in ("explore","de") and a.wgcna and len(samples)<15:
        raise ValueError("WGCNA nécessite au moins 15 échantillons dans Oakley.")
    return [dict(key=f"S{i:04d}",sample_id=s.sample_id,group=s.group,batch=s.batch or "",
                 **{n:value(s,n) for n in names if mode=="de"}) for i,s in enumerate(samples,1)]


def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def readtext(path):
    path=Path(path)
    return (gzip.open if path.suffix==".gz" else open)(path,"rt",encoding="utf-8-sig")


def parse_gtf(path, transcripts=False):
    genes={}
    tx={}
    pattern=re.compile(r'(gene_id|gene_name|gene_biotype|gene_type|transcript_id)\s+"([^"]+)"')
    with readtext(path) as stream:
        for line in stream:
            if line.startswith("#"):continue
            row=line.rstrip("\n").split("\t")
            if len(row)!=9 or row[2] not in ("gene","transcript","exon"):continue
            fields=dict(pattern.findall(row[8]))
            gene=fields.get("gene_id")
            if not gene:continue
            if gene not in genes or row[2]=="gene":
                genes[gene]=(fields.get("gene_name",""),fields.get("gene_biotype",fields.get("gene_type","")),row[0])
            if transcripts and "transcript_id" in fields:
                key=re.sub(r"\.\d+$","",fields["transcript_id"])
                if tx.setdefault(key,gene)!=gene:
                    raise ValueError("Transcrit affecté à plusieurs gènes dans le GTF.")
    if not genes:raise ValueError("Aucun gene_id reconnu dans le GTF.")
    return genes,tx


def prepare_annotation(folder, source, salmon=False):
    genes,tx={},{}
    if source:
        if str(source).lower().endswith((".gtf",".gtf.gz")):
            genes,tx=parse_gtf(source,salmon)
        else:
            with readtext(source) as stream:
                for r in csv.DictReader(stream,delimiter="\t"):
                    key=r.get("gene_id")
                    if not key or "symbol" not in r or key in genes:
                        raise ValueError("Table attendue avec gene_id unique et symbol.")
                    genes[key]=(r["symbol"],r.get("biotype",""),r.get("chromosome",""))
            if not genes:raise ValueError("Table d’annotation vide.")
    with (folder/"annotation.tsv").open("w") as stream:
        w=csv.writer(stream,delimiter="\t",lineterminator="\n")
        w.writerow(["gene_id","symbol","biotype","chromosome"])
        for gene,values in genes.items():w.writerow([gene,*values])
    if salmon:
        if not tx:raise ValueError("Salmon requiert des transcript_id et gene_id dans le GTF.")
        with (folder/"tx2gene.tsv").open("w") as stream:
            w=csv.writer(stream,delimiter="\t",lineterminator="\n")
            w.writerow(["transcript_id","gene_id"])
            w.writerows(tx.items())


def annotate(folder, summary):
    with (folder/"annotation.tsv").open() as stream:
        mapping={row["gene_id"]:row for row in csv.DictReader(stream,delimiter="\t")}
    if not mapping:return
    covered=0
    with (folder/"counts.tsv").open() as inp,(folder/"analysis/genes.tsv").open("w") as out:
        next(inp)
        w=csv.writer(out,delimiter="\t",lineterminator="\n")
        w.writerow(["gene_id","symbol","biotype","chromosome"])
        for line in inp:
            gene=line.partition("\t")[0]
            m=mapping.get(gene) or mapping.get(re.sub(r"\.\d+$","",gene),{})
            covered+=bool(m.get("symbol"))
            w.writerow([gene,*(m.get(k,"") for k in ("symbol","biotype","chromosome"))])
    summary["annotated"]=covered
    for i,c in enumerate(summary.get("contrasts",[]),1):
        path=folder/"analysis"/f"DEG-{i}.tsv"
        with path.open() as inp,path.with_suffix(".tmp").open("w") as out:
            rows=csv.DictReader(inp,delimiter="\t")
            w=csv.DictWriter(out,fieldnames=rows.fieldnames+["symbol","biotype","chromosome"],delimiter="\t",lineterminator="\n")
            w.writeheader()
            for row in rows:
                gene=row["gene_id"]
                m=mapping.get(gene) or mapping.get(re.sub(r"\.\d+$","",gene),{})
                w.writerow({**m,**row})
        path.with_suffix(".tmp").replace(path)
        for row in c["top"]:
            gene=row["gene_id"]
            row["symbol"]=(mapping.get(gene) or mapping.get(re.sub(r"\.\d+$","",gene),{})).get("symbol","")


def flatten_exons(folder, source):
    """Split overlapping transcripts of each gene at every exon boundary."""
    from collections import defaultdict, Counter
    events=defaultdict(Counter)
    with readtext(source) as stream:
        for line in stream:
            row=line.split("\t")
            if len(row)!=9 or row[2]!="exon":continue
            gene=re.search(r'gene_id\s+"([^"]+)"',row[8])
            if not gene:continue
            points=events[(gene[1],row[0],row[6])]
            points[int(row[3])]+=1
            points[int(row[4])+1]-=1
    with (folder/"bins.saf").open("w") as saf,(folder/"bins.tsv").open("w") as meta:
        saf.write("GeneID\tChr\tStart\tEnd\tStrand\n")
        for (gene,chrom,strand),points in sorted(events.items()):
            depth=0
            start=0
            for pos,delta in sorted(points.items()):
                if depth:
                    label=f"{gene}|{chrom}:{start}-{pos-1}:{strand}"
                    meta.write(f"{gene}\t{label}\n")
                    saf.write(f"{label}\t{chrom}\t{start}\t{pos-1}\t{strand}\n")
                depth+=delta
                start=pos
