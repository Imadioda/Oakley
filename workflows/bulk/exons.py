"""Merge featureCounts bin counts in manifest order."""
import csv
import json

samples=json.load(open("design.json"))["samples"]
with open("bins.tsv") as meta:
    bins=[row for row in csv.reader(meta,delimiter="\t")]
for sample in samples:
    with open(sample["key"]+".bins") as f:
        rows=csv.reader((ln for ln in f if not ln.startswith("#")),delimiter="\t")
        next(rows)
        count=0
        for row in rows:
            if row[0]!=bins[count][1] or not row[-1].isdigit():
                raise ValueError("Invalid exon counts")
            bins[count].append(row[-1])
            count+=1
        if count!=len(bins):raise ValueError("Missing exon counts")
with open("exons.tsv","w") as f:
    w=csv.writer(f,delimiter="\t",lineterminator="\n")
    w.writerow(["gene_id","exon_id",*[s["sample_id"] for s in samples]])
    w.writerows(bins)
