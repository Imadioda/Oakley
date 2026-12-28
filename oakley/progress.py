"""Read local runner evidence without scheduling or changing a calculation."""
import csv
import json
import re
import shutil
import time

import psutil

from . import jobs

# The trace records finished tasks. A submission alone does not establish completion.
TASKS = {
    "SAMPLE_QC": ("Contrôle qualité", True),
    "MULTIQC": ("Synthèse MultiQC", False),
    "STAR_INDEX": ("Indexation STAR", False),
    "MAP_READS": ("Alignement STAR", True),
    "SALMON_INDEX": ("Indexation Salmon", False),
    "SALMON_QUANT": ("Quantification Salmon", True),
    "TXIMPORT": ("Import des estimations", False),
    "QUANTIFY": ("Comptage par gène", True),
    "MATRIX": ("Assemblage de la matrice", False),
    "COUNT_BINS": ("Comptage par exon", True),
    "EXON_TABLE": ("Table des exons", False),
    "STATISTICS": ("Traitement R", False),
}
MODULES = {"prepare": "Préparation statistique", "explore": "Exploration",
           "network": "Coexpression", "de": "Expression différentielle",
           "splice": "Usage des exons", "sets": "Enrichissement"}
TASK = re.compile(r"(?:\w+:)*([A-Z_]+)(?: \((S\d+)\))?")
SUBMIT = re.compile(r"^\[([\da-f]+/[\da-f]+)\] (?:Submitted|Cached) process > (.+)$")
SUCCESS = {"COMPLETED", "CACHED"}


def read_record(path):
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}  # A writer may be replacing a record during this poll.


def lines(path):
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if line.endswith("\n"):
                    yield line.rstrip("\r\n")
    except OSError:
        return


def started_locally(base, short_hash):
    """Confirm a local launch without inspecting inputs or guessing from queue order."""
    if not re.fullmatch(r"[a-f0-9]{2}/[a-f0-9]{6,}", short_hash):
        return False
    try:
        paths = list((base/"work").glob(short_hash + "*"))
        if len(paths) != 1 or not paths[0].resolve().is_relative_to(base.resolve()):
            return False
        return (paths[0]/".command.begin").is_file() and not (paths[0]/".exitcode").exists()
    except OSError:
        return False


def tasks(folder, live=True):
    """Deduplicate by process and sample, keeping the latest attempt."""
    latest, history = {}, []
    for base in (folder/"qc", folder/"results"):
        submitted = {}
        for line in lines(base/"workflow.log"):
            match = SUBMIT.match(line)
            if match:
                submitted[match[2]] = match[1]
        for name in submitted:
            latest[name] = "SUBMITTED"
        for row in csv.DictReader(lines(base/"trace.tsv"), delimiter="\t"):
            if not row.get("name") or not row.get("status"):
                continue
            name = row["name"]
            history.append({k: row.get(k) or "" for k in ("name", "status", "duration")})
            if name not in submitted or not row.get("hash") or submitted[name] == row["hash"]:
                latest[name] = row["status"]
        if live:
            for name, short_hash in submitted.items():
                if latest.get(name) == "SUBMITTED" and started_locally(base, short_hash):
                    latest[name] = "RUNNING"
    grouped = {}
    for name, state in latest.items():
        match = TASK.fullmatch(name)
        if match and match[1] in TASKS:
            grouped.setdefault(match[1], {})[match[2]] = state
    return grouped, history


def resources():
    """Point-in-time readings for the whole host, including other applications."""
    result = {"alerts": []}
    try:
        result["cpu"] = psutil.cpu_percent(interval=0.1)
    except (psutil.Error, OSError):
        pass
    try:
        memory = psutil.virtual_memory()
        result.update(ram=memory.percent, available=memory.available, total=memory.total)
        if memory.available < memory.total * 0.10:
            result["alerts"].append("Moins de 10 % de mémoire disponible. Fermez les applications inutilisées.")
    except (psutil.Error, OSError):
        pass
    try:
        result["free"] = shutil.disk_usage(jobs.RUNS).free
        if result["free"] < 5 * 2**30:
            result["alerts"].append("Moins de 5 Gio libres sur le volume des analyses. Vérifiez l’espace requis.")
    except OSError:
        pass
    return result


