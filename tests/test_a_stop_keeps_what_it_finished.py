# -*- coding: utf-8 -*-
"""A stop keeps what the run finished, and the next run does not redo it.

The queue's claim, in its own words: "stopping extraction keeps what is done,
and starting again does not redo finished files". The resume marker is tested
for a crash; this is the same question asked on the real path a person takes -
`process_one` with the job's cancel set in the middle of the transcription, then
`process_one` again on the same file.

What is proven: the run that is stopped leaves the finished lines in the marker,
the second run says out loud that it is resuming and where, and it is handed a
sliced clip rather than the whole file - so the part that was already
transcribed is not decoded again.

The transcriber is a stand-in, as in the other pipeline tests: a shard must not
download a model. The audio is real, cut from the recording the Windows e2e job
already uses.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import resume_marker  # noqa: E402
import video_clean as vc  # noqa: E402

SPEECH = ROOT / "e2e" / "arabic-sample.mp3"
CLIP_SECONDS = 6


def _run(command):
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, timeout=120)
    if done.returncode != 0:
        raise AssertionError("command failed: %s\n%s" % (" ".join(command), done.stdout[-2000:]))
    return done.stdout


class _Segment(object):
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text
        self.words = []
        self.language = "ar"
        self.no_speech_prob = 0.20
        self.avg_logprob = -0.40
        self.compression_ratio = 1.20


class AStopKeepsWhatItFinished(unittest.TestCase):
    def setUp(self):
        if not vc.tool_path("ffmpeg"):
            self.skipTest("needs ffmpeg")
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        (self.home / "work").mkdir()
        (self.home / "output").mkdir()
        self.log = []
        self.handed = []
        patcher = mock.patch.multiple(
            vc, APP_DATA=str(self.home), WORK_DIR=str(self.home / "work"),
            OUT_DIR=str(self.home / "output"), RUN_LOG=str(self.home / "run.log"),
            log=self.log.append)
        patcher.start()
        self.addCleanup(patcher.stop)
        whisper = types.ModuleType("faster_whisper")
        whisper.WhisperModel = self._model
        modules = mock.patch.dict(sys.modules, {"faster_whisper": whisper})
        modules.start()
        self.addCleanup(modules.stop)
        self.settings = dict(quality="small", device="cpu", language="ar",
                             demucs=False, timing="fast", word_times=True,
                             clean_video=False, audio_only=False, denoise=False,
                             skip_silence=False, model_by_language=False)
        self.source = self._clip()
        self.cancel_after = None
        self.job = {"cancel": threading.Event(), "proc": None}

    # ---------------------------------------------------------- the stand-in
    def _model(self, name, **kwargs):
        return types.SimpleNamespace(transcribe=self._transcribe)

    def _transcribe(self, path, **kwargs):
        self.handed.append(str(path))
        info = types.SimpleNamespace(duration=CLIP_SECONDS, duration_after_vad=CLIP_SECONDS,
                                     language="ar", language_probability=0.90)

        def stream():
            rows = [_Segment(0.0, 2.0, "first line"),
                    _Segment(2.0, 4.0, "second line"),
                    _Segment(4.0, 6.0, "third line")]
            for index, row in enumerate(rows):
                if self.cancel_after is not None and index >= self.cancel_after:
                    # A stop in the middle of the transcription: the job is
                    # cancelled, and the stream the model was feeding ends here.
                    self.job["cancel"].set()
                    raise vc.Cancelled()
                yield row
            return

        return stream(), info

    def _clip(self):
        target = self.home / "talk.wav"
        _run([vc.tool_path("ffmpeg"), "-y", "-loglevel", "error", "-t", str(CLIP_SECONDS),
              "-i", str(SPEECH), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(target)])
        return target

    def _run_once(self):
        return vc.process_one(str(self.source), self.settings, self.job,
                              lambda text: None, lambda *args, **kwargs: None)

    # ------------------------------------------------------------- the claims
    def test_the_stopped_run_leaves_the_finished_lines_in_the_marker(self):
        self.cancel_after = 2
        with self.assertRaises(vc.Cancelled):
            self._run_once()

        marker = resume_marker.read(str(self.home / "work"), str(self.source))
        rows = [str(row[2]) for row in resume_marker.rows(marker)]
        self.assertEqual(["first line", "second line"], rows,
                         "a stopped run did not keep the lines it had already transcribed")

    def test_the_next_run_resumes_instead_of_decoding_the_finished_part_again(self):
        self.cancel_after = 2
        with self.assertRaises(vc.Cancelled):
            self._run_once()
        first_decode = self.handed[-1]

        # The restart: a fresh job, nothing cancelled.
        self.cancel_after = None
        self.job = {"cancel": threading.Event(), "proc": None}
        self.log[:] = []
        srt, txt, extras, rows = self._run_once()

        resume_lines = [line for line in self.log if "Resuming the transcription at" in line]
        self.assertTrue(resume_lines, "the restart did not say it was resuming: %r" % self.log[-10:])
        self.assertIn("2 line(s) are already done", resume_lines[0],
                      "the restart did not know how much was already done: %r" % resume_lines[0])

        second_decode = self.handed[-1]
        self.assertNotEqual(first_decode, second_decode,
                            "the restart decoded the same file again instead of a slice")
        self.assertNotEqual(str(self.source), second_decode,
                            "the restart was handed the whole file, so the finished part was decoded again")
        # The slice lives in its own folder and is removed when the stream ends,
        # so the claim is about what was decoded, not where the slice was kept.
        self.assertFalse(os.path.exists(second_decode),
                         "the slice folder was left behind: %s" % second_decode)

        self.assertTrue(srt and os.path.exists(srt), "the resumed run wrote no subtitle file")
        self.assertGreaterEqual(rows, 1)


if __name__ == "__main__":
    unittest.main()
