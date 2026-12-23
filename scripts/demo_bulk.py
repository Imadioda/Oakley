"""Simulation logicielle reproductible. Les gènes et les deux groupes sont fictifs."""
import json
import random
from pathlib import Path


def transcriptome(folder):
    genome="".join((folder/"demo.fa").read_text().splitlines()[1:])
    if len(genome)!=120000:raise ValueError("Génome de simulation incompatible")
    target=folder/"transcripts.fa"
    if not target.exists():
        target.write_text("".join(f">T{i:03}\n{genome[i*500:i*500+440]}\n" for i in range(240)))


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    rng = random.Random(6754)
    genome = "".join(rng.choices("ACGT",k=120000))
    (folder/"demo.fa").write_text(">simulation\n"+genome+"\n")
    transcriptome(folder)
    gtf, samples = [], ["sample_id,group,replicate,fastq_r1,batch"]
    for i in range(240):
        gtf.append(f'simulation\toakley\texon\t{500*i+1}\t{500*i+440}\t.\t+\t.\tgene_id "G{i:03}"; transcript_id "T{i:03}";')
    (folder/"demo.gtf").write_text("\n".join(gtf)+"\n")
    means = [rng.randint(10,55) for i in range(240)]
    for j in range(6):
        group = "B" if j>=3 else "A"
        name = f"{group}{j%3+1}"
        samples.append(f"{name},{group},{j%3+1},{name}.fastq,lot{j%2+1}")
        with (folder/f"{name}.fastq").open("w") as stream:
            n = 0
            for i,mu in enumerate(means):
                effect = (5 if i<16 else .18 if i<32 else 1) if group=="B" else 1
                for _ in range(max(1,round(mu*effect*rng.lognormvariate(0,.14+1.1/mu**.5)))):
                    pos = i*500+rng.randrange(380)
                    stream.write(f"@demo{n}\n{genome[pos:pos+60]}\n+\n5{'I'*59}\n")
                    n+=1
    (folder/"samples.csv").write_text("\n".join(samples)+"\n")
    (folder/"sets.gmt").write_text("".join(
        f"Lot_{i+1}\tfictif\t"+"\t".join(f"G{j:03}" for j in range(i*20,(i+1)*20))+"\n"
        for i in range(12)))
    (folder/"experiment.json").write_text(json.dumps({
        "project":{"project_id":"DEMO","name":"Prise en main"},"experiment_id":"bulk-demo",
        "name":"Simulation RNA-seq","organism":"Fictif","genome_version":"simulation-v1",
        "annotation_version":"simulation-v1","samples_csv":"samples.csv","fasta":"demo.fa",
        "annotation":"demo.gtf","contrasts":[{"case":"B","control":"A"}]},indent=2))


if __name__=="__main__":
    generate(Path(".oakley/bulk-demo"))