def planned(request):
    study, opts = request.get("study", {}), request.get("options", {})
    source, mode = study.get("source"), opts.get("mode")
    stages = []
    if source == "fastq" and (mode != "align" or opts.get("preprocess")):
        stages.extend(("SAMPLE_QC", "MULTIQC"))
    if mode == "qc":
        return stages
    a = study.get("analysis") or {}
    salmon = a.get("quantifier") == "Salmon" and mode != "align"
    if source == "fastq":
        stages.extend(("SALMON_INDEX", "SALMON_QUANT") if salmon else ("STAR_INDEX", "MAP_READS"))
    if mode == "align":
        return stages
    if source in ("fastq", "bam"):
        stages.extend(["TXIMPORT"] if salmon else ["QUANTIFY", "MATRIX"])
        if mode == "de" and a.get("splicing") and not a.get("exon_table"):
            stages.extend(("COUNT_BINS", "EXON_TABLE"))
    if mode in ("counts", "explore", "de"):
        stages.append("STATISTICS")
    return stages


def statistical_rows(request, path, parent, state):
    """Only mark individual R modules from explicit events, including each contrast."""
    study = request.get("study", {})
    opts = request.get("options", {})
    a = study.get("analysis") or {}
    steps = (opts.get("pipeline") or {}).get("steps")
    if steps is None:
        steps = (["network"] if a.get("wgcna") else []) + ["explore"]
        if opts.get("mode") == "de":
            steps += ["de"] + (["sets"] if study.get("gmt") else []) + (["splice"] if a.get("splicing") else [])
    order = ["prepare"] + [s for s in steps if s in MODULES]
    events = {}
    for line in lines(path):
        fields = line.split()
        if len(fields) == 4 and fields[1] in ("start", "done") and fields[2].isdecimal():
            code, event, index, _ = fields
            events[code, int(index)] = event
    if not events and (state not in jobs.ACTIVE or parent["state"] in ("failed", "completed")):
        return [parent]
    if opts.get("mode") == "counts":
        return [parent]
    rows = []
    n = len(study.get("contrasts") or [])
    for code in order:
        title = MODULES[code]
        if code == "de" and a.get("method"):
            title += " · " + a["method"]
        unit = "contrast" if code == "de" else code
        finished = sum(v == "done" for (k, i), v in events.items() if k == unit and i > 0)
        if code in ("sets", "splice"):
            begun = any(k == code for k, _ in events)
            done = n > 0 and finished == n
        else:
            begun = (code, 0) in events
            done = events.get((code, 0)) == "done"
        status = "completed" if done else "running" if begun else "waiting"
        if code == "prepare" and not events:
            status = parent["state"]
        row = dict(id=code, title=title, state=status)
        if code in ("de", "sets", "splice") and n:
            row.update(done=finished, total=n, unit="contraste")
        rows.append(row)
    # A child runs inside differential expression. Point to the most recent unfinished event.
    if events:
        open_events = [k for k, event in events.items() if event == "start"]
        current = open_events[-1][0] if open_events else None
        current = {"contrast": "de", "splice_fit": "splice"}.get(current, current)
        for row in rows:
            if row["id"] == current:
                row["state"] = "failed" if parent["state"] == "failed" else "running"
            elif row["state"] == "running":
                row["state"] = "partial"
        if parent["state"] == "failed" and not current:
            rows.append(parent)
    return rows


def advice(text):
    rules = [
        (r"no space left|espace disque|disk quota", "Le stockage disponible est insuffisant. Libérez de l’espace sur le volume des analyses."),
        (r"référence trop volumineuse", "La référence dépasse le budget mémoire du profil local. Vérifiez la référence et les ressources du poste."),
        (r"out of memory|bad_alloc|cannot allocate|mémoire insuffisante|oomkilled",
         "La mémoire disponible est insuffisante. Fermez les autres applications et vérifiez les besoins du calcul."),
        (r"métadonnées.*chang|plan.*modifi|signature", "Les entrées ont changé. Vérifiez-les dans une nouvelle version de l’expérience."),
        (r"impossible d.exécuter|command not found|there is no package|aucun package",
         "Un outil ou une dépendance est indisponible. Vérifiez l’installation et les versions dans l’environnement local."),
        (r"no such file|introuvable|inaccessible|absent", "Un fichier ou un outil manque. Vérifiez les chemins et les volumes montés."),
        (r"permission denied|access denied", "Accès refusé. Vérifiez les autorisations du dossier indiqué dans le journal."),
        (r"rank deficient|not full rank|rang insuffisant|confusion groupe", "Le modèle ne peut pas séparer certains effets. Revoyez les groupes et covariables."),
    ]
    for pattern, hint in rules:
        if re.search(pattern, text, re.I):
            return hint
    return "Consultez le premier message d’erreur du journal avant de relancer l’analyse."



