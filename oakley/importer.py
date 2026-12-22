"""Lecture des métadonnées et inventaire local sans copie des entrées."""

import csv
import gzip
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from pydantic import ValidationError

from .models import Experiment, FileRef, Manifest, Metadata, Sample

SUFFIXES = {
    "fasta": (".fa", ".fasta", ".fna"),
    "annotation": (".gtf", ".gff3"),
    "fastq_r1": (".fastq", ".fq"),
    "fastq_r2": (".fastq", ".fq"),
}


def read_samples(path: Path, matrix=False):
    model = Metadata if matrix else Sample
    required = {key for key, field in model.model_fields.items() if field.is_required()}
    allowed = set(model.model_fields) - {"covariates"}
    samples = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        headers = [h.strip() for h in next(reader, [])]
        if len(set(headers)) != len(headers):
            raise ValueError("CSV : colonne en double")
        missing = required.difference(headers)
        if missing:
            raise ValueError(f"CSV : colonnes manquantes {sorted(missing)}")
        for key in headers:
            if key not in allowed and not (key.startswith("cov_") and key[4:].strip()):
                raise ValueError(f"CSV : colonne inconnue {key!r}")
        for row in reader:
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError(f"CSV ligne {reader.line_num} : nombre de champs incorrect")
            values = {k: v.strip() for k, v in zip(headers, row) if v.strip()}
            fields = {k: v for k, v in values.items() if k in allowed}
            fields["covariates"] = {k[4:]: v for k, v in values.items() if k not in allowed}
            try:
                samples.append(model.model_validate(fields))
            except ValidationError as exc:
                names = ", ".join(str(err["loc"][0]) for err in exc.errors())
                raise ValueError(f"CSV ligne {reader.line_num} : vérifier {names}") from exc
    if not samples:
        raise ValueError("CSV : aucun échantillon")
    return samples


def check_design(experiment: Experiment, samples: list[Sample]) -> list[str]:
    warnings = []
    ids, replicates = set(), set()
    groups = Counter(s.group for s in samples)
    batches = defaultdict(set)
    for sample in samples:
        if sample.sample_id in ids:
            raise ValueError(f"Identifiant en double : {sample.sample_id}")
        ids.add(sample.sample_id)
        key = (sample.group, sample.replicate)
        if key in replicates:
            raise ValueError(f"Réplicat biologique en double dans le groupe : {key}")
        replicates.add(key)
        if sample.batch:
            batches[sample.batch].add(sample.group)
    for contrast in experiment.contrasts:
        if contrast.case == contrast.control:
            raise ValueError("Contraste : les deux groupes sont identiques")
        for group in (contrast.case, contrast.control):
            if group not in groups:
                raise ValueError(f"Contraste : groupe absent du CSV ({group})")
    if len(groups) == 1:
        warnings.append("Un seul groupe déclaré, aucune comparaison entre groupes possible.")
    for group, n in groups.items():
        if n == 1:
            warnings.append(f"Groupe {group} : un seul réplicat biologique déclaré.")
    if isinstance(samples[0], Sample) and any(s.fastq_r2 for s in samples) and not all(s.fastq_r2 for s in samples):
        warnings.append("Présence de lectures simples et appariées dans le même CSV.")
    if batches and not all(s.batch for s in samples):
        warnings.append("Batch manquant pour certains échantillons.")
    elif batches and len(groups) > 1:
        # Deux groupes sont reliés s'ils partagent un batch, même indirectement.
        reached = {samples[0].group}
        while True:
            previous = len(reached)
            for batch_groups in batches.values():
                if reached.intersection(batch_groups):
                    reached.update(batch_groups)
            if len(reached) == previous:
                break
        if reached != set(groups):
            warnings.append("Confusion groupe/batch : certains groupes ne sont reliés par aucun batch.")
    return warnings


def check_prefix(path: Path, role: str) -> None:
    name = path.name.lower()
    if not name.removesuffix(".gz").endswith(SUFFIXES[role]):
        raise ValueError(f"Extension incompatible avec {role} : {path}")
    opener = gzip.open if name.endswith(".gz") else open
    try:
        with opener(path, "rb") as stream:
            first = stream.readline(65536)
            if role.startswith("fastq"):
                seq, plus, quality = (stream.readline(65536).rstrip(b"\r\n") for _ in range(3))
                valid = (first.startswith(b"@") and bool(seq) and plus.startswith(b"+")
                         and len(seq) == len(quality))
            elif role == "fasta":
                valid = first.startswith(b">") and bool(first[1:].strip())
            else:
                valid = first.startswith(b"#") or len(first.split(b"\t")) == 9
    except (EOFError, zlib.error, gzip.BadGzipFile) as exc:
        raise ValueError(f"Fichier gzip illisible : {path}") from exc
    if not valid:
        raise ValueError(f"Début de fichier incompatible avec {role} : {path}")


def load_experiment(config: Path) -> Manifest:
    files = []
    seen = {}

    def register(path: Path, role: str, sample_id: str | None = None) -> Path:
        path = path.resolve(strict=True)
        if not path.is_file():
            raise ValueError(f"Fichier attendu : {path}")
        stat = path.stat()
        if not stat.st_size:
            raise ValueError(f"Fichier vide : {path}")
        identity = (stat.st_dev, stat.st_ino)
        if identity in seen:
            raise ValueError(f"Fichier réutilisé : {path} (déjà déclaré pour {seen[identity]})")
        seen[identity] = sample_id or role
        if role in SUFFIXES:
            check_prefix(path, role)
        files.append(FileRef(role=role, sample_id=sample_id, path=path,
                             size_bytes=stat.st_size, mtime_ns=stat.st_mtime_ns))
        return path

    config = register(config, "experiment")
    experiment = Experiment.model_validate_json(config.read_text(encoding="utf-8-sig"))
    csv_path = register(config.parent / experiment.samples_csv, "samples_csv")
    samples = read_samples(csv_path)
    warnings = check_design(experiment, samples)
    register(config.parent / experiment.fasta, "fasta")
    register(config.parent / experiment.annotation, "annotation")
    for sample in samples:
        register(csv_path.parent / sample.fastq_r1, "fastq_r1", sample.sample_id)
        if sample.fastq_r2:
            register(csv_path.parent / sample.fastq_r2, "fastq_r2", sample.sample_id)
    return Manifest(schema_version=1, experiment=experiment, samples=samples,
                    files=files, warnings=warnings)


def verify_manifest(path: Path) -> Manifest:
    manifest = Manifest.model_validate_json(path.read_bytes())
    for item in manifest.files:
        stat = item.path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (item.size_bytes, item.mtime_ns):
            raise ValueError(f"Fichier modifié depuis l’import : {item.path}")
    if manifest.files[0].role != "experiment" or load_experiment(manifest.files[0].path) != manifest:
        raise ValueError("Le manifeste ne correspond plus aux entrées référencées.")
    return manifest
