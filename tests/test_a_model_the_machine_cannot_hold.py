# -*- coding: utf-8 -*-
"""موديل اختاره الشخص وجهاز ما يشيلهوش: الرفض قبل التفريغ، مش موت في نص الملف.

القياس اللي الجدول شايله من صندوق واحد (1.9 جيجا، واحد vCPU، مقطع 25 ثانية،
int8، VmHWM بتاع العملية اللي فرّغت): small 618، medium 1589، وlarge-v3 قتلته
النواة عند 1855 - فالرقم بتاعه أرضية، مش ذروة.

الحالتين اللي بيهمّوا: الرفض بيحصل قبل أي شغل (فالملف بيفضل زي ما هو، مش
ناقص)، والجهاز اللي ذاكرته ما اتقراتش ما بيتوقفش - الغياب مش صفر.
"""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tkstub  # noqa: E402

tkstub.install()

import qc  # noqa: E402
import video_clean as vc  # noqa: E402
from test_suspect_stops_the_chain import _ChainFixture  # noqa: E402


class TheDecisionIsAPureFunction(unittest.TestCase):
    def test_a_model_the_machine_can_hold_is_not_refused(self):
        self.assertIsNone(qc.memory_refusal("medium", 1589),
                          "a machine with exactly the measured peak was refused")
        self.assertIsNone(qc.memory_refusal("medium", 4000))
        self.assertIsNone(qc.memory_refusal("small", 618))

    def test_a_model_the_machine_cannot_hold_is_refused_with_both_numbers(self):
        refusal = qc.memory_refusal("medium", 1200)
        self.assertIsNotNone(refusal, "a machine that cannot hold medium was let through")
        self.assertEqual("medium", refusal["model"])
        self.assertEqual(1589, refusal["needs_mb"])
        self.assertEqual(1200, refusal["free_mb"])
        self.assertFalse(refusal["floor"])

    def test_the_floor_model_says_it_is_a_floor(self):
        refusal = qc.memory_refusal("large-v3", 1800)
        self.assertTrue(refusal and refusal["floor"],
                        "large-v3 is compared as a measurement when it is a floor")

    def test_an_unmeasured_model_is_not_refused(self):
        for quality in ("tiny", "base", "distil-large-v3", ""):
            self.assertIsNone(qc.memory_refusal(quality, 100),
                              "%r has no measurement, so nothing can refuse it" % (quality,))

    def test_a_machine_whose_memory_cannot_be_read_is_not_refused(self):
        with mock.patch.object(qc, "available_memory_mb", return_value=None):
            self.assertIsNone(qc.memory_refusal("large-v3"),
                              "an unreadable memory reading refused the run")


class TheRunRefusesBeforeItDecodes(_ChainFixture):
    """نفس مسار process_one الحقيقي، والذاكرة متظاهرة."""

    def test_a_model_the_machine_cannot_hold_stops_the_run_before_any_decode(self):
        self.settings["quality"] = "medium"
        calls = []
        model = mock.patch.object(vc, "model_for_language", side_effect=lambda *a, **k: calls.append(1) or "small")
        model.start()
        self.addCleanup(model.stop)
        with mock.patch.object(qc, "available_memory_mb", return_value=900):
            with self.assertRaises(RuntimeError) as caught:
                self.transcribe()
        message = str(caught.exception)
        self.assertIn("medium", message, message)
        self.assertIn("1589", message, message)
        self.assertIn("900", message, message)
        self.assertEqual([], calls, "the run reached the model before refusing")
        self.assertFalse(self.out.exists() and list(self.out.iterdir()),
                         "a refused run wrote something into the output folder")


if __name__ == "__main__":
    unittest.main()
