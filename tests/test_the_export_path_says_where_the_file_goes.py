# -*- coding: utf-8 -*-
"""مسار التصدير بيتقري من الجذر، والجملة حواليه بتفضل باتجاه الواجهة.

اللي بيتقال للشخص في الشريط هو المكان اللي الملف بيروح له، والجملة كلها
`إلى <المسار>`. حاجتين لازم يكونوا صح في نفس الوقت:

1. **المسار** بيتقري من الجذر لآخر مجلد في كل لغة. في العربي الاتجاه بيعكس
   ترتيب المقاطعات، فالمسار بيتقري من آخر مجلد للجذر - مقلوب. الحل مش قلب
   اتجاه اللابل كله، لأن ده بيقلب **الجملة**: حرف الجر «إلى» بيروح على
   الشمال والجملة تتقري من آخرها. الحل عزل المسار كوحدة LTR جوّه الجملة.
2. **الجملة** بتفضل باتجاه الواجهة: أول حرف فيها على اليمين في العربي، وعلى
   الشمال في الإنجليزي.

الاختبار بيقيس الاتنين من التخطيط الفعلي للّي اللابل بيرسمه، مش من خاصية
على الودجت: `QTextLayout` على نفس النص ونفس الخط، وموضع أول حرف وموضع أول
مقاطعة في المسار.

والقص: المسار الطويل بيتقصّ في النص بـ(…) ويفضل طرفيه - الجذر واسم الملف -
وعلى أقل عرض للّابل (١٢٠) لسه الطرفين موجودين.
"""
import unittest

from test_qt import HAVE_QT

if HAVE_QT:
    from test_qt import QtCore, QtGui, QtWidgets


def long_path():
    return ("D:\\مشاريع\\ترجمة 2026\\حلقة الحلقة الرابعة والأربعين\\"
            "النسخة النهائية للعميل\\ترجمة_الحلقة_الرابعة_والأربعين_نهائي.srt")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheExportPathSaysWhereTheFileGoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import i18n
        from subflow_qt import theme
        cls.i18n, cls.theme = i18n, theme
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def bar(self, lang="ar", width=None):
        from subflow_qt import window as window_module
        from test_qt import FakeEngine, destroy
        self.i18n.set_language(lang)
        self.theme.apply(self.app, False, 100)
        engine = FakeEngine(None, None)
        values = engine.load_settings()
        values["ui_language"] = lang
        win = window_module.MainWindow(engine, values)
        win.apply_direction()
        win.resize(1440, 900)
        win.show()
        self.app.processEvents()
        self.addCleanup(destroy, win)
        bar = win.workspace.export_bar
        if width is not None:
            bar.resize(width, bar.height())
        bar.set_path(long_path())
        self.app.processEvents()
        return bar

    def placed(self, widget):
        """(موضع أول حرف، موضع أول مقاطعة في المسار، موضع اسم الملف، العرض)."""
        text = widget.fullText()
        font = widget.font()
        option = QtGui.QTextOption()
        option.setTextDirection(widget.layoutDirection())
        layout = QtGui.QTextLayout(text, font)
        layout.setTextOption(option)
        layout.beginLayout()
        line = layout.createLine()
        line.setLineWidth(4000)
        layout.endLayout()
        drive = text.find("D:")
        name = text.find("ترجمة_الحلقة")
        return (line.cursorToX(0)[0], line.cursorToX(drive)[0],
                line.cursorToX(name)[0], line.naturalTextWidth())

    def test_the_sentence_keeps_the_interface_direction(self):
        """حرف الجر على اليمين في العربي: الجملة ما اتقلبتش مع المسار."""
        problems = []
        for lang, want in (("ar", "right"), ("en", "left")):
            widget = self.bar(lang).path
            first, _drive, _name, width = self.placed(widget)
            near_right = abs(first - width) < 12
            near_left = first < 12
            if want == "right" and not near_right:
                problems.append("%s: the sentence starts at x=%.1f of a %.1f wide line, so it "
                                "does not start at the right edge" % (lang, first, width))
            if want == "left" and not near_left:
                problems.append("%s: the sentence starts at x=%.1f, not at the left edge"
                                % (lang, first))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_the_path_reads_from_the_root(self):
        """أول مقاطعة في المسار على شمال اسم الملف: المسار من الجذر لآخر مجلد."""
        problems = []
        for lang in ("ar", "en"):
            widget = self.bar(lang).path
            _first, drive, name, _width = self.placed(widget)
            if drive >= name:
                problems.append("%s: the drive sits at x=%.1f and the file name at x=%.1f, so the "
                                "path reads from the last folder back to the root"
                                % (lang, drive, name))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_a_long_path_is_cut_with_a_mark_and_keeps_its_ends(self):
        """على أقل عرض للّابل: القص بيبان، والجذر واسم الملف لسه موجودين."""
        problems = []
        for lang in ("ar", "en"):
            widget = self.bar(lang).path
            shown = widget.shown()
            room = widget.fontMetrics().horizontalAdvance(shown)
            if room > widget.width() + 1:
                problems.append("%s: the shown text needs %d px in a %d px label"
                                % (lang, room, widget.width()))
            if widget.fullText() != shown and "\u2026" not in shown:
                problems.append("%s: a cut path with no ellipsis: %r" % (lang, shown))
            flat = shown.replace("\u2066", "").replace("\u2069", "")
            part = flat[flat.index("D:"):] if "D:" in flat else flat
            pieces = [piece for piece in part.split("\\") if piece]
            if pieces[:1] != ["D:"]:
                problems.append("%s: the shown path does not start at the root: %r" % (lang, shown))
            if pieces[-1:] != [long_path().split("\\")[-1]]:
                problems.append("%s: the shown path does not end with the file name: %r"
                                % (lang, shown))
            if widget.minimumWidth() < 120:
                problems.append("%s: the label can be squeezed to %d px, where the middle cut "
                                "keeps neither end" % (lang, widget.minimumWidth()))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_the_whole_path_is_still_there(self):
        bar = self.bar()
        self.assertEqual(bar.path.toolTip(), long_path())


if __name__ == "__main__":
    unittest.main(verbosity=2)
