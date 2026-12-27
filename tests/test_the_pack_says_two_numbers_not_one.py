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
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "subflow_qt"))

import musicpack  # noqa: E402


# المقاسات اللي الرقم مبني عليها، بالبايت. كل واحد منها مقروء من حاجة نقدر
# نشاور عليها: ملف الويل على PyPI، أو content-length بتاع الموديل. التست بيجمعها
# هنا، فالرقم اللي بيتعرض لازم يساوي المجموع - مش رقم في أي مكان جوه نافذة.
TORCH_WHEEL_BYTES = 124113906      # torch-2.14.1-cp312-cp312-win_amd64.whl, PyPI
DEMUCS_WHEEL_BYTES = 100567        # demucs-4.1.0-py3-none-any.whl, PyPI
MODEL_BYTES = 84141911             # htdemucs 955717e8-8726e21a.th, content-length
DEPENDENCIES_BYTES = 18728578    # the other 27 resolved wheels, win_amd64/cp312:
#   sympy 6299353, hf-xet 4147924, networkx 2142205, sphn 1613763, setuptools 876263,
#   huggingface_hub 874943, mpmath 567787, safetensors 355540, filelock 250968,
#   fsspec 221738, pyyaml 154977, packaging 140049, jinja2 134899, anyio 134521,
#   click 126163, lameenc 119551, httpx2 100319, httpcore2 87423, tqdm 80326,
#   idna 70668, einops 65638, typing_extensions 45571, h11 37515, colorama 25335,
#   julius 21819, truststore 19017, MarkupSafe 14303
MEASURED_MB = (TORCH_WHEEL_BYTES + DEMUCS_WHEEL_BYTES + MODEL_BYTES
               + DEPENDENCIES_BYTES) / 1000000.0


class ThePackSaysTwoNumbersNotOne(unittest.TestCase):
    def test_the_two_numbers_are_two_facts(self):
        self.assertTrue(hasattr(musicpack, "DOWNLOAD_MB"),
                        "the pack has no download size, so every surface types its own number")
        self.assertLess(musicpack.DOWNLOAD_MB, musicpack.NEED_FREE_MB,
                        "the download cannot be the same number as the free space it needs: one "
                        "of them is borrowed from the other")

    def test_the_download_size_is_the_sum_of_the_terms_it_names(self):
        # ٢٢١.٠٨ ميجا مقيسة، فالثابت ٢٢٢. الرقم اللي بيزيد ٩٠ ميجا عن المقيس، أو
        # اللي بيتنقص ٩٠، بيفشل هنا بالحساب بدل ما يعدّي زي ما كان.
        self.assertEqual(
            musicpack.DOWNLOAD_MB, int(math.ceil(MEASURED_MB)),
            "the download size on screen is %d MB, and the terms this file carries "
            "sum to %.2f MB (%d bytes). A download size is the sum of the files it "
            "downloads, not a round number that reaches the one before it."
            % (musicpack.DOWNLOAD_MB, MEASURED_MB,
               TORCH_WHEEL_BYTES + DEMUCS_WHEEL_BYTES + MODEL_BYTES + DEPENDENCIES_BYTES))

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
