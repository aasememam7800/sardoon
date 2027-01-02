# -*- coding: utf-8 -*-
"""An unreadable block in the sequence, not on its own.

The cases that existed covered an unreadable block with nothing around it, and
they asserted what the refusal said. The question a merge actually asks is what
happens to a head that carries a readable approval and an unreadable block at
the same time - before the approval, after it in time, and with prose where the
JSON should be.

The rule these cases pin is the outcome, not the wording: a block the parser
cannot read never helps the layer it names, wherever it sits in the sequence,
and it is never read for a reason to charge it somewhere else. Nothing here
asserts the text of a message; every assertion is about whether a layer passed
and which reason it refused by.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import verdict_gate  # noqa: E402

HEAD = "34c5d8807f5f05012d29bb523316c5e1b99f9f01"
BASE = "7dd8fe87258b8b79c9e80b0875e59d739bb7fac6"
AUTHOR = "aasememam7800"


def review_comment():
    """The independent review the records below cite, so they can bind at all."""
    payload = {
        "schema": "subflow.verdict/v1", "pr": 999, "layer": "code",
        "verdict": "approve", "role": "reviewer", "issuer": AUTHOR,
        "issued_at": "2026-12-19T20:00:00Z", "head_sha": HEAD,
        "base_sha": BASE, "scope": "the independent review this record rests on",
        "evidence": ["read the change"], "not_tested": ["the windowed layer"],
    }
    return {"id": 99,
            "body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe independent review of "
                    "this head.\n\n- role: independent-reviewer-B, agent: "
                    "agent-01REVIEW, written by his assistant" % json.dumps(payload),
            "user": {"login": "sardoon-review-bot"},
            "created_at": "2026-12-19T20:00:00Z",
            "html_url": "https://github.com/aasememam7800/sardoon/pull/173#c99"}


class FakeApi(object):

    def head_committed_at(self, sha):
        # The head commit is older than every record these cases build, so the
        # issued-at binding is not the fact under test here.
        return verdict_gate.aware("2020-01-01T00:00:00Z")
    repo = "aasememam7800/sardoon"

    def __init__(self, comments):
        self._comments = list(comments) + [review_comment()]

    def pull(self, number):
        return {"number": number, "base": {"ref": "main", "sha": BASE},
                "user": {"login": AUTHOR},
                "created_at": "2026-12-19T21:00:00Z"}

    # الفحوص المطلوبة خضرا: من التغيير اللي شال طبقة الـreadiness، حكم الكود
    # هو اللي بيحكم على الفحوص كمان. الحالات هنا بتسأل عن البلوكات، فمن غير
    # الأرضية دي كانت هترفض بسبب المجموعة الناقصة مش بسبب البلوك.
    checks = tuple({"name": name, "status": "completed", "conclusion": "success",
                    "id": index + 1}
                   for index, name in enumerate(verdict_gate.required_contexts()[0]))

    def get(self, path):
        if path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": BASE}}
        if "/check-runs" in path:
            return {"total_count": len(self.checks), "check_runs": list(self.checks)}
        raise AssertionError("unexpected read: %s" % path)

    def issue_comments(self, number):
        return self._comments


def comment(body, comment_id, at):
    return {"id": comment_id, "body": body, "user": {"login": AUTHOR},
            "created_at": at,
            "html_url": "https://github.com/aasememam7800/sardoon/pull/173#c%d"
                        % comment_id}


def signed(body):
    return (body + "\n\nThis is the record for this head, and this is why it "
            "says what it says.\n\n\u2014 Aasem Emam, written by his assistant")


def approve_comment(comment_id=2, at="2026-12-19T21:05:00Z"):
    rec = {
        "schema": "subflow.verdict/v1", "pr": 173, "layer": "code",
        "verdict": "approve", "role": "reviewer", "issuer": AUTHOR,
        "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
        "base_sha": BASE, "scope": "engine.py", "evidence": ["7/7 checks"],
        "not_tested": [],
        "dual_coverage": {"same_person": False,
                          "rests_on": "independent review comment 99",
                          "reviewer": "reviewer-a", "head_sha": HEAD},
    }
    body = signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(rec))
    return comment(body, comment_id, at)


def readiness_comment(code_comment_id, comment_id=4,
                      at="2026-12-19T21:07:00Z"):
    """A readiness record that rests on the approval, so the only thing that
    can make readiness fail is the code layer it rests on.

    Without this the readiness layer would fail for having no record at all,
    and a case that passes that way says nothing about the ordering.
    """
    rec = {
        "schema": "subflow.verdict/v1", "pr": 173, "layer": "readiness",
        "verdict": "approve", "role": "reviewer", "issuer": AUTHOR,
        "issued_at": "2026-12-19T21:09:30Z", "head_sha": HEAD,
        "base_sha": BASE, "scope": "the checks", "evidence": ["18/18 checks"],
        "not_tested": [], "code_comment_id": code_comment_id,
    }
    body = signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(rec))
    return comment(body, comment_id, at)


NEVER_CLOSES = '<!-- subflow-verdict v1\n{"layer": "code", "pr": 173'
PROSE_IN_A_CLOSED_BLOCK = ("<!-- subflow-verdict v1\n\nMy verdict on this head "
                           "is approve, and here is why.\n\n-->")


def decide(comments):
    return verdict_gate.collect(FakeApi(comments), 173, HEAD, {AUTHOR},
                                lands=lambda head, tip: (True, ""))


class AnUnreadableBlockInTheSequence(unittest.TestCase):
    """The outcome, wherever the block sits: the layer it names cannot pass."""

    def test_before_the_approvals_the_code_layer_has_no_verdict(self):
        """A readable approval later in the thread does not undo it.

        The block is published at 21:00 and the approval at 21:05, so the block
        is genuinely earlier and the approval genuinely later. If a later
        approval could clear an unreadable block, a head could be merged by
        posting again until the parser gave up on something.
        """
        result = decide([comment(NEVER_CLOSES, 1, "2026-12-19T21:00:00Z"),
                         approve_comment(2, "2026-12-19T21:05:00Z"),
                         readiness_comment(2)])
        code = result["layers"]["code"]
        self.assertFalse(code["passed"])
        self.assertEqual("unreadable_record", code.get("refused_by"))
        # والـreadiness مرآة: ريكوردها هو اللي بيقول صفها، والقرار ما بيتحركش
        # معاها. الحالتين دول كانوا بيتأكدوا إن الـreadiness بترفض - وده رفض
        # مكانش بيوصل لقرار ولا لملف ولا لفحص، فاتشال.
        readiness = result["layers"]["readiness"]
        self.assertTrue(readiness["passed"],
                        "the readiness row refused its own approve: %s"
                        % readiness.get("reason"))
        self.assertIsNone(readiness.get("refused_by"))
        self.assertFalse(result["passed"],
                         "the decision moved with a layer that does not decide it")

    def test_after_the_approvals_the_approval_is_not_counted(self):
        """The block published after the approval it outranks.

        The approval is at 21:05 and the block at 21:08, so the block is later
        in time and not merely later in the list. Readiness has its own record
        resting on that approval, and it must refuse because the code verdict
        it rests on does not exist - not because there is no readiness record.
        """
        result = decide([approve_comment(2, "2026-12-19T21:05:00Z"),
                         comment(NEVER_CLOSES, 1, "2026-12-19T21:08:00Z"),
                         readiness_comment(2)])
        code = result["layers"]["code"]
        self.assertFalse(code["passed"])
        self.assertEqual("unreadable_record", code.get("refused_by"))
        readiness = result["layers"]["readiness"]
        self.assertTrue(readiness["passed"],
                        "the readiness row refused its own approve: %s"
                        % readiness.get("reason"))
        self.assertIsNone(readiness.get("refused_by"))
        self.assertFalse(result["passed"],
                         "the decision moved with a layer that does not decide it")

    def test_prose_inside_a_closed_block_is_not_counted(self):
        """A block that closes but carries prose instead of JSON.

        The block names no layer, so both layers are charged - nothing inside a
        block the parser cannot read is read for a reason to charge it
        elsewhere. A readable approval in the same thread does not lift it.
        """
        result = decide([approve_comment(2, "2026-12-19T21:05:00Z"),
                         comment(PROSE_IN_A_CLOSED_BLOCK, 3,
                                 "2026-12-19T21:06:00Z")])
        for layer in ("code", "readiness"):
            entry = result["layers"][layer]
            self.assertFalse(entry["passed"], layer)
            self.assertEqual("unreadable_record", entry.get("refused_by"), layer)

    def test_the_same_approval_passes_without_the_unreadable_block(self):
        """The inversion: the three cases above fail because of the block.

        Without it the identical approval passes the code layer, so a case that
        goes green here and red above is measuring the block and nothing else.
        """
        result = decide([approve_comment(2, "2026-12-19T21:05:00Z")])
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
