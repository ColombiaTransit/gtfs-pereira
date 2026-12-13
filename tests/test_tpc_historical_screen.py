import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from screen_tpc_historical_alignments import RoadScreen,legal_road_match,sample_path
class TPCScreenTests(unittest.TestCase):
    def test_direction(self):
        a,b=[-75.70,4.8],[-75.69,4.8]
        way={"type":"way","id":1,"nodes":[1,2],"geometry":[{"lon":p[0],"lat":p[1]} for p in (a,b)],"tags":{"highway":"residential","name":"Calle 17","oneway":"yes"}}
        s=RoadScreen([way])
        self.assertEqual(s.check([[a,b]])["direction_plausible_pct_of_inside"],100)
        self.assertEqual(s.check([[b,a]])["direction_plausible_pct_of_inside"],0)
    def test_repeat_and_rotation(self):
        r=legal_road_match({"itinerary":["Calle 1","Carrera 2","Calle 1"]},["Carrera 2","Calle 1","Calle 1"])
        self.assertEqual(r["matched_named_occurrences"],3)
    def test_transcriptions(self):
        p=Path(__file__).resolve().parents[1]/"research/tpc-first-historical-itineraries.json"
        rows=json.loads(p.read_text())["patterns"]
        self.assertEqual(len(rows),4)
        self.assertEqual(next(r for r in rows if r["ref"]=="5")["origin_as_printed"],"Ciudad Jardín")
        self.assertEqual(len(next(r for r in rows if r["pattern"]=="centro")["windows"]),3)
