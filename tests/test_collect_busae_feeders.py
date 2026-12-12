import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from collect_busae_feeders import decode, measure, KNOWN, EXTRA
class BusaeTests(unittest.TestCase):
    def test_polyline(self):
        self.assertEqual(decode("??"),[(0.,0.)])
    def test_invalid(self):
        with self.assertRaises(ValueError):decode("~")
    def test_scope(self):
        self.assertEqual(len(KNOWN),39)
        self.assertEqual(len(EXTRA),7)
        self.assertFalse(set(KNOWN)&EXTRA)
    def test_order(self):
        self.assertTrue(measure([{"sequance":1,"stop_id":4}],None)["valid_stop_sequence"])
        self.assertFalse(measure([{"sequance":2,"stop_id":4}],None)["valid_stop_sequence"])
