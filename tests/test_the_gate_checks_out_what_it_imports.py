# -*- coding: utf-8 -*-
"""البوابة لازم تحمّل الملفات اللي الموديولات بتاعتها بتستوردها.

العيب اللي الاختبار ده بيمسكه: `verdict-gate.yml` بيعمل checkout لخمس مسارات
بس، مش للريبو. لما `tools/verdict_record.py` بقى بيستورد `brand` (عشان اسم
المنتج ما يتكتبش كنص في أي موديول)، البوابة وقعت على `ModuleNotFoundError`
قبل ما تقرر أي حاجة - والطبقتين نشروا «مفيش قرار» كأنه فشل. الحارس هنا بيربط
الاستيرادات بالـcheckout: أي استيراد جديد مش في القايمة بيفشل هنا، مش في
الإنتاج.
"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "verdict-gate.yml")
MODULES = ("tools/verdict_gate.py", "tools/verdict_record.py")


def sparse_paths():
    text = open(WORKFLOW, encoding="utf-8").read()
    match = re.search(r"sparse-checkout: \|\n((?:\s{12}\S.*\n)+)", text)
    assert match, "the workflow has no sparse-checkout block to read"
    return [line.strip() for line in match.group(1).splitlines() if line.strip()]


def local_imports(relative):
    """الأسماء اللي بتتستورد من ملفات في الريبو، مش من المكتبة القياسية."""
    source = open(os.path.join(ROOT, relative), encoding="utf-8").read()
    tree = ast.parse(source)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    local = set()
    for name in names:
        for candidate in ("%s.py" % name, os.path.join("tools", "%s.py" % name)):
            if os.path.exists(os.path.join(ROOT, candidate)):
                local.add(candidate.replace(os.sep, "/"))
    return local


class TheGateCheckoutTest(unittest.TestCase):
    def test_every_module_the_gate_imports_is_in_its_checkout(self):
        checked_out = set(sparse_paths())
        missing = []
        for module in MODULES:
            for imported in local_imports(module):
                if imported not in checked_out:
                    missing.append("%s imports %s, which the sparse checkout does not fetch"
                                   % (module, imported))
        self.assertEqual(
            missing, [],
            "the gate checks out only %s, so a module it imports but does not fetch kills it "
            "before it can decide anything: %s" % (sorted(checked_out), "; ".join(missing)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
