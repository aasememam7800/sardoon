# -*- coding: utf-8 -*-
"""كل نافذة ليها سقف من الشاشة، والاختبار بيقيس السقف ده على كل مدخل.

`widgets.cap_to_screen` لوحدها متغطية، لكن الأربع مداخل اللي بتناديها ما كانش
فيه حاجة بتمسك: شيل النداء ومفيش تست بيحمرّ، فالنافذة بترجع أكبر من الشاشة
والزرار اللي تحت بيطلع بره. الاختبار هنا بيبني نفس النوافذ اللي المستخدم
بيشوفها وبيقيس أدنى مقاس ليها: على شاشة واسعة بيساوي الرقم المقصود (وده اللي
بيسقط لو النداء اتشال)، وعلى شاشة صغيرة بيتقص.
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets

import test_qt
from subflow_qt import logview
from subflow_qt.window import MainWindow


class Screen(object):
    def __init__(self, width, height):
        self._rect = QtCore.QRect(0, 0, width, height)

    def availableGeometry(self):
        return self._rect

    def geometry(self):
        return self._rect


def screen_of(width, height):
    return patch.object(QtWidgets.QApplication, "primaryScreen",
                        return_value=Screen(width, height))


class EveryDialogIsCappedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.engine = test_qt.FakeEngine({})
        self.addCleanup(lambda: None)

    def window(self):
        window = MainWindow(self.engine, self.engine.load_settings())
        window.ask_quit = lambda: True
        self.addCleanup(window._request_quit)
        return window

    def assert_capped(self, dialog, width, height, name):
        """السقف بيتقاس باللي النافذة بتفتح بيه، مش بأقل حاجة تقبلها.

        `setMinimumSize` كانت بتخلي الرقم أرضية، فالفحص اللي بيقرا
        `minimumSize` كان بيعدّي على نافذة 462 بكادر 320. هنا بنقرا السقف
        نفسه وبعدين الحجم اللي النافذة بتطلبه، والاتنين لازم يكونوا جوه الرقم.
        """
        self.assertEqual((width, height),
                         (dialog.maximumSize().width(), dialog.maximumSize().height()),
                         "%s did not take its cap of %dx%d on a 1920x1080 screen: "
                         "it allows %dx%d, so the call that caps it is gone or has "
                         "the wrong numbers"
                         % (name, width, height,
                            dialog.maximumSize().width(), dialog.maximumSize().height()))
        dialog.adjustSize()
        self.app.processEvents()
        asked = dialog.size()
        self.assertLessEqual(asked.height(), height,
                             "%s opens at %d pixels tall against a %d cap, so the "
                             "cap is a floor rather than a cap"
                             % (name, asked.height(), height))
        self.assertLessEqual(asked.width(), width,
                             "%s opens at %d pixels wide against a %d cap"
                             % (name, asked.width(), width))

    def test_the_settings_dialog_is_capped(self):
        with screen_of(1920, 1080):
            dialog = self.window().build_settings_dialog()
        self.addCleanup(dialog.deleteLater)
        self.assert_capped(dialog, 620, 520, "the settings dialog")

    def test_the_translate_dialog_is_capped(self):
        window = self.window()
        with screen_of(1920, 1080):
            window.open_translate(os.path.join(os.getcwd(), "clip.mp4"))
        self.addCleanup(window._translate_dialog.deleteLater)
        self.assert_capped(window._translate_dialog, 760, 620,
                           "the translate dialog")

    def test_the_music_dialog_is_capped(self):
        window = self.window()
        seen = []
        with screen_of(1920, 1080), patch.object(
                QtWidgets.QDialog, "exec", lambda self: seen.append(self) or 0):
            window.open_music()
        self.assertTrue(seen, "the music dialog was never opened")
        self.addCleanup(seen[0].deleteLater)
        self.assert_capped(seen[0], 560, 320, "the music dialog")

    def test_the_log_window_is_capped(self):
        with screen_of(1920, 1080):
            window = logview.LogDialog(self.engine, "")
        self.addCleanup(window.deleteLater)
        self.assert_capped(window, 620, 420, "the log window")

    def test_a_small_screen_cuts_the_cap(self):
        with screen_of(1024, 600):
            dialog = self.window().build_settings_dialog()
        self.addCleanup(dialog.deleteLater)
        self.assertLessEqual(dialog.maximumSize().height(), 600 - 40,
                             "the settings dialog still allows %d pixels of "
                             "height on a 600-pixel screen"
                             % dialog.maximumSize().height())


if __name__ == "__main__":
    unittest.main(verbosity=2)
