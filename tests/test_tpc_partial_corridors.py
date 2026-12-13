import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from route_tpc_partial_corridors import selected_nodes,measure
class PartialRoutingTests(unittest.TestCase):
    def test_exact_street(self):
        a,b=[-75.7,4.81],[-75.699,4.81]
        p={"points":{"coordinates":[a,b]},"details":{"street_name":[[0,1,"Carrera 9"]]}}
        r,_=measure(p,a,b,"Carrera 9",[-75.71,4.80,-75.69,4.82])
        self.assertTrue(r["accepted_partial_candidate"])
        r,_=measure(p,a,b,"Carrera 10",[-75.71,4.80,-75.69,4.82])
        self.assertFalse(r["accepted_partial_candidate"])
    def test_no_skip(self):
        with self.assertRaises(ValueError):
            selected_nodes({"ref":"26","pattern":"main","junction_sequences":[1,3],"node_ids":[1,2]},[{"ref":"26","pattern":"main","junction_candidates":[]}])
