"""Synthetic display fixtures only. Invoked by preview.cjs in a new temporary directory."""
import json
from pathlib import Path
import time

from oakley import jobs, report, interop
from oakley.bulk import Study, Options


def create():
    # Refuse to touch an existing library, including the default.
    if jobs.HOME.exists() or jobs.HOME.name != "preview-test-library":
        raise RuntimeError("Run via tests/preview.cjs")
    jobs.init()
    now=time.time()
    for i,alpha in enumerate([.05,.05,.0001],1):
        key=str(i)*32
        folder=jobs.RUNS/key/"results"
        (folder/"analysis").mkdir(parents=True)
        study=Study(project="UI tests",name=f"Fixture {i}",organism="Synthetic",source="matrix",
                    raw_counts=True,contrasts=[{"case":"B","control":"A"}])
        with jobs.db() as db:
            db.execute("INSERT INTO studies VALUES(?,?,?)",(key,now,study.model_dump_json()))
            db.execute("INSERT INTO jobs(id,study_id,created,updated,status,options) VALUES(?,?,?,?,'completed',?)",
                       (key,key,now,now,Options(alpha=alpha).model_dump_json()))
        p=folder/"analysis/DEG-1.tsv"
        rows=[("A",2,.01 if i!=3 else .00009),("B",-2,.05),("C",0,.2),("D",1,"NA"),("E",-1,.0499)]
        if i==2:
            rows.append(rows[0])
        p.write_text("gene_id\tlog2FoldChange\tpvalue\tpadj\n"+"".join(
            f"DEMO_{gene}\t{fc}\t0.00001\t{q}\n" for gene,fc,q in rows))
        top=[dict(gene_id="DEMO_"+gene,log2FoldChange=fc,padj=q)
             for gene,fc,q in rows if q!="NA" and q<alpha]
        summary=dict(genes=len(rows),method="Fixture",design="B / A",libraries=[],
                     contrasts=[dict(label="B / A",tested=len(rows)-1,up=len(top)-int(i!=3),down=int(i!=3),top=top)])
        (folder/"analysis/summary.json").write_text(json.dumps(summary))
        (folder/"run.json").write_text(json.dumps(dict(metrics={},samples={},versions={},warnings=["Fixture"])))
        (folder/"volcano-1.svg").write_text(report.volcano_data(p,alpha)[0])
    for key in ["a"*32,"b"*32]:
        folder=interop.directory(key)
        out=folder/"outputs"
        out.mkdir(parents=True)
        (out/"main.nf").write_text("workflow { }")
        (folder/"runner.log").write_text("Fixture")
        interop.write(folder,dict(id=key,status="completed",engine="nextflow",created=now,directory=str(out)))


if __name__=="__main__":
    create()

