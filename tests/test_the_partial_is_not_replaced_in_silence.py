# -*- coding: utf-8 -*-
"""المحاولة الكاملة بتشيل الجزء اللي سابته المبتورة، وبتقول إنها شالته.

العيب: المحاولة المبتورة بتقول للشخص «الملف الجزئي اتحفظ»، والمحاولة الكاملة
بعدها بتمسحه في نفسها وهي بترتّب الملفات. الجملة الأولى كانت بتبقى غلط من غير
ما حد يقول، واللي بيبص على الفولدر بيلاقي ملف مش موجود بدل ملف قالوا له عليه.
"""
import os
import sys
import threading
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import video_clean as vc  # noqa: E402
from test_suspect_stops_the_chain import _ChainFixture  # noqa: E402


class ThePartialIsNotReplacedInSilence(_ChainFixture, unittest.TestCase):
    def run_with_status(self):
        """نفس التشغيل الحقيقي، ومعه اللي بيتقال للشخص."""
        said = []
        job = {"cancel": threading.Event(), "proc": None}
        try:
            vc.process_one(str(self.video), self.settings, job,
                           said.append, lambda *args, **kwargs: None)
        except RuntimeError as error:
            return said, error
        return said, None

    def test_the_complete_run_says_it_replaced_the_partial(self):
        # نفس شكل المحاولة المبتورة في ملف الجزء: سطر واحد في أول ثانية من
        # ملف أطول منه، والموديل بيقول نفس الكلام على الذيل - فالملف بيقف
        # والجزء بيتحفظ.
        from test_suspect_stops_the_chain import segment
        truncated = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                iter([segment(0, 1, "the only line")]),
                types.SimpleNamespace(duration=20, duration_after_vad=20,
                                      language="en", language_probability=0.9)))
        module = sys.modules.get("faster_whisper")
        self.assertIsNotNone(module, "the whisper stand-in is not loaded")
        self.addCleanup(setattr, module, "WhisperModel", module.WhisperModel)
        module.WhisperModel = truncated
        said, raised = self.run_with_status()
        self.assertIsNotNone(raised, "the first run finished, so this is not the case")
        names = sorted(path.name for path in self.out.iterdir())
        self.assertIn("input.partial.srt", names,
                      "the truncated run left no partial for the second run to replace")

        self.use_complete_transcript()
        said, raised = self.run_with_status()
        self.assertIsNone(raised, "the complete run failed: %r" % (raised,))
        names = sorted(path.name for path in self.out.iterdir())
        self.assertNotIn("input.partial.srt", names,
                         "the complete run kept the fragment beside the finished file")
        told = [vc.render(text) for text in said]
        self.assertTrue([line for line in told if "input.partial.srt" in line],
                        "the partial was removed and nobody was told: %r" % (told,))

    def test_a_run_with_no_partial_says_nothing_about_replacing_one(self):
        self.use_complete_transcript()
        said, raised = self.run_with_status()
        self.assertIsNone(raised, "the complete run failed: %r" % (raised,))
        told = [vc.render(text) for text in said]
        self.assertEqual([], [line for line in told if "partial" in line.lower()],
                         "a run that replaced nothing claimed it replaced something: %r"
                         % (told,))


if __name__ == "__main__":
    unittest.main()
