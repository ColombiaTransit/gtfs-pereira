import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bs4 import BeautifulSoup
from inventory_amco_monthly import month_links,extract_records,deduplicate_documents
BASE="https://www.amco.gov.co/documentos/266/gacetas-metropolitanas-2022/"
class MonthlyTests(unittest.TestCase):
    def test_explicit_category(self):
        soup=BeautifulSoup('<a href="/documentos/300/enero/">1. Enero 2022</a><a href="/documentos/301/febrero/">2. Febrero 2022</a><a href="/documentos/302/enero/">Enero 2021</a><a href="https://other.example/documentos/3/">Marzo 2022</a>',"html.parser")
        self.assertEqual([x["month"] for x in month_links(soup,BASE,2022)],[1,2])
    def test_card_links_and_context(self):
        soup=BeautifulSoup('<main><article><a href="/loader.php?lFuncion=visorpdf&amp;id=1">Gaceta 1.pdf</a><a href="/loader.php?lFuncion=descargar&amp;id=2">Descargar</a><div>Nombre Gaceta 1.pdf Descripción Modifica la Resolución 159 de 2021 Categoría Gacetas</div></article><article><a href="/loader.php?lFuncion=visorpdf&amp;id=3">Gaceta 2.pdf</a><div>Nombre Gaceta 2.pdf Descripción Catastro Categoría Gacetas</div></article></main>',"html.parser")
        records=extract_records(soup,BASE)
        self.assertEqual(len(records),2)
        self.assertTrue(records[0]["tpc_candidate"])
        self.assertFalse(records[1]["tpc_candidate"])
        self.assertEqual(len(records[0]["urls"]),2)
    def test_generic_title_retained(self):
        soup=BeautifulSoup('<main><a href="/loader.php?lFuncion=visorpdf&amp;id=1">Gaceta 123.pdf</a></main>',"html.parser")
        self.assertEqual(extract_records(soup,BASE)[0]["metadata_complete"],False)

    def test_month_without_explicit_year(self):
        soup=BeautifulSoup('<a href="/documentos/300/enero/">1. Enero</a><a href="/documentos/301/febrero-2021/">Febrero</a><a href="/documentos/302/marzo-2022/">Marzo</a>',"html.parser")
        self.assertEqual([x["month"] for x in month_links(soup,BASE,2022)],[1,3])
    def test_deduplicate_incomplete_metadata(self):
        base={"name":"Gaceta 1.pdf","months":[1],"index_urls":["index"]}
        rows=[{**base,"description":"","metadata_complete":False,"urls":["view"]},{**base,"description":"Modifica resolución 159","metadata_complete":True,"urls":["download"]}]
        d=deduplicate_documents(rows)
        self.assertEqual(len(d),1)
        self.assertEqual(set(d[0]["urls"]),{"view","download"})
        self.assertTrue(d[0]["metadata_complete"])
