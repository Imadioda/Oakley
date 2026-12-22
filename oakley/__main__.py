"""Oakley — environnement et expériences locales."""

import argparse
import csv
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def probe(command: list[str], pattern: str) -> str | None:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=30, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(pattern, result.stdout + "\n" + result.stderr)
    return match.group(1) if match else None


def doctor() -> int:
    expected = (ROOT / ".nextflow-version").read_text().strip()
    print(f"{platform.system()} {platform.machine()} | Python {platform.python_version()}")
    print(f"Espace disponible pour Oakley : {shutil.disk_usage(ROOT).free / 2**30:.1f} Gio")
    issues = []
    if sys.version_info < (3, 10):
        issues.append("Python 3.10 ou supérieur requis")
    if sys.prefix == sys.base_prefix:
        issues.append("Utiliser .venv/bin/python pour isoler Oakley")
    for name, command, pattern in [
        ("Git", ["git", "--version"], r"git version ([\d.]+)"),
        ("R", ["Rscript", "--version"], r"version ([\d.]+)"),
        ("Java", ["java", "-version"], r'version "([^"]+)"'),
        ("Nextflow", [str(ROOT / "scripts/nextflow"), "-version"], r"version ([\d.]+)"),
    ]:
        version = probe(command, pattern)
        if not version:
            issues.append(f"{name} absent ou inutilisable")
        elif name == "Nextflow" and version != expected:
            issues.append(f"Nextflow {expected} attendu")
        print(f"{name} : {version or 'indisponible'}")
    for issue in issues:
        print(f"Attention : {issue}", file=sys.stderr)
    return int(bool(issues))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Contrôler l’environnement")
    ingest = commands.add_parser("import", help="Valider une expérience et référencer ses fichiers")
    ingest.add_argument("experiment", type=Path, help="Fichier JSON de l’expérience")
    ingest.add_argument("-o", "--output", type=Path, help="Nouveau manifeste JSON à créer")
    verify = commands.add_parser("verify", help="Vérifier les entrées d’un manifeste")
    verify.add_argument("manifest", type=Path)
    qc = commands.add_parser("qc", help="Contrôle qualité local des lectures du manifeste")
    qc.add_argument("manifest", type=Path)
    qc.add_argument("-o", "--output", type=Path, required=True, help="Nouveau dossier de résultats")
    qc.add_argument("--preprocess", action="store_true", help="Inclure fastp et un second FastQC")
    qc.add_argument("--min-length", type=int, help="Longueur minimale après fastp (défaut 15)")
    align = commands.add_parser("align", help="Alignement STAR, tri et indexation avec Samtools")
    align.add_argument("manifest", type=Path)
    align.add_argument("-o", "--output", type=Path, required=True, help="Nouveau dossier de résultats")
    align.add_argument("--qc-dir", type=Path, help="Utiliser les lectures fastp du dossier QC")
    align.add_argument("--sjdb-overhang", type=int, default=100, help="Bases par côté de jonction (100 par défaut)")
    args = parser.parse_args(argv)
    if args.command == "doctor":
        return doctor()

    from .importer import load_experiment, verify_manifest

    try:
        if args.command == "align":
            from .align import run_align

            run_align(args.manifest, args.output, args.qc_dir, args.sjdb_overhang)
            print(f"Résultats de l’alignement dans {args.output / 'run.json'}")
            return 0
        if args.command == "qc":
            from .qc import run_qc

            run_qc(args.manifest, args.output, args.preprocess, args.min_length)
            print(f"Rapport : {args.output / 'multiqc_report.html'}")
            return 0
        if args.command == "verify":
            verify_manifest(args.manifest)
            print("Manifeste cohérent avec les fichiers référencés.")
            return 0
        manifest = load_experiment(args.experiment)
        for warning in manifest.warnings:
            print(f"Attention : {warning}", file=sys.stderr)
        payload = manifest.model_dump_json(indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as stream:
                print(payload, file=stream)
            print(f"{len(manifest.samples)} échantillons, {len(manifest.files)} fichiers "
                  f"référencés dans {args.output}")
        else:
            print(payload)
        return 0
    except FileExistsError as exc:
        print(f"Destination déjà présente : {exc.filename}. Choisir un autre chemin.", file=sys.stderr)
    except (OSError, ValueError, csv.Error, RuntimeError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
