"""Alignement RNA-seq local à partir d'un manifeste vérifié."""

import csv
import gzip
import json
import math
import os
import re
import shutil
import zlib
from pathlib import Path

from .importer import verify_manifest
from .models import Manifest
from .workflow import NEXTFLOW, ROOT, execute, probe_versions, stage_reads

INDEX_RAM = 4 * 1024**3


def align_environment():
    env = os.environ.copy()
    tools = Path(env.get("OAKLEY_ALIGN_BIN", Path.home() / "miniconda3/envs/rnaseq/bin"))
    env.update(PATH=os.pathsep.join(map(str, [ROOT / ".venv/bin", tools, env["PATH"]])),
               NXF_OFFLINE="true", LC_ALL="C")
    return env


def lines(path):
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    try:
        with opener(path, "rt", encoding="utf-8-sig") as stream:
            yield from stream
    except (zlib.error, EOFError) as exc:
        raise ValueError(f"Référence compressée illisible : {path}") from exc


def reference_params(fasta, annotation, overhang):
    if overhang < 1:
        raise ValueError("--sjdb-overhang doit être positif")
    sizes = {}
    chrom = None
    for line in lines(fasta):
        if line.startswith(">"):
            chrom = line[1:].strip().split()[0] if line[1:].strip() else ""
            if not chrom or chrom in sizes:
                raise ValueError(f"Nom de séquence FASTA vide ou répété : {chrom!r}")
            sizes[chrom] = 0
        elif line.strip():
            if not chrom:
                raise ValueError("En-tête FASTA manquant")
            sizes[chrom] += len(line.strip())
    if not sizes or min(sizes.values()) == 0:
        raise ValueError("Séquence FASTA vide")
    if max(sizes.values()) > 2**29:
        raise ValueError("Contig trop long pour un index BAI, un index CSI serait nécessaire")

    gff = annotation.name.lower().removesuffix(".gz").endswith(".gff3")
    parent = r"(?:^|;)\s*Parent=[^;,\s]+" if gff else r'(?:^|;)\s*transcript_id\s+"[^"]+"'
    exons = 0
    for number, line in enumerate(lines(annotation), 1):
        if line.startswith("##FASTA"):
            break
        if not line.strip() or line.startswith("#"):
            continue
        row = line.rstrip("\r\n").split("\t")
        if len(row) != 9:
            raise ValueError(f"Annotation ligne {number} : neuf colonnes attendues")
        if row[2] != "exon":
            continue
        if row[0] not in sizes:
            raise ValueError(f"Annotation ligne {number} : {row[0]} absent du FASTA")
        if not 1 <= int(row[3]) <= int(row[4]) <= sizes[row[0]]:
            raise ValueError(f"Annotation ligne {number} : coordonnées hors référence")
        if not re.search(parent, row[8]):
            raise ValueError(f"Annotation ligne {number} : transcript parent manquant")
        exons += 1
    if not exons:
        raise ValueError("Annotation sans exon utilisable par STAR")
    bases = sum(sizes.values())
    # Formules de dimensionnement indiquées dans STAR --help pour les petits génomes.
    return {"sa_bases": max(1, min(14, int(math.log2(bases) / 2 - 1))),
            "chr_bits": min(18, int(math.log2(max(bases / len(sizes), overhang + 1)))),
            "overhang": overhang, "index_ram": INDEX_RAM, "bases": bases, "exons": exons}


def check_qc(folder, manifest):
    previous = Manifest.model_validate_json((folder / "manifest.oakley.json").read_bytes())
    if previous != manifest:
        raise ValueError("Le QC ne correspond pas au manifeste fourni")
    record = json.loads((folder / "run.json").read_bytes())
    labels = {f"S{i:04d}": s.sample_id for i, s in enumerate(manifest.samples, 1)}
    counts = {}
    try:
        if (record.get("workflow", "qc") != "qc" or record["status"] != "completed"
                or record["parameters"]["preprocess"] is not True or record["samples"] != labels):
            raise ValueError("Le prétraitement fastp doit être terminé pour ces échantillons")
        for key, sample in zip(labels, manifest.samples):
            reads = record["metrics"][key]["fastp"]["after_filtering"]["total_reads"]
            if reads <= 0:
                raise ValueError(f"{key} : aucune lecture conservée par fastp")
            if sample.fastq_r2 and reads % 2:
                raise ValueError(f"{key} : nombre impair de lectures après fastp")
            counts[key] = reads // 2 if sample.fastq_r2 else reads
            for mate in range(1, 3 if sample.fastq_r2 else 2):
                path = folder / "samples" / f"{key}.clean.R{mate}.fastq.gz"
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError(f"FASTQ filtré manquant ou vide : {path}")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Compte rendu QC incomplet") from exc
    return counts


