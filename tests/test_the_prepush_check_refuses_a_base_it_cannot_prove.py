# -*- coding: utf-8 -*-
"""الفحص اللي بيسبق الدفع بيرفض أساسًا ما يقدرش يثبته.

العيب اللي الاختبار ده بيمسكه: `prepush_check.py` كان بيقارن الشجرة بالأساس
اللي بياخده، وعمره ما سأل إذا كان الأساس ده موجود في النسخة اللي بندفع منها،
ولا إذا كان سلف للـHEAD اللي بندفع. أساس مش موجود معناها إن `git ls-tree`
بيرجع فاضي، فالفحص بيقول «صفر أسماء ضايعة» وهو ما قراش حاجة خالص - وده اللي
حصل في 29 ديسمبر على شجرة الـclone ما كانش فيها الـtip. وأساس مش سلف معناه إن
الـhead مبني على شجرة تانية، فالفرق اللي بيتقاس مش فرق التغيير.

الحالتين بيتقاسوا على مستودع مؤقت حقيقي، والرفض بيتقاس بالكلام اللي بيوصل
لللي بيدفع: رسالة بتسمّي الأساس وبتقول هو ناقص ليه. والاختبار التالت بيحرس
العكس - أساس سليم ما بيترفضش - عشان الحارس ما يبقاش رفض لكل حاجة.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "tools", "prepush_check.py")

MISSING = "does not have the base"
NOT_ANCESTOR = "is not an ancestor of HEAD"

TEST_FILE = """import unittest


class AThing(unittest.TestCase):
    def test_one(self):
        pass
