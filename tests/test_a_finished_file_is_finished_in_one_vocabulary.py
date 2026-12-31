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
from subflow_qt.preflight import PreflightDialog  # noqa: E402
from subflow_qt.state import BatchFile  # noqa: E402
from qt_teardown import destroy  # noqa: E402
from test_qt import WorkspaceFixture, wait_until  # noqa: E402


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


class TheScreenStartsTheWorkTheModeOwes(WorkspaceFixture, unittest.TestCase):
    """الشاشة، مش الدالة: البدء بيتضغط ويشتغل.

    الحاجتين اللي بيتحرسوا هنا هما بالظبط اللي بيتشالوا لو الحدّاد رجع:
    زرار البدء في الطابور بيتقفل لما كل صف «خلص»، والنافذة بتفلتر الملفات
    بقايمة حالات بدل ما تسأل الوضع. الاتنين عدّوا من غير ما حد يشوفهم لأن
    الحالات اللي كانت موجودة بتسأل الدوال لوحدها.
    """

    def transcribed(self, window, name="one.mp4"):
        folder, paths = self.files(name)
        window.add_paths(paths)
        window.batch.mode = state.MODE_TRANSCRIBE
        self.assertTrue(window.start_batch(), "the first run did not start")
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        entry = window.batch.files[0]
        self.assertEqual(state.DONE, entry.state)
        return entry

    def test_the_queue_start_is_live_when_the_mode_still_owes_work(self):
        _engine, window = self.make(behavior={})
        self.transcribed(window)
        window.batch.mode = state.MODE_TRANSCRIBE_TRANSLATE_BURN
        window.batch.changed.emit()
        button = window.workspace.queue.start_btn
        self.assertTrue(button.isEnabled(),
                        "the queue's Start is dead although the mode still owes a translation "
                        "and a burn")

    def test_the_before_you_start_screen_starts_the_run_the_mode_owes(self):
        engine, window = self.make(behavior={})
        self.transcribed(window)
        dialog = PreflightDialog(window.batch, window)
        self.addCleanup(destroy, dialog)
        # النافذة بتبني الحوار ده في open_preflight وبتوصّل الإشارة دي، وبعدها
        # بتستدعي exec() اللي بيقف - فالحالة بتبنيه وبتوصّل نفس السطر.
        dialog.startRequested.connect(lambda: window.start_batch())
        dialog.modes.select(state.MODE_TRANSCRIBE_TRANSLATE_BURN)
        dialog._start()
        self.assertTrue(wait_until(self.app, lambda: len(engine.calls) >= 2, timeout=20),
                        "the run the mode owed never reached the engine: the finished row was "
                        "dropped instead of started")
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))


    def test_a_run_that_did_not_translate_does_not_claim_one(self):
        """تشغيل تفريغ بعد تشغيل فيه ترجمة: الصف ما بيدّعيش ترجمة ما عملهاش.

        الحقلين (`translated` و`burned`) كانوا بيتكتبوا بس لما المحرك يبلّغ
        عنهم، فمسار من تشغيل قديم كان بيفضل على الصف: بعد «إعادة» وتشغيل
        تفريغ، الصف كان بيقول إن عنده ترجمة لنص ما بقاش موجود، والبدء كان
        بيتقفل على تمريرة ترجمة للنص الجديد.
        """
        _engine, window = self.make(behavior={})
        folder, paths = self.files("one.mp4")
        window.add_paths(paths)
        window.batch.mode = state.MODE_TRANSCRIBE_TRANSLATE_BURN
        self.assertTrue(window.start_batch(), "the translate-and-burn run did not start")
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        entry = window.batch.files[0]
        self.assertTrue(entry.translated, "the first run produced no translation to carry over")
        window.redo_file(0)
        self.assertEqual(state.WAITING, entry.state)
        window.batch.mode = state.MODE_TRANSCRIBE
        self.assertTrue(window.start_batch(), "the transcribe-only run did not start")
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        self.assertEqual("", entry.translated,
                         "the row still claims the translation of the transcript it replaced")
        self.assertEqual("", entry.burned, "the row still claims a burn this run did not do")
        window.batch.mode = state.MODE_TRANSLATE
        window.batch.changed.emit()
        self.assertTrue(entry.owes(state.MODE_TRANSLATE),
                        "the new transcript is not offered for a translation pass")
        self.assertTrue(window.workspace.queue.start_btn.isEnabled(),
                        "the queue's Start is dead for a translation pass on the new transcript")

if __name__ == "__main__":
    unittest.main()
