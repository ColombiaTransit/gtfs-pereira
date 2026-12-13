import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_feeder_service import fleet,estimate_cycle,endpoint_gaps,CHOICES
class ServiceReviewTests(unittest.TestCase):
    def test_round_up_fleet(self):
        self.assertEqual(fleet(31,10),4)
        self.assertEqual(fleet(30,10),3)
    def test_cycle(self):
        self.assertEqual(estimate_cycle(12,18),50)
    def test_invalid(self):
        with self.assertRaises(ValueError):fleet(30,0)
        with self.assertRaises(ValueError):estimate_cycle(12,0)
    def test_gaps(self):
        self.assertEqual(endpoint_gaps([(-75,4),(-75,4.01)],[(-75,4.01),(-75,4)]),[0,0])
    def test_explicit_scope(self):
        self.assertEqual(CHOICES,{9847:"UPIT",9270:"UPIT",9817:"UPIT",9802:"OSM"})
