# -*- coding: utf-8 -*-
"""ملف بيتقتل عند السقف مش اختبار بيفشل، واللوج لازم يقول كده.

على #617 الشارد 1 بقى أحمر لأن `tests/test_layout_fit.py` اتقتل عند 160.2 ثانية
ضد سقف 160، والباقي 838 عدّى و0 فشل. اللي بيقرا اللوحة شاف «الشارد فشل»، واللي
بيفتح اللوج كان لازم يستنتج بنفسه إن ولا أسيرشن في الملف ده اتقيّم - والملف نفسه
بياخد 102.4 ثانية على جهاز فاضي، يعني جوه السقف بـ58 ثانية وبره السقف تحت أي حمل.

حاجتين، ولكل واحدة اختبارها:

1. التقرير بيقول **not evaluated** وبيسمي السقف اللي اتضرب، والصف بيفضل أحمر -
   الدمج على اختبارات ما اشتغلتش أسوأ من أحمر بيقول السبب.
2. السقف ما بيترفعش عالميًا عشان نشتري أخضر: الملف بياخد ميزانيته من قياس
   مسجّل مع سببه، في `tools/file_budgets.json`، والـworkflow بيقراها.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from childtext import run_captured  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
RUNNER = HERE / "tools" / "run_tests.py"
WORKFLOW = HERE / ".github" / "workflows" / "build-windows.yml"

SLOW = """import time


def test_that_takes_its_time():
    time.sleep(4)
"""


class AKilledFileIsNotAEvaluatedOne(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "tools").mkdir()
        (self.root / "tests").mkdir()
        shutil.copyfile(RUNNER, self.root / "tools" / "run_tests.py")
        (self.root / "tests" / "test_slow.py").write_text(SLOW, encoding="utf-8")
        for command in (["init"], ["config", "user.email", "budgets@example.invalid"],
                        ["config", "user.name", "budgets"],
                        ["config", "commit.gpgsign", "false"],
                        ["add", "-A"], ["commit", "-m", "the tree"]):
            done = run_captured(["git"] + command, cwd=str(self.root), timeout=120)
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)

    def tearDown(self):
        self._tmp.cleanup()

    def run_runner(self, *args):
        return run_captured([sys.executable, str(self.root / "tools" / "run_tests.py")]
                            + list(args), cwd=str(self.root), timeout=120)

    def test_a_killed_file_is_named_as_not_evaluated_with_the_cap_it_hit(self):
        report = self.root / "report.json"
        done = self.run_runner("--file-timeout", "1", "--report", str(report),
                               "tests/test_slow.py")
        output = done.stdout + done.stderr
        self.assertNotEqual(0, done.returncode,
                            "a shard that killed a file went green:\n%s" % output)
        self.assertIn("NOT EVALUATED", output,
                      "the kill is not named as a file that was never evaluated:\n%s"
                      % output)
        self.assertIn("tests/test_slow.py", output)
        self.assertIn("1", output)
        written = json.loads(report.read_text(encoding="utf-8"))
        self.assertIn("tests/test_slow.py",
                      [item["file"] for item in written["not_evaluated"]],
                      "the report does not name the file that was never evaluated")

    def test_a_budget_from_a_measurement_lets_the_file_finish(self):
        budgets = self.root / "budgets.json"
        budgets.write_text(json.dumps({
            "tests/test_slow.py": {"seconds": 30,
                                   "basis": "measured at 4 s on this box"}}),
            encoding="utf-8")
        report = self.root / "report.json"
        done = self.run_runner("--file-timeout", "1",
                               "--file-budgets", str(budgets),
                               "--report", str(report),
                               "tests/test_slow.py")
        output = done.stdout + done.stderr
        self.assertEqual(0, done.returncode,
                         "the file's own budget was not used:\n%s" % output)
        written = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual([], written["not_evaluated"])

    def test_the_workflow_passes_the_budgets_and_says_not_evaluated(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("--file-budgets", text,
                      "the shard never reads the per-file budgets")
        self.assertIn("not evaluated", text.lower(),
                      "the workflow never says a killed file was not evaluated")

    def test_the_killed_file_reaches_the_check_run_as_an_annotation(self):
        """الاسم لازم يوصل للـcheck run، مش للوج بس.

        الخطوة بتكتب جملتها في اللوج وفي ملخص الخطوة، والاتنين مش مقروءين للي
        عنده الشيك بس - والـannotation هي اللي بتوصل للصفحة. على #905 الشارد 4
        بقى أحمر مرتين والـcheck run قال «Process completed with exit code 1»
        وبس، والملف اللي اتقتل ماكانش فيه. الحالة دي بتمسك السطر اللي بيبعته.
        """
        text = WORKFLOW.read_text(encoding="utf-8")
        # الـannotation لازم تبقى جوّه اللوب: واحدة لكل ملف. سطر برّه اللوب
        # بيقول الشكل وبيمسك صفر ملفات، وده كان بيعدّي.
        start = text.index("foreach ($item in $data.not_evaluated)")
        # نهاية اللوب هي القوس اللي على مستواه، مش أول سطر بعديه: سطر اتحرك
        # لآخر جسم اللوب بيفضل جوّاه، والحالة كانت بتقبله.
        end = text.index("\n          }\n", start)
        loop = text[start:end]
        self.assertIn("::error file={0}", loop,
                      "the annotation is not inside the loop, so one line cannot carry "
                      "one file")
        # والرسالة لازم تقول الحد اللي اتضرب والثواني اللي عدّت، وإلا اللي
        # بيقرا الشيك بيعرف اسم الملف ومش بيعرف ليه.
        self.assertIn("per-file budget after", loop)
        self.assertIn("$item.budget", loop)
        self.assertIn("$item.seconds", loop)

    def test_the_budgets_file_records_a_basis_for_every_number(self):
        path = HERE / "tools" / "file_budgets.json"
        self.assertTrue(path.exists(), "there is no tools/file_budgets.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        for name, entry in data.items():
            if name.startswith("_"):
                continue
            self.assertIn("seconds", entry, "%s has no budget" % name)
            self.assertTrue(entry.get("basis"),
                            "%s records a number with no measurement behind it" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
