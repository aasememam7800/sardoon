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
        full = qc.transcription_completeness(
            [[0.0, 5.0, u"نص"], [50.0, 58.0, u"نص"]], 60.0)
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

    def test_the_translation_path_asks_for_the_verdict(self):
        """الوصل: المسار اللي بيترجم لازم ينادي الحكم على اللي بيكتبه."""
        node = translation_holder()
        self.assertIsNotNone(node, "no function calls translate_rows, so this measured nothing")
        called = {getattr(call.func, "attr", None) or getattr(call.func, "id", None)
                  for call in ast.walk(node) if isinstance(call, ast.Call)}
        self.assertIn(
            "transcription_completeness", called,
            "%s (video_clean.py:%d) translates rows and never asks whether the rows it writes "
            "cover the media" % (node.name, node.lineno))


if __name__ == "__main__":
    unittest.main(verbosity=2)
