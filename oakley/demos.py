import json
from .workflow import ROOT
from .bulk import Study


def demo(public=False):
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
                 gmt=str(d/"sets.gmt"),collection="Ensembles simulés v1",batch=True)
