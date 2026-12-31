# -*- coding: utf-8 -*-
"""سؤال الخروج بيخص الشغل اللي فيه، وزراراته من نصوص البرنامج.

قبل كده كان بيسأل «فيه تفريغ شغال» حتى والشغل واقف، وأزراره Yes/No بتاعة Qt -
فلغتهم كانت بتيجي من ملف ترجمة مش من نصوصنا.

والجملة نفسها كانت بتسمّي نوع واحد من الشغل. البوابة بتفتح على كل اللي شغال -
المزامنة، والحريق، والترجمة، والتفريغ - فالجملة اللي بتسمّي نوع واحد بتقول
حاجة غلط في التلاتة التانية. الأربعة هنا لأن تلاتة منهم ما كانش فيه عليهم
حالة أصلاً، وده اللي خلّى الغلط يعيش.
"""
import os
import sys
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtCore, QtWidgets  # noqa: E402

from test_qt import WorkspaceFixture, wait_until  # noqa: E402

# الجملة اللي لازم تتقال في كل حالة: كلمة «شغل» عامة، فبتفضل صح لو الشغل
# واحد أو تلاتة، ومفيش قامة تانية لازم تتزامن مع `_running_work`.
ASKED = "فيه شغل لسه ما خلصش. تلغيه وتقفل؟"


class FakeRunner(object):
    """حاجة شغالة بنفس الواجهة اللي `_running_work` بيقراها."""

    def __init__(self):
        self.cancelled = False

    def is_running(self):
        return True

    def cancel(self):
        self.cancelled = True


class TheQuitQuestionIsAboutTheWork(WorkspaceFixture, unittest.TestCase):
    def read_and_answer(self, window, choose):
        """بيقرا الحوار اللي ظهر، ويدوس الزرار اللي `choose` بيسميه."""
        seen = []

        def look():
            modal = QtWidgets.QApplication.activeModalWidget()
            if modal is None:
                return
            buttons = [b.text() for b in modal.buttons()]
            seen.append({"text": modal.text(), "buttons": buttons})
            target = [b for b in modal.buttons() if b.text() == choose]
            if target:
                target[0].click()
            else:
                modal.reject()

        QtCore.QTimer.singleShot(0, look)
        QtCore.QTimer.singleShot(30, look)
        window.app_quit_action.trigger()
        self.app.processEvents()
        return seen

    def assert_asked(self, window, seen):
        self.assertTrue(seen, "quitting during work asked nothing")
        shown = seen[0]
        self.assertEqual(ASKED, shown["text"],
                         "the question does not name the work the gate covers: %r" % (shown,))
        self.assertIn("استنى", shown["buttons"],
                      "the button that keeps working is not the app's own word: %r" % (shown,))
        self.assertTrue([b for b in shown["buttons"] if b.startswith("اقفل")],
                        "the button that quits is not the app's own word: %r" % (shown,))
        for english in ("&Yes", "&No", "Yes", "No"):
            self.assertNotIn(english, shown["buttons"],
                             "a button is Qt's own rather than the app's: %r" % (shown,))
        self.assertTrue(window.isVisible(),
                        "choosing to wait closed the window anyway")

    def test_quitting_an_idle_program_asks_nothing(self):
        _engine, window = self.make(lang="ar")
        seen = self.read_and_answer(window, "")
        self.assertEqual([], seen,
                         "the program asked about work that was not running: %r" % (seen,))
        self.assertFalse(window.isVisible(),
                         "quitting an idle program left the window open")

    def test_a_transcription_is_named_when_it_is_what_is_running(self):
        engine, window = self.make(behavior={"a.mp4": "slow"}, lang="ar")
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: window.is_busy(), timeout=15))
        self.assert_asked(window, self.read_and_answer(window, "استنى"))

    def test_a_sync_is_named_when_it_is_what_is_running(self):
        _engine, window = self.make(lang="ar")
        window._syncing = True
        self.addCleanup(lambda: setattr(window, "_syncing", False))
        self.assert_asked(window, self.read_and_answer(window, "استنى"))

    def test_a_burn_is_named_when_it_is_what_is_running(self):
        _engine, window = self.make(lang="ar")
        runner = FakeRunner()
        window._burn_runner = runner
        self.addCleanup(lambda: setattr(window, "_burn_runner", None))
        self.assert_asked(window, self.read_and_answer(window, "استنى"))

    def test_a_translation_is_named_when_it_is_what_is_running(self):
        _engine, window = self.make(lang="ar")
        page = types.SimpleNamespace(is_busy=lambda: True, cancel=lambda: None)
        window._translate_dialog = types.SimpleNamespace(page=page)
        self.addCleanup(lambda: setattr(window, "_translate_dialog", None))
        self.assert_asked(window, self.read_and_answer(window, "استنى"))


if __name__ == "__main__":
    unittest.main()
