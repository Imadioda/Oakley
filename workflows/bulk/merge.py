"""Aligner explicitement les identifiants de gènes et conserver l'ordre du manifeste."""
import csv
import json
from pathlib import Path


def merge(folder):
    samples = json.loads((folder / "design.json").read_text())["samples"]
    matrix = {}
    for i, sample in enumerate(samples):
        with (folder / (sample["key"] + ".counts")).open() as stream:
            rows = csv.reader((s for s in stream if not s.startswith("#")), delimiter="\t")
            header = next(rows)
            if header[0] != "Geneid" or len(header) != 7:
                raise ValueError("Format featureCounts inattendu")
            seen = set()
            for row in rows:
                gene = row[0]
                if not gene or gene in seen or len(row) != 7 or not row[-1].isdigit():
                    raise ValueError(f"Comptage ou identifiant invalide pour {gene}")
                if i and gene not in matrix:
                    raise ValueError("Jeux de gènes différents entre échantillons")
                matrix.setdefault(gene, []).append(row[-1])
                seen.add(gene)
            if not seen or len(seen) != len(matrix):
                raise ValueError("Gènes manquants dans les résultats featureCounts")
    with (folder / "counts.tsv").open("x", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["gene_id", *(s["sample_id"] for s in samples)])
        for gene, counts in matrix.items():
            writer.writerow([gene, *counts])


if __name__ == "__main__":
    merge(Path.cwd())
