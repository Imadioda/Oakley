"""Portable editor plans. A plan selects built-in operations, never files or commands."""
from typing import Literal

from pydantic import Field

from .models import Model

Step = Literal["data", "qc", "align", "counts", "explore", "network", "de", "sets", "splice", "report"]
STATISTICS = {"explore", "network", "de", "sets", "splice"}


class Pipeline(Model):
    source: Literal["fastq", "matrix", "bam"]
    steps: list[Step] = Field(min_length=3, max_length=10)
    method: Literal["DESeq2", "edgeR", "limma-voom"] = "DESeq2"
    quantifier: Literal["featureCounts", "Salmon"] = "featureCounts"
    power: int = Field(default=6, ge=1, le=30)
    gsea: bool = False
    symbols: bool = False
    pdf: bool = True

    def check(self, mode, preprocess):
        steps = self.steps
        raw = self.source == "fastq"
        salmon = self.quantifier == "Salmon"
        if len(steps) != len(set(steps)):
            raise ValueError("Une étape apparaît plusieurs fois.")
        if not raw and (preprocess or salmon or mode in ("qc", "align")):
            raise ValueError("Cette étape nécessite des FASTQ.")
        if self.source == "matrix" and mode == "counts":
            raise ValueError("La matrice contient déjà les comptages.")
        if salmon and (mode in ("qc", "align") or (mode == "de" and self.method != "DESeq2")):
            raise ValueError("Salmon requiert la quantification et DESeq2 pour les contrastes.")
        prefix = ["data"]
        if raw and (mode != "align" or preprocess):
            prefix.append("qc")
        if raw and mode != "qc" and not salmon:
            prefix.append("align")
        if mode not in ("qc", "align") and self.source != "matrix":
            prefix.append("counts")
        modules = [step for step in steps if step in STATISTICS]
        if steps != prefix + modules + ["report"]:
            raise ValueError("Vérifiez les entrées, les étapes de préparation et le rapport final.")
        if mode not in ("de", "explore") and modules:
            raise ValueError("Cette étape finale exclut les analyses statistiques.")
        if mode == "explore" and ("explore" not in modules or set(modules) - {"explore", "network"}):
            raise ValueError("L’exploration exige la PCA et ne permet pas de contraste.")
        if mode == "de" and "de" not in modules:
            raise ValueError("Ajoutez l’expression différentielle.")
        if self.gsea and "sets" not in modules:
            raise ValueError("GSEA nécessite l’enrichissement.")
        # Each contrast is processed once. Keep its dependent analyses contiguous.
        for i, stage in enumerate(modules):
            if stage in ("sets", "splice") and (not i or modules[i-1] not in ("de", "sets", "splice")):
                raise ValueError("Enrichissement et exons doivent suivre directement l’expression différentielle.")

    def apply(self, study):
        if self.source != study.source:
            raise ValueError("Ce modèle utilise un autre type de données.")
        effective = study.model_copy(deep=True)
        a = effective.analysis
        a.method, a.quantifier, a.pdf = self.method, self.quantifier, self.pdf
        a.wgcna, a.power = "network" in self.steps, self.power
        a.splicing = "splice" in self.steps
        a.gsea, a.symbols = self.gsea, self.symbols
        if "sets" not in self.steps:
            effective.gmt = effective.collection = ""
        elif not study.gmt:
            raise ValueError("Ajoutez une collection GMT dans une nouvelle version de l’expérience.")
        if study.source == "fastq" and "counts" in self.steps and not study.annotation.lower().endswith((".gtf", ".gtf.gz")):
            raise ValueError("La quantification nécessite une annotation GTF.")
        return effective
