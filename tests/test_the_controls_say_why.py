# -*- coding: utf-8 -*-
"""The controls the inventory found broken, asserted the way they should behave.

All six are fixed now: each control is unavailable for the reason it names, says why in
its tooltip, and does what its label says when it is available. MARKED_AS_DEFECTS is
empty, and TheMarkedSetIsOneList keeps it that way - a new defect is fixed, not marked.
"""

import unittest

from control_walk import (HAVE_QT, QtWidgets, WalkMixin, WorkspaceFixture,  # noqa: E402
                          _preflight, walk)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class DefectsTheInventoryFound(WorkspaceFixture, unittest.TestCase):
    def test_clear_queue_is_disabled_when_there_is_nothing_to_clear(self):
        _engine, window = self.make(lang="en")
        button = window.workspace.queue.clear_btn
        self.assertFalse(button.isEnabled(),
                         "Clear queue is enabled on an empty queue, and pressing it does nothing")

    def test_find_replace_opens_with_no_lines(self):
        _engine, window = self.make(lang="en")
        lines = window.workspace.lines
        lines.tool_buttons["find"][0].click()
        self.app.processEvents()
        self.assertTrue(lines.find_row.isVisible(),
                        "Find / Replace does not open on an empty editor: the line guard runs "
                        "before the find branch in run_editor_action")

    def test_burn_and_export_is_disabled_with_no_file(self):
        _engine, window = self.make(lang="en")
        bar = window.workspace.export_bar
        self.assertFalse(bar.export_btn.isEnabled(),
                         "Burn and export is enabled with no file in the queue")
        self.assertTrue(bar.export_btn.toolTip().strip(),
                        "Burn and export is disabled with nothing to export and does not say why")

    def test_play_with_no_video_does_not_claim_to_be_playing(self):
        # مفيش فيديو: الزرار مقفول من الأول وبيقول ليه، ومهما اتداس ما بيقولش
        # إنه بيشتغل. الضغطة على زرار مقفول مش إجراء، والرسالة في التلميح.
        _engine, window = self.make(lang="en")
        player = window.workspace.player
        self.assertFalse(player.play_btn.isEnabled(),
                         "Play is enabled with no video open")
        self.assertTrue(player.play_btn.toolTip().strip(),
                        "Play is disabled with no video and does not say why")
        player.play_btn.click()
        self.app.processEvents()
        self.assertFalse(player.playing,
                         "The play button says it is playing with no video open")

    def test_the_follow_toggle_is_remembered(self):
        # النافذة التانية بتتبني من الإعدادات اللي المتجر فيه فعلًا. البناء
        # بمحرك جديد (زي ما كان هنا) بيقرا متجر تاني، فكان بيقول «المفتاح مش
        # محفوظ» وهو محفوظ: المحرك نفسه بيرجّع False بعد الضغطة.
        engine, window = self.make(lang="en")
        window.workspace.player.follow_btn.click()
        self.app.processEvents()
        self.assertFalse(window.workspace.player.follow,
                         "the toggle is off on screen")
        self.assertIs(engine.load_settings().get("video_follows_line"), False,
                      "the switch did not reach the settings store")
        again = self.make(lang="en", settings=dict(engine.load_settings()))[1]
        self.assertFalse(again.workspace.player.follow,
                         "the follow toggle is not saved: it starts on again after a restart")

    def test_the_flag_button_says_why_with_no_line(self):
        # Flag من غير سطر: مش متاح، والسبب مكتوب في التلميح - بدل ما يبقى
        # زرار شغال وضغطته من غير رد.
        _engine, window = self.make(lang="en")
        detail = window.workspace.detail
        self.assertFalse(detail.flag_btn.isEnabled(),
                         "Flag is enabled with no line selected")
        self.assertTrue(detail.flag_btn.toolTip().strip(),
                        "Flag is unavailable with no line and does not say why")

    def test_the_mode_chip_says_why_with_an_empty_queue(self):
        _engine, window = self.make(lang="en")
        chip = window.workspace.mode_chip
        seen = []
        original = QtWidgets.QDialog.exec
        QtWidgets.QDialog.exec = lambda dialog: (seen.append(type(dialog).__name__), 0)[1]
        try:
            chip.click()
            self.app.processEvents()
        finally:
            QtWidgets.QDialog.exec = original
        self.assertTrue(seen or not chip.isEnabled(),
                        "the mode chip does nothing on an empty queue: it neither opens the "
                        "before-you-start screen nor says why it cannot")

    def test_cancelling_the_before_you_start_screen_keeps_the_mode_it_wrote(self):
        engine, window = self.make(lang="en")
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        self.app.processEvents()
        before = window.batch.mode
        dialog = _preflight(window)
        dialog.show()
        self.app.processEvents()
        other = [key for key in dialog.modes.buttons if key != before][0]
        dialog.modes.buttons[other].click()
        self.app.processEvents()
        dialog.reject()
        self.app.processEvents()
        self.assertEqual(window.batch.mode, before,
                         "cancelling the before-you-start screen leaves the run mode it changed "
                         "on the way in: %r -> %r" % (before, window.batch.mode))

    def test_cancelling_the_before_you_start_screen_keeps_the_source_language_it_wrote(self):
        engine, window = self.make(lang="en")
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        self.app.processEvents()
        before = window.batch.preset.src
        dialog = _preflight(window)
        dialog.show()
        self.app.processEvents()
        box = dialog.preset_card.src
        index = next((i for i in range(box.count())
                      if box.itemData(i) not in (before, "auto", None, "mixed")), None)
        if index is None:
            self.skipTest("no second source language to switch to")
        box.setCurrentIndex(index)
        self.app.processEvents()
        dialog.reject()
        self.app.processEvents()
        self.assertEqual(window.batch.preset.src, before,
                         "cancelling the before-you-start screen leaves the source language it "
                         "wrote into the batch and the queue: %r -> %r" % (before, window.batch.preset.src))

    def test_a_line_tool_with_no_line_says_why(self):
        # الستة اللي بيحتاجوا سطر: merge وsplit وdelete وprotect وaccept في
        # الشريط والقايمة، وflag في كارت التفاصيل (اتصلح قبله). كلهم مقفولين
        # بلا سطر، وكل واحد بيقول ليه.
        _engine, window = self.make(lang="en")
        lines = window.workspace.lines
        for name in ("merge", "split"):
            widget = lines.tool_buttons[name][0]
            self.assertFalse(widget.isEnabled(),
                             "%s is offered with no line selected" % name)
            self.assertTrue(widget.toolTip().strip(),
                            "%s is disabled with no line and does not say why" % name)
        for name in ("delete", "protect", "accept"):
            action = lines.menu_actions[name][0]
            self.assertFalse(action.isEnabled(),
                             "%s is offered with no line selected" % name)
            self.assertTrue(action.toolTip().strip(),
                            "%s is disabled with no line and does not say why" % name)
        # واللي ما بيحتاجش سطر بيفضل متاح
        self.assertTrue(lines.tool_buttons["add"][0].isEnabled(),
                        "Add a line was disabled although it needs no line")