"""


def stage_tools(repo):
    """ينقل مجلد `tools/` الحقيقي كله، مش قائمة أسماء مكتوبة بإيد."""
    shutil.copytree(os.path.join(ROOT, "tools"), os.path.join(repo, "tools"),
                    ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=prepush", "-c", "user.email=prepush@example.invalid"]
        + list(args),
        cwd=cwd, capture_output=True, text=True)


class ABaseTheCheckCannotProveIsRefused(unittest.TestCase):
    """مستودع فيه أساس حقيقي، ورأس مبني عليه، وفرع تاني مش سلف."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.repo = self._dir.name
        git(self.repo, "init", "-q")
        os.makedirs(os.path.join(self.repo, "tests"))
        os.makedirs(os.path.join(self.repo, "tools"))
        with open(os.path.join(self.repo, "tools", "test_removals.json"), "w",
                  encoding="utf-8") as handle:
            handle.write("{}")
        with open(os.path.join(self.repo, "tests", "test_a.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the base")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        self.branch = git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

        with open(os.path.join(self.repo, "tests", "test_b.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the head")

        # فرع تاني مالوش علاقة بالـHEAD: الأساس موجود في النسخة، بس مش سلف.
        git(self.repo, "checkout", "-q", "--orphan", "side")
        with open(os.path.join(self.repo, "tests", "test_side.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "a tree of its own")
        self.side = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        git(self.repo, "checkout", "-q", self.branch)

    def run_check(self, base):
        return subprocess.run([sys.executable, SCRIPT, base, self.repo],
                              capture_output=True, text=True)

    def test_a_base_the_clone_does_not_have_is_refused(self):
        absent = "0" * 40
        result = self.run_check(absent)
        self.assertNotEqual(result.returncode, 0,
                            "a base this clone does not have passed the check:\n%s"
                            % (result.stdout,))
        self.assertIn(MISSING, result.stderr,
                      "the refusal did not say the base is missing:\n%s" % (result.stderr,))
        self.assertIn(absent, result.stderr,
                      "the refusal did not name the base it refused:\n%s" % (result.stderr,))

    def test_a_base_that_is_not_an_ancestor_is_refused(self):
        result = self.run_check(self.side)
        self.assertNotEqual(result.returncode, 0,
                            "a base that is not behind this head passed the check:\n%s"
                            % (result.stdout,))
        self.assertIn(NOT_ANCESTOR, result.stderr,
                      "the refusal did not say the head is not built on that tree:\n%s"
                      % (result.stderr,))
        self.assertIn(self.side, result.stderr,
                      "the refusal did not name the base it refused:\n%s" % (result.stderr,))

    def test_a_base_that_is_behind_the_head_is_not_refused(self):
        # المستودع المؤقت مالوش `tools/rule_coverage.py`، فالفحص هيفشل في آخر
        # خطوة - اللي بيتقاس هنا إنه عدّى الحارس وسمّى الأساس، مش نتيجة الفحص.
        result = self.run_check(self.base)
        self.assertNotIn(MISSING, result.stderr)
        self.assertNotIn(NOT_ANCESTOR, result.stderr)
        self.assertIn("base: %s" % self.base, result.stdout,
                      "the check refused a base the head is built on:\n%s" % (result.stderr,))


class ThePushCheckAsksWhatCIAsks(unittest.TestCase):
    """الجرد المحلي بيسأل نفس سؤال CI: الملف ده من ملفات الاختبار؟

    الفحص كان بيمشي على كل `.py` تحت `tests/`، والبوّابة في CI بتمشي على
    `is_test_file` - يعني `tests/**/test_*.py` بس. فسكربت زي
    `tests/asr_no_speech_e2e.py`، اللي بيتشغّل من وركفلو مجدول ومش من
    الشظايا، كان اسمه بيتعدّ «ضايع» محليًا وبيتطلب سطر في
    `tools/test_removals.json`، ونفس السطر بيترفض في CI لأنه بيسجّل شيل
    اختبار ما كانش في الجرد أصلًا. النتيجتين مش خلاف على واقعة: خلاف على
    المجموعة. الاختبار بيقيس المجموعة.
    """

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.repo = self._dir.name
        git(self.repo, "init", "-q")
        os.makedirs(os.path.join(self.repo, "tests"))
        stage_tools(self.repo)
        with open(os.path.join(self.repo, "tools", "test_removals.json"), "w",
                  encoding="utf-8") as handle:
            handle.write("{}")
        with open(os.path.join(self.repo, "tests", "test_a.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        with open(os.path.join(self.repo, "tests", "asr_like.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the base")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()

        # نفس الحالتين في رأس واحد: اسم اتغيّر في ملف اختبار حقيقي، واسم
        # اتغيّر في سكربت الشجرة بتناديه ومش من ملفات الاختبار.
        for name, case in (("test_a.py", "test_renamed"),
                           ("asr_like.py", "test_renamed_too")):
            path = os.path.join(self.repo, "tests", name)
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text.replace("def test_one", "def %s" % case))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "two renames")

    def test_only_the_files_the_runner_collects_can_lose_a_name(self):
        # من النسخة اللي في الشجرة المستنسخة، زي ما `push.sh` بينفّذها:
        # `python3 "$work/tools/prepush_check.py" "$base" "$work"`. تشغيل
        # السكربت من الشجرة الحقيقية بيخلّي استيراداته تنجح هناك، فالنسخة
        # اللي بتتدفع ما بتتقاسش.
        staged = os.path.join(self.repo, "tools", "prepush_check.py")
        # ومحيط زي اللي `push.sh` بيديه للابن: `run_tests.py` بيبني بيئة الطفل
        # من `os.environ` (سطر 1103)، وإدخال جذر المستودع في `sys.path` (سطور
        # 1383-1386) في عملية الاختبار نفسها، مش في الطفل. فاللي لازم يتشال هو
        # `PYTHONPATH` بس، والمجلد الحالي برّه الشجرة. `-I` كان هيزوّد شرط مش
        # عند المنتج: بيمنع `PYTHONPATH` ومجلد الـsite، فيرفض دفعة كانت هتعدي.
        env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
        result = subprocess.run([sys.executable, staged, self.base, self.repo],
                                capture_output=True, text=True, env=env, cwd=self._dir.name)
        said = result.stdout + result.stderr
        self.assertIn("tests/test_a.py::AThing.test_one", said,
                      "a renamed case in a collected test file was not reported:\n%s" % said)
        self.assertNotIn("asr_like.py", said,
                         "a file the runner does not collect was reported as a lost "
                         "name, which is the set CI refuses to record:\n%s" % said)


class ThePushCheckCountsEveryCaseTheRunnerCollects(unittest.TestCase):
    """الشكل التاني للاختبار: دالة على مستوى الوحدة.

    الفحص كان بيقرا طرق الكلاسات بس. 352 حالة على مستوى الوحدة في 393 ملف
    مجموعة كانت غير مرئية، فاسم بيتغيّر في واحد منهم ما بيتقالش إنه ضاع
    محليًا، والبوّابة الساكنة في CI بتقوله - يعني دفعة بتعدّي الفحص المحلي
    وتتوقف في CI. والبادئة `test_` مش `test`: `testing_helper` مش اختبار.
    """

    MODULE_LEVEL = """import unittest


def test_one():
    pass


class T(unittest.TestCase):
    def testing_helper(self):
        pass
"""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.repo = self._dir.name
        git(self.repo, "init", "-q")
        os.makedirs(os.path.join(self.repo, "tests"))
        stage_tools(self.repo)
        with open(os.path.join(self.repo, "tools", "test_removals.json"), "w",
                  encoding="utf-8") as handle:
            handle.write("{}")
        with open(os.path.join(self.repo, "tests", "test_m.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(self.MODULE_LEVEL)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the base")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        with open(os.path.join(self.repo, "tests", "test_m.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(self.MODULE_LEVEL.replace("def test_one", "def test_renamed")
                         .replace("def testing_helper", "def testing_other"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "two renames")

    def test_a_module_level_case_that_disappears_is_reported(self):
        staged = os.path.join(self.repo, "tools", "prepush_check.py")
        env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
        result = subprocess.run([sys.executable, staged, self.base, self.repo],
                                capture_output=True, text=True, env=env, cwd=self._dir.name)
        said = result.stdout + result.stderr
        self.assertIn("tests/test_m.py::test_one", said,
                      "a module-level case the runner collects was renamed and not "
                      "reported:\n%s" % said)
        self.assertNotIn("testing_helper", said,
                         "a method that is not a test was reported as a lost name:\n%s" % said)
