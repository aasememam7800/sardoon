# -*- coding: utf-8 -*-
"""One build path and one installer per interface, and no script that builds nothing.

The repository root carried five ways to build or install, so a person opening
it had to guess which one was the project. Two interfaces are still shipped -
Tk is what 4.0.0 is, and Qt is the newer one - so each keeps exactly one build
script, one spec and one installer, and DECISIONS.md says which builds which.

What went is the duplicate: a second NSIS installer for the Qt app, whose real
installer is the Inno script the release runs.
"""
import io
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TK = ("build_exe.bat", "subflow.spec", "installer.nsi")
QT = ("build_qt_exe.bat", "Sardoon.spec", "installer_qt.iss")
GONE = ("installer_qt.nsi",)


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as handle:
        return handle.read()


class OneBuildPathAndOneInstaller(unittest.TestCase):
    def test_each_shipped_interface_keeps_its_own_path(self):
        for rel in TK + QT:
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)

    def test_the_duplicate_installer_is_gone(self):
        for rel in GONE:
            self.assertFalse(os.path.exists(os.path.join(ROOT, rel)),
                             "%s is still there: two installers for one interface" % rel)

    def test_the_qt_release_path_is_the_one_that_survived(self):
        """Not a guess: the release workflow builds and packages the survivor."""
        build = read(os.path.join(".github", "workflows", "build-windows.yml"))
        self.assertIn("PyInstaller", build)
        self.assertIn("Sardoon.spec", build)
        self.assertIn("ISCC.exe", build)
        self.assertIn("installer_qt.iss", build)

    def test_the_decision_says_which_path_builds_which_interface(self):
        decisions = read("DECISIONS.md")
        for rel in TK + QT:
            self.assertIn(rel, decisions, "DECISIONS.md does not name %s" % rel)


if __name__ == "__main__":
    unittest.main()
