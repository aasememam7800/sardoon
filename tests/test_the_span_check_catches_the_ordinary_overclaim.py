# -*- coding: utf-8 -*-
"""الفحص لازم يمسك الحالة العادية، مش اللي عدّت السقف بس.

العيب: `qc.spans_its_text_cannot_fill` بيقارن المدى بالمدة اللي النص محتاجها
**زائد السقف** (`qc.py:697`: `span > needed + cap`). يعني كارت ٥ ثواني فيه كلمة
واحدة بيعدّي، والفحص ساكت - وده بالظبط اللي المستخدم بيشوفه في الملف: كارت
قاعد على الشاشة أربع ثواني مفيهوش حاجة تتقري.

الدليل اللي الفحص محتاجه موجود أصلًا في مسار التفريغ: أوقات الكلمات
(`word_clock`, `video_clean.py:2955`) بتتبني لكل سطر قبل ما الفحص يتنادى،
والفحص ما بياخدهاش. الاختبار ده بيثبت إن الفحص لازم يقبلها، وإن الكارت اللي
كلماته بتخلص بدري يتقال عليه.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import qc  # noqa: E402

ONE_WORD = u"نعم"


class TheOrdinaryOverclaimTest(unittest.TestCase):
    def test_a_cue_inside_the_cap_whose_words_end_early_is_flagged(self):
        """كارت ٥ ثواني، كلماته خلصت عند ٢.٥: مدى مش كلام."""
        rows = [[0.0, 5.0, ONE_WORD]]
        word_spans = [[(0.0, 2.5)]]
        offenders = qc.spans_its_text_cannot_fill(rows, "arabic", word_spans=word_spans)
        self.assertEqual(len(offenders), 1,
                         "a 5 s cue whose only word ends at 2.5 s passed the check: the "
                         "check still measures against the cap instead of the words")

    def test_a_cue_whose_words_fill_it_is_not_flagged(self):
        """كارت ٥ ثواني وكلماته مالية الخمسة: سليم، ما يتقالش عليه."""
        rows = [[0.0, 5.0, ONE_WORD]]
        word_spans = [[(0.0, 4.8)]]
        self.assertEqual(qc.spans_its_text_cannot_fill(rows, "arabic", word_spans=word_spans), [])

    def test_the_old_call_still_works_when_no_word_spans_are_given(self):
        """من غير أوقات كلمات، الفحص بيفضل على قاعدته القديمة - الترجمة مثلًا."""
        self.assertEqual(len(qc.spans_its_text_cannot_fill([[0.0, 60.0, ONE_WORD]], "arabic")), 1)
        self.assertEqual(qc.spans_its_text_cannot_fill([[0.0, 5.0, ONE_WORD]], "arabic"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
