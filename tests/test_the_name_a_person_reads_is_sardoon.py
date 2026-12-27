"""The documents a person opens name the product Sardoon, in Latin script.

The repository, the folder and the installed program keep their old names on
purpose: those are addresses on somebody's disk, and renaming them breaks an
upgrade. What a reader sees is a different thing - a title, a first sentence -
and that says Sardoon, untranslated, everywhere.
"""
import io
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TITLED = [
    "docs/CONSTITUTION.md",
    "docs/FEATURE-TREE.md",
    "docs/STABILITY-PLAN.md",
]

PROSE = [
    "THIRD_PARTY_LICENSES.md",
]


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8-sig") as fh:
        return fh.read()


def first_line(rel):
    for line in read(rel).splitlines():
        if line.strip():
            return line.strip()
    return ""


class TheNameAPersonReadsIsSardoon(unittest.TestCase):
    def test_the_build_guide_names_the_program_sardoon(self):
        text = read("README_BUILD.md")
        title = first_line("README_BUILD.md")
        self.assertIn("Sardoon", title)
        self.assertNotIn("Mihbar", title)
        # The program a person starts, not the folder it is built into.
        self.assertNotIn("relaunching Mihbar", text)
        self.assertNotIn("keeps Mihbar in the system tray", text)
        # The build output paths are addresses and keep their names.
        self.assertIn("dist\\Mihbar", text)

    def test_the_readme_title_is_sardoon(self):
        self.assertTrue(first_line("README.txt").startswith("Sardoon"),
                        first_line("README.txt"))

    def test_the_documents_are_titled_sardoon(self):
        for rel in TITLED:
            with self.subTest(rel):
                line = first_line(rel)
                self.assertTrue(line.startswith("# Sardoon: "), line)
                self.assertNotIn("SubFlow", line)

    def test_the_licence_file_names_sardoon(self):
        for rel in PROSE:
            with self.subTest(rel):
                text = read(rel)
                self.assertIn("Sardoon bundles or downloads", text)
                self.assertNotIn("SubFlow bundles", text)


if __name__ == "__main__":
    unittest.main()
