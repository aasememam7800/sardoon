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


if __name__ == "__main__":
    unittest.main()
