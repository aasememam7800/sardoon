# -*- coding: utf-8 -*-
"""المحاولة المكمّلة بتحكم على الملف كله، مش على الذيل اللي كمّلت منه.

المولّد بيرجع من نقطة الاستكمال، فالصفوف اللي المحاولة اللي قبلها فرّغتها مش
بتمر على الحلقة. الحكم على الذيل لوحده معناه إن فراغ في نص الملف - فيه كلام
مسموع - ما حدش شافه، والملف بيتقال عليه «سليم» وهو ما اتقاسش.
"""
import ast
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import qc  # noqa: E402
import video_clean  # noqa: E402


class TheWholeFileIsJudged(unittest.TestCase):
    def test_the_saved_rows_and_the_new_ones_are_both_judged(self):
        saved = [(0.0, 4.0, "first"), (5.0, 9.0, "second")]
        decoded = [(200.0, 204.0, "tail")]
        self.assertEqual(saved + decoded,
                         video_clean.completeness_rows(saved, decoded))

    def test_a_resume_with_no_saved_rows_is_the_new_rows(self):
        decoded = [(10.0, 12.0, "only")]
        self.assertEqual(decoded, video_clean.completeness_rows((), decoded))

    def test_the_judgement_sees_the_start_of_the_file_not_only_the_tail(self):
        """العيب: الذيل مغطّى، فالحكم بيقول سليم، وأول الملف ما اتقاسش.

        الحكم بيرجّع أول سطر عنده - `first_start`. على الذيل لوحده أول سطر هو
        أول الذيل، يعني الحكم شاف نص الملف بس. على الملف كله أول سطر هو أول
        الملف، والفراغ اللي في النص بقى جوه اللي بيتقاس.
        """
        total = 240.0
        saved = [(0.0, 6.0, "opening"), (8.0, 20.0, "more")]
        decoded_tail = [(230.0, 239.0, "closing")]
        tail = qc.transcription_completeness(decoded_tail, total)
        whole = qc.transcription_completeness(
            video_clean.completeness_rows(saved, decoded_tail), total)
        self.assertEqual(230.0, tail["first_start"],
                         "the tail alone is judged from the tail's first row")
        self.assertEqual(0.0, whole["first_start"],
                         "the whole file is judged from the file's first row")
        self.assertEqual(tail["last_end"], whole["last_end"],
                         "both judge the same end")

class TheVerdictItselfChanges(unittest.TestCase):
    """الحكم نفسه بيتغيّر، مش حقل بيتقرا في التقرير.

    الحكم ما بيقراش `first_start`؛ بيقرر من آخر سطر، والذيل، والتغطية، ومسح
    الصوت على أكبر فراغ. فالتست اللي بيثبّت `first_start` بيثبت حقل، والحكم
    ممكن يفضل زي ما هو. هنا الفراغ في نص الملف، والصوت بيقول إن فيه كلام
    مسموع، واللي المفروض يحصل إن الحكم يبقى truncated.
    """

    def judge(self, rows, total, spoken):
        original = qc.model_speech_seconds
        asked = []

        def measure(model, audio, start, end):
            asked.append((start, end))
            return spoken

        qc.model_speech_seconds = measure
        try:
            result = qc.transcription_completeness(rows, total, audio="track", model=object())
        finally:
            qc.model_speech_seconds = original
        return result, asked

    def test_a_hole_before_the_tail_is_named_and_the_file_continues(self):
        total = 40.0
        saved = [(0.0, 4.0, "opening")]
        tail = [(35.5, 39.5, "closing")]
        whole, asked = self.judge(video_clean.completeness_rows(saved, tail), total, 30.0)
        self.assertNotEqual("truncated", whole["verdict"],
                            "a hole in the middle stopped the file instead of warning about it")
        self.assertEqual({"start": 4.0, "end": 35.5},
                         {"start": whole["speech_gap"]["start"], "end": whole["speech_gap"]["end"]},
                         "the verdict must name the gap it found")
        self.assertEqual([(4.0, 35.5)], asked, "the scan must be asked about the hole in the middle")

    def test_the_tail_alone_sees_the_speech_before_its_first_row(self):
        """الذيل لوحده بقى بيشوف الكلام اللي قبل أول سطر: الفراغ الأول بيتقاس.

        الشكل القديم (الحكم على الذيل لوحده بيطلع سليم) كان جزء من العيب: الفراغ
        اللي قبل أول سطر ما كانش بيتقاس خالص. اللي لسه مش باين من الذيل هو إن
        الفتحة فتحة - من الذيل هي مجرد بداية الفراغ - وده اللي النداء في الكود
        بيتجنبه بإنه يبعت الملف كله (الاختبار اللي تحته).
        """
        tail = [(35.5, 39.5, "closing")]
        alone, asked = self.judge(tail, 40.0, 30.0)
        self.assertNotEqual("truncated", alone["verdict"],
                            "the gap before the first row stopped the file")
        self.assertEqual(0.0, alone["gaps_with_speech"][0]["start"],
                         "the speech before the first line was not counted")
        self.assertEqual([(0.0, 35.5)], asked,
                         "the gap before the first line was not probed")

    def test_quiet_in_the_hole_keeps_the_verdict_ok(self):
        """فراغ صامت مش قطع: الحكم ما بيتغيّرش لمجرد إن فيه فراغ."""
        whole, _ = self.judge(video_clean.completeness_rows([(0.0, 4.0, "a")], [(35.5, 39.5, "b")]),
                              40.0, 0.5)
        self.assertEqual("ok", whole["verdict"])


