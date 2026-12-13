import unittest,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"research"
class AMCO2022Tests(unittest.TestCase):
    def test_consolidation(self):
        original=json.loads((ROOT/"tpc-amco-159-2021.json").read_text())
        updated=json.loads((ROOT/"tpc-amco-consolidated-2022.json").read_text())
        amendments=json.loads((ROOT/"tpc-amco-amendments-2022.json").read_text())
        a={r["ref"]:r for r in original["routes"]};b={r["ref"]:r for r in updated["routes"]}
        self.assertEqual(set(a),set(b))
        self.assertEqual(len(b),43)
        changes={r["ref"]:r for r in amendments["changes"]}
        self.assertEqual(len(changes),17)
        self.assertEqual({r for r in b if b[r]["source_resolution"]!="159"},set(changes))
        self.assertEqual({r for r in b if b[r]["legal_status_2021"]=="suspended_article_2"},{"7","7A","30"})
        for ref,row in b.items():
            self.assertIsNone(row["current_operation"])
            if ref in changes:
                self.assertEqual(row["source_resolution"],changes[ref]["resolution"])
                for key in ("peak_headway_min","offpeak_headway_min","general_headway_min"):
                    self.assertEqual(row[key],changes[ref][key])
            else:
                for key in ("peak_headway_min","offpeak_headway_min","general_headway_min"):
                    self.assertEqual(row[key],a[ref][key])
        self.assertEqual(b["12"]["general_headway_min"],None)
        self.assertEqual(b["28"]["general_headway_min"],None)
        self.assertEqual(b["36"]["general_headway_min"],24)
        self.assertEqual(b["2"]["general_headway_min"],20)
        self.assertEqual(len(amendments["variants"]),15)
        self.assertTrue(all(v["parent_ref"] in b for v in amendments["variants"]))
