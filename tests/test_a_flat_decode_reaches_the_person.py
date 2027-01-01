# -*- coding: utf-8 -*-
"""توقيع الهلوسة بيوصل للشخص، مش للتق��ير بس.

العيب: `flat_confidence` كان بيتكتب في ملف التقرير، والشخص اللي بيشغّل
الملف مش بيفتحه - فالسطور اللي الموديل اخترعها بتوصل له زي أي سطور تانية.
التقرير مكا�� مقروء للأسف: المفتاح في `lang.json`، والنص بيتقال على الشاشة.
"""
import io
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

LANG = os.path.join(ROOT, "lang.json")
KEY = ("The model wrote the same confidence on %d of %d line(s), "
       "so these lines may be invented rather than transcribed")


class AFlatDecodeReachesThePerson(unittest.TestCase):
    def strings(self):
        with io.open(LANG, encoding="utf-8") as handle:
            return json.load(handle)

    def test_the_sentence_is_in_both_languages(self):
        strings = self.strings()
        for language in ("ar", "en"):
            self.assertIn(KEY, strings.get(language) or {},
                          "the sentence is missing from %s, so the status line would "
                          "render as its own key" % language)

    def test_the_status_line_is_asked_for_when_the_decode_is_flat(self):
        """السطر بيتطلب من نفس المكان اللي بيكتب التقرير."""
        source = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
        self.assertIn('confidence_data.get("flat_confidence")', source,
                      "nothing reads the flat flag, so it never reaches a person")
        self.assertIn(KEY.split(",")[0], source,
                      "the status line is not asked for")

    def test_a_flat_report_carries_the_count_the_sentence_needs(self):
        import qc
        rows = [(float(i), float(i) + 1, "كلمة") for i in range(5)]
        signals = [{"avg_logprob": -1.123, "no_speech_prob": 0.226,
                    "compression_ratio": 1.1} for _ in range(5)]
        report = qc.confidence_report(rows, signals)
        self.assertTrue(report["flat_confidence"])
        measured = sum(1 for entry in report["segments"] if entry["measured"])
        self.assertEqual(measured, 5,
                         "the sentence's count does not match what the report measured")


if __name__ == "__main__":
    unittest.main()
