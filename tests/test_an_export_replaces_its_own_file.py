# -*- coding: utf-8 -*-
"""An export replaces its own file, and asking for the memory does not create it.

F7: every export took a new name. Exporting the text of a subtitle that the
transcription had already written produced `name.txt` and then `name_2.txt` with
the same content - not an error, but it doubles files and it hides the one the
person should be looking at.

The rule here is content, not a guess about provenance: the export is written to
a temp, and if the file already sitting at that name has the same bytes, the temp
goes and the existing path is returned. If the bytes differ - the subtitles were
edited since - both stay, because an export is not entitled to delete a file with
different content.

F9: the translation-memory database was opened by asking how many entries it has.
The page asks on every open, so a first run with translation never used left a
16 KB `tm.sqlite` in the data folder: not an output, not a setting, just a file
that appeared.
"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import engine  # noqa: E402
import video_clean  # noqa: E402

SRT = """1
00:00:01,000 --> 00:00:02,000
first line

2
00:00:03,000 --> 00:00:04,000
second line
"""

EDITED = """1
00:00:01,000 --> 00:00:02,000
first line, edited

2
00:00:03,000 --> 00:00:04,000
second line
"""


class AnExportKeepsOneFileForOneSource(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.out = os.path.join(self.folder, "output")
        os.makedirs(self.out)
        self.patch = mock.patch.object(video_clean, "OUT_DIR", self.out)
        self.patch.start()
        self.srt = os.path.join(self.folder, "clip.srt")
        with io.open(self.srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.folder, ignore_errors=True)

    def exported(self):
        return sorted(name for name in os.listdir(self.out))

    def test_the_same_export_twice_leaves_one_file(self):
        first, _lines = engine.export_subs(self.srt, "txt")
        second, _lines = engine.export_subs(self.srt, "txt")
        self.assertEqual(first, second, "the same source exports to the same file")
        self.assertEqual(self.exported(), ["clip.txt"],
                         "a second export of the same text does not make clip_2.txt")

    def test_an_edited_subtitle_exports_beside_the_old_one(self):
        first, _lines = engine.export_subs(self.srt, "txt")
        with io.open(first, "rb") as handle:
            before = handle.read()
        with io.open(self.srt, "w", encoding="utf-8") as handle:
            handle.write(EDITED)
        second, _lines = engine.export_subs(self.srt, "txt")
        self.assertNotEqual(first, second, "different content is a different file")
        self.assertEqual(self.exported(), ["clip.txt", "clip_2.txt"])
        with io.open(first, "rb") as handle:
            self.assertEqual(handle.read(), before,
                             "the export that was already there is not overwritten")

    def test_a_failed_export_leaves_the_old_file_and_no_temp(self):
        first, _lines = engine.export_subs(self.srt, "txt")
        with io.open(first, "rb") as handle:
            before = handle.read()

        def half_written_then_failed(target, rows):
            # بيكتب نص الملف وبعدين يقع: ده اللي بيسيب مؤقت على الأرض، مش
            # فشل بيحصل قبل ما الملف يتفتح أصلاً
            with io.open(target, "w", encoding="utf-8") as handle:
                handle.write("half")
            raise OSError("disk full")

        with mock.patch.object(engine._exports, "write_txt", side_effect=half_written_then_failed):
            with self.assertRaises(OSError):
                engine.export_subs(self.srt, "txt")
        with io.open(first, "rb") as handle:
            self.assertEqual(handle.read(), before, "the existing export is untouched")
        self.assertEqual(self.exported(), ["clip.txt"],
                         "the temp the failed write left is removed, not left beside the file")


class AskingForTheMemoryDoesNotCreateIt(unittest.TestCase):

    def setUp(self):
        self.data = tempfile.mkdtemp()
        self.patch = mock.patch.object(video_clean, "APP_DATA", self.data)
        self.patch.start()
        self.handle = list(engine._TM_HANDLE)
        del engine._TM_HANDLE[:]

    def tearDown(self):
        self.patch.stop()
        del engine._TM_HANDLE[:]
        engine._TM_HANDLE.extend(self.handle)
        shutil.rmtree(self.data, ignore_errors=True)

    def test_a_first_run_with_no_translation_leaves_no_database(self):
        self.assertEqual(engine.tm_stats(), {"entries": 0})
        self.assertFalse(os.path.exists(os.path.join(self.data, "tm.sqlite")),
                         "asking how many entries there are does not create the memory")

    def test_once_there_is_a_memory_the_count_is_the_real_one(self):
        engine.tm_memory().put("hello", "أهلاً", "argos")
        self.assertTrue(os.path.exists(os.path.join(self.data, "tm.sqlite")))
        self.assertEqual(engine.tm_stats()["entries"], 1,
                         "a memory that exists is counted, not reported as zero")


if __name__ == "__main__":
    unittest.main()
