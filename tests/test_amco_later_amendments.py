import json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"research"
def read(n):return json.loads((ROOT/n).read_text())
class LaterAMCOTests(unittest.TestCase):
    def test_latest_source(self):
        old=read("tpc-amco-consolidated-2022.json")
        current=read("tpc-amco-consolidated-2025.json")
        updates=read("tpc-amco-amendments-2024-2026.json")
        a={r["ref"]:r for r in old["routes"]};b={r["ref"]:r for r in current["routes"]}
        self.assertEqual(set(a),set(b))
        self.assertEqual(len(b),43)
        latest={r["ref"]:r for r in updates["changes"]}
        self.assertEqual(len(latest),20)
        self.assertEqual(len([r for r in updates["changes"] if r["act"]=="2024:227"]),9)
        for ref,ch in latest.items():
            self.assertEqual(b[ref]["source_act"],ch["act"])
            for key in ("peak_headway_min","offpeak_headway_min","general_headway_min"):
                self.assertEqual(b[ref][key],ch[key])
        self.assertEqual({r for r in b if b[r]["legal_status_2021"]=="suspended_article_2"},{"7","7A","30"})
        self.assertTrue(all(r["current_operation"] is None for r in b.values()))
        self.assertEqual(b["35"]["peak_headway_min"],10)
        self.assertEqual(b["35"]["offpeak_headway_min"],12)
        self.assertEqual(b["44"]["source_act"],"2024:266")
        self.assertEqual(b["38"]["source_act"],"2025:560")
        for ref in ("16","34","43"):self.assertEqual(b[ref]["source_act"],"2024:179")
        self.assertIsNone(b["28"]["general_headway_min"])
    def test_cable_evidence(self):
        d=read("megacable-external-feeder-022-2022.json")
        self.assertEqual({r["ref"] for r in d["patterns"]},{"61","62","63","64","65"})
        self.assertEqual(len(d["patterns"]),6)
        self.assertTrue(all(r["current_operation"] is None for r in d["patterns"]))
        self.assertEqual(sum(r["vehicles"] or 0 for r in d["patterns"]),12)
