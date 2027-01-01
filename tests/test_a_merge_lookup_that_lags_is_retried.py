# -*- coding: utf-8 -*-
"""الدمج بيسأل عن الـPR أكتر من مرة، و«مفيش» مش إجابة إلا لو الكوميت مش دمج.

العيب: `commits/<sha>/pulls` بعد الدمج بثانيتين بيرجّع قايمة فاضية، والقاعدة
بتقراها «ده مش دمج»، تكتب `pr=` و`head=` فاضيين، وتخرج بصفر. الطبقتين بعدها
بينشروا فشل من غير هيد - «main فيها دمج ما اتحكمش» - و`rerun-failed-jobs`
بيعيد الطبقتين بس، فالمخرجات الفاضية بتفضل، والإصلاح الروتيني بيخلي العيب
يبان دايم. ومع `main_red` كـcontext مطلوب، ده معناه إن كل دمج بيحمّر main.
"""
import io
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import merge_association as ma  # noqa: E402


class FakeGh(object):
    """gh بترجّع اللي بتتقال له: قايمة فاضية كام مرة، وبعدها الـPR."""

    def __init__(self, pulls, parents="2"):
        self.pulls = list(pulls)
        self.parents = parents
        self.calls = []

    def __call__(self, cmd):
        self.calls.append(cmd)
        joined = " ".join(cmd)
        if "/pulls" in joined:
            value = self.pulls.pop(0) if self.pulls else ""
        elif "parents" in joined:
            value = self.parents
        else:
            value = ""
        return type("Done", (), {"stdout": value, "returncode": 0})()


