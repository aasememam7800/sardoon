# -*- coding: utf-8 -*-
"""محاولتين ورا بعض: إشارة كل سطر تفضل على سطرها، مش على اللي بعده.

العيب: الحلقة كانت بتعمل `saving.keep(row)` وبعدها `signals.append(signal)`،
فالحفظ الدوري اللي جوه `keep` بيكتب ٢٠ سطر و١٩ إشارة. المحاولة اللي بعدها
بتقرا الـ١٩ وتحطهم على الأول (أو تزوّد None في الأول)، فكل إشارة بتقعد على
السطر اللي بعده - تقرير الثقة بيتكلم عن سطور محدش قاسها، والقياس اللي اتعمل
بيتقال على غيره.

الإشارة هنا بتشيل رقم سطرها (avg_logprob = -0.01 * (رقم السطر + 1))، فالإشارة
اللي على السطر الغلط بتتشاف من غير ما نفتح التقرير.
"""
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import engine        # noqa: E402
import resume_marker  # noqa: E402
import video_clean as vc  # noqa: E402

STEP = 1.0
MARK = 0.01


def segment(number, start=None, end=None):
    """مقطع بيحمل رقمه في avg_logprob، فالإشارة اللي في المكان الغلط تتشاف."""
    start = number * STEP if start is None else start
    return types.SimpleNamespace(start=start, end=start + STEP, text="line %d" % number,
                                 no_speech_prob=0.05, avg_logprob=-MARK * (number + 1),
                                 compression_ratio=1.1)


def number_in(signal, text):
    """رقم السطر من إشارته، ومن نصه، عشان نقارن الاتنين."""
    from_text = int(str(text).split()[-1])
    if not isinstance(signal, dict) or signal.get("avg_logprob") is None:
        return None
    return int(round(-float(signal["avg_logprob"]) / MARK)) - 1, from_text


class FakeTranscriber(object):
    def __init__(self, plan, stop_after=None, duration=90.0):
        self.plan = list(plan)
        self.stop_after = stop_after
        self.duration = duration
        self.calls = []

    def transcribe(self, path, **kwargs):
        self.calls.append((path, dict(kwargs)))
        return self._generator(), types.SimpleNamespace(
            duration=self.duration, duration_after_vad=self.duration,
            language="en", language_probability=0.9)

    def _generator(self):
        for index, item in enumerate(self.plan):
            if self.stop_after is not None and index >= self.stop_after:
                raise RuntimeError("the decoder died at %.1f s" % item.start)
            yield item


