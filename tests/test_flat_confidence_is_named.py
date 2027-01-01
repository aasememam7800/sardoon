# -*- coding: utf-8 -*-
"""ملف الموديل كتب فيه نفس الثقة على كل سطر بيتسمّى في التقرير.

العيب اللي الحالة دي بتمسكه: سبع جمل عربية مختلفة كلها بنفس `avg_logprob`
ونفس `no_speech_prob` بالظبط - مش سبع قياسات، ده تفريغ واحد اتكرر على ضجة.
الشخص بياخد سطورًا واثقة على كلام ما اتقالش، وده أسوأ من سطر ناقص: الناقص
باين، والغلط بيبان خلص.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import qc  # noqa: E402


def signal(logprob, no_speech=0.226, ratio=1.1):
    return {"avg_logprob": logprob, "no_speech_prob": no_speech,
            "compression_ratio": ratio}


def rows(count):
    return [(float(index), float(index) + 1.0, "كلمة") for index in range(count)]


class FlatConfidenceIsNamed(unittest.TestCase):
    def report(self, signals):
        return qc.confidence_report(rows(len(signals)), signals)

    def test_seven_sentences_with_one_confidence_are_named_flat(self):
        report = self.report([signal(-1.123) for _ in range(7)])
        self.assertTrue(report["flat_confidence"],
                        "a decode that wrote one confidence on seven sentences was "
                        "not named: %r" % (report["flat_confidence"],))

    def test_a_file_whose_confidence_varies_is_not_flat(self):
        report = self.report([signal(-0.9), signal(-1.1), signal(-1.3), signal(-0.7)])
        self.assertFalse(report["flat_confidence"],
                         "a normal file was called flat")

    def test_two_identical_rows_are_not_a_signature(self):
        """سطرين بنفس الرقم ممكن يحصلوا بالصدفة؛ التوقيع محتاج تلاتة."""
        report = self.report([signal(-1.123), signal(-1.123)])
        self.assertFalse(report["flat_confidence"])

    def test_unmeasured_rows_do_not_make_a_file_flat(self):
        """اللي ما اتقاسش مش دليل: تلات صفوف من غير إشارات مش توقيع."""
        report = qc.confidence_report(rows(4), [None, None, None, None])
        self.assertFalse(report["flat_confidence"])


if __name__ == "__main__":
    unittest.main()
