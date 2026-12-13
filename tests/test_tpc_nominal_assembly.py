import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from assemble_tpc_nominal_shapes import insert_loop,connect,clean
class AssemblyTests(unittest.TestCase):
    def test_exact_loop(self):
        a,b,c=[-75.7,4.8],[-75.69,4.8],[-75.68,4.8]
        self.assertEqual(insert_loop([a,b,c],[b,a,b],1),[a,b,a,b,c])
        with self.assertRaises(ValueError):insert_loop([a,b,c],[c,a,c],1)
    def test_exact_seam(self):
        a,b,c=[-75.7,4.8],[-75.69,4.8],[-75.68,4.8]
        p,r=connect([a,b],[b,c],lambda _:self.fail("Unexpected routing"))
        self.assertEqual(p,[a,b,c])
    def test_reject_large_gap(self):
        with self.assertRaises(ValueError):
            connect([[-75.7,4.8],[-75.69,4.8]],[[-75.68,4.8],[-75.67,4.8]],lambda _:self.fail("Unexpected routing"))
    def test_connector(self):
        a,b,c,e=[-75.7,4.8],[-75.699,4.8],[-75.6985,4.8],[-75.697,4.8]
        p,r=connect([a,b],[c,e],lambda pts:{"points":{"coordinates":pts}})
        self.assertEqual(p,[a,b,c,e])
        self.assertEqual(r["method"],"private_graphhopper_bus_connector")
