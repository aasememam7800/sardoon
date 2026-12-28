# -*- coding: utf-8 -*-
"""تبديل ملف في الطابور ما يرميش تعديل لسه في مهلة الحفظ.

العيب: المحرر بيحفظ لوحده بعد ٧٠٠ مللي من آخر كتابة، والتبديل كان بيوقف
المؤقّت ويفضّي المحرر من غير ما يكتب. فتعديل اتكتب في المهلة - أو تعديل
حفظه فشل - كان بيختفي من غير رسالة، والملف على القرص يفضل زي ما هو.

الحالتين اللي بيتقاسوا هنا: التعديل بيتكتب قبل التبديل، ولو الكتابة فشلت
التبديل بيترفض والملف القديم بيفضل قدام المستخدم.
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
from subflow_qt import theme  # noqa: E402
from subflow_qt.state import LineSet  # noqa: E402
from subflow_qt.window import MainWindow  # noqa: E402
from test_qt import FakeEngine  # noqa: E402
from qt_teardown import destroy  # noqa: E402


def write_srt(folder, name, texts):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as handle:
        for index, text in enumerate(texts, 1):
            start = (index - 1) * 2.0
            handle.write("%d\n%s --> %s\n%s\n\n"
                         % (index, stamp(start), stamp(start + 1.5), text))
    return path


def stamp(seconds):
    hours, rest = divmod(float(seconds), 3600.0)
    minutes, rest = divmod(rest, 60.0)
    return "%02d:%02d:%02d,%03d" % (int(hours), int(minutes), int(rest),
                                    int(round((rest - int(rest)) * 1000)))


class RefusingEngine(FakeEngine):
    """محرك كتابته بتفشل: الحالة اللي التبديل كان بيبلع فيها التعديل."""

    def save_subs(self, path, rows):
        raise OSError("the disk refused the write")


class SwitchingKeepsPendingEditsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="queue-switch-")
        self.addCleanup(self._remove_folder)
        self.first = write_srt(self.folder, "first.srt", ["first line"])
        self.second = write_srt(self.folder, "second.srt", ["second line"])

    def _remove_folder(self):
        for name in os.listdir(self.folder):
            try:
                os.unlink(os.path.join(self.folder, name))
            except OSError:
                pass
        try:
            os.rmdir(self.folder)
        except OSError:
            pass

    def read(self, path):
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()

    def test_a_pending_edit_is_written_before_the_switch(self):
        lines = LineSet(FakeEngine())
        lines.load(self.first)
        self.assertTrue(lines.set_text(0, "edited before the switch"))
        # المؤقّت لسه شغّال: التعديل في المهلة، مش على القرص
        self.assertTrue(lines.has_unsaved())
        lines.load(self.second)
        self.assertIn("edited before the switch", self.read(self.first),
                      "the switch dropped an edit that was still inside the "
                      "autosave window")

    def test_the_switch_is_refused_when_the_pending_edit_cannot_be_saved(self):
        lines = LineSet(RefusingEngine())
        lines.load(self.first)
        failures = []
        lines.saveFailed.connect(failures.append)
        self.assertTrue(lines.set_text(0, "cannot be written"))
        switched = lines.load(self.second)
        self.assertIsNone(switched,
                          "the switch went ahead and threw the edit away")
        self.assertEqual(self.first, lines.path)
        self.assertEqual("cannot be written", lines.at(0).text)
        self.assertTrue(failures, "the refusal said nothing about the failure")

    def test_clearing_the_queue_with_an_unwritable_edit_changes_nothing(self):
        i18n.set_language("en")
        fake = RefusingEngine()
        values = fake.load_settings()
        values["ui_language"] = "en"
        theme.apply(self.app, True, 100)
        window = MainWindow(fake, values)
        self.addCleanup(destroy, window)
        window.add_paths([self.first, self.second])
        window.show_file(0)
        self.assertTrue(window.lineset.set_text(0, "cannot be written"))
        original = list(window.batch.files)
        answer = QtWidgets.QMessageBox.question
        QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
        self.addCleanup(setattr, QtWidgets.QMessageBox, "question", answer)
        cleared = window.clear_queue()
        self.assertFalse(cleared, "the queue was emptied and the edit went with it")
        self.assertEqual(original, list(window.batch.files))
        self.assertEqual(self.first, window.lineset.path)
        self.assertEqual("cannot be written", window.lineset.at(0).text)
        self.assertEqual(0, window.workspace.queue._selected)

    def test_live_rows_do_not_replace_a_pending_edit(self):
        lines = LineSet(RefusingEngine())
        lines.load(self.first)
        self.assertTrue(lines.set_text(0, "cannot be written"))
        shown = lines.show_live([(0.0, 1.0, "live row")])
        self.assertIsNone(shown, "the live rows replaced an edit that was not written")
        self.assertEqual(self.first, lines.path)
        self.assertEqual("cannot be written", lines.at(0).text)

    def test_a_refused_sync_load_leaves_the_two_paths_agreeing(self):
        i18n.set_language("en")
        fake = RefusingEngine()
        values = fake.load_settings()
        values["ui_language"] = "en"
        theme.apply(self.app, True, 100)
        window = MainWindow(fake, values)
        self.addCleanup(destroy, window)
        window.add_paths([self.first])
        entry = window.batch.files[0]
        entry.srt = self.first
        window.show_file(0)
        self.assertTrue(window.lineset.set_text(0, "cannot be written"))
        window.workspace.lines.strip_text.setText("")
        window._synced(self.second, ())
        # الحرق بيقرا lineset.path والتصدير بيقرا entry.srt: الاتنين لازم
        # يفضلوا على نفس الملف، والرسالة ما تقولش "اتربطت".
        self.assertEqual(self.first, window.lineset.path)
        self.assertEqual(self.first, entry.srt,
                         "the entry moved to the synced file while the editor stayed")
        self.assertNotIn("Synced", window.workspace.lines.strip_text.text())

    def test_the_window_keeps_the_file_whose_edit_could_not_be_saved(self):
        i18n.set_language("en")
        fake = RefusingEngine()
        values = fake.load_settings()
        values["ui_language"] = "en"
        theme.apply(self.app, True, 100)
        window = MainWindow(fake, values)
        self.addCleanup(destroy, window)
        window.add_paths([self.first, self.second])
        window.show_file(0)
        self.assertEqual(self.first, window.lineset.path)
        self.assertTrue(window.lineset.set_text(0, "cannot be written"))
        window.show_file(1)
        self.assertEqual(0, window.batch.index,
                         "the queue moved to a file the editor never opened")
        self.assertEqual(self.first, window.lineset.path)
        # الصف المختار في الطابور نفسه، مش الموديل بس: الطابور كان بيفضل على
        # الملف التاني والمحرر على الأول، وده بيبان للمستخدم على طول.
        self.assertEqual(0, window.workspace.queue._selected,
                         "the queue's selected row moved to a file the editor never opened")


if __name__ == "__main__":
    unittest.main()
