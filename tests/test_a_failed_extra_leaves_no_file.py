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
import shutil
import subprocess
import sys
import threading
import time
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

    def test_both_extras_go_through_one_owner(self):
        with io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("_build_clean_copy(ffmpeg, video, speech, name, job, on_status,", source)
        self.assertIn("_copy_audio_output(speech, name, on_status, extras, output_fallbacks)", source)
        self.assertIn("clean_copy_plan(video)", source)
        self.assertNotIn('name + "_clean.mp4"', source)
        # الاسم النهائي بيتولد بعد نجاح الأمر بس، والاتنين بيمشوا على نفس القاعدة
        self.assertEqual(source.count("claim_output(wanted)"), 2)
        self.assertEqual(source.count("os.replace(temp, path)"), 2)

    def test_the_owner_sets_the_status(self):
        # نص الإصلاح: ملف اختفى من غير رسالة هو نفس العيب اللي البند ده بيقفله
        status = mock.Mock()
        video_clean._output_failed(self.path, [], filestate.NOTE_CLEAN,
                                   "boom", status, "no clean copy")
        status.assert_called_once()
        self.assertIn("no clean copy", status.call_args[0][0])

    def _audio(self):
        speech = os.path.join(self.folder, "speech.wav")
        with io.open(speech, "wb") as handle:
            handle.write(b"x" * 32)
        return speech

    def test_a_cancelled_audio_copy_is_not_a_failed_output(self):
        # Cancelled وارث من Exception، فمن غير فرع لوحده بيتحسب فشل مخرج
        fallbacks, extras, status = [], [], mock.Mock()
        with mock.patch.object(video_clean, "OUT_DIR", self.folder):
            with mock.patch("shutil.copyfile", side_effect=video_clean.Cancelled()):
                with self.assertRaises(video_clean.Cancelled):
                    video_clean._copy_audio_output(self._audio(), "clip", status, extras, fallbacks)
        self.assertEqual(fallbacks, [])
        self.assertEqual(extras, [])
        self.assertEqual([n for n in os.listdir(self.folder) if n.startswith(".part-")], [])

    def test_a_failed_audio_copy_leaves_no_final_name(self):
        fallbacks, extras, status = [], [], mock.Mock()
        with mock.patch.object(video_clean, "OUT_DIR", self.folder):
            with mock.patch("shutil.copyfile", side_effect=OSError("disk")):
                video_clean._copy_audio_output(self._audio(), "clip", status, extras, fallbacks)
        self.assertEqual(fallbacks, [{"step": filestate.NOTE_AUDIO_COPY, "reason": "failed"}])
        self.assertFalse(os.path.exists(os.path.join(self.folder, "clip_audio.wav")))
        self.assertEqual([n for n in os.listdir(self.folder) if n.startswith(".part-")], [])
        status.assert_called_once()

    def test_a_cancelled_clean_copy_is_not_a_failure(self):
        fallbacks, extras, status = [], [], mock.Mock()
        with mock.patch.object(video_clean, "OUT_DIR", self.folder):
            with mock.patch.object(video_clean, "run_cmd", side_effect=video_clean.Cancelled()):
                with self.assertRaises(video_clean.Cancelled):
                    video_clean._build_clean_copy("/usr/bin/ffmpeg", "/in/clip.mp4",
                                                  self._audio(), "clip", mock.Mock(),
                                                  status, extras, fallbacks)
        self.assertEqual(fallbacks, [])
        self.assertEqual(extras, [])

    def test_a_failed_clean_copy_leaves_no_final_name(self):
        fallbacks, extras, status = [], [], mock.Mock()
        with mock.patch.object(video_clean, "OUT_DIR", self.folder):
            with mock.patch.object(video_clean, "run_cmd", side_effect=OSError("ffmpeg")):
                video_clean._build_clean_copy("/usr/bin/ffmpeg", "/in/clip.mp4",
                                              self._audio(), "clip", mock.Mock(),
                                              status, extras, fallbacks)
        self.assertEqual(fallbacks, [{"step": filestate.NOTE_CLEAN, "reason": "failed"}])
        self.assertFalse(os.path.exists(os.path.join(self.folder, "clip_clean.mkv")))
        self.assertFalse(os.path.exists(os.path.join(self.folder, "clip_clean.mp4")))
        self.assertEqual([n for n in os.listdir(self.folder) if n.startswith(".part-")], [])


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


class TheCleanCopyIsStillListed(unittest.TestCase):
    """قايمة مخارج الملف لازم تعرف النسخة النضيفة بأي حاوية، مش mp4 بس."""

    def test_a_webm_clean_copy_is_listed_as_one(self):
        import engine
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for name in ("clip_clean.webm", "clip_clean.mkv", "clip_clean.mp4"):
            path = os.path.join(folder, name)
            with io.open(path, "wb") as handle:
                handle.write(b"x" * 16)
            kinds = [item["kind"] for item in engine.outputs_for("/in/clip.webm", extras=[path])]
            self.assertIn("clean_video", kinds, name)


