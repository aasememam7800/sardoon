# -*- coding: utf-8 -*-
"""«مش معروف» في «قبل البدء» بتقول ليه، مش بس إنها مش عارفة.

العيب: عمود المدة بيحط كلمة واحدة لما المدة صفر، فاللي بيقرا الصف ما بيفرقش
بين ملف المحرك ما قدرش يقراه وملف لسه ما اتقاسش - وواحد منهم يستنى والتاني
يستبعد الملف. والوقت المتوقع نفس الحكاية: مبني على الطول والنسبة، والكلمة
الواحدة ما بتقولش أي واحد ناقص.
"""
import unittest

from test_qt import HAVE_QT, WorkspaceFixture

if HAVE_QT:
    from PySide6 import QtWidgets


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ThePreflightSaysWhyItDoesNotKnow(WorkspaceFixture, unittest.TestCase):
    def _row(self, error=""):
        _engine, window = self.make(lang="en")
        folder, paths = self.files("clip.mp4")
        window.add_paths(paths)
        entry = window.batch.files[0]
        from subflow_qt.preflight import PreflightDialog
        dialog = PreflightDialog(window.batch, window)
        self.addCleanup(dialog.deleteLater)
        # الحالة اللي الصف بيتكلم عنها: مفيش طول ومفيش وقت متوقع
        entry.duration = 0.0
        entry.expected = 0.0
        entry.error = error
        dialog.refresh()
        self.app.processEvents()
        return dialog, entry

    def test_a_length_nobody_read_yet_says_that(self):
        dialog, _entry = self._row()
        cell = dialog.table.item(0, 1)
        self.assertEqual("Unknown", cell.text(),
                         "the cell no longer carries the app's word for an unknown length")
        said = cell.toolTip()
        self.assertIn("has not been read", said,
                      "the row says the length is unknown and not why: %r" % (said,))

    def test_a_file_the_engine_could_not_read_names_its_own_reason(self):
        dialog, _entry = self._row(error="ffprobe could not open the file")
        cell = dialog.table.item(0, 1)
        said = cell.toolTip()
        self.assertIn("ffprobe could not open the file", said,
                      "the row hides the reason the engine recorded: %r" % (said,))

    def test_the_expected_time_says_which_measurement_it_is_missing(self):
        dialog, _entry = self._row()
        cell = dialog.table.item(0, 3)
        self.assertEqual("Unknown", cell.text())
        said = cell.toolTip()
        self.assertIn("file length", said,
                      "the expected time says nothing about what it is waiting for: %r"
                      % (said,))

    def test_a_known_length_says_nothing_about_not_knowing(self):
        dialog, entry = self._row()
        entry.duration = 42.0
        entry.expected = 30.0
        dialog.refresh()
        self.app.processEvents()
        self.assertEqual("", dialog.table.item(0, 1).toolTip(),
                         "a measured length still carries a reason it is unknown")
        self.assertEqual("", dialog.table.item(0, 3).toolTip(),
                         "a measured expected time still carries a reason it is unknown")


if __name__ == "__main__":
    unittest.main()
