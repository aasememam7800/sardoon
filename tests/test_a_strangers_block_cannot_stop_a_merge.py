# -*- coding: utf-8 -*-
"""A stranger's malformed block must not be able to stop our merge.

Measured on 28 December: a reviewer posted a verdict block whose signature line
the strict reader refuses, and because an uncounted block failed the layer it
named, our own valid approve could not carry #668. Anyone with comment
permission could stop any pull request by posting a badly-formed block - a
denial of service on the merge path.

The rule, both halves: an uncounted block from another issuer is named in the
log and does not fail the layer, and an uncounted block from the same issuer as
the record being decided still refuses it. The second half is what makes the
first safe: our own malformed record still fails closed.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import verdict_record as vr  # noqa: E402

HEAD = "b78bd6cee548e4541cea5cf6a95aa66239f29726"


def chosen(author="aasememam7800"):
    return {"comment_id": 11, "author": author,
            "record": {"issuer": "aasememam7800", "layer": "code",
                       "verdict": "approve", "head_sha": HEAD,
                       "_issued": 0.0, "issued_at": "2026-12-27T22:00:00Z",
                       "not_tested": []}}


def unreadable(author, comment_id=99):
    return {"comment_id": comment_id, "author": author, "layers": ["code"],
            "message": "the signature line names nobody the gate can read"}


def note(unreadable_blocks, decided=None):
    entry = {"passed": True}
    ctx = {"head_sha": HEAD, "unreadable": unreadable_blocks}
    vr._note_uncounted(entry, "code", [], decided or chosen(), ctx)
    return entry


class AStrangersBlockCannotStopAMergeTest(unittest.TestCase):

    def test_another_issuers_bad_block_leaves_the_layer_standing(self):
        entry = note([unreadable("mohamed-reviewer")])
        self.assertTrue(entry["passed"],
                        "a stranger's malformed block failed the layer: %s"
                        % entry.get("reason"))

    def test_another_issuers_bad_block_is_still_named(self):
        entry = note([unreadable("mohamed-reviewer", comment_id=4242)])
        text = " ".join(entry.get("notes") or []) + " " + str(entry.get("reason") or "")
        self.assertIn("4242", text,
                      "the ignored block was dropped instead of named in the log")

    def test_our_own_bad_block_still_refuses_the_layer(self):
        entry = note([unreadable("aasememam7800")])
        self.assertFalse(entry["passed"],
                         "our own malformed block no longer fails the layer")
        self.assertEqual("unreadable_record", entry.get("refused_by"))

    def test_the_same_rule_holds_when_the_block_names_no_layer(self):
        stranger = unreadable("mohamed-reviewer")
        stranger["layers"] = []
        self.assertTrue(note([stranger])["passed"])
        ours = unreadable("aasememam7800")
        ours["layers"] = []
        self.assertFalse(note([ours])["passed"])


if __name__ == "__main__":
    unittest.main()


class AReviewArtefactIsNotAskedToCiteOneTest(unittest.TestCase):
    """The review itself is not refused for not citing a review.

    Every reviewer record was refused by the independence check for carrying no
    `dual_coverage`, so a reviewer could not post the one comment a code record
    rests on - circular. A record that declares itself the review artefact is
    exempt from that check, and the declaration only stands with a reviewer's
    signature: the author's form is a flag for turning the check off.
    """

    def record(self, **extra):
        record = {"schema": "subflow.verdict/v1", "pr": 668, "layer": "code",
                  "verdict": "approve", "issuer": "aasememam7800",
                  "issued_at": "2026-12-27T23:00:00Z", "head_sha": HEAD,
                  "base_sha": "405e5b06b46550b62af1e408592f0ae7acbc550d",
                  "scope": "the review", "evidence": ["read it"],
                  "not_tested": ["nothing"]}
        record.update(extra)
        return record

    def test_the_review_artefact_is_not_asked_for_another_review(self):
        record = vr.validate(self.record(review_artefact=True))
        self.assertIsNone(vr.independence_problem(record, {"head_sha": HEAD,
                                                          "comment_ids": [1]}))

    def test_a_record_that_is_not_a_review_still_has_to_cite_one(self):
        record = vr.validate(self.record())
        self.assertIsNotNone(vr.independence_problem(record, {"head_sha": HEAD,
                                                             "comment_ids": [1]}))

    def test_the_declaration_only_stands_with_a_reviewers_signature(self):
        body = ("**The review, code layer.**\n\n"
                "\u2014 Aasem Emam, written by his assistant\n")
        record = vr.validate(self.record(review_artefact=True))
        why = vr.check_prose(body, record)
        self.assertIsNotNone(why, "an author-signed record declared itself a review")
        reviewer = ("**The review, code layer.**\n\n"
                    "\u2014 role: independent-reviewer-B, agent: agent-01, "
                    "written by his assistant\n")
        self.assertIsNone(vr.check_prose(reviewer, record))
