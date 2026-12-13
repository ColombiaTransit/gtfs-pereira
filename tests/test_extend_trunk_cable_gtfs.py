import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from extend_trunk_cable_gtfs import blocks,pattern_id,osm_stop_id,projection,TRUNKS,ROUTES,stitch

class NominalTests(unittest.TestCase):
    def test_scope_and_identity(self):
        self.assertEqual(len(TRUNKS),5)
        self.assertEqual(set(ROUTES),{7964,7965,7966,7967})
        self.assertEqual(osm_stop_id("relation/7681712"),"osm:relation:7681712")
        self.assertNotEqual(pattern_id("gondola",661036179,0),pattern_id("gondola",661036179,1))
    def test_nominal_windows(self):
        self.assertEqual(blocks("T1","weekday")[0],(300,510,480))
        self.assertEqual(blocks("T2","sunday_holiday"),[(330,1320,960)])
        self.assertEqual(blocks("MG","weekday"),[(300,1350,90)])
        self.assertEqual(blocks("MG","saturday"),[(300,1260,90)])
        self.assertEqual(blocks("MG","sunday_holiday"),[(360,1200,90)])
    def test_cable_twenty_minutes(self):
        p=[(-75,4),(-75,4.01),(-75,4.02)]
        s=[{"longitude":-75,"latitude":lat} for lat in (4,4.01,4.02)]
        _,times,_=projection(p,s,30,1200)
        self.assertEqual(times,[0,600,1200])
    def test_ordered_way_join(self):
        a,b,c={"lon":-75,"lat":4},{"lon":-75,"lat":4.01},{"lon":-75,"lat":4.02}
        rel={"members":[{"type":"way","geometry":[a,b]},{"type":"way","geometry":[c,b]}]}
        path,gap=stitch(rel)
        self.assertEqual(path,[(-75,4),(-75,4.01),(-75,4.02)])
        self.assertEqual(gap,0)
