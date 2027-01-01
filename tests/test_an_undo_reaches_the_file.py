# -*- coding: utf-8 -*-
"""التراجع بيتكتب في الملف، مش على الشاشة بس.

التراجع والإنقاذ المتكرر بيعدّلوا النص وبيسيبوا علامة «فيه تعديل مش محفوظ» زي
ما هي، فالحفظ التلقائي بيعدّي من غير ما يكتب، والتصدير والحرق بياخدوا الملف
اللي على القرص: النص اللي كان قبل التراجع. الفحص هنا بيمشي من المسار اللي
الشخص بيستخدمه - تحميل ملف، تعديل، حفظ، تراجع - وبيقيس الملف نفسه.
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
from qt_teardown import destroy  # noqa: E402

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
import subtitles  # noqa: E402
from subflow_qt.state import LineSet  # noqa: E402
from test_qt import FakeEngine, make_srt  # noqa: E402


def _texts(path):
    return [row[2] for row in subtitles.read_subs(path)]


class AnUndoReachesTheFileTest(unittest.TestCase):
    _alive = []
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()
        i18n.set_language("en")

    def make(self):
        engine = FakeEngine()
        path = make_srt(tempfile.mkdtemp(), "clip.srt", lines=2)
        lines = LineSet(engine, path)
        lines.load(path)
        self.__class__._alive.append(lines)  # keep the QObject alive to the end
        return engine, path, lines

    def test_an_undo_after_a_save_is_written_to_the_file(self):
        """الشخص بيكتب، الحفظ يمشي، بعدين يتراجع: الملف لازم يبقى فيه التراجع."""
        _engine, path, lines = self.make()
        before = _texts(path)
        lines.set_text(0, "edited")
        self.assertTrue(lines.flush(), "the edit was not written at all")
        self.assertEqual(_texts(path)[0], "edited")
        self.assertTrue(lines.undo(), "there was nothing to undo")
        # الشاشة بقت النص القديم، والملف لسه الجديد - وده العيب
        self.assertTrue(
            lines.has_unsaved(),
            "after an undo the file still holds the edited text, and the line set "
            "says there is nothing to save, so the autosave skips it and the "
            "export and the burn read the edited text while the screen shows the undo")
        lines.flush()
        self.assertEqual(
            _texts(path), before,
            "the undone text never reached the file: the export and the burn take "
            "what is on disk, so the person gets the text they undid")

    def test_a_redo_after_a_save_is_written_to_the_file(self):
        """نفس الشيء في الاتجاه التاني: تراجع، حفظ، إعادة."""
        _engine, path, lines = self.make()
        lines.set_text(0, "edited")
        lines.flush()
        lines.undo()
        lines.flush()
        self.assertEqual(_texts(path)[0], "line 1")
        self.assertTrue(lines.redo(), "there was nothing to redo")
        self.assertTrue(
            lines.has_unsaved(),
            "after a redo the file still holds the pre-redo text and nothing says "
            "it needs saving")
        lines.flush()
        self.assertEqual(
            _texts(path)[0], "edited",
            "the redone text never reached the file")


if __name__ == "__main__":
    unittest.main()