class TheJudgementUsesThatList(unittest.TestCase):
    """الحكم في الكود بيتنده بالقايمة دي، مش بـdecoded_rows لوحدها."""

    def test_the_call_site_passes_the_whole_file(self):
        source = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
        calls = []
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.Call):
                continue
            function = node.func
            name = getattr(function, "attr", None) or getattr(function, "id", None)
            if name == "transcription_completeness":
                calls.append(node)
        # المسار بقى فيه حكمين: واحد على التفريغ في `_process_one`، وواحد على
        # صفوف الترجمة في `after_transcribe`. العدّ على الملف كله بقى بيقيس
        # حاجة تانية، فالسؤال بقى عن الحكم اللي بيتبني له قايمة هنا - وده
        # التفريغ، ولسه لازم ياخد الملف كله مش الذيل.
        judging = [call for call in calls
                   if call.args and isinstance(call.args[0], ast.Call)
                   and getattr(call.args[0].func, "id", None) == "completeness_rows"]
        self.assertEqual(1, len(judging), "expected exactly one judgement handed a list built here")
        self.assertEqual("completeness_rows", getattr(judging[0].args[0].func, "id", None),
                         "the judgement must be handed the whole file, not the tail")


def test_two_interruptions_leave_a_hole_and_the_file_is_not_complete():
    """وقفتين ورا بعض بيسيبوا فراغ في نص الملف وذيل نضيف - والحكم مايقولش «سليم».

    المحاولة الأولى وقفت عند 40 ثانية، والتانية كمّلت من 80 لآخر الملف: الذيل
    مقفول لآخر ثانية، فالحكم بالنسبة بيقول «سليم»، والكلام اللي بين 40 و80 مش
    موجود في الملف ولا في أي حاجة بتقول إنه ناقص. ده اللي كان بيعدّي.
    """
    rows = [(0.0, 40.0, "a"), (80.0, 120.0, "b")]
    result = qc.transcription_completeness(rows, 120.0)
    assert result["tail_gap"] == 0.0, "the fixture is no longer a clean tail"
    assert result["verdict"] == "hole", (
        "a file with a hole in the middle still reads %r" % (result["verdict"],))
    assert result["hole"]["checked"] is False, result["hole"]
    assert result["hole"]["start"] == 40.0 and result["hole"]["end"] == 80.0, result["hole"]


def test_a_covered_file_with_a_clean_tail_is_still_ok():
    """الحد التاني: ملف متغطي لآخره مش بيتحمر بسبب القاعدة الجديدة."""
    rows = [(0.0, 40.0, "a"), (40.0, 120.0, "b")]
    result = qc.transcription_completeness(rows, 120.0)
    assert result["verdict"] == "ok", result
    assert "hole" not in result, result

if __name__ == "__main__":
    unittest.main()
