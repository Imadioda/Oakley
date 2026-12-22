"""Contrat des expériences et lancement des analyses locales hors de l'interface."""
import csv
import json
import os
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import Field

from . import align, qc
from .importer import check_design, load_experiment, read_samples, verify_manifest
from .models import Contrast, Metadata, Model, Text
from .workflow import NEXTFLOW, ROOT, execute, probe_versions, stage_reads


class Study(Model):
    project: Text
    name: Text
    organism: Text
    source: Literal["fastq", "matrix", "bam"] = "fastq"
    samples_csv: str = ""
    fasta: str = ""
    annotation: str = ""
    genome_version: str = ""
    annotation_version: str = ""
    matrix: str = ""
    raw_counts: bool = False
    provenance: str = ""
    bam_dir: str = ""
    contrasts: list[Contrast] = Field(default_factory=list)
    batch: bool = False
    gmt: str = ""
    collection: str = ""


class Options(Model):
    mode: Literal["qc","align","counts","explore","de"] = "de"
    preprocess: bool = False
    min_length: int = Field(default=15, ge=1, le=10000)
    overhang: int = Field(default=100, ge=1, le=10000)
    strand: Literal[0,1,2] = 0
    alpha: float = Field(default=.05, gt=0, lt=1)


class MatrixManifest(Model):
    samples: list[Metadata]
    warnings: list[str]
    inputs: list[dict]


def local(name):
    if not name or not Path(name).expanduser().is_file():
        raise ValueError(f"Fichier absent ou chemin incomplet : {name}")
    return Path(name).expanduser().resolve()


def validate_design(study, samples, mode):
    warnings = check_design(study, samples)
    for s in samples:
        if re.search(r'[\t\n\r"]', s.sample_id):
            raise ValueError("Identifiant incompatible avec le TSV")
    if mode == "de":
        if not study.contrasts:
            raise ValueError("Choisir un groupe étudié et un groupe de référence")
        counts = Counter(s.group for s in samples)
        if min(counts.values()) < 2:
            raise ValueError("Deux réplicats biologiques indépendants par groupe au minimum pour ce module")
        if len({bool(s.fastq_r2) for s in samples if hasattr(s,'fastq_r2')}) > 1:
            raise ValueError("Séparer les préparations simples et appariées pour ce modèle")
        batches = {s.batch for s in samples}
        if study.batch and (None in batches or len(batches)<2):
            raise ValueError("Le modèle avec batch demande au moins deux lots renseignés")
        if any("Confusion groupe" in w for w in warnings):
            raise ValueError("Groupe et batch confondus. Revoir le plan expérimental.")
        if study.batch and len(samples) <= len(counts)+len(batches)-1:
            raise ValueError("Aucun degré de liberté résiduel pour ce modèle")
        if not study.batch and len(batches)>1:
            warnings.append("Plusieurs lots présents, effet batch non inclus dans le modèle choisi.")
        if study.gmt and not study.collection:
            raise ValueError("Préciser le nom et la version de la collection GMT")
    return warnings


