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
sys.path.insert(0, os.path.join(ROOT, "tools"))

# video_clean بيربط tkinter وقت الاستيراد، وصندوق من غير python3-tk مش عنده
# tkinter خالص. الـstub بتاع الشجرة بيتحط هنا لما الحقيقي مش موجود، عشان الملف
# يشتغل على صندوق فاضي مش بس على اللي CI بيثبّت عليه.
try:  # pragma: no cover - الفرع بيعتمد على الصندوق
    import tkinter  # noqa: F401
except Exception:  # noqa: BLE001
    import tkstub

    tkstub.install()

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

    def test_a_silent_tail_does_not_move_the_ratio_verdict(self):
        """عقد بيانات: الذيل الصامت بيان، والحكم بالنسبة ما بيتحركش بيه.

        الاتجاهين اللي كانوا هنا - الترقية والتنزيل - اتشالوا، لأن قياس
        الطاقة مش بيفرّق الكلام عن الضجة. اللي بيقرر بقى تفريغ الذيل عند اللي
        نادى، واللي بيتأكد هنا إن الدالة ما بتقررش.
        """
        result = self._verdict([(0.1, 0.4)], 10.0, tail_speech=0.0)
        self.assertEqual(result["ratio_verdict"], "truncated")
        self.assertEqual(result["verdict"], "truncated",
                         "the function moved the verdict on its own: %r" % (result,))
        self.assertEqual(result["tail_speech_seconds"], 0.0,
                         "the tail measurement is not reported as data: %r" % (result,))


class TheCompletenessSentenceIsInTheTable(unittest.TestCase):
    """الجملة مفتاح في lang.json بالعربي والإنجليزي، والواحدة صيغة تانية.

    السطر اللي بيوصل للشخص بيتبني من مفتاح، ومفتاح مش موجود بيرجع إنجليزي على
    قارئ عربي من غير أي خطأ - فالحالة دي بتسأل الجدول نفسه.
    """

    def setUp(self):
        import json
        with open(os.path.join(ROOT, "lang.json"), encoding="utf-8") as handle:
            self.table = json.load(handle)
        import video_clean
        self.vc = video_clean

    def test_the_refusal_resolves_in_both_locales(self):
        """جملة الرفض مفتاح واحد، ومسجّل في اللغتين، وبيقول اللي اتلقى.

        الصيغة الواحدة اتشالت مع الصيغة اللي كانت بتقول «ما طلعش كلام»: الجملة
        الجديدة مبتقولش رقمًا في نصها، فما بقاش فيه سبب لصيغة تانية، واللي
        بيتقاس هنا إنها مسجّلة في الاتنين ومش إنجليزي متكرر في العربي.
        """
        key = self.vc.COMPLETENESS_TAIL_WORDS_LEFT
        for locale in ("ar", "en"):
            self.assertIn(key, self.table[locale],
                          "the refusal sentence is missing from %r: %r"
                          % (locale, key[:60]))
        self.assertNotEqual(self.table["ar"][key], self.table["en"][key],
                            "the Arabic entry is the English sentence")
        self.assertIn("%.1f", self.table["ar"][key])
        self.assertIn("words after the last line", key)
        self.assertNotIn("produced no words", key)


if __name__ == "__main__":
    unittest.main()
