# -*- coding: utf-8 -*-
"""الفحص بيتنفذ على الكوميت اللي بيتدفع، مش على مجلد العمل.

العيب اللي الاختبار ده بيمسكه: `tools/push.sh` كان بيشغّل `tools/prepush_check.py`
على المجلد اللي هو واقف فيه، والـrefspec بيبعت كوميت. تعديل لسه ما اتكومتش بيخلي
الاتنين شجرتين مختلفتين، فالفحص الأخضر على واحدة بيشهد للتانية - وده كان في
السكربت اللي بره الشجرة قبل ما يتحوّل، فالنقل ما عملوش.

الحالتين اللي بيتقاسوا على remote حقيقي (bare):
- الكوميت نفسه بيخسر اسم تست من غير سطر في `test_removals.json`، والتعديل
  اللي بيصلّح ده لسه في مجلد العمل: الشكل القديم كان هيعدّي ويدفع كوميت فاشل؛
- الكوميت سليم، ومجلد العمل فيه تعديل بيخلّي الفحص يفشل: الشكل القديم كان
  هيرفض دفع سليم.

والـworktree المؤقت بيتشال في الحالتين: مفيش أثر بيفضل في `git worktree list`.
"""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WITH_TEST = """import unittest


class AThing(unittest.TestCase):
    def test_one(self):
        pass
"""

WITHOUT_TEST = """import unittest


class AThing(unittest.TestCase):
    def helper(self):
        pass
"""

STUB = 'print("%s (stub): ok")\n'
REMOVAL = ('{"tests/test_a.py::AThing.test_one": "the case was removed on purpose '
          'in the fixture, so the comparison has an entry for it"}\n')


def stage_tools(repo):
    """ينقل مجلد `tools/` الحقيقي كله، مش قائمة أسماء مكتوبة بإيد.

    العيب اللي ده بيمنعه: الـfixture كان بينسخ `prepush_check.py` و`push.sh`
    وبيعمل stub لاتنين، فلما `prepush_check.py` بقى بيستورد `run_tests`
    الاستيراد مات في الشجرة المستنسخة، و`push.sh` قرا الـtraceback كرفض.
    قائمة أسماء بتنقل بعض الملفات بتتأخر عن السكريبت اللي بتحاكيه أول ما
    السكريبت يستورد حاجة جديدة - فبتنقل الشجرة كلها.
    """
    shutil.copytree(os.path.join(ROOT, "tools"), os.path.join(repo, "tools"),
                    ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=push", "-c", "user.email=push@example.invalid"]
        + list(args),
        cwd=cwd, capture_output=True, text=True)


class TheCheckRunsOnThePushedCommit(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        base_dir = self._dir.name
        self.remote = os.path.join(base_dir, "remote.git")
        git(base_dir, "init", "-q", "--bare", self.remote)

        self.repo = os.path.join(base_dir, "work")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")
        os.makedirs(os.path.join(self.repo, "tests"))
        stage_tools(self.repo)
        # الفحصين اللي مش موضوع الحالة بيتستبدلوا بـstub عشان الحالة تفشل
        # للسبب اللي اتسمّت عشانه، مش لملف ناقص في شجرة مش حقيقية.
        for name, line in (("rule_coverage.py", "rule coverage"),
                           ("shard_plan.py", "shard plan")):
            self.write("tools/" + name, STUB % line)
        self.write("tools/test_removals.json", "{}")
        self.write("tests/test_a.py", WITH_TEST)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the base")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        git(self.repo, "remote", "add", "origin", self.remote)

    def write(self, relative, text):
        path = os.path.join(self.repo, relative)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)
        return git(self.repo, "rev-parse", "HEAD").stdout.strip()

    def push(self, branch):
        return subprocess.run(
            ["sh", os.path.join(self.repo, "tools", "push.sh"), self.base, "origin",
             "HEAD:refs/heads/%s" % branch],
            cwd=self.repo, capture_output=True, text=True)

    def remote_ref(self, branch):
        return git(self.remote, "rev-parse", "--verify", "refs/heads/%s" % branch)

    def worktrees(self):
        return [line for line in
                git(self.repo, "worktree", "list", "--porcelain").stdout.split("\n")
                if line.startswith("worktree ")]

    def test_a_commit_that_fails_is_refused_even_when_the_working_tree_passes(self):
        self.write("tests/test_a.py", WITHOUT_TEST)
        head = self.commit("a commit that loses a test name with no entry")
        # مجلد العمل بقى فيه السطر اللي بيصلّح الفحص، والكوميت لأ.
        self.write("tools/test_removals.json", REMOVAL)
        result = self.push("lost")
        self.assertNotEqual(result.returncode, 0,
                            "a commit that loses a test name was pushed because the "
                            "working tree had the entry the commit does not:\n%s\n%s"
                            % (result.stdout, result.stderr))
        self.assertIn("the check refused", result.stderr)
        self.assertNotEqual(self.remote_ref("lost").returncode, 0,
                            "the failing commit reached the remote")
        # والكونترول: نفس الشجرة لما التعديل يتكومت، الدفع بيمشي.
        self.commit("the entry the comparison needs")
        landed = self.push("lost-fixed")
        self.assertEqual(landed.returncode, 0,
                         "the fixed commit did not push:\n%s" % (landed.stderr,))
        self.assertEqual(self.remote_ref("lost-fixed").stdout.strip(),
                         git(self.repo, "rev-parse", "HEAD").stdout.strip())
        self.assertEqual(len(self.worktrees()), 1,
                         "the temporary worktree was left behind")

    def test_a_clean_commit_is_pushed_even_when_the_working_tree_fails(self):
        self.write("README.txt", "the head\n")
        head = self.commit("a commit the check accepts")
        self.write("tests/test_a.py", WITHOUT_TEST)  # تعديل مش متكوم
        result = self.push("clean")
        self.assertEqual(result.returncode, 0,
                         "a clean commit was refused because of an uncommitted edit:\n%s\n%s"
                         % (result.stdout, result.stderr))
        landed = self.remote_ref("clean")
        self.assertEqual(landed.returncode, 0, "the commit never reached the remote")
        self.assertEqual(landed.stdout.strip(), head,
                         "the remote got a different commit than the head")
        self.assertEqual(len(self.worktrees()), 1,
                         "the temporary worktree was left behind")
