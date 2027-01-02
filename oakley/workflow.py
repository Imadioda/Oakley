"""Fonctions communes aux workflows locaux Nextflow."""

import json
import re
import subprocess
import sys
from pathlib import Path

from .models import Manifest

ROOT = Path(__file__).resolve().parents[1]
NEXTFLOW = ROOT / "scripts/nextflow"


def probe_versions(env, tools):
    versions = {}
    for tool in tools:
        flag = {"featureCounts":"-v", str(NEXTFLOW):"-version"}.get(tool, "--version")
        try:
            result = subprocess.run([tool, flag], env=env, text=True, capture_output=True,
                                    timeout=60, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f"Impossible d’exécuter {tool} {flag} : {exc}") from exc
        version = re.search(r"\d+\.\d+(?:\.\d+)?[a-z]?", result.stdout + result.stderr)
        if not version:
            raise RuntimeError(f"Version de {tool} illisible")
        versions[Path(tool).name] = version.group()
    return versions


def stage_reads(manifest: Manifest, folder: Path, clean_dir: Path | None = None):
    """Isoler les noms des utilisateurs des commandes et éviter les collisions R1/R2."""
    sources = {(f.sample_id, f.role): f.path for f in manifest.files}
    folder.mkdir()
    entries, labels = [], {}
    for number, sample in enumerate(manifest.samples, 1):
        key = f"S{number:04d}"
        labels[key] = sample.sample_id
        reads = []
        for mate in (1, 2):
            source = sources.get((sample.sample_id, f"fastq_r{mate}"))
            if source:
                if clean_dir:
                    source = (clean_dir / "samples" / f"{key}.clean.R{mate}.fastq.gz").resolve(strict=True)
                kind = "clean" if clean_dir else "raw"
                suffix = ".gz" if source.suffix.lower() == ".gz" else ""
                link = folder / f"{key}.{kind}.R{mate}.fastq{suffix}"
                link.symlink_to(source)
                reads.append(f"{folder.name}/{link.name}")
        entries.append({"key": key, "reads": reads})
    return entries, labels


def execute(module, output, manifest, entries, labels, params, env, versions, collect_reports, **metadata):
    params = {**params, "samples": entries}
    (output / "manifest.oakley.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    (output / "params.json").write_text(json.dumps(params, indent=2))
    run = {"status": "running", "versions": versions, "samples": labels,
           "parameters": params, "warnings": list(manifest.warnings)}
    run.update(workflow=module, **metadata)
    record = output / "run.json"
    record.write_text(json.dumps(run, indent=2))
    inputs = staged_files(output)
    (output / "checkpoint.json").write_text(json.dumps(inputs))
    run_engine(output, run, params, env, collect_reports)


def staged_files(output):
    from .extensions import digest
    names = ("params.json", "manifest.oakley.json", "design.json", "annotation.tsv",
             "sets.gmt", "bins.tsv", "bins.saf", "tx2gene.tsv")
    paths = [output / n for n in names]
    paths.extend((output/"inputs").glob("*"))
    if (output/"design.json").exists():
        params = json.loads((output/"params.json").read_text())
        if params["source_kind"] == "matrix":
            paths.append(output/"counts.tsv")
        if (output/"exons.tsv").is_symlink():
            paths.append(output/"exons.tsv")
    return {str(p.relative_to(output)): digest(p) for p in paths if p.is_file()}


def run_engine(output, run, params, env, collect_reports, resume=False):
    module = run["workflow"]
    record = output/"run.json"
    command = [str(NEXTFLOW), "run", str(ROOT / "workflows" / module / "main.nf"),
               "-params-file", "params.json", "-with-trace", "trace.tsv"]
    if resume:
        command.append("-resume")
        for name in ("workflow.log", "trace.tsv", "statistics.tsv"):
            previous = output / name
            if previous.exists():
                previous.rename(output / f"{name}.{run['attempt']-1}")
    try:
        with (output / "workflow.log").open("w") as log:
            if module == "bulk":
                env = {**env, "OAKLEY_PROGRESS": str(output.resolve() / "statistics.tsv")}
            result = subprocess.run(command, cwd=output, env=env, stdout=log,
                                    stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError(f"Échec du workflow {module}, consulter {output / 'workflow.log'}")
        run["metrics"] = collect_reports(output, params, run["warnings"])
        run["status"] = "completed"
    except (Exception, KeyboardInterrupt) as exc:
        run.update(status="failed", error=str(exc))
        if isinstance(exc, (KeyError, TypeError)):
            raise ValueError("Format du rapport inattendu, consulter run.json") from exc
        raise
    finally:
        record.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
    for warning in run["warnings"]:
        print(f"Attention : {warning}", file=sys.stderr)
