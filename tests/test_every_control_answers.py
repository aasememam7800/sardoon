# -*- coding: utf-8 -*-
"""The manifest and the screen agree in both directions, and every control is wired.

Split out of one 697-line file that the runner killed at its per-file ceiling: the walk
over the window, the probes and the dialog probes each cost enough on Windows that one
file could not finish inside one budget. The tests are the same tests; only the file
boundaries moved.
"""

import unittest

from control_walk import HAVE_QT, WalkMixin, WorkspaceFixture, DIALOGS, load_manifest, walk, wired  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class EveryControlAnswers(WalkMixin, WorkspaceFixture, unittest.TestCase):
    # ---- 1. the manifest and the screen agree, both ways -------------------
    def test_every_control_on_the_screen_is_in_the_manifest(self):
        engine, window = self.make(lang="en")
        on_screen = self._everywhere(window, engine)
        missing = sorted(key for key in on_screen if key not in self.manifest)
        self.assertEqual(missing, [],
                         "controls on the screen that the manifest does not name: %r" % (missing,))

    def test_every_manifest_row_is_still_on_the_screen(self):
        engine, window = self.make(lang="en")
        on_screen = self._everywhere(window, engine)
        gone = sorted(key for key in self.manifest if key not in on_screen)
        self.assertEqual(gone, [],
                         "manifest rows whose control no longer exists: %r" % (gone,))

    # ---- 2. every control is wired ----------------------------------------
    def test_every_control_has_a_handler(self):
        engine, window = self.make(lang="en")
        on_screen = self._everywhere(window, engine)
        dead = []
        for key, row in sorted(self.manifest.items()):
            widget = on_screen.get(key)
            if widget is None:
                continue
            if row["kind"] == "display":
                continue
            if not wired(widget, row):
                dead.append("%s (%s, %r)" % (key, row["kind"], row.get("label")))
        self.assertEqual(dead, [], "controls with nothing connected to them: %r" % (dead,))

    # ---- 3. the probes ----------------------------------------------------

