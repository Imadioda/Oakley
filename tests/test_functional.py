"""Small independent result fixtures for the functional analysis workspace."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from oakley import functional as fn, jobs, studio


class FunctionalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        analysis = root / "analysis"
        analysis.mkdir()
        (root/"design.json").write_text(json.dumps({
            "contrasts": [{"case": "B", "control": "A"}], "analysis": {"symbols": True},
            "samples": [{"sample_id": "A1", "group": "A"}, {"sample_id": "B1", "group": "B"}]}))
        (root/"annotation.tsv").write_text("gene_id\tsymbol\nid1\tX\nid2\tY\n")
        (root/"sets.gmt").write_text("Vision & <test>\t.\tX\tY\nSound\t.\tY\tZ\n")
        (analysis/"DEG-1.tsv").write_text("gene_id\tstat\tpadj\tlog2FoldChange\n"
            "id1.1\t3\t0.001\t1\nid2\t1\t0.1\t0.3\nZ\t-1\t0.001\t-2\nQ\t-2\tNA\t-1\n")
        (analysis/"normalized.tsv").write_text("gene_id\tB1\tA1\nid1.1\t8\t3\nid2\t1\t1\nZ\t2\t4\n")
        (analysis/"enrichment-1.tsv").write_text("term\tsize\thits\tpvalue\tpadj\n"
            "Vision & <test>\t2\t1\t0.001\t0.004\nSound\t2\t1\t0.01\t0.03\n")
        (analysis/"gsea-1.tsv").write_text("pathway\tsize\tES\tNES\tpadj\tleadingEdge\tlog2err\n"
            "Vision & <test>\t2\t1\t2.4\t0.01\tX,Y\tNA\nSound\t2\t0.5\t1.1\t0.8\tY\t0.12\n")

    def render(self, **kw):
        return fn.render(self.root, fn.View(**kw))

    def test_graphs_are_well_formed_and_escape_labels(self):
        for mode in ("dot", "bars", "curve", "heat", "network", "map", "chord"):
            with self.subTest(mode=mode):
                data = self.render(mode=mode)
                self.assertTrue(data["svg"], data["warnings"])
                node = ElementTree.fromstring(data["svg"])
                self.assertIn("svg", node.tag)
                self.assertNotIn("<test>", data["svg"])
                self.assertEqual(len(data["genes"]), 2)

    def test_search_filter_and_selection(self):
        self.assertEqual(self.render(threshold=.001)["items"], [])
        self.assertEqual(self.render(search="sOuNd")["term"], "Sound")
        self.assertEqual({g["key"] for g in self.render(term="Sound")["genes"]}, {"Y", "Z"})
        self.assertEqual(self.render(mode="bars")["matched"], 1)
        self.assertEqual(self.render(mode="bars", threshold=1)["matched"], 2)
        self.assertEqual(self.render(mode="bars", min_nes=2, threshold=1)["matched"], 1)
        self.assertEqual(self.render(min_nes=4)["matched"], 2)
        self.assertFalse(self.render(min_size=3)["items"])

    def test_fgsea_weights_and_missing_statistics(self):
        genes = fn.gene_data(self.root, 1, True)
        self.assertEqual(genes["X"]["id"], "id1.1")
        self.assertIsNone(genes["Q"]["p"])
        trace, hits = fn.running_score(list(genes.values()), {"X","Y"})
        self.assertEqual(hits, [0,1])
        self.assertEqual(trace[2], (1,.75))
        self.assertEqual(max(v for _,v in trace), 1)
        result = self.render(mode="curve")
        self.assertTrue(result["warnings"])
        self.assertTrue(all(g["leading"] for g in result["genes"]))

    def test_no_fabricated_curve(self):
        path = self.root/"analysis/gsea-1.tsv"
        path.write_text(path.read_text().replace("\t1\t2.4", "\t0.4\t2.4"))
        info = self.render(mode="curve")
        self.assertEqual(info["svg"], "")
        self.assertIn("concorde", info["warnings"][-1])

    def test_missing_gmt_preserves_aggregate_only(self):
        (self.root/"sets.gmt").unlink()
        info = self.render()
        self.assertTrue(info["svg"])
        self.assertFalse(info["genes"])
        self.assertTrue(info["warnings"])
        self.assertFalse(self.render(mode="heat")["svg"])

    def test_duplicate_keys_excluded(self):
        (self.root/"annotation.tsv").write_text("gene_id\tsymbol\nid1\tY\nid2\tY\n")
        self.assertEqual(set(fn.gene_data(self.root,1,True)), {"Z","Q"})
        self.assertFalse(self.render(mode="network")["svg"])

    def test_bad_gmt_rejected(self):
        for sample in ["", "one\t.\t\n", "a\t.\tX\na\t.\tY\n", "\t.\tX\n"]:
            (self.root/"sets.gmt").write_text(sample)
            with self.assertRaises(ValueError):
                fn.validate_sets(self.root/"sets.gmt")

    def test_invalid_queries(self):
        for param in (dict(limit=999),dict(threshold=0),dict(contrast=-1),dict(positive="url(file:evil)")):
            with self.assertRaises(ValueError):
                fn.View(**param)
        with self.assertRaises(ValueError):
            self.render(contrast=2)
        with self.assertRaises(ValueError):
            studio.FigureRequest(id="../fake", view={})
        with patch.object(jobs,"status",return_value="queued"), self.assertRaises(ValueError):
            studio.build_figure(studio.FigureRequest(id="a"*32,view={}))

    def test_redirected_data_rejected(self):
        original = self.root/"analysis/enrichment-1.tsv"
        renamed = original.with_suffix(".backup")
        original.rename(renamed)
        original.symlink_to(renamed)
        with self.assertRaises(ValueError):
            self.render()
