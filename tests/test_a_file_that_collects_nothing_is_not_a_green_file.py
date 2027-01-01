# -*- coding: utf-8 -*-
"""ملف اختبار بيتفتح وما بيجمعش ولا حالة كان بيعدّي، والجولة كانت بتقول إنه اشتغل.

الفرق بين ملف ناجح وملف فاضي هو الفرق بين «أخضر» و«أخضر على حاجة مش موجودة».
الحالة دي بتقيس الرفض على أداة التشغيل نفسها: ملف مؤقت بيتفتح، بيتجمع، وما
فيهوش حالة - والجولة لازم تفشل وتسمّيه.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(ROOT, "tools", "run_tests.py")


class AFileThatCollectsNothingIsNotGreen(unittest.TestCase):
    def run_the_runner(self, body):
        folder = tempfile.mkdtemp(prefix="empty-file-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "test_nothing_here.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(body)
        finished = subprocess.run([sys.executable, RUNNER, path],
                                  capture_output=True, text=True,
                                  cwd=ROOT)
        return finished.returncode, finished.stdout + finished.stderr

    def test_a_file_with_no_case_fails_the_run_and_is_named(self):
        code, output = self.run_the_runner(
            "# -*- coding: utf-8 -*-\n\ndef helper():\n    return 1\n")
        self.assertNotEqual(0, code,
                            "a file that collects nothing passed the run:\n%s" % output)
        self.assertIn("test_nothing_here.py", output)
        self.assertIn("collected no tests at all", output)

    def test_a_file_with_one_case_still_passes(self):
        code, output = self.run_the_runner(
            "import unittest\n\n\nclass T(unittest.TestCase):\n"
            "    def test_a(self):\n        pass\n")
        self.assertEqual(0, code, output)


if __name__ == "__main__":
    unittest.main()
