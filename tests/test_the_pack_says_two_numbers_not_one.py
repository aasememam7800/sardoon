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

    def test_the_free_space_is_the_measured_footprint_plus_the_download(self):
        """المطلوب = التنزيل + اللي اتفك + سماحية مكتوبة، مش رقم مستدير.

        الذروة اللي التجهيز بيوصلها هي التنزيل بيتحفظ على القرص وهو بيتفك،
        فالرقم لازم يغطي الاتنين. اللي اتفك مقيس من محتوى الويلات نفسها، ومحفوظ
        في الپين لكل ويل، فلو الحل اتغيّر الرقم بيتحرك معاه.
        """
        self.assertIn("unpacked", RESOLUTION,
                      "the pin carries no unpacked measurement, so the free-space "
                      "number has nothing behind it")
        unpacked = RESOLUTION["unpacked"]["allocated_bytes"]
        self.assertGreater(unpacked, 0, "the unpacked measurement is empty")
        measured = getattr(musicpack, "UNPACKED_MB", None)
        self.assertIsNotNone(
            measured,
            "the pack's free-space number (%d MB) is not built from the measurement: "
            "the wheels unpack to %d bytes (%.2f MB) and nothing in the module says so"
            % (musicpack.NEED_FREE_MB, unpacked, unpacked / 1000000.0))
        self.assertEqual(
            measured, int(math.ceil(unpacked / 1000000.0)),
            "the pack says %d MB unpacked, and the pinned measurement is %d bytes "
            "(%.2f MB)" % (measured, unpacked, unpacked / 1000000.0))
        margin = getattr(musicpack, "HEADROOM_MB", None)
        self.assertIsNotNone(
            margin,
            "the requirement has no stated margin, so the difference between the "
            "measurement and the number is unexplained")
        self.assertEqual(
            musicpack.NEED_FREE_MB,
            musicpack.DOWNLOAD_MB + measured + margin,
            "the free space on screen is %d MB, and the measurement plus the "
            "download plus the margin is %d MB - one of them was typed"
            % (musicpack.NEED_FREE_MB, musicpack.DOWNLOAD_MB + measured + margin))
        self.assertGreaterEqual(
            musicpack.NEED_FREE_MB, musicpack.DOWNLOAD_MB + measured,
            "the requirement is below the peak the install reaches: the downloads "
            "sit on disk while they are unpacked")

    def test_every_wheel_carries_what_it_weighs_on_disk(self):
        """القياس لكل ويل، مش مجموع في مكان واحد - عشان الپين يفضل هو الدليل."""
        missing = [entry["filename"] for entry in RESOLUTION["wheels"]
                   if not (entry.get("unpacked_bytes") or 0)]
        self.assertEqual(missing, [],
                         "these wheels carry no unpacked size, so the total cannot be "
                         "re-derived from the pin: %s" % (missing,))
        self.assertEqual(
            RESOLUTION["unpacked"]["logical_bytes"],
            sum(entry["unpacked_bytes"] for entry in RESOLUTION["wheels"]),
            "the pin's logical total is not the sum of its own wheels")

    def test_the_measurement_is_what_the_filesystem_allocates(self):
        """المحجوز مش طول الملفات: البلوك الكامل بياكل مساحة مالهاش وجود منطقي."""
        block = RESOLUTION["unpacked"]
        for field in ("block_size", "files", "dirs", "logical_bytes",
                      "allocated_bytes", "rounding_bytes"):
            self.assertIn(field, block,
                          "the pin does not record %r, so the allocated figure cannot "
                          "be re-derived from it" % (field,))
        self.assertGreaterEqual(block["block_size"], 512)
        self.assertGreater(block["files"], 1000,
                           "the pack is thousands of files; a count that small says the "
                           "measurement walked the wrong tree")
        self.assertEqual(
            block["allocated_bytes"], block["logical_bytes"] + block["rounding_bytes"],
            "the pin's allocated total is not its logical total plus its rounding")
        self.assertGreater(
            block["rounding_bytes"], 0,
            "a logical total and an allocated total that agree mean the allocation was "
            "never measured - st_blocks was read from the same number")

    def test_the_check_and_the_screen_use_one_unit(self):
        """الشاشة بتقول الرقم، والفحص لازم يقارن بنفس الرقم مش بـMiB منه."""
        self.assertTrue(hasattr(musicpack, "enough_space"),
                        "the disk check has no function a case can call, so the unit "
                        "it compares in is not testable")
        need = musicpack.NEED_FREE_MB * 1000000
        self.assertFalse(musicpack.enough_space(need - 1),
                         "the check accepted one byte less than the number it shows")
        self.assertTrue(musicpack.enough_space(need),
                        "the check refused exactly the number it shows")
        self.assertTrue(
            musicpack.enough_space(musicpack.NEED_FREE_MB * 1024 * 1024 - 1),
            "the check is still comparing in MiB: it refused %d bytes, which is more "
            "than the %d it shows on screen"
            % (musicpack.NEED_FREE_MB * 1024 * 1024 - 1, need))

    def test_no_document_quotes_a_pack_size_the_pin_does_not_measure(self):
        """UNIFIED.md كان بيقول ٩٠٠ ميجا تنزيل، والپين بيقيس ٢٢٧."""
        import re
        source = io.open(os.path.join(ROOT, "UNIFIED.md"), encoding="utf-8").read()
        self.assertNotIn("about 900 MB", source,
                         "UNIFIED.md still says the pack downloads about 900 MB, and the "
                         "pin measures %.2f MB" % MEASURED_MB)
        # الجملة اللي بتتكلم عن التنزيل بس، مش كل رقم ميجا في الملف.
        sentence = [line for line in source.splitlines() if "downloads about" in line]
        self.assertTrue(sentence, "UNIFIED.md no longer says what the install downloads")
        numbers = re.findall(r"(\d[\d,\.]*) ?MB", " ".join(sentence))
        self.assertTrue(numbers,
                        "the install sentence quotes no size, so it is not checkable")
        allowed = (int(MEASURED_MB), int(MEASURED_MB) + 1,
                   musicpack.DOWNLOAD_MB, musicpack.NEED_FREE_MB)
        for number in numbers:
            self.assertIn(
                int(float(number.replace(",", ""))), allowed,
                "UNIFIED.md says the install downloads %s MB, and the pin measures "
                "%.2f MB with a requirement of %d MB free"
                % (number, MEASURED_MB, musicpack.NEED_FREE_MB))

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
