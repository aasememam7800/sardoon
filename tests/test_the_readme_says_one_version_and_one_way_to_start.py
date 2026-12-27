# -*- coding: utf-8 -*-
"""The readme names no number it can get wrong, and one way to start.

A version typed into prose goes stale the moment the constant moves: the title
said one number while the body said another. The program reports the number, so
the readme does not type it. The instructions a person follows also have to
describe one package, not two: the portable zip has no setup.bat, and the
right-click entry belongs to the installed copy and carries the product name.
"""
import io
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.txt")
VERSION = re.compile(r"\d+\.\d+\.\d+")
CHANGELOG = "New after"


def text():
    with io.open(README, encoding="utf-8-sig") as handle:
        return handle.read()


def instructions():
    """Everything above the changelog: what a person reads to start."""
    whole = text()
    cut = whole.find(CHANGELOG)
    return whole if cut < 0 else whole[:cut]


class TheReadmeSaysOneVersionAndOneWayToStart(unittest.TestCase):
    def test_the_title_names_no_version(self):
        title = instructions().splitlines()[0]
        self.assertIsNone(VERSION.search(title), title)

    def test_the_instructions_type_no_program_or_engine_number(self):
        """A package pin is a package pin; the program's own numbers are the test."""
        body = instructions()
        with io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8") as handle:
            source = handle.read()
        numbers = [re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', source, re.M),
                   re.search(r'^ENGINE_VERSION\s*=\s*"([^"]+)"', source, re.M)]
        for found in numbers:
            self.assertIsNotNone(found)
            self.assertNotIn(found.group(1), body,
                             "the readme types %s" % found.group(1))

    def test_the_program_version_is_one_constant(self):
        import sys
        sys.path.insert(0, ROOT)
        import bootstrap
        with io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8") as handle:
            found = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', handle.read(), re.M)
        self.assertIsNotNone(found)
        self.assertEqual(bootstrap.APP_VERSION, found.group(1))

    def test_the_right_click_entry_carries_the_product_name(self):
        body = instructions()
        self.assertNotIn("Mihbar", body)
        self.assertIn("Extract with Sardoon", body)

    def test_setup_bat_is_not_offered_to_the_portable_copy(self):
        body = instructions()
        self.assertIn("no Setup exe and no setup.bat", body)
        for line in body.splitlines():
            if "setup.bat" in line:
                self.assertTrue(
                    "portable" in line or "installed copy" in line
                    or "after installing" in line,
                    "a line offers setup.bat without saying which package it belongs to: %r" % line)


if __name__ == "__main__":
    unittest.main()
