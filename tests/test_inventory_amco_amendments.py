import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from inventory_amco_amendments import relevant,document_records,pagination
from bs4 import BeautifulSoup
BASE="https://www.amco.gov.co/documentos/266/gacetas-metropolitanas-2022/"
class GazetteIndexTests(unittest.TestCase):
    def test_relevance(self):
        self.assertTrue(relevant("Por medio de la cual se modifica la Resolución No. 159 de 2021"))
        self.assertTrue(relevant("Condiciones de operación del transporte público colectivo"))
        self.assertFalse(relevant("Tarifa de taxi y nombramiento"))
    def test_context_isolated(self):
        s=BeautifulSoup('<main><article><a href="/loader.php?lFuncion=visorpdf&amp;id=1">Gaceta 1</a><p>Modificación de la Resolución 159</p></article><article><a href="/loader.php?lFuncion=visorpdf&amp;id=2">Gaceta 2</a><p>Catastro</p></article></main>',"html.parser")
        rows=document_records(s,BASE)
        self.assertEqual(len(rows),2)
        self.assertTrue(rows[0]["tpc_candidate"])
        self.assertFalse(rows[1]["tpc_candidate"])
    def test_pagination(self):
        s=BeautifulSoup('<a href="?page=2">2</a><a href="https://example.com">Siguiente</a>',"html.parser")
        self.assertEqual(pagination(s,BASE,BASE),[BASE+"?page=2"])
