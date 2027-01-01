# -*- coding: utf-8 -*-
"""الترتيب بيتكتب في الملف، مش على الشاشة بس.

`tidy()` بيستبدل السطور ويبدأ مؤقّت الحفظ، بس بيسيب علامة «فيه تعديل مش محفوظ»
زي ما هي - بيحط `edits` و`last_edit` بإيده بدل ما ينادي `_touch()`. فالحفظ
بيرجع قبل ما يكتب، والملف بيفضل بالنص اللي قبل الترتيب، والتصدير والحرق
بياخدوه. الفحص هنا بيمشي من المسار اللي الشخص بيستخدمه - تحميل، تعديل، حفظ،
ترتيب - وبيقيس الملف نفسه، زي فحص التراجع بالظبط.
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
import subtitles  # noqa: E402
from subflow_qt.state import LineSet  # noqa: E402
from test_qt import FakeEngine, make_srt  # noqa: E402


def _texts(path):
    return [row[2] for row in subtitles.read_subs(path)]


class ATidyReachesTheFileTest(unittest.TestCase):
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
        self.__class__._alive.append(lines)
        return engine, path, lines

    def test_a_tidy_after_a_save_is_written_to_the_file(self):
        """الشخص بيرتّب السطور بعد ما حفظ: الملف لازم يبقى فيه الترتيب."""
        _engine, path, lines = self.make()
        lines.set_text(0, "edited")
        self.assertTrue(lines.flush(), "the edit was not written at all")
        self.assertEqual(_texts(path)[0], "edited")
        before = _texts(path)
        self.assertTrue(lines.tidy(), "the tidy changed nothing, so the case proves nothing")
        # الشاشة بقت النص المرتّب، والملف لسه اللي قبل الترتيب - وده العيب
        self.assertNotEqual(_texts(path)[0], str(lines.lines[0].text).strip(),
                            "the screen and the file already agree, so the case cannot see the defect")
        self.assertTrue(
            lines.has_unsaved(),
            "after a tidy the screen shows the tidied rows and the file still holds the "
            "rows from before it, and the line set says there is nothing to save, so the "
            "autosave skips it and the export and the burn read the old rows")
        lines.flush()
        self.assertEqual(
            _texts(path)[0], str(lines.lines[0].text).strip(),
            "the tidied text never reached the file: the export and the burn take what "
            "is on disk, so the person burns the rows they tidied away")

    def test_a_tidy_with_nothing_to_change_does_not_claim_a_write(self):
        """ترتيب مالوش نتيجة مش تعديل: مايقولش إن فيه حاجة محفوظة."""
        engine, path, lines = self.make()
        engine.tidy_rows = lambda rows, _family=None: [list(row) for row in rows]
        self.assertEqual(lines.tidy(), 0)
        self.assertFalse(lines.has_unsaved(),
                         "a tidy that changed nothing marked the file dirty")


if __name__ == "__main__":
    unittest.main()
