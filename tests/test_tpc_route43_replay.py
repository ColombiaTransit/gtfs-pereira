import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_tpc_priority_routes import reconstruct43
class Route43ReplayTests(unittest.TestCase):
    def test_curated_source_identities(self):
        plan=json.loads((Path(__file__).resolve().parents[1]/"research/tpc-route43-landmark-plan.json").read_text())
        by={s["label"]:s for s in plan["place_specs"]}
        self.assertEqual(by["Montebonito"]["source"]["id"],1457598314)
        self.assertEqual(by["Nuevo Sol"]["source"]["id"],171235926)
        self.assertEqual(by["San Joaquín"]["source"]["id"],7628544)
        self.assertEqual(by["Glorieta de Corales"]["source"]["id"],690834865)
