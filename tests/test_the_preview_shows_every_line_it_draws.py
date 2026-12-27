# -*- coding: utf-8 -*-
"""المعاينة بترسم جوّه صندوقها، والمقياس هو اللي بيحدد الحجم.

المعاينة بتستخدم راسم الحرق، وحجم الخط فيها هو مقياس الحرق
(`font_size * height / 288`). المشكلة اللي القاعدة دي بتحرسها: الراسم كان
بيحط أرضيتين - النسبة ما تنزلش تحت ٠٫٣٥ والحجم ما ينزلش تحت ١٠ بكسل - فكتلة
النص بتبقى أطول من الصندوق اللي اتحسبت له، والراسم بيحطها من تحت ويسيب
فوقها يطلع بره الصندوق ويتقصّ.

الاختبار بيسأل عن حاجتين مختلفتين، وكل واحدة بتقع لوحدها:

1. **المقياس**: `paint_size(48, 20)` لازم يكون ٣، مش ١٠. لو أي أرضية رجعت،
   الرقم ده بيتغيّر والاختبار بيقع - من غير ما يشوف صورة.
2. **الرسم**: الراسم بيتنده على مستطيل ٤٨ بكسل جوّه كانفس أكبر، والاختبار
   بيقرا البكسلات اللي اترسمت فعلاً ويسأل: فيه حبر فوق حد المستطيل؟ الحبر
   فوق الحد معناه سطر اتقصّ.

التنادي على الراسم مباشرةً - مش على ودجت - مقصود: الودجت عنده حد أدنى
للارتفاع بيرفض يصغر، فالاختبار اللي بيعتمد عليه بيسأل عن صندوق مش اللي في
إيده.
"""
import unittest

from test_qt import HAVE_QT

if HAVE_QT:
    from test_qt import QtCore, QtGui, QtWidgets

LONG_AR = ("وده سطر طويل خالص فيه كلام كتير عشان المعاينة الصغيرة ما تقدرش "
           "تشيله في سطرين مهما صغّرت الخط وفيه كلام زيادة كمان")
LONG_EN = ("and this is a long line with enough words that the small preview "
           "cannot hold it in two lines however far the type is shrunk, with more after")
STYLE = {"font_size": 20, "outline": 1, "position": "Bottom", "color": "#FFFFFF"}
CANVAS = (320, 220)
BOX_HEIGHT = 48


def ink_above(image, limit):
    """أعلى صف فيه حبر فوق `limit`، أو None لو مفيش."""
    for y in range(0, min(limit, image.height())):
        for x in range(image.width()):
            if image.pixel(x, y) & 0xFFFFFF:
                return y
    return None


def ink_rows(image):
    return [y for y in range(image.height())
            if any(image.pixel(x, y) & 0xFFFFFF for x in range(image.width()))]


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ThePreviewShowsEveryLineItDraws(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import i18n
        from subflow_qt import theme
        cls.i18n, cls.theme = i18n, theme
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()
        theme.apply(cls.app, False, 100)

    def draw_in_a_box(self, text, width, height=BOX_HEIGHT):
        """بيرسم الراسم نفسه في مستطيل بارتفاع محدّد جوّه كانفس أكبر."""
        from subflow_qt import burn_text
        image = QtGui.QImage(CANVAS[0], CANVAS[1], QtGui.QImage.Format_ARGB32)
        image.fill(QtGui.QColor("#000000"))
        top = (CANVAS[1] - height) // 2
        rect = QtCore.QRectF(0, top, width, height)
        painter = QtGui.QPainter(image)
        rows = burn_text.draw(painter, rect, text, STYLE)
        painter.end()
        return image, rect, rows

    def test_the_scale_decides_the_size(self):
        """`paint_size` مقياس خالص: مفيش أرضية بترفع الحجم فوق اللي الصندوق اتحسب له."""
        from subflow_qt import burn_text
        problems = []
        for height, font_size, want in ((48, 20, 3), (114, 28, 11), (288, 28, 28), (576, 28, 56)):
            got = burn_text.paint_size(height, font_size)
            if got != want:
                problems.append("paint_size(%d, %d) is %d, and the scale says %d"
                                % (height, font_size, got, want))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_no_drawn_line_falls_outside_the_box(self):
        """الحبر كله جوّه المستطيل، مقروء من البكسلات اللي اترسمت."""
        problems = []
        for name, text in (("ar", LONG_AR), ("en", LONG_EN)):
            for width in (260, 180, 120):
                image, rect, rows = self.draw_in_a_box(text, width)
                above = ink_above(image, int(rect.top()))
                if above is not None:
                    problems.append("%s at %d px: ink at y=%d, above the box that starts "
                                    "at y=%d, so %d line(s) were cut"
                                    % (name, width, above, int(rect.top()), len(rows)))
                drawn = ink_rows(image)
                if drawn and drawn[-1] > int(rect.bottom()) + 1:
                    problems.append("%s at %d px: ink at y=%d, below the box that ends at y=%d"
                                    % (name, width, drawn[-1], int(rect.bottom())))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_the_preview_widget_draws_what_the_renderer_made(self):
        """الودجت بيرسم نفس السطور، وجوّه نفسه."""
        from subflow_qt import media
        problems = []
        for text in (LONG_AR, LONG_EN):
            widget = media._StylePreview()
            widget.resize(260, widget.minimumHeight())
            widget.set_text(text)
            widget.set_style(STYLE)
            widget.show()
            self.app.processEvents()
            self.addCleanup(widget.deleteLater)
            if not widget.drawn:
                problems.append("the widget drew nothing at %d px" % widget.height())
                continue
            image = widget.grab().toImage()
            if ink_above(image, image.height()) is None:
                problems.append("the widget painted nothing inside itself")
        self.assertEqual(problems, [], "; ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
