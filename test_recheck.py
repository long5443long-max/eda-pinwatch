"""Check real subprocess reports, including deliberately inconsistent pairs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from pinwatch import ROOT, load


class Recheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        for key, code in (("branch",1), ("restored",0), ("port-swap",1), ("merge",1),
                          ("failure",2), ("same",0), ("ref",2), ("swap",1)):
            proc = cls.run_cli("pinwatch.py", "--case", key)
            if proc.returncode != code:
                raise AssertionError(proc.stdout + proc.stderr)

    @classmethod
    def run_cli(cls, script, *args):
        return subprocess.run([sys.executable, str(ROOT/script), *args], cwd=cls.work,
                              capture_output=True, text=True)

    def report(self, key):
        return self.work/"reports"/key/"report.json"

    def verify(self, before, after, code):
        output = self.work/self._testMethodName
        proc = self.run_cli("recheck.py", self.report(before), self.report(after), "--out", output)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertTrue((output/"recheck.json").exists(), proc.stderr)
        data = load(output/"recheck.json")
        self.assertEqual(data["code"], code)
        self.page = (output/"recheck.html").read_text(encoding="utf8")
        self.assertIn("EXIT 0"+str(code), self.page)
        return data

    def test_repair_without_regression(self):
        d = self.verify("branch","restored",0)
        self.assertEqual(d["resolved"], ["J1.1","J2.1"])
        self.assertEqual(d["introduced"], [])
        self.assertIn("U1.5", self.page)
        self.assertEqual(len(d["rows"]), 8)

    def test_repair_with_new_fault(self):
        d = self.verify("branch","port-swap",1)
        self.assertEqual(d["resolved"], ["J1.1","J2.1"])
        self.assertEqual(d["introduced"], ["J1.2","J1.3","J2.2","J2.3"])
        self.assertEqual(d["remaining"], [])
        self.assertIn("疑似互换",self.page)

    def test_different_fault_on_same_pin_is_still_risky(self):
        d = self.verify("port-swap","merge",1)
        self.assertEqual(d["remaining"], ["J1.2","J1.3","J2.2","J2.3"])
        self.assertFalse(d["resolved"])

    def test_unknown_clears_previous_success(self):
        self.verify("branch","restored",0)
        d = self.verify("swap","ref",2)
        self.assertFalse(d["rows"])
        self.assertNotIn("EXIT 00",self.page)
        self.assertIn("error",d)

    def test_no_initial_risk_or_failed_export(self):
        for before, after in [("restored","restored"), ("branch","failure"), ("failure","same")]:
            with self.subTest(before=before,after=after):
                self.assertIn("error",self.verify(before,after,2))

    def test_rejects_changed_baseline_scope_or_unreliable_records(self):
        path = self.report("modified")
        path.parent.mkdir(exist_ok=True)
        for change in ("baseline","rule","pins","net","stale","mode","unchanged","geometry","cut"):
            with self.subTest(change=change):
                d = load(self.report("restored"))
                old, new = d["sources"]["旧版"], d["sources"]["新版"]
                if change == "baseline": old["log"]["source_sha256"] = "1"*64
                if change == "rule": d["rules"]["roles"]["X"] = "tx"
                if change == "pins": d["rules"]["connectors"].pop()
                if change == "net": new["evidence"]["netlist"] += "\n"
                if change == "stale": d["rows"][1]["new"]["peers"] = []
                if change == "mode": d["mode"] = "CLI 实时导出"
                if change == "unchanged": new["log"]["original_unchanged"] = False
                if change == "geometry": new["evidence"]["lines"].pop()
                path.write_text("{" if change=="cut" else json.dumps(d),encoding="utf8")
                self.assertIn("error",self.verify("branch","modified",2))
