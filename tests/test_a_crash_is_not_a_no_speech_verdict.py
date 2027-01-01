# -*- coding: utf-8 -*-
"""انهيار في الفتح مش حكم على المحتوى، والاختبار لازم يقول الفرق.

المقاس على main 1 يناير: خمس حالات في `asr_no_speech_e2e` كانت بتحمر والسبب
المكتوب جنب كل واحدة `open() got an unexpected keyword argument
'metadata_errors'` - يعني الملف ما اتفتحش أصلاً. الحكم اللي بيقوله الاختبار
(«لقى كلام») كان غلط، والانهيار فضل مستخبي وراه من 15:49Z.

الحالتين هنا: العامل بيسجّل نوع الاستثناء مع التفاصيل، والـe2e بيفرّق بيه
بين انهيار وحكم - والحالتين لسه بتحمر، بس بتقول السبب الحقيقي.
"""
import os
import sys
import unittest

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


if __name__ == "__main__":
    unittest.main()
