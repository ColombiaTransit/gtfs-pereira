import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from recover_amco_documents import page_flags,official_url,priority
class AMCORecoveryTests(unittest.TestCase):
    def test_header_variations(self):
        self.assertTrue(page_flags("GACETA EXTRAORDINARIA\nÁREA METROPOLITANA\nCentro-Occidente\n8 de abril de 2021")["verified_gazette_text"])
        self.assertFalse(page_flags("Un escrito menciona resolución 159 y ruta 12")["verified_gazette_text"])
    def test_domains(self):
        self.assertTrue(official_url("https://www.amco.gov.co/documentos/12/"))
        self.assertFalse(official_url("https://www.amco.gov.co.example.com/file.pdf"))
        self.assertFalse(official_url("https://example.com/file.pdf"))
    def test_rank(self):
        make=lambda label:{"label":label,"title":"","context":"","url":"https://www.amco.gov.co/documentos/12/"}
        self.assertGreater(priority(make("Resolución 159 rutas transporte público colectivo")),priority(make("Resolución de personal 2026")))
