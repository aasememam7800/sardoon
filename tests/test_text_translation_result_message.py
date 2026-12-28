# -*- coding: utf-8 -*-
"""الرسالة اللي المستخدم بيقراها بعد ترجمة نص: العدد، والملف، والمتعلّم.

الناتج لوحده مش كفاية: ملف فيه سطر رجع زي الأصل أو فاضي بيبان مترجم كله.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import i18n  # noqa: E402
from subflow_qt.pages_tools import text_result_message  # noqa: E402


class TextTranslationResultMessageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.load()
        i18n.set_language("en")

    def test_a_clean_run_says_only_the_count_and_the_file(self):
        message = text_result_message("/tmp/notes.ar.txt", 3, {"summary": {"viewer_blocked": 0}})
        self.assertIn("3", message)
        self.assertIn("notes.ar.txt", message)
        self.assertNotIn("original text", message)

    def test_blocked_lines_are_named_in_the_message(self):
        report = {"lines": [{"index": 0, "viewer_blocked": True, "copy_blocked": True},
                            {"index": 1, "viewer_blocked": True, "deletion_blocked": True}],
                  "summary": {"viewer_blocked": 2, "copy_blocked": 1,
                              "deletion_blocked": 1}}
        message = text_result_message("/tmp/notes.ar.txt", 3, report)
        self.assertIn("2", message)
        self.assertIn("original text", message)
        # الأرقام من blocked_reason_counts: منسوخ 1، محذوف 1، وسبب تاني 0
        self.assertIn("copied from the source: 1", message)
        self.assertIn("more than half deleted: 1", message)
        self.assertIn("another reason: 0", message)

    def test_a_block_that_is_not_a_copy_is_not_called_one(self):
        # سطر فاضي أو بنص مش بنفس الكتابة بيتحجب برضه، والرسالة ما تقولش عليه
        # "منسوخ" - الكلمة الغلط بتبعت المستخدم يدوّر في المكان الغلط.
        report = {"lines": [{"index": 0, "viewer_blocked": True, "copy_blocked": False,
                             "deletion_blocked": False}],
                  "summary": {"viewer_blocked": 1, "copy_blocked": 0,
                              "deletion_blocked": 0}}
        message = text_result_message("/tmp/notes.ar.txt", 2, report)
        self.assertIn("copied from the source: 0", message)
        self.assertIn("another reason: 1", message)

    def test_no_report_still_gives_the_count_and_the_file(self):
        message = text_result_message("/tmp/notes.ar.txt", 1, None)
        self.assertIn("notes.ar.txt", message)


if __name__ == "__main__":
    unittest.main()
