"""Expected wiring recorded independently of the CLI output."""
import unittest

from circuit import compare
from pinwatch import ROOT, load


class TwoPorts(unittest.TestCase):
    def setUp(self):
        self.samples = load(ROOT/"dual.json")
        self.old = self.samples["dual"]["evidence"]
        self.rules = load(ROOT/"ports.json")

    def run_pair(self, name):
        return compare(self.old,self.samples[name]["evidence"],self.rules,{})

    def test_one_lost_branch_affects_two_interfaces(self):
        r = self.run_pair("branch")
        self.assertEqual(r["code"],1)
        self.assertFalse(r["added"] or r["removed"])
        self.assertEqual([x["pin"] for x in r["rows"] if x["code"]],["J1.1","J2.1"])
        self.assertEqual(len(r["findings"]),1)
        p = r["findings"][0]
        self.assertEqual(p["lost"],["U1.5"])
        self.assertEqual(p["locations"][0]["xy"],[720,-400])
        self.assertTrue(p["locations"][0]["isolated"])
        self.assertEqual(p["pins"],["J1.1","J2.1"])
        from report import render
        r.update(sources={"旧版":self.samples["dual"],"新版":self.samples["branch"]},
                 mode="test",time="",case="branch")
        html = render(r)
        self.assertEqual(html.count('class="twins"'),1)
        self.assertIn("新版 · U1.5 (720, -400)",html)
        self.assertIn("影响 J1.1、J2.1",html)

    def test_shared_port_swap(self):
        r = self.run_pair("port-swap")
        self.assertEqual({x["pin"]:x.get("partner") for x in r["rows"] if x["code"]},
                         {"J1.2":None,"J1.3":None,"J2.2":"J2.3","J2.3":"J2.2"})
        self.assertFalse(r["added"] or r["removed"])

    def test_merge_is_not_a_swap(self):
        r = self.run_pair("merge")
        self.assertEqual([x["pin"] for x in r["rows"] if x["label"]=="网络合并"],
                         ["J1.2","J1.3","J2.2","J2.3"])
        self.assertFalse(any("partner" in x for x in r["rows"]))

    def test_restored(self):
        r = self.run_pair("restored")
        self.assertEqual((r["code"],len(r["rows"])),(0,8))
        self.assertTrue(all(row["label"]=="一致" for row in r["rows"]))

    def test_unchanged_pin_id_new_chip(self):
        b = self.samples["restored"]["evidence"]
        b["netlist"] = b["netlist"].replace("STM32F030F4P6","OTHER_DEVICE")
        self.assertEqual(self.run_pair("restored")["code"],2)

    def test_malformed_geometry(self):
        self.samples["branch"]["evidence"]["pins"]["U1"][-2][1]=None
        with self.assertRaises(ValueError):
            self.run_pair("branch")

    def test_cannot_infer_detachment_if_wire_remains(self):
        self.samples["branch"]["evidence"]["lines"]=self.old["lines"]
        result=self.run_pair("branch")
        self.assertFalse(result["findings"][0]["locations"][0]["isolated"])

    def test_missing_peer_pin_cannot_pass(self):
        pins = self.samples["restored"]["evidence"]["pins"]["U1"]
        pins[:] = [p for p in pins if p[0] != "5"]
        result = self.run_pair("restored")
        self.assertEqual(result["code"], 2)
        self.assertEqual([r["pin"] for r in result["rows"] if r["code"] == 2],
                         ["J1.1", "J2.1"])

    def test_ambiguous_peer_pin_cannot_pass(self):
        pins = self.old["pins"]["U1"]
        pins.append(next(p for p in pins if p[0] == "9"))
        self.assertEqual(self.run_pair("restored")["code"], 2)

    def test_lost_chip_pin_is_not_an_incidental_port_change(self):
        for case in ("branch","merge"):
            with self.subTest(case=case):
                self.assertTrue(all(r.get("impact")=="direct" for r in self.run_pair(case)["rows"] if r["code"]))

    def test_same_name_with_other_device_is_not_merely_shared(self):
        ev = self.samples["port-swap"]["evidence"]
        ev["netlist"] = ev["netlist"].replace("STM32F030F4P6","OTHER_DEVICE")
        self.assertNotEqual(self.run_pair("port-swap")["rows"][1].get("impact"),"shared")
