import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_busae_directions import ordered, slice_path, inspect, original_ways
def stop(i,x,y):return {"sequance":i,"stop_id":i,"stop_name":str(i),"longitude":x,"latitude":y}
class ReviewTests(unittest.TestCase):
    def test_return_clip(self):
        p=[(-75,4),(-75,4.01),(-75.01,4.01),(-75,4)]
        s=[stop(1,-75.01,4.01),stop(2,-75,4)]
        r,c=inspect(p,s,"geojson")
        self.assertTrue(r["trimmed"])
        self.assertEqual(c[0],[-75.01,4.01])
        self.assertEqual(c[-1],[-75,4])
    def test_bad_order(self):
        p=[(-75,4),(-75,4.01),(-75,4.02)]
        self.assertIsNone(ordered(p,[stop(1,-75,4.02),stop(2,-75,4)],50)[0])
    def test_gap_not_bridged(self):
        def way(a,b):return {"type":"way","role":"","geometry":[{"lon":x,"lat":y} for x,y in (a,b)]}
        with self.assertRaises(ValueError):original_ways({"members":[way((-75,4),(-75,4.01)),way((-75,4.02),(-75,4.03))]})
