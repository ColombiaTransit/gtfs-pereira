import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from repair_feeder_geometry import remove_exact_loop,verify_edges
from build_feeder_gtfs import stop_projection
class GeometryRepairTests(unittest.TestCase):
    def test_exact_loop(self):
        p=[[0,0],[1,1],[2,2],[1,1],[3,3]]
        self.assertEqual(remove_exact_loop(p,1,3),[[0,0],[1,1],[3,3]])
        with self.assertRaises(ValueError):remove_exact_loop(p,1,2)
    def test_directed_road(self):
        a,b=(1,2),(2,3)
        w={1:{"geometry":[{"lon":1,"lat":2},{"lon":2,"lat":3}],"tags":{"highway":"residential","oneway":"yes"}}}
        verify_edges(w,[a,b],[1])
        with self.assertRaises(ValueError):verify_edges(w,[b,a],[1])
    def test_projection_distance(self):
        p=[(-75,4),(-75,4.01),(-75,4.02)]
        st=[{"longitude":-75,"latitude":lat} for lat in (4,4.01,4.02)]
        _,_,d=stop_projection(p,st,9261)
        self.assertEqual(d,[0,1111.95,2223.9])
    def test_no_fake_stop_distance(self):
        p=[(-75,4),(-75,4.01),(-75,4.02)]
        st=[{"longitude":-75,"latitude":lat} for lat in (4,4,4.02)]
        _,_,d=stop_projection(p,st,9261)
        self.assertEqual(d,[None,None,None])
