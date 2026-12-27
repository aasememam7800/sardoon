# -*- coding: utf-8 -*-
"""الكارت ما يفضلش على الشاشة بعد آخر كلمة فيه.

العيب: نهاية الكارت بتتصلّح بأوقات الكلمات لما المدى يعدّي السقف بس
(`subtitles.py:612`: `if span <= cap: return`). الكارت اللي مداه جوّه السقف
بيفضل بنهاية صفه، فكارت ٥ ثواني كلماته خلصت عند ٢.٥ بيفضل على الشاشة
ثانيتين ونص مفيهوش حاجة تتقري - والفحص بقى بيقول عليه (`qc.py`)، بس الكارت
نفسه ما اتغيّرش.

الاختبار بيسأل عن النهاية اللي بتتكتب في الـSRT، مش عن الفحص: الفحص بيقول
إن فيه كارت مش ممتلئ، والنهاية هي اللي الشخص بيشوفها.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import subtitles  # noqa: E402

TWO_WORDS = u"نعم لا"
ALLOWANCE = 0.5


def rows_and_words(end, last_word_end):
    return [[0.0, end, TWO_WORDS]], [[(0.0, last_word_end - 0.4), (last_word_end - 0.4, last_word_end)]]


class ACueHoldsOnlyWhatItsWordsFillTest(unittest.TestCase):
    def test_a_cue_inside_the_cap_ends_where_its_words_end(self):
        """٥ ثواني وكلماته خلصت عند ٢.٥: النهاية تترجع لآخر كلمة + السماحية."""
        rows, word_spans = rows_and_words(5.0, 2.5)
        notes = []
        fixed, _sources = subtitles.reflow_with_source(
            rows, "arabic", word_spans=word_spans, notes=notes)
        self.assertEqual(len(fixed), 1)
        self.assertAlmostEqual(
            fixed[0][1], 2.5 + ALLOWANCE, places=3,
            msg="the cue kept its claimed 5.0 s end although its words end at 2.5 s: "
                "the end is only corrected past the cap, not inside it")
        self.assertEqual(len(notes), 1, "the cue was shortened and nothing was said about it")
        self.assertAlmostEqual(notes[0]["claimed_end"], 5.0, places=3)
        self.assertAlmostEqual(notes[0]["used_end"], 2.5 + ALLOWANCE, places=3)

    def test_a_cue_whose_words_fill_it_keeps_its_end(self):
        """كلماته بتخلص عند ٤.٨: الفرق جوّه السماحية، النهاية تفضل زي ما هي."""
        rows, word_spans = rows_and_words(5.0, 4.8)
        notes = []
        fixed, _sources = subtitles.reflow_with_source(
            rows, "arabic", word_spans=word_spans, notes=notes)
        self.assertAlmostEqual(fixed[0][1], 5.0, places=3)
        self.assertEqual(notes, [], "a cue its words fill was reported as unfilled")

    def test_a_cue_past_the_cap_still_ends_where_its_word_does(self):
        """السلوك القديم ما اتغيّرش: كلمة واحدة على ٦٠ ثانية بتنتهي عند الكلمة."""
        rows = [[0.0, 60.0, u"نعم"]]
        fixed, _sources = subtitles.reflow_with_source(
            rows, "arabic", word_spans=[[(0.0, 2.0)]], notes=[])
        self.assertAlmostEqual(fixed[0][1], 2.0, places=3)

    def test_without_a_word_clock_the_end_is_left_alone(self):
        """من غير أوقات كلمات مفيش دليل، فالصف بيفضل بنهايته."""
        fixed, _sources = subtitles.reflow_with_source(
            [[0.0, 5.0, TWO_WORDS]], "arabic", notes=[])
        self.assertAlmostEqual(fixed[0][1], 5.0, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
