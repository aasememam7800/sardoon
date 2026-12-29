# -*- coding: utf-8 -*-
"""بوابة الدفع في الشجرة: بتفحص قبل ما تدفع، وبترفض قبل ما تدفع.

العيب اللي الاختبار ده بيمسكه: الفحص كان في الشجرة واللي بينادي عليه كان بره،
فحتى لو الفحص بقى فيه الرفضين، مفيش حاجة في الشجرة بتشتغل بيه - والحارس اللي
محدش بينده عليه مش حارس. الاختبار بيبني مستودع مؤقت وremote حقيقي (bare) وبيشغّل
البوابة اللي في الشجرة على الاتنين: أساس غلط ما بيوصلش للـremote خالص، وأساس
سليم بيوصل.

الفحصين التانيين (rule_coverage وshard_plan) مش موضوع الاختبار ده، فبيتحطوا
كبدائل بتطبع وتخرج بصفر: اللي بيتقاس هنا ترتيب البوابة - فحص، وبعدين رفض،
وبعدين دفع - مش اللي الفحص بيتأكد منه.
"""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TEST_FILE = """import unittest


class AThing(unittest.TestCase):
    def test_one(self):
        pass
"""

STUB = 'print("%s (stub): ok")\n'


def stage_tools(repo):
    """ينقل مجلد `tools/` الحقيقي كله، مش قائمة أسماء مكتوبة بإيد."""
    shutil.copytree(os.path.join(ROOT, "tools"), os.path.join(repo, "tools"),
                    ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=push", "-c", "user.email=push@example.invalid"]
        + list(args),
        cwd=cwd, capture_output=True, text=True)


class ThePushEntryPointRefusesBeforeItPushes(unittest.TestCase):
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
        with open(os.path.join(self.repo, "tools", "test_removals.json"), "w",
                  encoding="utf-8") as handle:
            handle.write("{}")
        for name, line in (("rule_coverage.py", "rule coverage"),
                           ("shard_plan.py", "shard plan")):
            with open(os.path.join(self.repo, "tools", name), "w",
                      encoding="utf-8") as handle:
                handle.write(STUB % line)
        with open(os.path.join(self.repo, "tests", "test_a.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the base")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()

        with open(os.path.join(self.repo, "tests", "test_b.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(TEST_FILE)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "the head")
        self.head = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        git(self.repo, "remote", "add", "origin", self.remote)

    def run_push(self, base, branch):
        return subprocess.run(
            ["sh", os.path.join(self.repo, "tools", "push.sh"), base, "origin",
             "HEAD:refs/heads/%s" % branch],
            cwd=self.repo, capture_output=True, text=True)

    def remote_ref(self, branch):
        return git(self.remote, "rev-parse", "--verify", "refs/heads/%s" % branch)

    def test_a_base_the_check_refuses_pushes_nothing(self):
        result = self.run_push("0" * 40, "refused")
        self.assertNotEqual(result.returncode, 0,
                            "a refused base was pushed anyway:\n%s\n%s"
                            % (result.stdout, result.stderr))
        self.assertIn("the check refused", result.stderr,
                      "the entry point did not say the push was refused:\n%s"
                      % (result.stderr,))
        self.assertNotEqual(self.remote_ref("refused").returncode, 0,
                            "the branch reached the remote although the check refused")

    @unittest.skipIf(os.name == "nt",
                     "the PATH without an interpreter is built with shell wrappers, measured on POSIX only")
    def test_a_machine_without_python3_says_that_and_not_that_the_check_refused(self):
        # آلة مالهاش python3 مش زي فحص رفض: الفحص ما اشتغلش خالص. الجملة لازم
        # تقول كده، وإلا اللي بيقرا يدوّر في الفحص وهو مش موجود.
        bin_dir = os.path.join(self._dir.name, "onlygit")
        os.makedirs(bin_dir, exist_ok=True)
        for name in ("git", "sh", "dirname"):
            real = shutil.which(name)
            if not real:
                self.skipTest("%s is not on PATH" % name)
            path = os.path.join(bin_dir, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\nexec %s \"$@\"\n" % real)
            os.chmod(path, 0o755)
        result = subprocess.run(
            ["sh", os.path.join(self.repo, "tools", "push.sh"), self.base, "origin",
             "HEAD:refs/heads/no-interpreter"],
            cwd=self.repo, capture_output=True, text=True,
            env={"PATH": bin_dir, "HOME": os.environ.get("HOME", "")})
        self.assertNotEqual(result.returncode, 0, "a push went ahead without the check running")
        self.assertIn("no python3", result.stderr,
                      "a machine without the interpreter did not say so:\n%s" % (result.stderr,))
        self.assertNotIn("the check refused", result.stderr,
                         "a missing interpreter was reported as the check refusing:\n%s"
                         % (result.stderr,))

    def test_a_base_the_check_accepts_pushes_the_head(self):
        result = self.run_push(self.base, "landed")
        self.assertEqual(result.returncode, 0,
                         "a base the check accepts did not push:\n%s\n%s"
                         % (result.stdout, result.stderr))
        landed = self.remote_ref("landed")
        self.assertEqual(landed.returncode, 0,
                         "the branch never reached the remote:\n%s" % (result.stderr,))
        self.assertEqual(landed.stdout.strip(), self.head,
                         "the remote got a different commit than the head")
