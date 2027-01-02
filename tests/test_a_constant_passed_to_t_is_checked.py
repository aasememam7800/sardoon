# -*- coding: utf-8 -*-
"""الجملة اللي في ثابت بيتنادى عليها بـt لازم تتحسب على الجدول.

العيب اللي الملف ده بيقفله: `COMPLETENESS_HOLE_WITH_SPEECH` و
`COMPLETENESS_HOLE_UNMEASURED` مكتوبين كـثوابت في `video_clean.py`، وبيتنادوا
`t(NAME) % arguments`. القاعدة اللي اسمها «6 كل نص t() موجود» بتقرا
`ast.Constant` بس، فالثابت مش شايفاها - والقاعدة طلعت PASS على شجرة الجملتين
فيها مش مترجمتين. يعني الحاجز اللي المفروض يمسك الشكل ده أعمى عنه بالظبط.

والقاعدة الناقصة مش نظرية: الجملتين هما اللي بيشوفهم الشخص لحظة ما الملف
بيتوقف، وفي الواجهة العربي كانوا بيوصلوا إنجليزي جانب سطر الحالة العربي.
"""
import ast
import io
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import check_release  # noqa: E402

LANG = os.path.join(ROOT, "lang.json")
SOURCE = os.path.join(ROOT, "video_clean.py")
CONSTANTS = ("COMPLETENESS_HOLE_WITH_SPEECH", "COMPLETENESS_HOLE_UNMEASURED")


def module_constants(tree):
    """كل ثابت نصّي على مستوى الموديول، بالاسم."""
    found = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, SyntaxError):
            continue
        if isinstance(value, str):
            found[target.id] = value
    return found


def placeholders(text):
    """علامات النسبة في ترتيبها، مش كمجموعة: الترتيب هو اللي بيحمي الرقم."""
    return [token for token in str(text).split() if "%" in token]


class TheHoleSentencesAreTranslated(unittest.TestCase):
    def setUp(self):
        with io.open(LANG, encoding="utf-8") as handle:
            self.strings = json.load(handle)
        with io.open(SOURCE, encoding="utf-8") as handle:
            self.tree = ast.parse(handle.read())
        self.constants = module_constants(self.tree)

    def test_both_sentences_are_keys_in_both_languages(self):
        for name in CONSTANTS:
            with self.subTest(constant=name):
                sentence = self.constants.get(name)
                self.assertTrue(sentence, "%s is not a module-level string" % name)
                for language in ("ar", "en"):
                    self.assertIn(
                        sentence, self.strings.get(language) or {},
                        "%s is not a key in lang.json[%r], so t() hands back the "
                        "English sentence" % (name, language))

    def test_the_three_placeholders_stand_in_the_same_order_in_both(self):
        for name in CONSTANTS:
            with self.subTest(constant=name):
                sentence = self.constants[name]
                arabic = self.strings["ar"][sentence]
                english = self.strings["en"][sentence]
                self.assertEqual(
                    placeholders(arabic), placeholders(english),
                    "%s reorders the %% placeholders between the languages: a "
                    "translator who swaps them shows the wrong number "
                    "confidently" % name)
                self.assertEqual(len(placeholders(english)), 3)


class TheRuleResolvesAConstantPassedToT(unittest.TestCase):
    """القاعدة بتقرا الاسم، مش النص الحرفي بس."""

    def test_a_module_level_constant_is_resolved_to_its_sentence(self):
        tree = ast.parse('SENTENCE = "a sentence nobody translated"\n'
                         't(SENTENCE)\n')
        keys = [key for _line, key in check_release.t_string_keys(tree)]
        self.assertEqual(keys, ["a sentence nobody translated"])

    def test_a_literal_is_still_resolved(self):
        tree = ast.parse('t("a literal")\n')
        keys = [key for _line, key in check_release.t_string_keys(tree)]
        self.assertEqual(keys, ["a literal"])

    def test_a_name_that_is_not_a_module_constant_is_not_invented(self):
        tree = ast.parse('def f(message):\n    t(message)\n')
        keys = [key for _line, key in check_release.t_string_keys(tree)]
        self.assertEqual(keys, [])

    def test_the_rule_reports_a_constant_that_is_not_in_the_table(self):
        tree = ast.parse('SENTENCE = "a sentence nobody translated"\n'
                         't(SENTENCE)\n')
        keys = {key for _line, key in check_release.t_string_keys(tree)}
        table = set(json.loads(io.open(LANG, encoding="utf-8").read())["ar"])
        self.assertTrue(keys - table, "the rule would pass a sentence the table "
                                      "does not carry")

    def test_the_two_hole_constants_are_seen_by_the_rule_on_this_tree(self):
        with io.open(SOURCE, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        keys = {key for _line, key in check_release.t_string_keys(tree)}
        constants = module_constants(tree)
        for name in CONSTANTS:
            with self.subTest(constant=name):
                self.assertIn(constants[name], keys,
                              "%s is passed to t() by name and the rule did not "
                              "resolve it" % name)


if __name__ == "__main__":
    unittest.main()
