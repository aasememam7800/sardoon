# -*- coding: utf-8 -*-
"""صناديق الصيغ الثمانية في نافذة التصدير: الشخص بيشوفها ويستخدمها.

العيب اللي الحارس ده بيقفله: الصناديق كانت بتتحط في `QWidgetAction` جوه قايمة
منبثقة من التصميم القديم، وبعدين النافذة بتحط نفس الويدجت في تخطيطها.
`setDefaultWidget` بيملك الويدجت، فبيفضل مخفي مهما النافذة عملت - والثمانية
اختقوا من المنتج كله، والسويت كلها خضراء، لأن مفيش تست بيسأل غير «الويدجت
موجود» و«الاختيار اتحفظ».

السؤال هنا مش «الكائن موجود»: `isVisible()` بعد ما النافذة تتعرض، و`isEnabled()`،
وإن الضغط بيغيّر الاختيار اللي التصدير بيقراه.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from test_qt import WorkspaceFixture  # noqa: E402
from subflow_qt.workspace import FORMATS  # noqa: E402

try:
    from PySide6 import QtWidgets  # noqa: F401
    HAVE_QT = True
except Exception:  # pragma: no cover
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheExportFormatsAreUsable(WorkspaceFixture, unittest.TestCase):
    def test_every_format_box_is_visible_and_enabled_in_the_window(self):
        for lang in ("en", "ar"):
            _engine, window = self.make(lang=lang)
            bar = window.workspace.export_bar
            bar.options.show()
            for _ in range(4):
                self.app.processEvents()
            self.addCleanup(bar.options.close)
            boxes = bar.checks
            self.assertEqual(
                sorted(key for key, _text in FORMATS), sorted(boxes),
                "%s: the bar's boxes are %s and the app's formats are %s"
                % (lang, sorted(boxes), [key for key, _text in FORMATS]))
            self.assertEqual(
                8, len(boxes),
                "%s: the bar has %d format boxes, not the eight formats"
                % (lang, len(boxes)))
            hidden = sorted(key for key, box in boxes.items() if not box.isVisible())
            self.assertEqual(
                [], hidden,
                "%s: %d of the 8 format boxes are in the window but not visible: "
                "%s. A box a person cannot see is a format they cannot pick - and "
                "this is what a test that asks whether the widget exists cannot see"
                % (lang, len(hidden), ", ".join(hidden)))
            disabled = sorted(key for key, box in boxes.items() if not box.isEnabled())
            self.assertEqual([], disabled,
                             "%s: format boxes present but disabled: %s"
                             % (lang, ", ".join(disabled)))

    def test_pressing_a_format_box_changes_what_will_be_exported(self):
        _engine, window = self.make(lang="en")
        bar = window.workspace.export_bar
        bar.options.show()
        for _ in range(4):
            self.app.processEvents()
        self.addCleanup(bar.options.close)
        before = list(bar.chosen())
        self.assertIn("mp4", before, "mp4 is not chosen to begin with: %r" % before)
        bar.checks["vtt"].click()
        for _ in range(3):
            self.app.processEvents()
        self.assertIn("vtt", bar.chosen(),
                      "pressing the vtt box did not add vtt to the chosen formats: "
                      "%r - the box is decoration" % (bar.chosen(),))
        bar.checks["vtt"].click()
        for _ in range(3):
            self.app.processEvents()
        self.assertNotIn("vtt", bar.chosen(),
                         "pressing it again did not take vtt back out: %r"
                         % (bar.chosen(),))


if __name__ == "__main__":
    unittest.main()
