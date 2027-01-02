# -*- coding: utf-8 -*-
"""المراجعة التانية على المسار اللي البرنامج بيشغّله، بكاشف مزيّف.

الحالات الست في `test_the_second_look_when_the_detector_found_nothing.py` بتحرس
الدالة نفسها. لو النداء اتشال من `video_clean` خالص، الستة يفضلوا خضر - يعني
مفيش حاجة بتقول إن الملف اللي مالوش كلام بقى بيتفرّغ. الحالتين دول بيقيسوا
`engine.process_one` نفسه: نفس المدخل اللي الشخص بيديه، ونفس المخرج اللي
بيقراه، وكاشف مزيّف مكان الموديل.

المدخل صوت مولّد، مش تسجيل: نغمة 440 هرتز 3 ثواني (فيها طاقة، ومفيهاش كلام)،
وصمت رقمي. الكاشف المزيّف بيرجّع ولا سطر في أول نداء، وسطر في تاني نداء - وده
الشكل اللي الملف الحقيقي عمله: صفر سطر بفلتر الصوت شغال، و12 سطر بفلتر مقفول.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import video_clean as vc  # noqa: E402
import engine  # noqa: E402
import filestate  # noqa: E402
import i18n  # noqa: E402
from subflow_qt.worker import TranscribeWorker, set_renderer  # noqa: E402

SECOND_PASS = ("The first pass found no speech in a file that has audio, so it was "
               "transcribed again without the voice filter; this transcript is a "
               "second pass and is marked uncertain")


class Segment(object):
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text
        self.words = []
        self.no_speech_prob = 0.05
        self.avg_logprob = -0.1


class Info(object):
    def __init__(self, duration):
        self.language = "ar"
        self.language_probability = 0.9
        self.duration = duration
        self.duration_after_vad = duration


class StubDetector(object):
    """كاشف بيرجّع اللي الحالة بتحدده، وبيسجّل كل نداء اتصرف عليه."""

    def __init__(self, found_on_second_look):
        self.found = list(found_on_second_look)
        self.calls = []

    def transcribe(self, track, **kwargs):
        self.calls.append(dict(kwargs))
        if len(self.calls) == 1:
            return iter([]), Info(3.0)
        return iter(self.found), Info(3.0)


class TheSecondLookAtThePathTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = vc.tool_path("ffmpeg")
        if not cls.ffmpeg:
            raise RuntimeError("this case runs the real pipeline, so it needs FFmpeg")

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="subflow-second-look-")
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.out = root / "out"
        self.log = root / "run.log"
        paths = mock.patch.multiple(vc, APP_DATA=str(root), OUT_DIR=str(self.out),
                                    WORK_DIR=str(root / "work"), RUN_LOG=str(self.log))
        paths.start()
        self.addCleanup(paths.stop)
        previous = i18n.language()
        i18n.set_language("en")
        self.addCleanup(i18n.set_language, previous)
        self.root = root

    def make(self, name, *args):
        path = self.root / name
        subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        *map(str, args), str(path)], check=True)
        return path

    def settings(self):
        return {"quality": "small", "device": "cpu", "language": "auto",
                "word_times": False, "denoise": False, "demucs": False,
                "auto_flow": False, "auto_translate_to": "off"}

    def run_one(self, media, detector):
        statuses = []
        with mock.patch.object(vc, "_transcription_model", return_value=detector):
            srt, txt, extras, count = engine.process_one(
                str(media), self.settings(), engine.new_job(),
                lambda status: statuses.append(vc.render(status)),
                lambda *args: None)
        return srt, txt, extras, count, [s for s in statuses if s]

    def test_a_track_with_energy_that_found_nothing_is_looked_at_again_and_says_so(self):
        media = self.make("tone.wav", "-f", "lavfi", "-i",
                          "sine=frequency=440:sample_rate=16000:duration=3",
                          "-acodec", "pcm_s16le")
        detector = StubDetector([Segment(0.0, 2.5, "sentence from the second look")])
        srt, txt, extras, count, said = self.run_one(media, detector)
        self.assertEqual(2, len(detector.calls),
                         "the path called the detector %d time(s), not twice: %r"
                         % (len(detector.calls), detector.calls))
        self.assertFalse(detector.calls[1].get("vad_filter", True),
                         "the second look ran with the voice filter on")
        self.assertTrue(any(SECOND_PASS in line for line in said),
                        "the person was not told the transcript is a second pass: %r"
                        % (said,))
        self.assertGreater(count, 0, "the second look found speech and nothing was kept")
        self.assertIn("sentence from the second look",
                      Path(srt).read_text(encoding="utf-8"),
                      "the saved subtitle is not the second look's text")

    def test_a_silent_track_is_not_looked_at_again(self):
        media = self.make("silence.wav", "-f", "lavfi", "-i",
                          "anullsrc=r=16000:cl=mono", "-t", "3",
                          "-acodec", "pcm_s16le")
        detector = StubDetector([Segment(0.0, 2.5, "invented on silence")])
        srt, txt, extras, count, said = self.run_one(media, detector)
        self.assertEqual(1, len(detector.calls),
                         "silence got a second look: %r" % (detector.calls,))
        self.assertTrue(all(call.get("vad_filter") for call in detector.calls),
                        "a call ran with the voice filter off on silence: %r"
                        % (detector.calls,))
        self.assertFalse(any(SECOND_PASS in line for line in said), said)


class TheRowAfterTheRunTest(unittest.TestCase):
    """الحالة اللي الشخص بيشوفها بعد ما التشغيل يخلص، مش السطر اللي بيعدّي.

    السطر بيتكتب في الحالة الجارية وبيتبدل بـ«بيحفظ الملفات» قبل ما الشخص
    يقرا حاجة، والملف بيطلع باسم عادي وتقرير الثقة بيقول `ok`. المكان الوحيد
    اللي بيفضل هو حالة الصف، والحالة دي بتقيس إن العلم اللي في تقرير الثقة
    بيوصل لها - من غير الحالة دي شيل السطر من الـworker بيسيب كل حاجة خضرا.
    """

    def test_the_row_says_the_transcript_came_from_a_second_pass(self):
        folder = tempfile.TemporaryDirectory(prefix="subflow-second-pass-row-")
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        out = root / "out"
        out.mkdir()
        video = root / "tone.mp4"
        video.write_bytes(b"video")
        srt = out / "tone.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:02,500\nsentence\n",
                       encoding="utf-8")
        (out / "tone.confidence.json").write_text(json.dumps({
            "completeness": {"verdict": "ok", "second_pass": True},
            "needs_review": 0, "total": 1}), encoding="utf-8")
        settings = {"quality": "small", "device": "cpu", "language": "auto",
                    "word_times": False, "denoise": False, "demucs": False,
                    "auto_flow": False, "auto_translate_to": "off"}
        set_renderer(engine.render)
        self.addCleanup(set_renderer, None)
        worker = TranscribeWorker(engine, [str(video)], settings)
        done = []
        worker.file_done.connect(lambda *args: done.append(args))
        with mock.patch.object(engine, "process_one",
                               return_value=(str(srt), str(out / "tone.txt"), [], 1)), \
                mock.patch.object(engine, "begin_batch",
                                  return_value=mock.MagicMock()), \
                mock.patch.object(engine, "output_fallbacks_for", return_value=[]):
            worker.run()
        self.assertEqual(1, len(done), done)
        info = done[0][4]
        self.assertEqual(filestate.DONE_SECOND_PASS, info["state"],
                         "the row says %r, so a second-pass transcript looks clean"
                         % (info.get("state"),))
        self.assertTrue(filestate.is_review(info["state"]))


if __name__ == "__main__":
    unittest.main()
