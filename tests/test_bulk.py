import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from oakley import bulk, jobs, report
from oakley.bulk import Study, Options
from oakley.models import Metadata
from workflows.bulk.merge import merge


class BulkTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.matrix=self.root/"input.tsv"
        self.csv=self.root/"samples.csv"
        self.csv.write_text("sample_id,group,replicate,batch\na,A,1,X\nb,A,2,Y\nc,B,1,Y\nd,B,2,X\n")
        self.matrix.write_text("gene_id\td\tc\tb\ta\ng1\t1\t2\t3\t4\n")
        self.study=Study(project="Test",name="A vs B",organism="fictif",source="matrix",
            matrix=str(self.matrix),samples_csv=str(self.csv),raw_counts=True,provenance="test",
            batch=True,contrasts=[dict(case="A",control="B")])

    def test_order_and_metadata(self):
        model=bulk.prepare(self.study,"de",self.root)
        self.assertEqual([s.sample_id for s in model.samples],list("dcba"))
        self.assertEqual([s.group for s in model.samples],list("BBAA"))

    def test_matrix_requires_declaration(self):
        self.study.raw_counts=False
        with self.assertRaisesRegex(ValueError,"bruts"):
            bulk.prepare(self.study,"de",self.root)

    def test_reject_invalid_values(self):
        for val in ("-1","1.5","NA","1e2","2147483648"):
            with self.subTest(val=val):
                self.matrix.write_text(f"gene_id\ta\ng1\t{val}\n")
                with self.assertRaises(ValueError):
                    bulk.matrix_copy(self.matrix,self.root/val,1)

    def test_missing_replicates(self):
        samples=[Metadata(sample_id=i,group=i,replicate="1") for i in ("A","B")]
        with self.assertRaisesRegex(ValueError,"réplicats"):
            bulk.validate_design(self.study,samples,"de")

    def test_confounded_batch(self):
        self.csv.write_text("sample_id,group,replicate,batch\na,A,1,X\nb,A,2,X\nc,B,1,Y\nd,B,2,Y\n")
        with self.assertRaisesRegex(ValueError,"confondus"):
            bulk.prepare(self.study,"de",self.root)

    def test_mismatched_names(self):
        self.matrix.write_text("gene_id\ta\ta\tc\td\ng\t0\t1\t2\t3\n")
        with self.assertRaisesRegex(ValueError,"identifiants"):
            bulk.prepare(self.study,"de",self.root)

    def test_merge_uses_ids(self):
        d={"samples":[{"key":"S1","sample_id":"a"},{"key":"S2","sample_id":"b"}]}
        (self.root/"design.json").write_text(json.dumps(d))
        header="Geneid\tChr\tStart\tEnd\tStrand\tLength\tbam\n"
        for k,genes in enumerate([["g1","g2"],["g2","g1"]],1):
            (self.root/f"S{k}.counts").write_text(header+"".join(
                f"{g}\tmock\t1\t10\t+\t10\t{i}\n" for i,g in enumerate(genes,1)))
        merge(self.root)
        self.assertEqual((self.root/"counts.tsv").read_text(),"gene_id\ta\tb\ng1\t1\t2\ng2\t2\t1\n")

    def test_bounded_options(self):
        for invalid in [dict(alpha=1),dict(strand=3),dict(min_length=0),dict(mode="shell")]:
            with self.assertRaises(ValueError):
                Options(**invalid)

    def test_svg_escapes_text(self):
        s=report.scatter([(1,2,"green","<script>alert(1)</script>",6)],"x","y")
        self.assertNotIn("<script>",s)
        self.assertIn("&lt;script&gt;",s)

    def test_async_cancel_and_persist(self):
        home=self.root/"private"
        with patch.object(jobs,"HOME",home),patch.object(jobs,"RUNS",home/"runs"),patch.dict(os.environ,OAKLEY_HOME=str(home)):
            jobs.init()
            study=jobs.create(self.study)
            key=jobs.launch(study,Options())
            jobs.cancel(key)
            for _ in range(120):
                if jobs.status(key) not in jobs.ACTIVE:
                    break
                time.sleep(.2)
            self.assertEqual(jobs.status(key),"cancelled")
            jobs.init()
            self.assertEqual(jobs.listing()["studies"][0]["spec"]["name"],"A vs B")
