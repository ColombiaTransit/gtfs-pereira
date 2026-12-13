import json,unittest
from pathlib import Path
class AMCO159InventoryTests(unittest.TestCase):
    def test_inventory(self):
        d=json.loads((Path(__file__).resolve().parents[1]/"research/tpc-amco-159-2021.json").read_text())
        r=d["routes"]
        self.assertEqual(len(r),43)
        self.assertEqual({x["ref"] for x in r},{str(i) for i in range(1,40)}|{"7A","42","43","44"})
        self.assertEqual({x["ref"] for x in r if x["legal_status_2021"]=="suspended_article_2"},{"7","7A","30"})
        self.assertEqual(len({x["operator"] for x in r}),7)
        self.assertTrue(all(x["current_operation"] is None and x["geometry"] is None for x in r))
        self.assertTrue(all(10<=x["pdf_pages"][0]<=x["pdf_pages"][1]<=69 for x in r))
        self.assertTrue(all(x[k] is None or x[k]>0 for x in r for k in ("peak_headway_min","offpeak_headway_min","general_headway_min")))
