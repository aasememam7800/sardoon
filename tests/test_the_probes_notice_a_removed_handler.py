# -*- coding: utf-8 -*-
"""Every probe notices when the handler it drives is cut: the mutation pass.

Split from the same file as the probes themselves: this pass runs every probe a second
time with its signals disconnected, so on its own it costs about as much as the rest.
"""

import unittest

from control_walk import HAVE_QT, PROBES, WalkMixin, WorkspaceFixture  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class EveryProbeNoticesARemovedHandler(WalkMixin, WorkspaceFixture, unittest.TestCase):
    def test_each_probe_would_notice_a_removed_handler(self):
        """The mutation pass: disconnect the control, the probe must go red."""
        still_green = []
        for key, probe in sorted(PROBES.items()):
            ok, _detail = self._run(key, probe, disconnect=True)
            if ok:
                still_green.append(key)
        self.assertEqual(still_green, [],
                         "probes that pass with the handler disconnected, so they assert a copy "
                         "of the control instead of the control: %r" % (still_green,))