def collect_alignment(output, params, warnings):
    metrics = {}
    for entry in params["samples"]:
        key = entry["key"]
        folder = output / "samples" / key
        for filename in ("aligned.bam", "aligned.bam.bai", "flagstat.txt", "idxstats.tsv"):
            if not (folder / filename).stat().st_size:
                raise ValueError(f"{key} : {filename} vide")
        log = (folder / "Log.final.out").read_text()
        fields = {k.strip(): v.strip() for k, v in
                  (line.split("|", 1) for line in log.splitlines() if "|" in line)}
        total = int(fields["Number of input reads"])
        unique = int(fields["Uniquely mapped reads number"])
        multi = int(fields["Number of reads mapped to multiple loci"])
        if "expected_count" in entry and total != entry["expected_count"]:
            raise ValueError(f"{key} : le nombre de lectures STAR diffère du résultat fastp")
        if total <= 0 or unique + multi > total:
            raise ValueError(f"{key} : comptages STAR incohérents")
        if not unique + multi:
            warnings.append(f"{key} : aucun alignement retenu, vérifier la référence et les lectures.")
        metrics[key] = {"unit": "pairs" if len(entry["reads"]) == 2 else "reads",
                        "input": total, "unique": unique, "multiple": multi,
                        "unmapped": total - unique - multi,
                        "bam": f"samples/{key}/aligned.bam", "bai": f"samples/{key}/aligned.bam.bai"}
    with (output / "alignment.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["key", *next(iter(metrics.values()))],
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for key, row in metrics.items():
            writer.writerow({"key": key, **row})
    return metrics


def run_align(path, output, qc_dir=None, overhang=100):
    if output.exists():
        raise ValueError(f"Dossier de sortie déjà présent : {output}")
    manifest = verify_manifest(path)
    counts = check_qc(qc_dir, manifest) if qc_dir else {}
    refs = {f.role: f.path for f in manifest.files if f.role in ("fasta", "annotation")}
    params = reference_params(refs["fasta"], refs["annotation"], overhang)
    # Estimation sommaire pour le profil local. STAR contrôle aussi son propre plafond.
    index_estimate = 8 * params["bases"]
    if index_estimate > INDEX_RAM:
        raise ValueError("Référence trop volumineuse pour le profil local STAR de 4 Gio")
    parent = next(p for p in output.resolve().parents if p.exists())
    reads_size = sum(f.size_bytes for f in manifest.files if f.role.startswith("fastq"))
    if shutil.disk_usage(parent).free < index_estimate + reads_size:
        raise ValueError("Espace disque estimé insuffisant pour l’index STAR et les BAM")
    env = align_environment()
    versions = probe_versions(env, [str(NEXTFLOW), "STAR", "samtools"])
    output.mkdir(parents=True)
    inputs = output / "inputs"
    entries, labels = stage_reads(manifest, inputs, qc_dir)
    for entry in entries:
        if qc_dir:
            entry["expected_count"] = counts[entry["key"]]
    for role, src in refs.items():
        name = "reference.fa" if role == "fasta" else "annotation" + Path(src.name.lower().removesuffix(".gz")).suffix
        link = inputs / (name + (".gz" if src.suffix.lower() == ".gz" else ""))
        link.symlink_to(src)
        params[role] = f"inputs/{link.name}"
    execute("align", output, manifest, entries, labels, params, env, versions, collect_alignment,
            qc_dir=str(qc_dir.resolve()) if qc_dir else None)
