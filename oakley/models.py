"""Contrat de données pour un import local de bulk RNA-seq."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Project(Model):
    project_id: Text
    name: Text


class Contrast(Model):
    case: Text
    control: Text


class Experiment(Model):
    project: Project
    experiment_id: Text
    name: Text
    organism: Text
    samples_csv: Text
    genome_version: Text
    fasta: Text
    annotation_version: Text
    annotation: Text
    contrasts: list[Contrast] = Field(default_factory=list)


class Metadata(Model):
    sample_id: Text
    group: Text
    replicate: Text
    batch: Text | None = None
    tissue: Text | None = None
    dose: Text | None = None
    duration: Text | None = None
    covariates: dict[Text, Text] = Field(default_factory=dict)


class Sample(Metadata):
    fastq_r1: Text
    fastq_r2: Text | None = None


class FileRef(Model):
    role: Literal["experiment", "samples_csv", "fasta", "annotation", "fastq_r1", "fastq_r2"]
    sample_id: Text | None = None
    path: Path
    size_bytes: int = Field(gt=0)
    mtime_ns: int


class Manifest(Model):
    schema_version: Literal[1]
    experiment: Experiment
    samples: list[Sample] = Field(min_length=1)
    files: list[FileRef] = Field(min_length=1)
    warnings: list[str]
