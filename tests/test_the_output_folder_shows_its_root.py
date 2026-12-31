# -*- coding: utf-8 -*-
"""خانة مجلد الإخراج في البطاقة بتتعرض من أول المسار، مش من آخره.

`QLineEdit` بيسكرول لآخر النص، فاللي بيتعرض آخر جزء من المسار (`rs/Maka po/
Desktop` في تقرير 4.1.0) - والشاشة دي هي اللي بيتأكد فيها الشخص إن الملف
بيروح مكانه. الحالة بتبني البطاقة نفسها وتقرا الخانة اللي الشخص بيشوفها،
فلو الربط اتشال من البطاقة الحالة بترسب حتى لو الدالة لسه موجودة.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6 import QtWidgets  # noqa: E402

from qt_teardown import destroy  # noqa: E402

import i18n  # noqa: E402
from subflow_qt.preflight import PresetCard  # noqa: E402
from subflow_qt.state import Batch  # noqa: E402
from test_qt import FakeEngine  # noqa: E402

LONG = os.path.join(os.path.expanduser("~"), "Desktop",
                    "a folder whose name is longer than the field",
                    "and another one", "output")


class OutputFolderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def card(self):
        i18n.set_language("en")
        engine = FakeEngine()
        batch = Batch(engine, engine.load_settings())
        batch.preset.out_dir = LONG
        card = PresetCard(batch)
        self.addCleanup(destroy, card)
        return card

    def test_the_card_shows_the_path_from_its_root(self):
        card = self.card()
        self.assertEqual(card.out.text(), LONG)
        self.assertEqual(card.out.cursorPosition(), 0,
                         "the card's field is scrolled to the end of the path, "
                         "so its root is off screen")

    def test_the_card_puts_the_whole_path_on_hover(self):
        card = self.card()
        self.assertEqual(card.out.toolTip(), LONG)


if __name__ == "__main__":
    unittest.main()
