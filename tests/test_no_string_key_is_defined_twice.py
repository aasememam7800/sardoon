# -*- coding: utf-8 -*-
"""مفتاح النص بيتكتب مرة واحدة، وإلا الكلمة اللي على الشاشة بيقررها الترتيب.

العيب: `subflow_qt/strings.py` كان فيه تلات مفاتيح مكتوبة مرتين - `font_size`،
`engine_key_missing`، `engine_key_vault_failed`. القاموس في بايثون بياخد الأخير
ويسكت، فالنص الأول كان ميتًا: أي حد بيعدّله بيعدّل حاجة مش بتتعرض، والنص اللي
بيظهر محدش يعرف مين اختاره.

الاختبار بيقرا الملف كـAST مش كنص: القاموس بيتفكّ لمفاتيحه، والتكرار بيتقال
بالسطرين.
"""
import ast
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRINGS = os.path.join(ROOT, "subflow_qt", "strings.py")


def duplicate_keys():
    tree = ast.parse(io.open(STRINGS, encoding="utf-8").read(), filename="strings.py")
    seen, duplicates = {}, []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        local = {}
        for key in node.keys:
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                continue
            if key.value in local:
                duplicates.append((key.value, local[key.value], key.lineno))
            else:
                local[key.value] = key.lineno
    return duplicates


class NoStringKeyIsDefinedTwice(unittest.TestCase):
    def test_no_key_appears_twice_in_one_dictionary(self):
        duplicates = duplicate_keys()
        self.assertEqual([], duplicates,
                         "these keys are written twice in the same dictionary, so the last one "
                         "wins and the first is dead text nobody can see: %s"
                         % ", ".join("%s (%d and %d)" % item for item in duplicates))


if __name__ == "__main__":
    unittest.main(verbosity=2)
