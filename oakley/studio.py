"""Local data workbench. Keep source files read-only, including imported sample sheets."""
import csv
import gzip
import io
import json
import os
import shutil
import uuid
import zlib
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import Field

from . import jobs, comparison, tasks, plans, functional
from .bulk import Options, Study, local
from .importer import check_design, check_prefix, read_samples
from .models import Model
from .workflow import ROOT

router = APIRouter()
MiB = 1 << 20


@router.get("/studio.js")
def javascript():
    return FileResponse(ROOT / "desktop/web/studio.js", media_type="application/javascript")


class Preview(Model):
    path: str
    sheet: bool = False


@router.post("/api/studio/preview")
def preview(request: Preview):
    path = local(request.path)
    size = path.stat().st_size
    name = path.name.lower()
    compressed = name.endswith(".gz")
    suffix = Path(name.removesuffix(".gz")).suffix
    if request.sheet and (compressed or size > MiB or suffix != ".csv"):
        raise ValueError("Édition limitée aux CSV non compressés de 1 Mio maximum.")
    limit = MiB if request.sheet else 16384
    try:
        with (gzip.open if compressed else open)(path, "rb") as stream:
            raw = stream.read(limit + 1)
        if b"\x00" in raw:
            raise ValueError("Ce fichier binaire ne propose pas d’aperçu texte.")
        text = raw[:limit].decode("utf-8-sig", errors="replace" if len(raw) > limit else "strict")
        kind = {".csv": "samples_csv", ".tsv": "matrix", ".gmt": "gmt",
                ".gtf": "annotation", ".gff3": "annotation", ".fa": "fasta",
                ".fasta": "fasta", ".fna": "fasta", ".fq": "fastq_r1", ".fastq": "fastq_r1"}.get(suffix)
        if kind in ("fasta", "annotation", "fastq_r1"):
            check_prefix(path, kind)
        if kind == "matrix" and (compressed or not text.startswith("gene_id\t")):
            kind = None
        if kind == "samples_csv" and (compressed or "sample_id" not in text.split("\n", 1)[0]):
            kind = None
        rows = None
        if request.sheet:
            rows = [r for r in csv.reader(io.StringIO(text, newline=""), strict=True) if r]
            if not rows or len(rows) > 501 or len(rows[0]) > 40 or any(len(r) != len(rows[0]) for r in rows):
                raise ValueError("CSV irrégulier ou supérieur à 500 échantillons ou 40 colonnes.")
        lines = text.splitlines()
        return dict(path=str(path), size=size, kind=kind, rows=rows,
                    text="\n".join(lines[:10]), clipped=len(lines) > 10 or len(raw) > limit)
    except (csv.Error, EOFError, zlib.error, UnicodeError) as exc:
        raise ValueError("Fichier illisible, vérifier le format et l’encodage UTF-8.") from exc


class Sheet(Model):
    source: Literal["matrix", "fastq"]
    origin: str = ""
    rows: list[list[str]] = Field(min_length=2, max_length=501)


@router.post("/api/studio/sheet")
def save_sheet(sheet: Sheet):
    headers = [x.strip() for x in sheet.rows[0]]
    base = local(sheet.origin).parent if sheet.origin else None
    data = io.StringIO(newline="")
    writer = csv.writer(data)
    writer.writerow(headers)
    for row in sheet.rows[1:]:
        if not headers or len(headers) > 40 or len(row) != len(headers):
            raise ValueError("Vérifiez les colonnes du CSV.")
        values = [x.strip() for x in row]
        if any(any(c in v for c in "\r\n\x00\t") for v in values):
            raise ValueError("Retours à la ligne et tabulations interdits dans les cellules.")
        for i, key in enumerate(headers):
            if key in ("fastq_r1", "fastq_r2") and values[i]:
                path = Path(values[i]).expanduser()
                if not base and not path.is_absolute():
                    raise ValueError("Utilisez des chemins absolus pour une nouvelle feuille.")
                values[i] = str(((base or Path("/")) / path).resolve())
        writer.writerow(values)
    content = data.getvalue().encode()
    if len(content) > MiB:
        raise ValueError("CSV supérieur à 1 Mio.")
    folder = jobs.HOME / "sheets"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink():
        raise ValueError("Dossier d’import invalide.")
    path = folder / (uuid.uuid4().hex + ".csv")
    with path.open("xb") as stream:
        stream.write(content)
    try:
        samples = read_samples(path, matrix=sheet.source == "matrix")
        warnings = check_design(SimpleNamespace(contrasts=[]), samples)
    except Exception:
        path.unlink()
        raise
    return dict(path=str(path), warnings=warnings)


