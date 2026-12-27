# -*- coding: utf-8 -*-
"""المعاينة الصغيرة بترسم كل سطر جوّاها، ومفيش سطر بيتقصّ عند الحافة.

المعاينة (`_StylePreview`) بتستخدم نفس راسم الحرق، والراسم بيلفّ النص على
سطرين وبيصغّر الخط عشان يوصّل - ولو ما قدرش بيرجّع السطور كلها بدل ما يشيل
سطر. المشكلة مش في اللفّ: المشكلة إن حجم الخط في المعاينة بيتحسب بمقياس
الحرق (`font_size * height / 288`) وبعدين بيتثبّت على أرضية ١٠ بكسل. على
معاينة ٤٨ بكسل المقياس بيطلب ٧، فيبقى ١٠، فالسطور بتبقى أطول من الصندوق
اللي اتحسبت له، والراسم بيحطّها من تحت ويسيب فوقها يطلع بره الحافة - والقصّ
بياكل السطور اللي فوق.

الاختبار بيرسم المعاينة الحقيقية ويقيس: كل سطر اترسم لازم يكون جوّه
الصندوق. مش بيسأل عن حجم الخط ولا عن عدد السطور - بيسأل عن الحالة اللي
الشخص بيشوفها.
"""
import unittest

from test_qt import HAVE_QT

if HAVE_QT:
    from test_qt import QtCore, QtGui, QtWidgets

# سطر طويل عادي: بيتلفّ على سطرين في العرض الكبير، وأكتر في العمود الضيّق.
LONG_AR = ("وده سطر طويل خالص فيه كلام كتير عشان المعاينة الصغيرة ما تقدرش "
           "تشيله في سطرين مهما صغّرت الخط وفيه كلام زيادة كمان")
LONG_EN = ("and this is a long line with enough words that the small preview "
           "cannot hold it in two lines however far the type is shrunk, with more after")
STYLE = {"font_size": 20, "outline": 1, "position": "Bottom", "color": "#FFFFFF"}


def block_box(rect, rows, font):
    """مستطيل الكتلة اللي اترسمت فعلاً، بنفس حساب الراسم."""
    metrics = QtGui.QFontMetricsF(font)
    step = metrics.height() * 1.08
    total = step * (len(rows) - 1) + metrics.ascent() + metrics.descent()
    if True:
        top = rect.bottom() - rect.height() * 0.08 - total
    return top, top + total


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

    def preview(self, text, width, height):
        from subflow_qt import media, burn_text
        widget = media._StylePreview()
        widget.resize(width, height)
        widget.set_text(text)
        widget.set_style(STYLE)
        widget.show()
        self.app.processEvents()
        rect = QtCore.QRectF(widget.rect())
        font = burn_text.font_for(STYLE, burn_text.paint_size(rect.height(), STYLE["font_size"]))
        rows, font = burn_text.lines(text, font, max(1.0, rect.width() - 2 * burn_text.PAD))
        self.addCleanup(widget.deleteLater)
        return rect, rows, font, widget.drawn

    def test_no_drawn_line_falls_outside_the_preview(self):
        outside = []
        for name, text in (("ar", LONG_AR), ("en", LONG_EN)):
            for width in (260, 180, 120):
                rect, rows, font, drawn = self.preview(text, width, 48)
                top, bottom = block_box(rect, rows, font)
                if top < rect.top() - 0.5 or bottom > rect.bottom() + 0.5:
                    outside.append("%s at %d px: %d line(s) in a %.0f px box, block %.1f..%.1f"
                                   % (name, width, len(rows), rect.height(), top, bottom))
                if drawn != rows:
                    outside.append("%s at %d px: the widget drew %r and the renderer made %r"
                                   % (name, width, drawn, rows))
        self.assertEqual(outside, [], "; ".join(outside))


if __name__ == "__main__":
    unittest.main(verbosity=2)
