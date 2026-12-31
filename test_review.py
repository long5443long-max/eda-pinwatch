"""Exercise the same entry points used by a reviewer and an engineer."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from pinwatch import load, ROOT


class UserFlow(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base=Path(folder.name)
        self.rule=self.base/"check.json"

    def cmd(self,entry,*args,code=0):
        proc=subprocess.run([sys.executable,str(ROOT/entry),*args],cwd=self.base,
                            capture_output=True,text=True)
        self.assertEqual(proc.returncode,code,proc.stderr+proc.stdout)
        return proc

    def prepare(self,*extra,code=0):
        self.cmd("prepare.py","--sample","dual","--refs","J1","J2",
                 "--power","3V3","--ground","GND","--out",str(self.rule),*extra,code=code)

    def test_generated_contract_and_baseline_lock(self):
        self.prepare()
        self.cmd("pinwatch.py","--case","branch","--rules",str(self.rule),code=1)
        data=load(self.base/"reports/branch/report.json")
        self.assertEqual(len(data["rows"]),8)
        self.assertEqual(data["findings"][0]["lost"],["U1.5"])
        self.cmd("pinwatch.py","--case","same","--rules",str(self.rule),code=2)
        self.assertIn("摘要不符",load(self.base/"reports/same/report.json")["error"])

    def test_no_overwrite(self):
        self.rule.write_text("preserve")
        self.prepare(code=2)
        self.assertEqual(self.rule.read_text(),"preserve")

    def test_unknown_power(self):
        self.prepare("--power","TYPO",code=2)
        self.assertFalse(self.rule.exists())

    def test_batch_review(self):
        self.cmd("review.py")
        folder=self.base/"reports/review"
        with ZipFile(folder/"verification.zip") as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("review.html"),(folder/"review.html").read_bytes())
            self.assertEqual(len([n for n in z.namelist() if n.endswith("report.json")]),13)
            self.assertIn("优先核对 U1.5",z.read("review.html").decode())
            self.assertNotIn("新版导出失败",z.read("restored/report.html").decode())
            self.assertNotIn("<tbody>",z.read("failure/report.html").decode())

    def test_three_candidates_from_real_reports(self):
        self.cmd("review.py")
        folder = self.base/"reports/review"
        self.assertTrue((folder/"lab.html").exists())
        html = (folder/"lab.html").read_text(encoding="utf8")
        self.assertNotIn("<script",html)
        self.assertIn("U1.5",html)
        self.assertIn("J2.2",html)
        with ZipFile(folder/"verification.zip") as z:
            import json
            self.assertEqual(html,z.read("lab.html").decode())
            cases=json.loads(z.read("rechecks.json"))
            self.assertEqual({k:v["code"] for k,v in cases.items()},
                             {"port-swap":1,"restored":0,"merge":1})
            self.assertEqual(cases["port-swap"]["introduced"],["J1.2","J1.3","J2.2","J2.3"])
            self.assertEqual(cases["port-swap"]["shared"],["J1.2","J1.3"])
            self.assertEqual(cases["merge"]["shared"],[])