def estimate(spec, plan, options):
    """Planning heuristic, never an allocation guarantee or a substitute for tool checks."""
    base = Path(plan["source"]["csv"]).parent
    paths = [plan["source"]["csv"]]
    if spec["source"] == "matrix":
        paths.append(spec["matrix"])
    elif spec["source"] == "bam":
        paths.extend(Path(spec["bam_dir"]) / "samples" / f"S{i:04d}" / "aligned.bam"
                     for i in range(1, len(plan["samples"]) + 1))
    else:
        paths += [base / s[k] for s in plan["samples"] for k in ("fastq_r1", "fastq_r2") if s.get(k)]
    identities = set()
    total = 0
    for name in paths:
        info = local(name).stat()
        identity = info.st_dev, info.st_ino
        if identity in identities:
            raise ValueError("Fichier déclaré deux fois dans le plan.")
        identities.add(identity)
        total += info.st_size
    factor = 4 if options.mode == "qc" else 8
    if spec["source"] == "bam":
        factor = 2
    reference = 0
    if spec["source"] == "fastq" and options.mode != "qc":
        analysis = spec["analysis"]
        ref = analysis["transcriptome"] if analysis["quantifier"] == "Salmon" else spec["fasta"]
        reference = local(ref).stat().st_size * (40 if ref.lower().endswith(".gz") else 12)
    return dict(input=total, estimate=256 * MiB + factor * total + reference,
                free=shutil.disk_usage(jobs.HOME).free)


@router.post("/api/studies/{key}/space")
def space(key: str, options: Options, launch:bool=False):
    spec, revision, warnings = jobs.check_run(key, options, verify_inputs=not launch)
    return {**estimate(spec, revision["plan"], options), "warnings": warnings}


@router.post("/api/studies/{key}/model")
def model(key: str, options: Options):
    jobs.check_run(key, options)
    if not options.pipeline:
        raise ValueError("Pipeline manquant.")
    return {"schema": "oakley.pipeline/1", "options": options.model_dump(mode="json")}


def work_path(key):
    if not (len(key) == 32 and all(c in "0123456789abcdef" for c in key)):
        raise ValueError("Identifiant invalide.")
    if jobs.status(key) != "completed":
        raise ValueError("Seuls les calculs terminés peuvent être nettoyés.")
    path = jobs.RUNS / key / "results" / "work"
    if path.resolve() != path or not path.is_dir():
        raise ValueError("Cache absent ou redirigé.")
    return path


def file_size(folder):
    total = 0
    for root, _, files in os.walk(folder):
        for name in files:
            path = Path(root) / name
            if not path.is_symlink() and path.is_file():
                total += path.stat().st_size
    return total


@router.post("/api/studio/storage", status_code=202)
def storage_task():
    return tasks.submit(storage)


def storage():
    rows = []
    for job in jobs.listing()["jobs"]:
        try:
            path = work_path(job["id"])
            rows.append(dict(id=job["id"], size=file_size(path)))
        except (ValueError, FileNotFoundError):
            continue
    return dict(rows=rows, free=shutil.disk_usage(jobs.HOME).free, root=str(jobs.HOME))


@router.post("/api/studio/storage/{key}/clean", status_code=202)
def clean_task(key: str, confirmation: dict):
    return tasks.submit(clean, key, confirmation)


def clean(key: str, confirmation: dict):
    if confirmation != {"remove_work": key}:
        raise ValueError("Confirmation requise.")
    path = work_path(key)
    library = jobs.listing()
    if any(j["status"] in jobs.ACTIVE for j in library["jobs"]):
        raise ValueError("Attendez la fin des analyses avant le nettoyage.")
    # Published files must survive independently. Refuse even a single dependency.
    for root, dirs, files in os.walk(jobs.RUNS):
        for name in dirs + files:
            entry = Path(root) / name
            if not entry.is_relative_to(path) and entry.is_symlink() and entry.resolve().is_relative_to(path):
                raise ValueError("Un résultat dépend encore de ce cache.")
    with jobs.db() as c:
        refs = [r[0] for r in c.execute("SELECT plan FROM study_versions UNION ALL SELECT payload FROM workspace_state UNION ALL SELECT spec FROM studies")]
    if any(str(path) in ref for ref in refs):
        raise ValueError("Une expérience ou un brouillon utilise ce cache.")
    if work_path(key) != path:
        raise ValueError("Cache modifié depuis la vérification.")
    shutil.rmtree(path)
    return {"removed": key}


@router.get("/api/studio/tasks/{key}")
def poll(key: str):
    return tasks.poll(key)


@router.post("/api/studio/compare", status_code=202)
def compare(request: comparison.Comparison):
    return tasks.submit(comparison.compare, request)


