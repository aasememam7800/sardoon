# -*- coding: utf-8 -*-
"""تأكيد مسح الطابور بيقول إن السطور بتروح معاه.

الجملة كانت بترد على السؤال اللي الشخص بيخاف منه (الملفات على الجهاز) وبس،
وساكتة عن التاني: المسح بيفضّي المحرر كمان. اللي مسح الطابور عشان يبدأ من
جديد ولقى المحرر فاضي ما اتقالهوش.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import i18n  # noqa: E402
from subflow_qt.strings import tr  # noqa: E402

LINES_WORDS = {"en": ("line",), "ar": ("سطور", "أسطر")}


class ClearConfirmationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.load()

    def test_the_confirmation_names_the_lines_as_well_as_the_files(self):
        for language, words in LINES_WORDS.items():
            with self.subTest(language=language):
                i18n.set_language(language)
                text = tr("queue_clear_confirm")
                self.assertTrue(any(word in text for word in words),
                                "the clear confirmation does not name the lines in %r: %r"
                                % (language, text))

    def test_the_confirmation_still_says_the_files_on_disk_are_kept(self):
        kept = {"en": "disk", "ar": "الجهاز"}
        for language, word in kept.items():
            with self.subTest(language=language):
                i18n.set_language(language)
                self.assertIn(word, tr("queue_clear_confirm"),
                              "the clear confirmation stopped saying the files on disk are kept")


if __name__ == "__main__":
    unittest.main()
