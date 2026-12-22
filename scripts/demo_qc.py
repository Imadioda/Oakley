"""Générer des lectures artificielles pour tester le QC sans données personnelles."""

import gzip
import json
import random
from pathlib import Path


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    demo = Path(__file__).resolve().parents[1] / "examples/demo"
    config = json.loads((demo / "experiment.json").read_text())
    config.update(name="Contrôle qualité fictif", experiment_id="QC-DEMO",
                  fasta=str(demo / "mock.fa"), annotation=str(demo / "mock.gtf"))
    (folder / "experiment.json").write_text(json.dumps(config, indent=2))
    (folder / "samples.csv").write_text(
        "sample_id,group,replicate,fastq_r1,fastq_r2\n"
        "simple,A,1,single.fastq,\n"
        "paire,B,1,pair_R1.fastq.gz,pair_R2.fastq.gz\n"
    )
    rng = random.Random(42)
    for mate, name in enumerate(("single.fastq", "pair_R1.fastq.gz", "pair_R2.fastq.gz")):
        opener = gzip.open if mate else open
        with opener(folder / name, "wt", encoding="ascii") as stream:
            for i in range(100):
                length = 10 if i < 10 else 60
                bases = "".join(rng.choices("ACGT", k=length))
                # Inclure un score Phred+33 de 20 dans chaque lecture conservée.
                quality = "!" * length if 10 <= i < 20 else "5" + "I" * (length - 1)
                suffix = f"/{mate}" if mate else ""
                stream.write(f"@demo{i}{suffix}\n{bases}\n+\n{quality}\n")


if __name__ == "__main__":
    generate(Path(".oakley/qc-example"))
