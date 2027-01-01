# -*- coding: utf-8 -*-
"""الذيل بيتحكم عليه بصوته، والفراغ اللي في النص بينبّه وبيكمّل.

قرار 29 ديسمبر: الفراغ اللي في نص الملف والفراغ اللي قبل أول سطر ينبّهوا
ويكمّلوا، والملف بيتوقف بس لما آخره يكون مقطوع - والقطع بيتقاس بالكلام اللي
بعد آخر سطر، مش بنسبة الذيل للمدة. ملف فيه تحية قصيرة وذيل صامت طويل هو
بالنسبة «مقطوع» وبيوقف التفريغ والحرق، وده العيب اللي الحالة الحقيقية
(`tests/asr_no_speech_e2e.py`، تحية 0.1-0.4 على ملف 10 ثواني) بتمسكه.

القياس هنا على الموديل نفسه: `qc.model_speech_seconds` بيتنده، وبنستبدل
`qc.slice_audio` والـmodel ببديلين بيرجّعوا كلام بعدد الثواني اللي الحالة
عايزاها. الحكم بيتقاس من اللي بيرجع لللي بينادي، مش من حقل جوّه الدالة.
"""
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import qc

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "long_tr_acceptance_571.srt")


class Measured(object):
    """بديل `model_speech_seconds`: بيرجّع كلام بطول محدّد لكل فراغ بالترتيب.

    None معناها «مش عارف»، زي ما الدالة الحقيقية بترجّع لما الـVAD ما يقدرش
    يشتغل - ودي حالة مختلفة عن الصفر.
    """

    def __init__(self, seconds):
        self.seconds = list(seconds)
        self.spans = []

    def __call__(self, model, path, start, end):
        self.spans.append((start, end))
        return self.seconds.pop(0) if self.seconds else 0.0


def judged(rows, duration, seconds):
    """الحكم على صفوف، والكلام في كل فراغ بالطول اللي الحالة بتحدده."""
    measured = Measured(seconds)
    with mock.patch.object(qc, "model_speech_seconds", measured):
        result = qc.transcription_completeness(rows, duration, audio="audio.wav", model=object())
    return result, measured


def srt_rows(path):
    rows = []
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        if len(lines) < 2:
            continue
        match = re.match(r"(\d+):(\d+):(\d+)[,.](\d+) --> (\d+):(\d+):(\d+)[,.](\d+)", lines[1])
        if not match:
            continue
        stamp = lambda h, m, s, ms: int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0
        rows.append((stamp(*match.group(1, 2, 3, 4)), stamp(*match.group(5, 6, 7, 8))))
    return rows


class TheTailIsJudgedByItsAudio(unittest.TestCase):
    def test_the_greeting_reports_the_ratio_verdict_and_the_tail_measurement(self):
        """عقد بيانات: الحكم بالنسبة زي ما هو، وقياس الذيل بيان مش قرار.

        القرار نفسه بقى فوق، عند اللي نادى: بيفرّغ الذيل وبيشوف فيه كلام ولا
        لأ. اللي بيتأكد هنا إن الدالة بترجّع الاتنين ومش بتقرر.
        """
        result, _ = judged([(0.1, 0.4)], 10.0, [0.0])
        self.assertEqual(result["ratio_verdict"], "truncated",
                         "the ratio rule no longer calls this truncated: %r" % (result,))
        self.assertEqual(result["verdict"], "truncated",
                         "the function moved the verdict on its own: %r" % (result,))
        self.assertEqual(result["tail_speech_seconds"], 0.0,
                         "the tail measurement is not reported as data: %r" % (result,))

    def test_a_tail_that_still_carries_speech_stops_the_file(self):
        result, _ = judged([(0.1, 0.4)], 10.0, [9.0])
        self.assertEqual(result["verdict"], "truncated",
                         "a tail with nine seconds of speech continued: %r" % (result,))

    def test_an_interior_gap_warns_and_continues(self):
        result, _ = judged([(0.0, 2.0), (12.0, 14.0)], 30.0, [5.0, 0.0])
        warned = result.get("gaps_with_speech") or []
        self.assertEqual([(item["start"], item["end"]) for item in warned], [(2.0, 12.0)],
                         "the interior gap was not reported as a warning: %r" % (result,))

    def test_the_gap_before_the_first_cue_warns_and_continues(self):
        result, _ = judged([(5.0, 7.0)], 30.0, [4.0, 0.0])
        warned = result.get("gaps_with_speech") or []
        self.assertEqual([(item["start"], item["end"]) for item in warned], [(0.0, 5.0)],
                         "the leading gap was not reported as a warning: %r" % (result,))

    def test_the_report_says_how_much_was_examined_and_how_much_was_not(self):
        rows = srt_rows(FIXTURE)
        result = qc.transcription_completeness(rows, rows[-1][1])
        self.assertEqual(result["gap_seconds_examined"], 0.0)
        self.assertAlmostEqual(result["gap_seconds_not_examined"], 195.86, places=2,
                               msg="the fixture's unexamined gap time moved: %r" % (result,))

    def test_the_cliff_is_a_tenth_of_a_second(self):
        # الحكم النسبي هو اللي بيسأل عنه الاختبار ده، ومحفوظ في
        # `ratio_verdict` جنب الحكم النهائي. الحكم النهائي على الملفين بقى
        # `hole`/`truncated` لأن اللي بين آخر سطر وآخر الملف ما اتقاسش، والغياب
        # مش دليل على إن مفيش كلام - وده مقصود ومش تسريب في الاختبار.
        short = qc.transcription_completeness([(0.1, 0.4)], 9.9)
        self.assertEqual(short["ratio_verdict"], "suspect",
                         "9.9 s is no longer the warning side of the cliff: %r" % (short,))
        self.assertEqual(short["verdict"], "suspect",
                         "a long silent tail is still a warning: %r" % (short,))
        at_ten = qc.transcription_completeness([(0.1, 0.4)], 10.0)
        self.assertEqual(at_ten["ratio_verdict"], "truncated",
                         "10.0 s is no longer the stopping side of the cliff: %r" % (at_ten,))
        self.assertEqual(at_ten["verdict"], "truncated",
                         "a cut tail still stops the file: %r" % (at_ten,))

    def test_without_audio_the_ratio_rule_still_stops(self):
        # مفيش صوت يتقاس: الحكم بالنسبة بيفضل زي ما هو، مش بيتخفف بالتخمين.
        result = qc.transcription_completeness([(0.1, 0.4)], 10.0)
        self.assertEqual(result["verdict"], "truncated")
        self.assertIsNone(result["tail_speech_seconds"])

    def test_a_tail_the_vad_could_not_measure_keeps_the_ratio_verdict(self):
        # VAD رجع «مش عارف»: مفيش دليل على إن الذيل صامت، فالحكم ما بيتغيرش.
        result, _ = judged([(0.1, 0.4)], 10.0, [None])
        self.assertEqual(result["verdict"], "truncated",
                         "an unmeasurable tail was read as a silent one: %r" % (result,))
        self.assertIsNone(result["tail_speech_seconds"])
        self.assertEqual(result["gap_seconds_examined"], 0.0,
                         "an unmeasured gap was counted as examined: %r" % (result,))
