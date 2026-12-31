# -*- coding: utf-8 -*-
"""الملف اللي خلص خلص بمفردات واحدة، والوضع هو اللي بيقول ناقص إيه.

حاجتين اتفصلوا وكانوا سبب بعض:

- القايمة اللي الطابور بيعتبر بيها الملف خلص كانت مبنية من مفردات filestate
  (`done_without_translation`، `done_check_tail`، ...) وبتتقارن بمفردات
  الشاشة (`review`، `done`). اتنين بس كانوا بيتطابقوا، فصف «محتاج مراجعة»
  كان بيتعامل كإنه لسه ما خلصش: مفيش «إعادة» في إيده، والبدء بيعيد تشغيله.
- علامة «خلص» ما كانتش بتقرا الوضع خالص، فملف اتعمله تفريغ لوحده كان بيقفل
  البدء في وضع الترجمة والحرق - والترجمة العربية ما اتجربتش على الجهاز عشان
  كده.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import filestate  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import state  # noqa: E402
from subflow_qt.queue import QueueRow  # noqa: E402
from subflow_qt.state import BatchFile  # noqa: E402


def transcribed(path="one.mp4"):
    entry = BatchFile(path)
    entry.state = state.DONE
    entry.srt = path + ".srt"
    return entry


class TheModeSaysWhatIsLeft(unittest.TestCase):
    def test_a_transcribed_file_owes_the_translation_and_the_burn(self):
        entry = transcribed()
        self.assertFalse(entry.owes(state.MODE_TRANSCRIBE))
        self.assertTrue(entry.owes(state.MODE_TRANSCRIBE_TRANSLATE))
        self.assertTrue(entry.owes(state.MODE_TRANSCRIBE_TRANSLATE_BURN))

    def test_a_translated_file_owes_only_the_burn(self):
        entry = transcribed()
        entry.translated = "one.ar.srt"
        self.assertFalse(entry.owes(state.MODE_TRANSCRIBE_TRANSLATE))
        self.assertTrue(entry.owes(state.MODE_TRANSCRIBE_TRANSLATE_BURN))

    def test_a_burned_file_owes_nothing_in_any_mode_that_asks_for_it(self):
        entry = transcribed()
        entry.translated = "one.ar.srt"
        entry.burned = "one.burned.mp4"
        for mode in (state.MODE_TRANSCRIBE, state.MODE_TRANSCRIBE_TRANSLATE,
                     state.MODE_TRANSCRIBE_TRANSLATE_BURN, state.MODE_TRANSLATE):
            self.assertFalse(entry.owes(mode), "a finished file still owes work in %r" % (mode,))

    def test_a_failed_file_always_owes_the_run(self):
        entry = transcribed()
        entry.state = state.FAILED
        self.assertTrue(entry.owes(state.MODE_TRANSCRIBE))

    def test_the_run_list_keeps_the_file_the_mode_still_needs(self):
        done = transcribed("one.mp4")
        entry = BatchFile("two.mp4")
        self.assertEqual([e.path for e in state.to_run([done, entry], state.MODE_TRANSCRIBE)],
                         ["two.mp4"])
        self.assertEqual(sorted(e.path for e in state.to_run([done, entry],
                                                             state.MODE_TRANSCRIBE_TRANSLATE_BURN)),
                         ["one.mp4", "two.mp4"])


class TheReviewRowOffersItsOwnAction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def row(self, entry):
        i18n.set_language("en")
        row = QueueRow(0, entry)
        self.addCleanup(row.deleteLater)
        row.show()
        return row

    def test_a_review_row_offers_redo_and_keeps_its_reason(self):
        entry = transcribed()
        entry.state = state.REVIEW
        entry.error = "the transcript ends well before the end of the file"
        row = self.row(entry)
        self.assertFalse(row.redo.isHidden(),
                         "a review row has no action of its own: Redo is hidden")
        self.assertFalse(row.reason.isHidden(), "the review row lost the reason it shows")

    def test_a_failed_row_offers_retry_and_not_redo(self):
        entry = transcribed()
        entry.state = state.FAILED
        entry.error = "the engine stopped"
        row = self.row(entry)
        self.assertFalse(row.retry.isHidden(), "a failed row lost Retry")
        self.assertTrue(row.redo.isHidden(), "a failed row offers Redo as well as Retry")

    def test_a_done_row_still_offers_redo(self):
        row = self.row(transcribed())
        self.assertFalse(row.redo.isHidden(), "a done row lost Redo")


if __name__ == "__main__":
    unittest.main()
