import json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"research"
class CableLegalComparisonTests(unittest.TestCase):
    def test_inventory(self):
        d=json.loads((ROOT/"megacable-busae-legal-comparison.json").read_text())
        rows=d["lines"]
        self.assertEqual(len(rows),7)
        self.assertEqual(len({r["line_id"] for r in rows}),7)
        cable=[r for r in rows if r["legal_ref"]]
        self.assertEqual(len(cable),5)
        self.assertEqual({r["legal_ref"] for r in cable},{"61","62","63","64","65"})
        self.assertTrue(all(18258 in (j["first_stop_id"],j["last_stop_id"]) for r in cable for j in r["journeys"]))
        self.assertEqual(sum(len(r["journeys"]) for r in cable),10)
        self.assertEqual({r["ref_2025"] for r in cable if r["ref_2025"]},{"31","32","33"})
        self.assertTrue(all(not r["current_service_verified"] for r in rows))
        self.assertEqual(next(r for r in rows if r["line_id"]==5662)["match_status"],"family_match_variant_conflict")
