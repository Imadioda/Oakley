"""Lancement en ligne de commande du module QC local et collecte des résultats."""

import json
import os
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from .importer import verify_manifest
from .workflow import NEXTFLOW, ROOT, execute, probe_versions, stage_reads


def qc_environment():
    env = os.environ.copy()
    # L'environnement Conda reste intact. Le réglage ne s'applique qu'aux sous-processus.
    tools = Path(env.get("OAKLEY_QC_BIN", Path.home() / "miniconda3/envs/rnaseq/bin"))
    paths = [ROOT / ".venv/bin", ROOT / ".oakley/multiqc/bin", tools, env["PATH"]]
    env.update(PATH=os.pathsep.join(map(str, paths)), LC_ALL="C", NXF_OFFLINE="true",
               MULTIQC_NO_VERSION_CHECK="true", POLARS_MAX_THREADS="1", OPENBLAS_NUM_THREADS="1")
    return env


def tool_versions(env, preprocess):
    tools = [str(NEXTFLOW), "fastqc", "multiqc"]
    if preprocess:
        tools.append("fastp")
    return probe_versions(env, tools)


def fastqc_flags(archive):
    try:
        with ZipFile(archive) as report:
            member = f"{archive.stem}/summary.txt"
            rows = report.read(member).decode("utf-8").splitlines()
    except (BadZipFile, KeyError) as exc:
        raise ValueError(f"Rapport FastQC illisible : {archive}") from exc
    return {name: status for status, name, _ in (row.split("\t", 2) for row in rows)}


def collect_reports(output, params, warnings):
    folder = output / "samples"
    if not (output / "multiqc_report.html").stat().st_size:
        raise ValueError("Rapport MultiQC vide")
    reports = {}
    for entry in params["samples"]:
        key = entry["key"]
        stages = ["raw"]
        metrics = reports[key] = {"fastqc": {}}
        if params["preprocess"]:
            data = json.loads((folder / f"{key}.fastp.json").read_text())
            metrics["fastp"] = data["summary"]
            if data["summary"]["after_filtering"]["total_reads"]:
                stages.append("clean")
            else:
                warnings.append(f"{key} : aucune lecture conservée par fastp. FastQC après filtrage omis.")
        for stage in stages:
            for mate in range(1, len(entry["reads"]) + 1):
                name = f"{key}.{stage}.R{mate}"
                flags = fastqc_flags(folder / f"{name}_fastqc.zip")
                metrics["fastqc"][name] = flags
                alerts = [module for module, status in flags.items() if status != "PASS"]
                if alerts:
                    warnings.append(f"{name} : {', '.join(alerts)} à examiner dans FastQC.")
    return reports


def run_qc(path, output, preprocess=False, min_length=None):
    if min_length is not None and (not preprocess or min_length < 1):
        raise ValueError("--min-length demande --preprocess et un entier positif")
    if output.exists():
        raise ValueError(f"Dossier de sortie déjà présent : {output}")
    manifest = verify_manifest(path)
    env = qc_environment()
    versions = tool_versions(env, preprocess)
    output.mkdir(parents=True)
    entries, labels = stage_reads(manifest, output / "inputs")
    params = {"preprocess": preprocess, "min_length": min_length or 15}
    execute("qc", output, manifest, entries, labels, params, env, versions, collect_reports)