@router.get("/api/studio/tools")
def diagnostics():
    from .qc import qc_environment
    from .workflow import NEXTFLOW
    path = os.pathsep.join((str(ROOT/".oakley/salmon/bin"), qc_environment()["PATH"],
                            os.environ.get("OAKLEY_ALIGN_BIN", "/nonexistent")))
    names = (str(NEXTFLOW), "java", "fastqc", "multiqc", "fastp", "STAR",
             "samtools", "featureCounts", "salmon", "Rscript")
    found = {Path(name).name: shutil.which(name, path=path) for name in names}
    version = (ROOT/".nextflow-version").read_text().strip()
    if not os.access(ROOT/".oakley/bin"/f"nextflow-{version}", os.X_OK):
        found["nextflow"] = None
    from .interop import executable
    found["snakemake"]=executable("snakemake")
    return found


class Expression(Model):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    gene: str = Field(min_length=1, max_length=500)


def expression(request):
    if jobs.status(request.id) != "completed":
        raise ValueError("Exécution incomplète.")
    design = json.loads(comparison.archived(request.id, "results/design.json").read_text())
    samples = {s["sample_id"]: s for s in design["samples"]}
    with comparison.archived(request.id, "results/analysis/normalized.tsv").open() as stream:
        reader = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = next(reader, [])
        if header[:1] != ["gene_id"] or sorted(header[1:]) != sorted(samples):
            raise ValueError("Échantillons incompatibles.")
        for row in reader:
            if row and row[0] == request.gene and len(row) == len(header):
                result = []
                for key, raw in zip(header[1:], row[1:]):
                    value = comparison.number(raw)
                    if value is None or value < 0:
                        raise ValueError("Expression normalisée invalide.")
                    result.append(dict(id=key, group=samples[key]["group"],
                                       batch=samples[key].get("batch"), value=value))
                return result
    raise ValueError("Identifiant absent de la matrice normalisée.")


@router.post("/api/studio/expression", status_code=202)
def lookup(request: Expression):
    return tasks.submit(expression, request)


class ExperimentCopy(Model):
    format: Literal["oakley.experiment/1"]
    study: Study
    sheet: list[list[str]] | None = None


@router.get("/api/studies/{key}/copy")
def export_study(key: str):
    with jobs.db() as conn:
        row = conn.execute("SELECT spec,plan FROM studies JOIN study_versions ON studies.id=study_id WHERE studies.id=?",
                           (key,)).fetchone()
    if not row:
        raise ValueError("Créez une version vérifiée avant l’export.")
    spec = Study.model_validate_json(row["spec"])
    plan = json.loads(row["plan"])
    plans.verify(spec, {"plan": plan})
    rows = None
    if spec.source != "bam":
        filename = plan["source"]["csv"]
        rows = preview(Preview(path=filename, sheet=True))["rows"]
        plans.verify(spec, {"plan": plan})
        for i, header in enumerate(rows[0]):
            if header.strip() in ("fastq_r1", "fastq_r2"):
                for entry in rows[1:]:
                    if entry[i].strip():
                        entry[i] = str((Path(filename).parent / entry[i].strip()).resolve())
    return ExperimentCopy(format="oakley.experiment/1", study=spec, sheet=rows)


@router.post("/api/studio/restore")
def restore_copy(document: ExperimentCopy):
    study = document.study.model_copy(deep=True)
    if study.source != "bam":
        if not document.sheet:
            raise ValueError("Feuille d’échantillons manquante.")
        sheet = Sheet(source=study.source, rows=document.sheet)
        study.samples_csv = save_sheet(sheet)["path"]
    elif document.sheet is not None:
        raise ValueError("Feuille inattendue pour ce dossier d’alignement.")
    # Reopen as a form. No study or execution can be created by importing JSON.
    return study


@router.get("/functional.js")
def functional_script():
    return FileResponse(ROOT / "desktop/web/functional.js", media_type="application/javascript")


class FigureRequest(Model):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    view: functional.View
    pdf: bool = False


def build_figure(req):
    if jobs.status(req.id) != "completed":
        raise ValueError("L’analyse doit être terminée.")
    root = jobs.RUNS / req.id / "results"
    if root.resolve() != root:
        raise ValueError("Répertoire de résultats redirigé.")
    result = functional.render(root, req.view)
    if not req.pdf:
        return result
    if not result["svg"]:
        raise ValueError("Aucune figure à exporter.")
    # Only use SVG generated from validated local results, never markup from the UI.
    import base64
    import tempfile
    from .report import print_pdf
    with tempfile.TemporaryDirectory(dir=jobs.HOME) as tmp:
        folder = Path(tmp)/"results"
        folder.mkdir()
        svg = result["svg"]
        height = int(svg.split('height="', 1)[1].split('"', 1)[0])
        (folder/"report.html").write_text(
            '<!doctype html><meta charset="utf-8"><style>body{margin:0}svg{display:block}'
            f'@page{{margin:0;size:960px {height+2}px}}</style>'+svg, encoding="utf-8")
        print_pdf(tmp)
        return {"content": base64.b64encode((folder/"report.pdf").read_bytes()).decode("ascii")}


@router.post("/api/studio/functional", status_code=202)
def functional_figure(req: FigureRequest):
    return tasks.submit(build_figure, req)
