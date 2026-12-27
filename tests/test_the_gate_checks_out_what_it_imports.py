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
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
MODULES = ("tools/verdict_gate.py", "tools/verdict_record.py")


def workflows_that_run_the_gate():
    """كل workflow بيشغّل البوابة، مش الأشهر واحد بس.

    القايمة كانت بتتقري من `verdict-gate.yml` لوحده، وفي الشجرة نسخة تانية
    منها في `verdict-gate-rehearsal.yml`. الحارس على نسخة واحدة بيسيب التانية
    تنحرف وتبان خضراء، وده نفس العيب اللي بيحرسه - على مستوى فوقه.
    """
    found = []
    for name in sorted(os.listdir(WORKFLOWS)):
        if not name.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(WORKFLOWS, name)
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        if "tools/verdict_gate.py" in text:
            found.append(path)
    assert found, "no workflow runs tools/verdict_gate.py"
    return found


def sparse_paths(workflow=None):
    workflow = workflow or workflows_that_run_the_gate()[0]
    with open(workflow, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(r"sparse-checkout: \|\n((?:\s{12}\S.*\n)+)", text)
    assert match, "%s has no sparse-checkout block to read" % workflow
    return [line.strip() for line in match.group(1).splitlines() if line.strip()]


def local_imports(relative):
    """الأسماء اللي بتتستورد من ملفات في الريبو، مش من المكتبة القياسية."""
    with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
        source = handle.read()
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
    def test_every_module_the_gate_imports_is_in_every_checkout(self):
        """كل نسخة من البوابة بتشغّل، مش اللي في `verdict-gate.yml` بس."""
        failures = []
        for workflow in workflows_that_run_the_gate():
            checked_out = set(sparse_paths(workflow))
            missing = []
            for module in MODULES:
                for imported in local_imports(module):
                    if imported not in checked_out:
                        missing.append("%s imports %s, which the sparse checkout does not fetch"
                                       % (module, imported))
            if missing:
                failures.append(
                    "%s checks out only %s, so a module the gate imports but does not fetch "
                    "kills it before it can decide anything: %s"
                    % (os.path.basename(workflow), sorted(checked_out), "; ".join(missing)))
        self.assertEqual(failures, [], "\n".join(failures))

    def test_the_gate_is_run_by_the_workflows_this_reads(self):
        """حارس على الحارس: لو الاسم اتغيّر، اللف بيسكت بدل ما يفحص."""
        names = [os.path.basename(path) for path in workflows_that_run_the_gate()]
        self.assertIn("verdict-gate.yml", names)


if __name__ == "__main__":
    unittest.main(verbosity=2)
