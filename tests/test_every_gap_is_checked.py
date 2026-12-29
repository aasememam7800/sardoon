# -*- coding: utf-8 -*-
"""الحكم بيبص على كل فراغ، والتغطية تغطية كلام - مش آخر سطر على المدة.

العيب: `transcription_completeness` كان بياخد أطول فراغ بس ويقيس الكلام فيه،
ففراغ صغير فيه كلام كان بيعدّي طول ما الفراغ الأكبر ساكت (موسيقى أو ذيل).
و`coverage` كانت `last_end / total`: ملف نص كلامه مش متفرّغ كان بيطلع تغطيته
100% لأنه آخر سطر فيه عند آخر الملف.

القياس هنا متبدّل بدالة بترجّع كلام لكل مدى، فالحالات بتتكتب بالأرقام من غير
ملفات صوت.
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import qc  # noqa: E402


def rows(*spans):
    return [[start, end, "line %d" % index] for index, (start, end) in enumerate(spans)]


class EveryGapIsChecked(unittest.TestCase):
    def measure(self, spoken):
        """بديل قياس الكلام: قاموس (start, end) -> ثواني كلام."""
        def fake(model, path, start, end, ffmpeg=None):
            for (a, b), seconds in spoken.items():
                if abs(start - a) < 0.01 and abs(end - b) < 0.01:
                    return seconds
            return 0.0
        return fake

    def test_a_small_gap_with_speech_is_reported_beside_a_bigger_silent_one(self):
        """فراغ ١٠..٢٠ ساكت و٣٠..٤٠ فيه ٨ ثواني كلام: الكلام بيتبلّغ عنه."""
        plan = {(10.0, 20.0): 0.0, (30.0, 40.0): 8.0, (50.0, 60.0): 0.0, (0.0, 60.0): 20.0}
        with mock.patch.object(qc, "model_speech_seconds", self.measure(plan)):
            result = qc.transcription_completeness(
                rows((0.0, 10.0), (20.0, 30.0), (40.0, 50.0)), 60.0,
                audio="clip.wav", model=object())
        self.assertNotEqual("truncated", result["verdict"],
                            "an interior gap stopped the file because it was the only one")
        self.assertEqual(1, len(result["gaps_with_speech"]))
        self.assertEqual(30.0, result["gaps_with_speech"][0]["start"])

    def test_the_lead_before_the_first_line_is_a_gap_too(self):
        """السطور بتبدأ عند ٣٠ ثانية، والكلام قبلهم مش مغطى: بيتبلّغ عنه."""
        plan = {(0.0, 30.0): 25.0, (30.0, 60.0): 0.0}
        with mock.patch.object(qc, "model_speech_seconds", self.measure(plan)):
            result = qc.transcription_completeness(
                rows((30.0, 35.0), (35.0, 40.0), (40.0, 45.0), (45.0, 50.0),
                     (50.0, 55.0), (55.0, 58.0)), 60.0,
                audio="clip.wav", model=object())
        self.assertNotEqual("truncated", result["verdict"],
                            "the gap before the first cue stopped the file")
        self.assertEqual(0.0, result["gaps_with_speech"][0]["start"],
                         "the speech before the first line was never probed")

    def test_the_coverage_is_speech_coverage_not_the_last_line(self):
        """نفس آخر سطر، وكلام في الفراغات: التغطية بتنزل تحت ١٠٠%."""
        plan = {(10.0, 20.0): 9.0, (30.0, 40.0): 9.0, (50.0, 60.0): 0.0, (0.0, 60.0): 20.0}
        with mock.patch.object(qc, "model_speech_seconds", self.measure(plan)):
            result = qc.transcription_completeness(
                rows((0.0, 10.0), (20.0, 30.0), (40.0, 50.0), (50.0, 60.0)), 60.0,
                audio="clip.wav", model=object())
        self.assertAlmostEqual(1.0, result["coverage"], places=3)
        self.assertLess(result["speech_coverage"], 1.0,
                        "the report says the file's speech was covered")
        self.assertAlmostEqual(40.0 / 58.0, result["speech_coverage"], places=3)
        self.assertNotEqual("truncated", result["verdict"],
                            "a file whose speech sat in interior gaps was stopped")

    def test_a_silent_tail_is_still_only_a_warning(self):
        """ذيل ساكت (credits أو موسيقى) ما بيتحوّلش لرفض: الفراغات كلها ساكتة."""
        plan = {(40.0, 60.0): 0.0, (0.0, 60.0): 10.0}
        with mock.patch.object(qc, "model_speech_seconds", self.measure(plan)):
            result = qc.transcription_completeness(
                rows((0.0, 40.0)), 60.0, audio="clip.wav", model=object())
        self.assertEqual("suspect", result["verdict"])
        self.assertNotIn("speech_coverage", result,
                         "a file with no speech in any gap got a coverage number it did not earn")

    def test_without_audio_the_numbers_are_unchanged(self):
        """مفيش صوت: نفس الحكم القديم، ومفيش تغطية كلام مخترعة."""
        result = qc.transcription_completeness(rows((0.0, 240.0)), 1200.0)
        self.assertEqual("truncated", result["verdict"])
        self.assertNotIn("speech_coverage", result)


if __name__ == "__main__":
    unittest.main()
