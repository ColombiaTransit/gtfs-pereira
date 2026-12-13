import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from select_feeder_candidates import pair_from_loop
def stop(i,x,y):return {"sequance":i,"stop_id":i,"stop_name":str(i),"longitude":x,"latitude":y}
class SelectionTests(unittest.TestCase):
    def test_same_loop(self):
        path=[(-75,4),(-75,4.01),(-75.01,4.01),(-75.01,4),(-75,4)]
        a=[stop(1,-75,4),stop(2,-75,4.01),stop(3,-75.01,4.01)]
        b=[stop(1,-75.01,4.01),stop(2,-75.01,4),stop(3,-75,4)]
        pair=pair_from_loop(path,[(1,a),(2,b)])
        self.assertIsNotNone(pair)
        self.assertAlmostEqual(pair[0]["last_chainage"],pair[1]["first_chainage"])
    def test_disconnected_patterns(self):
        path=[(-75,4),(-75,4.01),(-75,4.02),(-75,4.03)]
        self.assertIsNone(pair_from_loop(path,[(1,[stop(1,-75,4),stop(2,-75,4.01)]),(2,[stop(1,-75,4.02),stop(2,-75,4.03)])]))
