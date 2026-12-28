# -*- coding: utf-8 -*-
"""صفحة الأدوات في وضع النص: بتشتغل، وبتقول كام سطر رجع مش ترجمة.

العيب اللي الملف ده اتكتب عشانه: الصفحة كانت بتفك قيمتين من دالة بترجّع تلاتة،
فكل ترجمة نص أو مستند من الصفحة كانت بترمي "too many values to unpack" قبل ما
يوجد أي ناتج - والمستخدم يشوف خطأ المحرك. الفيك في الاختبارات كان بيرجّع
قيمتين، فالسويت فضلت خضرا.
"""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt.pages_tools import TranslatePage  # noqa: E402
from subflow_qt.strings import tr  # noqa: E402
from test_qt import FakeEngine, wait_until  # noqa: E402


class ToolsPageTextPathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="tools-text-")
        self.source = os.path.join(self.folder, "notes.txt")
        with open(self.source, "w", encoding="utf-8") as handle:
            handle.write("one\ntwo\n")

    def make_page(self, report=None):
        i18n.set_language("en")
        fake = FakeEngine()
        fake.text_report = report
        page = TranslatePage(fake, fake.load_settings())
        self.addCleanup(page.close)
        page.show()
        page.set_srt(self.source)
        for box, value in ((page.from_box, "en"), (page.to_box, "ar"),
                           (page.engine_box, "auto")):
            index = box.findData(value)
            self.assertGreaterEqual(index, 0, value)
            box.setCurrentIndex(index)
        return page

    def run_page(self, page):
        page.start()
        self.assertTrue(wait_until(self.app, lambda: not page.is_busy()),
                        "the page never finished the text translation")
        return page.result_text.text()

    def test_the_text_path_finishes_and_shows_the_output(self):
        page = self.make_page()
        shown = self.run_page(page)
        self.assertTrue(page.last_output, "the page finished with no output path")
        self.assertTrue(os.path.isfile(page.last_output))
        self.assertIn(os.path.basename(page.last_output), shown)
        self.assertIn(tr("text_translate_done") % (1, os.path.basename(page.last_output)),
                      shown)

    def test_a_blocked_report_reaches_the_page_and_names_the_reasons(self):
        report = {"lines": [{"index": 0, "viewer_blocked": True, "copy_blocked": True,
                             "deletion_blocked": False}],
                  "summary": {"viewer_blocked": 1, "copy_blocked": 1, "deletion_blocked": 0}}
        page = self.make_page(report)
        shown = self.run_page(page)
        self.assertIn(tr("text_translate_blocked") % (1, 1, 0, 0), shown)

    def test_an_engine_that_reports_nothing_still_shows_the_result(self):
        page = self.make_page(None)
        shown = self.run_page(page)
        self.assertNotIn(tr("text_translate_blocked") % (0, 0, 0, 0), shown)


if __name__ == "__main__":
    unittest.main()
