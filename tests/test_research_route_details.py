import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from research_route_details import parse_detail

class RouteDetailTests(unittest.TestCase):
    def test_explicit_directions(self):
        html=b'<h1>Megacable</h1><h2>Ida y regreso</h2><p>Ida: A - B - C</p><p>Regreso: C - B - A</p><h2>Horario de atenci\xc3\xb3n</h2><p>Lunes a viernes 7:30</p><iframe src="https://www.google.com/maps/d/embed?mid=abc"></iframe>'
        r=parse_detail(html,"https://megabus.gov.co/ruta/megacable/")
        self.assertEqual(r["direction_text"],{"ida":"A - B - C","regreso":"C - B - A"})
        self.assertEqual(r["resource_links"],["https://www.google.com/maps/d/embed?mid=abc"])
        self.assertEqual(r["schedule_evidence"],[])
    def test_challenge(self):
        r=parse_detail(b"<h1>One moment please</h1>","https://megabus.gov.co/ruta/megacable/")
        self.assertEqual(r["status"],"unconfirmed_page")
if __name__=="__main__":unittest.main()
