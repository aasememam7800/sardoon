# -*- coding: utf-8 -*-
"""The dialog probes answer too, and each of them notices a removed handler.
"""

import unittest

from control_walk import HAVE_QT, WalkMixin, WorkspaceFixture, DIALOGS, DIALOG_PROBES, load_manifest, walk  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class EveryDialogProbeAnswers(WalkMixin, WorkspaceFixture, unittest.TestCase):
    # ---- 1. the manifest and the screen agree, both ways -------------------
    def test_dialog_probes_produce_their_effect(self):
        failures = []
        for key, probe in sorted(DIALOG_PROBES.items()):
            name = key.split(".")[0]
            _engine, window = self.make(lang="en")
            dialog = DIALOGS[name](window, _engine)
            dialog.show()
            self.app.processEvents()
            widget = walk(dialog, name).get(key)
            if widget is None:
                failures.append("%s: not on the dialog" % key)
                continue
            ok, detail = probe(self, dialog, window, _engine, widget, self.app)
            if not ok:
                failures.append("%s: %s" % (key, detail))
            dialog.hide()
        self.assertEqual(failures, [], "dialog controls that did not answer: %r" % (failures,))

    def test_each_dialog_probe_would_notice_a_removed_handler(self):
        still_green = []
        for key, probe in sorted(DIALOG_PROBES.items()):
            name = key.split(".")[0]
            _engine, window = self.make(lang="en")
            dialog = DIALOGS[name](window, _engine)
            dialog.show()
            self.app.processEvents()
            widget = walk(dialog, name).get(key)
            if widget is None:
                continue
            # currentIndexChanged is here because a combo's handler is not
            # clicked, toggled or pressed: without it, no probe on a combo could
            # ever be shown to go red, and every combo row stayed unprovable for
            # that reason alone rather than for a missing probe.
            for signal_name in ("clicked", "toggled", "pressed", "currentIndexChanged"):
                try:
                    getattr(widget, signal_name).disconnect()
                except Exception:
                    pass
            ok, _detail = probe(self, dialog, window, _engine, widget, self.app)
            if ok:
                still_green.append(key)
            dialog.hide()
        self.assertEqual(still_green, [], "dialog probes that pass with the handler disconnected: %r" % (still_green,))

# ---- the probes ---------------------------------------------------------
# Each returns (True, "") when the control produced the effect the manifest
# names, and (False, "what was expected and what happened") when it did not.

