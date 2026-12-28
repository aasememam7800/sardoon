# -*- coding: utf-8 -*-
"""رقم واحد في الاتجاهين: أكثر من نصف السطر منسوخ = محجوب، وأكثر من نصفه محذوف = محجوب.

قرار المالك يوم 28 ديسمبر الساعة 08:07، وهو في DECISIONS.md البند 49: القاعدة
اللي بتقول «أقل من النصف ما يعدّي» ما تنفعش في اتجاه واحد. قبل القرار كان
الشريط من 0.60 لـ0.85 تحذير فقط، وحد الحذف 0.45 لغير عربي→إنجليزي، فسطر منسوخ
0.62 كان بيعدّي للحرق، وسطر باقي منه 0.47 كان بيعدّي كمان.

والرسالة اللي بيشوفها المستخدم لازم تقول أي قاعدة مسكت السطر: المنسوخ يتصلح
بترجمة، والمحذوف يتصلح بكتابة الباقي، و«سطر محتاج تصليح» لوحدها ما بتقولش إيه.
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import diagstub  # noqa: E402
diagstub.install()

import translation_qa as qa  # noqa: E402
from subflow_qt import strings  # noqa: E402


def codes(source, target, src="en", dst="ar"):
    return {item["code"]: item["severity"]
            for item in qa.check_line(source, target, src=src, dst=dst)}


class OneThresholdEitherWay(unittest.TestCase):
    def test_more_than_half_copied_is_blocked(self):
        """0.625 منسوخ: كان تحذير قبل القرار، وبقى حجب."""
        found = codes("The meeting starts at nine tomorrow morning sharp.",
                      "The meeting starts at nine صباح الغد بالضبط.")
        self.assertEqual(found.get("untranslated_copy"), "error",
                         "a line more than half copied from the source still passes: %r" % (found,))
        self.assertNotIn("untranslated_copy_review", found,
                         "the line is both blocked and only a warning")

    def test_half_copied_exactly_is_not_blocked(self):
        """0.50 بالظبط مش «أكثر من النصف»: الحد نفسه ما بيتحسبش حجب."""
        found = codes("Hello there my friend, how are you today?",
                      "Hello there my friend, كيف حالك اليوم؟")
        self.assertNotIn("untranslated_copy", found, "exactly half was treated as more than half")

    def test_more_than_half_deleted_is_blocked(self):
        """باقي 0.21 من السطر: أكثر من نصفه محذوف."""
        found = codes("Thank you very much indeed my dear friend for everything",
                      "شكرًا جزيلًا")
        self.assertIn("too_short", found, "a line with more than half deleted still passes: %r" % (found,))
        self.assertEqual(found.get("too_short"), "error")

    def test_three_quarters_kept_is_not_blocked(self):
        found = codes("Thank you very much indeed my dear friend for everything",
                      "شكرًا جزيلًا لك يا صديقي العزيز على كل شيء")
        self.assertNotIn("too_short", found,
                         "a line that kept three quarters of its length was blocked: %r" % (found,))

    def test_the_deletion_limit_is_the_constant_and_the_case_catches_it_moving_back(self):
        """سطر في الفراغ: 0.457 من الطول، 0.46 من الكلمات.

        الحد بيحجبه عند 0.50، وما بيحجبهوش عند 0.45 - وده الفرق اللي الحالة بتقيسه. من
        غيرها، الثابت يرجع لـ 0.45 وما فيش حاجة تحمرّ.
        """
        source = "Thank you very much indeed my dear friend for everything you did today"
        target = "شكرًا جزيلًا لك يا صديقي العزيزة"
        self.assertEqual(0.50, qa.DELETION_CHAR_LIMIT,
                         "the limit is not one number in both directions")
        self.assertIn("too_short", codes(source, target),
                      "a line keeping 0.457 of its length is not blocked at 0.50")
        with mock.patch.object(qa, "DELETION_CHAR_LIMIT", 0.45):
            self.assertNotIn("too_short", codes(source, target),
                             "the line is blocked at 0.45 as well, so the case does not "
                             "measure where the limit is")

    def test_the_message_names_which_rule_caught_the_line(self):
        """«سطر محتاج تصليح» لوحدها ما بتقولش إيه؛ العددين لازم يبانوا."""
        report = qa.check_rows(
            [[0, 1, "The meeting starts at nine tomorrow morning sharp."],
             [1, 2, "Thank you very much indeed my dear friend for everything"],
             [2, 3, "We need to finish the report before Friday afternoon."]],
            [[0, 1, "The meeting starts at nine صباح الغد بالضبط."],
             [1, 2, "شكرًا جزيلًا"],
             [2, 3, "لازم نخلص التقرير قبل يوم الجمعة بعد الضهر."]],
            src="en", dst="ar")
        copied, deleted = qa.blocked_reason_counts(report)
        self.assertEqual((1, 1), (copied, deleted),
                         "the counts do not say which rule caught which line: %r" % (report.get("summary"),))
        self.assertEqual([0, 1], qa.viewer_blocked_lines(report))

    def test_the_string_carries_both_numbers_in_both_languages(self):
        self.assertIn("translate_blocked_reasons", strings._TABLE,
                      "there is no sentence that names the two rules")
        arabic, english = strings._TABLE["translate_blocked_reasons"]
        for text in (arabic, english):
            self.assertEqual(2, text.count("%d"),
                             "the sentence does not carry both counts: %r" % (text,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