class AMergeLookupThatLagsIsRetried(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("GITHUB_REPOSITORY")
        os.environ["GITHUB_REPOSITORY"] = "o/r"
        self.addCleanup(self._restore_repo)

    def _restore_repo(self):
        if self.old is None:
            os.environ.pop("GITHUB_REPOSITORY", None)
        else:
            os.environ["GITHUB_REPOSITORY"] = self.old

    def test_an_empty_first_answer_is_asked_again_and_goes_green(self):
        gh = FakeGh(["", "7 abc123"])
        found = ma.associated("o/r", "deadbeef", run=gh, sleep=lambda seconds: None)
        self.assertEqual(found, (7, "abc123"))
        asked = [call for call in gh.calls if "/pulls" in " ".join(call)]
        self.assertEqual(len(asked), 2, "the lookup was not asked again: %r" % (gh.calls,))

    def test_a_merge_with_no_association_fails_instead_of_reading_as_no_merge(self):
        gh = FakeGh([], parents="2")
        with self.assertRaises(ma.LookupFailed) as caught:
            ma.associated("o/r", "deadbeef", run=gh, sleep=lambda seconds: None)
        message = str(caught.exception)
        self.assertIn("is a merge", message)
        self.assertIn("Re-run the base job", message)
        self.assertNotIn("not a merged pull request", message)

    def test_a_single_parent_push_is_not_a_merge_and_says_so(self):
        gh = FakeGh([], parents="1")
        self.assertIsNone(ma.associated("o/r", "deadbeef", run=gh, sleep=lambda seconds: None))

    def test_the_job_fails_at_the_base_step_rather_than_publishing_empties(self):
        code = ma.main(["merge_association.py", "deadbeef"], run=FakeGh([], parents="2"))
        self.assertEqual(code, 1, "the base step exited 0 with no head to carry")
        buffer = io.StringIO()
        real = sys.stderr
        sys.stderr = buffer
        try:
            ma.main(["merge_association.py", "deadbeef"], run=FakeGh([], parents="2"))
        finally:
            sys.stderr = real
        self.assertIn("::error::", buffer.getvalue())

    def test_stdout_is_one_pair_or_nothing(self):
        """الخطوة بتقرا stdout كقيمة: سطر واحد فيه رقم وهيد، أو لا شيء.

        الشكل ده هو اللي بيخلي الـworkflow يكتب `pr=` و`head=` بنفسه، فالسطر
        اللي بيوصل $GITHUB_OUTPUT مكتوب في الملف ومقروء هناك. أي سطر تاني -
        إشعار أو تحذير - بيبوّظ القيمة، ومكانه stderr.
        """
        cases = ((["7 abc123"], "2", r"^\d+ [0-9a-f]{4,40}$"),
                 ([""] * 6, "1", r"^$"))
        for pulls, parents, pattern in cases:
            out = io.StringIO()
            err = io.StringIO()
            real_out, real_err = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = out, err
            try:
                ma.main(["merge_association.py", "deadbeef"],
                        run=FakeGh(pulls, parents=parents))
            finally:
                sys.stdout, sys.stderr = real_out, real_err
            self.assertRegex(out.getvalue().strip(), pattern,
                             "stdout carried something that is not a pair: %r"
                             % out.getvalue())

    def test_a_lagging_lookup_prints_the_pair_the_layers_read(self):
        buffer = io.StringIO()
        real = sys.stdout
        sys.stdout = buffer
        try:
            code = ma.main(["merge_association.py", "deadbeef"],
                           run=FakeGh(["", "7 abc123"]))
        finally:
            sys.stdout = real
        self.assertEqual(code, 0)
        self.assertEqual(buffer.getvalue().strip(), "7 abc123")


class TheBaseJobRunsThatTool(unittest.TestCase):
    """الخطوة نفسها بتستدعي الأداة، وبتقف لو فشلت - مش بتكتب مخرجات فاضية."""

    def workflow(self):
        import io as _io
        return _io.open(os.path.join(ROOT, ".github", "workflows",
                                     "verdict-gate.yml"), encoding="utf-8").read()

    def test_the_push_branch_calls_the_tool_and_stops_when_it_fails(self):
        text = self.workflow()
        self.assertIn('python3 tools/merge_association.py "$GITHUB_SHA"', text,
                      "the base job does not run the tool the case covers")
        self.assertIn("the merge association could not be established", text,
                      "the base job does not fail loudly when it cannot name a head")

    def test_the_tool_is_checked_out_for_that_job(self):
        text = self.workflow()
        self.assertIn("tools/merge_association.py", text)
        self.assertIn("sparse-checkout", text)

    def _push_block(self):
        """البلوك اللي بينادي الأداة، من الملف نفسه - مش نسخة مكتوبة هنا."""
        lines = self.workflow().splitlines()
        for index, line in enumerate(lines):
            if "python3 tools/merge_association.py" not in line:
                continue
            indent = len(line) - len(line.lstrip())
            block = [line]
            for following in lines[index + 1:]:
                block.append(following)
                if following.strip() == "fi" and (len(following) - len(following.lstrip())) == indent:
                    return "\n".join(block)
        self.fail("the base job no longer calls tools/merge_association.py")

    def _run_block(self, python_exit):
        """بينفّذ البلوك نفسه بـpython3 بديل بيخرج بالكود اللي إحنا عايزينه."""
        import subprocess
        import tempfile
        home = tempfile.mkdtemp(prefix="merge-block-")
        self.addCleanup(shutil.rmtree, home, True)
        bin_dir = os.path.join(home, "bin")
        os.makedirs(bin_dir)
        stub = os.path.join(bin_dir, "python3")
        with io.open(stub, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\n"
                         "if [ %d -eq 0 ]; then echo '7 abc123'; fi\n"
                         "exit %d\n" % (python_exit, python_exit))
        os.chmod(stub, 0o755)
        output = os.path.join(home, "github_output")
        io.open(output, "w", encoding="utf-8").close()
        script = "set -e\n" + self._push_block() + "\necho REACHED_THE_END\n"
        return subprocess.run(["sh", "-c", script], capture_output=True, text=True,
                              env={"PATH": bin_dir + ":" + os.environ.get("PATH", ""),
                                   "GITHUB_SHA": "deadbeef", "GITHUB_OUTPUT": output,
                                   "HOME": home})

    def test_the_step_stops_when_the_tool_fails(self):
        """شيل `exit 1` والخطوة بتكمل وتنشر الفراغ - الحالة دي هي اللي بتمنعه."""
        done = self._run_block(1)
        self.assertNotEqual(done.returncode, 0,
                            "the step exited 0 after the tool failed: %r" % (done.stdout,))
        self.assertNotIn("REACHED_THE_END", done.stdout,
                         "the step carried on past a failed lookup")
        self.assertIn("could not be established", done.stdout)

    def test_the_step_carries_on_when_the_tool_succeeds(self):
        done = self._run_block(0)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("REACHED_THE_END", done.stdout)

if __name__ == "__main__":
    unittest.main()
