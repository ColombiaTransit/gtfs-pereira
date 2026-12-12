import io
from pathlib import Path
import sys
import unittest
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from research_megacable import inspect_export, inspect_kml
KML=b'<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><LineString><coordinates>-75,4 -75,5</coordinates></LineString></Placemark></kml>'
class ResearchTests(unittest.TestCase):
    def test_kml(self):
        self.assertEqual(inspect_kml(KML),{"Placemark":1,"LineString":1})
    def test_html_rejected(self):
        with self.assertRaises(ValueError): inspect_kml(b"<html/>")
    def test_kmz(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z: z.writestr("doc.kml",KML)
        self.assertEqual(inspect_export(b.getvalue(),"KMZ")["kml"]["doc.kml"]["LineString"],1)
    def test_shp(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z: z.writestr("route.shp",b"test")
        self.assertEqual(inspect_export(b.getvalue(),"Shapefile")["shp_files"],1)
