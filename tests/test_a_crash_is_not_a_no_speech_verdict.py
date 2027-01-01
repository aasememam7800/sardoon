# -*- coding: utf-8 -*-
"""انهيار في الفتح مش حكم على المحتوى، والاختبار لازم يقول الفرق.

المقاس على main 1 يناير: خمس حالات في `asr_no_speech_e2e` كانت بتحمر والسبب
المكتوب جنب كل واحدة `open() got an unexpected keyword argument
'metadata_errors'` - يعني الملف ما اتفتحش أصلاً. الحكم اللي بيقوله الاختبار
(«لقى كلام») كان غلط، والانهيار فضل مستخبي وراه من 15:49Z.

الحالتين هنا: العامل بيسجّل نوع الاستثناء مع التفاصيل، والـe2e بيفرّق بيه
بين انهيار وحكم - والحالتين لسه بتحمر، بس بتقول السبب الحقيقي.
"""
import contextlib
import io
import os
import pathlib
import sys
import shutil
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from asr_no_speech_e2e import crash_rows  # noqa: E402


class ACrashIsNotAVerdict(unittest.TestCase):
    def test_a_row_that_carries_an_exception_is_a_crash(self):
        failed = [("/tmp/bed.wav",
                   "open() got an unexpected keyword argument 'metadata_errors'",
                   {"error": "TypeError"})]
        self.assertEqual(failed, crash_rows(failed))

    def test_a_row_with_no_exception_is_a_verdict_and_not_a_crash(self):
        failed = [("/tmp/bed.wav", "speech was found in a music-only file", {})]
        self.assertEqual([], crash_rows(failed))

    def test_a_partial_transcript_alone_does_not_make_it_a_crash(self):
        failed = [("/tmp/bed.wav", "the engine stopped", {"partial_srt": "/tmp/bed.srt"})]
        self.assertEqual([], crash_rows(failed))

    def test_the_crash_is_still_a_failure_and_says_which_exception(self):
        """الانهيار لسه فشل: الحالة ما بقتش نجاح، بس السبب بقى مقروء."""
        failed = [("/tmp/bed.wav", "the file could not be read", {"error": "TypeError"})]
        rows = crash_rows(failed)
        self.assertTrue(rows, "a crash must still fail the case")
        self.assertIn("TypeError", repr(rows))


class TheWorkerCarriesTheException(unittest.TestCase):
    def test_the_failure_details_name_the_exception_that_stopped_the_file(self):
        import tempfile
        from unittest import mock
        import engine as engine_module
        from subflow_qt.worker import TranscribeWorker

        root = tempfile.mkdtemp(prefix="crash-row")
        video = os.path.join(root, "bed.wav")
        with open(video, "wb") as handle:
            handle.write(b"RIFF")
        failed = []
        worker = TranscribeWorker(engine_module, [video], {})
        worker.file_failed.connect(lambda *args: failed.append(args))
        with mock.patch.object(engine_module, "process_one",
                               side_effect=TypeError("open() got an unexpected keyword argument")):
            worker.run()
        self.assertEqual(1, len(failed), "the file was not reported failed: %r" % (failed,))
        self.assertEqual("TypeError", failed[0][2].get("error"),
                         "the details do not say which exception stopped it")
        self.assertEqual([failed[0]], crash_rows(failed))


class TheCallSiteRefusesACrash(unittest.TestCase):
    """الحالة اللي بتتنادى في المكان اللي بيستخدمه الـe2e، بقايمة جاهزة.

    قبل كده كان الفحص مكتوب جوه `_assert_no_speech` بعد تشغيل الدفعة، فحذفه
    ما كانش بيحمّر حاجة: الـe2e محتاج fixtures وموديل، فالسويت ما بتشتغلش
    هنا أصلاً. الحالة دي بتوصل لنفس السطر من غير أي منهما.
    """

    def instance(self):
        from asr_no_speech_e2e import NoSpeechPipelineTests
        return NoSpeechPipelineTests("test_credits_skip_automatic_arabic_translation")

    def test_a_crash_row_raises_with_the_crash_message_and_the_exception(self):
        case = self.instance()
        crashed = [("/tmp/bed.wav",
                    "open() got an unexpected keyword argument 'metadata_errors'",
                    {"error": "TypeError"})]
        with self.assertRaises(AssertionError) as caught:
            case._assert_no_speech(failed=crashed)
        self.assertIn("this is a crash, not speech", str(caught.exception))
        self.assertIn("TypeError", str(caught.exception))

    def test_an_empty_failure_list_passes_so_the_case_cannot_pass_by_failing_everything(self):
        case = self.instance()
        self.assertIsNone(case._assert_no_speech(failed=[]))

    def test_a_plain_verdict_still_fails_the_old_way(self):
        case = self.instance()
        verdict = [("/tmp/bed.wav", "speech was found in a music-only file", {})]
        with self.assertRaises(AssertionError) as caught:
            case._assert_no_speech(failed=verdict)
        self.assertNotIn("this is a crash, not speech", str(caught.exception))


