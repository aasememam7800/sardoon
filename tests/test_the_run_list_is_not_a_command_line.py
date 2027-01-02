# -*- coding: utf-8 -*-
"""قايمة الـruns بتكبر مع الشجرة، فمش بتعدّي على سطر الأوامر - ومش بتتقص.

الرد الكامل لـ`actions/runs` اتقاس في 1 يناير على `1d8e8373`: 100 run =
1,565,339 بايت، وسقف الوسيط الواحد على لينكس 131,072 بايت. الفحص كان بياخد
الرد كوسيط، فالـlauncher رفض التشغيل قبل أي مقارنة، والريد اللي طلع مكانش
عن الشجرة.

الحالتان: الرد الكبير بيتقري من ملف والفحص بيشتغل، والرد الكبير على سطر
الأوامر بيترفض بالاسم - مش بيتقص. وسيط متقصّش = فحص بيقرا أقل من اللي بيقول
إنه قراه.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(ROOT, "tools", "merge_tree_gate.py")


def run_list(count, filler):
    return json.dumps({
        "total_count": count,
        "workflow_runs": [{"id": index, "name": "Quality gates",
                           "head_sha": "a" * 40, "event": "pull_request",
                           "status": "completed", "conclusion": "success",
                           "note": filler}
                          for index in range(count)]})


class TheRunListIsNotACommandLine(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="run-list-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, True))

    def _gate(self, *args):
        return subprocess.run([sys.executable, GATE, *args],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=120)

    def test_a_large_run_list_is_read_from_a_file_and_the_check_runs(self):
        """قايمة 100 run زي اللي اتقاست: من ملف، الفحص بيشتغل وبيعدّها."""
        path = os.path.join(self.folder, "runs.json")
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(run_list(100, "x" * 180))
        size = os.path.getsize(path)
        self.assertGreater(size, 16384,
                           "the fixture is %d bytes, under the tool's limit, so it "
                           "does not reproduce the refusal" % size)
        done = self._gate("--run-list-file", path, "--run-list-head", "a" * 40)
        self.assertEqual(0, done.returncode,
                         "the check refused a run list it could read: %s" % done.stdout)
        self.assertEqual("100", done.stdout.strip())

    def test_a_run_list_over_the_limit_on_the_command_line_is_refused_not_shortened(self):
        """رد فوق السقف على سطر الأوامر: رفض بالاسم، ومفيش قص.

        الحجم هنا 17 KB: فوق سقف الأداة (16 KiB) وتحت سقف المنصتين، فالأداة
        بتستلم الوسيط وبترفضه بنفسها على لينكس وويندوز. الوسيط 20 KB اللي
        الحالة القديمة كانت بترميه بيتقتل على ويندوز قبل ما الأداة تشتغل
        (`WinError 206`)، فالحالة كانت بتقيس المنصة مش الرفض.
        """
        big = run_list(9, "x" * 1900)
        size = len(big.encode("utf-8"))
        self.assertGreater(size, 16384, "the fixture is under the tool's limit: %d" % size)
        self.assertLess(size, 32767, "the fixture would not survive a Windows command line: %d"
                        % size)
        done = self._gate("--run-list-check", big, "--run-list-head", "a" * 40)
        self.assertNotEqual(0, done.returncode,
                            "an oversized argument was accepted")
        self.assertIn("--run-list-file", done.stdout,
                      "the refusal does not say how to pass it: %s" % done.stdout)
        self.assertIn("nothing is shortened here", done.stdout,
                      "the refusal does not say the response was not shortened: %s"
                      % done.stdout)

    def test_the_limit_is_refused_in_process_at_a_size_no_command_line_could_hold(self):
        """نفس السقف عند 20 KB: الرفض بيتقال جوه العملية، مش من الـlauncher.

        الرد اللي الحالة دي بتقيسه هو رد حقيقي كبر لحد ما سطر الأوامر نفسه
        بقى مستحيل - على ويندوز `WinError 206`، وعلى لينكس `argument list too
        long`. الدالة هي اللي بترفض، فالحالة بتقيسها في العملية: نفس الرسالة،
        نفس السقف، ومن غير ما تعتمد على أقصى طول سطر عند المنصة اللي بتشغّل.
        """
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import merge_tree_gate as gate
        big = run_list(100, "x" * 180)
        self.assertGreater(len(big.encode("utf-8")), gate.RUN_LIST_ARGUMENT_LIMIT,
                           "the fixture does not exceed the limit")
        problem = gate.run_list_argument_problem(big)
        self.assertIn("--run-list-file", problem,
                      "the refusal does not say how to pass it: %r" % (problem,))
        self.assertIn("nothing is shortened here", problem,
                      "the refusal does not say the response was not shortened: %r"
                      % (problem,))
        self.assertEqual("", gate.run_list_argument_problem(run_list(3, "x")),
                         "a small response was refused")

    def test_a_short_run_list_still_works_on_the_command_line(self):
        """الرد الصغير: زي ما كان - التغيير ما بيكسرش النداء القديم."""
        done = self._gate("--run-list-check", run_list(3, "x"),
                          "--run-list-head", "a" * 40)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertEqual("3", done.stdout.strip())


if __name__ == "__main__":
    unittest.main()
