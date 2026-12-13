import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from select_tpc_gap_candidates import witness
class SelectionTests(unittest.TestCase):
    def test_ordered_witness(self):
        a,b,c=[-75.7,4.8],[-75.69,4.8],[-75.68,4.8]
        report={"anchors":[{"sequence":1,"label":"start","coordinate":a},{"sequence":2,"label":"end","coordinate":c}]}
        result=witness([a,b,c],report,{7:b},{7:[{"name":"Calle 17"}]},7,"Calle 17",1,2)
        self.assertTrue(result["confirmed_geometric_passage"])
        result=witness([a,b,c],report,{7:b},{7:[{"name":"Calle 18"}]},7,"Calle 17",1,2)
        self.assertFalse(result["confirmed_geometric_passage"])
