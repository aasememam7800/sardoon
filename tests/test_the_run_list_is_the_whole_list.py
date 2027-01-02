# -*- coding: utf-8 -*-
"""قايمة الـruns: الصفحة اللي رجعت هي القايمة، وإلا مفيش اختيار.

الـruns API بيرجّع `total_count` وصفحة. الخطوة كانت بتقرا الصفحة كأنها كل
المرشحين، فلو الصفحة أقصر من المعلن كان ممكن تختار من قايمة ناقصة وتقول
اتفاق. الحالات هنا بتضرب الباب نفسه: `--run-list-check` على الأداة، بالـJSON
اللي الـAPI بيرجّعه، والحكم من كود الخروج والخرج.
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(HERE, "tools", "merge_tree_gate.py")
WORKFLOW = os.path.join(HERE, ".github", "workflows", "quality-gates.yml")
HEAD = "3" * 40


def check(response, head=HEAD):
    args = [sys.executable, TOOL, "--run-list-check",
            json.dumps(response), "--run-list-head", head]
    done = subprocess.run(args, capture_output=True, text=True)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def run(number):
    return {"id": number, "name": "Quality gates", "event": "pull_request",
            "status": "completed", "conclusion": "success", "head_sha": HEAD}


class TheRunListIsTheWholeListOrNothing(unittest.TestCase):

    def test_a_page_shorter_than_the_declared_total_is_refused(self):
        """الرقم المعلن أكبر من اللي رجع: قايمة ناقصة، مش مجموعة مرشحين."""
        status, out, err = check({"total_count": 2, "workflow_runs": [run(1)]})
        self.assertNotEqual(0, status, "a short page was accepted as the whole list")
        self.assertEqual("", out, "a short page printed a count as if it were complete")
        self.assertIn("declared 2", err)
        self.assertIn("returned 1", err)
        self.assertIn(HEAD, err, "the refusal does not name the head it asked about")

    def test_a_page_that_is_the_whole_list_passes(self):
        status, out, err = check({"total_count": 2, "workflow_runs": [run(1), run(2)]})
        self.assertEqual(0, status, "a complete list was refused: %s" % err)
        self.assertEqual("2", out)

    def test_an_empty_list_that_declared_nothing_passes(self):
        status, out, err = check({"total_count": 0, "workflow_runs": []})
        self.assertEqual(0, status, "an honestly empty list was refused: %s" % err)
        self.assertEqual("0", out)

    def test_a_response_with_no_total_is_refused(self):
        status, out, err = check({"workflow_runs": [run(1)]})
        self.assertNotEqual(0, status, "a response with no declared total was accepted")
        self.assertIn("declares no total", err)

    def test_a_response_that_is_not_an_object_is_refused(self):
        status, out, err = check([run(1)])
        self.assertNotEqual(0, status, "a bare array was accepted as a runs response")
        self.assertIn("not an object", err)

    def test_a_response_that_is_not_json_is_refused(self):
        args = [sys.executable, TOOL, "--run-list-check", "not json"]
        done = subprocess.run(args, capture_output=True, text=True)
        self.assertNotEqual(0, done.returncode, "a non-JSON response was accepted")
        self.assertIn("not JSON", done.stderr)

    def test_a_total_that_is_a_string_is_not_a_total(self):
        status, out, err = check({"total_count": "2", "workflow_runs": [run(1)]})
        self.assertNotEqual(0, status, "a string total was accepted as a number")
        self.assertIn("declares no total", err)


class TheStepChecksTheListBeforeItChooses(unittest.TestCase):
    """حالة توصيل واحدة: الخطوة بتسأل الأداة عن القايمة قبل ما تختار."""

    def test_the_step_asks_the_tool_about_the_run_list(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            text = handle.read()
        calls = []
        for line in text.splitlines():
            code = line.strip().split(" #")[0].strip()
            if ("--run-list-check" in code or "--run-list-file" in code) and \
                    not code.startswith(("echo", "#")):
                calls.append(code)
        self.assertEqual(1, len(calls),
                         "expected one call that checks the run list, found %d: %r"
                         % (len(calls), calls))
        call = calls[0]
        self.assertIn("tools/merge_tree_gate.py", call)
        # النداء بيمرّر مسار ملف مش الرد نفسه: الرد بيكبر مع الشجرة، وسطر
        # الأوامر ما بيستحملش الحجم ده. الحالة دي كانت بتطلب `$RUNS_JSON`
        # و`--run-list-check`، فالهيد اللي نقل النداء للملف كسرها - وده كان
        # صح: النداء هو اللي اتغيّر، والحالة هي اللي بتقول إزاي.
        self.assertIn("$RUNS_FILE", call, "the step does not pass the file it wrote")
        self.assertIn("--run-list-file", call,
                      "the step passes the response on the command line: %s" % call)
        self.assertIn("$PR_HEAD", call, "the refusal cannot name the head it asked about")


if __name__ == "__main__":
    unittest.main()
