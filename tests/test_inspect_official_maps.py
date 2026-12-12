from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from inspect_official_maps import inspect_html, inspect_kml
class MapTests(unittest.TestCase):
    def test_mymaps(self):
        raw=b'<iframe src="https://www.google.com/maps/d/embed?mid=abcDEF123456&amp;ll=4"></iframe>'
        self.assertEqual(inspect_html(raw,"https://megabus.gov.co/")["mymaps_ids"],["abcDEF123456"])
    def test_escaped(self):
        raw=br'<script>["https:\/\/www.google.com\/maps\/d\/embed?mid\u003dabcDEF123456\u0026ll\u003d4"]</script>'
        self.assertEqual(inspect_html(raw,"https://megabus.gov.co/")["mymaps_ids"],["abcDEF123456"])
    def test_relative_asset(self):
        r=inspect_html(b'<a href="/wp-content/mapa-rutas.pdf">map</a>',"https://megabus.gov.co/rutas/")
        self.assertIn("https://megabus.gov.co/wp-content/mapa-rutas.pdf",r["candidates"])
    def test_kml(self):
        raw=b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Terminal</name><Point><coordinates>-75,4</coordinates></Point></Placemark></Document></kml>'
        self.assertEqual(inspect_kml(raw)["geometry_counts"],{"Point":1})
    def test_html_not_kml(self):
        with self.assertRaises(ValueError):inspect_kml(b"<html/>")
