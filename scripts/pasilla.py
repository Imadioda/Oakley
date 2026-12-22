"""Adapter les métadonnées publiques de pasilla 1.38.0 et vérifier ses colonnes."""
import csv
import hashlib
import subprocess
import tarfile
from pathlib import Path


def prepare(folder):
    with (folder/"pasilla_sample_annotation.csv").open() as meta:
        metadata = {r["file"].removesuffix("fb"): r for r in csv.DictReader(meta)}
    with (folder/"pasilla_gene_counts.tsv").open() as stream:
        names = stream.readline().strip().split("\t")[1:]
    if set(names) != set(metadata):
        raise ValueError("Échantillons de pasilla incompatibles")
    with (folder/"samples.csv").open("w") as stream:
        writer=csv.writer(stream)
        writer.writerow(["sample_id","group","replicate","batch"])
        for name in names:
            row=metadata[name]
            writer.writerow([name,row["condition"],name,row["type"]])


if __name__=="__main__":
    directory = Path(".oakley/pasilla")
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory.parent/"pasilla.tar.gz"
    if not archive.exists():
        subprocess.run(["curl","-fsSL","--retry","2","--max-time","240",
                        "https://bioconductor.org/packages/3.22/data/experiment/src/contrib/pasilla_1.38.0.tar.gz",
                        "-o", str(archive)], check=True)
    if hashlib.md5(archive.read_bytes(),usedforsecurity=False).hexdigest() != "09056f70340cbecb24671fa8c40d5e71":
        raise ValueError("Archive différente de celle publiée dans le catalogue Bioconductor 3.22")
    with tarfile.open(archive) as source:
        for name in ("pasilla_gene_counts.tsv","pasilla_sample_annotation.csv"):
            data = source.extractfile("pasilla/inst/extdata/"+name).read()
            dest = directory/name
            if not dest.exists():
                dest.write_bytes(data)
            elif dest.read_bytes() != data:
                raise ValueError(f"Fichier déjà présent et différent : {dest}")
    prepare(directory)
