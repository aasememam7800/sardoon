# -*- coding: utf-8 -*-
"""الذيل الصاخب مش دليل على قطع، والذيل الصامت مش دليل على كمال.

الحالة اللي اتقاست على كليب حقيقي (28 ثانية، آخر سطر عند 22): أرضية الطاقة
سمّت الست ثواني الصامتة 6.0 من 6.0 كلام، والحكم اترقّى لـtruncated على القراءة
دي، والملف اترفض برسالة بتقول إن التفريغ وقف بدري - وده حكم على نية المولّد
مش على اللي في الملف. الاختبارين هنا بيقفلوا الاتجاهين: الصاخب ما بيرقّيش،
والصامت لسه بينزّل.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import qc  # noqa: E402


class TheTailIsNotPromotedByItsLoudness(unittest.TestCase):
    def setUp(self):
        self.original = qc.model_speech_seconds
        self.addCleanup(setattr, qc, "model_speech_seconds", self.original)

    def _verdict(self, rows, duration, tail_speech):
        qc.model_speech_seconds = lambda model, path, start, end: tail_speech
        return qc.transcription_completeness(rows, duration, audio="clip.mp4",
                                             model=object())

    def test_a_loud_tail_does_not_make_the_file_truncated(self):
        """الشكل اللي اتقاس: 28 ثانية، آخر سطر 22، والذيل الصامت اتقاس كلام."""
        result = self._verdict([(0.0, 22.0)], 28.0, tail_speech=6.0)
        self.assertNotEqual(
            result["verdict"], "truncated",
            "a loud tail promoted the verdict to truncated: %r" % (result,))
        self.assertEqual(result["ratio_verdict"], "suspect",
                         "this case no longer measures a ratio that says suspect: %r"
                         % (result,))
        self.assertEqual(result["tail_speech_seconds"], 6.0)

    def test_a_silent_tail_still_demotes_the_ratio_verdict(self):
        """الاتجاه التاني لسه شغال: ذيل صامت على حكم بالنسبة المقطوع بينزّله."""
        result = self._verdict([(0.1, 0.4)], 10.0, tail_speech=0.0)
        self.assertEqual(result["ratio_verdict"], "truncated")
        self.assertEqual(result["verdict"], "suspect",
                         "a silent tail no longer demotes the ratio verdict: %r"
                         % (result,))


if __name__ == "__main__":
    unittest.main()