class TheAcceptanceFallbackReadsOnlyCompletenessStops(unittest.TestCase):
    """الفرع اللي بيقرا الملف الجزئي مش بيبلع وقفة تانية.

    حالة السوق في `asr_no_speech_e2e` بتقبل وقفة الاكتمال وبتقرا الملف اللي
    اتحفظ، وأي وقفة تانية المفروض تطلع زي ما هي. الملف ده مش `test_*.py`،
    فالشظايا مش بتجمعه - يعني الجملة دي كانت مكتوبة من غير حاجة بتحمر لو بقت
    غلط، وهي الفرع اللي بيقرر إذا كان فشل حقيقي بيتبلع.
    """

    def instance(self):
        from asr_no_speech_e2e import NoSpeechPipelineTests
        return NoSpeechPipelineTests("test_acceptance_noisy_market_keeps_real_arabic_speech")

    def test_a_refusal_that_is_not_a_completeness_stop_comes_out_as_itself(self):
        case = self.instance()
        case.out = pathlib.Path(self.home) / "out"
        case.out.mkdir(parents=True, exist_ok=True)
        boom = RuntimeError("the model failed to load")
        with mock.patch.object(case, "_run", side_effect=boom):
            with self.assertRaises(RuntimeError) as caught:
                case.test_acceptance_noisy_market_keeps_real_arabic_speech()
        self.assertIs(caught.exception, boom,
                      "the case swallowed a refusal that was not a completeness stop")

    def test_the_acceptance_case_says_which_branch_it_took(self):
        """السطر اللي بيقول الحالة مشيت ولا وقفت لازم يتطبع، والا السؤال بيضيع.

        الحالة بتقبل الحالتين، فثقب على مسار ديموكس كان بيعدّي كنجاح من غير ما
        حد يشوفه. السطر ده هو اللي بيخلي اللوج يقول أي فرع اتمشى - والحالة دي
        بتحمر لو السطر اتشال.
        """
        case = self.instance()
        case.out = pathlib.Path(self.home) / "out"
        case.out.mkdir(parents=True, exist_ok=True)
        stopped = RuntimeError(
            "The transcript has a hole between 25.3 s and 28.6 s of a 28.0 s file: "
            "there is speech there that was not transcribed.")
        case.vc = types.SimpleNamespace(LAST_DETECTED="ar")
        case.subtitles = types.SimpleNamespace(read_subs=lambda path: [1])
        saved = case.out / "acceptance-noise.partial.srt"
        saved.write_text("1\n00:00:00,000 --> 00:00:01,000\nمرحبا\n", encoding="utf-8")
        buffer = io.StringIO()
        with mock.patch.object(case, "_run", side_effect=stopped):
            with contextlib.redirect_stdout(buffer):
                case.test_acceptance_noisy_market_keeps_real_arabic_speech()
        self.assertIn("acceptance-noise.mp4: stopped, hole", buffer.getvalue(),
                      "the case did not say which branch it took: %r" % buffer.getvalue())

    def test_the_acceptance_case_says_completed_when_it_completes(self):
        case = self.instance()
        case.out = pathlib.Path(self.home) / "out"
        case.out.mkdir(parents=True, exist_ok=True)
        srt = case.out / "acceptance-noise.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nمرحبا\n", encoding="utf-8")
        case.vc = types.SimpleNamespace(LAST_DETECTED="ar")
        case.subtitles = types.SimpleNamespace(read_subs=lambda path: [1])
        buffer = io.StringIO()
        with mock.patch.object(case, "_run", return_value=(str(srt), None, None, 1, None, None)):
            with contextlib.redirect_stdout(buffer):
                case.test_acceptance_noisy_market_keeps_real_arabic_speech()
        self.assertIn("acceptance-noise.mp4: completed", buffer.getvalue())

    def test_a_completeness_stop_is_read_from_the_saved_file(self):
        case = self.instance()
        case.out = pathlib.Path(self.home) / "out"
        case.out.mkdir(parents=True, exist_ok=True)
        saved = os.path.join(case.out, "acceptance-noise.partial.srt")
        io.open(saved, "w", encoding="utf-8").write(
            "1\n00:00:00,000 --> 00:00:01,000\nمرحبا\n")
        stopped = RuntimeError(
            "The transcript has a hole between 25.3 s and 28.6 s of a 28.0 s file: "
            "there is speech there that was not transcribed.")
        case.vc = types.SimpleNamespace(LAST_DETECTED="ar")
        case.subtitles = types.SimpleNamespace(read_subs=lambda path: [1])
        with mock.patch.object(case, "_run", side_effect=stopped):
            case.test_acceptance_noisy_market_keeps_real_arabic_speech()

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="acceptance-fallback-")
        self.addCleanup(shutil.rmtree, self.home, True)


if __name__ == "__main__":
    unittest.main()
