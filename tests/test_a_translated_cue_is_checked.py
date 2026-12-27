# -*- coding: utf-8 -*-
"""السطر المترجم لازم يعدّي على نفس الفحص اللي السطر المتفَرّغ بيعدّي عليه.

العيب: الفحص كله - الاكتمال، المدى مقابل النص، والثقة - بيشتغل في `_process_one`
على صفوف التفريغ. الترجمة بتحصل بعد كده في `after_transcribe`، بتقرا الـSRT
وترجم وبتكتبه، ومفيش أي فحص على الصفوف اللي بتتكتب. يعني المخرج اللي أكتر
حاجة يحتمل يكون غلط - نص بلغة الموديل ما سمعهاش - هو الوحيد اللي من غير فحص.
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

SOURCE = open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
TREE = ast.parse(SOURCE)
CHECKS = {"spans_its_text_cannot_fill", "transcription_completeness", "confidence_report"}


def translation_holder():
    for node in ast.walk(TREE):
        if not isinstance(node, ast.FunctionDef):
            continue
        body = ast.get_source_segment(SOURCE, node) or ""
        if "translate_rows" in body:
            return node, body
    return None, ""


class TranslatedCueTest(unittest.TestCase):
    def test_the_translation_path_checks_what_it_writes(self):
        node, body = translation_holder()
        self.assertIsNotNone(node, "no function calls translate_rows, so this test measured nothing")
        called = set()
        for inner in ast.walk(node):
            if isinstance(inner, ast.Call):
                func = inner.func
                name = getattr(func, "attr", None) or getattr(func, "id", None)
                if name in CHECKS:
                    called.add(name)
        self.assertTrue(
            called,
            "%s (video_clean.py:%d) translates rows and writes them, and calls none of %s on "
            "what it writes - so a translated cue gets no completeness verdict, no span check "
            "and no confidence, and the file keeps the name the transcribed run gave it"
            % (node.name, node.lineno, ", ".join(sorted(CHECKS))))

    def test_a_translated_file_that_fails_a_check_does_not_look_complete(self):
        """الاسم لازم يوصف الصفوف اللي في الملف، مش اللي جت قبله."""
        import video_clean
        name = video_clean.translated_output_name("clip", "ar", offenders=1)
        self.assertTrue(
            name.endswith(".flagged.srt"),
            "a translated file with a cue that cannot fill its span is named %r, so it looks "
            "like a clean result" % (name,))
        clean = video_clean.translated_output_name("clip", "ar", offenders=0)
        self.assertFalse(clean.endswith(".flagged.srt"), clean)


if __name__ == "__main__":
    unittest.main(verbosity=2)
