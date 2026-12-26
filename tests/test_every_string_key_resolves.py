# -*- coding: utf-8 -*-
"""كل مفتاح بيتقري بـtr موجود، وكل مفتاح في الجدول حد بيقريه.

`tr` هي `_TABLE[key]`، فالمفتاح الغلط مش نص إنجليزي بدل عربي - هو `KeyError`
قدام المستخدم. ده حصل فعلًا: `tr("flag_line_tip")` اتكتب في media.py والمفتاح
مااتعرّفش في strings.py، فأول ما كارت التفاصيل يعرض سطر مختار البرنامج بيقع.
الـwalk عدّى، وcheck_release عدّى، وما حدش شافها غير تلات تستات في مكان تاني.

والاتجاه التاني بيمنع نفس الحكاية من الشرق التاني: مفتاح ما حدش بيقريه بيبقى
نص قديم اتغيّر اسمه، والجدول بيكبر، وبعدها حد بيكتب مفتاح قريب من اسم قديم
ويفتكر إنه موجود.

«حد بيقريه» هنا يعني واحد من اتنين: النص نفسه ظاهر في الشجرة برّه strings.py،
أو المفتاح بيتبني وقت التشغيل من بادئة زي `tr("dc_note_%s" % note)` - فأي
مفتاح بيبدأ بالبادئة اللي قبل `%s`/`%d` بيتحسب مقروء.
"""
import ast
import io
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import i18n  # noqa: E402
from subflow_qt import strings  # noqa: E402

SKIP_DIRS = {".git", "__pycache__", "build", "dist", ".venv", "node_modules",
             ".mypy_cache", ".pytest_cache"}


DEFINITION = re.compile(r"^\s{4}[\"'][A-Za-z0-9_]+[\"']\s*:")


def sources():
    """(المسار، النص كما هو) لكل ملف في الشجرة.

    strings.py بيتقري كمان: مفاتيح بتتقري من جوّاه (`edited_count` بتنادي
    `tr("edited_lines_one")`)، فاستبعاد الملف كله كان بيعتبر الأربعة دول ميتين
    وأنا شلتهم فعلًا - والـwalk هو اللي مسكها.
    """
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = os.path.join(base, name)
            try:
                with io.open(path, encoding="utf-8", errors="ignore") as handle:
                    yield path, handle.read()
            except OSError:
                continue


def without_definitions(text):
    """نفس النص من غير سطور تعريف المفاتيح، عشان «مقروء» ما تبقاش «معرّف»."""
    return "\n".join(line for line in text.split("\n")
                      if not DEFINITION.match(line))


def literals_passed_to_tr():
    """(المسار، السطر، المفتاح) لكل `tr("...")` بمفتاح مكتوب صريح."""
    for path, text in sources():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name != "tr" or not node.args:
                continue
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                yield path, getattr(node, "lineno", 0), first.value


class EveryKeyResolves(unittest.TestCase):
    def test_every_literal_passed_to_tr_is_in_the_table(self):
        missing = []
        for path, line, key in literals_passed_to_tr():
            if key not in strings._TABLE:
                missing.append("%s:%d tr(%r)" % (os.path.relpath(path, ROOT), line, key))
        self.assertEqual(missing, [],
                         "tr() is called with keys that are not in the table, and "
                         "tr raises KeyError on a missing key: %r" % (missing,))

    def test_every_key_answers_in_every_language_we_ship(self):
        problems = []
        for key, pair in sorted(strings._TABLE.items()):
            if not isinstance(pair, tuple) or len(pair) != 2:
                problems.append("%s: not a (ar, en) pair" % key)
                continue
            for index, lang in enumerate(i18n.LANGS):
                text = str(pair[index]).strip()
                if not text:
                    problems.append("%s: empty in %s" % (key, lang))
        self.assertEqual(problems, [], "keys that would show nothing: %r" % (problems,))

    def test_every_key_in_the_table_is_read_somewhere(self):
        text = "\n".join(without_definitions(blob) for _path, blob in sources())
        prefixes = set()
        for path, blob in sources():
            if not path.endswith(".py"):
                continue
            try:
                tree = ast.parse(blob)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if "%" in node.value:
                        prefixes.add(node.value.split("%")[0])
        unused = []
        for key in sorted(strings._TABLE):
            if key in text:
                continue
            if any(prefix and key.startswith(prefix) for prefix in prefixes):
                continue
            unused.append(key)
        self.assertEqual(unused, [],
                         "the table carries keys nothing reads: %r" % (unused,))


if __name__ == "__main__":
    unittest.main()
