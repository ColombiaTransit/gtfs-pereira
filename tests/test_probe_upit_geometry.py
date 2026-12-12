import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from probe_upit_geometry import inspect,FORM
class GeometryTests(unittest.TestCase):
    def test_station_wgs84(self):
        d={"spatialReference":{"wkid":4326},"features":[{"attributes":{"OBJECTID":1,"name":"A"},"geometry":{"x":-75.7,"y":4.8}}]}
        r=inspect(d,72)
        self.assertTrue(r["wgs84_local"])
        self.assertEqual(r["geometry_counts"],{"point":1})
    def test_native_crs_not_wgs84(self):
        d={"spatialReference":{"wkid":3857},"features":[{"attributes":{},"geometry":{"paths":[[[1,2],[3,4]],[[5,6],[7,8]]]}}]}
        r=inspect(d,73)
        self.assertFalse(r["wgs84_local"])
        self.assertEqual(r["geometry_counts"],{"multipart":1})
    def test_invalid_point(self):
        r=inspect({"features":[{"geometry":{"x":None,"y":4.8}}]},72)
        self.assertEqual(r["geometry_counts"],{"invalid_geometry":1})
    def test_exact_form(self):
        self.assertIn("returnGeometry=true",FORM)
        self.assertIn("outFields=&",FORM)
if __name__=="__main__":unittest.main()
