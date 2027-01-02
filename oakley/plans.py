"""Versioned sample plans for desktop runs. No read files are copied."""
import hashlib
import json
from pathlib import Path

from .extensions import digest

CHANGED = ("Les métadonnées ou les comptages ont changé depuis la vérification. "
           "Vérifiez à nouveau les échantillons et enregistrez une nouvelle version.")


def fingerprint(study):
    """Include the resolved CSV path since FASTQ paths can be relative to it."""
    try:
        extra = None
        if study.source == "bam":
            manifest = Path(study.bam_dir) / "manifest.oakley.json"
            raw = manifest.read_bytes()
            extra = hashlib.sha256(raw).hexdigest()
            path = next(f["path"] for f in json.loads(raw)["files"] if f["role"] == "samples_csv")
        else:
            path = study.samples_csv
        csv = Path(path).expanduser().resolve(strict=True)
        return {"csv": str(csv), "sha256": digest(csv), "alignment_sha256": extra}
    except (OSError, KeyError, StopIteration, json.JSONDecodeError) as exc:
        raise ValueError("CSV ou manifeste d’alignement inaccessible. Vérifiez les fichiers de l’expérience.") from exc


def input_hashes(study, manifest):
    paths = {str(f.path) for f in getattr(manifest, "files", ())
             if f.role not in ("experiment", "samples_csv")}
    if study.source == "bam":
        for i in range(1, len(manifest.samples)+1):
            folder = Path(study.bam_dir)/"samples"/f"S{i:04d}"
            paths.update(str(folder/name) for name in ("aligned.bam", "aligned.bam.bai")
                         if name == "aligned.bam" or (folder/name).exists())
        paths.add(str(Path(study.bam_dir)/"run.json"))
    return {path: digest(path) for path in sorted(paths)}


def resources(study):
    values = (study.gmt, study.analysis.exon_table, study.analysis.transcriptome,
              study.analysis.gene_map)
    return {str(Path(name).expanduser()): digest(Path(name).expanduser()) for name in values if name}


def verify_files(plan):
    for group in ("file_hashes", "resource_hashes"):
        for path, expected in plan.get(group, {}).items():
            if digest(path) != expected:
                raise ValueError(f"Fichier modifié · {Path(path).name}. Créez une nouvelle version.")


def snapshot(study, manifest, before):
    if fingerprint(study) != before:
        raise ValueError(CHANGED)
    return {"source": before, "file_hashes": input_hashes(study, manifest), "samples": [s.model_dump(mode="json") for s in manifest.samples]}


def signature(plan):
    data = json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def matrix_hash(revision):
    expected = revision["plan"].get("matrix_sha256")
    if not expected:
        raise ValueError("Cette ancienne version ne contient pas l’empreinte des comptages. "
                         "Créez une nouvelle version pour relancer. Les résultats existants restent accessibles.")
    return expected


def verify(study, revision, manifest=None):
    if fingerprint(study) != revision["plan"]["source"]:
        raise ValueError(CHANGED)
    if manifest is not None:
        samples = [s.model_dump(mode="json") for s in manifest.samples]
        if samples != revision["plan"]["samples"]:
            raise ValueError(CHANGED)


def changes(previous, current):
    """Describe actual annotation changes, ignoring the order of the rows."""
    old = {s["sample_id"]: s for s in previous["samples"]}
    new = {s["sample_id"]: s for s in current["samples"]}
    result = []
    if previous.get("file_hashes", {}) != current.get("file_hashes", {}):
        result.append("Empreintes des fichiers d’entrée modifiées")
    if current.get("matrix_sha256") != previous.get("matrix_sha256"):
        result.append("Comptages modifiés" if previous.get("matrix_sha256") else "Empreinte de la matrice ajoutée")
    for key in sorted(old.keys() | new.keys()):
        if key not in old or key not in new:
            result.append(f"{key} · échantillon " + ("ajouté" if key in new else "retiré"))
        else:
            for field, value in new[key].items():
                prior = old[key].get(field)
                if prior == value:
                    continue
                if field == "group":
                    result.append(f"{key} · groupe {prior} → {value}")
                else:
                    label = {"batch": "lot", "replicate": "réplicat", "covariates": "covariables",
                             "tissue": "tissu", "duration": "durée"}.get(field, field)
                    result.append(f"{key} · modification du champ « {label} »")
    return result