class TheContainerIsOneTheCommandCanWrite(unittest.TestCase):
    """الحاوية بتتقرر بالأمر نفسه: ffmpeg حقيقي على webm حقيقي، مش على اسم الدالة."""

    def setUp(self):
        self.ffmpeg = video_clean.tool_path("ffmpeg")
        self.ffprobe = video_clean.tool_path("ffprobe")
        if not self.ffmpeg or not self.ffprobe:
            self.skipTest("ffmpeg and ffprobe are needed to prove the container")
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.webm = os.path.join(self.folder, "clip.webm")
        made = subprocess.run(
            [self.ffmpeg, "-y",
             "-f", "lavfi", "-i", "testsrc=size=64x64:rate=10:duration=1",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
             "-c:v", "libvpx-vp9", "-c:a", "libopus", "-shortest", self.webm],
            capture_output=True)
        if made.returncode != 0 or not os.path.exists(self.webm):
            self.skipTest("this ffmpeg cannot make a VP9/Opus webm")
        self.speech = os.path.join(self.folder, "speech.wav")
        subprocess.run([self.ffmpeg, "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=1", self.speech], capture_output=True)

    def test_a_webm_source_still_gets_a_clean_copy(self):
        extras, fallbacks = [], []
        with mock.patch.object(video_clean, "OUT_DIR", self.folder):
            path = video_clean._build_clean_copy(
                self.ffmpeg, self.webm, self.speech, "clip",
                {"cancel": threading.Event()}, mock.Mock(), extras, fallbacks)
        self.assertEqual(fallbacks, [], "the clean copy failed on a webm source")
        self.assertTrue(path and os.path.exists(path))
        self.assertEqual(os.path.splitext(path)[1], ".webm")
        self.assertEqual(extras, [path])
        probe = subprocess.run(
            [self.ffprobe, "-v", "error", "-show_entries", "stream=codec_name",
             "-of", "csv=p=0", path], capture_output=True, text=True)
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertIn("opus", probe.stdout)

    def test_a_container_that_cannot_hold_the_video_goes_to_mkv(self):
        # mov مش بتاخد VP9: ffmpeg بيخرج 234. القرار بيشوف الكوديك مش الاسم،
        # والأمر نفسه بيتشغّل هنا - الجدول لوحده هو اللي ساب العيب الأول يعدي.
        mov = os.path.join(self.folder, "clip.mov")
        shutil.copyfile(self.webm, mov)
        suffix, args = video_clean.clean_copy_plan(mov)
        self.assertEqual(suffix, ".mkv")
        self.assertIn("aac", args)
        extras, fallbacks = [], []
        with mock.patch.object(video_clean, "OUT_DIR", self.folder):
            path = video_clean._build_clean_copy(
                self.ffmpeg, mov, self.speech, "clip",
                {"cancel": threading.Event()}, mock.Mock(), extras, fallbacks)
        self.assertEqual(fallbacks, [], "the mkv branch failed when it was actually run")
        self.assertEqual(os.path.splitext(path)[1], ".mkv")
        probe = subprocess.run(
            [self.ffprobe, "-v", "error", "-show_entries", "stream=codec_name",
             "-of", "csv=p=0", path], capture_output=True, text=True)
        self.assertEqual(probe.returncode, 0, probe.stderr)


class AKillDoesNotHideTheNextCleanCopy(unittest.TestCase):
    """بعد قتل، التشغيل الجاي لازم يعدّي نسخته النضيفة في قايمة المخارج."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def make(self, name, age):
        path = os.path.join(self.folder, name)
        with io.open(path, "wb") as handle:
            handle.write(b"x")
        stamp = time.time() - age
        os.utime(path, (stamp, stamp))
        return path

    def test_a_stale_claim_is_swept_and_a_fresh_one_is_left(self):
        old = self.make(".part-clip_clean.webm", 7200)
        fresh = self.make(".part-other_clean.webm", 60)
        removed = video_clean.sweep_stale_parts(self.folder)
        self.assertEqual(removed, 1)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(fresh), "a run that is going right now lost its claim")

    def test_the_run_sweeps_before_it_claims(self):
        with io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("    sweep_stale_parts()\n", source)

    def test_a_shifted_clean_name_is_still_counted(self):
        import engine
        path = os.path.join(self.folder, "clip_clean_2.webm")
        with io.open(path, "wb") as handle:
            handle.write(b"x" * 16)
        kinds = [item["kind"] for item in engine.outputs_for("/in/clip.webm", extras=[path])]
        self.assertIn("clean_video", kinds)


class TheRowSaysWhichOutputIsMissing(unittest.TestCase):
    """السطر اللي الشخص بيقراه: «ناقص: النسخة النضيفة»، مش حالة من غير سبب."""

    def test_the_reason_names_the_missing_copy(self):
        with io.open(os.path.join(ROOT, "subflow_qt", "window.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn('entry.error = tr("missing_outputs")', source)
        import subflow_qt.strings as strings
        text = strings.tr("missing_outputs") % strings.tr("missing_clean_video")
        self.assertTrue(text.strip())
        self.assertNotEqual(text, "missing_outputs")


if __name__ == "__main__":
    unittest.main()
