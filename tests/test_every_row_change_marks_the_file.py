# -*- coding: utf-8 -*-
"""كل تغيير في السطور لازم يعلّم الملف إنه فيه تعديل - أو يقول ليه لأ.

العيب اللي اتلاقى مرتين في ليلة واحدة: دالة بتغيّر السطور وبتبدأ مؤقّت الحفظ
وبتسيب علامة «فيه تعديل مش محفوظ» زي ما هي، فالحفظ التلقائي بيرجع قبل ما يكتب،
والملف بيفضل بالنص القديم، والتصدير والحرق بياخدوه. التراجع كان واحد، والترتيب
كان التاني.

فحص واحد لاتنين مش كفاية: المرة الجاية هتكون دالة تالتة، ومحدش هيلاحظها لأن
الشاشة بتتغيّر والملف ما بيتغيّرش. الفحص هنا بيقرا `subflow_qt/state.py` نفسه
بالـAST وبيعدّ الدوال اللي بتغيّر السطور من غير ما تعلّم العلم - والقايمة دي
مقفولة: دالة جديدة بتغيّر السطور ومالهاش علم بتفشل الفحص، وأي دالة في القايمة
بتبقى كذبة أول ما تعلّم العلم.
"""
import ast
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE = os.path.join(ROOT, "subflow_qt", "state.py")

# كل واحدة من دول بتغيّر السطور من غير ما تعلّم العلم، ولها سبب مكتوب:
# التحميل والعرض بيستبدلوا المحتوى كله، فمفيش نص قديم على القرص يقدر يبقى
# قديم - الملف اللي على القرص هو اللي اتقرا منه. `_apply` مش مسار لوحده:
# بينادي عليه `undo` و`redo` بس، والاتنين بيعلّموا العلم بأنفسهم.
DECLARED = {
    "__init__": "no file yet; nothing on disk can be stale",
    "load": "the rows come from the file, so the file cannot be behind them",
    "show_live": "the live transcript has no path and is read-only by design",
    "_apply": "only undo and redo call it, and both set the flag themselves",
}

ROW_FIELDS = ("text", "start", "end", "confidence", "flagged", "blocked")


def _mutates(node):
    """Does this function assign to the rows, or setattr on a row?"""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Assign):
            for target in sub.targets:
                if isinstance(target, ast.Attribute):
                    if target.attr == "lines" and isinstance(target.value, ast.Name) \
                            and target.value.id == "self":
                        return True
                    if target.attr in ROW_FIELDS:
                        return True
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) \
                and sub.func.id == "setattr":
            return True
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) \
                and sub.func.attr == "_apply":
            return True
    return False


def _marks(node):
    """Does this function set the dirty flag, directly or through _touch?"""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) \
                and sub.func.attr == "_touch":
            return True
        if isinstance(sub, ast.Assign):
            for target in sub.targets:
                if isinstance(target, ast.Attribute) and target.attr == "_dirty" \
                        and isinstance(target.value, ast.Name) and target.value.id == "self" \
                        and isinstance(sub.value, ast.Constant) and sub.value.value is True:
                    return True
    return False


def _lineset(tree):
    """The class that owns the file. `Batch.set_state` also sets row fields, and it is
    not a row editor: it copies a queue entry's state, and the queue is not written
    to the subtitle file."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "LineSet":
            return node
    return None


def unmarked():
    tree = ast.parse(open(STATE, encoding="utf-8").read())
    owner = _lineset(tree)
    found = {}
    for node in ast.walk(owner):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if _mutates(node) and not _marks(node):
            found[node.name] = node.lineno
    return found


class EveryRowChangeMarksTheFileTest(unittest.TestCase):
    def test_no_row_change_leaves_the_file_unmarked(self):
        found = unmarked()
        undeclared = sorted(name for name in found if name not in DECLARED)
        self.assertEqual(
            undeclared, [],
            "these functions change the rows and never mark the file dirty, so the "
            "autosave returns before writing and the export and the burn read the old "
            "rows: %r. Either they call _touch() or they are added to DECLARED with the "
            "reason they cannot leave the file stale." % (undeclared,))

    def test_every_declared_function_still_needs_its_reason(self):
        found = unmarked()
        stale = sorted(name for name in DECLARED if name not in found)
        self.assertEqual(
            stale, [],
            "these are declared as changing the rows without marking the file, and they "
            "no longer do: %r. The declaration is a claim, and a claim that outlives its "
            "subject is the thing this file exists to stop." % (stale,))

    def test_the_scan_sees_the_two_that_were_found_by_hand(self):
        """الحالتين اللي اتلاقوا بالعين لازم يكونوا مرئيين للفحص.

        لو الفحص ما شافهمش، يبقى هو مش بيلاقي حاجة أصلًا - وده بالظبط شكل
        الحارس اللي بيعدّي على كل حاجة.
        """
        tree = ast.parse(open(STATE, encoding="utf-8").read())
        names = {node.name: node for node in ast.walk(_lineset(tree))
                 if isinstance(node, ast.FunctionDef)}
        for name in ("undo", "redo", "tidy", "set_text", "set_time"):
            self.assertIn(name, names, "the scan cannot find %s at all" % name)
            self.assertTrue(_mutates(names[name]),
                            "%s changes the rows and the scan did not see it" % name)


if __name__ == "__main__":
    unittest.main()
