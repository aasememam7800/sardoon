# -*- coding: utf-8 -*-
"""القرار إن التغيير توثيق بس معناه إن الشظايا بتخلص success وهي ما شغلتش حاجة.

الخطورة مش نظرية: `success` هي الكلمة اللي بتتصدق، والـcheck المطلوب بيتعلّم
أخضر على رأس ما اتشغّلش عليه ولا تست. الحالة دي بتطلب حارس بيسأل السؤال تاني
بطريقة تانية، وبيفشل بصوت عالي لما الادعاء يطلع غلط.
"""
import io
import os
import sys
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ci_scope  # noqa: E402

WORKFLOW = os.path.join(ROOT, ".github", "workflows", "build-windows.yml")


class TheClaimIsCheckedAgain(unittest.TestCase):
    def test_a_code_change_called_documentation_only_is_a_problem(self):
        problems = ci_scope.docs_only_problems(["subflow_qt/window.py"], True)
        self.assertEqual(1, len(problems))
        self.assertIn("subflow_qt/window.py", problems[0])

    def test_a_documentation_change_passes(self):
        self.assertEqual([], ci_scope.docs_only_problems(
            ["docs/quality-gates.md", "DECISIONS.md", "README.md"], True))

    def test_a_code_change_that_is_not_called_docs_only_says_nothing(self):
        self.assertEqual([], ci_scope.docs_only_problems(["engine.py"], False))

    def test_an_empty_diff_is_not_documentation(self):
        problems = ci_scope.docs_only_problems([], True)
        self.assertTrue(problems, "an empty diff was accepted as documentation")

    def test_a_broken_whitelist_still_cannot_pass_a_code_file(self):
        """لو الـregex نفسه باظ، الحارس بيسأل بالامتداد مش بالـregex."""
        with patch.object(ci_scope, "is_documentation", return_value=True):
            problems = ci_scope.docs_only_problems(["engine.py"], True)
        self.assertTrue(problems,
                        "the guard trusted the classifier that made the wrong call, "
                        "so a code file went green as documentation")

    def test_a_markdown_file_outside_the_whitelist_is_a_problem(self):
        problems = ci_scope.docs_only_problems(["tools/notes.md"], True)
        self.assertTrue(problems,
                        "a .md inside tools/ was accepted as documentation, and tools/ "
                        "is read as code")

    def test_the_guard_exits_non_zero_and_names_the_file(self):
        with patch.object(ci_scope, "decide", return_value=(True, "docs-only change")), \
                patch.object(ci_scope, "changed_paths", return_value=["engine.py"]):
            printed = []
            with patch("builtins.print", side_effect=lambda *a, **k: printed.append(" ".join(str(x) for x in a))):
                code = ci_scope.main(["--base", "deadbeef", "--guard"])
        self.assertEqual(1, code, "the guard passed a code change as documentation")
        self.assertIn("engine.py", " ".join(printed))

    def test_the_guard_says_nothing_when_every_file_is_documentation(self):
        with patch.object(ci_scope, "decide", return_value=(True, "docs-only change")), \
                patch.object(ci_scope, "changed_paths", return_value=["docs/a.md"]):
            self.assertEqual(0, ci_scope.main(["--base", "deadbeef", "--guard"]))


class TheWorkflowRunsTheGuard(unittest.TestCase):
    def read(self):
        with io.open(WORKFLOW, encoding="utf-8") as handle:
            return handle.read()

    def test_the_guard_step_runs_when_the_claim_is_made(self):
        text = self.read()
        self.assertIn("python tools/ci_scope.py --base \"$BASE_SHA\" --guard", text,
                      "the workflow never runs the guard, so a false docs-only claim "
                      "still ends green")

    def test_the_guard_step_is_not_gated_on_the_claim_being_false(self):
        text = self.read()
        index = text.index("--guard")
        before = text[max(0, index - 900):index]
        self.assertIn("steps.scope.outputs.docs_only == 'true'", before,
                      "the guard does not run on the only run where it matters")

    def test_the_guard_step_can_fail_the_job(self):
        """خطوة بـcontinue-on-error مش حارس، دي تعليق."""
        text = self.read()
        index = text.index("--guard")
        before = text[max(0, index - 900):index]
        self.assertNotIn("continue-on-error", before,
                         "the guard cannot fail the run, so it cannot catch anything")


if __name__ == "__main__":
    unittest.main(verbosity=2)
