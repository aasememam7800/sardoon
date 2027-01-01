# -*- coding: utf-8 -*-
"""التأكيد على حاجة بتغيّر نص الشخص بيقول زراراته بكلام البرنامج.

`QMessageBox.Yes | QMessageBox.No` بياخد كلامه من ملف ترجمة بتاع Qt، مش من
نصوص البرنامج - فالأزرار تطلع بلغة تانية أو بكلمة عامة زي «Yes» جنب سؤال
بالعربي. `_ask_quit` اتعمل صح، والحالتين دول كانوا لسه على الشكل القديم:
شيل كل الأقفال، وترتيب السطور.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtCore, QtWidgets  # noqa: E402

from test_qt import WorkspaceFixture  # noqa: E402

QT_WORDS = ("yes", "no", "&yes", "&no", "ok", "cancel")


class ADestructiveConfirmationAsksInTheAppsWords(WorkspaceFixture, unittest.TestCase):
    def read_and_answer(self, window, choose):
        seen = []

        def look():
            modal = QtWidgets.QApplication.activeModalWidget()
            if modal is None:
                return
            seen.append([b.text() for b in modal.buttons()])
            for button in modal.buttons():
                if button.text() == choose:
                    button.click()
                    return
            # مفيش زرار بالكلمة المتوقعة: الحوار بيتقفل هنا عشان الفحص يفشل
            # بالسطر اللي بيقول إيه اللي ظهر، مش يستنى لحد ما الوقت يخلص.
            # فحص بيفشل بالتعليق أسوأ من فحص بيفشل.
            modal.done(0)

        QtCore.QTimer.singleShot(0, look)
        return seen

    def assert_the_apps_words(self, labels, lang):
        from subflow_qt.strings import tr
        self.assertTrue(labels, "the confirmation never appeared")
        buttons = labels[0]
        self.assertEqual(len(buttons), 2,
                         "the confirmation has %d buttons: %r" % (len(buttons), buttons))
        for text in buttons:
            self.assertNotIn(text.strip().lower(), QT_WORDS,
                             "a button carries Qt's own word %r rather than the app's: %r"
                             % (text, buttons))

    def test_clearing_every_lock_asks_in_the_apps_words(self):
        _engine, window = self.make(lang="en")
        lines = window.workspace.lines
        from test_qt import make_srt
        path = make_srt(None, "clip.srt", lines=2)
        window.lineset.load(path)
        self.app.processEvents()
        window.lineset.toggle_protection([0])
        self.app.processEvents()
        self.assertTrue(window.lineset.protected_count(),
                        "the line was not protected, so there is nothing to clear")
        from subflow_qt.strings import tr
        seen = self.read_and_answer(window, tr("protect_clear"))
        lines.clear_protection()
        self.app.processEvents()
        self.assert_the_apps_words(seen, "en")

    def test_tidying_asks_in_the_apps_words(self):
        _engine, window = self.make(lang="en")
        from subflow_qt.strings import tr
        from subflow_qt import pages_editor
        page = pages_editor.EditorPage(window.engine, {})
        self.addCleanup(page.deleteLater)
        seen = self.read_and_answer(window, tr("editor_tidy"))
        page._confirm_tidy({"before": 3, "after": 2, "retimed": 1})
        self.app.processEvents()
        self.assert_the_apps_words(seen, "en")


if __name__ == "__main__":
    unittest.main()
