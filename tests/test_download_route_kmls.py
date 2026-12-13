from pathlib import Path
import sys
import unittest
import io
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from download_route_kmls import route_links, dataset_ids, inspect_file
KML=b'<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><LineString><coordinates>-75,4 -75,5</coordinates></LineString></Placemark></kml>'
class RouteKMLTests(unittest.TestCase):
    def test_archive_link(self):
        raw=b'<a href="http://megabus.gov.co/index.php/servicios/rutas/rutas-datos-abiertos/ruta-17-molivento">a</a><a href="http://megabus.gov.co/index.php/servicios/rutas/rutas-datos-abiertos/ruta-17-molivento">b</a>'
        r=route_links(raw)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["archive_url"],"https://archivo.megabus.gov.co/index.php/servicios/rutas/rutas-datos-abiertos/ruta-17-molivento")
    def test_ids(self):
        self.assertEqual(dataset_ids(["https://www.datos.gov.co/Transporte/title/ruy3-3k5r","https://www.datos.gov.co/w/ruy3-3k5r","https://example.org/xxxx-yyyy"]),["ruy3-3k5r"])
    def test_kml(self):
        ext,docs=inspect_file(KML)
        self.assertEqual(ext,"kml")
        self.assertEqual(docs["document"]["geometry_counts"],{"LineString":1})
    def test_kmz(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:z.writestr("doc.kml",KML)
        self.assertEqual(inspect_file(buf.getvalue())[0],"kmz")
    def test_invalid(self):
        with self.assertRaises(ValueError):inspect_file(b"<html/>")
