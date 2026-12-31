# -*- coding: utf-8 -*-
"""القايمة بتعمل اللي بتقوله: كل مدخل بيتضغط من مكانه، والشاشة هي اللي بتتحقق.

المدخل اللي بيفتح نافذة بيتضغط، واللي بيتقرا هو النافذة اللي ظهرت - مش نافذة
بنيناها بإيدينا وقلنا إنها نفس الحاجة.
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

import i18n  # noqa: E402
from test_qt import WorkspaceFixture  # noqa: E402


class TheAppMenuDoesWhatItSays(WorkspaceFixture, unittest.TestCase):
    def press_and_read(self, action):
        """بيضغط المدخل ويقرا النافذة اللي ظهرت، وبعدين يقفلها."""
        seen = []

        def look():
            modal = QtWidgets.QApplication.activeModalWidget()
            seen.append(modal)
            if modal is not None:
                modal.accept()

        QtCore.QTimer.singleShot(0, look)
        action.trigger()
        self.app.processEvents()
        self.assertTrue(seen, "the menu entry opened nothing at all")
        return seen[0]

    def test_the_settings_entry_opens_the_settings_window(self):
        _engine, window = self.make(lang="en")
        shown = self.press_and_read(window.app_settings_action)
        self.assertIsNotNone(shown, "the settings entry opened nothing")
        from subflow_qt.window import SettingsDialog
        self.assertIsInstance(shown, SettingsDialog,
                             "the settings entry opened something else: %r" % (shown,))
        self.assertEqual("Settings", shown.windowTitle(),
                         "the window that opened does not say it is the settings")

    def test_the_log_entry_opens_the_log(self):
        _engine, window = self.make(lang="en")
        shown = self.press_and_read(window.app_log_action)
        self.assertIsNotNone(shown, "the log entry opened nothing")
        from subflow_qt.logview import LogDialog
        self.assertIsInstance(shown, LogDialog,
                             "the log entry opened something else: %r" % (shown,))
        # النافذة اللي بتظهر لازم تكون بتعرض السجل، مش نافذة فاضية بنفس الاسم.
        self.assertIn("App started", shown.view.toPlainText(),
                      "the log window opened with nothing in it: %r"
                      % (shown.view.toPlainText()[:80],))

    def test_the_settings_page_shows_the_same_about_sentence(self):
        """جملة واحدة للاسم والرقم ومكان الناتج، على القايمة وفي الإعدادات."""
        from subflow_qt.window import about_text
        from subflow_qt.pages import SettingsPage
        engine, window = self.make(lang="en")
        shown = self.press_and_read(window.app_settings_action)
        page = shown.findChild(SettingsPage)
        self.assertIsNotNone(page, "the settings window opened without its page")
        self.assertEqual(about_text(engine), page.about_text.text(),
                         "the settings page builds its own about sentence: %r"
                         % (page.about_text.text(),))

    def test_the_language_entry_changes_the_interface(self):
        _engine, window = self.make(lang="ar")
        self.assertEqual("الإعدادات", window.app_settings_action.text())
        window.app_language_actions["en"].trigger()
        self.app.processEvents()
        self.assertEqual("Settings", window.app_settings_action.text(),
                         "the menu still reads Arabic after picking English")
        self.assertEqual("Log", window.app_log_action.text())
        self.assertTrue(window.app_language_actions["en"].isChecked(),
                        "the language that is in force is not the one ticked")
        self.assertFalse(window.app_language_actions["ar"].isChecked())

    def test_the_about_entry_shows_the_version_and_the_output_folder(self):
        engine, window = self.make(lang="en")
        shown = self.press_and_read(window.app_about_action)
        self.assertIsNotNone(shown, "the about entry opened nothing")
        self.assertIsInstance(shown, QtWidgets.QMessageBox,
                             "the about entry opened something else: %r" % (shown,))
        text = shown.text()
        self.assertIn(engine.APP_VERSION, text,
                      "the about window does not name the version: %r" % (text,))
        self.assertIn(engine.output_dir(), text,
                      "the about window does not say where the output goes: %r" % (text,))
        self.assertEqual("About", shown.windowTitle())


if __name__ == "__main__":
    unittest.main()
