# -*- coding: utf-8 -*-
"""سطر التشغيل وسطر البصمة بيقولوا نفس الحاجة عن ساعة الكلمات.

الاتنين كانوا مكتوبين بالحرف، واحد «on» والتاني «off»، فالسجل كان بيقول
عكس نفسه في نفس التشغيل - واللي بيقراه بيشخّص عيب مش موجود.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402


class Settings(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)


class TheTwoLinesAboutWordTimestampsAgree(unittest.TestCase):
    def fingerprint_line(self, settings):
        seen = []
        original = video_clean.log
        video_clean.log = lambda text: seen.append(text)
        try:
            video_clean.fingerprint([(0.0, 1.0, "hello"), (1.0, 2.0, "world")],
                                    settings, 2.0)
        finally:
            video_clean.log = original
        return "\n".join(seen)

    def test_the_fingerprint_says_what_the_run_asked_for(self):
        line = self.fingerprint_line(Settings(compute_type="int8"))
        wanted = "word timestamps on" if video_clean.WORD_TIMESTAMPS else "word timestamps off"
        self.assertIn(wanted, line,
                      "the fingerprint line disagrees with what the run asks for: %r" % (line,))
        self.assertIn("compute_type=int8", line,
                      "the fingerprint line lost the compute type: %r" % (line,))

    def test_the_other_value_is_what_changes_the_line(self):
        original = video_clean.WORD_TIMESTAMPS
        video_clean.WORD_TIMESTAMPS = not original
        try:
            line = self.fingerprint_line(Settings(compute_type="int8"))
        finally:
            video_clean.WORD_TIMESTAMPS = original
        self.assertIn("word timestamps off" if original else "word timestamps on", line,
                      "the line is written in the source rather than read from the decision: %r"
                      % (line,))


if __name__ == "__main__":
    unittest.main()
