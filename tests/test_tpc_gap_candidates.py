import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from reconstruct_tpc_gap_candidates import road_review,get_source,RoadIndex,dist
class GapCandidateTests(unittest.TestCase):
    def test_corrected_transcription(self):
        rows=json.loads((Path(__file__).resolve().parents[1]/"research/tpc-gap-route-itineraries.json").read_text())["routes"]
        r=next(r for r in rows if r["ref"]=="26")
        self.assertEqual(r["itinerary"][16:21],["Carrera 11","Calle 18","Carrera 15","Calle 17","Centro Comercial La 14"])
    def test_repeated_road(self):
        r=road_review(["Carrera 9","Calle 10","Carrera 9"],{"details":{"street_name":[[0,1,"Carrera 9"],[1,2,"Calle 10"]]}})
        self.assertEqual(r["matched_in_order"],2)
        self.assertEqual(len(r["unmatched_road_occurrences"]),1)
    def test_ambiguous_place(self):
        p={("node",1):{"type":"node","id":1,"lon":-75.7,"lat":4.8,"tags":{"name":"Guayabal"}},("node",2):{"type":"node","id":2,"lon":-75.7,"lat":4.81,"tags":{"name":"Guayabal"}}}
        a,r=get_source({"type":"unique_target","names":["Guayabal"],"bbox":[-76,4,-75,5]}, {},p,{})
        self.assertIsNone(a)
        self.assertEqual(r["reason"],"ambiguous_target")

    def test_area_road_waypoint(self):
        roads=RoadIndex([{"id":1,"geometry":[{"lon":-75.700,"lat":4.80},{"lon":-75.69,"lat":4.80}],"tags":{"highway":"tertiary","name":"Rural road"}}])
        area={"properties":{"FID":99,"nombre":"Guayabal"},"geometry":{"type":"Polygon","coordinates":[[[-75.701,4.799],[-75.695,4.799],[-75.695,4.802],[-75.701,4.802],[-75.701,4.799]]]}}
        result,source=roads.area_snap({"names":["Guayabal"]},[area],3000)
        self.assertEqual(source["properties"]["FID"],99)
        self.assertEqual(result["osm_way"],1)
        self.assertLessEqual(result["coordinate"][0],-75.695)
        self.assertAlmostEqual(result["coordinate"][1],4.80)
