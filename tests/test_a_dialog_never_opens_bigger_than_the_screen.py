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
        # الحجم اللي النافذة بتفتح بيه، مش `adjustSize` بعدين: `adjustSize`
        # بيرجّع حجم `sizeHint`، وده في الحوارات دي أصغر من المحتوى لأن
        # المحتوى جوّه منطقة تمرير. الفحص لازم يقيس اللي بيفتح فعلًا.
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
        self.assert_capped(dialog, 700, 520, "the settings dialog")

    def test_the_settings_content_fits_the_width_it_is_given(self):
        """المحتوى أوسع من الكادر بيتقصّ، ومفتاح مش ظاهر مش إعداد.

        القياس كان 647 بكادر 620: آخر السطر ومفتاحين ورا الحد. الحالة دي
        بتقرا عرض المحتوى داخل منطقة التمرير، زي ما حالة الموسيقى بتقرا
        ارتفاعها.
        """
        with screen_of(1920, 1080):
            dialog = self.window().build_settings_dialog()
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        areas = dialog.findChildren(QtWidgets.QScrollArea)
        self.assertTrue(areas, "the settings page is not inside a scroll area")
        area = areas[0]
        self.assertLessEqual(
            area.widget().sizeHint().width(), area.viewport().width(),
            "the settings page asks for %d pixels inside a %d-pixel viewport, so the "
            "end of a sentence and a key field sit outside the dialog"
            % (area.widget().sizeHint().width(), area.viewport().width()))

    def test_the_translate_dialog_is_capped(self):
        window = self.window()
        with screen_of(1920, 1080):
            window.open_translate(os.path.join(os.getcwd(), "clip.mp4"))
        self.addCleanup(window._translate_dialog.deleteLater)
        self.assert_capped(window._translate_dialog, 760, 620,
                           "the translate dialog")

    def test_the_music_dialog_shows_its_own_action_inside_the_cap(self):
        """الزرار اللي الحوار موجود عشانه لازم يبان جوّه الكادر.

        قياس الكادر لوحده بيعدّي على حوار 10x10. الحالة دي بتقرا مستطيل
        الزرار داخل مستطيل الحوار: كادر 320 كان أصغر من محتوى 434، فزرار
        التثبيت كان تحت الطيّة ومستحيل يبان.
        """
        window = self.window()
        seen = []
        with screen_of(1920, 1080), patch.object(
                QtWidgets.QDialog, "exec", lambda self: seen.append(self) or 0):
            window.open_music()
        self.assertTrue(seen, "the music dialog was never opened")
        dialog = seen[0]
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        # المحتوى نفسه لازم يسع في الكادر: مش الحوار بس. منطقة التمرير
        # بتخفي اللي مش داخل، والزرار اللي الحوار موجود عشانه كان تحت
        # الطيّة بكادر 320 ومحتوى 434.
        areas = dialog.findChildren(QtWidgets.QScrollArea)
        self.assertTrue(areas, "the music page is not inside a scroll area")
        area = areas[0]
        self.assertLessEqual(
            area.widget().sizeHint().height(), area.viewport().height(),
            "the music page asks for %d pixels inside a %d-pixel viewport, so its "
            "own action is below the fold and the cap is smaller than the content"
            % (area.widget().sizeHint().height(), area.viewport().height()))

    def test_the_music_dialog_is_capped(self):
        window = self.window()
        seen = []
        with screen_of(1920, 1080), patch.object(
                QtWidgets.QDialog, "exec", lambda self: seen.append(self) or 0):
            window.open_music()
        self.assertTrue(seen, "the music dialog was never opened")
        self.addCleanup(seen[0].deleteLater)
        self.assert_capped(seen[0], 560, 520, "the music dialog")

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
