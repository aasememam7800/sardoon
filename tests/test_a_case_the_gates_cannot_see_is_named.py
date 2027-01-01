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
import glob
import os
import shutil
import tempfile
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


def walk(root):
    """(المخالفون، عدد الملفات اللي اتقرت، عدد كلاسات الاختبار اللي اتشافت).

    العددين التانيين مش تزيين: حارس بيقول «مفيش» وهو ما بصّش على حاجة هو
    أسوأ من حارس غايب، لأنه بيتصدّق. اللي بيتقرا بيتعدّ، والعدد بيتقال.
    """
    files = sorted(glob.glob(os.path.join(root, "**", "test_*.py"), recursive=True))
    offenders = []
    classes = 0
    for path in files:
        relative = os.path.relpath(path, os.path.dirname(root)).replace(os.sep, "/")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        offenders.extend(classes_without_a_visible_base(source, relative))
        tree = ast.parse(source)
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and any(
                    isinstance(item, ast.FunctionDef) and item.name.startswith("test_")
                    for item in node.body):
                classes += 1
    return offenders, len(files), classes


class EveryTestClassHasABaseTheGatesCanSee(unittest.TestCase):
    def test_no_case_in_the_tree_is_invisible_to_the_static_gates(self):
        offenders, _files, _classes = walk(TESTS)
        self.assertEqual([], offenders,
                         "a test class the static gates cannot resolve: its cases are "
                         "dropped while the file still reports success - %r" % (offenders,))

    def test_the_walk_says_how_much_it_looked_at(self):
        """الحارس لازم يقول على كام ملف وكام كلاس، وإلا «مفيش» بتطلع وهو أعمى."""
        _offenders, files, classes = walk(TESTS)
        self.assertEqual(len(glob.glob(os.path.join(TESTS, "**", "test_*.py"),
                                       recursive=True)), files,
                         "the walk read a different set of files than the runner's glob")
        self.assertGreater(files, 0, "the walk read no files at all")
        self.assertGreater(classes, 100,
                           "the walk found %d test classes in a tree of %d files - it is "
                           "not looking" % (classes, files))

    def make_tree(self, nested=False):
        """شجرة مؤقتة فيها كلاس مزروع على fixture مستورد، وبس."""
        root = tempfile.mkdtemp(prefix="parity-walk-")
        self.addCleanup(shutil.rmtree, root, True)
        tests = os.path.join(root, "tests")
        os.makedirs(tests)
        with open(os.path.join(tests, "some_fixture.py"), "w", encoding="utf-8") as handle:
            handle.write("class _ChainFixture(object):\n    pass\n")
        planted = (
            "import unittest\n"
            "from some_fixture import _ChainFixture\n\n\n"
            "class Planted(_ChainFixture):\n"
            "    def test_something(self):\n"
            "        pass\n")
        target = tests
        if nested:
            target = os.path.join(tests, "sub_plant")
            os.makedirs(target)
        with open(os.path.join(target, "test_planted.py"), "w", encoding="utf-8") as handle:
            handle.write(planted)
        return tests

    def test_the_walk_reports_a_planted_class_by_name(self):
        """الحالة بتمسك المخرَج، مش الدالة النقية: الشجرة بتتزرع والـwalk بيتنادى."""
        tests = self.make_tree()
        offenders, files, classes = walk(tests)
        self.assertEqual(1, files)
        self.assertEqual(1, classes)
        self.assertEqual(1, len(offenders),
                         "the walk read a tree with a planted class and reported "
                         "nothing: %r" % (offenders,))
        self.assertIn("Planted", offenders[0][0], offenders[0][0])
        self.assertIn("test_planted.py", offenders[0][0], offenders[0][0])

    def test_the_walk_reaches_a_test_file_in_a_subdirectory(self):
        """القص على `test_*.py` غير العودية بيسيب الشجرة دي خضرا وهي مش شايفة الملف."""
        tests = self.make_tree(nested=True)
        offenders, files, classes = walk(tests)
        self.assertEqual(1, files, "the walk did not reach a nested test file")
        self.assertEqual(1, classes)
        self.assertEqual(1, len(offenders))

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
