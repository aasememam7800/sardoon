# -*- coding: utf-8 -*-
"""A failed extra output leaves no file under the final name, and the state says so.

F1: the clean-audio copy was named `{name}_clean.mp4` whatever the source was, so
a webm input got an mp4 name over webm bytes - and when ffmpeg failed, whatever it
had already written stayed there wearing the name of a finished file.
F6: the failure went into the confidence report and nothing else read it, so the
file's state still said done.

They are one failure seen twice: the artefact survives and the state does not
know. So both go through one owner, `video_clean._output_failed`, and the state
reads the same step codes out of the report through `qc.output_fallbacks_for`.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import filestate  # noqa: E402
import qc  # noqa: E402
import video_clean  # noqa: E402


class TheCleanCopyKeepsTheContainer(unittest.TestCase):

    def test_the_clean_copy_keeps_the_source_container(self):
        self.assertEqual(video_clean.clean_copy_suffix("/out/clip.webm"), ".webm")
        self.assertEqual(video_clean.clean_copy_suffix("/out/clip.mkv"), ".mkv")
        self.assertEqual(video_clean.clean_copy_suffix("/out/clip.MOV"), ".mov")

    def test_a_source_no_container_can_copy_into_falls_back_to_mkv(self):
        # mkv takes any codec by copy; mp4 does not, and that is why the name is
        # not mp4 for everything.
        self.assertEqual(video_clean.clean_copy_suffix("/out/clip.ts"), ".mkv")
        self.assertEqual(video_clean.clean_copy_suffix("/out/clip"), ".mkv")


class AFailedExtraLeavesNothingBehind(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "clip_clean.webm")
        with io.open(self.path, "wb") as handle:
            handle.write(b"half a webm")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_a_failed_extra_removes_the_file_it_wrote(self):
        fallbacks = []
        status = mock.Mock()
        video_clean._output_failed(self.path, fallbacks, filestate.NOTE_CLEAN,
                                   "boom", status, "no clean copy")
        self.assertFalse(os.path.exists(self.path),
                         "the half-written file kept the name of a finished one")

    def test_a_failed_extra_is_in_the_report(self):
        fallbacks = []
        video_clean._output_failed(self.path, fallbacks, filestate.NOTE_CLEAN,
                                   "boom", mock.Mock(), "no clean copy")
        self.assertEqual(fallbacks, [{"step": filestate.NOTE_CLEAN, "reason": "failed"}])

    def test_the_clean_copy_call_site_goes_through_the_owner(self):
        with io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("_output_failed(\n                clean_path", source)
        self.assertIn("clean_copy_suffix(video)", source)
        self.assertNotIn('name + "_clean.mp4"', source)


class TheCleanCopyIsStillListed(unittest.TestCase):
    """قايمة مخارج الملف لازم تعرف النسخة النضيفة بأي حاوية، مش mp4 بس."""

    def test_a_webm_clean_copy_is_listed_as_one(self):
        import shutil
        import engine
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for name in ("clip_clean.webm", "clip_clean.mkv", "clip_clean.mp4"):
            path = os.path.join(folder, name)
            with io.open(path, "wb") as handle:
                handle.write(b"x" * 16)
            kinds = [item["kind"] for item in engine.outputs_for("/in/clip.webm", extras=[path])]
            self.assertIn("clean_video", kinds, name)


class TheStateSaysAnExtraIsMissing(unittest.TestCase):

    def test_a_missing_extra_is_not_plain_done(self):
        self.assertEqual(filestate.state_for([filestate.NOTE_CLEAN]),
                         filestate.DONE_WITHOUT_EXTRAS)
        self.assertEqual(filestate.state_for([filestate.NOTE_AUDIO_COPY]),
                         filestate.DONE_WITHOUT_EXTRAS)

    def test_a_bigger_shortfall_keeps_its_own_state(self):
        self.assertEqual(
            filestate.state_for([filestate.NOTE_BURN, filestate.NOTE_CLEAN]),
            filestate.DONE_WITHOUT_BURN)

    def test_the_downgrade_only_touches_plain_done(self):
        self.assertEqual(filestate.state_with_missing(filestate.DONE, ["clean_video"]),
                         filestate.DONE_WITHOUT_EXTRAS)
        self.assertEqual(filestate.state_with_missing(filestate.FAILED, ["clean_video"]),
                         filestate.FAILED)
        self.assertEqual(filestate.state_with_missing(filestate.DONE, []), filestate.DONE)

    def test_the_new_state_has_a_label(self):
        # الليبل بيتقرا من نفس الدالة اللي الواجهة بتستخدمها، مش من الجدول.
        import subflow_qt.strings as strings
        label = strings.tr("state_without_extras")
        self.assertTrue(label)
        self.assertNotEqual(label, "state_without_extras",
                            "the state would reach the row as a key")


class TheReportIsReadBack(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.srt = os.path.join(self.folder, "clip.srt")
        with io.open(self.srt, "w", encoding="utf-8") as handle:
            handle.write("1\n00:00:00,000 --> 00:00:02,000\nhello\n")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def report(self, data):
        path = os.path.splitext(self.srt)[0] + ".confidence.json"
        with io.open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def test_the_reader_returns_the_failed_steps(self):
        self.report({"output_fallbacks": [{"step": "clean_video", "reason": "failed"}]})
        self.assertEqual(qc.output_fallbacks_for(self.srt), ["clean_video"])

    def test_no_report_is_no_answer_not_an_error(self):
        self.assertEqual(qc.output_fallbacks_for(self.srt), [])
        self.assertEqual(qc.output_fallbacks_for(""), [])

    def test_the_worker_asks_the_report(self):
        with io.open(os.path.join(ROOT, "subflow_qt", "worker.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("engine.output_fallbacks_for(srt)", source)
        self.assertIn("state_with_missing", source)


if __name__ == "__main__":
    unittest.main()
