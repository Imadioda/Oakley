"""Read archived estimates without rerunning statistics or pooling p-values."""
import csv
import hashlib
import json
import math
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import correlation

from pydantic import Field

from . import functional, jobs
from .models import Model


class Selection(Model):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    contrast: int = Field(ge=1, le=10000)


class Comparison(Model):
    runs: list[Selection] = Field(min_length=2, max_length=4)
    alpha: float = Field(default=.05, gt=0, lt=1, allow_inf_nan=False)
    effect: float = Field(default=0, ge=0, allow_inf_nan=False)


def archived(key, relative):
    root = jobs.RUNS / key
    path = root / relative
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Fichier d’analyse absent ou redirigé · {relative}")
    return path


def number(value):
    if value in (None, "NA", "", "NaN"):
        return None
    x = float(value)
    if not math.isfinite(x):
        return None
    return x


def estimates(path: Path):
    result = {}
    seen = set()
    with path.open(encoding="utf-8-sig") as src:
        reader = csv.DictReader(src, delimiter="\t", quoting=csv.QUOTE_NONE)
        if not {"gene_id", "log2FoldChange", "padj"}.issubset(reader.fieldnames or ()):
            raise ValueError("Tableau différentiel incomplet.")
        for row in reader:
            gene = row["gene_id"]
            if not gene or gene in seen:
                raise ValueError("Identifiant vide ou dupliqué dans les résultats.")
            seen.add(gene)
            effect, p = number(row["log2FoldChange"]), number(row["padj"])
            if p is not None and not 0 <= p <= 1:
                raise ValueError("p ajustée invalide.")
            if p is not None and effect is not None:
                result[gene] = (effect, p)
    return result


def pathway_comparison(request, symbols, warnings):
    """Only compare terms with an identical archived collection and key type."""
    selections = [(jobs.RUNS / r.id / "results", r.contrast) for r in request.runs]
    available = [(source, filename) for source, filename in
                 (("ora", "enrichment"), ("gsea", "gsea"))
                 if all((root / "analysis" / f"{filename}-{i}.tsv").is_file()
                        for root, i in selections)]
    if not available:
        return []
    hashes = set()
    for root, _ in selections:
        with functional.safe(root, "sets.gmt").open("rb") as stream:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
            hashes.add(digest.digest())
    if len(hashes) != 1 or len(set(symbols)) != 1:
        warnings.append("Voies exclues de la comparaison. Les GMT ou types d’identifiants diffèrent.")
        return []
    result = []
    for source, _ in available:
        tables = []
        for root, i in selections:
            rows = functional.data_table(root, i, source)
            table = {r["term"]: r for r in rows}
            if len(table) != len(rows):
                raise ValueError("Voies dupliquées dans un tableau archivé.")
            tables.append(table)
        shared = set(tables[0]).intersection(*tables[1:])
        hits = []
        for term in shared:
            values = [[t[term].get("score", t[term].get("hits")), t[term]["p"]] for t in tables]
            count = sum(p < request.alpha for _, p in values)
            if count:
                hits.append(dict(term=term, values=values, count=count))
        hits.sort(key=lambda hit: (-hit["count"], min(p for _, p in hit["values"]), hit["term"]))
        result.append(dict(source=source, tested=len(shared), selected=len(hits),
                           shared=sum(hit["count"] == len(tables) for hit in hits), rows=hits[:50]))
    return result


def effect_ranks(values):
    """Average tied positions once per series, including ties at zero."""
    if len(values) < 3 or min(values) == max(values):
        return None
    counts = Counter(values)
    ranks = {}
    start = 1
    for value, count in sorted(counts.items()):
        ranks[value] = start + (count - 1) / 2
        start += count
    return [ranks[value] for value in values]


def pair_metrics(data, common, rows):
    """Keep the same tested universe for each pair, even in a four-way comparison."""
    ranks = [effect_ranks([table[g][0] for g in common]) for table in data]
    pairs = []
    for i, j in combinations(range(len(data)), 2):
        rho = None
        if ranks[i] is not None and ranks[j] is not None:
            rho = correlation(ranks[i], ranks[j])
        union = shared = same = opposite = 0
        for row in rows:
            left, right = row["mask"][i], row["mask"][j]
            if left == right == "0":
                continue
            union += 1
            if left == right:
                shared += 1
                x, y = row["values"][i][0], row["values"][j][0]
                if x and y:
                    if (x > 0) == (y > 0):
                        same += 1
                    else:
                        opposite += 1
        pairs.append(dict(i=i, j=j, rho=rho, union=union, shared=shared, same=same,
                          opposite=opposite, jaccard=shared / union if union else None))
    return pairs


