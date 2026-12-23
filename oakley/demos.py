import json
from .workflow import ROOT
from .bulk import Study


def demo(public=False,extended=False):
    if extended:
        d=ROOT/".oakley/factorial-demo"
        return Study(project="Prise en main",name="Plan factoriel simulé",organism="Fictif",source="matrix",
            samples_csv=str(d/"samples.csv"),matrix=str(d/"counts.tsv"),raw_counts=True,
            provenance="Simulation de 24 échantillons, 360 gènes et 720 exons. Aucune conclusion biologique.",
            contrasts=[{"case":"B","control":"A"}],gmt=str(d/"sets.gmt"),collection="Simulation V2",
            analysis=dict(method="limma-voom",factors=["tissue"],numeric=["cov_score"],interaction="tissue",
                          level="y",wgcna=True,splicing=True,gsea=True,symbols=True,
                          exon_table=str(d/"exons.tsv"),gene_map=str(d/"symbols.tsv")))
    if public:
        d=ROOT/".oakley/pasilla"
        return Study(project="Données publiques",name="Pasilla · expression différentielle",
            organism="Drosophila melanogaster",source="matrix",samples_csv=str(d/"samples.csv"),
            matrix=str(d/"pasilla_gene_counts.tsv"),raw_counts=True,
            provenance="Bioconductor pasilla 1.38.0 · pasilla_gene_counts.tsv · batch = type de séquençage",
            batch=True,contrasts=[{"case":"treated","control":"untreated"}])
    d=ROOT/".oakley/bulk-demo"
    data=json.loads((d/"experiment.json").read_text())
    data["project"]=data["project"]["name"]
    data.pop("experiment_id")
    for k in ("samples_csv","fasta","annotation"):
        data[k]=str(d/data[k])
    return Study(**data,provenance="Simulation logicielle · aucune donnée biologique réelle",
                 analysis={"transcriptome":str(d/"transcripts.fa")},gmt=str(d/"sets.gmt"),collection="Ensembles simulés v1",batch=True)
