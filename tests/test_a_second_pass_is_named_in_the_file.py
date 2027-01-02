# -*- coding: utf-8 -*-
"""التفريغ اللي جه من مراجعة تانية بيتقال في اسم الملف، مش في سطر حالة بس.

المراجعة التانية بتشتغل على تراك فيه طاقة والكاشف ما لقاش فيه كلام - وده
بيشمل الموسيقى: أرضية الطاقة (-30 dBFS) تحت مستوى الضوضاء الوردية عند سعة
0.2 (-28.2 dBFS)، فملف موسيقى بيعدّي الأرضية وبياخد مراجعة تانية. لو
المراجعة التانية رجّعت كلام، اللي بيوصل للشخص هو ملف تفريغ فيه كلام من غير
أي علامة، لأنه مفيش حاجة بتحط العلامة في الملف نفسه.

الحالة دي بتقيس على مسار المنتج (`process_one` على ملف حقيقي)، وبتستخدم ضوضاء
وردية متولّدة بـ`anoisesrc` بنفس السعة اللي في جدول الأرضية - يعني نفس
الإشارة اللي الرقم ده اتقاس عليها، مش قريبة منها.

نص الحكم: مفيش كلام، أو كلام متعلَّم إنه مش متأكد. والحالتين بيتقالوا هنا
منفصلين: الحالة الأولى بتقول إن الكلام موجود (فالحكم مش «مفيش كلام») وإن
العلامة هي اللي بتخليه مقبول؛ والتانية بتقول إن تفريغ عادي مش بيتعلَّم.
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

TEXT = "words the score never said"
PINK_NOISE = "anoisesrc=color=pink:amplitude=0.2:duration=3"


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
    """نداء بيرجّع مولّد زي faster-whisper: الملف بيتفتح عند أول عنصر."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def transcribe(self, path, **kwargs):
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


