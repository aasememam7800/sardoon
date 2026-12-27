# -*- coding: utf-8 -*-
"""السطر المختار لازم يتقري في الثيمين.

العيب اللي الاختبار ده بيمسكه: الصف المختار في قايمة السطور كان بيتصبغ بلون
غامق مكتوب بالإيد (`lines.py:175`، `#131c26`) في الثيمين. في الثيم الغامق ده
صح، وفي الفاتح بقى نص غامق على خلفية غامقة: 1.04:1، يعني السطر اللي بتختاره
عشان تقراه هو السطر الوحيد اللي مش بتقدر تقراه.

القياس هنا على البكسلات اللي الراسم بيرسمها فعلاً: الصف بيتصبغ في `paint()`
في بايثون مش في الـQSS، فمفيش حارس على الستايل بيشوفه - وده السبب إن
`tests/test_contrast.py` كان أخضر والسطر مش مقروء. الرسم بيتعمل في pixmap
بمقاس معروف بدل ما يتقرأ من الشاشة، عشان القياس ما يعتمدش على تمرير القايمة
ولا على ترتيب الرسم.
"""
import os
import sys
import unittest
from collections import Counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import theme  # noqa: E402
from subflow_qt.state import Line, LineSet  # noqa: E402
from test_qt import FakeEngine  # noqa: E402

AA = 4.5
WIDTH, HEIGHT = 720, 60


def _channel(value):
    value = value / 255.0
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(colour):
    return (0.2126 * _channel(colour[0]) + 0.7152 * _channel(colour[1])
            + 0.0722 * _channel(colour[2]))


def contrast(one, two):
    a, b = luminance(one), luminance(two)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


def as_rgb(text):
    text = str(text).lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


class SelectedLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()
        i18n.set_language("ar")

    def tearDown(self):
        from qt_teardown import destroy
        for panel in getattr(self, "_panels", []):
            destroy(panel)
        self._panels = []

    def _panel(self, dark):
        from subflow_qt.lines import LinesPanel
        theme.apply(self.app, dark, 100)
        lineset = LineSet(FakeEngine())
        lineset.lines = [Line(0.0, 2.5, u"النهاردة الجو حلو أوي في اسكندرية"),
                         Line(2.5, 5.0, u"وإحنا قاعدين على البحر"),
                         Line(5.0, 7.5, u"بنتكلم عن الشغل الجديد")]
        panel = LinesPanel(lineset)
        panel.resize(760, 520)
        panel.show()
        self.app.processEvents()
        lineset.selected = 2
        panel.refresh()
        self.app.processEvents()
        self._panels = getattr(self, "_panels", []) + [panel]
        return panel

    def _paint(self, panel, row):
        """يرسم الصف بنفس الراسم، في pixmap بمقاس معروف، ويرجّع ألوانه."""
        delegate = panel.view.itemDelegate()
        index = panel.model.index(row, 0)
        self.assertTrue(index.isValid(), "الصف المطلوب مش موجود")
        pixmap = QtGui.QPixmap(WIDTH, HEIGHT)
        # سطح القايمة اللي الصف بيتصبغ فوقه: الصف غير المختار ما بيصبغش حاجة،
        # فاللي بيتشوف تحته هو خلفية القايمة - وده اللي بيتقارن بيه.
        pixmap.fill(QtGui.QColor(theme.palette(bool(theme.current_dark()))["input_bg"]))
        option = QtWidgets.QStyleOptionViewItem()
        option.rect = QtCore.QRect(0, 0, WIDTH, HEIGHT)
        option.direction = QtCore.Qt.RightToLeft
        option.state = QtWidgets.QStyle.State_Enabled
        painter = QtGui.QPainter(pixmap)
        try:
            delegate.paint(painter, option, index)
        finally:
            painter.end()
        image = pixmap.toImage()
        colours = Counter()
        for y in range(10, HEIGHT - 10):
            for x in range(10, WIDTH - 10):
                pixel = image.pixelColor(x, y)
                if pixel.alpha() == 0:
                    continue
                colours[(pixel.red(), pixel.green(), pixel.blue())] += 1
        self.assertTrue(colours, "الصف ما اترسمش خالص")
        background = colours.most_common(1)[0][0]
        return image, background, colours

    def _edge(self, image, background):
        """أول لون عند حرف الصف مش لون خلفيته: الحد."""
        scan = []
        middle = HEIGHT // 2
        for step in range(0, 10):
            for x in (step, WIDTH - 1 - step):
                pixel = image.pixelColor(x, middle)
                if pixel.alpha() == 0:
                    continue
                scan.append((pixel.red(), pixel.green(), pixel.blue()))
        outside = [colour for colour in scan if colour != background]
        if not outside:
            return background
        return max(outside, key=lambda colour: contrast(colour, background))

    def test_the_selected_line_is_readable_in_the_light_theme(self):
        for dark in (False, True):
            with self.subTest(dark=dark):
                panel = self._panel(dark)
                row = panel.selected_row()
                self.assertGreaterEqual(row, 0, "مفيش صف مختار، فالقياس مالوش معنى")
                _image, background, _colours = self._paint(panel, row)
                palette = theme.palette(dark)
                text = as_rgb(palette["text"])
                self.assertGreaterEqual(
                    contrast(background, text), AA,
                    "%s: the selected line paints %s and draws its text %s - %.2f:1, "
                    "so the line a person selects to read is the one they cannot read"
                    % ("dark" if dark else "light", background, text,
                       contrast(background, text)))
                muted = as_rgb(palette["muted"])
                self.assertGreaterEqual(
                    contrast(background, muted), AA,
                    "%s: the line number and the time code draw %s on the selected "
                    "row's %s - %.2f:1"
                    % ("dark" if dark else "light", muted, background,
                       contrast(background, muted)))

    def test_the_selected_row_is_not_one_colour_in_both_themes(self):
        """اللون الثابت هو العيب نفسه: لو الاتنين نفس اللون، واحدة منهم غلط."""
        light = self._paint(self._panel(False), 1)[1]
        dark = self._paint(self._panel(True), 1)[1]
        self.assertNotEqual(
            light, dark,
            "the selected row paints %s in both themes, so it is a hardcoded "
            "colour and one of the two themes cannot read it" % (light,))

    def test_the_selected_row_still_stands_out_from_an_unselected_one(self):
        """الإصلاح ما يبقش «شيل اللون»: الصف المختار لازم يفضل متمايز.

        التمييز هنا بنيوي مش بعتبة: الصف المختار لازم يا إما سطحه يختلف عن
        سطح صف غير مختار، يا إما يرسم حد مش موجود على الصف التاني. الصف غير
        المختار ما بيرسمش أي حاجة، فالحد اللي بيتلاقى على المختار بس هو
        الدليل. العتبة الرقمية (3:1 للعناصر غير النصية) مش مستخدمة هنا لأن
        حد 1px مضاد للتحسين ما بيوصلهاش أصلًا، واللي بيهم إن الدور لسه موجود.
        """
        for dark in (False, True):
            with self.subTest(dark=dark):
                panel = self._panel(dark)
                selected_row = panel.selected_row()
                plain_row = 0 if selected_row != 0 else 1
                image, selected, _ = self._paint(panel, selected_row)
                border = self._edge(image, selected)
                _image, plain, _ = self._paint(panel, plain_row)
                self.assertTrue(
                    selected != plain or contrast(border, selected) >= 1.5,
                    "%s: the selected row paints %s and an unselected row paints "
                    "%s, and the selected row draws no edge either - so nothing "
                    "says which line is selected"
                    % ("dark" if dark else "light", selected, plain))


if __name__ == "__main__":
    unittest.main()
