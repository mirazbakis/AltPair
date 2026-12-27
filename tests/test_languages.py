"""The page's languages: tags to files, and that every file fits the English texts."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from altpair import languages

FILES = sorted((ROOT / "altpair" / "assets" / "languages").glob("*.json"))


class Languages(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(languages.code("tr-TR"), "tr")
        self.assertEqual(languages.code("zh-TW"), "zh-Hant")
        self.assertEqual(languages.code("zh-Hans-HK"), "zh-Hans")
        self.assertEqual(languages.code("pt-BR"), "pt-BR")
        self.assertIn(languages.code("pt-AO"), ("pt-BR", "pt-PT"))
        self.assertEqual(languages.code("en-GB"), "en")
        self.assertIsNone(languages.code("../../state"))

    def test_the_first_known_language_is_used(self):
        self.assertEqual(languages.find(["xx", "de-AT", "tr"])["language"], "de")
        self.assertIsNone(languages.find(["en-US", "de"])["words"])

    def test_every_file_has_every_text(self):
        self.assertGreaterEqual(len(FILES), 44)
        keys = set(json.loads(FILES[0].read_text(encoding="utf-8")))
        for file in FILES:
            words = json.loads(file.read_text(encoding="utf-8"))
            self.assertEqual(set(words), keys, file.name)
            for english, text in words.items():
                self.assertTrue(text.strip(), (file.name, english))
                holes = lambda s: sorted(re.findall(r"\{\d\}", s))
                self.assertEqual(holes(english), holes(text), (file.name, english))


if __name__ == "__main__":
    unittest.main()
