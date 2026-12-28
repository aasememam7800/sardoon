# -*- coding: utf-8 -*-
"""ترجمة النص ما بتمسحش ناتج موجود، وما بتكتبش سطر منسوخ كأنه ترجمة.

العيب: الناتج كان اسمه ثابت جنب الأصل، فترجمة تانية بتكتب فوق الأولى من غير
سؤال؛ وسطر بيرجع زي ما هو (أو فاضي) كان بيتكتب في الناتج كأنه ترجمة،
والمستخدم ما يعرفش إنه ما اتترجمش.

الحالتين اللي بيتقاسوا: الناتج الموجود بيفضل زي ما هو، والسطر المنسوخ بيتعلّم
في التقرير وبيفضل بنصه الأصلي في الناتج.
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import text_translate  # noqa: E402


def _write(folder, name, text):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def _read(path):
    with open(path, encoding="utf-8-sig") as handle:
        return handle.read()


class TextTranslationKeepsTheExistingOutputTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="text-out-")

    def test_an_existing_output_is_kept_and_the_new_one_goes_elsewhere(self):
        # الملف اللي على القرص هو اللي بيتقاس هنا: الترجمة التانية ما بتمسحش
        # الأولى، سواء رجّعت المسار ولا لأ.
        source = _write(self.folder, "notes.txt", "one\ntwo\n")
        existing = _write(self.folder, "notes.ar.txt", "الترجمة القديمة\n")
        text_translate.translate_text_file(
            source, "en", "ar", lambda texts: ["ترجمة " + text for text in texts])
        self.assertEqual("الترجمة القديمة\n", _read(existing),
                         "the translation wrote over an output that was already there")
        others = sorted(set(os.listdir(self.folder)) - {"notes.txt", "notes.ar.txt"})
        self.assertEqual(1, len(others), others)
        self.assertIn("ترجمة one", _read(os.path.join(self.folder, others[0])))

    def test_the_third_translation_goes_to_the_third_name(self):
        # اللوب هو اللي بيدوّر على أول اسم فاضي: تثبيته على .2 بيكتب فوق ناتج
        # تشغيل سابق، والملف اللي على القرص هو اللي بيتقاس هنا.
        source = _write(self.folder, "notes.txt", "one\n")
        first = _write(self.folder, "notes.ar.txt", "الترجمة الأولى\n")
        second = _write(self.folder, "notes.ar.2.txt", "الترجمة التانية\n")
        text_translate.translate_text_file(source, "en", "ar", lambda texts: ["واحد"])
        self.assertEqual("الترجمة الأولى\n", _read(first))
        self.assertEqual("الترجمة التانية\n", _read(second))
        third = os.path.join(self.folder, "notes.ar.3.txt")
        self.assertTrue(os.path.isfile(third), sorted(os.listdir(self.folder)))
        self.assertIn("واحد", _read(third))

    def test_a_copy_that_differs_only_in_case_is_put_back_as_the_source(self):
        # نسخة بحرف كبير: نفس الكلام، فالبوابة بتحجبها، والناتج لازم ياخد نص
        # المصدر الأصلي. الحالة دي هي اللي بتفرّق "بيفضل بنصه الأصلي" عن
        # "بيفضل زي ما المحرك رجّعه".
        source_text = "this whole sentence came back exactly as it was written"
        returned = "This whole sentence came back exactly as it was written"
        source = _write(self.folder, "case.txt", source_text + "\n")
        target, _count, report = text_translate.translate_text_file(
            source, "en", "ar", lambda texts: [returned])
        self.assertEqual(1, report["summary"]["copy_blocked"])
        self.assertIn(source_text, _read(target),
                      "a blocked line kept the engine's text instead of the source")

    def test_a_line_that_comes_back_as_the_source_is_blocked_and_kept(self):
        # سطر طويل بما يكفي لبوابة النسخ: السطور القصيرة (اسم، رقم، رد) بتتراجع
        # مش بتتحجب، فالاختبار بيمسك الحالة اللي البوابة بتحجبها فعلًا.
        copied = "this whole sentence came back exactly as it was written"
        source = _write(self.folder, "copy.txt", copied + "\ntranslate me\n")
        target, _count, report = text_translate.translate_text_file(
            source, "en", "ar", lambda texts: [copied, "ترجمة"])
        summary = report["summary"]
        self.assertEqual(1, summary["copy_blocked"])
        self.assertEqual(1, summary["viewer_blocked"])
        text = _read(target)
        self.assertIn(copied, text,
                      "the blocked line lost its original text")
        self.assertIn("ترجمة", text)

    def test_a_line_that_comes_back_empty_is_blocked_and_kept(self):
        source = _write(self.folder, "blank.txt", "first line\nsecond line\n")
        # الملف الأول: السطر اللي رجع فاضي ما ياخدش مكان الكلام في الناتج
        result = text_translate.translate_text_file(
            source, "en", "ar", lambda texts: ["", "ترجمة"])
        target = result[0]
        self.assertIn("first line", _read(target),
                      "a line the engine returned empty was written as an empty line")
        report = result[2]
        self.assertEqual(1, report["summary"]["viewer_blocked"])

    def test_a_clean_translation_reports_nothing_blocked(self):
        source = _write(self.folder, "clean.txt", "one\n")
        _target, _count, report = text_translate.translate_text_file(
            source, "en", "ar", lambda texts: ["واحد"])
        self.assertEqual(0, report["summary"]["viewer_blocked"])


if __name__ == "__main__":
    unittest.main()
