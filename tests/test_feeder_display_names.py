import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from feeder_display_names import display_name
from audit_feeder_geometry_outliers import classify_segment
class PresentationTests(unittest.TestCase):
    def test_names(self):
        for old,new in (("PERLA DEL SUR","Perla del Sur"),("LA VIRGINIA","La Virginia"),("VL-PARADA 21","VL-Parada 21"),("UTP","UTP"),("UTP-PARADA 29","UTP-Parada 29"),("ESTADIO II","Estadio II"),("CC UNICENTRO PEREIRA","CC Unicentro Pereira"),("CAI BELMONTE","CAI Belmonte"),("SAN JOAQUÍN ","San Joaquín"),("B. Los Cisnes Av. de las Américas","B. Los Cisnes Av. de las Américas")):
            self.assertEqual(display_name(old),new)
    def test_outlier_classes(self):
        self.assertEqual(classify_segment(7487,542),"detour_review")
        self.assertEqual(classify_segment(10000,9500),"long_spacing_review")
        self.assertIsNone(classify_segment(250,220))
