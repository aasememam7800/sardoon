# -*- coding: utf-8 -*-
"""البطاقة بتكتب على Start، والملف اللي الشخص سايبه على «تلقائي» بيفضل تلقائي.

العيب اللي الملف ده عشانه اتقاس مرتين: أول مرة لأن الكومبو كان بيكتب لغة
المصدر في الطابور مع كل تغيير، فإلغاء الشاشة كان بيسيب لغة لعملية ما ابدأتش؛
وتاني مرة لأن نقل الكتابة لـStart قرا `preset.src` بدل الكومبو، فبطاقة
«مختلف» كتبت لغة واحدة على الملف اللي سايبه الشخص على «تلقائي»، والمحرك
فرّغه باللغة دي بدل ما يكتشفها.

الملف ده بيدخل بالحالتين اللي بيحصل فيهم العيب فعلًا: ملفين، واحد لغته
اتظبطت بالإيد والتاني «تلقائي» - وهي الحالة اللي التستات القديمة كانت بتتخطاها.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from test_qt import HAVE_QT, WorkspaceFixture, destroy, make_video  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheCardWritesOnStart(WorkspaceFixture, unittest.TestCase):

    def open_card(self, languages):
        from subflow_qt.preflight import PreflightDialog
        engine, window = self.make(lang="en")
        window.add_paths([make_video(None, "a.mp4"), make_video(None, "b.mp4")])
        self.app.processEvents()
        for entry, language in zip(window.batch.files, languages):
            entry.language = language
        dialog = PreflightDialog(window.batch, window)
        self.addCleanup(destroy, dialog)
        return window, dialog

    def choose(self, dialog, code):
        index = dialog.preset_card.src.findData(code)
        self.assertGreaterEqual(index, 0, "the card has no %r to choose" % code)
        dialog.preset_card.src.setCurrentIndex(index)

    def test_cancelling_writes_no_language_to_the_queue(self):
        window, dialog = self.open_card(["en", "auto"])
        self.choose(dialog, "ar")
        dialog.reject()
        self.assertEqual([entry.language for entry in window.batch.files],
                         ["en", "auto"],
                         "Cancel left a source language on the queue")

    def test_start_writes_only_to_the_files_left_on_auto(self):
        window, dialog = self.open_card(["en", "auto"])
        self.choose(dialog, "ar")
        dialog.start_btn.click()
        self.assertEqual([entry.language for entry in window.batch.files],
                         ["en", "ar"],
                         "Start wrote the source over a file the person set by hand")

    def test_a_mixed_card_never_writes_one_language_onto_an_auto_file(self):
        # الحالة اللي المراجع قاسها: ملف لغته اتظبطت بالإيد وملف سايبه الشخص
        # على «تلقائي». البطاقة بتقول «مختلف»، وStart ما بيكتبش لغة على
        # التاني - لو كتب، المحرك فرّغه باللغة دي بدل ما يكتشفها.
        from subflow_qt.preflight import MIXED_SOURCE
        window, dialog = self.open_card(["en", "auto"])
        dialog.preset_card.refresh_source()
        self.assertEqual(dialog.preset_card.src.currentData(), MIXED_SOURCE,
                         "a hand-set file and an auto one should read as mixed")
        dialog.start_btn.click()
        self.assertEqual([entry.language for entry in window.batch.files],
                         ["en", "auto"],
                         "a mixed card wrote a single source onto the auto file")

    def test_the_choice_stays_visible_while_the_queue_is_all_auto(self):
        window, dialog = self.open_card(["auto", "auto"])
        self.choose(dialog, "ar")
        self.assertEqual(dialog.preset_card.src.currentData(), "ar",
                         "the card dropped the choice the person just made")


if __name__ == "__main__":
    unittest.main()
