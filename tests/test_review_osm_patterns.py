import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_osm_patterns import inspect_relation,audit_patterns
class PatternTests(unittest.TestCase):
    def test_geometry(self):
        rel={"id":9768298,"tags":{"ref":"D13"},"members":[{"type":"way","ref":1,"role":"","geometry":[{"lat":4,"lon":-75},{"lat":4,"lon":-75.01}]},{"type":"way","ref":2,"role":"","geometry":[{"lat":4,"lon":-75.01},{"lat":4.01,"lon":-75.01}]}]}
        r=inspect_relation(rel,rel)
        self.assertEqual(r["way_members_with_geometry"],2)
        self.assertEqual(r["gaps_over_10m"],[])
    def test_missing_geometry(self):
        rel={"id":9768298,"tags":{"ref":"D13"},"members":[{"type":"way","ref":1,"role":""}]}
        self.assertEqual(inspect_relation(rel,rel)["way_members_with_geometry"],0)
    def test_permissions(self):
        rel={"id":9525051,"tags":{"ref":"T1"},"members":[{"type":"node","ref":1,"role":"platform_entry_only"},{"type":"node","ref":2,"role":"platform_exit_only"}]}
        a,b=audit_patterns([rel],[])
        self.assertEqual((a["pickup_type"],a["drop_off_type"]),(0,1))
        self.assertEqual((b["pickup_type"],b["drop_off_type"]),(1,0))
        self.assertIsNone(a["lat"])
