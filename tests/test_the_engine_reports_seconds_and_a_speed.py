# -*- coding: utf-8 -*-
"""التفريغ بيقول الوقت الفاضل بالثواني، ومعه السرعة اللي قاسها.

المكان اللي بيقيس هو `report` جوّه `process_one`، واللي كان بيبعت
`human_seconds(left)` - رسالة مؤجلة بتتصاغ بعدين. اللي بيستقبلها بيعمل عليها
`float`، فبيرميها ويحط صفر. فالسطر اللي بيقول «فاضل كذا» ما اتعبّاش ولا مرة
حتى على المسار اللي بيقيس.

المقياس هنا هو النداء نفسه: محرك تفريغ مزيّف بيرجّع مقطعين، والـ`process_one`
الحقيقي هو اللي بيشتغل.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402


TEXT = "one two three four five six"


class FakeSegment:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text
        self.words = []
        self.avg_logprob = -0.2
        self.no_speech_prob = 0.1
        self.compression_ratio = 1.1
        self.language = "en"


class TwoSegments:
    """موديل بيرجّع مقطعين: التاني هو اللي بيطلع معاه وقت فاضل وسرعة."""

    def __init__(self, *args, **kwargs):
        pass

    def transcribe(self, path, **kwargs):
        info = types.SimpleNamespace(duration=3.0, language="en", language_probability=0.9,
                                     duration_after_vad=3.0)
        return [FakeSegment(0.0, 1.0, TEXT), FakeSegment(1.0, 2.0, TEXT)], info


class TheEngineReportsNumbers(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="etaasr-")
        self.old = (video_clean.APP_DATA, video_clean.WORK_DIR, video_clean.OUT_DIR)
        video_clean.APP_DATA = self.home
        video_clean.WORK_DIR = os.path.join(self.home, "work")
        video_clean.OUT_DIR = os.path.join(self.home, "output")
        os.makedirs(video_clean.WORK_DIR, exist_ok=True)
        os.makedirs(video_clean.OUT_DIR, exist_ok=True)
        self.addCleanup(lambda: (setattr(video_clean, "APP_DATA", self.old[0]),
                                 setattr(video_clean, "WORK_DIR", self.old[1]),
                                 setattr(video_clean, "OUT_DIR", self.old[2])))
        self.addCleanup(shutil.rmtree, self.home, True)
        import i18n
        i18n.load()
        # اللغة بتتغيّر للعملية كلها: اللي بعد الملف ده بيشوف اللي سايبينه
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("en")
        self.job = {"cancel": threading.Event(), "proc": None}
        ffmpeg = video_clean.tool_path("ffmpeg")
        if not ffmpeg:
            self.skipTest("needs ffmpeg to make the input file")
        self.video = os.path.join(self.home, "clip.mp4")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error",
                        "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15:duration=3",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", self.video], check=True, timeout=120)
        self.settings = {"quality": "small", "device": "cpu", "language": "en",
                         "clean_video": False, "audio_only": False, "demucs": False,
                         "denoise": False, "word_times": True, "skip_silence": False,
                         "model_by_language": False}
        fake = types.SimpleNamespace(WhisperModel=TwoSegments)
        real = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake
        self.addCleanup(lambda: sys.modules.__setitem__("faster_whisper", real)
                        if real is not None else sys.modules.pop("faster_whisper", None))

    def test_the_transcription_reports_seconds_and_a_speed(self):
        seen = []
        video_clean.process_one(self.video, dict(self.settings), self.job,
                                lambda text: None,
                                lambda *args: seen.append(args))
        rows = [args for args in seen if len(args) >= 5 and args[0] >= 14]
        self.assertTrue(rows, "the transcription loop reported nothing: %r" % (seen,))
        _percent, eta, _note, _busy, speed = rows[0]
        self.assertIsInstance(eta, int,
                              "the remaining time is not a number of seconds: %r" % (eta,))
        self.assertIsInstance(speed, float,
                              "the speed is not a number: %r" % (speed,))
        self.assertGreater(speed, 0.0)


if __name__ == "__main__":
    unittest.main()