def prepare(study, mode, root):
    if study.source == "matrix":
        if mode not in ("de","explore") or not study.raw_counts or not study.provenance:
            raise ValueError("Confirmer les comptages bruts entiers et renseigner leur provenance")
        matrix, csv_path = local(study.matrix), local(study.samples_csv)
        samples = read_samples(csv_path, matrix=True)
        with matrix.open(encoding="utf-8-sig") as src:
            columns=src.readline().rstrip("\r\n").split("\t")
        ids=[s.sample_id for s in samples]
        if columns[:1]!=["gene_id"] or sorted(columns[1:])!=sorted(ids):
            raise ValueError("TSV attendu avec gene_id puis exactement les identifiants du CSV")
        by_id = {s.sample_id:s for s in samples}
        warnings=validate_design(study,samples,mode)
        return MatrixManifest(samples=[by_id[k] for k in columns[1:]], warnings=warnings,
            inputs=[dict(path=str(p), bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns)
                    for p in (matrix,csv_path)])
    if study.source == "bam":
        if mode in ("align","qc") or not study.bam_dir:
            raise ValueError("Sélectionner un dossier d'alignement Oakley pour le comptage")
        directory = Path(study.bam_dir)
        result=json.loads((directory/"run.json").read_text())
        if result.get("status")!="completed" or result.get("workflow")!="align":
            raise ValueError("Alignement Oakley terminé requis")
        manifest=verify_manifest(directory/"manifest.oakley.json")
        for i,sample in enumerate(manifest.samples,1):
            key=f"S{i:04d}"
            if result["samples"][key]!=sample.sample_id:
                raise ValueError("BAM et manifeste incompatibles")
            local(directory/"samples"/key/"aligned.bam")
    else:
        if not study.genome_version or not study.annotation_version:
            raise ValueError("Préciser les versions de la référence et de l’annotation")
        config = dict(project=dict(project_id=study.project,name=study.project),experiment_id=root.name,
                      name=study.name,organism=study.organism,genome_version=study.genome_version,
                      annotation_version=study.annotation_version,
                      contrasts=[c.model_dump() for c in study.contrasts] if mode=="de" else [])
        for field in ("fasta","annotation","samples_csv"):
            config[field]=str(local(getattr(study,field)))
        path=root/"experiment.json"
        path.write_text(json.dumps(config,indent=2))
        manifest=load_experiment(path)
    manifest.warnings=validate_design(study,manifest.samples,mode)
    if mode not in ("qc","align") and not str(manifest.experiment.annotation).lower().endswith((".gtf",".gtf.gz")):
        raise ValueError("Le comptage par gene_id nécessite un GTF dans cette version")
    return manifest


def matrix_copy(src, dest, n):
    seen=set()
    with local(src).open(encoding="utf-8-sig") as stream, dest.open("x") as out:
        out.write(stream.readline())
        for line_num, line in enumerate(stream,2):
            row=line.rstrip("\r\n").split("\t")
            if len(row)!=n+1 or not row[0] or row[0] in seen or '"' in row[0]:
                raise ValueError(f"Matrice ligne {line_num} : gène dupliqué ou format invalide")
            if any(not v.isascii() or not v.isdecimal() or int(v)>2147483647 for v in row[1:]):
                raise ValueError(f"Matrice ligne {line_num} : seuls les comptages entiers bruts sont admis")
            seen.add(row[0])
            out.write(line)
    if not seen:
        raise ValueError("Matrice vide")


def collect(output,params,warnings):
    metrics = {}
    if params["source_kind"]=="fastq":
        metrics["qc"]=qc.collect_reports(output,params,warnings)
        if params["preprocess"]:
            for entry in params["samples"]:
                n=metrics["qc"][entry["key"]]["fastp"]["after_filtering"]["total_reads"]
                entry["expected_count"]=n//len(entry["reads"])
        metrics["align"]=align.collect_alignment(output,params,warnings)
    if params["source_kind"]!="matrix":
        metrics["assignment"]={}
        for entry in params["samples"]:
            key=entry["key"]
            with (output/"quantification"/f"{key}.counts.summary").open() as stream:
                rows=list(csv.reader(stream,delimiter="\t"))
            stats={k:int(v) for k,v in rows[1:]}
            if not stats["Assigned"]:
                warnings.append(f"{key} : aucune assignation, vérifier GTF et orientation.")
            metrics["assignment"][key]=stats
    summary=json.loads((output/"analysis/summary.json").read_text())
    notices=summary.get("warnings",[])
    warnings.extend([notices] if isinstance(notices,str) else notices)
    metrics["genes"]=summary["genes"]
    return metrics


