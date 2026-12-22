"""Petit jeu artificiel avec une jonction annotée et une lecture non alignable."""

import gzip
import json
import random
from pathlib import Path


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    config = {
        "project": {"project_id": "DEMO", "name": "Démonstration Oakley"},
        "experiment_id": "ALIGN-DEMO", "name": "Alignement fictif", "organism": "Fictif",
        "samples_csv": "samples.csv", "genome_version": "simulation-1", "fasta": "mock.fa",
        "annotation_version": "simulation-1", "annotation": "mock.gtf",
    }
    (folder / "experiment.json").write_text(json.dumps(config, indent=2))
    (folder / "samples.csv").write_text(
        "sample_id,group,replicate,fastq_r1,fastq_r2\n"
        "simple,simulation,1,single.fastq,\n"
        "paire,simulation,2,pair_R1.fastq.gz,pair_R2.fastq.gz\n"
    )
    rng = random.Random(2026)
    genome = "".join(rng.choices("ACGT", k=32768))
    genome = genome[:1500] + "GT" + genome[1502:1998] + "AG" + genome[2000:]
    (folder / "mock.fa").write_text(">mock\n" + genome + "\n")
    (folder / "mock.gtf").write_text("".join(
        f'mock\tdemo\texon\t{start}\t{end}\t.\t+\t.\tgene_id "g1"; transcript_id "t1";\n'
        for start, end in [(1001, 1500), (2001, 2600)]
    ))
    transcript = genome[1000:1500] + genome[2000:2600]
    with (folder / "single.fastq").open("w") as stream:
        for i, start in enumerate([*range(0, 420, 30), *range(465, 471)]):
            stream.write(f"@single{i}\n{transcript[start:start+60]}\n+\n5{'I'*59}\n")
        stream.write(f"@unmapped\n{'N'*60}\n+\n{'!'*60}\n")
    for mate in (1, 2):
        with gzip.open(folder / f"pair_R{mate}.fastq.gz", "wt") as stream:
            for i in range(12):
                left = 600 + i * 15
                fragment = transcript[left:left+180]
                seq = fragment[:60] if mate == 1 else fragment[-60:].translate(
                    str.maketrans("ACGT", "TGCA"))[::-1]
                stream.write(f"@pair{i}/{mate}\n{seq}\n+\n5{'I'*59}\n")


if __name__ == "__main__":
    generate(Path(".oakley/align-example"))
