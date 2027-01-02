# -*- coding: utf-8 -*-
"""The ordering, which the invariant alone cannot see.

`run_with` hands a fixed sequence and keeps answering the last value once it is
exhausted, so two readings in the same phase always agree and the position of
the snapshot relative to the installer cannot be seen. These two fakes put the
ordering where a case can hold it: one changes the disk when the installer runs,
the other flips on every call.
"""
import unittest
from unittest.mock import patch

import bootstrap


class TheSnapshotIsTakenAfterTheInstaller(unittest.TestCase):
    """The disk changes exactly when `pip` runs, as it does on a real machine."""

    def test_the_report_after_a_successful_install_is_the_installed_state(self):
        state = {"installed": False}
        lines = []

        def fake_have(module):
            return state["installed"] if module == "pysubs2" else True

        def fake_run(argv):
            state["installed"] = True
            return 0, ""

        with patch.object(bootstrap, "have_module", fake_have), \
                patch.object(bootstrap, "out", lines.append), \
                patch.object(bootstrap, "run", fake_run), \
                patch.object(bootstrap, "pinned_requirements",
                             return_value="/pinned/requirements.txt"):
            ok = bootstrap.install_packages()
        text = "\n".join(lines)
        self.assertTrue(ok, "the package was installed and the run returned failure:\n%s" % text)
        self.assertNotIn("FAILED", text, "the report says FAILED after a successful install:\n%s" % text)


class TheReadingsAreOnePerPhase(unittest.TestCase):
    """The answer flips on every call, so a second read in one phase disagrees."""

    def test_one_reading_before_the_install_and_one_after(self):
        state = {"reads": 0}
        lines = []

        def fake_have(module):
            if module != "pysubs2":
                return True
            value = state["reads"] % 2 == 1
            state["reads"] += 1
            return value

        def fake_run(argv):
            return 0, ""

        with patch.object(bootstrap, "have_module", fake_have), \
                patch.object(bootstrap, "out", lines.append), \
                patch.object(bootstrap, "run", fake_run), \
                patch.object(bootstrap, "pinned_requirements",
                             return_value="/pinned/requirements.txt"):
            ok = bootstrap.install_packages()
        text = "\n".join(lines)
        self.assertNotIn("FAILED", text, "the line and the value came from different readings:\n%s" % text)
        self.assertTrue(ok, "the second reading found the package and the run returned failure:\n%s" % text)
        self.assertEqual(state["reads"], 2,
                         "have_module was asked %d times for one package in one run:\n%s"
                         % (state["reads"], text))
