import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_tpc_priority_routes import local_intersections
class PriorityRouteTests(unittest.TestCase):
    def test_intersection(self):
        w=[{"nodes":[1,2],"geometry":[{"lon":-75.88,"lat":4.90},{"lon":-75.881,"lat":4.90}],"tags":{"name":"Calle 5"}},{"nodes":[2,3],"geometry":[{"lon":-75.881,"lat":4.90},{"lon":-75.881,"lat":4.91}],"tags":{"name":"Carrera 8"}}]
        r=local_intersections({"bbox":[-75.90,4.89,-75.87,4.92],"outbound":["Calle 5","Carrera 8"],"return":["Carrera 8","Calle 5"]},w)
        self.assertEqual(r["outbound"][0]["nodes"][0]["id"],2)
    def test_legal_patterns(self):
        rows=json.loads((Path(__file__).resolve().parents[1]/"research/tpc-priority-route-itineraries.json").read_text())["patterns"]
        self.assertEqual(len(rows),5)
        self.assertEqual(next(r for r in rows if r["ref"]=="27")["origin_as_printed"],"Ciudad Jardín (Pereira)")
        self.assertIn("Ciudadela Villa Nova",next(r for r in rows if r["ref"]=="43")["itinerary"])
        self.assertIn("Vereda El Cóngolo",next(r for r in rows if r["ref"]=="43A")["itinerary"])
