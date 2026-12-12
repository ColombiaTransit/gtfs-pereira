import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from private_overpass import interpreter_url, PrivateOverpassAccessError
class PrivateOverpassTests(unittest.TestCase):
    def test_base(self):
        with patch.dict(os.environ,{"API_OVERPASS":"https://example.invalid/api/"}):
            self.assertEqual(interpreter_url(),"https://example.invalid/api/interpreter")
    def test_interpreter(self):
        with patch.dict(os.environ,{"API_OVERPASS":"https://example.invalid/api/interpreter"}):
            self.assertEqual(interpreter_url(),"https://example.invalid/api/interpreter")
    def test_missing(self):
        with patch.dict(os.environ,{"API_OVERPASS":""}):
            with self.assertRaises(PrivateOverpassAccessError):interpreter_url()
    def test_http(self):
        with patch.dict(os.environ,{"API_OVERPASS":"http://example.invalid"}):
            with self.assertRaises(PrivateOverpassAccessError):interpreter_url()
