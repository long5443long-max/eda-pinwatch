"""Hand-labelled acceptance tests. PINWATCH_LIVE=1 runs the JLCEDA CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from circuit import compare, hits, parse
from pinwatch import ROOT, load
from report import render

# Independent expectations from the design table. Index starts at physical pin 1.
TRUTH = {
    "same":    (0,{},False),
    "rename":  (0,{2:"仅改名"},True),
    "swap":    (1,{2:"疑似互换",3:"疑似互换"},False),
    "ground":  (1,{4:"引脚悬空"},False),
    "power":   (1,{1:"供电或地变化"},True),
    "ref":     (2,dict.fromkeys(range(1,5),"待核实"),False),
    "mapped":  (0,{},False),
    "failure": (2,{},None),
    "fixed":   (0,{},False)
}


class Acceptance(unittest.TestCase):
    def test_cli(self):
        live = os.getenv("PINWATCH_LIVE")=="1"
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for case,(code,changed,baseline) in TRUTH.items():
                with self.subTest(case=case):
                    cmd = [sys.executable, str(ROOT/"pinwatch.py"),"--out",d,"--case"]
                    cmd += ["ref","--map","J1=J7"] if case=="mapped" else [case]
                    if live:
                        cmd.append("--live")
                    # Reuse the last successful run's folder even for the export fault.
                    proc = subprocess.run(cmd, capture_output=True, text=True)
                    data = load(out/"report.json")
                    html = (out/"report.html").read_text(encoding="utf8")
                    self.assertEqual(proc.returncode,code,proc.stdout+proc.stderr)
                    self.assertEqual(data["code"],code)
                    self.assertEqual(data["case"],"ref" if case=="mapped" else case)
                    self.assertEqual(data["mode"],"CLI 实时导出" if live else "实测快照回放")
                    for src in data["sources"].values():
                        if live or "evidence" in src:
                            self.assertTrue(src["log"]["original_unchanged"])
                    if case=="failure":
                        self.assertIn("新版导出失败",data["error"])
                        self.assertNotIn("evidence",data["sources"]["新版"])
                        self.assertNotIn("<tbody>",html)
                        self.assertEqual(data["rows"],[])
                        continue
                    self.assertEqual(bool(data["added"] or data["removed"]),baseline)
                    rows = data["rows"]
                    self.assertEqual(len(rows),4)
                    for i,r in enumerate(rows,1):
                        self.assertEqual(r["pin"],"J1."+str(i))
                        self.assertEqual(r["label"],changed.get(i,"一致"))
                        self.assertIn(r["label"],html)
                        self.assertIn(r["pin"],html)
                        self.assertEqual(r["code"],code if i in changed else 0)
                        self.assertEqual(r["new"]["pin"],("J7." if case=="mapped" else "J1.")+str(i))
                        expected = [["U1.16","U1.5"],["U1.8"],["U1.9"],["U1.15"]]
                        self.assertEqual(r["old"]["peers"],expected[i-1])
                        if case=="swap":
                            expected[1],expected[2]=expected[2],expected[1]
                        if case=="ref":
                            expected = [[],[],[],[]]
                        if case=="ground":
                            expected[3]=[]
                        self.assertEqual(r["new"]["peers"],expected[i-1])
                    if case=="swap":
                        self.assertEqual([r["partner"] for r in rows[1:3]],["J1.3","J1.2"])
                    if case=="power":
                        self.assertEqual(rows[0]["new"]["net"],"5V")


class Guardrails(unittest.TestCase):
    def setUp(self):
        self.ev = {k:v["evidence"] for k,v in load(ROOT/"captures.json").items()}
        self.rules = load(ROOT/"rules.json")

    def check(self,case,mapping=None):
        return compare(self.ev["base"],self.ev[case],self.rules,mapping or {})

    def test_incomplete_geometry_is_not_detachment(self):
        self.ev["ground"]["pins"]["J1"].pop()
        self.assertEqual(self.check("ground")["code"],2)

    def test_netlist_gap_with_wire(self):
        self.ev["ground"]["lines"] = self.ev["base"]["lines"]
        self.assertEqual(self.check("ground")["code"],2)

    def test_crossing_and_polyline(self):
        self.assertTrue(hits((5,5),[0,0,10,10,20,0]))
        self.assertTrue(hits((16,4),[0,0,10,10,20,0]))
        self.assertFalse(hits((4,5),[0,0,10,10,20,0]))

    def test_unknown_role(self):
        del self.rules["roles"]["DEBUG_TX"]
        self.assertEqual(self.check("rename")["code"],2)

    def test_incompatible_role(self):
        self.rules["roles"]["DEBUG_TX"]="rx"
        self.assertEqual(self.check("rename")["code"],1)

    def test_footprint(self):
        self.rules["connectors"][0]["footprint"]="other"
        self.assertEqual(self.check("ref",{"J1":"J7"})["code"],2)

    def test_mixed_severity(self):
        self.ev["swap"]["pins"]["J1"].pop()
        res = self.check("swap")
        self.assertEqual(res["code"],2)
        self.assertEqual([r["code"] for r in res["rows"]],[0,1,1,2])

    def test_bad_mapping(self):
        with self.assertRaises(ValueError):
            self.check("same",{"J1":"U1"})

    def test_duplicate_or_truncated(self):
        net = self.ev["base"]["netlist"]
        for broken in ("",net.rstrip()[:-1],net.replace("J1-3 ","J1-2 "),net.replace("J1-3 ","X9-3 ")):
            with self.assertRaises(ValueError):
                parse(broken)

    def test_html_escaping(self):
        payload = '<script>alert("x")</script>'
        data = self.check("swap")
        data.update(sources={},case=payload,time="",mode="test")
        page = render(data)
        self.assertNotIn(payload,page)
        self.assertIn("&lt;script&gt;",page)


if __name__ == "__main__":
    unittest.main()
