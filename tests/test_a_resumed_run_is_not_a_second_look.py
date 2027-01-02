# -*- coding: utf-8 -*-
"""محاولة مكمّلة: المراجعة التانية بتتقرر على الشريحة اللي اتفكّت، مش على الملف كله.

المراجعة التانية موجودة لحالة واحدة: تراك فيه صوت والكاشف ما لقاش فيه نص. في
محاولة مكمّلة اللي اتفكّ ترميزه هو الذيل بس، والسطور المحفوظة هي دليل إن الكاشف
لقى كلام قبل كده. فالسؤال هناك «الشريحة دي فيها صوت وما جابتش نص؟»، مش «الملف
كله فيه صوت؟» - والمراجعة بتتطبّق على الشريحة، مش على الملف كله من أوله.

الحالتان اللي اتقاسوا على `e997bb09` قبل التصليح:
- شريحة ساكتة في ملف فيه صوت كانت بتاخد مراجعة تانية على الملف كله، والملف كان
  بيتفكّ ترميزه مرتين، و`completeness.second_pass` كانت بتقول true.
- والسطر كان بيتكتب مرتين في الـSRT، لأن مراجعة الملف كله بترجع سطور أول الملف
  اللي محفوظة أصلًا.
"""
import io
import json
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


TEXT = "hello there, this is a short clip"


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
    """كاشف بيسجّل المسار وفلتر الصوت لكل نداء، وبيرجّع اللي الحالة تحبه."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def transcribe(self, path, **kwargs):
        """نداء بيرجّع مولّد، زي faster-whisper بالظبط.

        `WhisperModel.transcribe` دالة مولّدة: الصوت بيتفكّ ترميزه عند أول
        `next()`، مش عند النداء. الحالة القديمة كانت بترجّع قايمة، فكانت
        بتقرا الملف عند النداء - وده اللي خلّى شيل مجلد الشريحة قبل التكرار
        يعدّي من غير ما حد يشوفه. المولّد ده بيفتح المسار عند أول عنصر، فلو
        الملف اتشال بدري الحالة بترمي زي المنتج.
        """
        self.calls.append({"path": os.path.basename(path),
                           "vad": kwargs.get("vad_filter")})
        answer = self.answers.pop(0) if self.answers else []
        info = types.SimpleNamespace(duration=3.0, language="en",
                                     language_probability=0.9, duration_after_vad=1.5)

        def decode():
            with io.open(path, "rb") as handle:
                handle.read(1)
            for segment in answer:
                yield segment

        return decode(), info


class AResumedRunIsNotASecondLook(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="resume-look-")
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
        self.settings = {"quality": "small", "device": "cpu", "language": "en",
                         "clean_video": False, "audio_only": False, "demucs": False,
                         "denoise": False, "word_times": True, "skip_silence": False,
                         "model_by_language": False}
        self.detector = Detector([])
        fake = types.SimpleNamespace(WhisperModel=lambda *a, **k: self.detector)
        real = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake
        self.addCleanup(lambda: sys.modules.__setitem__("faster_whisper", real)
                        if real is not None else sys.modules.pop("faster_whisper", None))

    def _restore(self):
        video_clean.APP_DATA, video_clean.WORK_DIR, video_clean.OUT_DIR = self.old

    def clip(self, audio):
        path = os.path.join(self.home, "clip.mp4")
        subprocess.run([self.ffmpeg, "-y", "-loglevel", "error",
                        "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15:duration=3",
                        "-f", "lavfi", "-i", audio,
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", path], check=True, timeout=120)
        return path

    def _run(self, video, settings=None):
        return video_clean.process_one(video, dict(settings or self.settings),
                                       self.job, lambda text: None, lambda *a: None)

    def _checkpoint_at_one_second(self, video, tone="sine=frequency=440:duration=3"):
        """محاولة بتفشل بعد التفريغ، فالسطر الأول محفوظ كعلامة استكمال."""
        self.detector.answers = [[Segment(0.0, 1.0, TEXT)]]
        with mock.patch.object(video_clean, "build_srt",
                               side_effect=RuntimeError("the burn fell over")):
            with self.assertRaises(RuntimeError):
                self._run(video)
        self.assertEqual([{"path": "audio.wav", "vad": True}], self.detector.calls,
                         "the failed attempt did not decode the whole track once")
        self.assertEqual([(0.0, 1.0, TEXT)], video_clean._saved_rows(video, self.settings),
                         "no checkpoint was written, so this case proves nothing")
        # الحالة اللي بنبنيها: علامة استكمال موجودة وكاش التفريغ مش موجود. دي
        # حالة بيوصلها المنتج فعلًا - الكاش بيتشال أو بيتفقد، والعلامة بتفضل
        # لأنها مربوطة بالمصدر والإعدادات مش بالكاش. قبل ما `quality` يدخل
        # البصمة كانت الحالات دي بتوصل للحلقة بتغيير `quality`، وده نفسه العيب
        # اللي الهيد ده بيصلحه: تغيير الإعداد كان بيكمّل من شريحة موديل تاني.
        cached = video_clean.saved_work_file(video, self.settings, "transcript.json")
        if os.path.exists(cached):
            os.remove(cached)
        self.detector.calls = []

    def _confidence(self):
        names = [name for name in os.listdir(video_clean.OUT_DIR)
                 if name.endswith(".confidence.json")]
        self.assertEqual(1, len(names), "the run wrote %d confidence files" % len(names))
        with io.open(os.path.join(video_clean.OUT_DIR, names[0]), encoding="utf-8") as handle:
            return json.load(handle)

    def _srt(self, result):
        self.assertTrue(result and result[0], "the run produced no subtitle")
        with io.open(result[0], encoding="utf-8") as handle:
            return handle.read()

    def test_a_resumed_run_does_not_write_the_saved_line_twice(self):
        """المراجعة التانية على الشريحة ما بتعيدش كتابة السطر المحفوظ.

        قبل التصليح المراجعة كانت بتفكّ ترميز الملف كله، فبترجّع سطور أول
        الملف اللي محفوظة أصلًا - والسطر كان بيطلع مرتين في الـSRT: مرة من
        العلامة ومرة من المراجعة. ده اللي الشخص بيشوفه.
        """
        video = self.clip("sine=frequency=440:duration=3")
        self._checkpoint_at_one_second(video)
        self.detector.answers = [[Segment(0.0, 1.0, TEXT)],
                                 [Segment(1.0, 2.0, "the second look found this")]]
        # نفس الإعدادات اللي كتبت العلامة: `quality` بقى جزء من البصمة
        # (resume_marker.FINGERPRINT_SETTINGS)، فتغييره معناه إن الملف
        # يبتدي من الأول - والمراجعة التانية هنا بتيجي من إن الكاشف رجّع
        # صفر سطر على الشريحة، مش من تغيير الموديل.
        result = self._run(video)
        self.assertEqual([{"path": "slice.wav", "vad": True},
                          {"path": "slice.wav", "vad": False}], self.detector.calls,
                         "the resumed second look did not run on the slice")
        body = self._srt(result)
        self.assertEqual(1, body.count(TEXT),
                         "the saved line was written %d times: %s"
                         % (body.count(TEXT), body.replace("\n", " | ")))
        self.assertEqual(1, body.count("the second look found this"),
                         "the second look's line did not reach the subtitle once")

    def test_a_resumed_slice_that_is_silent_does_not_claim_a_second_pass(self):
        """شريحة ساكتة: مفيش مراجعة تانية ومفيش ادعاء إنها حصلت.

        النغمة أول 0.3 ثانية والعلامة عند 1.0 ثانية، فالشريحة (من 0.5 ثانية)
        ساكتة تمامًا. قبل التصليح الطاقة كانت بتتقاس على الملف كله (-28.9
        dBFS) فالمراجعة كانت بتشتغل على الملف كله.
        """
        video = self.clip("sine=frequency=440:duration=0.3,apad=pad_dur=2.7")
        video_clean._save_checkpoint(video, self.settings, [(0.0, 1.0, TEXT)])
        self.detector.answers = [[Segment(0.0, 1.0, TEXT)]]
        # نفس الإعدادات اللي كتبت العلامة: `quality` بقى جزء من البصمة
        # (resume_marker.FINGERPRINT_SETTINGS)، فتغييره معناه إن الملف
        # يبتدي من الأول - والمراجعة التانية هنا بتيجي من إن الكاشف رجّع
        # صفر سطر على الشريحة، مش من تغيير الموديل.
        result = self._run(video)
        self.assertEqual([{"path": "slice.wav", "vad": True}], self.detector.calls,
                         "a silent slice got a second look")
        self.assertNotIn("second_pass", self._confidence()["completeness"],
                         "a silent slice claimed a second pass")
        self.assertEqual(1, self._srt(result).count(TEXT),
                         "the saved line did not survive the resumed run")

    def test_a_resumed_slice_with_energy_and_no_text_gets_one_look_on_the_slice(self):
        """شريحة فيها صوت وما جابتش نص: مراجعة واحدة، على الشريحة نفسها.

        ده الشرط اللي المراجعة التانية موجودة عشانه، بس على المحاولة المكمّلة:
        النداء التاني لازم يروح للشريحة (`slice.wav`) مش للملف كله.
        """
        video = self.clip("sine=frequency=440:duration=3")
        self._checkpoint_at_one_second(video)
        self.detector.answers = [[], [Segment(1.0, 2.0, "the second look found this")]]
        # نفس الإعدادات اللي كتبت العلامة: `quality` بقى جزء من البصمة
        # (resume_marker.FINGERPRINT_SETTINGS)، فتغييره معناه إن الملف
        # يبتدي من الأول - والمراجعة التانية هنا بتيجي من إن الكاشف رجّع
        # صفر سطر على الشريحة، مش من تغيير الموديل.
        result = self._run(video)
        self.assertEqual([{"path": "slice.wav", "vad": True},
                          {"path": "slice.wav", "vad": False}], self.detector.calls,
                         "the second look did not run on the slice")
        self.assertTrue(self._confidence()["completeness"].get("second_pass"),
                        "the second look ran but the file does not say so")
        self.assertIn("the second look found this", self._srt(result),
                      "the second look's line did not reach the subtitle")

    def test_the_plain_run_still_gets_one_second_look(self):
        """الرن العادي: تراك فيه صوت ما لقاش نص ← مراجعة واحدة على الملف كله."""
        video = self.clip("sine=frequency=440:duration=3")
        self.detector.answers = [[], [Segment(0.0, 2.0, "the second look found this")]]
        result = self._run(video)
        self.assertEqual([{"path": "audio.wav", "vad": True},
                          {"path": "audio.wav", "vad": False}], self.detector.calls,
                         "the plain run's second look did not run exactly once")
        self.assertTrue(self._confidence()["completeness"].get("second_pass"),
                        "the plain run's second look is not reported")
        self.assertIn("the second look found this", self._srt(result),
                      "the plain run's second look did not reach the subtitle")


if __name__ == "__main__":
    unittest.main()
