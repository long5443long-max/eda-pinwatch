"""Exhaustive synthetic rewiring of two four-pin ports. No EDA, network or model."""
from itertools import permutations, product
import re
import unittest

from circuit import compare
from pinwatch import ROOT, load


def exercise():
    board = load(ROOT/"dual.json")["dual"]["evidence"]
    rules = load(ROOT/"ports.json")
    choices = list(permutations("1234"))
    pattern = re.compile(r"(?m)^(J[12])-([1-4]) (PZ254V-11-04P-)[1-4] ")
    for left, right in product(choices, repeat=2):
        # Assignment maps each original signal to its new pin on that connector.
        def moved(m):
            pin = (left if m[1]=="J1" else right)[int(m[2])-1]
            return f"{m[1]}-{pin} {m[3]}{pin} "
        text, n = pattern.subn(moved, board["netlist"])
        if n != 8:
            raise AssertionError("The fixture must have eight connector endpoints")
        result = compare(board,dict(board, netlist=text),rules,{})
        # Oracle uses only the two physical permutations. No netlist parser or diff.
        expected = {}
        for port, own, peer in [("J1",left,right),("J2",right,left)]:
            for pos,pin in enumerate("1234"):
                if own[pos]!=pin:
                    expected[port+"."+pin] = "direct"
                elif peer[pos]!=pin:
                    expected[port+"."+pin] = "shared"
        actual = {r["pin"]: r.get("impact") for r in result["rows"] if r["code"] == 1}
        if (actual!=expected or result["code"]!=int(bool(expected)) or
                len(result["rows"])!=8 or result["added"] or result["removed"]):
            raise AssertionError((left,right,expected,actual,result["code"]))
        yield actual


class Matrix(unittest.TestCase):
    def test_every_pair_of_four_pin_permutations(self):
        runs = list(exercise())
        self.assertEqual(len(runs),576)
        self.assertEqual(sum(not r for r in runs),1)
        self.assertEqual(sum(list(r.values()).count("shared") for r in runs),864)
        self.assertEqual(sum(list(r.values()).count("direct") for r in runs),3456)


if __name__=="__main__":
    unittest.main()
