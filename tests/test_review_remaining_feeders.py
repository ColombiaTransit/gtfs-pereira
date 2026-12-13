import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_remaining_feeders import diagnose,join_gap,signature,TARGETS,UPIT
def stop(i,x,y):return {"sequance":i,"stop_id":i,"stop_name":str(i),"longitude":x,"latitude":y}
class RemainingTests(unittest.TestCase):
    def test_scope(self):self.assertEqual(set(TARGETS),set(UPIT))
    def test_no_reverse(self):
        p=[(-75,4),(-75,4.01),(-75,4.02)]
        self.assertIsNone(diagnose(p,[stop(1,-75,4.02),stop(2,-75,4)])[1])
    def test_exact_slice(self):
        p=[(-75,4),(-75,4.01),(-75,4.02)]
        d,s=diagnose(p,[stop(1,-75,4.005),stop(2,-75,4.015)])
        self.assertAlmostEqual(d["length_m"],1111.95,places=1)
        self.assertAlmostEqual(s[0][1],4.005)
        self.assertAlmostEqual(s[-1][1],4.015)
    def test_gaps(self):
        self.assertEqual(join_gap([[(-75,4),(-75,4.01)],[(-75,4.01),(-75,4)]]),[0,0])
    def test_signature(self):
        a={"members":[{"type":"way","ref":1},{"type":"way","ref":2}]}
        b={"members":a["members"][::-1]}
        self.assertNotEqual(signature(a),signature(b))
