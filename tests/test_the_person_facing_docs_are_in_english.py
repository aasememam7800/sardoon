# -*- coding: utf-8 -*-
"""The documents a person reads are in English, one language, no Arabic left.

He asked for it plainly: a person reading the repository should not meet two
languages in the same set of documents. README.txt was written in Arabic while
every other document beside it was English. The interface keeps its Arabic -
that is a separate thing - and a document does not.

This reads the files whole, not their first lines. It names the files it covers:
`docs/duplicate-strings.md` quotes interface strings on purpose, so the Arabic
there is the interface's, not the document's.
"""
import io
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DOCUMENTS = [
    "README.txt",
    "README_BUILD.md",
    "docs/release-notes.md",
]

ARABIC = re.compile(u"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


class ThePersonFacingDocsAreInEnglish(unittest.TestCase):
    def test_no_document_carries_an_arabic_letter(self):
        problems = []
        for rel in DOCUMENTS:
            for number, line in enumerate(read(rel).splitlines(), 1):
                if ARABIC.search(line):
                    problems.append("%s:%d: %s" % (rel, number, line.strip()[:90]))
        self.assertEqual([], problems,
                         "Arabic is still in a document a person reads:\n"
                         + "\n".join(problems[:10]))

    def test_the_readme_keeps_the_sections_the_arabic_one_had(self):
        """The rewrite is a translation, not a shorter file."""
        text = read("README.txt")
        for heading in ("Sardoon 4 interface (trial)",
                        "How to run it (the portable copy)",
                        "What installs itself and what you do by hand",
                        "Right-click on any file",
                        "New after 4.0.0 (not released yet)",
                        "New in 4.0.0",
                        "New in v3.4.36",
                        "New in v2.0.1",
                        "Features of the previous major release",
                        "Notes"):
            self.assertIn(heading, text, "the readme lost a section: %s" % heading)

    def test_the_readme_still_names_the_ways_to_start(self):
        text = read("README.txt")
        self.assertIn("Sardoon.bat", text)
        self.assertIn("explorer_menu.py --register-shell", text)
        self.assertIn("py -3.11 -m pip install PySide6==6.12.1", text)

    def test_the_build_guide_is_english_and_still_names_its_outputs(self):
        text = read("README_BUILD.md")
        self.assertIn("build_exe.bat", text)
        self.assertIn("dist\\Mihbar", text)
        self.assertIn("build_qt_exe.bat", text)


if __name__ == "__main__":
    unittest.main()
