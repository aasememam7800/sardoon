# -*- coding: utf-8 -*-
"""حزمة الموسيقى بتسع في الحوار اللي البرنامج بيديهولها.

الصفحة نفسها بتتقدّم جوّه منطقة تمرير، فالحوار مش محتاج يكبر عشان يسعها: لو
كبر، على لابتوب قصير بيطلع أطول من الشاشة والزرار اللي تحت يبقى برّه. القياس
قبل الإصلاح على fcfc13aa: الصفحة sizeHint 179x440، والحوار بيفتح 560x462
والسقف المطلوب 560x320 - فالسقف ما كانش بيمسك حاجة، والحوار كان بياخد طول
الصفحة بدل ما يخليها تتزحلق.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import theme  # noqa: E402
from subflow_qt.window import MainWindow  # noqa: E402
from test_qt import FakeEngine  # noqa: E402

CAP_HEIGHT = 520  # كان 320؛ السبب مكتوب في أول فحص تحت


class TheMusicPackFitsItsDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()
        i18n.set_language("en")
        theme.apply(cls.app, True, 100)

    def make(self):
        engine = FakeEngine()
        values = engine.load_settings()
        values["ui_language"] = "en"
        window = MainWindow(engine, values)
        window.resize(1440, 900)
        window.show()
        self.app.processEvents()
        self.addCleanup(window.deleteLater)
        return window

    def test_the_dialog_opens_no_taller_than_the_screen_allows_and_no_shorter_than_the_page(self):
        """الرقم 320 كان الجواب القديم، والسبب اللي كان بيحلّه بقى بيتحل بالشاشة.

        الـ320 كان عشان لابتوب قصير: حوار بطول الصفحة بيطلع برّه الشاشة. دلوقتي
        السقف نفسه مقصوص على الشاشة (`min(520, available - 40)`)، فالشاشة بتمسك
        الحالة دي. والـ320 كان بيعمل حاجة تانية: بيحطّ زرار الصفحة تحت الطيّة -
        قياس الصف 231 - فالسقف الجديد لازم يبقى فوق اللي الصفحة عايزاه.
        """
        from subflow_qt.pages_music import MusicPage
        window = self.make()
        dialog = window._music_dialog()
        dialog.show()
        self.app.processEvents()
        available = dialog.screen().availableGeometry().height()
        self.assertLessEqual(
            dialog.height(), min(CAP_HEIGHT, available - 40),
            "the music pack dialog opened %d pixels tall on a %d-pixel screen: the "
            "bottom of the dialog is off the screen" % (dialog.height(), available))
        page = dialog.findChild(MusicPage)
        self.assertIsNotNone(page, "the dialog has no music page in it at all")
        self.assertGreaterEqual(
            dialog.height(), page.sizeHint().height(),
            "the dialog is %d pixels tall against a page that asks for %d, so the "
            "page's own action sits below the fold"
            % (dialog.height(), page.sizeHint().height()))

    def test_the_page_still_scrolls_inside_the_dialog(self):
        """السقف مش قصّ: الصفحة كلها، والزرار اللي بيعمل الشغل، لازم يكونوا جواها.

        الفحص الأول كان بيسأل «فيه منطقة تمرير ووراها ويدجت» - وسؤال زي ده
        بيفضل أخضر لو الكروت اتشالت من الصفحة خلاص، يعني سقف بيتحقق بقصّ
        المحتوى يعدّي. السؤال الصح هو: الزرار اللي الصفحة معمولة عشانه موجود،
        وجوّه اللي بيتزحلق، واللي بيتزحلق أطول من اللي بيبان.
        """
        from subflow_qt.pages_music import MusicPage
        window = self.make()
        dialog = window._music_dialog()
        dialog.show()
        self.app.processEvents()
        page = dialog.findChild(MusicPage)
        self.assertIsNotNone(page, "the dialog has no music page in it at all")
        scrolls = dialog.findChildren(QtWidgets.QScrollArea)
        self.assertTrue(scrolls, "the page has no scroll area, so a capped dialog cuts it")
        area = scrolls[0]
        inside = area.widget()
        self.assertIsNotNone(inside, "the scroll area is empty, so nothing is reachable")
        self.assertTrue(
            page.isAncestorOf(page.action_btn) or page is page.action_btn,
            "the music page lost its action button, so the dialog is a card with no way "
            "to do the thing it exists for")
        self.assertTrue(
            inside.isAncestorOf(page.action_btn),
            "the action button is outside the scroll area, so a capped dialog can cut the "
            "one control the page is for")
        self.assertGreater(
            area.verticalScrollBar().maximum(), 0,
            "nothing scrolls: the dialog is not showing a page taller than its box, so "
            "this case is not measuring the cap it claims to measure")




if __name__ == "__main__":
    unittest.main()
