# -*- coding: utf-8 -*-
"""حدود الهيدرات زي ما السلك بيبعتها، مش زي ما الكود تخيّلها.

البايتات دي متاخدة من رد حقيقي: gh api --include بيطبع سطر الحالة بـLF وبعده
الهيدرات بـCRLF، والفاصل CRLF CRLF. الشكل المختلط ده هو الحقيقة، ومحاولة
«تبسيطه» لـLF-LF هي اللي خلت الفحص يرفض على main في أول نزول.

الملف بيشتغل على الباب نفسه: `--page-check` على الأداة، والحكم من كود الخروج
والخرج. مفيش shell، ومفيش gh، ومفيش اعتماد على PATH.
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

# البايتات من run 52349621312: سطر حالة بـLF، هيدرات بـCRLF، فاصل CRLF CRLF.
STATUS = "HTTP/2.0 200 OK\n"
HEADERS = ("Access-Control-Allow-Origin: *\r\n"
           "Access-Control-Expose-Headers: ETag, Link, Location\r\n"
           "X-Ratelimit-Used: 59\r\n"
           "X-Xss-Protection: 0\r\n")
BOUNDARY = "\r\n\r\n"
BODY = '[{"url":"https://api.github.com/repos/o/r/pulls/710","number":710}]'


def response(extra_headers="", body=BODY):
    return STATUS + HEADERS + extra_headers + BOUNDARY + body


def check(text, head=LANDED):
    args = [sys.executable, TOOL, "--page-check", text, "--page-head", head]
    done = subprocess.run(args, capture_output=True, text=True)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


class TheBoundaryIsWhatTheWireUses(unittest.TestCase):

    def test_the_real_framing_proceeds(self):
        """السلك: LF بعد الحالة، CRLF بعد كل هيدر، فاصل CRLF CRLF.

        الحالة دي هي اللي كانت هتمسك العيب: لو الفحص بيدوّر على LF-LF بس،
        الرد الحقيقي بيتقرا كأنه من غير هيدرات وبيترفض.
        """
        text = response()
        self.assertIn("\r\n\r\n", text)
        self.assertNotIn("\n\n", text, "the fixture must not contain an LF-LF pair")
        status, out, err = check(text)
        self.assertEqual(0, status, "the real framing was refused: %s" % err)
        self.assertEqual(json.loads(BODY), json.loads(out),
                         "the body did not survive the split")

    def test_a_body_with_no_header_block_still_refuses(self):
        """الرفض ده صح ومينفعش يضيع بسبب فاصل أوسع."""
        status, out, err = check(BODY)
        self.assertNotEqual(0, status, "a body with no headers was accepted")
        self.assertEqual("", out)
        self.assertIn("no header block", err)

    def test_a_next_page_in_the_real_framing_refuses_as_a_next_page(self):
        """الصفحة التالية بتتقال كصفحة تالية، مش كبلوك هيدرات ضايع."""
        link = ('link: <https://api.github.com/repositories/1/commits/x/pulls?page=2>; '
                'rel="next"\r\n')
        status, out, err = check(response(extra_headers=link))
        self.assertNotEqual(0, status, "a next page was accepted")
        self.assertIn("next page", err)
        self.assertNotIn("no header block", err,
                         "the refusal blames the header block instead of the next page")

    def test_a_block_that_does_not_start_with_a_status_line_refuses(self):
        text = "something that is not a status line\nX: y\r\n" + BOUNDARY + BODY
        status, out, err = check(text)
        self.assertNotEqual(0, status, "a block with no status line was accepted")
        self.assertIn("status line", err)
        self.assertIn("something that is not a status line", err,
                      "the refusal does not say what it saw")

    def test_an_empty_response_is_refused(self):
        status, out, err = check("")
        self.assertNotEqual(0, status)
        self.assertIn("empty", err)


class TheStepAsksTheToolAboutThePage(unittest.TestCase):

    def test_the_step_checks_the_page_before_it_trusts_the_list(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            text = handle.read()
        calls = [line.strip().split(" #")[0].strip() for line in text.splitlines()]
        calls = [c for c in calls if "--page-check" in c and not c.startswith(("echo", "#"))]
        self.assertEqual(1, len(calls),
                         "expected one call that checks the page, found %d: %r"
                         % (len(calls), calls))
        self.assertIn("tools/merge_tree_gate.py", calls[0])
        self.assertIn("$PULLS_RAW", calls[0])
        self.assertIn("$LANDED", calls[0])
        self.assertIn("--include", text,
                      "the pulls lookup does not ask gh for the headers at all")


if __name__ == "__main__":
    unittest.main()
