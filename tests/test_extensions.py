"""Small offline fixtures for the public catalog and the analysis contract."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oakley import bulk, jobs, resources
from oakley.extensions import Analysis, design_rows, flatten_exons, prepare_annotation, annotate
from oakley.models import Metadata
from oakley.resources import Resource


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.study=bulk.Study(name="test",project="example",organism="synthetic",contrasts=[dict(case="A",control="B")])
        self.samples=[Metadata(sample_id=str(i),group="AB"[i%2],replicate=str(i),
                    tissue="xy"[(i//2)%2],covariates={"age":str(20+i)}) for i in range(8)]

    def test_interaction(self):
        self.study.analysis=Analysis(factors=["tissue"],numeric=["cov_age"],interaction="tissue",level="x")
        rows=design_rows(self.study,self.samples,"de")
        self.assertEqual(rows[1]["cov_age"],"21")
        self.study.analysis.level="absent"
        with self.assertRaises(ValueError):design_rows(self.study,self.samples,"de")

    def test_covariate_restrictions(self):
        for columns in (["group"],["system('foo')"],["cov_absent"],["tissue","tissue"]):
            self.study.analysis=Analysis(factors=columns)
            with self.assertRaises(ValueError):design_rows(self.study,self.samples,"de")

    def test_method_requirements(self):
        for options in (dict(wgcna=True),dict(gsea=True),dict(quantifier="Salmon"),
                        dict(quantifier="Salmon",method="edgeR",transcriptome="x")):
            self.study.analysis=Analysis(**options)
            with self.assertRaises(ValueError):bulk.validate_design(self.study,self.samples,"de")
        with self.assertRaises(ValueError):Analysis(method="invalid")

    def test_gene_mapping_keeps_unmatched(self):
        f=self.root
        gtf=f/"test.gtf.gz"
        with gzip.open(gtf,"wt") as stream:
            for start,end in [(1,100),(51,110)]:
                stream.write(f'chr1\ttest\texon\t{start}\t{end}\t.\t+\t.\tgene_id "G"; transcript_id "T.4"; gene_name "SYMBOL";\n')
        prepare_annotation(f,gtf,True)
        flatten_exons(f,gtf)
        self.assertIn("T\tG",(f/"tx2gene.tsv").read_text())
        self.assertEqual(len((f/"bins.tsv").read_text().splitlines()),3)
        (f/"analysis").mkdir()
        (f/"counts.tsv").write_text("gene_id\tA\nG.3\t2\nX\t1\n")
        (f/"analysis/DEG-1.tsv").write_text("gene_id\tstat\nG.3\t1\nX\t0\n")
        summary={"contrasts":[{"top":[{"gene_id":"G.3"}]}]}
        annotate(f,summary)
        self.assertEqual(summary["annotated"],1)
        self.assertIn("G.3\t1\tSYMBOL",(f/"analysis/DEG-1.tsv").read_text())
        self.assertIn("X\t0\t",(f/"analysis/DEG-1.tsv").read_text())

    def test_annotations_reject_ambiguous_mappings(self):
        p=self.root/"symbols.tsv"
        p.write_text("gene_id\tsymbol\nG\tX\nG\tY\n")
        with self.assertRaises(ValueError):prepare_annotation(self.root,p)

    def test_geo_format_conversion(self):
        p=self.root/"raw.txt.gz"
        with gzip.open(p,"wt") as f:f.write("EntrezGeneID\tLength\tA\tB\n10\t160\t7\t8\n")
        out=self.root/"matrix.tsv"
        self.assertEqual(resources.convert_matrix(p,out),["A","B"])
        self.assertEqual(out.read_text(),"gene_id\tA\tB\n10\t7\t8\n")
        self.assertEqual(resources.geo_file("GSE123","",'<a href="counts.csv.gz">file</a>'),"counts.csv.gz")

    def test_geo_noninteger(self):
        p=self.root/"raw.csv"
        p.write_text("id,A,B\nx,1.5,2\n")
        with self.assertRaises(ValueError):resources.convert_matrix(p,self.root/"out")

    def test_resource_constraints(self):
        for kind,name in [("geo","../foo"),("reads","SRR555555 SRR555555"),
                          ("reference","unknown"),("pathways","malformed"),("string","A B")]:
            with self.assertRaises(ValueError):Resource(kind=kind,accession=name)
        self.assertEqual(Resource(kind="string",accession="A B A",species=9606,consent=True).accession,"A B")

    def test_ena_pair(self):
        run="ERR123456"
        row=dict(run_accession=run,library_layout="PAIRED",fastq_bytes="20;22",
                 fastq_ftp=";".join(f"ftp.sra.ebi.ac.uk/vol1/fastq/ERR123/{run}/{run}_{i}.fastq.gz" for i in [1,2]),
                 fastq_md5="f"*32+";"+"e"*32)
        self.assertEqual([x[1] for x in resources.read_files(row,run)],[20,22])
        row["fastq_ftp"]=row["fastq_ftp"].replace("ftp.sra.ebi.ac.uk","elsewhere")
        with self.assertRaises(ValueError):list(resources.read_files(row,run))

    def test_metadata_no_implicit_groups(self):
        with patch.object(jobs,"HOME",self.root):
            key="a"*32
            folder=resources.directory(key)
            folder.mkdir(parents=True)
            resources.write(folder,dict(request={"kind":"geo"},samples={"a":[],"b":[]}))
            with self.assertRaises(ValueError):resources.sample_sheet(key,{"a":["A","1",""]})
            csv_path=resources.sample_sheet(key,{"a":["A","1",""],"b":["B","1",""]})
            self.assertEqual(Path(csv_path).read_text().splitlines()[1],"a,A,1,")

    def test_path_traversal(self):
        with self.assertRaises(ValueError):resources.directory("../")
