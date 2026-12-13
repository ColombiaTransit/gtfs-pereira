import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_tpc_historical_gis import ref_from_name,label_refs
class HistoricalGISTests(unittest.TestCase):
    def test_namespace(self):
        self.assertEqual(ref_from_name("TC R44A MOLINOS - CAIMALITO"),"44A")
        self.assertIsNone(ref_from_name("SITP AUX R14 LLANO GRANDE"))
        self.assertIsNone(ref_from_name("MEGABUS CUBA 14 NARANJITO"))
    def test_stop_labels(self):
        self.assertEqual(label_refs("1-4-5-"),["1","4","5"])
        self.assertEqual(label_refs("6 (Llano Grande-La Julita)"),["6"])
        self.assertEqual(label_refs(" "),[])
        self.assertEqual(label_refs("Unknown street 20"),[])
    def test_gap_routes(self):
        p=Path(__file__).resolve().parents[1]/"research/tpc-gap-route-itineraries.json"
        d=json.loads(p.read_text())["routes"]
        self.assertEqual([x["ref"] for x in d],["14"]*5+["26","26A"])
        self.assertTrue(all(x["itinerary"][0]==x["itinerary"][-1] or x["ref"]=="26" for x in d))
        self.assertTrue(next(x for x in d if x["ref"]=="26")["origin_conflict"])
        self.assertEqual(next(x for x in d if x["ref"]=="26A")["departures"],["06:15","07:15","17:15","18:15"])
