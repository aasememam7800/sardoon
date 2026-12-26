# -*- coding: utf-8 -*-
"""Driving a control produces what the manifest says it produces."""

import unittest

from control_walk import HAVE_QT, WalkMixin, WorkspaceFixture, DIALOGS, PROBES, load_manifest, walk  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class EveryProbeAnswers(WalkMixin, WorkspaceFixture, unittest.TestCase):
    # ---- 1. the manifest and the screen agree, both ways -------------------
    def test_probes_produce_their_effect(self):
        failures = []
        for key, probe in sorted(PROBES.items()):
            ok, detail = self._run(key, probe)
            if not ok:
                failures.append("%s: %s" % (key, detail))
        self.assertEqual(failures, [], "controls that did not answer: %r" % (failures,))
