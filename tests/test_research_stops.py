from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from research_stops import kml_points, osm_points, candidates, point, is_stop_role, name_key, route_proximity
class StopTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(name_key("Megabús - Estación Maraya"),name_key("Maraya"))
    def test_unnamed_not_equal(self):
        a=point("a",1,"",(0,0),"bus");b=point("b",2,"",(0,0),"bus")
        self.assertFalse(candidates([a],[b])[0]["same_normalized_name"])
    def test_distance(self):
        a=point("a",1,"A",(0,0),"bus");b=point("b",2,"A",(0.0001,0),"bus")
        self.assertLess(candidates([a],[b])[0]["distance_m"],15)
        self.assertEqual(candidates([a],[b],5),[])
    def test_kml(self):
        raw=b'<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><name>Megabus - Estacion Maraya</name><Point><coordinates>-75,4,0</coordinates></Point></Placemark></kml>'
        self.assertEqual(kml_points(raw)[0]["kind"],"bus")
    def test_osm_roles(self):
        self.assertTrue(is_stop_role("platform_exit_only"))
        self.assertFalse(is_stop_role(""))
    def test_osm_filter(self):
        data={"elements":[{"type":"node","id":1,"lat":4,"lon":-75,"tags":{"highway":"bus_stop"}},{"type":"node","id":2,"lat":4,"lon":-75,"tags":{"railway":"tram_stop","public_transport":"stop_position"}}]}
        self.assertEqual([x["id"] for x in osm_points(data)],["node/1"])
    def test_route_proximity(self):
        routes=[{"attributes":{"objectid":1,"name":"route 1"},"geometry":{"paths":[[[-75,4],[-75,4.01]]]}}]
        p=point("a",1,"A",(-75,4.005),"bus")
        result=list(route_proximity(routes,[p]))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["distance_m"],0)
