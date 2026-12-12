import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from refine_busae_candidates import near_side,timing_class,ORDERS
class RefinementTests(unittest.TestCase):
    def test_side(self):
        p=(-75.001,4.005);path=[(-75,4),(-75,4.01)]
        self.assertGreater(near_side(p,path)["signed_left_m"],0)
        self.assertLess(near_side(p,path[::-1])["signed_left_m"],0)
    def test_time_placeholders(self):
        self.assertEqual(timing_class([{"stop_time":"00:12"},{"stop_time":"0"},{"stop_time":"00:15"}]),"monotone_positive_controls")
        self.assertEqual(timing_class([{"stop_time":"00:12"},{"stop_time":"00:03"}]),"nonmonotone_positive_controls")
    def test_c24_omissions(self):
        self.assertEqual(set(range(1,24))-set(ORDERS[9281]),{21,22})