class ASecondInterruptionKeepsItsSignals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.video = os.path.join(self.root, "long.wav")
        with open(self.video, "wb") as handle:
            handle.write(b"input")
        self.work = os.path.join(self.root, "work")
        self.out = os.path.join(self.root, "out")
        self.settings = dict(quality="small", device="cpu", language="en",
                             word_times=True, denoise=False, demucs=False,
                             clean_video=False, skip_silence=False,
                             model_by_language=False, timing="fast")
        self.model = None
        self.slices = []

        patcher = mock.patch.multiple(
            vc, WORK_DIR=self.work, OUT_DIR=self.out,
            RUN_LOG=os.path.join(self.root, "run.log"),
            tool_path=lambda name: name,
            probe_audio_offset=lambda path: (0, "test"),
            probe_video=lambda path: (0, "00:01:30"),
            has_video_stream=lambda path: False,
            run_cmd=lambda *args, **kwargs: None)
        patcher.start()
        self.addCleanup(patcher.stop)

        whisper = types.ModuleType("faster_whisper")
        whisper.WhisperModel = self._model
        patcher = mock.patch.dict(sys.modules, {"faster_whisper": whisper})
        patcher.start()
        self.addCleanup(patcher.stop)

        patcher = mock.patch.object(vc.qc, "slice_audio", self._slice)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(vc.qc, "model_speech_seconds", return_value=0.0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _model(self, *args, **kwargs):
        return self.model

    def _slice(self, path, start, end, ffmpeg=None):
        self.slices.append((start, end))
        folder = os.path.join(self.root, "slice-folder-%d" % len(self.slices))
        os.makedirs(folder)
        vc.qc.register_slice_folder(folder)
        clip = os.path.join(folder, "slice.wav")
        with open(clip, "wb") as handle:
            handle.write(b"slice")
        return folder, clip

    def _run(self, model):
        self.model = model
        return engine.process_one(self.video, dict(self.settings), engine.new_job(),
                                  lambda *args: None, lambda *args: None)

    def _marker(self):
        return resume_marker.read(self.work, self.video)

    def _check_the_marker(self, when):
        marker = self._marker()
        rows = resume_marker.rows(marker)
        signals = resume_marker.signals(marker)
        self.assertTrue(rows, "no rows survived %s" % when)
        self.assertEqual(len(rows), len(signals),
                         "%s: %d row(s) and %d signal(s) were kept, so a signal sits on "
                         "the row after the one it measured" % (when, len(rows), len(signals)))
        for index, (row, signal) in enumerate(zip(rows, signals)):
            pair = number_in(signal, row[2])
            self.assertIsNotNone(pair, "%s: row %d was kept without its measurement" % (when, index))
            measured, written = pair
            self.assertEqual(measured, written,
                             "%s: row %d says %r but carries the signal measured for line %d"
                             % (when, index, row[2], measured))
        return rows

    def test_a_marker_with_fewer_signals_than_rows_is_not_shifted(self):
        """علامة قديمة اتكتبت قبل الإشارات: اللي فيها يفضل على سطره، والباقي «مش مقاس»."""
        rows = [(0.0, 1.0, "line 0"), (1.0, 2.0, "line 1"), (2.0, 3.0, "line 2")]
        measured = [{"avg_logprob": -MARK, "no_speech_prob": 0.1, "compression_ratio": 1.1},
                    {"avg_logprob": -2 * MARK, "no_speech_prob": 0.1, "compression_ratio": 1.1}]
        saving = vc._SavingSegments([], self.video, self.settings,
                                    saved_rows=rows, saved_signals=measured)
        self.assertEqual(3, len(saving.signals), "the signals and the rows are not the same length")
        self.assertEqual(measured[0], saving.signals[0],
                         "the first saved signal did not stay on the first row")
        self.assertEqual(measured[1], saving.signals[1],
                         "the saved signals were shifted onto later rows")
        self.assertIsNone(saving.signals[2], "a row nobody measured came back as measured")

        more = vc._SavingSegments([], self.video, self.settings, saved_rows=rows[:1],
                                  saved_signals=measured + measured)
        self.assertEqual(1, len(more.signals),
                         "a signal with no row was carried onto a row that has its own")

    def test_a_signal_stays_on_its_row_across_two_interruptions(self):
        first = FakeTranscriber([segment(number) for number in range(60)], stop_after=20)
        with self.assertRaises(RuntimeError):
            self._run(first)
        saved = self._check_the_marker("the first interruption")
        self.assertEqual(20, len(saved), "the first attempt did not keep the 20 lines it made")

        # المحاولة التانية: بترجع من آخر سطر محفوظ، وبتقع تاني بعد ٢٠ سطر
        resume_from = int(str(saved[-1][2]).split()[-1]) + 1
        # أوقات المقطع نسبة لأول القص، والقص بيبدأ قبل آخر سطر محفوظ بالتراكب،
        # فبنزحزح بنفس اللي الكود بيزحزح بيه
        second = FakeTranscriber(
            [segment(number,
                     start=(number - resume_from) * STEP + vc.CHECKPOINT_OVERLAP,
                     end=(number - resume_from) * STEP + vc.CHECKPOINT_OVERLAP + STEP)
             for number in range(resume_from, 60)],
            stop_after=20, duration=60.0)
        with self.assertRaises(RuntimeError):
            self._run(second)
        again = self._check_the_marker("the second interruption")
        self.assertGreater(len(again), len(saved),
                           "the second attempt added nothing to the checkpoint")

        # المحاولة التالتة: بتخلص الملف
        start_at = int(str(again[-1][2]).split()[-1]) + 1
        third = FakeTranscriber(
            [segment(number,
                     start=(number - start_at) * STEP + vc.CHECKPOINT_OVERLAP,
                     end=(number - start_at) * STEP + vc.CHECKPOINT_OVERLAP + STEP)
             for number in range(start_at, 60)], duration=60.0)
        srt, _txt, _extras, rows = self._run(third)
        self.assertEqual(60, rows, "the finished file does not hold every line")

        with open(os.path.splitext(srt)[0] + ".confidence.json", encoding="utf-8") as handle:
            report = json.load(handle)
        self.assertEqual(0, report["unmeasured"],
                         "the report has rows nobody measured: %d" % report["unmeasured"])
        for index, entry in enumerate(report["segments"]):
            measured = int(round(-float(entry["avg_logprob"]) / MARK)) - 1
            self.assertEqual(index, measured,
                             "the report puts the measurement of line %d on line %d"
                             % (measured, index))


if __name__ == "__main__":
    unittest.main()
