# -*- coding: utf-8 -*-
"""إلغاء شاشة «قبل ما تبدأ» بيلغي فعلًا: مفيش حاجة اتكتبت قبل Start.

العيب اللي الملف ده عشانه: شيبس الوضع كان بيكتب `batch.mode` مع كل ضغطة،
والكومبو بتاع لغة المصدر كان بيكتب `preset.src` ولسان كل ملف في الطابور. يعني
تفتح الشاشة، تدوس «نسخ وترجمة»، تدوس إلغاء - والشيبس في الهيدر بيفضل يقول
وضع عملية ما ابدأتش، والطابور بيفضل بلغة مصدر اتقررت من غير تأكيد.

والقاعدة واحدة مش ترقيعتين: كل اللي على البطاقة بيتكتب على Start، فإلغاء
الشاشة إلغاء حقيقي.

اللي ما بيثبتوش: إن الشاشة نفسها بتتقفل - ده بيتشيك في تستات الشاشة.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from test_qt import HAVE_QT, WorkspaceFixture, destroy  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class CancelIsARealCancel(WorkspaceFixture, unittest.TestCase):

    def open_card(self, **kwargs):
        from subflow_qt.preflight import PreflightDialog
        engine, window = self.make(lang="en", **kwargs)
        dialog = PreflightDialog(window.batch, window)
        self.addCleanup(destroy, dialog)
        return window, dialog

    def open_startable_card(self):
        """بطاقة Start فيها شغال: سبب المنع ليه تستاته، والسؤال هنا عن الكتابة."""
        from unittest import mock
        window, dialog = self.open_card()
        patcher = mock.patch.object(dialog.preset_card, "_blocked_reason",
                                    lambda: "")
        patcher.start()
        self.addCleanup(patcher.stop)
        # الزرار اتقفل وقت البناء بسبب المنع اللي اتشال دلوقتي، فبيتفتح هنا.
        dialog.start_btn.setEnabled(True)
        return window, dialog

    def test_cancelling_keeps_the_mode_the_batch_already_had(self):
        from subflow_qt.preflight import MODE_TRANSLATE
        window, dialog = self.open_card()
        before = window.batch.mode
        dialog.modes.buttons[MODE_TRANSLATE].click()
        dialog.reject()
        self.assertEqual(window.batch.mode, before,
                         "Cancel kept the mode the card wrote for a batch that "
                         "was never started")

    def test_starting_writes_the_mode_the_person_chose(self):
        from subflow_qt.preflight import MODE_TRANSLATE
        window, dialog = self.open_startable_card()
        dialog.modes.buttons[MODE_TRANSLATE].click()
        dialog.start_btn.click()
        self.assertEqual(window.batch.mode, MODE_TRANSLATE,
                         "Start did not apply the mode the card showed")

    def test_cancelling_leaves_the_queue_language_alone(self):
        window, dialog = self.open_card()
        codes = [entry.language for entry in window.batch.files]
        other = [code for code in ("ar", "en") if code not in codes]
        if not other or not window.batch.files:
            self.skipTest("the fixture has no queue entry with a language to change")
        index = dialog.preset_card.src.findData(other[0])
        if index < 0:
            self.skipTest("the card has no other source language to choose")
        dialog.preset_card.src.setCurrentIndex(index)
        dialog.reject()
        self.assertEqual([entry.language for entry in window.batch.files], codes,
                         "Cancel left a source language on the queue")

    def test_starting_writes_the_source_language_to_the_queue(self):
        window, dialog = self.open_startable_card()
        if not window.batch.files:
            self.skipTest("the fixture has no queue entry")
        index = dialog.preset_card.src.findData("ar")
        if index < 0:
            self.skipTest("the card has no Arabic source")
        dialog.preset_card.src.setCurrentIndex(index)
        dialog.start_btn.click()
        self.assertEqual(window.batch.preset.src, "ar")
        for entry in window.batch.files:
            self.assertIn(entry.language, ("ar",),
                          "the queue kept its own language after Start said ar")

    def test_pressing_start_twice_asks_for_one_run(self):
        window, dialog = self.open_startable_card()
        asked = []
        dialog.startRequested.connect(lambda: asked.append(1))
        dialog.start_btn.click()
        dialog.start_btn.click()
        self.assertEqual(len(asked), 1,
                         "the button asked for the run twice")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheFollowSwitchIsSaved(WorkspaceFixture, unittest.TestCase):
    """«الڤيديو يتبع السطر» مفتاح، والمفتاح بيتحفظ.

    كان بيرجع مفتوح كل إقلاع مهما كان الشخص قافله: الضغطة بتغيّر الحالة في
    الذاكرة بس، والقيمة ما كانتش بتتكتب في الإعدادات ولا بتتقري عند البناء.
    """

    def test_turning_it_off_is_written_to_the_settings(self):
        engine, window = self.make(lang="en")
        player = window.workspace.player
        player.follow_btn.setChecked(False)
        self.assertFalse(window.settings.get("video_follows_line", True),
                         "the switch changed nothing that gets saved")

    def test_a_saved_off_switch_comes_back_off(self):
        engine, window = self.make(lang="en",
                                   settings={"video_follows_line": False})
        self.assertFalse(window.workspace.player.follow_btn.isChecked(),
                         "the switch came back on although it was saved off")
        self.assertFalse(window.workspace.player.follow)


if __name__ == "__main__":
    unittest.main()
