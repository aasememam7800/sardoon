# -*- coding: utf-8 -*-
"""One build path and one installer, and it is the one the release uses.

Five ways to build or install in the repository root meant a person opening it
had to guess which script was the project. The survivor is the Qt path because
that is what the release runs: build-windows.yml builds Sardoon.spec and
publish-installer.yml ships installer_qt.iss. The Tk interface stays - it is
what 4.0.0 shipped - but its duplicate build script and its two NSIS installers
are gone, so there is nothing to guess between.
"""
import io
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SURVIVORS = ("build_qt_exe.bat", "Sardoon.spec", "installer_qt.iss")
GONE = ("build_exe.bat", "subflow.spec", "installer.nsi", "installer_qt.nsi")


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as handle:
        return handle.read()


class OneBuildPathAndOneInstaller(unittest.TestCase):
    def test_the_surviving_path_is_the_qt_one(self):
        for rel in SURVIVORS:
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)

    def test_the_duplicates_are_gone(self):
        for rel in GONE:
            self.assertFalse(os.path.exists(os.path.join(ROOT, rel)),
                             "%s is still there: two ways to build or install" % rel)

    def test_the_release_path_is_the_one_that_survived(self):
        """The survivor is not a guess: the release workflow runs it."""
        build = read(os.path.join(".github", "workflows", "build-windows.yml"))
        self.assertIn("PyInstaller", build)
        self.assertIn("Sardoon.spec", build)
        # The installer the release ships is the Inno one, built from the .iss.
        self.assertIn("ISCC.exe", build)
        self.assertIn("installer_qt.iss", build)


if __name__ == "__main__":
    unittest.main()
