"""Check FR/EN Android string resource parity without Android SDK dependencies."""
from collections import Counter
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

RES = Path(__file__).resolve().parents[1] / "app/src/main/res"
# Java/Android printf tokens: keep argument indices and conversion types intact.
# Literal percent signs and newlines are not argument tokens.
FORMAT = re.compile(r"%%|%(?:\d+\$)?[-#+ 0,(<]*\d*(?:\.\d+)?(?:[tT][a-zA-Z]|[bBhHsScCdoxXeEfgGaA])")


def tokens(value):
    return Counter(t for t in FORMAT.findall(value) if t != "%%")


def read_strings(path):
    result = {}
    root = ET.parse(path).getroot()
    for element in root.findall("string"):
        name = element.attrib["name"]
        if name in result:
            raise AssertionError(f"Duplicate resource {name}: {path.name}")
        result[name] = "".join(element.itertext())
    return result


class LocalizationTests(unittest.TestCase):
    def test_resource_parity(self):
        default = RES / "values"
        english = RES / "values-en"
        names = ("plx_native.xml", "plx_setup.xml")
        all_keys = set()
        for name in names:
            fr, en = read_strings(default / name), read_strings(english / name)
            self.assertTrue(fr, name)
            self.assertEqual(fr.keys(), en.keys(), name)
            self.assertFalse(all_keys.intersection(fr), name)
            all_keys.update(fr)
            for key, original in fr.items():
                with self.subTest(resource=key):
                    self.assertTrue(original.strip(), key)
                    self.assertTrue(en[key].strip(), key)
                    self.assertEqual(tokens(original), tokens(en[key]), key)
        self.assertEqual(read_strings(default / names[0])["native_language_code"], "fr")
        self.assertEqual(read_strings(english / names[0])["native_language_code"], "en")

    def test_format_token_check(self):
        self.assertEqual(tokens("%1$s: %2$d"), tokens("%2$d — %1$s"))
        self.assertNotEqual(tokens("%1$s"), tokens("%1$d"))
        self.assertNotEqual(tokens("%1$s %1$s"), tokens("%1$s"))
        self.assertEqual(tokens("100%%"), Counter())


if __name__ == "__main__":
    unittest.main()
