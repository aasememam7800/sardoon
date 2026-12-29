# -*- coding: utf-8 -*-
"""ملف جلسة تالف بيفتح البرنامج بطابور فاضي، مش بيمنعه يفتح.

`load` كان بيتأكد من الشكل الخارجي بس: قاموس، فيه `files` ليستة. الصفوف نفسها
كانت بتتقرا على إنها قواميس من غير ما حد يسأل، فصف واحد مش قاموس - أو `live`
مش ليستة - كان بيرمي في وش البرنامج وقت الفتح، والمستخدم مش شايف نافذة خالص.

والنسخة: الملف التالف بيفضل مكانه، وبيتحفظ منه نسخة جنبه قبل ما أي حفظ جديد
يكتب فوقه. الفتح الفاضي مش معناه إن اللي كان في الملف اتشال.
"""
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

from subflow_qt import session_store  # noqa: E402

REASONS = ("unreadable", "version")


class ACorruptSessionDoesNotStopTheAppTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="session-corrupt-")
        self.path = os.path.join(self.folder, "session.json")
        self.video = os.path.join(self.folder, "a.mp4")
        with io.open(self.video, "w", encoding="utf-8") as handle:
            handle.write("x")

    def write(self, text):
        with io.open(self.path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return self.path

    def row(self, **fields):
        row = {"path": self.video}
        row.update(fields)
        return {"version": session_store.VERSION, "files": [row]}

    def shapes(self):
        """الملفات اللي كانت بتوقف البرنامج، واللي كانت بتدخل لـrestore مش سليمة."""
        return {
            "not json at all": "{not json",
            "not an object": "[1, 2, 3]",
            "a version that is not a number": '{"version": "one", "files": []}',
            "a row that is not an object": json.dumps(
                {"version": session_store.VERSION, "files": ["oops"]}),
            "a row that is null": json.dumps(
                {"version": session_store.VERSION, "files": [None]}),
            "live that is not a list": json.dumps(self.row(live=5)),
            "live entries that are not cues": json.dumps(self.row(live=[1, 2])),
            "a cue of one value": json.dumps(self.row(live=[[1.0]])),
            "a cue of two values": json.dumps(self.row(live=[[0.0, 1.0]])),
            "rows that are not a number": json.dumps(self.row(rows="many")),
            "an index that is not a number": json.dumps(
                {"version": session_store.VERSION, "files": [], "index": "first"}),
            "a version from another release": '{"version": 99, "files": []}',
        }

    def test_every_malformed_session_opens_empty_without_raising(self):
        for name, text in self.shapes().items():
            with self.subTest(shape=name):
                self.write(text)
                data, why, copy = session_store.load(self.path)
                self.assertIsNone(data, "%s was handed on as if it were a session" % name)
                self.assertIn(why, REASONS, "%s came back with %r" % (name, why))
                entries, index, missing = session_store.restore(data)
                self.assertEqual([], entries, "%s restored something" % name)
                self.assertEqual(0, index, "%s restored an index" % name)

    def test_the_corrupt_file_is_kept_and_copied_next_to_itself(self):
        for name, text in self.shapes().items():
            with self.subTest(shape=name):
                self.write(text)
                _data, _why, kept = session_store.load(self.path)
                with io.open(self.path, encoding="utf-8") as handle:
                    self.assertEqual(text, handle.read(),
                                     "%s was rewritten by the load" % name)
                copy = self.path + session_store.CORRUPT_SUFFIX
                self.assertEqual(copy, kept,
                                 "%s came back without the copy it made" % name)
                self.assertTrue(os.path.exists(copy),
                                "%s left nothing to look at after the empty open" % name)
                with io.open(copy, encoding="utf-8") as handle:
                    self.assertEqual(text, handle.read(),
                                     "the copy of %s is not what was on disk" % name)

    def test_a_row_whose_path_is_not_a_string_is_read_the_way_restore_reads_it(self):
        """الحارس ما يبقاش أشد من القارئ: مسار رقمي كان بيتقال عليه ناقص، ما بقاش تلف."""
        self.write(json.dumps({"version": session_store.VERSION, "files": [
            {"path": self.video, "state": "waiting"},
            {"path": 5, "state": "waiting"}]}))
        data, why, copy = session_store.load(self.path)
        self.assertEqual("", why, "a numeric path made the whole session unsound")
        self.assertIsNotNone(data)
        entries, _index, missing = session_store.restore(data)
        self.assertEqual([self.video], [row["path"] for row in entries],
                         "the good row did not come back")
        self.assertEqual(1, missing, "the row with a numeric path was not reported missing")
        self.assertFalse(os.path.exists(self.path + session_store.CORRUPT_SUFFIX),
                         "a session that loaded was copied aside as corrupt")

    def test_the_copy_replaces_an_earlier_copy(self):
        """نسخة واحدة جنبه: التلف التاني بيكتب فوق الأولى، مش بيلمّ نسخ."""
        self.write("{first")
        session_store.load(self.path)
        self.write("{second")
        session_store.load(self.path)
        with io.open(self.path + session_store.CORRUPT_SUFFIX, encoding="utf-8") as handle:
            self.assertEqual("{second", handle.read(),
                             "the copy kept is not the file that was there last")

    def test_a_copy_that_cannot_be_written_is_not_an_error(self):
        """نسخة ما اتحفظتش: الفتح بيكمل، واللي بيقول للمستخدم يبقى عارف إنها ما اتحفظتش."""
        os.makedirs(self.path + session_store.CORRUPT_SUFFIX)
        self.write("{not json")
        data, why, copy = session_store.load(self.path)
        self.assertIsNone(data)
        self.assertEqual("unreadable", why)
        self.assertEqual("", copy, "a copy that was not made came back as a path")
        self.assertTrue(os.path.isdir(self.path + session_store.CORRUPT_SUFFIX),
                        "the thing in the copy's place is not the one the test put there")

    def test_a_version_from_another_release_is_its_own_reason(self):
        """ملف نسخة تانية مش تلف: السبب مختلف، والنسخة بتتحفظ برضه."""
        self.write('{"version": 99, "files": []}')
        data, why, copy = session_store.load(self.path)
        self.assertIsNone(data)
        self.assertEqual("version", why, "a newer session was reported as unreadable")
        self.assertEqual(self.path + session_store.CORRUPT_SUFFIX, copy)

    def test_a_missing_session_is_not_a_corrupt_one(self):
        data, why, copy = session_store.load(os.path.join(self.folder, "nothing.json"))
        self.assertIsNone(data)
        self.assertEqual("missing", why)
        self.assertEqual("", copy)
        self.assertFalse(os.path.exists(self.path + session_store.CORRUPT_SUFFIX),
                         "a missing file was reported as corrupt")

    def test_a_good_session_still_comes_back(self):
        self.write(json.dumps(self.row(state="waiting", live=[[0.0, 1.0, "hello"]],
                                      rows=1)))
        data, why, copy = session_store.load(self.path)
        self.assertEqual("", why)
        self.assertIsNotNone(data)
        entries, index, missing = session_store.restore(data)
        self.assertEqual(1, len(entries))
        self.assertEqual(self.video, entries[0]["path"])
        self.assertEqual([(0.0, 1.0, "hello")], entries[0]["live"])
        self.assertEqual(0, missing)
        self.assertFalse(os.path.exists(self.path + session_store.CORRUPT_SUFFIX),
                         "a session that loaded was copied aside as corrupt")


if __name__ == "__main__":
    unittest.main()
