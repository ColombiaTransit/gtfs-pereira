import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_tpc_candidate_legs import ordered
class OrderedLegTests(unittest.TestCase):
    def test_return_to_origin(self):
        a,b=[-75.7,4.8],[-75.69,4.8]
        r=ordered([a,b,a],[{"sequence":1,"label":"origin","coordinate":a},{"sequence":2,"label":"turn","coordinate":b},{"sequence":3,"label":"origin","coordinate":a}])
        self.assertTrue(all(x["status"]=="matched" for x in r))
        self.assertGreater(r[2]["chainage_m"],r[1]["chainage_m"])
    def test_wrong_waypoint(self):
        a,b=[-75.7,4.8],[-75.69,4.8]
        r=ordered([a,b],[{"sequence":1,"label":"wrong","coordinate":[-75.8,4.8]},{"sequence":2,"label":"end","coordinate":b}])
        self.assertEqual(r[0]["status"],"no_ordered_projection")
