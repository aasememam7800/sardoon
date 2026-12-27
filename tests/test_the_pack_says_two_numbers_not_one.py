# -*- coding: utf-8 -*-
"""الحزمة بتقول رقمين مختلفين: اللي بيتنزّل، واللي لازم يفضل فاضي.

العيب: رقم واحد كان بيشتغل في مكانين. `video_clean.py` بيقول «حوالي ٢٣٠ ميجا»
على زرار التنزيل، و`strings.py` بيقول «حوالي ٩٠٠ ميجا» عن نفس التنزيل، و
`musicpack.NEED_FREE_MB` = ٩٠٠. الاتنين مش نسختين من رقم واحد: ٢٣٠ هو
التنزيل، و٩٠٠ هو المساحة المطلوبة بعد فك الضغط - فالنص اللي بيقول ٩٠٠ «تنزيل»
بيقول رقم صحيح عن حاجة تانية.

القياس اللي ورا ٢٣٠: torch-2.14.1-win_amd64 (cp312) ١١٨.٤ ميجا من PyPI،
وموديل htdemucs ٨٤٬١٤١٬٩١١ بايت = ٨٠.٢ ميجا، والباقي حزم صغيرة.
"""
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "subflow_qt"))

import musicpack  # noqa: E402


class ThePackSaysTwoNumbersNotOne(unittest.TestCase):
    def test_the_two_numbers_are_two_facts(self):
        self.assertTrue(hasattr(musicpack, "DOWNLOAD_MB"),
                        "the pack has no download size, so every surface types its own number")
        self.assertLess(musicpack.DOWNLOAD_MB, musicpack.NEED_FREE_MB,
                        "the download cannot be the same number as the free space it needs: one "
                        "of them is borrowed from the other")
        self.assertGreaterEqual(musicpack.DOWNLOAD_MB, 150,
                                "the measured download is over 190 MB before dependencies")
        self.assertLessEqual(musicpack.DOWNLOAD_MB, 320,
                             "the measured download is under 250 MB with dependencies")

    def test_the_interface_names_both_numbers_from_the_constants(self):
        from strings import _TABLE
        text = _TABLE["music_missing"][1] % (musicpack.DOWNLOAD_MB, musicpack.NEED_FREE_MB)
        self.assertIn(str(musicpack.DOWNLOAD_MB), text)
        self.assertIn(str(musicpack.NEED_FREE_MB), text)
        self.assertIn("downloads", text)
        self.assertIn("free", text)

    def test_the_button_does_not_type_its_own_number(self):
        source = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
        self.assertNotIn("about 230 MB", source,
                         "the button still types the download size itself, so the number lives in "
                         "two places and one of them will drift")
        self.assertIn("DOWNLOAD_MB", source,
                      "the button does not read the measured download size")


if __name__ == "__main__":
    unittest.main(verbosity=2)
