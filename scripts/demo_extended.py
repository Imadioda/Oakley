"""Generate a small, deterministic factorial study to exercise optional modules."""
import csv
import random
from pathlib import Path


def generate(folder):
    folder.mkdir(parents=True,exist_ok=False)
    rng=random.Random(64)
    ids=[f"S{i:02}" for i in range(1,25)]
    with (folder/"samples.csv").open("x",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["sample_id","group","replicate","tissue","cov_score"])
        for i,name in enumerate(ids):
            writer.writerow([name,"AB"[i%2],i//2+1,"xy"[(i//2)%2],20+i])
    with (folder/"counts.tsv").open("x") as genes,(folder/"exons.tsv").open("x") as exons,(
            folder/"symbols.tsv").open("x") as mapping:
        print("gene_id",*ids,sep="\t",file=genes)
        print("gene_id","exon_id",*ids,sep="\t",file=exons)
        print("gene_id","symbol","biotype","chromosome",sep="\t",file=mapping)
        for i in range(360):
            gene=f"G{i:03}"
            print(gene,f"SIM{i:03}","synthetic","chrSim",sep="\t",file=mapping)
            total=[0]*len(ids)
            for j in range(2):
                counts=[int(100*rng.lognormvariate(0,.27)*(3 if k%2 and i<100 and j==0 else 1)
                            *(2 if k%4==0 and i>180 else 1)) for k in range(len(ids))]
                print(gene,f"E{i:03}.{j}",*counts,sep="\t",file=exons)
                total=[a+b for a,b in zip(counts,total)]
            print(gene,*total,sep="\t",file=genes)
    with (folder/"sets.gmt").open("x") as sets:
        for i in range(9):
            print(f"Set_{i+1}","synthetic",*(f"SIM{j:03}" for j in range(40*i,40*i+40)),sep="\t",file=sets)


if __name__=="__main__":
    generate(Path(".oakley/factorial-demo"))
