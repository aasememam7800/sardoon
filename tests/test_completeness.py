# -*- coding: utf-8 -*-
"""Completeness: a silently truncated transcript must not pass as complete.

The faster-whisper segment generator can end early without raising; before
this gate process_one wrote the partial SRT and reported done. Verdicts are
conservative so a legitimate silent/music/credits tail only warns.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import qc  # noqa: E402


def _fake_model(seconds):
    """موديل وهمي بيرد على نداء الـVAD بمدة كلام محددة."""
    class _Segment(object):
        def __init__(self, start, end):
            self.start = start
            self.end = end

    class _Model(object):
        def __init__(self):
            self.calls = []

        def transcribe(self, path, **kwargs):
            self.calls.append(dict(kwargs))
            if kwargs.get("without_timestamps") and seconds > 0:
                return ([_Segment(0.0, seconds)],
                        types.SimpleNamespace(duration=seconds))
            return [], types.SimpleNamespace(duration=0.0)

    return _Model()


def rows_ending_at(end):
    """ملف مغطّى لآخر سطر: سطور متلاصقة، فالذيل وحده هو اللي بيتقاس.

    الشكل القديم كان سطرين - (0,5) و(end-5,end) - وبينهم فراغ من 5 لـend-5.
    الحالات اللي بتستعمله بتسأل عن الذيل، وكانت بتسأل عنه على ملف نصه مش
    موجود من غير ما حد يقصد: الشكل ده بقى «ثقب»، والحكم عليه بقى `hole`.
    """
    if end <= 10.0:
        return [(0.0, end, "a")]
    return [(0.0, 5.0, "a"), (5.0, end - 5.0, "b"), (end - 5.0, end, "c")]


class CompletenessVerdictTests(unittest.TestCase):
    def test_full_coverage_is_ok(self):
        result = qc.transcription_completeness(rows_ending_at(598.0), 600.0)
        self.assertEqual(result["verdict"], "ok")
        self.assertEqual(result["tail_gap"], 2.0)

    def test_long_silent_tail_is_suspect_not_failed(self):
        # Dialogue ending 200 s before a 20-minute file: warn only.
        result = qc.transcription_completeness(rows_ending_at(1000.0), 1200.0)
        self.assertEqual(result["verdict"], "suspect")

    def test_stopping_before_halfway_is_truncated(self):
        result = qc.transcription_completeness(rows_ending_at(240.0), 1200.0)
        self.assertEqual(result["verdict"], "truncated")
        self.assertLess(result["coverage"], 0.5)

    def test_exactly_halfway_is_suspect_not_truncated(self):
        result = qc.transcription_completeness(rows_ending_at(600.0), 1200.0)
        self.assertEqual(result["verdict"], "suspect")

    def test_a_short_file_stopping_early_is_truncated(self):
        """الاختبار ده كان بيثبّت العيب: على ملف 90 ثانية كان بيشترط إن
        «مفيش اقتطاع»، والعتبات المطلقة (120ث/60ث) ما كانتش تتحقق على أي
        ملف قصير أبدًا، فكليب 40 ثانية بسطر واحد كان بيطلع سليم."""
        result = qc.transcription_completeness(rows_ending_at(10.0), 90.0)
        self.assertEqual(result["verdict"], "truncated")
        self.assertLess(result["coverage"], 0.5)

    def _wav(self, seconds, tone=False, folder=None):
        """ملف ويف صغير: صامت أو نغمة، عشان نقيس الكلام في الفراغ."""
        import subprocess, tempfile, os, shutil
        ffmpeg = None
        try:
            import sys as _sys
            _sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            import video_clean
            ffmpeg = video_clean.tool_path("ffmpeg")
        except Exception:
            ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("needs ffmpeg")
        folder = folder or tempfile.mkdtemp()
        path = os.path.join(folder, "tone.wav" if tone else "silence.wav")
        source = "sine=frequency=440:duration=%s" % seconds if tone else "anullsrc=r=16000:cl=mono"
        command = [ffmpeg, "-y", "-loglevel", "error"]
        if not tone:
            command += ["-t", str(seconds)]
        command += ["-f", "lavfi", "-i", source, "-ar", "16000", "-ac", "1", path]
        subprocess.run(command, check=True)
        return path

    def test_speech_in_an_interior_gap_warns_and_continues(self):
        # سطر مهلوس في الآخر: التغطية 100%، والفراغ اللي في النص فيه كلام.
        # الفراغ في النص بينبّه وبيكمّل - ملف ناقصه سطرين مش ملف مقطوع من آخره.
        audio = self._wav(12, tone=True)
        rows = [[0.0, 1.0, "a"], [11.0, 12.0, "b"]]
        result = qc.transcription_completeness(rows, 12.0, audio=audio)
        self.assertNotEqual(result["verdict"], "truncated",
                            "an interior gap stopped the file: %r" % (result,))
        # والطاقة مش قياس كلام: الطريق ده بيفضل تحذير، ومش بيعمل ثقب بـchecked.
        # الحارس اللي بيمنع ده سطر واحد في qc.py، والحالة دي هي اللي بتمسكه -
        # من غيرها شيله بيسيب الملف كله أخضر.
        self.assertNotEqual(result["verdict"], "hole",
                            "energy alone built a checked hole: %r" % (result,))
        self.assertIn("speech_gap", result)
        self.assertEqual((1.0, 11.0),
                         (result["speech_gap"]["start"], result["speech_gap"]["end"]))

    def slice(self):
        """بديل slice_audio: مجلد الاختبار بيعمله ويمسحه، مش /tmp.

        النسخة القديمة كانت بترجّع "/tmp/clip.wav"، والدالة كانت بتمسح
        `os.path.dirname(clip)` - يعني /tmp نفسه. أي تشغيل للاختبارات دي
        كان بيمسح مجلد temp بتاع الجهاز اللي بيشغّلها.
        """
        # مجلد جديد لكل نداء: الحكم بقى بيقيس كل فراغ، فالنداء الواحد مش
        # كفاية - المجلد اللي بيتشال بعد أول قياس كان بيخلّي القياس التاني
        # يفشل على ملكية مجلد اتمسح.
        def make(*args, **kwargs):
            folder = tempfile.mkdtemp(prefix="qc-slice-test-")
            # المجلد بقى مسجّل عند qc: الدالة بترفض تمسح أي مجلد مش في السجل،
            # فالـstub لازم يعمل اللي slice_audio بتعمله بالظبط.
            qc.register_slice_folder(folder)
            self.addCleanup(shutil.rmtree, folder, True)
            self.addCleanup(qc._OWNED_SLICES.discard, qc._ownership_key(folder))
            clip = os.path.join(folder, "slice.wav")
            open(clip, "wb").write(b"RIFF")
            return folder, clip
        return mock.patch.object(qc, "slice_audio", make)

    def test_the_owned_folder_is_removed_and_an_unowned_one_is_refused(self):
        """مجلدين: واحد مسجّل عند slice_audio وواحد برّه السجل.

        المسجّل بيتمسح. اللي برّه السجل بيترفض بخطأ - مش بيتخطى في صمت -
        والملفات اللي جوّه بتفضل زي ما هي. ده الاختبار اللي بيدي التغيير
        قيمته: الملكية بتتنفّذ جوه دالة المسح، مش بس عند النداء.
        """
        owned = tempfile.mkdtemp(prefix="qc-owned-")
        outside = tempfile.mkdtemp(prefix="qc-outside-")
        qc.register_slice_folder(owned)
        self.addCleanup(shutil.rmtree, owned, True)
        self.addCleanup(shutil.rmtree, outside, True)
        self.addCleanup(qc._OWNED_SLICES.discard, qc._ownership_key(owned))
        keep = os.path.join(outside, "user-videos.mkv")
        open(keep, "wb").write(b"precious")
        outside_clip = os.path.join(outside, "slice.wav")
        open(outside_clip, "wb").write(b"RIFF")
        model = _fake_model(20.0)
        # الـstub بيرجّع المجلد اللي برّه السجل، زي نداء غلط بيرجّع مسار تاني.
        with mock.patch.object(qc, "slice_audio",
                               lambda *a, **k: (outside, outside_clip)):
            with self.assertRaises(qc.SliceOwnershipError):
                qc.transcription_completeness([[0.0, 4.0, "a"], [5.0, 9.0, "b"]],
                                              60.0, audio="a.wav", model=model)
        self.assertTrue(os.path.isfile(keep),
                        "a folder outside the registry was touched")
        self.assertTrue(os.path.isfile(outside_clip),
                        "the outside folder's contents were not left alone")
        self.assertTrue(os.path.isdir(owned),
                        "the registered folder was removed by a refused call")

    def test_the_owned_folder_is_removed_on_the_normal_path(self):
        """نفس الحالة بس بالمسار الصح: المجلد المسجّل بيتشال بعد الشغل."""
        owned = tempfile.mkdtemp(prefix="qc-owned-ok-")
        qc.register_slice_folder(owned)
        self.addCleanup(shutil.rmtree, owned, True)
        self.addCleanup(qc._OWNED_SLICES.discard, qc._ownership_key(owned))
        clip = os.path.join(owned, "slice.wav")
        open(clip, "wb").write(b"RIFF")
        model = _fake_model(20.0)
        with mock.patch.object(qc, "slice_audio", lambda *a, **k: (owned, clip)):
            qc.transcription_completeness([[0.0, 4.0, "a"], [5.0, 9.0, "b"]],
                                          60.0, audio="a.wav", model=model)
        self.assertFalse(os.path.isdir(owned),
                         "the folder slice_audio made was not removed")

    def test_remove_slice_folder_refuses_a_folder_it_did_not_make(self):
        """المسح بيرفض أي مجلد مش في السجل، حتى لو النداء مباشر."""
        outside = tempfile.mkdtemp(prefix="qc-direct-")
        self.addCleanup(shutil.rmtree, outside, True)
        with self.assertRaises(qc.SliceOwnershipError):
            qc.remove_slice_folder(outside)
        self.assertTrue(os.path.isdir(outside),
                        "the refused folder was removed anyway")

    def test_a_silent_gap_stays_ok(self):
        audio = self._wav(12, tone=False)
        rows = [[0.0, 1.0, "a"], [11.0, 12.0, "b"]]
        result = qc.transcription_completeness(rows, 12.0, audio=audio)
        self.assertEqual(result["verdict"], "ok")
        self.assertNotIn("speech_gap", result)

    def test_the_model_vad_over_the_uncovered_tail_means_truncated(self):
        """ذيل طويل: النسبة تقول suspect، والـVAD اللي فيه كلام يقلبها مبتور."""
        rows = [[0.0, 4.0, "a"], [5.0, 9.0, "b"]]
        model = _fake_model(20.0)
        with self.slice():
            result = qc.transcription_completeness(rows, 60.0, audio="a.wav",
                                                   model=model)
        self.assertEqual(result["verdict"], "truncated")
        # الذيل هو اللي بيوقف الملف، والتقرير بيقول كلامه المقاس في الحقل اللي
        # بيخصه - مش في `speech_gap` اللي بقى للفراغات الداخلية.
        self.assertGreaterEqual(result["tail_speech_seconds"], 3.0)
        self.assertNotIn("speech_gap", result)
        self.assertEqual(model.calls[0]["without_timestamps"], True)

    def test_the_model_vad_hearing_nothing_in_a_music_tail_stays_suspect(self):
        rows = [[0.0, 4.0, "a"], [36.0, 40.0, "b"]]
        model = _fake_model(0.0)
        with self.slice():
            result = qc.transcription_completeness(rows, 60.0, audio="a.wav",
                                                   model=model)
        self.assertEqual(result["verdict"], "suspect")
        self.assertNotIn("speech_gap", result)

    def test_a_hallucinated_last_cue_does_not_hide_the_warning(self):
        """سطر مهلوس في آخر الملف: التغطية 100% والكلام اللي في النص ضايع.

        الفراغ في النص بينبّه وبيكمّل، والانتباه المطلوب إن الكلام ده ما اتنقلش
        - مش إن الملف يتوقف.
        """
        rows = [[0.0, 3.0, "a"], [57.0, 60.0, "b"]]
        model = _fake_model(40.0)
        with self.slice():
            result = qc.transcription_completeness(rows, 60.0, audio="a.wav",
                                                   model=model)
        self.assertNotEqual(result["verdict"], "truncated",
                            "an interior gap stopped the file: %r" % (result,))
        self.assertEqual(result["speech_gap"]["start"], 3.0)
        self.assertEqual(result["speech_gap"]["end"], 57.0)

    def test_a_gap_shorter_than_the_threshold_is_never_probed(self):
        rows = [[0.0, 4.0, "a"], [5.0, 9.0, "b"]]
        model = _fake_model(9.0)
        with self.slice():
            result = qc.transcription_completeness(rows, 11.0, audio="a.wav",
                                                   model=model)
        self.assertEqual(model.calls, [])
        self.assertEqual(result["verdict"], "ok")

    def test_without_a_model_the_energy_scan_still_answers(self):
        # كشف الطاقة بيرد على نفس السؤال: فيه صوت في الفراغ ده ولا لأ. اللي
        # اتغيّر إن الإجابة بقت إنذار في الفراغ الداخلي مش وقف للملف.
        audio = self._wav(12, tone=True)
        rows = [[0.0, 1.0, "a"], [11.0, 12.0, "b"]]
        result = qc.transcription_completeness(rows, 12.0, audio=audio)
        self.assertNotEqual(result["verdict"], "truncated")
        self.assertIn("speech_gap", result)

    def test_without_audio_the_fraction_rule_still_applies(self):
        rows = rows_ending_at(10.0)
        self.assertEqual(qc.transcription_completeness(rows, 90.0)["verdict"], "truncated")
    def test_unknown_without_duration_or_rows(self):
        self.assertEqual(
            qc.transcription_completeness(rows_ending_at(10.0), 0)["verdict"],
            "unknown")
        self.assertEqual(
            qc.transcription_completeness(rows_ending_at(10.0), "x")["verdict"],
            "unknown")
        self.assertEqual(
            qc.transcription_completeness([], 600.0)["verdict"], "unknown")

    def test_unsorted_rows_use_max_end(self):
        # السطور مش مرتبة ومفيش بينها فراغ: الحالة بتسأل عن `max end`،
        # وفراغ داخلي كان هيبقى ثقب والحكم عليه مش «سليم».
        rows = [(500.0, 598.0, "b"), (0.0, 500.0, "a")]
        result = qc.transcription_completeness(rows, 600.0)
        self.assertEqual(result["verdict"], "ok")
        self.assertEqual(result["last_end"], 598.0)


def _segment(start, end, text):
    return types.SimpleNamespace(
        start=start, end=end, text=text, avg_logprob=-0.1,
        no_speech_prob=0.01, compression_ratio=1.0)


class ProcessOneCompletenessTests(unittest.TestCase):
    """process_one with a fake WhisperModel whose generator stops early."""

    def setUp(self):
        import video_clean
        self.vc = video_clean
        self.home = tempfile.mkdtemp()
        self.video = os.path.join(self.home, "clip.mp4")
        with open(self.video, "wb") as handle:
            handle.write(b"not a real video; every probe is stubbed")
        self.statuses = []
        self.progress = []
        patches = {
            "APP_DATA": self.home,
            "WORK_DIR": os.path.join(self.home, "work"),
            "OUT_DIR": os.path.join(self.home, "output"),
            "RUN_LOG": "",
            "tool_path": lambda name: "ffmpeg",
            "probe_audio_offset": lambda path: (0.0, "test"),
            "probe_video": lambda path: (1.0, "0:20:00"),
            "has_video_stream": lambda path: True,
            "is_audio": lambda path: False,
            "run_cmd": lambda *args, **kwargs: None,
            "model_args": lambda settings: {},
            "fingerprint": lambda *args, **kwargs: None,
        }
        for name, value in patches.items():
            patcher = mock.patch.object(video_clean, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _settings(self):
        """الإعدادات اللي _run بيسلّمها للمحرك: مفتاح فولدر المحاولة السابقة منها."""
        return {"quality": "tiny", "language": "en", "demucs": False}

    def _run(self, last_end, duration=1200.0, segments=None):
        if segments is None:
            # سطور بتغطي الملف لآخر سطر: الحالات دي بتسأل عن الذيل، وفراغ
            # داخلي كان هيبقى ثقب والحكم بيتقفل عليه.
            segments = [_segment(0.0, 5.0, "hello")]
            start = 5.0
            while start < last_end - 5.0:
                stop = min(start + 30.0, last_end - 5.0)
                segments.append(_segment(start, stop, "middle"))
                start = stop
            segments.append(_segment(last_end - 5.0, last_end, "world"))
        info = types.SimpleNamespace(
            duration=duration, language="en", language_probability=0.99)

        class FakeWhisperModel:
            def __init__(self, *args, **kwargs):
                pass

            def transcribe(self, speech, **kwargs):
                # A generator that simply ends: the silent-truncation case.
                # نداء فحص الفراغ (without_timestamps=True، على مقطع مقصوص):
                # الموديل الوهمي مش سامع حاجة فبيرجّع ولا سطر. لو رجّع نفس
                # السطور الكانسة، كل ملف كان هيطلع مبتور.
                if kwargs.get("without_timestamps"):
                    return [], types.SimpleNamespace(duration=0.0)
                return (item for item in segments), info

        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = FakeWhisperModel
        settings = self._settings()
        self.used_settings = settings
        job = {"cancel": threading.Event(), "proc": None}
        with mock.patch.dict(sys.modules, {"faster_whisper": fake}):
            return self.vc.process_one(
                self.video, settings, job,
                self.statuses.append,
                self._record_progress)

    def _record_progress(self, percent, eta, note, busy, speed=None):
        """النسبة اللي بتتسجل هي نسبة الشغل نفسه، مش نسبة خطوة بتلف (busy).

        خطوة زي تنزيل الموديل بتبلّغ 100% لما البايتات توصل، وده مش «الدفعة
        خلصت» - والحالة كانت بتخلط الاتنين، فتنزيل بيحصل قبل التفريغ كان
        بيخليها تقول إن الشغل خلص وهو ما بدأش.
        """
        if not busy:
            self.progress.append(percent)


    def test_a_busy_step_does_not_report_the_job_as_done(self):
        """الحارس بيتقاس على طول، مش على تشغيل فيه تنزيل.

        الحالة اللي بتشغّل التنزيل بتحمر على جهاز بكاش بارد بس: على جهاز فيه
        الموديل نازل، التنزيل ما بيحصلش والفلتر مالوش حالة تحرسه. الحالة دي
        بتدّي المُجمِّع نفسه 100 من خطوة بتلف و100 من الشغل، من غير موديل ولا
        تنزيل ولا كاش.
        """
        self.progress = []
        self._record_progress(100, None, "Downloading the model: 100%", True)
        self.assertEqual([], self.progress, "a busy step reported the job as done")
        self._record_progress(100, None, "Done", False)
        self.assertEqual([100], self.progress, "the job's own 100 was not recorded")

    def _confidence(self, name="clip"):
        path = os.path.join(self.vc.OUT_DIR, name + ".confidence.json")
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def test_rejected_tail_stays_out_of_srt_and_signals_but_not_coverage(self):
        music = _segment(1193.0, 1198.0, "invented")
        music.no_speech_prob, music.avg_logprob = 0.703, -0.920
        speech = _segment(0.0, 5.0, "spoken")
        # ونص الملف متغطي: الحالة بتسأل عن الذيل المرفوض، وفراغ من 5 لـ1193
        # كان ثقب والحكم بيتقفل عليه قبل ما نوصل للذيل.
        middle = [_segment(start, min(start + 30.0, 1193.0), "spoken")
                  for start in range(5, 1193, 30)]
        srt_path, _, _, count = self._run(1198.0, segments=[speech] + middle + [music])
        # الوسط بقى 40 سطر متغطي، والذيل المرفوض لسه مش فيهم: العدد بقى 41.
        self.assertEqual(count, 41)
        with open(srt_path, encoding="utf-8") as handle:
            srt = handle.read()
        self.assertIn("spoken", srt)
        self.assertNotIn("invented", srt)
        confidence = self._confidence()
        # 41 سطر: الوسط المتغطي بقى 40، والذيل المرفوض لسه بره.
        self.assertEqual(confidence["total"], 41)
        self.assertEqual(confidence["segments"][0]["no_speech_prob"], 0.01)
        self.assertEqual(confidence["completeness"]["last_end"], 1198.0)
        self.assertEqual(self.statuses[-1], ("Skipped %d likely non-speech cue(s)", (1,)))

    def test_complete_transcript_returns_and_reports_100(self):
        # سطرين متلاصقين بيغطوا الملف: الحالة بتسأل عن الحكم والتقرير، والعدد
        # 2 كان على الشكل القديم اللي كان سايب فراغ في نص الملف.
        srt_path, txt_path, extras, count = self._run(
            1198.0, segments=[_segment(0.0, 599.0, "hello"),
                              _segment(599.0, 1198.0, "world")])
        self.assertTrue(os.path.exists(srt_path))
        self.assertEqual(count, 2)
        self.assertIn(100, self.progress)
        self.assertEqual(self._confidence()["completeness"]["verdict"], "ok")
        # Successful run clears its own work cache as before.
        self.assertFalse(os.path.exists(
            self.vc.saved_work_file(self.video, self.used_settings, "cache.json")))

    def test_truncated_transcript_fails_but_keeps_partial_files(self):
        with self.assertRaises(RuntimeError) as caught:
            self._run(240.0)
        # الرسالة بتقول اللي اتقاس - التغطية وطول الملف والذيل - ومش بتقول
        # سبب مش مقاس. «التفريغ وقف بدري» حكم على نية المولّد، ومفيش حاجة في
        # الخط بتشوفها: الموديل بيرجّع مدة الإدخال زي ما هي.
        said = str(caught.exception)
        self.assertIn("covers", said, "the message does not name the covered span: %r" % said)
        self.assertIn("s of a", said,
                      "the message does not name the file's length: %r" % said)
        self.assertNotIn("stopped early", said,
                         "the message still claims the generator stopped early: %r" % said)
        # Partial SRT/TXT/confidence stay for inspection...
        # الاسم بيقول إنه جزء: الملف المبتور ما بياخدش اسم ناتج جاهز
        self.assertTrue(os.path.exists(
            os.path.join(self.vc.OUT_DIR, "clip.partial.srt")))
        self.assertFalse(os.path.exists(
            os.path.join(self.vc.OUT_DIR, "clip.srt")))
        # التقرير بيتكتب جنب الترجمة الجزئية، مش جنب الاسم النهائي
        self.assertEqual(
            self._confidence("clip.partial")["completeness"]["verdict"], "truncated")
        # ...but the job never reports done and the work cache survives
        # so a retry does not re-extract the audio from scratch.
        self.assertNotIn(100, self.progress)
        self.assertTrue(os.path.exists(
            self.vc.saved_work_file(self.video, self.used_settings, "cache.json")))

    def test_suspect_tail_warns_and_still_returns(self):
        srt_path, txt_path, extras, count = self._run(1000.0)
        self.assertIn(100, self.progress)
        self.assertEqual(
            self._confidence()["completeness"]["verdict"], "suspect")
        keys = [status[0] for status in self.statuses
                if isinstance(status, tuple)]
        self.assertTrue(any(key.startswith("The transcript ends well before")
                            for key in keys))


if __name__ == "__main__":
    unittest.main()