if __name__ == "__main__":
    unittest.main()


MARKED_AS_DEFECTS = {}


class TheMarkedSetIsOneList(unittest.TestCase):
    """المجموعة المعلَّمة بتتأكد في مكان واحد، والقايمة دي هي المكان.

    الخطر مش علامة بتفضل بعد الإصلاح - `expectedFailure` بيفشل لما التست تنجح،
    فالعلامة اللي اتصلّح عيبها بتتقال لوحدها. الخطر إن عيب جديد يتعلَّم بدل ما
    يتصلّح. عشان كده القايمة مكتوبة هنا، وأي اسم جديد فيها أو ناقص منها بيفشل
    التست دي: العلامة بتبقى تعديل متعمَّد على قايمة بتقول هي ليه.
    """

    def test_the_marked_set_is_exactly_the_list(self):
        marked = set()
        for name in dir(DefectsTheInventoryFound):
            if not name.startswith("test_"):
                continue
            method = getattr(DefectsTheInventoryFound, name)
            if getattr(method, "__unittest_expecting_failure__", False):
                marked.add("DefectsTheInventoryFound." + name)
        self.assertEqual(marked, set(MARKED_AS_DEFECTS),
                         "the marked set and MARKED_AS_DEFECTS disagree: a "
                         "defect was marked without being listed, or a listed "
                         "marker was removed without fixing it")

    def test_every_marker_says_what_is_broken_and_where_it_lives(self):
        for name, reason in MARKED_AS_DEFECTS.items():
            self.assertGreater(len(reason.split()), 8,
                               "%s has no plain-words reason" % name)
            self.assertIn("interface block", reason,
                          "%s does not name the queue item that owns it" % name)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class EveryUnavailableControlSaysWhy(WalkMixin, WorkspaceFixture, unittest.TestCase):
    """كل مفتاح ظاهر ومقفول في النافذة الأولى بيقول ليه، مش بيسكت.

    القاعدة اللي #596 حطها كانت على ستة مفاتيح بعينهم. الحارس ده بيحطها على
    كل مفتاح في الشاشة: مقفول من غير سبب مكتوب = عيب، لأنه بيقول «مش متاح»
    من غير ما يقول الشخص يعمل إيه. النهارده العدد صفر، واللي بيتغير بكرة
    بيتقال هنا بالاسم.
    """

    def test_no_visible_control_is_unavailable_without_a_reason(self):
        for lang in ("en", "ar"):
            _engine, window = self.make(lang=lang)
            self.app.processEvents()
            found = walk(window)
            # A menu item is a QAction, not a QWidget: it has no isEnabledTo and no
            # place in a window's tree. It answers the same question with its own
            # two facts, so it is asked rather than skipped.
            def unavailable_with_no_reason(widget):
                if isinstance(widget, QtWidgets.QWidget):
                    off = widget.isVisible() and not widget.isEnabledTo(window)
                else:
                    off = widget.isVisible() and not widget.isEnabled()
                return off and not (widget.toolTip() or "").strip()

            silent = sorted(key for key, widget in found.items()
                            if unavailable_with_no_reason(widget))
            self.assertEqual(silent, [],
                             "%s: controls unavailable with no reason a person can read: %r"
                             % (lang, silent))
