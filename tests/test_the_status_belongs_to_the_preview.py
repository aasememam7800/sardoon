# -*- coding: utf-8 -*-
"""الحالة في رأس المعاينة بتترسم من ناحية اللي هي بتاعته - بالحبر، مش بالحساب.

العيب: في العربي كان نص الفشل ملزوق في «جرّب تاني» بدل سهم المعاينة، فالسطر
بيتقري كأن الفشل بتاع الزرار. السبب إن الهيدر LTR مثبّت (عشان النص العربي ما
يتقصّش في QToolButton)، و`ElidedLabel` بيرسم بـ`AlignLeading`، والـleading في
هيدر LTR هو الشمال.

**الحالتين بيقروا الحبر المرسوم:** اللابل بيتصوّر، وبيتاخد مدى الـx اللي فيه
بكسل مش لون الخلفية. النسخة الأولى كانت بتحسب مكان النص من `i18n.is_rtl()` و
مستطيل الويدجت - وده بيفترض إن اللابل بيطيع اللغة، وهو السؤال نفسه: لما
اتفرض `AlignLeft` على `paintEvent` فضلت الحالات الثلاثة خضرا. الحبر مش بيفترض
حاجة.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import cuepreview_panel  # noqa: E402

WIDTH = 360
# أقل من كده فرق لون مش حبر: الخلفية ممكن تختلف درجة واحدة عن بكسل لجاره.
INK_THRESHOLD = 24


class _NoLines(object):
    """lineset فاضي: المعاينة بتقرا منه المسار والسطور بس."""

    path = ""
    lines = []
    selected = None


class _Engine(object):
    def burn_style(self, *args, **kwargs):
        return ""


def _app():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def ink_span(widget):
    """(أول x، آخر x) للبكسلات اللي مش خلفية، في إحداثيات الويدجت نفسه."""
    image = widget.grab().toImage()
    width, height = image.width(), image.height()
    if width < 2 or height < 2:
        return None
    background = image.pixelColor(0, 0)
    first = last = None
    for x in range(width):
        for y in range(height):
            colour = image.pixelColor(x, y)
            if (abs(colour.red() - background.red())
                    + abs(colour.green() - background.green())
                    + abs(colour.blue() - background.blue())) > INK_THRESHOLD:
                if first is None:
                    first = x
                last = x
                break
    if first is None:
        return None
    return (first, last)


class TheStatusBelongsToThePreview(unittest.TestCase):
    def setUp(self):
        self.app = _app()
        self.language = i18n.language()
        self.addCleanup(i18n.set_language, self.language)

    def _laid_out(self, lang):
        i18n.set_language(lang)
        panel = cuepreview_panel.CuePreviewPanel(_Engine(), _NoLines(), {})
        self.addCleanup(panel.deleteLater)
        panel.resize(WIDTH, 260)
        panel.retranslate()
        panel._last_status = cuepreview_panel._status_maker("cue_preview_failed")
        panel._say_summary()
        panel._apply_direction()
        panel.show()
        self.app.processEvents()
        panel.layout().activate()
        self.app.processEvents()
        self.assertTrue(panel.retry_btn.isVisibleTo(panel),
                        "the failure state shows no retry button")
        return panel

    def _gaps(self, panel):
        """المسافتين من الحبر المرسوم: لسهم المعاينة، ولزرار «جرّب تاني»."""
        summary, header, retry = panel.summary, panel.header_btn, panel.retry_btn
        span = ink_span(summary)
        self.assertIsNotNone(span, "the status label painted nothing to measure")
        first, last = span
        ink_left = summary.mapTo(panel, QtCore.QPoint(first, 0)).x()
        ink_right = summary.mapTo(panel, QtCore.QPoint(last, 0)).x()
        header_left = header.mapTo(panel, QtCore.QPoint(0, 0)).x()
        header_right = header.mapTo(panel, QtCore.QPoint(header.width(), 0)).x()
        retry_left = retry.mapTo(panel, QtCore.QPoint(0, 0)).x()
        retry_right = retry.mapTo(panel, QtCore.QPoint(retry.width(), 0)).x()
        if i18n.is_rtl():
            return (abs(header_left - ink_right), abs(retry_right - ink_left))
        return (abs(ink_left - header_right), abs(retry_left - ink_right))

    def test_in_arabic_the_ink_sits_against_the_expander(self):
        panel = self._laid_out("ar")
        to_header, to_retry = self._gaps(panel)
        self.assertLess(to_header, to_retry,
                        "the Arabic status ink is nearer the retry button (%d px) than "
                        "the preview expander (%d px), so it reads as the button's"
                        % (to_retry, to_header))

    def test_in_english_the_ink_sits_against_the_expander(self):
        panel = self._laid_out("en")
        to_header, to_retry = self._gaps(panel)
        self.assertLess(to_header, to_retry,
                        "the English status ink is nearer the retry button (%d px) than "
                        "the preview expander (%d px)" % (to_retry, to_header))

    def test_the_ink_is_on_the_expander_side_in_both_languages(self):
        """الترتيب نفسه: الحبر بين السهم والفراغ، والزرار بره الاتنين."""
        for lang in ("ar", "en"):
            panel = self._laid_out(lang)
            to_header, to_retry = self._gaps(panel)
            self.assertLess(to_header, to_retry,
                            "in %r the status ink is not on the expander's side" % (lang,))


if __name__ == "__main__":
    unittest.main()
