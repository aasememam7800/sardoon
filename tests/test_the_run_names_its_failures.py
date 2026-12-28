# -*- coding: utf-8 -*-
"""التشغيل بيقول أنهي تست فشل، وكم أخد، وبأي كود خرج الملف، ويسيب ملفاته.

العيب: الشظية الحمراء كانت بتطبع بلوكات تحت TOTAL بس. اللي بيقراها بيدوّر على
سطر يقول «التست ده فشل» - وما كانش فيه سطر بالاسم ولا بالوقت ولا بكود الخروج،
فالتحقيق بيبدأ من الأول كل مرة. والملفات اللي الرحلة بتكتبها (التقرير
والتوقيتات) ما كانتش بتتحفظ، فبتتمسح مع الرَينَر قبل ما حد يبص.

الحالة هنا بتعمل اللي الطلب قاله بالحرف: تست بينادي عملية تخرج بكود غير صفر،
والتشغيل بيتشغّل على شجرة مؤقتة، والسطر اللي بيتطبع لازم يكون باسم التست ووقته
وكود خروج العملية. والحالة التانية بتقرا الوركفلو نفسه وتسأل عن خطوة الحفظ.
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "tools" / "run_tests.py"

BAD = '''import subprocess
import sys
import unittest


class Bad(unittest.TestCase):
    def test_it(self):
        done = subprocess.run([sys.executable, "-c", "import sys; sys.exit(3)"])
        self.assertEqual(done.returncode, 0, "the child exited 3")
'''

SILENT = '''import os
import unittest


class Silent(unittest.TestCase):
    def test_it(self):
        # العملية بتقفل نفسها من جوه التست: مافيش نتيجة بتتكتب، وده المسار
        # اللي كان بيرجع 1 من نص اللفة قبل ما التقرير والتوقيتات يتكتبوا.
        os._exit(0)
'''

SLOW = '''import sys
import time
import unittest


class Slow(unittest.TestCase):
    def test_it(self):
        print("the child was here before the kill", flush=True)
        sys.stdout.flush()
        time.sleep(30)
'''

GOOD = '''import unittest


class Good(unittest.TestCase):
    def test_it(self):
        self.assertTrue(True)
'''


def git(cwd, *args):
    return subprocess.run(["git"] + list(args), cwd=str(cwd),
                          capture_output=True, text=True)


class TheRunNamesItsFailures(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "tools").mkdir()
        (self.root / "tests").mkdir()
        shutil.copyfile(RUNNER, self.root / "tools" / "run_tests.py")
        (self.root / "tests" / "test_bad.py").write_text(BAD, encoding="utf-8")
        (self.root / "tests" / "test_good.py").write_text(GOOD, encoding="utf-8")
        self.fake = self.root / "fakever"
        self.fake.mkdir()
        (self.fake / "sitecustomize.py").write_text(
            "import sys\nsys.version_info = (3, 11, 0, 'final', 0)\n",
            encoding="utf-8")
        git(self.root, "init")
        git(self.root, "config", "user.email", "run-names@example.invalid")
        git(self.root, "config", "user.name", "run names")
        git(self.root, "config", "commit.gpgsign", "false")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "the tree the run starts from")
        self.base = git(self.root, "rev-parse", "HEAD").stdout.strip()

    def tearDown(self):
        self._tmp.cleanup()

    def run_runner(self, *args):
        """التشغيل بيتنفّذ بنسخة ٣.١١ المعلنة، زي ما CI بيشغّله.

        المشغّل بيرفض أي نسخة أقل من 3.11 بكود 2، والمقصورة هنا 3.10 - والطفل
        اللي بيفتحه لكل ملف بيقرا النسخة برضه. فالنسخة بتتعلن في
        `sitecustomize` على مسار الاستيراد، فبتوصل للأب والطفل مع بعض، بدل ما
        الحالة تبقى skipped على الجهاز ده وتشتغل في CI.
        """
        runner = str(self.root / "tools" / "run_tests.py")
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(
            [str(self.fake), env.get("PYTHONPATH", "")]).strip(os.pathsep)
        return subprocess.run([sys.executable, runner] + list(args),
                              cwd=str(self.root), capture_output=True, text=True,
                              env=env)

    def test_a_failing_test_is_named_with_its_time_and_the_child_exit(self):
        """السطر اللي اللي بيراجع بيدوّر عليه: الاسم، والوقت، وكود الخروج."""
        result = self.run_runner("tests/test_bad.py", "--base", self.base)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        named = [line for line in result.stdout.splitlines()
                 if line.startswith("FAIL tests/test_bad.py::")]
        self.assertTrue(named,
                        "the run printed no line naming the failing test; the summary "
                        "says a count and not which test: %r" % (result.stdout[-900:],))
        self.assertRegex(named[0],
                         r"^FAIL tests/test_bad\.py::Bad\.test_it \d+\.\d\ds exit=\d+$",
                         "the line naming the failure does not carry the test, its "
                         "elapsed time and the child's exit code")

    def test_a_passing_file_prints_no_failure_line(self):
        """السطر بيتطبع للفاشل بس - وإلا بقى ضوضاء في كل شظية خضرا."""
        result = self.run_runner("tests/test_good.py", "--base", self.base)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("FAIL ", result.stdout)

    def test_a_child_that_writes_no_result_still_leaves_the_report_and_timings(self):
        """الملفات بتتكتب قبل الخروج، مش بعده: ده المسار اللي الحالة دي عنه.

        الملف اللي عملية الطفل بتاعته مشيت من غير نتيجة كان بيرجع 1 من نص اللفة،
        والكتابة كانت بعد المكان ده - فالخطوة اللي بتحفظ الملفات كانت بتلاقي
        الرف فاضي في الحالة اللي الحفظ اتعمل عشانها بالظبط.
        """
        (self.root / "tests" / "test_silent.py").write_text(SILENT, encoding="utf-8")
        result = self.run_runner("tests/test_silent.py", "--base", self.base,
                                 "--report", "run-report.json",
                                 "--timings", "run-timings.json")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("without writing a result", result.stdout,
                      "the run did not report the silent death at all: %r"
                      % (result.stdout[-900:],))
        report = self.root / "run-report.json"
        timings = self.root / "run-timings.json"
        self.assertTrue(report.exists(),
                        "the child died without a result and the report was never "
                        "written, so the upload step has nothing to upload in the one "
                        "case the row exists for; output: %r"
                        % (result.stdout[-900:],))
        self.assertTrue(timings.exists(),
                        "the child died without a result and the timings were never "
                        "written; output: %r" % (result.stdout[-900:],))
        import json
        self.assertIn("totals", json.loads(report.read_text(encoding="utf-8")),
                      "the report written on the silent-death path has no totals in it")

    def test_a_timed_out_file_shows_the_child_s_last_output(self):
        """المسار اللي بيقتل الطفل كان بيقول إنه اتقتل وبس، مش آخر ما كتبه."""
        (self.root / "tests" / "test_slow.py").write_text(SLOW, encoding="utf-8")
        result = self.run_runner("tests/test_slow.py", "--base", self.base,
                                 "--file-timeout", "3")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("TIMEOUT tests/test_slow.py", result.stdout,
                      "the file was not reported as a timeout: %r"
                      % (result.stdout[-900:],))
        problems = result.stdout.split("PROBLEM(S)")[-1]
        self.assertIn("last output from the child", problems,
                      "the timeout problem carries no tail, so the one thing the "
                      "child did say before it was killed is not in the report: %r"
                      % (problems[-900:],))
        self.assertIn("the child was here before the kill", problems,
                      "the tail on the timeout path does not carry what the child "
                      "printed: %r" % (problems[-900:],))

    def test_the_real_display_workflow_keeps_the_run_s_report(self):
        """الوركفلو كان بيشغّل ومش بيحفظ: خمس وركفلو تانية بتحفظ."""
        text = io.open(ROOT / ".github" / "workflows" / "windows-qt-tests.yml",
                       encoding="utf-8").read()
        self.assertIn("actions/upload-artifact", text,
                      "the real-display workflow uploads nothing, so a failed run's "
                      "report is gone before anyone looks at it")
        self.assertIn("run-report.json", text,
                      "the workflow uploads something, but not the report the runner "
                      "writes: it does not pass --report either")
        self.assertIn("if: always()", text,
                      "the upload runs only on success, which is the run that does "
                      "not need it")
        self.assertIn("--report run-report.json", text,
                      "the workflow never asks the runner for the report it uploads")
        self.assertIn("--timings run-timings.json", text,
                      "the workflow never asks the runner for the timings it uploads")


if __name__ == "__main__":
    unittest.main(verbosity=2)
