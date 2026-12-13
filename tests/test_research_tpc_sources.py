import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from research_tpc_sources import is_gazette_page,route_refs
class TPCSourceTests(unittest.TestCase):
    def test_select_regulatory_pages(self):
        self.assertTrue(is_gazette_page("GACETA METROPOLITANA\nÁrea Metropolitana Centro Occidente\n08 ABR 2021"))
        self.assertFalse(is_gazette_page("Court filing mentions Gaceta Metropolitana"))
    def test_route_mentions(self):
        self.assertEqual([x.strip() for x in route_refs("Ruta N° 27\nRuta Nº 3A\nRuta 17")],["27","3A","17"])
