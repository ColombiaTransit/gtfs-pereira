import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from match_upit_routes import match,project,line_length,number,norm,corrected_name
class MatchTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"slug":"ruta-4-altagracia","title":"Ruta 4 – Altagracia","label":"CUBA"},
                   {"slug":"ruta-4-camilo-torres","title":"Ruta 4 – Camilo Torres","label":"DOSQUEBRADAS"},
                   {"slug":"troncal-1","title":"Troncal 1","label":"Troncales"},
                   {"slug":"megacable","title":"Megacable"}]
    def test_exact_name(self):
        r=match("Ruta 4 Altagracia","Ruta",self.rows)
        self.assertEqual(r["status"],"unique_identity_candidate")
        self.assertEqual(r["candidates"][0]["slug"],"ruta-4-altagracia")
    def test_number_only_is_review(self):
        r=match("Ruta 4","Ruta",self.rows)
        self.assertEqual(r["status"],"review")
        self.assertEqual(len(r["candidates"]),2)
    def test_trunk(self):
        r=match("Troncal 1 Cuba","Troncal",self.rows)
        self.assertEqual(r["candidates"][0]["slug"],"troncal-1")
    def test_projection(self):
        self.assertEqual(project((10,5),[(0,0),(20,0),(20,20)]),(5,10))
        self.assertEqual(line_length([(0,0),(3,4)]),5)
    def test_pinned_name_corrections(self):
        for oid,raw,expected in [(12,"Ruta 19 - Montel?bano","Ruta 19 - Montelíbano"),(15,"Ruta 16 - Mil?n","Ruta 16 - Milán"),(23,"Ruta 12 - Boquer?n","Ruta 12 - Boquerón"),(28,"Ruta 9 - San Joaqu?n","Ruta 9 - San Joaquín")]:
            self.assertEqual(corrected_name(oid,raw),expected)
        with self.assertRaises(ValueError):corrected_name(23,"Changed")
        self.assertEqual(corrected_name(999,"Boquer?n"),"Boquer?n")
    def test_normalization(self):
        self.assertEqual(norm("Joaquín"),"JOAQUIN")
        self.assertEqual(number("Ruta 04"),"4")
if __name__=="__main__":unittest.main()
