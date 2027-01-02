"""Regression coverage for issue list OAK-001 to OAK-011. UI flows also need browser QA."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
import zipfile

from oakley import diagnostics, geneview, jobs, library, report


class LocalFiles(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        home=self.root/"library"
        paths=patch.multiple(jobs,BASE=home,HOME=home,RUNS=home/"runs")
        paths.start()
        self.addCleanup(paths.stop)
        jobs.init()

    def test_delivery_paths_are_not_managed_caches(self):
        native=jobs.HOME/"native"/("a"*32)/"outputs"
        nested=native/"livraison"
        expected=["inputs/final.txt","work/final.txt","restored/final.txt","rapport/final.txt",
                  "journal.lock","history.sqlite.tsv"]
        for name in expected:
            p=nested/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(name)
        (native/".private").write_text("private")
        (native/"link").symlink_to(nested)
        work=jobs.RUNS/"job/results/work"
        work.mkdir(parents=True)
        (work/"temp").write_text("cache")
        preview=library.preview(self.root)
        self.assertEqual(preview["count"],7)
        for key in ["links","hidden","cache"]:
            self.assertEqual(preview["excluded"][key],1)
        result=library.archive(self.root)
        copy=Path(library.restore(result["path"])["path"])
        for name in expected:
            self.assertEqual((copy/nested.relative_to(jobs.HOME)/name).read_text(),name)
        with zipfile.ZipFile(result["path"]) as z:
            self.assertNotIn("runs/job/results/work/temp",z.namelist())
            self.assertIn("excluded",json.loads(z.read("oakley-backup.json")))

    def test_creation_modes_and_existing_permissions(self):
        out=Path(library.archive(self.root)["path"])
        self.assertEqual(out.stat().st_mode & 0o077,0)
        self.assertEqual((jobs.HOME/"history.sqlite").stat().st_mode & 0o077,0)
        self.assertEqual(jobs.HOME.stat().st_mode & 0o077,0)
        jobs.HOME.chmod(0o750)
        jobs.init()
        self.assertEqual(jobs.HOME.stat().st_mode & 0o777,0o750)

    def test_corruption_and_insufficient_space_leave_original_intact(self):
        with patch("shutil.disk_usage") as usage:
            usage.return_value.free=0
            with self.assertRaisesRegex(ValueError,"insuffisant"):
                library.archive(self.root)
        self.assertFalse(list(self.root.glob("*.zip")))
        original=jobs.HOME/"sample"
        original.write_text("before")
        with zipfile.ZipFile(library.archive(self.root)["path"]) as src,zipfile.ZipFile(self.root/"bad.zip","w") as dst:
            for name in src.namelist():
                dst.writestr(name,b"changed" if name=="sample" else src.read(name))
        with self.assertRaisesRegex(ValueError,"corrompu"):
            library.restore(self.root/"bad.zip")
        self.assertEqual(original.read_text(),"before")
        self.assertFalse(list((jobs.BASE/"restored").iterdir()))

    def test_table_plot_and_export_share_strict_boundary(self):
        path=self.root/"rows.tsv"
        path.write_text("gene_id\tlog2FoldChange\tpadj\nA\t2\t0.01\nB\t-2\t0.05\n"
                        "C\t1\t0.2\nD\t1\tNA\nE\t-1\t0.0499\nF\tInf\t0.001\n")
        page=geneview.page(path,0,alpha=.05)
        self.assertEqual(page["indices"],[1,5])
        self.assertIn('data-hits="2"',report.volcano_data(path,.05)[0])
        self.assertEqual(geneview.page(path,0,alpha=.0499)["indices"],[1])
        self.assertEqual(geneview.page(path,0,sort="padj",descending=True)["indices"],[3,2,5,1,6,4])
        self.assertEqual("".join(geneview.tsv(path,alpha=.05)),
                         "gene_id\tlog2FoldChange\tpadj\nA\t2\t0.01\nE\t-1\t0.0499\n")

    def test_duplicate_names_and_selection_across_pages(self):
        p=self.root/"data.tsv"
        p.write_text("gene_id\tbaseMean\n"+"".join(f"G{i%50}\t{i}\n" for i in range(110)))
        self.assertEqual(geneview.page(p,0,search="G1",exact=True)["indices"],[2,52,102])
        self.assertEqual(geneview.page(p,50,sort="baseMean")["indices"][1],52)
        self.assertEqual("".join(geneview.tsv(p,chosen={2,102},sort="baseMean",descending=True)),
                         "gene_id\tbaseMean\nG1\t101\nG1\t1\n")

    def test_read_only_binary_check(self):
        binary,script=self.root/"bin",self.root/"setup"
        binary.write_bytes(b"verified")
        script.write_text("digest="+hashlib.sha256(binary.read_bytes()).hexdigest())
        self.assertTrue(diagnostics.verified(binary,script))
        binary.write_bytes(b"incorrect")
        self.assertFalse(diagnostics.verified(binary,script))
        self.assertEqual(binary.read_bytes(),b"incorrect")

    def test_http_reload_ticket_is_single_use_and_scoped(self):
        token=secrets.token_urlsafe(32)
        with subprocess.Popen([sys.executable,"-u","-m","oakley.server"],cwd=diagnostics.ROOT,
                env={**os.environ,"OAKLEY_HOME":str(jobs.HOME),"OAKLEY_TOKEN":token},
                stdout=subprocess.PIPE,text=True) as server:
            try:
                base="http://127.0.0.1:"+str(int(server.stdout.readline()))
                def post(headers,path="/api/session/refresh"):
                    req=urllib.request.Request(base+path,headers=headers,method="POST")
                    try:
                        with urllib.request.urlopen(req,timeout=10) as r:
                            self.assertEqual(r.headers["Cache-Control"],"no-store")
                            return json.load(r)
                    except urllib.error.HTTPError as error:
                        error.close()
                        return error.code
                self.assertEqual(post({}),403)
                first=post({"Authorization":"Bearer "+token})
                reload={"X-Oakley-Reload":first["ticket"]}
                self.assertEqual(post(reload,"/api/preferences"),403)
                second=post(reload)
                self.assertEqual(second["token"],token)
                self.assertNotEqual(second["ticket"],first["ticket"])
                self.assertEqual(post(reload),403)
            finally:
                server.terminate()

