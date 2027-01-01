# -*- coding: utf-8 -*-
"""حالة كتبت كلاس اختبار على fixture مستورد من غير `unittest.TestCase`.

البوّابات الساكنة بتقرا الشجرة من غير تنفيذ، فلما الكلاس بيورث اسمًا مستوردًا
مش عارفة تحلّه، فبتسقط ميثوداته من قايمتها. الملف بيفضل معدودًا، والـshard
اللي بياخده بيقول نجاح وهو شغّل حالة أقل - والفرق ده بيبان في خطوة اكتشاف
واحدة في CI، مش في الشارد اللي الحالة فيه.

الحالة دي بتقيس الشكل ده في الشجرة نفسها، وبتحرسه: كلاس اختبار لازم يكون فيه
أساس البوّابة الساكنة تعرفه.
"""
import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")


def classes_without_a_visible_base(source, filename="tests/test_planted.py"):
    """(الملف::الكلاس, الأساسات) لكل كلاس اختبار مفيش في أساساته TestCase معروف."""
    tree = ast.parse(source)
    defined = {}
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imported.add((alias.asname or alias.name).split(".")[0])
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            defined[node.name] = node.bases

    def resolves(name, seen=None):
        """الاسم بيرجع لـTestCase؟ المستورد المجهول لأ، واللي في الملف بيتحل."""
        seen = seen or set()
        if name in seen:
            return False
        seen.add(name)
        if name in ("TestCase", "unittest.TestCase"):
            return True
        for base in defined.get(name, []):
            if isinstance(base, ast.Attribute) and base.attr == "TestCase":
                return True
            if isinstance(base, ast.Name):
                if base.id in defined and resolves(base.id, seen):
                    return True
                if base.id in ("TestCase",) and "unittest" in imported:
                    return True
        return False

    found = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        has_case = any(isinstance(item, ast.FunctionDef)
                       and item.name.startswith("test_") for item in node.body)
        if not has_case:
            continue
        bases = [base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "?")
                 for base in node.bases]
        if any(isinstance(base, ast.Attribute) and base.attr == "TestCase"
               for base in node.bases):
            continue
        if any(isinstance(base, ast.Name) and resolves(base.id) for base in node.bases):
            continue
        found.append(("%s::%s" % (filename, node.name), tuple(bases)))
    return found


class EveryTestClassHasABaseTheGatesCanSee(unittest.TestCase):
    def test_no_case_in_the_tree_is_invisible_to_the_static_gates(self):
        offenders = []
        for name in sorted(os.listdir(TESTS)):
            if not (name.startswith("test_") and name.endswith(".py")):
                continue
            path = os.path.join(TESTS, name)
            with open(path, encoding="utf-8") as handle:
                offenders.extend(classes_without_a_visible_base(
                    handle.read(), "tests/" + name))
        self.assertEqual([], offenders,
                         "a test class the static gates cannot resolve: its cases are "
                         "dropped while the file still reports success - %r" % (offenders,))

    def test_a_planted_class_with_an_unresolvable_base_is_named(self):
        source = (
            "import unittest\n"
            "from some_fixture import _ChainFixture\n\n\n"
            "class Planted(_ChainFixture):\n"
            "    def test_something(self):\n"
            "        pass\n")
        found = classes_without_a_visible_base(source)
        self.assertEqual([("tests/test_planted.py::Planted", ("_ChainFixture",))], found,
                         "the shape that lost a case tonight is not reported: %r" % (found,))

    def test_the_same_class_is_fine_once_the_case_base_is_named(self):
        source = (
            "import unittest\n"
            "from some_fixture import _ChainFixture\n\n\n"
            "class Planted(_ChainFixture, unittest.TestCase):\n"
            "    def test_something(self):\n"
            "        pass\n")
        self.assertEqual([], classes_without_a_visible_base(source))

    def test_a_fixture_defined_here_is_resolved(self):
        source = (
            "import unittest\n\n\n"
            "class Base(unittest.TestCase):\n"
            "    pass\n\n\n"
            "class Child(Base):\n"
            "    def test_something(self):\n"
            "        pass\n")
        self.assertEqual([], classes_without_a_visible_base(source),
                         "a base defined in the same file was treated as invisible")


    def test_a_base_two_levels_up_is_still_resolved(self):
        """سلسلة من fixtureين: الأساس البعيد هو اللي بيخلّي الكلاس اختبارًا."""
        source = (
            "import unittest\n\n\n"
            "class Base(unittest.TestCase):\n"
            "    pass\n\n\n"
            "class Middle(Base):\n"
            "    pass\n\n\n"
            "class Child(Middle):\n"
            "    def test_something(self):\n"
            "        pass\n")
        self.assertEqual([], classes_without_a_visible_base(source),
                         "a case two levels below its TestCase was called invisible")


if __name__ == "__main__":
    unittest.main()
