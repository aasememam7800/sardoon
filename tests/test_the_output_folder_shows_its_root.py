# -*- coding: utf-8 -*-
"""خانة مجلد الإخراج بتتعرض من أول المسار، مش من آخره.

`QLineEdit` بيسكرول لآخر النص، فاللي بيتعرض آخر جزء من المسار (`rs/Maka po/
Desktop` في تقرير 4.1.0) - والشاشة دي هي اللي بيتأكد فيها الشخص إن الملف
بيروح مكانه.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6 import QtWidgets  # noqa: E402

from subflow_qt.preflight import show_path_from_root  # noqa: E402

LONG = os.path.join(os.path.expanduser("~"), "Desktop",
                    "a folder whose name is longer than the field",
                    "and another one", "output")


class OutputFolderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_the_field_shows_the_path_from_its_root(self):
        field = QtWidgets.QLineEdit()
        self.addCleanup(field.deleteLater)
        show_path_from_root(field, LONG)
        self.assertEqual(field.text(), LONG)
        self.assertEqual(field.cursorPosition(), 0,
                         "the field is scrolled to the end of the path, so its root is off screen")

    def test_the_whole_path_is_on_hover(self):
        field = QtWidgets.QLineEdit()
        self.addCleanup(field.deleteLater)
        show_path_from_root(field, LONG)
        self.assertEqual(field.toolTip(), LONG)


if __name__ == "__main__":
    unittest.main()
