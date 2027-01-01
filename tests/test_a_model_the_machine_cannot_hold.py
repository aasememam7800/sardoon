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
import types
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


class TheRunRefusesBeforeItDecodes(_ChainFixture, unittest.TestCase):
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


class TheFloorReachesThePerson(unittest.TestCase):
    """جملة «على الأقل» هي المكان الوحيد اللي الفرق بيوصل فيه لقارئ.

    large-v3 ما خلّصش: الرقم بتاعه هو أعلى حاجة اتشافت قبل ما النواة تقتله.
    جملة بتقول «حوالي» على رقم زي ده بتدّعي قياسًا مش موجود، والحالة دي
    بتقرا الجملة اللي بتطلع من التشغيل نفسه، مش الثابت.
    """

    def message_for(self, quality, free_mb):
        fixture = _ChainFixture("run")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.settings["quality"] = quality
        with mock.patch.object(qc, "available_memory_mb", return_value=free_mb):
            with self.assertRaises(RuntimeError) as caught:
                fixture.transcribe()
        return str(caught.exception)

    def test_the_floor_model_says_at_least_and_does_not_claim_a_peak(self):
        message = self.message_for("large-v3", 1800)
        self.assertIn("at least", message, message)
        self.assertIn("1855", message, message)
        self.assertNotIn("about", message,
                         "the floor model's sentence claims a measured peak: %r" % (message,))

    def test_a_measured_model_says_about(self):
        message = self.message_for("medium", 1200)
        self.assertIn("about", message, message)
        self.assertNotIn("at least", message, message)


class TheWindowsReaderAnswersOrSaysItCannot(unittest.TestCase):
    """`GlobalMemoryStatusEx` مقروء على لينكس بموديل مستعار، والنداء الفاشل None."""

    class FakeCtypes(object):
        class Structure(object):
            pass

        c_ulong = int
        c_ulonglong = int

        @staticmethod
        def sizeof(structure):
            return 0

        @staticmethod
        def byref(value):
            return value

        def __init__(self, result, available_bytes):
            self.result = result
            self.available_bytes = available_bytes
            fake = self

            class Kernel32(object):
                @staticmethod
                def GlobalMemoryStatusEx(status):
                    status.ullAvailPhys = fake.available_bytes
                    return fake.result
            self.windll = types.SimpleNamespace(kernel32=Kernel32())

    def test_a_successful_call_answers_megabytes(self):
        fake = self.FakeCtypes(1, 3 * 1024 * 1024 * 1024)
        self.assertEqual(3072, qc._windows_available_mb(fake))

    def test_a_failed_call_answers_none_rather_than_zero(self):
        fake = self.FakeCtypes(0, 0)
        self.assertIsNone(qc._windows_available_mb(fake),
                          "a failed call read as zero memory, which refuses every run")

    def test_the_platform_chooses_the_reader(self):
        with mock.patch.object(qc, "_windows_available_mb", return_value=1234) as windows:
            self.assertEqual(1234, qc.available_memory_mb(platform="nt"))
            windows.assert_called_once()
        with mock.patch.object(qc, "_linux_available_mb", return_value=4321) as linux:
            self.assertEqual(4321, qc.available_memory_mb(platform="posix"))
            linux.assert_called_once()


if __name__ == "__main__":
    unittest.main()
