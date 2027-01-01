# -*- coding: utf-8 -*-
"""الملف المترجم بيقول غطّى إيه، مش بس اللي اتكتب فيه.

العيب: مسار الترجمة في `after_transcribe` بيفحص المدى مقابل النص، وبيسيب
`qc.transcription_completeness` من غير ما يتنادى. فترجمة بتسيب سطور - أو
ترجمة من تفريغ مقطوع - بتطلع ملف باسم نضيف، ومحدش قال إنه ما غطّاش الوسائط.
الاسم هو اللي بيقراه الشخص في الفولدر، فلازم يقول.

الحكم نفسه متاح على الصفوف المترجمة: `transcription_completeness` بياخد
الصفوف ومدة الوسائط، والاتنين موجودين في المسار ده.
"""
import ast
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import qc  # noqa: E402
import video_clean  # noqa: E402

SOURCE = open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()


def translation_holder():
    tree = ast.parse(SOURCE)
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        body = ast.get_source_segment(SOURCE, node) or ""
        if "translate_rows" in body:
            return node
    return None


class TheTranslatedFileCarriesItsCoverageTest(unittest.TestCase):
    def test_the_verdict_is_available_on_translated_rows(self):
        """الصفوف المترجمة بتتحكم بنفس الحكم: صف واحد على ٦٠ ثانية مقطوع."""
        short = qc.transcription_completeness([[0.0, 5.0, u"نص"]], 60.0)
        # ملف مغطّى: السطور متلاصقة، فالفراغ الداخلي مش هو اللي بيتحكم عليه هنا -
        # الثقب ليه حالته في tests/test_a_resumed_run_judges_the_whole_file.py.
        full = qc.transcription_completeness(
            [[0.0, 5.0, u"نص"], [5.0, 50.0, u"نص"], [50.0, 58.0, u"نص"]], 60.0)
        self.assertEqual(short["verdict"], "truncated")
        self.assertEqual(full["verdict"], "ok")

    def test_a_translation_that_stops_early_is_named_as_partial(self):
        """الاسم بيقول مقطوع، زي ما اسم التفريغ بيقول."""
        name = video_clean.translated_output_name("clip", "ar", 0, verdict="truncated")
        self.assertTrue(
            name.endswith(".partial.srt"),
            "a translation whose rows stop at 5 s of a 60 s file was named %r, which reads as a "
            "finished file: the completeness verdict never reaches the name" % name)

    def test_a_translation_that_covers_the_media_keeps_its_plain_name(self):
        name = video_clean.translated_output_name("clip", "ar", 0, verdict="ok")
        self.assertEqual(name, "clip_ar.srt")

    def test_an_unknown_verdict_is_not_called_complete(self):
        """«مش معروف» مش «تمام»: نفس القاعدة اللي في التفريغ."""
        name = video_clean.translated_output_name("clip", "ar", 0, verdict="unknown")
        self.assertTrue(name.endswith(".partial.srt"))

    def test_the_answer_travels_from_the_judgement_to_the_name(self):
        """الوصل: نفس الصفوف اللي بتتحكم هي اللي بتسمّي الملف.

        لما الحكم والاسم كانوا في مكانين، المسار كان بيسأل الحكم ويرميه
        ويكتب الاسم من غيره - والاختبارات تفضل خضر. الدالة الواحدة دي هي
        اللي بتخلي الجواب ما يتفوتش.
        """
        name, verdict, coverage = video_clean.translated_output(
            "clip", "ar", 0, [[0.0, 5.0, u"نص"]], 60.0)
        self.assertEqual("truncated", verdict)
        self.assertTrue(name.endswith(".partial.srt"),
                        "the verdict was %r and the name was %r: the answer the judgement "
                        "gave did not reach the name" % (verdict, name))
        self.assertLess(coverage, 0.5)

    def test_a_translation_that_covers_the_media_is_not_partial(self):
        name, verdict, _coverage = video_clean.translated_output(
            "clip", "ar", 0,
            [[0.0, 5.0, u"نص"], [5.0, 50.0, u"نص"], [50.0, 58.0, u"نص"]], 60.0)
        self.assertEqual("ok", verdict)
        self.assertEqual("clip_ar.srt", name)

    def test_a_missing_duration_is_unknown_and_not_called_complete(self):
        """من غير مدة مفيش حكم - و«مش معروف» مش «تمام»."""
        name, verdict, _coverage = video_clean.translated_output(
            "clip", "ar", 0, [[0.0, 5.0, u"نص"]], None)
        self.assertEqual("unknown", verdict)
        self.assertTrue(name.endswith(".partial.srt"))

    def test_the_name_reads_the_verdict_the_run_recorded(self):
        """الحكم اللي القرار قاله هو اللي بيسمّي الملف، مش إعادة حساب بالنسبة.

        نفس الصفوف اللي بتحكم على الملف لوحدها بتطلع «مقطوع» بالنسبة، والحكم
        اللي اتحسب على الصوت قال «مش مقطوع» - والاسم لازم يقول التاني.
        """
        rows = [[0.0, 5.0, u"نص"]]
        recomputed = qc.transcription_completeness(rows, 60.0)
        self.assertEqual("truncated", recomputed["verdict"],
                         "the fixture no longer reproduces the ratio-only answer")
        name, verdict, coverage = video_clean.translated_output(
            "clip", "ar", 0, rows, 60.0,
            recorded={"verdict": "suspect", "coverage": 0.08})
        self.assertEqual("suspect", verdict)
        self.assertEqual("clip_ar.srt", name,
                         "a file the decision let continue was named %r, which reads as partial"
                         % (name,))
        self.assertAlmostEqual(0.08, coverage, places=3)

    def test_a_recorded_truncated_still_names_the_file_partial(self):
        name, verdict, _coverage = video_clean.translated_output(
            "clip", "ar", 0, [[0.0, 5.0, u"نص"]], 60.0,
            recorded={"verdict": "truncated", "coverage": 0.08})
        self.assertEqual("truncated", verdict)
        self.assertTrue(name.endswith(".partial.srt"))

    def test_both_names_follow_the_one_decision(self):
        """قرار واحد بيسمّي الملفين: اللي ما اتوقفش ما بيتسمّاش `.partial`.

        الحالة اللي بتكمّل بقت حكم النسبة نفسه (ذيل طويل وتغطية عالية =
        «مش متأكد»)، لأن صوت الذيل ما بقاش بيحرّك الحكم. واللي بيتأكد هنا إن
        الاسمين - التفريغ والترجمة - بيقروا نفس القرار، مش إن حد فيهم بيعيد
        الحساب بقاعدة تانية.
        """
        rows = [[0.1, 0.4]]
        covering = qc.transcription_completeness([[0.0, 14.0]], 20.0)
        loud = {"seconds": [6.0]}

        quiet_decision = covering
        self.assertEqual("suspect", quiet_decision["verdict"],
                         "the ratio no longer warns on a long tail with coverage: %r"
                         % (quiet_decision,))
        name, verdict, _coverage = video_clean.translated_output(
            "hello", "ar", 0, [[0.0, 14.0]], 20.0, recorded=quiet_decision)
        self.assertEqual("suspect", verdict)
        self.assertEqual("hello_ar.srt", name,
                         "a file the decision let continue was named %r" % (name,))
        self.assertNotIn(quiet_decision["verdict"], ("truncated", "unknown"),
                         "the transcription file would be named partial from this decision")

        def decide(plan):
            model = type("M", (), {"__call__": None})()
            answers = list(plan["seconds"])
            with mock.patch.object(qc, "model_speech_seconds",
                                   lambda *a, **k: answers.pop(0)):
                return qc.transcription_completeness(rows, 10.0, audio="a.wav", model=model)

        loud_decision = decide(loud)
        self.assertEqual("truncated", loud_decision["verdict"])
        name, verdict, _coverage = video_clean.translated_output(
            "hello", "ar", 0, rows, 10.0, recorded=loud_decision)
        self.assertEqual("truncated", verdict)
        self.assertTrue(name.endswith(".partial.srt"),
                        "a file the decision stopped kept a finished name: %r" % (name,))
        self.assertIn(loud_decision["verdict"], ("truncated", "unknown"),
                      "the transcription file would keep a finished name from this decision")

    def test_the_call_site_hands_over_the_recorded_verdict(self):
        """المسار بيسلّم التقرير اللي جنب التفريغ، مش بيسأل من جديد."""
        tree = ast.parse(SOURCE)
        passed = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name != "translated_output":
                continue
            passed.append([kw.arg for kw in node.keywords])
        self.assertTrue(passed, "no call site of translated_output was found")
        for keywords in passed:
            self.assertIn("recorded", keywords,
                          "a call site builds the translated name without the recorded verdict, "
                          "so it recomputes the ratio and names a continuing file partial")

    def test_no_path_builds_the_name_without_the_verdict(self):
        """مافيش مكان بيسمّي ملف الترجمة من غير ما يسأل الحكم.

        ده اللي بيمنع الشكل اللي المراجع مسكه: مسار بيسأل ويرمي الجواب ويكتب
        الاسم من غيره. لو حد نادى `translated_output_name` مباشرة في مكان
        تاني، الاسم بيرجع من غير الحكم - والاختبار ده بيمسكه.
        """
        tree = ast.parse(SOURCE)
        callers = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            calls = {getattr(call.func, "id", None) or getattr(call.func, "attr", None)
                     for call in ast.walk(node) if isinstance(call, ast.Call)}
            if "translated_output_name" in calls:
                callers.append(node.name)
        self.assertEqual(["translated_output"], callers,
                         "a name is built outside translated_output, so a path can write a "
                         "translated file without the coverage verdict: %r" % callers)

if __name__ == "__main__":
    unittest.main(verbosity=2)
