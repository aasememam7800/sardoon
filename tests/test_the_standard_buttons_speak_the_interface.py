# -*- coding: utf-8 -*-
"""أزرار Qt الجاهزة بتتكلم لغة الواجهة، مش الإنجليزي.

العيب: مفيش `QTranslator` في الشجرة كلها. فزرار Yes/No في `QMessageBox.question`
بيطلع بالإنجليزي جوّه واجهة عربية - في `lines.py` و`window.py` و`pages.py` - وده
أول حاجة الشخص بيقراها في مربع بياخد منه قرار.

الاختبار بيسأل الزرار نفسه، مش شكل الكود: بيفتح `QMessageBox` حقيقي بعد تثبيت
ترجمة الواجهة، ويقرا نص `Yes`.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from test_qt import HAVE_QT  # noqa: E402

if HAVE_QT:
    from test_qt import QtWidgets  # noqa: E402
    import subflow_qt.qtstrings as qtstrings  # noqa: E402


@unittest.skipUnless(HAVE_QT, "Qt is not installed")
class TheStandardButtonsSpeakTheInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def yes_text(self):
        box = QtWidgets.QMessageBox()
        box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
        text = box.button(QtWidgets.QMessageBox.Yes).text()
        box.deleteLater()
        return text

    def test_an_arabic_interface_has_arabic_standard_buttons(self):
        self.assertTrue(qtstrings.install(self.app, "ar"),
                        "there is no Arabic Qt translation to install, so the buttons stay English")
        text = self.yes_text()
        self.assertNotEqual("Yes", text.replace("&", ""),
                            "a QMessageBox inside an Arabic interface still says %r: no "
                            "QTranslator is installed, so every standard button speaks English" % text)
        self.assertTrue(any("\u0600" <= ch <= "\u06ff" for ch in text),
                        "the Arabic interface produced %r, which is not Arabic" % text)

    def test_an_english_interface_stays_english(self):
        qtstrings.install(self.app, "en")
        self.assertEqual("Yes", self.yes_text().replace("&", ""))

    def test_switching_back_and_forth_leaves_one_translation_installed(self):
        """التبديل المتكرر ما يكدّسش مترجمين: القديم بيتشال قبل الجديد."""
        for _ in range(5):
            qtstrings.install(self.app, "ar")
            qtstrings.install(self.app, "en")
        qtstrings.install(self.app, "ar")
        self.assertTrue(any("\u0600" <= ch <= "\u06ff" for ch in self.yes_text()))
        self.assertLessEqual(len(getattr(self.app, "_subflow_translators", [])), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
