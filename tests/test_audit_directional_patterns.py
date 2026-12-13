import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_directional_patterns import ordered_ways, ordered_projections
class DirectionalTests(unittest.TestCase):
    def test_reverse_member(self):
        def way(a,b):
            return {"type":"way","role":"","geometry":[{"lon":x,"lat":y} for x,y in (a,b)]}
        a,b,c=(-75,4),(-75,4.01),(-75,4.02)
        p=ordered_ways({"members":[way(a,b),way(c,b)]})
        self.assertEqual(p[0][-1],p[1][0])
    def test_loop_order(self):
        paths=[[(-75,4),(-75,4.01),(-75.01,4.01),(-75.01,4),(-75,4)]]
        rows=[{"sequence":1,"lon":-75,"lat":4},{"sequence":2,"lon":-75.01,"lat":4.01},{"sequence":3,"lon":-75,"lat":4}]
        result=ordered_projections(paths,rows)
        self.assertGreater(result[-1]["along_m"],result[1]["along_m"])
