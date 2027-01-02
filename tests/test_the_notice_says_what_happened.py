# -*- coding: utf-8 -*-
"""الرسالة عن جلسة ما اتفتحتش بتقول اللي حصل، وباسم الملف.

العيب اللي الحالة دي اتولدت منه: الرسالة كانت بتوعد بنسخة مهما حصل، والنسخة
ممكن ما تتكتبش (فولدر مش قابل للكتابة) - فالمستخدم يبطل يخاف على الملف وهو مش
محمي، وأول حفظ بعد كده بيكتب فوق آخر دليل عنده. وكمان ما كانتش بتقول اسم
النسخة، فاللي بيدوّر عليها مش عارف يدوّر على إيه.

`load` بيرجّع مسار النسخة اللي اتحفظت فعلًا (فاضي لو ما اتحفظتش)، والرسالة
بتتختار من الاتنين: واحدة بتسمّي الملف، وواحدة بتقول إنه ما قدرش يحفظ نسخة
وإن الملف لسه في مكانه.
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

from subflow_qt.strings import _TABLE, tr  # noqa: E402
from subflow_qt.window import MainWindow  # noqa: E402

COPY = os.path.join(os.sep, "home", "x", "Sardoon", "session.json.corrupt")


def notice(why, copy):
    """الرسالة زي ما النافذة بتبنيها. الرسالة دالة على السبب والنسخة، مش على نافذة."""
    window = MainWindow.__new__(MainWindow)
    return window._session_notice(why, copy)


class TheNoticeSaysWhatHappened(unittest.TestCase):
    def test_a_copy_that_was_kept_is_named(self):
        said = notice("unreadable", COPY)
        self.assertIn(COPY, said,
                      "the notice promises a copy without saying where it is: %r" % said)

    def test_a_copy_that_was_not_kept_is_not_promised(self):
        kept = notice("unreadable", COPY)
        lost = notice("unreadable", "")
        self.assertNotEqual(kept, lost,
                            "the same sentence is said whether or not the copy was written")
        self.assertEqual(tr("session_corrupt") + " " + tr("session_copy_missing"), lost,
                         "a file that could not be copied is not described as one")
        self.assertNotIn(COPY, lost)

    def test_a_file_from_another_version_is_not_called_unreadable(self):
        said = notice("version", COPY)
        self.assertTrue(said.startswith(tr("session_other_version")),
                        "a session written by another version is described as unreadable: %r" % said)
        self.assertNotIn(tr("session_corrupt"), said)

    def test_both_languages_carry_the_place_for_the_path(self):
        """الإصلاح اللي بيعدّل لغة واحدة بيسيب التانية تطبع %s أو ترمي استثناء."""
        for index, language in ((0, "ar"), (1, "en")):
            with self.subTest(language=language):
                self.assertEqual(1, _TABLE["session_copy_kept"][index].count("%s"),
                                 "the %s sentence does not carry one place for the path"
                                 % language)


if __name__ == "__main__":
    unittest.main()
