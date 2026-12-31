# -*- coding: utf-8 -*-
"""الصف اللي تحت المؤشر بياخد لونه من اللوحة، في الثيمين.

اللون كان مكتوب في المفوض (`#161b20`)، فالصف اللي تحت المؤشر في الثيم الفاتح
كان شريط أسود والنص الغامق بتاعه بيختفي جواه. الحالة بترسم المفوض في الثيمين
وتقرا البكسلات، مش بتقرا الكود.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import lines as lines_module  # noqa: E402
from subflow_qt import theme  # noqa: E402
from subflow_qt.state import Line  # noqa: E402

HARDCODED = QtGui.QColor("#161b20")


class _Model(QtCore.QAbstractListModel):
    def __init__(self, line):
        super().__init__()
        self._line = line

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else 1

    def line(self, row):
        return self._line if row == 0 else None

    def source_index(self, row):
        return row


class _Lineset(object):
    def is_protected(self, row):
        return False


class _Panel(QtCore.QObject):
    """اللي المفوض بيقراه من اللوحة، وبس: الموديل والاختيار."""

    def __init__(self, line):
        super().__init__()
        self.model = _Model(line)
        self.view = None
        self.lineset = _Lineset()

    def selected_row(self):
        return -1


class HoverRowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def painted(self, dark):
        theme.apply(self.app, dark, 100)
        line = Line(0.0, 2.0, "a line of the transcript under the pointer", confidence=0.9)
        panel = _Panel(line)
        delegate = lines_module.LineDelegate(panel)
        image = QtGui.QImage(420, 46, QtGui.QImage.Format.Format_ARGB32)
        image.fill(QtGui.QColor(theme.palette(dark)["bg"]))
        painter = QtGui.QPainter(image)
        option = QtWidgets.QStyleOptionViewItem()
        option.rect = QtCore.QRect(0, 0, 420, 46)
        option.state = QtWidgets.QStyle.State_MouseOver
        option.direction = QtCore.Qt.LeftToRight
        delegate.paint(painter, option, panel.model.index(0, 0))
        painter.end()
        return image, theme.palette(dark)

    def count(self, image, colour):
        wanted = colour.rgb() & 0x00FFFFFF
        found = 0
        for x in range(0, image.width(), 2):
            for y in range(0, image.height(), 2):
                if (image.pixel(x, y) & 0x00FFFFFF) == wanted:
                    found += 1
        return found

    def test_the_light_theme_paints_the_hovered_row_in_its_own_colour(self):
        image, colours = self.painted(False)
        hover = QtGui.QColor(colours["row_hover"])
        self.assertGreater(self.count(image, hover), 200,
                           "the hovered row is not painted in the light theme's row_hover")

    def test_the_light_theme_does_not_paint_the_hardcoded_near_black(self):
        image, _colours = self.painted(False)
        self.assertEqual(self.count(image, HARDCODED), 0,
                         "the hovered row is painted the hardcoded near-black in the light theme")

    def test_the_dark_theme_paints_the_hovered_row_in_its_own_colour(self):
        image, colours = self.painted(True)
        hover = QtGui.QColor(colours["row_hover"])
        self.assertGreater(self.count(image, hover), 200,
                           "the hovered row is not painted in the dark theme's row_hover")


if __name__ == "__main__":
    unittest.main()
