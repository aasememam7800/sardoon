# -*- coding: utf-8 -*-
"""ملف كل حالاته متخطّية بسبب مسجّل: مش رفض، لكنه بيتقال بالاسم والسبب.

`EXPLICIT_SKIPS` موجود عشان التخطي يبقى قرارًا بسبب، فتحويله لرفض بيعاقب
الحاجة اللي القايمة اتعملت عشانها. اللي مرفوض هو الملف اللي ما بيقولش حاجة
(حالته في `test_a_file_that_collects_nothing_is_not_a_green_file.py`)؛ واللي
بيقول «مفيش، بقرار، والسبب كذا» بيتعدّى - بشرط إن الملخص يعدّه ويسمّيه، وإلا
«كل ملف اشتغل» جملة صحيحة بتضلّل.

الحالة بتزرع التخطي في قايمة الـrunner نفسها في العملية دي، وبتشيله بعدها:
مفيش متغير بيئة بيوسّع القايمة اللي بتقرر إيه تخطٍّ مسجّل، لأن ده باب خلفي
بيخلّي أخضر مكوَّن مش مكسوب.
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import run_tests  # noqa: E402

BODY = ("import unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n        self.skipTest('waiting on a device')\n")


class AFileThatRanNothingIsNamed(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ran-nothing-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.path = os.path.join(self.folder, "test_ran_nothing.py")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(BODY)
        self.identifier = self.path + "::T.test_a"

    def run_the_runner(self, sanctioned):
        original = dict(run_tests.EXPLICIT_SKIPS)
        try:
            if sanctioned:
                run_tests.EXPLICIT_SKIPS[self.identifier] = "waiting on a device"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = run_tests.main([self.path])
            return code, out.getvalue()
        finally:
            run_tests.EXPLICIT_SKIPS.clear()
            run_tests.EXPLICIT_SKIPS.update(original)

    def test_a_sanctioned_skip_passes_and_the_file_is_named(self):
        code, output = self.run_the_runner(sanctioned=True)
        self.assertEqual(0, code, output)
        self.assertIn("FILES ran_nothing=1", output,
                      "a file that ran nothing was not counted in the summary:\n%s"
                      % output)
        self.assertIn("test_ran_nothing.py", output)
        self.assertIn("waiting on a device", output,
                      "the sanctioned reason was not printed beside the file:\n%s"
                      % output)

    def test_an_unsanctioned_skip_is_still_a_failure(self):
        code, output = self.run_the_runner(sanctioned=False)
        self.assertNotEqual(0, code, output)
        self.assertIn("UNEXPLAINED SKIP", output)


if __name__ == "__main__":
    unittest.main()
