import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from oakley import interop, jobs, library, plans, preferences, report, server
from oakley.bulk import Study, Options
from oakley.pipeline import Pipeline


class LocalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        home=self.root/"library"
        paths=patch.multiple(jobs,BASE=home,HOME=home,RUNS=home/"runs")
        paths.start()
        self.addCleanup(paths.stop)
        jobs.init()
        sheet=self.root/"samples.csv"
        sheet.write_text("sample_id,group,replicate\na,A,1\nb,A,2\nc,B,1\nd,B,2\n")
        counts=self.root/"counts.tsv"
        counts.write_text("gene_id\ta\tb\tc\td\nG\t1\t2\t3\t4\n")
        self.study=Study(name="Study",project="Project",organism="Test",source="matrix",
            samples_csv=str(sheet),matrix=str(counts),raw_counts=True,provenance="test",
            contrasts=[{"case":"B","control":"A"}])

    def test_native_roundtrip_and_modified_code_is_not_a_visual_plan(self):
        model=Options(mode="de",pipeline=Pipeline(source="matrix",steps=["data","de","report"]))
        for engine in interop.names:
            text=interop.export(engine,model)["text"]
            script=interop.Script(text=text,engine=engine)
            self.assertEqual(interop.inspect(script)["options"],model.model_dump())
            script.text+="\nextra"
            self.assertIsNone(interop.inspect(script)["options"])

    def test_no_execution_without_trust(self):
        with patch("subprocess.Popen") as popen:
            with self.assertRaises(ValueError):
                interop.launch(interop.Script(engine="snakemake",text="rule test:"))
            popen.assert_not_called()
        self.assertFalse((jobs.HOME/"native").exists())

    def test_source_transfer_and_switch_without_overwrite(self):
        study_id=jobs.create(self.study)
        result=library.archive(self.root,True)
        restored=library.restore(result["path"])
        self.assertEqual(jobs.selected_library(),jobs.BASE)
        preferences.select(restored["id"])
        home=jobs.selected_library()
        self.assertNotEqual(home,jobs.HOME)
        with patch.multiple(jobs,HOME=home,RUNS=home/"runs"):
            spec,_,_=jobs.check_run(study_id,Options(mode="de"))
            self.assertTrue(Path(spec["matrix"]).is_relative_to(home))
        preferences.select("")
        self.assertEqual(jobs.selected_library(),jobs.BASE)
        self.assertEqual(jobs.listing()["studies"][0]["spec"]["matrix"],self.study.matrix)

    def test_refuse_tampering_and_path_escape(self):
        for member in ("history.sqlite","../outside"):
            file=self.root/"bad.zip"
            with zipfile.ZipFile(file,"w") as archive:
                files={"history.sqlite":"bad",member:"bad"}
                for path in files:
                    archive.writestr(path,b"altered")
                archive.writestr("oakley-backup.json",json.dumps(dict(version=1,files=files,sources={})))
            with self.assertRaises(ValueError):
                library.restore(file)
            self.assertFalse(list((jobs.BASE/"restored").iterdir()))
            self.assertTrue((jobs.HOME/"history.sqlite").is_file())

    def test_input_hash_checks_equal_size_replacement(self):
        p=self.root/"input"
        p.write_bytes(b"old")
        plan={"file_hashes":{str(p):plans.digest(p)}}
        plans.verify_files(plan)
        p.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError,"modifié"):
            plans.verify_files(plan)

    def test_one_attempt_after_interrupt(self):
        study=jobs.create(self.study)
        with patch.object(jobs,"spawn",side_effect=lambda key,*args:key) as start:
            key=jobs.launch(study,Options(mode="de"))
            results=jobs.RUNS/key/"results"
            results.mkdir()
            for name in ("run.json","params.json","checkpoint.json"):
                (results/name).write_text("{}")
            jobs.mark(key,"failed")
            jobs.recover([key])
            start.assert_called_with(key,True)
            jobs.mark(key,"failed")
            jobs.recover([key])
            self.assertEqual(start.call_count,2)

    def test_private_summary_never_embeds_identifiers(self):
        root=self.root
        output=root/"results"
        (output/"analysis").mkdir(parents=True)
        record={"study":{"contrasts":[{"case":"person","control":"secret"}]},
                "revision":{"plan":{"samples":[{"sample_id":"private","group":"secret"},{"group":"person"}]}},
                "options":{"alpha":0.05}}
        (root/"job.json").write_text(json.dumps(record))
        (output/"run.json").write_text('{"warnings":["personal comment"]}')
        (output/"analysis/DEG-1.tsv").write_text("gene_id\tpadj\tlog2FoldChange\nsecret\t0.01\t-1\n")
        html=report.private_summary(root,"en")
        self.assertIn("G02 / G01",html)
        self.assertIn("<td>0</td><td>1</td>",html)
        self.assertNotRegex(html,"private|secret|person|comment")

    def test_language_and_theme_persist(self):
        preferences.update(preferences.Preferences(language="en",theme="dark"))
        page=preferences.asset(server.WEB,"/").body.decode()
        self.assertIn('data-mode="dark"',page)
        self.assertIn("New experiment",page)
        self.assertIn('lang="en"',page)
        self.assertFalse(preferences.settings()["updates"])
        self.assertGreater(preferences.version("v5.10"),preferences.version("5.2.1"))

    def test_move_reads_and_alignment_offline(self):
        from oakley.importer import load_experiment,verify_manifest
        import shutil
        source=self.root/"source"
        shutil.copytree(server.ROOT/"examples/demo",source)
        manifest=load_experiment(source/"experiment.json")
        directory=source/"alignment"
        directory.mkdir()
        (directory/"manifest.oakley.json").write_text(manifest.model_dump_json())
        samples={f"S{i:04}":s.sample_id for i,s in enumerate(manifest.samples,1)}
        (directory/"run.json").write_text(json.dumps({"workflow":"align","status":"completed","samples":samples}))
        for label in samples:
            folder=directory/"samples"/label
            folder.mkdir(parents=True)
            (folder/"aligned.bam").write_bytes(b"fixture for file transfer only")
            (folder/"aligned.bam.bai").write_bytes(b"index")
        bam=jobs.create(Study(name="Align",project="Test",organism="Test",source="bam",bam_dir=str(directory)))
        reads=jobs.create(Study(name="Reads",project="Test",organism="Test",source="fastq",
            samples_csv=str(source/"samples.csv"),fasta=str(source/"mock.fa"),annotation=str(source/"mock.gtf"),
            annotation_version="1",genome_version="1"))
        path=library.archive(self.root,True)["path"]
        source.rename(self.root/"unavailable")
        new=Path(library.restore(path)["path"])
        with patch.multiple(jobs,HOME=new,RUNS=new/"runs"):
            spec,_,_=jobs.check_run(bam,Options(mode="counts"))
            verify_manifest(Path(spec["bam_dir"])/"manifest.oakley.json")
            spec,_,_=jobs.check_run(reads,Options(mode="qc"))
            self.assertTrue(Path(spec["samples_csv"]).is_relative_to(new))

