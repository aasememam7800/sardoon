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


def unreadable(author, comment_id=99, head=HEAD):
    return {"comment_id": comment_id, "author": author, "layers": ["code"],
            "head_sha": head,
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

    def test_a_block_that_names_no_author_at_all_is_treated_as_ours(self):
        """Row 117: an unknown identity is not a friendly one.

        The reviewer inverted this half of the rule on the merged head and every
        case in this file stayed green, because every other case passes an
        author. This one passes none.
        """
        entry = note([unreadable("")])
        self.assertFalse(entry["passed"],
                         "a malformed block that names no author left the layer standing")
        self.assertEqual("unreadable_record", entry.get("refused_by"))

    def test_the_rule_that_decides_it_is_the_one_for_an_unnamed_block(self):
        """Ask the rule itself, so inverting it reddens this case and not the log."""
        ours, strangers = vr._by_issuer([unreadable("")], chosen())
        self.assertEqual(1, len(ours), "an unnamed block was counted as a stranger's")
        self.assertEqual([], strangers)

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


class AnAmbiguousBlockFailsClosedTest(unittest.TestCase):
    """A block naming two heads is bound to none, and ambiguity fails closed.

    Taking the first sha in the text would let one of ours carry a stale sha
    above the real one and be filed as "about another head" - our own broken
    record would pass. So `_head_in` returns the head only when the text names
    exactly one; none or several means none, and a block bound to no head goes
    into the author check.
    """

    def test_two_heads_in_our_block_fail_it(self):
        entry = {"passed": True}
        block = unreadable("aasememam7800")
        block["head_sha"] = ""
        vr._note_uncounted(entry, "code", [],
                           {"comment_id": 11, "author": "aasememam7800",
                            "record": {"issuer": "aasememam7800", "head_sha": HEAD,
                                       "verdict": "approve", "_issued": 0.0,
                                       "issued_at": "2026-12-27T22:00:00Z"}},
                           {"head_sha": HEAD, "unreadable": [block]})
        self.assertFalse(entry["passed"], "an ambiguous block of ours passed")

    def test_two_heads_in_a_strangers_block_are_ignored(self):
        entry = {"passed": True}
        block = unreadable("mohamed-reviewer")
        block["head_sha"] = ""
        vr._note_uncounted(entry, "code", [],
                           {"comment_id": 11, "author": "aasememam7800",
                            "record": {"issuer": "aasememam7800", "head_sha": HEAD,
                                       "verdict": "approve", "_issued": 0.0,
                                       "issued_at": "2026-12-27T22:00:00Z"}},
                           {"head_sha": HEAD, "unreadable": [block]})
        self.assertTrue(entry["passed"])

    def test_a_block_naming_exactly_one_other_head_is_ignored(self):
        entry = {"passed": True}
        block = unreadable("aasememam7800",
                           head="b7085f2294569b03143719997424c230f8d88dc1")
        vr._note_uncounted(entry, "code", [],
                           {"comment_id": 11, "author": "aasememam7800",
                            "record": {"issuer": "aasememam7800", "head_sha": HEAD,
                                       "verdict": "approve", "_issued": 0.0,
                                       "issued_at": "2026-12-27T22:00:00Z"}},
                           {"head_sha": HEAD, "unreadable": [block]})
        self.assertTrue(entry["passed"])


class TheHeadIsReadFromTheTextTest(unittest.TestCase):
    """`_head_in` reads the `head_sha` key, not "any sha in the text".

    The real sample is comment 8133030397 on #668: a verdict block naming
    `b7085f22...` as its head and `405e5b06...` as its base. A reader that took
    any sha, or the first one, called that ambiguous or read the base as the
    head; a reader that looks at the key sees one head. These cases use that
    block's own text.
    """
    REAL_HEAD = "b7085f2294569b03143719997424c230f8d88dc1"
    REAL_BASE = "405e5b06b46550b62af1e408592f0ae7acbc550d"

    def head_in(self, text):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import verdict_gate
        return verdict_gate._head_in(text)

    def real_block(self):
        return ('{\n  "schema": "subflow.verdict/v1",\n'
                '  "head_sha": "%s",\n  "base_sha": "%s"\n}'
                % (self.REAL_HEAD, self.REAL_BASE))

    def test_a_head_and_a_base_read_as_one_head(self):
        """The case that held #668: two shas, one head_sha."""
        self.assertEqual(self.REAL_HEAD, self.head_in(self.real_block()))

    def test_the_bare_form_is_read_too(self):
        self.assertEqual(self.REAL_HEAD,
                         self.head_in("head_sha: %s\nbase_sha: %s"
                                      % (self.REAL_HEAD, self.REAL_BASE)))

    def test_two_different_head_sha_values_are_ambiguous(self):
        self.assertEqual("", self.head_in('"head_sha": "%s", "head_sha": "%s"'
                                          % (self.REAL_HEAD, self.REAL_BASE)))

    def test_no_head_sha_at_all_is_empty(self):
        self.assertEqual("", self.head_in('"base_sha": "%s"' % self.REAL_BASE))


if __name__ == "__main__":
    unittest.main()


