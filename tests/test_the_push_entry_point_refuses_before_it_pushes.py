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
        os.makedirs(os.path.join(self.repo, "tools"))
        for name in ("prepush_check.py", "push.sh"):
            shutil.copyfile(os.path.join(ROOT, "tools", name),
                            os.path.join(self.repo, "tools", name))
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