def compare(request: Comparison):
    if len({r.id for r in request.runs}) != len(request.runs):
        raise ValueError("Sélectionnez des exécutions distinctes.")
    data, labels, warnings, symbols = [], [], [], []
    for index, selection in enumerate(request.runs):
        key, i = selection.id, selection.contrast
        if jobs.status(key) != "completed":
            raise ValueError("Exécution incomplète.")
        job = json.loads(archived(key, "job.json").read_text())
        study, options = job["study"], job["options"]
        analysis = study.get("analysis", {})
        design = json.loads(archived(key, "results/design.json").read_text())
        if options["mode"] != "de" or i > len(design["contrasts"]):
            raise ValueError("Contraste indisponible.")
        contrast = design["contrasts"][i-1]
        context = (study["organism"].strip().casefold(), study.get("genome_version", ""),
                   study.get("annotation_version", ""), contrast["case"], contrast["control"],
                   analysis.get("interaction", ""), analysis.get("level", ""))
        if index == 0:
            baseline = context
            organism = study["organism"].strip()
        elif context != baseline:
            raise ValueError("Organisme, référence, annotation, sens du contraste ou interaction incompatibles.")
        if not context[1] or not context[2]:
            if not study.get("provenance"):
                raise ValueError("Référence et provenance inconnues.")
            if index and labels[0]["provenance"] != study["provenance"]:
                raise ValueError("Provenances différentes sans référence documentée.")
            if not index:
                warnings.append("Référence incomplète. Vérifiez la provenance commune et les identifiants.")
        table = estimates(archived(key, f"results/analysis/DEG-{i}.tsv"))
        symbols.append(design.get("analysis", {}).get("symbols", False))
        data.append(table)
        labels.append(dict(id=key, name=study["name"], provenance=study.get("provenance", ""),
                           method=analysis.get("method", "DESeq2"), batch=design["batch"],
                           factors=analysis.get("factors", []) + analysis.get("numeric", []),
                           source=study["source"], quantifier=analysis.get("quantifier", ""),
                           alpha=options["alpha"], tested=len(table), contrast=i))
    common = sorted(set(data[0]).intersection(*data[1:]))
    if not common:
        raise ValueError("Aucun gène avec effet et p ajustée disponibles dans toutes les analyses.")
    if any(len(d) != len(common) for d in data):
        warnings.append("Les gènes sans effet ou p ajustée dans au moins un tableau ont été exclus.")
    if any(label["alpha"] != request.alpha for label in labels):
        warnings.append("Seuil appliqué aux p ajustées archivées. Le filtrage indépendant des analyses initiales est conservé.")
    patterns = Counter()
    rows = []
    opposite = 0
    for gene in common:
        values = [d[gene] for d in data]
        mask = "".join("1" if p < request.alpha and abs(effect) >= request.effect else "0" for effect, p in values)
        if "1" not in mask:
            continue
        signs = {1 if x > 0 else -1 for hit, (x, _) in zip(mask, values) if hit == "1" and x}
        opposite += len(signs) > 1
        patterns[mask] += 1
        rows.append(dict(gene=gene, values=values, mask=mask, opposite=len(signs) > 1))
    try:
        pathways = pathway_comparison(request, symbols, warnings)
    except (OSError, KeyError, TypeError, ValueError, csv.Error):
        warnings.append("Comparaison des voies indisponible. Vérifiez le GMT et les tableaux archivés.")
        pathways = []
    return dict(pathways=pathways, pairs=pair_metrics(data, common, rows),
                runs=labels, tested=len(common), rows=rows, patterns=dict(patterns.most_common()),
                shared=patterns["1" * len(data)], opposite=opposite, warnings=warnings,
                case=baseline[3], control=baseline[4], organism=organism,
                alpha=request.alpha, effect=request.effect)
