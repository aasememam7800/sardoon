# -*- coding: utf-8 -*-
"""تأكيد مسح الطابور بيقول إن السطور بتروح معاه - والفحص على معنى الجملة.

الجملة كانت بترد على السؤال اللي الشخص بيخاف منه (الملفات على الجهاز) وبس،
وساكتة عن التاني: المسح بيفضّي المحرر كمان. الحالة بتقرا الجملة زي ما بتتقري:
السؤال نفسه لازم يسمّي الملفات والسطور، والطمأنة بعده لازم تخص ملفات الجهاز.
جملة بتطمّن إن السطور بتفضل بترسب - وده اللي بيبان لما حد بيدوّر على كلمة.
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import i18n  # noqa: E402
from subflow_qt.strings import tr  # noqa: E402

# السؤال بيسأل عن الاتنين: الملفات اللي في الطابور والسطور اللي في المحرر.
ASKS = {"en": ("file", "line"), "ar": ("الملفات", "السطور")}
# والطمأنة بعده بتخص اللي على الجهاز، مش السطور.
PROMISE = {"en": ("disk",), "ar": ("الجهاز",)}


class ClearConfirmationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.load()

    def sentence(self, language):
        i18n.set_language(language)
        return tr("queue_clear_confirm")

    def test_the_question_asks_about_the_lines_as_well_as_the_files(self):
        for language, (files, lines) in ASKS.items():
            with self.subTest(language=language):
                question = re.split(r"[?؟]", self.sentence(language))[0]
                self.assertIn(files, question,
                              "the question does not name the files in %r: %r"
                              % (language, question))
                self.assertIn(lines, question,
                              "the question does not name the lines in %r: %r"
                              % (language, question))

    def test_the_promise_after_the_question_is_about_the_files_on_disk(self):
        for language, words in PROMISE.items():
            with self.subTest(language=language):
                parts = re.split(r"[?؟]", self.sentence(language))
                self.assertGreaterEqual(len(parts), 2,
                                        "the confirmation is not a question and an answer: %r"
                                        % (self.sentence(language),))
                self.assertTrue(any(word in parts[1] for word in words),
                                "the answer no longer says the files on disk are kept in %r: %r"
                                % (language, parts[1]))


if __name__ == "__main__":
    unittest.main()
