# -*- coding: utf-8 -*-
"""عرض ضيّق: البانلين بيتطبقوا لوحدهم، والعتبة هي المقاس مش رقم بالإحساس.

الجدول في `Workspace.BOTH_OPEN_NEED` هو العتبة: أقل عرض للمحتوى والبانلين
مفتوحين، مقاس عند 100% و140% بالعربي والإنجليزي. تحتيه المحتوى بيطلب أكتر
من اللي النافذة بتديه، فالبانلين بيتطبقوا. التست هنا بيقيس الجدول تاني، فلو
القياس والجدول اختلفوا (خط اتغيّر، عمود اتوسّع) بيحمر بدل ما العتبة تبقى رقم
قديم حد كتبه.
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except Exception:                                    # pragma: no cover
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ThePanelsFoldOnANarrowWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        import i18n
        from subflow_qt import theme
        cls.i18n, cls.theme = i18n, theme
        i18n.load()

    def tearDown(self):
        self.i18n.set_language("ar")

    def make(self, lang="en", scale=100, width=1400):
        from subflow_qt.window import MainWindow
        from test_qt import FakeEngine, destroy
        self.i18n.set_language(lang)
        self.theme.apply(self.app, True, scale)
        engine = FakeEngine(None, None)
        values = engine.load_settings()
        values["ui_language"] = lang
        window = MainWindow(engine, values)
        window.apply_direction()
        window.show()
        self.app.processEvents()
        # مقاس ثابت بعد العرض: منصة offscreen شاشتها 800 فبتقصّر النافذة عند
        # show، والمقاس اللي بيتقاس لازم يكون المقاس اللي إحنا طالبينه.
        window.setFixedSize(width, 800)
        for _ in range(4):
            self.app.processEvents()
        folder = tempfile.mkdtemp()
        paths = []
        for i in range(3):
            path = os.path.join(folder, "t%d.mp4" % i)
            with open(path, "wb") as handle:
                handle.write(b"v")
            paths.append(path)
        window.add_paths(paths)
        self.app.processEvents()
        self.addCleanup(destroy, window)
        return window

    def test_a_narrow_window_folds_both_panels(self):
        """أضيق من المقاس: البانلين بيتطبقوا لوحدهم، والشريطين بيفضلوا."""
        window = self.make("en", 100, width=1000)
        workspace = window.workspace
        self.assertTrue(workspace.queue.collapsed(),
                        "the queue stayed open on a window narrower than its need")
        self.assertTrue(workspace.media_collapsed(),
                        "the preview stayed open on a window narrower than its need")
        self.assertFalse(workspace.media_body.isVisible(),
                         "the preview body is still on screen")

    def test_a_wide_window_keeps_the_panels_open(self):
        """أوسع من المقاس: مفيش طي تلقائي - الشاشة الكبيرة مابتتغيّرش."""
        window = self.make("en", 100, width=1500)
        workspace = window.workspace
        # المنصة هنا شاشتها 800، فالنافذة بتتفتح مطوية؛ بنفتحها زي ما الشخص
        # بيعمل، وبعدين بنتأكد إن القاعدة مش بتطويها تاني على مقاس واسع.
        workspace.queue.set_collapsed(False)
        workspace.set_media_collapsed(False)
        window.setFixedSize(1500, 800)
        for _ in range(4):
            self.app.processEvents()
        self.assertFalse(workspace.queue.collapsed(),
                         "the queue folded on a window that has room for it")
        self.assertFalse(workspace.media_collapsed(),
                         "the preview folded on a window that has room for it")

    def test_the_fold_matches_the_need_at_the_width_it_is_at(self):
        """الطي بيطابق المقارنة عند العرض اللي هو عليه، وما بيتذبذبش.

        طلب البانل بيتحرك مع العرض (صفوف الطابور بتلفّ)، فالرقم اللي بيتقاس
        عند عرض تاني مش دليل على حالة العرض ده. السطر بيسأل سؤالين: عند
        العرض W الحالة = (W >= الطلب عند W)، وبعد ما التخطيط يستقر، إعادة
        السؤال بتدّي نفس الإجابة. الطي اللي بيتذبذب أسوأ من الغلط: بيترفرف.
        """
        for scale in (100, 140):
            for lang in ("en", "ar"):
                window = self.make(lang, scale, width=1600)
                workspace = window.workspace
                workspace.queue.set_collapsed(False)
                workspace.set_media_collapsed(False)
                for _ in range(4):
                    self.app.processEvents()
                need = workspace.both_open_need()
                try:
                    for width in (need + 40, need - 40):
                        workspace.setFixedSize(width, 800)
                        for _ in range(6):
                            self.app.processEvents()
                        at_width = workspace.both_open_need()
                        folded = workspace.queue.collapsed()
                        self.assertEqual(
                            folded, width < at_width,
                            "%s %d%%: at %d px the need is %d and the queue is %s"
                            % (lang, scale, width, at_width,
                               "folded" if folded else "open"))
                        # الاستقرار: نفس السؤال تاني بعد ما التخطيط يستقر.
                        workspace.queue.set_collapsed(folded)
                        for _ in range(6):
                            self.app.processEvents()
                        again = workspace.both_open_need()
                        self.assertEqual(
                            workspace.queue.collapsed(), width < again,
                            "%s %d%%: at %d px the fold changed its mind (%d -> %d)"
                            % (lang, scale, width, at_width, again))
                finally:
                    workspace.setMinimumSize(0, 0)
                    workspace.setMaximumSize(16777215, 16777215)
