"""Structural regression checks for the FR-source / EN gettext catalogue."""
import ast
from collections import Counter
from pathlib import Path
import re
import unittest

PO = Path(__file__).resolve().parents[1] / "portal/locale/en/LC_MESSAGES/django.po"
FIELD = re.compile(r'^(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+(".*")$')
NAMED_PERCENT = re.compile(r"(?<!%)%\(([^)]+)\)[#0 +\-]*\d*(?:\.\d+)?[hlL]?([diouxXeEfFgGcrsa])")


def read_entries(source):
    entries = []
    fields, flags, active = {}, set(), None

    def finish():
        nonlocal fields, flags, active
        if fields:
            if "msgid" not in fields:
                raise ValueError("Missing msgid")
            entries.append((fields, flags))
        fields, flags, active = {}, set(), None

    for line in source.splitlines():
        line = line.strip()
        if not line:
            finish()
        elif line.startswith("#,"):
            flags.update(flag.strip() for flag in line[2:].split(","))
        elif line.startswith("#"):
            continue
        elif match := FIELD.fullmatch(line):
            active = match[1]
            if active in fields:
                raise ValueError(f"Duplicate field: {active}")
            fields[active] = ast.literal_eval(match[2])
        elif line.startswith('"') and active is not None:
            fields[active] += ast.literal_eval(line)
        else:
            raise ValueError(f"Unsupported catalogue syntax: {line[:60]}")
    finish()
    return entries


def named_tokens(value):
    return Counter(NAMED_PERCENT.findall(value.replace("%%", "")))


def validate(source):
    seen = set()
    errors = []
    headers = 0
    for fields, flags in read_entries(source):
        original = fields["msgid"]
        key = (fields.get("msgctxt"), original)
        if key in seen:
            errors.append(f"Duplicate entry: {key!r}")
        seen.add(key)
        if not original and key[0] is None:
            headers += 1
            if "Language: en\n" not in fields.get("msgstr", ""):
                errors.append("Expected English catalogue header")
            continue
        if "fuzzy" in flags:
            errors.append(f"Fuzzy translation: {key!r}")
        plural = "msgid_plural" in fields
        expected = {"msgstr[0]", "msgstr[1]"} if plural else {"msgstr"}
        actual = {field for field in fields if field.startswith("msgstr")}
        if actual != expected:
            errors.append(f"Incorrect translation fields: {key!r}")
        for field in expected:
            translated = fields.get(field, "")
            if not translated.strip():
                errors.append(f"Empty translation: {key!r} ({field})")
                continue
            reference = fields["msgid_plural"] if field == "msgstr[1]" else original
            if named_tokens(reference) != named_tokens(translated):
                errors.append(f"Named format arguments changed: {key!r} ({field})")
    if headers != 1 or len(seen) <= 1:
        errors.append("Expected one header and at least one message")
    return errors


class CatalogTests(unittest.TestCase):
    def test_english_catalogue(self):
        self.assertEqual(validate(PO.read_text(encoding="utf-8")), [])

    def test_guard_detects_invalid_entries(self):
        header = 'msgid ""\nmsgstr "Language: en\\n"\n\n'
        good = 'msgid "Bonjour %(name)s"\nmsgstr "Hello %(name)s"\n'
        self.assertEqual(validate(header + good), [])
        self.assertTrue(validate(header + good + "\n" + good))
        self.assertTrue(validate(header + good.replace("Hello %(name)s", "")))
        self.assertTrue(validate(header + "#, fuzzy\n" + good))
        self.assertTrue(validate(header + good.replace("Hello %(name)s", "Hello %(user)s")))
        contextual = 'msgctxt "navigation"\n' + good
        self.assertEqual(validate(header + good + "\n" + contextual), [])
        plural = 'msgid "Objet"\nmsgid_plural "Objets"\nmsgstr[0] "Item"\nmsgstr[1] "Items"\n'
        self.assertEqual(validate(header + plural), [])
        self.assertTrue(validate(header + plural.replace('msgstr[1] "Items"\n', "")))


if __name__ == "__main__":
    unittest.main()
