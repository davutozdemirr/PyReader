import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import language


class LanguageTests(unittest.TestCase):
    def test_preference_round_trip(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            self.assertEqual(language.read_language(), "en")
            for code in ("tr", "en"):
                language.save_language(code)
                self.assertEqual(language.read_language(), code)
            with self.assertRaises(ValueError):
                language.save_language("xx")
            language.location().write_bytes(b"\xff")
            self.assertEqual(language.read_language(), "en")

    def test_labels(self):
        for key, code in language.OPTIONS.items():
            with patch.object(language, "LANGUAGE", code):
                self.assertEqual(language.tr("English", "Türkçe"), key)
