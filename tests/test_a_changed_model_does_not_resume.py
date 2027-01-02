# -*- coding: utf-8 -*-
"""تغيير الموديل بيلغي نقطة الاستكمال، زي ما بيلغي كاش التفريغ.

علامة الاستكمال بتتحفظ بمفتاح من إعدادات معيّنة، والكاش بيتحفظ بمفتاح تاني فيه
`quality` (video_clean.py:2401). لما العلامة تقرا `model` والمنتج يحفظ اختيار
الموديل تحت `quality`، تغيير الموديل ما بيغيّرش هوية العلامة: الرن الجديد
بيكمّل من ذيل تفريغ موديل تاني ويسلّمه كأنه تفريغه - من غير أي إشارة.

الحالتان: تغيير الموديل بيرجع يفكّ ترميز الملف كله (مش شريحة)، والموديل نفسه
لسه بيكمّل من الذيل - التصليح ما بيلغيش الاستكمال، بيسأله السؤال الصح.
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402
import resume_marker  # noqa: E402


class Word(object):
    def __init__(self, start, end, word):
        self.start, self.end, self.word = start, end, word


class Segment(object):
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text
        self.words = [Word(start, end, word) for word in text.split()]
        self.avg_logprob = -0.2
        self.no_speech_prob = 0.1
        self.compression_ratio = 1.1
        self.language = "en"


class Detector(object):
    """كاشف باسم الموديل اللي اتبنى بيه، عشان الحالة تعرف نص مين اللي طلع."""

    def __init__(self, model, calls):
        self.model = model
        self.calls = calls

    def transcribe(self, path, **kwargs):
        self.calls.append({"model": self.model, "path": os.path.basename(path),
                           "vad": kwargs.get("vad_filter")})
        line = "%s heard this line" % self.model
        info = types.SimpleNamespace(duration=3.0, language="en",
                                     language_probability=0.9, duration_after_vad=1.5)

        def decode():
            with io.open(path, "rb") as handle:
                handle.read(1)
            yield Segment(0.0, 1.0, line)

        return decode(), info


class AChangedModelDoesNotResume(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="changed-model-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.old = (video_clean.APP_DATA, video_clean.WORK_DIR, video_clean.OUT_DIR)
        video_clean.APP_DATA = self.home
        video_clean.WORK_DIR = os.path.join(self.home, "work")
        video_clean.OUT_DIR = os.path.join(self.home, "output")
        os.makedirs(video_clean.WORK_DIR, exist_ok=True)
        os.makedirs(video_clean.OUT_DIR, exist_ok=True)
        self.addCleanup(self._restore)
        import i18n
        i18n.load()
        i18n.set_language("en")
        memory = mock.patch.object(video_clean.qc, "available_memory_mb",
                                   return_value=64000)
        memory.start()
        self.addCleanup(memory.stop)
        self.job = {"cancel": threading.Event(), "proc": None}
        self.ffmpeg = video_clean.tool_path("ffmpeg")
        if not self.ffmpeg:
            self.skipTest("needs FFmpeg to make the input file")
        self.calls = []
        calls = self.calls

        class FakeWhisper(object):
            def __init__(self, path, *args, **kwargs):
                name = os.path.basename(str(path)) or "small"
                self.model = name

            def transcribe(self, path, **kwargs):
                return Detector(self.model, calls).transcribe(path, **kwargs)

        fake = types.SimpleNamespace(WhisperModel=FakeWhisper)
        real = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake
        self.addCleanup(lambda: sys.modules.__setitem__("faster_whisper", real)
                        if real is not None else sys.modules.pop("faster_whisper", None))
        self.settings = {"quality": "small", "device": "cpu", "language": "en",
                         "clean_video": False, "audio_only": False, "demucs": False,
                         "denoise": False, "word_times": True, "skip_silence": False,
                         "model_by_language": False}
        self.video = os.path.join(self.home, "clip.mp4")
        subprocess.run([self.ffmpeg, "-y", "-loglevel", "error",
                        "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15:duration=3",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", self.video], check=True, timeout=120)

    def _restore(self):
        video_clean.APP_DATA, video_clean.WORK_DIR, video_clean.OUT_DIR = self.old

    def _run(self, settings=None):
        return video_clean.process_one(self.video, dict(settings or self.settings),
                                       self.job, lambda text: None, lambda *a: None)

    def _fail_once(self):
        with mock.patch.object(video_clean, "build_srt",
                               side_effect=RuntimeError("the burn fell over")):
            with self.assertRaises(RuntimeError):
                self._run()
        self.assertTrue(video_clean._saved_rows(self.video, self.settings),
                        "no checkpoint was written, so this case proves nothing")
        self.calls[:] = []

    def _srt(self, result):
        self.assertTrue(result and result[0], "the run produced no subtitle")
        with io.open(result[0], encoding="utf-8") as handle:
            return handle.read()

    def test_a_changed_model_decodes_the_whole_track_instead_of_resuming(self):
        """موديل تاني: فكّ ترميز الملف كله، والنص نص الموديل التاني."""
        self._fail_once()
        first = self.calls[0]["model"] if self.calls else "small"
        result = self._run(dict(self.settings, quality="medium"))
        self.assertEqual(["audio.wav"], [call["path"] for call in self.calls],
                         "a changed model resumed from another model's tail: %r"
                         % (self.calls,))
        body = self._srt(result)
        self.assertIn("heard this line", body)
        self.assertNotIn("small heard this line", body,
                         "the previous model's line survived a model change: %s" % body)
        self.assertTrue(first)

    def test_the_same_model_does_not_decode_again(self):
        """نفس الموديل: الكاش بيرد، فمفيش فكّ ترميز تاني - التصليح ما بيلغيش الكاش."""
        self._fail_once()
        result = self._run()
        self.assertEqual([], self.calls,
                         "the same model decoded again after the fix: %r" % (self.calls,))
        self.assertIn("heard this line", self._srt(result))


    def test_the_key_set_is_pinned_by_a_literal(self):
        """مجموعة المفاتيح مثبّتة بالحرف: أي إضافة أو شيل تبقى تعديل مقصود.

        الحالة اللي قبل دي بتثبت إن تغيير الموديل بيمنع الاستكمال - وده اللي
        بيثبت إن `quality` بتفرق. لكنها ما بتقدرش تثبت إن كل مفتاح في المجموعة
        بيفرق فعلًا: المراجع شال `model_by_language` و`skip_silence` والحالات
        فضلت خضرا، وحطّ `engine` تاني وفضلت خضرا. التثبيت بالحرف بيمنع
        الانجراف الصامت، **وهو ما بيثبتش** إن كل مفتاح بيغيّر التفريغ - ده
        شغل الحالة السلوكية اللي فوق، ومسجّل في `not_tested` بتاع السجل.
        """
        self.assertEqual(
            ("language", "timing", "denoise", "clean_video",
             "quality", "model", "model_by_language", "skip_silence"),
            resume_marker.FINGERPRINT_SETTINGS,
            "the fingerprint key set changed: an addition or a removal has to be a "
            "deliberate edit here, not a silent drift")

if __name__ == "__main__":
    unittest.main()