def run(study,opts,root):
    root=Path(root).resolve()
    root.mkdir(exist_ok=True,parents=True)
    (root/"request.json").write_text(json.dumps(dict(study=study.model_dump(),options=opts.model_dump()),indent=2))
    print("Vérification des entrées et du plan expérimental",flush=True)
    manifest=prepare(study,opts.mode,root)
    snapshot=root/"input.oakley.json"
    snapshot.write_text(manifest.model_dump_json(indent=2))
    output=root/"results"
    if opts.mode=="qc":
        return qc.run_qc(snapshot,output,opts.preprocess,opts.min_length if opts.preprocess else None)
    if opts.mode=="align":
        if opts.preprocess:
            qc.run_qc(snapshot,root/"qc",True,opts.min_length)
        return align.run_align(snapshot,output,root/"qc" if opts.preprocess else None,opts.overhang)
    output.mkdir()
    env=qc.qc_environment()
    env.update(R_LIBS_USER=str(ROOT/".oakley/R"),LC_ALL="en_US.UTF-8")
    if os.getenv("OAKLEY_ALIGN_BIN"):
        env["PATH"]+=os.pathsep+os.environ["OAKLEY_ALIGN_BIN"]
    tools=[str(NEXTFLOW),"Rscript"]
    if study.source!="matrix":
        tools+=["featureCounts"]
    if study.source=="fastq":
        tools+=["STAR","samtools","fastqc","multiqc"]+(["fastp"] if opts.preprocess else [])
    versions=probe_versions(env,tools)
    params=dict(source_kind=study.source,strand=opts.strand,preprocess=opts.preprocess,min_length=opts.min_length)
    labels={f"S{i:04d}":s.sample_id for i,s in enumerate(manifest.samples,1)}
    entries=[{"key":k} for k in labels]
    inputs=output/"inputs"
    if study.source=="matrix":
        matrix_copy(study.matrix,output/"counts.tsv",len(labels))
    else:
        annotation=next(f.path for f in manifest.files if f.role=="annotation")
        if study.source=="fastq":
            fasta=next(f.path for f in manifest.files if f.role=="fasta")
            ref=align.reference_params(fasta,annotation,opts.overhang)
            index=8*ref["bases"]
            if index>ref["index_ram"] or index+sum(f.size_bytes for f in manifest.files)>shutil.disk_usage(output).free:
                raise ValueError("Ressources locales insuffisantes pour cette référence ou ces fichiers")
            params["reference"]=ref
            entries,labels=stage_reads(manifest,inputs)
            params["fasta"]="inputs/reference.fa"+(".gz" if fasta.suffix.lower()==".gz" else "")
            (output/params["fasta"]).symlink_to(fasta)
        else:
            inputs.mkdir()
            for e,s in zip(entries,manifest.samples):
                key=e["key"]
                e.update(bam=f"inputs/{key}.bam",paired=bool(s.fastq_r2))
                (output/e["bam"]).symlink_to(local(Path(study.bam_dir)/"samples"/key/"aligned.bam"))
        params["annotation"]="inputs/annotation.gtf"+(".gz" if annotation.suffix.lower()==".gz" else "")
        (output/params["annotation"]).symlink_to(annotation)
    design=dict(mode=opts.mode,alpha=opts.alpha,batch=study.batch,
        contrasts=[c.model_dump() for c in study.contrasts],
        samples=[dict(key=k,sample_id=s.sample_id,group=s.group,batch=s.batch or "") for k,s in zip(labels,manifest.samples)])
    (output/"design.json").write_text(json.dumps(design,indent=2))
    gmt=output/"sets.gmt"
    if study.gmt and opts.mode=="de":
        content=local(study.gmt).read_text(encoding="utf-8-sig")
        if not content.strip() or any(len(row.split("\t"))<3 for row in content.splitlines()):
            raise ValueError("Collection GMT invalide")
        gmt.write_text(content)
    else:
        gmt.touch()
    print("Exécution locale Nextflow",flush=True)
    execute("bulk",output,manifest,entries,labels,params,env,versions,collect)


if __name__=="__main__":
    data=json.loads(Path(sys.argv[1]).read_text())
    run(Study(**data["study"]),Options(**data["options"]),Path(sys.argv[2]))
