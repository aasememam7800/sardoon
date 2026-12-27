# -*- coding: utf-8 -*-
"""الحزمة بتقول رقمين مختلفين: اللي بيتنزّل، واللي لازم يفضل فاضي.

العيب: رقم واحد كان بيشتغل في مكانين. `video_clean.py` بيقول «حوالي ٢٣٠ ميجا»
على زرار التنزيل، و`strings.py` بيقول «حوالي ٩٠٠ ميجا» عن نفس التنزيل، و
`musicpack.NEED_FREE_MB` = ٩٠٠. الاتنين مش نسختين من رقم واحد: ٢٣٠ هو
التنزيل، و٩٠٠ هو المساحة المطلوبة بعد فك الضغط - فالنص اللي بيقول ٩٠٠ «تنزيل»
بيقول رقم صحيح عن حاجة تانية.

الرقم اللي بيتعرض هو مجموع حدوده، والحدود دي في التست نفسه بالبايت: الويل بتاع
torch، وويل demucs، وملف الموديل، و١٥ ويل تانية من الحل، مقروءة من ملفات PyPI
(win_amd64, cp312) ومن هيدر الموديل في ٢٧ ديسمبر ٢٠٢٦. قبل كده كان التست بيقبل
أي رقم بين ١٥٠ و٣٢٠، فكان بيعدّي على ٢١٧ وعلى ٢٣٠ وعلى ٣٢٠ - رقم في نافذة مش
قياس. و٢٣٠ نفسها كانت تقريب لـ٢٢٩: تلات حدود مقيسة، والرابعة متختارة توصل
للرقم القديم، وفيها كمان خلط MiB مع MB (١١٨.٤ MiB هي ١٢٤.١ MB).
"""
import io
import json
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "subflow_qt"))

import musicpack  # noqa: E402


# الرقم مش مكتوب هنا. الحل الكامل بيتقرأ من tools/pack_resolution.json - كل ويل
# بالنسخة والحجم والهاش اللي PyPI بينشرها، والموديل بحجمه - والتست بيجمعهم
# ويعمل حساب بس: مفيش شبكة في فحص مطلوب. الپين بيتجدد بـ--refresh، وبيتأكد من
# الشبكة في --check اللي بيشتغل في workflow لوحده، فمش بيقدم في صمت.
RESOLUTION = json.load(io.open(os.path.join(ROOT, "tools", "pack_resolution.json"),
                               encoding="utf-8"))
MEASURED_BYTES = (sum(entry["bytes"] for entry in RESOLUTION["wheels"])
                  + RESOLUTION["model"]["bytes"])
MEASURED_MB = MEASURED_BYTES / 1000000.0


class ThePackSaysTwoNumbersNotOne(unittest.TestCase):
    def test_the_two_numbers_are_two_facts(self):
        self.assertTrue(hasattr(musicpack, "DOWNLOAD_MB"),
                        "the pack has no download size, so every surface types its own number")
        self.assertLess(musicpack.DOWNLOAD_MB, musicpack.NEED_FREE_MB,
                        "the download cannot be the same number as the free space it needs: one "
                        "of them is borrowed from the other")

    def test_the_pin_is_the_complete_resolution(self):
        names = [entry["name"].lower() for entry in RESOLUTION["wheels"]]
        for root in ("torch", "demucs"):
            self.assertIn(root, names,
                          "the pin has to carry the two roots the pack installs")
        for entry in RESOLUTION["wheels"]:
            self.assertTrue(entry.get("filename") and entry.get("version"),
                            "every wheel in the pin names its file and version")
            self.assertGreater(entry.get("bytes") or 0, 0,
                               "every wheel in the pin carries its size")
            self.assertEqual(len(entry.get("sha256") or ""), 64,
                             "every wheel in the pin carries the hash PyPI publishes, "
                             "so a refresh can tell a moved file from a moved version")
        self.assertGreater(RESOLUTION["model"]["bytes"], 0,
                           "the model the pack downloads is part of the total")

    def test_the_download_size_is_the_sum_of_the_pin(self):
        # الرقم اللي بيتعرض = سقف مجموع الپين. ٢٢٧ ميجا (المجموع المقيس) بيفشل،
        # و٣١٢ بيفشل، و٢٢٨ بيعدّي - بالحساب، من غير أي رقم مكتوب في التست.
        self.assertEqual(
            musicpack.DOWNLOAD_MB, int(math.ceil(MEASURED_MB)),
            "the download size on screen is %d MB, and the pinned resolution "
            "sums to %.2f MB (%d bytes). A download size is the sum of the files "
            "it downloads, not a round number that reaches the one before it."
            % (musicpack.DOWNLOAD_MB, MEASURED_MB, MEASURED_BYTES))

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
