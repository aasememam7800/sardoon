# -*- coding: utf-8 -*-
"""قايمة الـpulls: الرد اللي فيه صفحة تالية مش القايمة.

`gh api` بيرجّع الجسم بس، والـLink header هو اللي بيقول إن في صفحة تانية.
الخطوة كانت بتقرا الجسم كأنه القايمة كلها، فصفحة أولى كانت بتعدّي كأنها
الكل. الحالات هنا بتضرب الباب نفسه: `--page-check` على الأداة بالخرج الخام
اللي `gh api --include` بيطلعه، والحكم من كود الخروج والخرج.
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(HERE, "tools", "merge_tree_gate.py")
WORKFLOW = os.path.join(HERE, ".github", "workflows", "quality-gates.yml")
LANDED = "d" * 40


def raw(headers, body='[{"number": 710}]'):
    return "HTTP/2.0 200 OK\n" + "".join(h + "\n" for h in headers) + "\n" + body


def check(text, head=LANDED):
    args = [sys.executable, TOOL, "--page-check", text, "--page-head", head]
    done = subprocess.run(args, capture_output=True, text=True)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


class AListThatContinuesIsNotTheList(unittest.TestCase):

    def test_a_link_header_with_a_next_relation_is_refused(self):
        """الرد بيقول إن في صفحة تانية: اللي في الإيد مش القايمة."""
        text = raw(['Link: <https://api.github.com/repositories/1/commits/x/pulls?page=2>; rel="next"'])
        status, out, err = check(text)
        self.assertNotEqual(0, status, "a response with a next page was accepted as the list")
        self.assertEqual("", out, "a first page printed a body as if it were the whole list")
        self.assertIn("next page", err)
        self.assertIn(LANDED, err, "the refusal does not name what it asked about")

    def test_a_response_with_no_link_header_proceeds(self):
        status, out, err = check(raw(['Content-Type: application/json']))
        self.assertEqual(0, status, "a response with no next page was refused: %s" % err)
        self.assertEqual(json.loads('[{"number": 710}]'), json.loads(out),
                         "the body did not survive the header split")

    def test_a_link_header_without_a_next_relation_proceeds(self):
        text = raw(['Link: <https://api.github.com/repositories/1/commits/x/pulls?page=1>; rel="last"'])
        status, out, err = check(text)
        self.assertEqual(0, status, "a last-page link was read as a next page: %s" % err)

    def test_a_response_with_no_header_block_is_refused(self):
        status, out, err = check('[{"number": 710}]')
        self.assertNotEqual(0, status, "a body with no headers was accepted")
        self.assertIn("no header block", err)

    def test_an_empty_response_is_refused(self):
        status, out, err = check("")
        self.assertNotEqual(0, status, "an empty response was accepted")
        self.assertIn("empty", err)


class TheStepReadsTheHeaderBeforeItTrustsTheList(unittest.TestCase):
    """حالة توصيل واحدة: الخطوة بتقرا الهيدرات وبتسأل الأداة قبل ما تختار."""

    def test_the_step_asks_the_tool_about_the_page(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            text = handle.read()
        calls = []
        for line in text.splitlines():
            code = line.strip().split(" #")[0].strip()
            if "--page-check" in code and not code.startswith(("echo", "#")):
                calls.append(code)
        self.assertEqual(1, len(calls),
                         "expected one call that checks the page, found %d: %r"
                         % (len(calls), calls))
        self.assertIn("tools/merge_tree_gate.py", calls[0])
        self.assertIn("$PULLS_RAW", calls[0], "the step does not pass the response it read")
        self.assertIn("$LANDED", calls[0], "the refusal cannot name what it asked about")
        self.assertIn("--include", text,
                      "the pulls lookup does not ask gh for the headers at all")


if __name__ == "__main__":
    unittest.main()
