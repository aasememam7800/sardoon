# -*- coding: utf-8 -*-
"""مسار التصدير في الشريط بيقول المكان الحقيقي، في العربي كمان.

اللي بيتقال للشخص في الشريط هو المكان اللي الملف بيروح له. المسار ده
بيفشل تلات حاجات:

1. **الترتيب في العربي**: الشريط بيحط المسار في لابل بيورث اتجاه الواجهة،
   والواجهة في العربي من اليمين لليسار. فالمقاطعات المعزولة بتترتب من
   اليمين، والقراية تبدأ من آخر مجلد - يعني المسار بيتقري مقلوب.
2. **القص من غير نقط**: اللابل مش بيقصّ بـ(…)، فالمسار الطويل بيتقطع عند
   حافة اللابل من غير علامة، واللي اتشال مش معروف.
3. **العرض الأدنى ١٢٠**: مع `QSizePolicy.Ignored` اللابل بيتكبس لأصغر عرض
   ومفيش حاجة بتقول إن فيه باقي.

الاختبار بيسأل عن الحالة: اتجاه اللابل، والنص اللي بيترسم فعلاً، وهل
بيوصل آخر مجلد ولا بيتقطع في نصه.
"""
import unittest

from test_qt import HAVE_QT

if HAVE_QT:
    from test_qt import QtCore, QtWidgets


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

    def bar(self, lang="ar", width=420):
        from subflow_qt import window as window_module
        self.i18n.set_language(lang)
        self.theme.apply(self.app, False, 100)
        from test_qt import FakeEngine, destroy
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
        bar.resize(width, bar.height())
        bar.set_path(long_path())
        self.app.processEvents()
        return bar

    def test_the_path_is_laid_out_from_the_root_in_both_languages(self):
        """من اليمين لليسار المسار بيتقري مقلوب، فاللابل لازم يكون LTR."""
        problems = []
        for lang in ("ar", "en"):
            bar = self.bar(lang)
            direction = bar.path.layoutDirection()
            if direction != QtCore.Qt.LeftToRight:
                problems.append("%s: the path label lays out %s, so the folders run "
                                "backwards" % (lang, "right to left"
                                               if direction == QtCore.Qt.RightToLeft
                                               else "by the parent"))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_a_long_path_is_cut_with_a_mark_and_keeps_its_ends(self):
        """القص بيبان، وبداية المسار وآخره هما اللي بيفضلوا."""
        problems = []
        for lang in ("ar", "en"):
            bar = self.bar(lang, width=300)
            widget = bar.path
            shown = widget.shown() if hasattr(widget, "shown") else widget.text()
            room = widget.fontMetrics().horizontalAdvance(shown)
            if room > widget.width() + 1:
                problems.append("%s: the shown text needs %d px in a %d px label, so it "
                                "is cut with nothing to say it was cut"
                                % (lang, room, widget.width()))
            flat = shown.replace("\u2066", "").replace("\u2069", "")
            part = flat[flat.index("D:"):] if "D:" in flat else flat
            pieces = [piece for piece in part.split("\\") if piece]
            last = long_path().split("\\")[-1]
            if pieces[:1] != ["D:"]:
                problems.append("%s: the shown path does not start at the root: %r"
                                % (lang, shown))
            if pieces[-1:] != [last]:
                problems.append("%s: the shown path does not end with the file name %r: %r"
                                % (lang, last, shown))
            if widget.fullText() != shown and "\u2026" not in shown:
                problems.append("%s: a path was cut without an ellipsis: %r" % (lang, shown))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_the_whole_path_is_still_there(self):
        """اللي اتقصّ لازم يكون موجود في مكان: التلميح هو المسار كامل."""
        bar = self.bar()
        self.assertEqual(bar.path.toolTip(), long_path())


if __name__ == "__main__":
    unittest.main(verbosity=2)
