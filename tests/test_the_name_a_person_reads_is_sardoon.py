# -*- coding: utf-8 -*-
"""Every document a person reads names the product Sardoon, in Latin script.

The repository, the folder and the installed program keep their old names on
purpose: those are addresses on somebody's disk, and renaming one breaks an
upgrade. What a reader sees is a different thing - a title, a sentence, a
label - and that says Sardoon, untranslated, everywhere.

This reads the files whole, not their first lines: a sweep that looks only at
the top of a file is the same shape as a guard that greps for a function name.
Changelogs and dated decision entries are excluded by name, because they are a
record of what was true then and rewriting them would make the record false.
"""
import io
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Read whole. No historical documents here: those say what shipped under the
# old name and stay as they were written.
CURRENT = [
    "README.txt",
    "README_BUILD.md",
    "THIRD_PARTY_LICENSES.md",
    "docs/FEATURE-TREE.md",
    "docs/STABILITY-PLAN.md",
    "docs/vertical-output.md",
    "docs/windows-updates.md",
    "docs/OPERATING-NOTES.md",
    "docs/review-chain.md",
    "docs/quality-gates.md",
    "installer_qt.iss",
]

# Where the old name is an address rather than the product: a path segment, a
# file name, a shortcut, an uninstall key. Renaming these breaks an upgrade.
ADDRESS = re.compile(r"(\\|/)(SubFlow|Mihbar)|"
                     r"(SubFlow|Mihbar)\s?[0-9]?\s?\.(exe|bat|lnk|nsi|iss|spec|vbs)|"
                     r"(SubFlow|Mihbar)4?(_Setup|_bundle|_Running)|"
                     r"subflow4")

CHANGELOG = "الجديد بعد"


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as handle:
        return handle.read()


def current_part(rel, text):
    """Everything above the changelog in the readme; the whole of anything else."""
    if rel != "README.txt":
        return text
    cut = text.find(CHANGELOG)
    return text if cut < 0 else text[:cut]


def product_uses(text):
    """(line number, line) for every mention of the old name that is not an address."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for match in re.finditer(r"SubFlow|Mihbar", line):
            around = line[max(0, match.start() - 40):match.end() + 12]
            if ADDRESS.search(around) or "app data" in line or "uninstall" in line:
                continue
            found.append((number, line.strip()[:120]))
    return found


class TheNameAPersonReadsIsSardoon(unittest.TestCase):
    def test_the_readme_title_is_sardoon(self):
        title = current_part("README.txt", read("README.txt")).splitlines()[0]
        self.assertTrue(title.lstrip("\ufeff").startswith("Sardoon"), title)

    def test_the_documents_are_titled_sardoon(self):
        for rel in ("docs/CONSTITUTION.md", "docs/FEATURE-TREE.md",
                    "docs/STABILITY-PLAN.md"):
            line = next(l for l in read(rel).splitlines() if l.strip())
            self.assertTrue(line.startswith("# Sardoon: "), "%s: %s" % (rel, line))

    def test_no_current_document_names_the_old_product(self):
        problems = []
        for rel in CURRENT:
            text = current_part(rel, read(rel))
            for number, line in product_uses(text):
                problems.append("%s:%d: %s" % (rel, number, line))
        self.assertEqual([], problems,
                         "the old product name is still read as the product:\n"
                         + "\n".join(problems[:10]))

    def test_the_licence_file_names_sardoon(self):
        text = read("THIRD_PARTY_LICENSES.md")
        self.assertIn("Sardoon bundles or downloads", text)
        self.assertNotIn("SubFlow bundles", text)

    def test_the_build_guide_names_the_program_sardoon(self):
        text = read("README_BUILD.md")
        self.assertNotIn("relaunching Mihbar", text)
        self.assertNotIn("keeps Mihbar in the system tray", text)
        # The build output paths are addresses and keep their names.
        self.assertIn("dist\\Mihbar", text)


if __name__ == "__main__":
    unittest.main()
