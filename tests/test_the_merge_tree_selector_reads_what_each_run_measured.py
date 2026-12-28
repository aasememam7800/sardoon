# -*- coding: utf-8 -*-
"""اختيار الهوية المتجرّبة: دالة بحتة، وحالة واحدة على التوصيل.

الاختيار نفسه في `tools/merge_tree_gate.py`: بياخد اللي كل run قاسه وبيرجّع
قرار. الشجرة والأبوين بترتيبهم هما اللي بيقولوا إيه اللي اتقاس؛ الكوميت مش
داخل، لأنه بيتغيّر لما الـmerge ref يتبنى تاني من غير ما يتغيّر المقاس
(d9987c9e: 60149e3b وc91368e0، شجرة واحدة، وهي اللي نزلت).

الملف ده ما بيشغّلش shell ولا بيحتاج gh ولا bash: الحالات بتغذّي الدالة
مباشرة، فبتشتغل على كل runner بنفس المعنى. التوصيل في الـworkflow بيتقرا
كنص، عشان لو النداء اتشال أو الافتراضي اتغيّر يبان من غير شبكة.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import merge_tree_gate as gate  # noqa: E402

WORKFLOW = os.path.join(HERE, ".github", "workflows", "quality-gates.yml")

BASE = "5" * 40
HEAD = "3" * 40
TREE = "4" * 40


def identity(tree=TREE, parents=None, commit=None):
    return {"commit": commit or "6" * 40, "tree": tree,
            "parents": list(parents or [BASE, HEAD])}


class TheChosenIdentityIsTheOneTheyAgreeOn(unittest.TestCase):

    def test_the_same_tree_and_parents_agree_even_with_different_commits(self):
        """runين على نفس الرأس: الـmerge ref اتبنى تاني، فالكوميت مختلف والمقاس واحد."""
        chosen, reason = gate.choose_measured_identity(
            [identity(commit="6" * 40), identity(commit="c" * 40)])
        self.assertEqual("", reason, "two runs that measured one tree were refused")
        self.assertIsNotNone(chosen)

    def test_a_different_tree_is_refused(self):
        chosen, reason = gate.choose_measured_identity(
            [identity(), identity(tree="0" * 40)])
        self.assertIsNone(chosen)
        self.assertIn("measured different things", reason)

    def test_a_different_parent_is_refused(self):
        chosen, reason = gate.choose_measured_identity(
            [identity(), identity(parents=[BASE, "9" * 40])])
        self.assertIsNone(chosen)
        self.assertIn("measured different things", reason)

    def test_the_parents_in_another_order_are_refused(self):
        """الترتيب جزء من اللي اتقاس: [a, b] مش [b, a]."""
        chosen, reason = gate.choose_measured_identity(
            [identity(), identity(parents=[HEAD, BASE])])
        self.assertIsNone(chosen)
        self.assertIn("measured different things", reason)

    def test_one_parent_is_not_an_identity(self):
        record = identity(parents=[BASE])
        self.assertIn("exactly two", gate.identity_shape(record) or "")

    def test_no_tree_is_not_an_identity(self):
        record = {"commit": "6" * 40, "parents": [BASE, HEAD]}
        self.assertIn("tree", gate.identity_shape(record) or "")

    def test_parents_as_a_string_are_not_an_identity(self):
        record = {"commit": "6" * 40, "tree": TREE, "parents": "%s,%s" % (BASE, HEAD)}
        self.assertIn("not a list", gate.identity_shape(record) or "")

    def test_a_tree_that_is_not_an_id_is_not_an_identity(self):
        record = identity(tree=12345)
        self.assertIn("forty-character", gate.identity_shape(record) or "")

    def test_no_candidates_is_refused(self):
        chosen, reason = gate.choose_measured_identity([])
        self.assertIsNone(chosen)
        self.assertIn("no candidate", reason)


class TheStepAsksTheToolForTheDecision(unittest.TestCase):
    """حالة توصيل واحدة: الـworkflow بينادي الدالة، والافتراضي gh."""

    def test_the_step_asks_for_the_choice_and_defaults_to_gh(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("--choose-identity", text,
                      "the step does not ask the tool to choose")
        self.assertIn('GH="${SUBFLOW_GH:-gh}"', text,
                      "the step does not default to gh when SUBFLOW_GH is unset")
        self.assertIn('echo "gh executable: $GH"', text,
                      "the step does not log the executable it used")
        self.assertIn("tr -d '\\r'", text,
                      "the run id is not stripped of a carriage return where it is parsed")


if __name__ == "__main__":
    unittest.main()
