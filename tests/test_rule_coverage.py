# -*- coding: utf-8 -*-
"""كل قاعدة في البوابة معاها إثبات إنها قاعدة: تست بيحمّر لما تتشال.

وجود تست مش إثبات. على #669 نزل نص قاعدة «بلوك من غير مؤلف» وعشر حالات خضرا
مش بتلمسها، والمراجع عكس القاعدة على الرأس المدموج وكل التستات فضلت خضرا.
الحالات هنا بتحمي المانيفست نفسه: مدخل قديم، أو تغيير مش بيغيّر حاجة، أو قاعدة
بتفضل خضرا بعد ما تتشال - كلهم بيبانوا مشكلة، مش صمت.
"""
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import rule_coverage  # noqa: E402


def entry(**overrides):
    base = {
        "id": "a-rule", "file": "tools/verdict_record.py",
        "branch": "what the rule decides", "marker": "def timing_signal(",
        "mutation": {"find": "    if before(declared) == before(published):",
                     "replace": "    if True:"},
        "test": "tests/test_verdict_record.py::TheTwoTimesOfARecord."
                "test_the_decision_carries_the_signal_when_the_times_straddle_the_merge",
    }
    base.update(overrides)
    return base


class TheManifestDescribesRulesThatExist(unittest.TestCase):
    def test_the_manifest_in_the_tree_has_no_problems(self):
        self.assertEqual([], rule_coverage.problems(rule_coverage.load()))

    def test_a_stale_marker_is_a_problem(self):
        found = rule_coverage.problems([entry(marker="a function that was removed")])
        self.assertTrue(any("is not in" in line for line in found), found)

    def test_a_mutation_that_changes_nothing_is_a_problem(self):
        found = rule_coverage.problems(
            [entry(mutation={"find": "text that is not there", "replace": ""})])
        self.assertTrue(any("would change nothing" in line for line in found), found)

    def test_a_manual_entry_without_a_reason_is_a_problem(self):
        found = rule_coverage.problems([entry(mode="manual")])
        self.assertTrue(any("has to say why" in line for line in found), found)

    def test_a_test_path_naming_a_class_that_is_not_there_is_a_problem(self):
        found = rule_coverage.problems(
            [entry(test="tests/test_verdict_record.py::NoSuchClass.test_nothing")])
        self.assertTrue(any("has no class" in line for line in found), found)

    def test_the_same_id_twice_is_a_problem(self):
        found = rule_coverage.problems([entry(), entry()])
        self.assertTrue(any("used twice" in line for line in found), found)


class TheRunnerOnlyAcceptsARuleThatReddens(unittest.TestCase):
    def tree(self, text="the rule\n"):
        directory = tempfile.mkdtemp()
        path = os.path.join(directory, "rule.py")
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return directory, path

    def one(self, green):
        directory, path = self.tree()
        item = {"id": "a-rule", "file": "rule.py", "test": "tests/nothing.py",
                "mutation": {"find": "the rule", "replace": "nothing"}}
        out = io.StringIO()
        red = rule_coverage.run([item], root=directory, stream=out,
                                runner=lambda test, root: green)
        return red, out.getvalue(), path

    def test_a_rule_that_stays_green_is_not_a_rule(self):
        red, text, _path = self.one(green=True)
        self.assertEqual(1, red)
        self.assertIn("NOT A RULE", text)

    def test_a_rule_that_reddens_is_counted(self):
        red, text, _path = self.one(green=False)
        self.assertEqual(0, red)
        self.assertIn("ok", text)

    def test_the_file_goes_back_the_way_it_was(self):
        _red, _text, path = self.one(green=False)
        self.assertEqual("the rule\n", io.open(path, encoding="utf-8").read())


class TheRuleCoversItself(unittest.TestCase):
    """القاعدة بتحمي نفسها: مانيفست فيه قاعدة بلا إثبات بيترفض."""

    def test_the_runner_has_its_own_entry(self):
        ids = [item.get("id") for item in rule_coverage.load()]
        self.assertIn("the-runner-refuses-a-rule-that-stays-green", ids,
                      "the runner's own rule has no entry, so a change that "
                      "stops it refusing would be invisible")
