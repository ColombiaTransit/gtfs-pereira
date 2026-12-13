import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from resolve_tpc_gap_anchors import fold,keys,common_nodes,place_match,bus_way
class AnchorTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(fold("Av. Simón Bolívar"),"avenida simon bolivar")
        self.assertEqual(fold("Cra. 16 Bis"),"carrera 16 bis")
        self.assertEqual(keys("Avenida Santa Mónica (Calle 18)"),{"avenida santa monica","calle 18"})
        self.assertFalse(place_match("guayabal","el guayabal"))
    def test_intersection(self):
        a={"nodes":[1,2],"geometry":[{"lon":-75.7,"lat":4.8},{"lon":-75.71,"lat":4.81}]}
        b={"nodes":[2,3],"geometry":[{"lon":-75.71,"lat":4.81},{"lon":-75.72,"lat":4.82}]}
        self.assertEqual(common_nodes([a],[b]),[{"osm_node_id":2,"coordinate":[-75.71,4.81]}])
    def test_variants(self):
        d=json.loads((Path(__file__).resolve().parents[1]/"research/tpc-gap-route-itineraries.json").read_text())
        self.assertEqual(len(d["routes"]),7)
        self.assertEqual(sum(r["ref"]=="14" for r in d["routes"]),5)
        m=next(r for r in d["routes"] if r["pattern"]=="montelargo")
        self.assertTrue(any("12:35 a.m." in g.get("unresolved_printed_times",[]) for g in m["departure_groups"]))