def host_history(folder):
    path = folder / "host.tsv"
    if not path.is_file() or path.is_symlink():
        return []
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 32768))
            rows = stream.read().decode("ascii").splitlines()[1:][-360:]
        history = []
        for line in rows:
            timestamp, cpu, ram, free = line.split("\t")
            if cpu and ram and free and 0 <= float(cpu) <= 100 and 0 <= float(ram) <= 100:
                history.append((int(timestamp), float(cpu), float(ram), int(free)))
        return history
    except (OSError, ValueError):
        return []


def snapshot(folder, job, log):
    state = job["status"]
    busy = state in jobs.ACTIVE
    request = read_record(folder/"job.json")
    output = folder/"results"
    run = read_record(output/"run.json")
    qc = read_record(folder/"qc"/"run.json")
    labels = run.get("samples") or qc.get("samples") or {}
    n = len(labels) or len(request.get("revision", {}).get("plan", {}).get("samples", []))
    grouped, history = tasks(folder, busy)
    launched = bool(run or qc or grouped or history)
    waiting = not job["started"] and state in ("queued", "cancelling", "cancelled") and not launched
    start = job["started"]
    end = time.time() if busy else job["updated"]
    elapsed = max(0, end - start) if start and end and job["error"] != "Exécuteur interrompu" else None
    age = max(0, time.time() - job["created"]) if waiting and busy else None
    data = dict(id="data", title="Préparation des données",
                state="completed" if launched else "waiting" if waiting else "running")
    rows = [data]
    if launched and not grouped and state == "running" and not history:
        rows.append(dict(id="engine", title="Démarrage de Nextflow", state="running"))
    process_ids = planned(request)
    for code in grouped:
        if code not in process_ids:
            process_ids.append(code)
    for code in process_ids:
        title, per_sample = TASKS[code]
        if code == "SAMPLE_QC" and request.get("options", {}).get("preprocess"):
            title += " et nettoyage"
        current = grouped.get(code, {})
        completed = sum(value in SUCCESS for value in current.values())
        total = n if per_sample else 1
        failed = [k for k, v in current.items() if v == "FAILED"]
        running = [k for k, v in current.items() if v == "RUNNING"]
        pending = [k for k, v in current.items() if v == "SUBMITTED"]
        status = "waiting"
        if failed:
            status = "failed"
        elif total and completed == total:
            status = "completed"
        elif running:
            status = "running"
        elif pending:
            status = "submitted"
        elif current:
            status = "partial"
        row = dict(id=code, title=title, state=status)
        if per_sample and total:
            row.update(done=completed, total=total, unit="échantillon")
        if failed or running or pending:
            sample = (failed or running or pending)[0]
            if sample:
                row["sample"] = labels.get(sample, sample)
        if code == "STATISTICS":
            rows.extend(statistical_rows(request, output/"statistics.tsv", row, state))
        else:
            rows.append(row)
    report = "Génération du rapport HTML" in log
    exported = (output/"report.html").is_file()
    if exported and state == "completed":
        report_status = "completed"
    elif report and state != "completed":
        report_status = "running"
    else:
        report_status = "waiting"
    rows.append(dict(id="report", title="Rapport HTML et PDF" if "Génération du rapport PDF" in log else "Rapport HTML",
                     state=report_status))
    # Do not claim that a submitted sample failed just because the worker stopped.
    if state == "failed" and not any(r["state"] == "failed" for r in rows):
        failure = re.search(r"Error executing process > [‘'`]?([\w:]+)(?: \((S\d+)\))?", log)
        if failure:
            for row in rows:
                if row["id"] == failure[1].split(":")[-1]:
                    row["state"] = "failed"
                    if failure[2]:
                        row["sample"] = labels.get(failure[2], failure[2])
        if not any(r["state"] == "failed" for r in rows):
            running = [r for r in rows if r["state"] == "running"]
            if len(running) == 1:
                running[0]["state"] = "failed"
    if not busy:
        for row in rows:
            if row["state"] not in ("completed", "failed"):
                if state == "completed":
                    row["state"] = "unknown"
                else:
                    row["state"] = "stopped" if row["state"] != "waiting" else "skipped"
    warnings = list(dict.fromkeys((qc.get("warnings") or []) + (run.get("warnings") or [])))
    error = advice((job["error"] or "") + "\n" + log) if state == "failed" else None
    return dict(rows=rows, elapsed=elapsed, queued=age, warnings=warnings,
                resources=resources() if busy else None, history=host_history(folder), advice=error), history
