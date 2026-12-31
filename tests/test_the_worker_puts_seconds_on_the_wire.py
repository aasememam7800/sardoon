# -*- coding: utf-8 -*-
"""العامل بيحط الثواني على السلك، مش جملة مصياغة.

حالات الصف والصفحة بتاخد `worker.Progress` جاهزة، فمفيش حاجة فيها بتعدّي على
`on_progress` بتاع العامل نفسه. لو العامل صاغ الوقت جملة تاني - نفس العيب اللي
الـpull request ده بيصلحه، بس طبقة تحت - كل الحالات هناك تفضل خضرا.
"""
import os
import sys
import threading
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import worker  # noqa: E402
from test_qt import FakeEngine, make_video  # noqa: E402


class NumbersEngine(FakeEngine):
    """process_one بيبلّغ زي المحرك الحقيقي: ثواني، مش جملة."""

    def process_one(self, video, settings, job, on_status, on_progress, on_cue=None, batch=None):
        on_progress(50, 30.0, "half", False, 2.0)
        return ("", "", [], 0)


class TheWorkerPutsSecondsOnTheWire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def test_the_worker_puts_seconds_on_the_wire(self):
        engine = NumbersEngine({}, None)
        video = make_video(None, "one.mp4")
        job = {"cancel": threading.Event()}
        running = worker.TranscribeWorker(engine, [video], engine.load_settings())
        seen = []
        running.progress.connect(seen.append)
        running.run()
        self.assertTrue(seen, "the worker emitted no progress at all")
        payload = seen[0]
        self.assertIsInstance(payload.eta, float,
                              "the worker put something other than seconds on the wire: %r"
                              % (payload.eta,))
        self.assertAlmostEqual(30.0, payload.eta, places=6)
        self.assertAlmostEqual(2.0, payload.speed, places=6)


if __name__ == "__main__":
    unittest.main()
