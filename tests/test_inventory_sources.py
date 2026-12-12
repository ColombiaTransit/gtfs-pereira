import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from inventory_sources import catalogue_links,CATALOG
class CatalogueTests(unittest.TestCase):
    def test_routes_and_pagination(self):
        raw=b'<a href="/ruta/troncal-1/">Troncal 1</a><a href="/ruta/megacable/">Megacable</a><a href="/rutas/?paged=2">2</a><a href="https://example.org/ruta/other/">Other</a>'
        routes,pages=catalogue_links(raw,CATALOG)
        self.assertEqual(set(routes),{"troncal-1","megacable"})
        self.assertEqual(pages,{"https://megabus.gov.co/rutas/?paged=2"})
    def test_empty_challenge(self):
        self.assertEqual(catalogue_links(b"<h1>One moment please</h1>",CATALOG),({},set()))
if __name__=="__main__":unittest.main()