class ASecondPassIsNamedInTheFile(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="second-pass-name-")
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
        self.statuses = []
        self.ffmpeg = video_clean.tool_path("ffmpeg")
        if not self.ffmpeg:
            self.skipTest("needs FFmpeg to make the input file")
        self.settings = {"quality": "small", "device": "cpu", "language": "en",
                         "clean_video": False, "audio_only": False, "demucs": False,
                         "denoise": False, "word_times": True, "skip_silence": False,
                         "model_by_language": False}

    def _restore(self):
        video_clean.APP_DATA, video_clean.WORK_DIR, video_clean.OUT_DIR = self.old

    def _clip(self, audio):
        path = os.path.join(self.home, "clip.mp4")
        subprocess.run([self.ffmpeg, "-y", "-loglevel", "error",
                        "-f", "lavfi", "-i", "testsrc=size=320x180:rate=15:duration=3",
                        "-f", "lavfi", "-i", audio,
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", path], check=True, timeout=120)
        return path

    def _run(self, video, answers):
        detector = Detector(answers)
        fake = types.SimpleNamespace(WhisperModel=lambda *a, **k: detector)
        real = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake
        try:
            result = video_clean.process_one(video, dict(self.settings), self.job,
                                             lambda text: self.statuses.append(str(text)),
                                             lambda *a: None)
        finally:
            if real is not None:
                sys.modules["faster_whisper"] = real
            else:
                sys.modules.pop("faster_whisper", None)
        return result, detector

    def _names(self):
        return sorted(os.listdir(video_clean.OUT_DIR))

    def test_music_the_second_look_put_words_in_is_named_unsure(self):
        """ملف ضوضاء وردية رجع بكلام من المراجعة التانية: الاسم لازم يقول كده.

        الحالة بتقول الحاجتين منفصلين: الكلام موجود فعلًا (يعني الحكم مش
        «مفيش كلام»)، والعلامة في اسم الملف هي اللي بتخليه مقبول - لأن سطر
        الحالة بيمرّ والملف بيفضل. قبل التصليح الاسم كان `clip.srt` زي أي
        تفريغ عادي.
        """
        video = self._clip(PINK_NOISE)
        result, detector = self._run(video, [[], [Segment(0.2, 1.4, TEXT)]])
        self.assertEqual([{"path": "audio.wav", "vad": True},
                          {"path": "audio.wav", "vad": False}], detector.calls,
                         "the second look did not run on the noise track: %r"
                         % (detector.calls,))
        said = [line for line in self.statuses if "second pass" in line]
        self.assertEqual(1, len(said),
                         "the run did not say it was a second pass: %r" % (self.statuses,))
        self.assertTrue(result and result[0], "the run produced no subtitle")
        body = io.open(result[0], encoding="utf-8").read()
        self.assertIn(TEXT, body,
                      "the second look produced no text, so this case is not about "
                      "the mark: %r" % (body,))
        name = os.path.basename(result[0])
        self.assertIn(".second-pass", name,
                      "a second-pass transcript is named like an ordinary one: %r "
                      "(files: %r)" % (name, self._names()))

    def test_a_completed_attempt_clears_every_shape_the_name_can_take(self):
        """محاولة كاملة بتشيل كل الأشكال اللي الاسم بياخدها، مش `.partial` بس.

        علامة `.second-pass` عملت اسمين جداد ممكن يفضلوا من محاولة سابقة:
        `clip.second-pass.srt` و`clip.second-pass.partial.srt`. القايمة اللي
        بتشيل بقايا المحاولة المبتورة كانت مكتوبة بحروف `.partial` بس، فنسخة
        `.second-pass.partial` كانت بتفضل جنب `clip.srt` - ملفين لملف واحد،
        وواحد فيهم جزء. الحالة بتعمل الستة (اسمين × سِتّ ملفات) وبتتأكد إنهم
        كلهم اتشالوا وإن المحاولة قالت إنها شالتهم.
        """
        video = self._clip("sine=frequency=440:duration=3")
        stale = []
        for name in ("clip.second-pass.srt", "clip.second-pass.partial.srt",
                     "clip.partial.srt"):
            stem = os.path.splitext(name)[0]
            for path in (name, stem + ".txt", stem + ".confidence.json"):
                full = os.path.join(video_clean.OUT_DIR, path)
                io.open(full, "w", encoding="utf-8").write("stale")
                stale.append(path)
        self.assertEqual(9, len(stale), "the case did not build the stale set")
        result, detector = self._run(video, [[Segment(0.2, 1.4, "ordinary speech")]])
        self.assertEqual([{"path": "audio.wav", "vad": True}], detector.calls,
                         "this case is about the cleanup, not about a second look")
        left = [path for path in stale
                if os.path.exists(os.path.join(video_clean.OUT_DIR, path))]
        self.assertEqual([], left,
                         "%d stale file(s) survived a completed attempt: %s"
                         % (len(left), ", ".join(sorted(left))))
        said = [line for line in self.statuses if "Replaced the partial" in line]
        self.assertEqual(1, len(said),
                         "the run removed files it never said it removed: %r"
                         % (self.statuses,))
        for path in stale:
            self.assertIn(path, said[0],
                          "the report did not name %s: %r" % (path, said[0]))

    def test_a_second_pass_file_is_not_a_free_name(self):
        """اسم فيه `.second-pass` مش اسم حر: المحاولة الجديدة ما بتكتبش فوقه.

        `unique_base` كانت بتسأل عن `base + ".srt"` و`base + ".txt"` بس، فلو
        الموجود `clip.second-pass.srt` بترجّع `clip` وتكتب فوق محاولة تانية.
        """
        stem = os.path.splitext(os.path.basename(self._clip("sine=frequency=440:duration=1")))[0]
        for name in (stem + ".second-pass.srt", stem + ".second-pass.txt"):
            io.open(os.path.join(video_clean.OUT_DIR, name), "w", encoding="utf-8").write("x")
        self.assertEqual(stem + "_2", video_clean.unique_base(stem),
                         "a second-pass file was treated as a free name")

    def test_burn_finds_a_second_pass_subtitle_without_asking(self):
        """الحرق بيلاقي `clip.second-pass.srt` زي `clip.srt`، من غير اختيار يدوي.

        قبل كده كان بيخمّن `stem + ".srt"`، فما كانش بيلاقي الملف ويطلب من
        الشخص يختاره - والملف قدامه في الفولدر.
        """
        video = self._clip("sine=frequency=440:duration=1")
        stem = os.path.splitext(os.path.basename(video))[0]
        wanted = os.path.join(video_clean.OUT_DIR, stem + ".second-pass.srt")
        io.open(wanted, "w", encoding="utf-8").write("1\n00:00:00,000 --> 00:00:01,000\nx\n")
        self.assertEqual(wanted, video_clean.subtitle_for_video(video),
                         "the burn did not find the second-pass subtitle beside the video")

    def test_the_plain_subtitle_is_still_preferred_when_both_exist(self):
        """الكونترول: لو الاتنين موجودين، العادي هو اللي بيتفتح."""
        video = self._clip("sine=frequency=440:duration=1")
        stem = os.path.splitext(os.path.basename(video))[0]
        plain = os.path.join(video_clean.OUT_DIR, stem + ".srt")
        io.open(plain, "w", encoding="utf-8").write("plain")
        io.open(os.path.join(video_clean.OUT_DIR, stem + ".second-pass.srt"),
                "w", encoding="utf-8").write("unsure")
        self.assertEqual(plain, video_clean.subtitle_for_video(video),
                         "a second-pass subtitle won over the ordinary one")

    def test_the_two_marks_compose_in_one_order(self):
        """الاسم المركّب شكل واحد ثابت: `.second-pass` قبل `.partial` دايمًا.

        الاسم بيتقرا بالسكربتات، فلو ترتيب العلامتين اتغيّر في إعادة كتابة
        للبانّي، أي حد بيدوّر على `*.second-pass.partial.srt` بيبطّل يلاقي.
        الحالة بتثبّت الشكل بالحرف، والاتنين مع بعض وكل واحدة لوحدها.
        """
        self.assertEqual("clip.srt", video_clean.transcribed_output_name("clip", "ok"))
        self.assertEqual("clip.partial.srt",
                         video_clean.transcribed_output_name("clip", "truncated"))
        self.assertEqual("clip.second-pass.srt",
                         video_clean.transcribed_output_name("clip", "ok", second_pass=True))
        self.assertEqual("clip.second-pass.partial.srt",
                         video_clean.transcribed_output_name("clip", "unknown",
                                                             second_pass=True),
                         "the two marks composed into a different shape")

    def test_ordinary_speech_from_the_first_pass_is_not_named_unsure(self):
        """الكونترول: تفريغ من المحاولة الأولى ما بيتعلّمش.

        من غير الحالة دي، علامة على كل ملف كانت هتعدّي الحالة اللي فوق.
        """
        video = self._clip("sine=frequency=440:duration=3")
        result, detector = self._run(video, [[Segment(0.2, 1.4, "ordinary speech")]])
        self.assertEqual([{"path": "audio.wav", "vad": True}], detector.calls,
                         "an ordinary run took a second look: %r" % (detector.calls,))
        name = os.path.basename(result[0])
        self.assertNotIn(".second-pass", name,
                         "an ordinary first-pass transcript was marked unsure: %r"
                         % (name,))
        self.assertIn("ordinary speech",
                      io.open(result[0], encoding="utf-8").read(),
                      "the ordinary transcript lost its text")
