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

    def test_start_asks_the_engine_of_the_mode_the_person_chose(self):
        # الفحص بيسأل عن المحرك اللي التشغيل هيمشي بيه، والوضع هو اللي بيحدده.
        # قبل #586 كان الوضع بيتكتب في اللحظة اللي الشخص بيدوس فيها، فالفحص كان
        # بيسأل عن محرك الوضع الجديد. لما الكتابة اتأجلت لـStart، الفحص بقى
        # بيقرا الوضع القديم: بطاقة على «ترجمة» عدّت فحص محرك «تفريغ»، والتشغيل
        # بدأ بمحرك مش متحقق منه. الرجوع بالفكس بيخلي asked تبقى [1].
        from subflow_qt.preflight import MODE_TRANSLATE
        window, dialog = self.open_card()
        batch = window.batch
        batch.run_engine = (lambda: "translate-only" if batch.mode == MODE_TRANSLATE
                            else "local")
        batch.engine.engine_run_problem = (
            lambda name, *rest: "no_route" if name == "translate-only" else "")
        asked = []
        dialog.startRequested.connect(lambda: asked.append(1))
        dialog.modes.buttons[MODE_TRANSLATE].click()
        dialog.start_btn.setEnabled(True)
        dialog.start_btn.click()
        self.assertEqual(asked, [],
                         "Start began a run with an engine the check never saw")

    def test_a_copy_only_run_is_not_blocked_by_the_missing_engine_of_the_stored_mode(self):
        """الاتجاه التاني لنفس القراية القديمة، وهو اللي بيخلي البرنامج يقول لأ لحاجة يقدر عليها.

        الوضع المخزّن «تفريغ + ترجمة» ومحرك الترجمة مش موجود، والشخص اختار «نسخ
        فقط». النسخ مش محتاج المحرك ده، فالبدء لازم يبقى مفتوح - وعلى الشجرة
        اللي قبل الفكس الزرار كان بيتقفل ويقول إن المحرك ناقص.
        """
        from subflow_qt.preflight import MODE_TRANSCRIBE
        from subflow_qt.state import MODE_TRANSCRIBE_TRANSLATE
        window, dialog = self.open_card()
        folder, (video,) = self.files("clip.mp4")
        window.add_paths([video])
        batch = window.batch
        batch.mode = MODE_TRANSCRIBE_TRANSLATE
        batch.run_engine = (lambda: "translate-only"
                            if batch.mode == MODE_TRANSCRIBE_TRANSLATE else "local")
        batch.engine.engine_run_problem = (
            lambda name, *rest: "models_missing" if name == "translate-only" else "")
        asked = []
        dialog.startRequested.connect(lambda: asked.append(1))
        dialog.modes.select(MODE_TRANSCRIBE)
        self.assertTrue(dialog._sync_start_state(),
                        "the card refused a copy-only run for an engine it does not need")
        dialog.start_btn.click()
        self.assertEqual(len(asked), 1, "a copy-only run that needs no engine was not started")

    def test_a_second_press_before_the_run_begins_asks_for_one_run(self):
        # الشاشة بتفضل مفتوحة لحد آخر _start، فالزرار ممكن يتداس مرتين قبل ما
        # التشغيل يبدأ. الضغطة التانية مش طلب تاني: الزرار بيتقفل بعد الطلب.
        window, dialog = self.open_startable_card()
        asked = []
        dialog.startRequested.connect(lambda: asked.append(1))
        dialog.start_btn.click()
        dialog.start_btn.click()
        self.assertEqual(len(asked), 1,
                         "two presses on Start asked for two runs")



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
