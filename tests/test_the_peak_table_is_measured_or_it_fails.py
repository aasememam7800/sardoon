# -*- coding: utf-8 -*-
"""الجدول بيتكتب بأرقام مقاسة، أو التشغيل بيفشل - مش عمود فيه None.

`compare_models.py` بيقيس على Windows بمادة صوتية خاصة، والجدول لسه بيقول
"peak None MB" لحد النهارده. الحالة دي بتقيس الحاجة اللي الملف ده موجود عشانها:
السطر اللي بيتطبع لكل موديل، والقرار اللي بيخلّي تشغيلًا بأرقام ناقصة يفشل.
"""
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = importlib.util.spec_from_file_location(
    "peak_memory", os.path.join(ROOT, "tests", "asr-eval", "peak_memory.py"))
peak_memory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(peak_memory)


class TheNumberIsTheProcessesOwnHighWaterMark(unittest.TestCase):
    def test_the_high_water_mark_is_read_from_the_status_text(self):
        text = "Name:\tpython3\nVmPeak:\t 2000000 kB\nVmHWM:\t 632832 kB\nVmRSS:\t 400000 kB\n"
        self.assertEqual(618, peak_memory.peak_mb_from_status(text))

    def test_a_status_without_the_line_is_not_zero(self):
        self.assertIsNone(peak_memory.peak_mb_from_status("Name:\tpython3\n"))
        self.assertIsNone(peak_memory.peak_mb_from_status(""))
        self.assertIsNone(peak_memory.peak_mb_from_status(None))


class TheTableSaysWhatWasMeasured(unittest.TestCase):
    def row(self, **overrides):
        data = {"model": "medium", "clip_seconds": 25.0, "wall_seconds": 14.3,
                "peak_mb": 1589}
        data.update(overrides)
        return data

    def test_a_measured_row_prints_all_four_columns_in_order(self):
        self.assertEqual("medium, 25.0, 14.3, 1589",
                         peak_memory.table_line(self.row()))

    def test_an_unmeasured_row_prints_none_and_is_named(self):
        row = self.row(model="large-v3", peak_mb=None)
        self.assertEqual("large-v3, 25.0, 14.3, None", peak_memory.table_line(row))
        self.assertEqual(["large-v3"], peak_memory.missing_peaks([self.row(), row]))

    def test_the_run_fails_when_any_peak_is_missing(self):
        self.assertEqual(0, peak_memory.exit_code([self.row()]))
        self.assertEqual(1, peak_memory.exit_code([self.row(), self.row(peak_mb=None)]),
                         "a table with a None in it exited zero")

    def test_a_child_that_died_still_reports_the_models_row(self):
        row = peak_memory.run_one_in_child("no-such-model-xyz", "/dev/null")
        self.assertEqual("no-such-model-xyz", row["model"])
        self.assertIsNone(row["peak_mb"], row)
        self.assertTrue(row.get("reason"),
                        "the child failed and its reason was thrown away")
        self.assertIn("Traceback", row["reason"],
                      "only one line of the child's stderr was kept, so the diagnosis "
                      "is a guess: %r" % (row["reason"],))


class TheRunFailsWhenTheTableIsNones(unittest.TestCase):
    """القرار لازم يكون موصولًا بالخروج، مش مكتوبًا في دالة حد بينادي عليها."""

    def run_main(self, peak):
        rows = [{"model": name, "clip_seconds": 0.0, "wall_seconds": 0.0, "peak_mb": peak}
                for name in ("small", "medium")]
        with tempfile.NamedTemporaryFile(suffix=".wav") as media:
            with mock.patch.object(peak_memory, "run_one_in_child",
                                   side_effect=lambda name, path: rows[("small", "medium").index(name)]):
                return peak_memory.main(["--media", media.name,
                                         "--models", "small", "medium"])

    def test_main_exits_non_zero_when_a_model_measured_nothing(self):
        self.assertEqual(1, self.run_main(None),
                         "a table of Nones exited zero, so nothing downstream can see it")

    def test_main_exits_zero_when_every_model_has_a_number(self):
        self.assertEqual(0, self.run_main(1589))


class TheWorkflowIsOneJobOnOneRunner(unittest.TestCase):
    def setUp(self):
        path = os.path.join(ROOT, ".github", "workflows", "asr-peak-memory.yml")
        with open(path, encoding="utf-8") as handle:
            self.text = handle.read()

    def test_it_is_one_job_on_ubuntu_latest(self):
        self.assertIn("runs-on: ubuntu-latest", self.text)
        self.assertEqual(1, self.text.count("\n  peak-memory:"),
                         "the workflow grew a second job")

    def test_it_runs_the_measurement_for_the_three_models(self):
        self.assertIn("tests/asr-eval/peak_memory.py --media clip.wav", self.text)
        self.assertIn("--models small medium large-v3", self.text)

    def test_it_uploads_the_table_even_when_a_model_could_not_be_measured(self):
        self.assertIn("if: always()", self.text)

    def test_a_none_table_fails_the_job(self):
        """الأنبوبة بتاخد حالة tee، فمن غير pipefail الجدول الكله None بيبقى أخضر."""
        self.assertIn("set -o pipefail", self.text,
                      "the step pipes the measurement into tee without pipefail, so the "
                      "module's non-zero exit is discarded and a None table is a green job")

    def test_the_decoder_versions_are_pinned_and_printed(self):
        self.assertIn("faster-whisper==1.2.1", self.text)
        self.assertIn("ctranslate2==4.9.3", self.text)
        self.assertIn("faster_whisper.__version__", self.text)
        self.assertIn("av==18.1.1", self.text,
                      "av is unpinned: faster-whisper 1.2.1 calls av.open with "
                      "metadata_errors, which av 19 removed, so the decoder cannot open "
                      "the clip at all")
        self.assertIn("huggingface-hub==2.8.0", self.text,
                      "the loader is unpinned, and an unpinned loader is what made every "
                      "model fail to load with a TypeError instead of measuring")

    def test_the_older_measurement_workflow_pins_the_loader_too(self):
        """نفس التثبيت في مسار القياس القديم، لأنه كان هيفشل بنفس السبب النهارده."""
        path = os.path.join(ROOT, ".github", "workflows", "asr-eval-models.yml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("huggingface_hub==2.8.0", text)
        self.assertIn("av==18.1.1", text)

    def test_the_clip_is_filled_with_speech_rather_than_capped(self):
        """`-t 25` على تسجيل خمس ثواني بيسيب خمس ثواني، والرقم بيتقري كأنه 25."""
        self.assertIn("-stream_loop", self.text)


if __name__ == "__main__":
    unittest.main()
