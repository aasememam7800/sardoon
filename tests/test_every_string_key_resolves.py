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


TABLE_FILE = os.path.join(ROOT, "subflow_qt", "strings.py")


def without_definitions(text, path=None):
    """نفس النص من غير سطور تعريف المفاتيح، عشان «مقروء» ما تبقاش «معرّف».

    التعريف سطر في جدول النصوص نفسه، مش أي مدخل dict في أي ملف. الفلتر الأول
    كان بيشيل كل سطر بادئ بأربع مسافات وشكله `"name":`، فشال كمان
    `    "state_locked": "engines_busy",` في engine_bridge.py - وده استعمال
    للمفتاح مش تعريف ليه، فالمفتاحين `engines_busy` و`engines_timed_out`
    اتحسبوا ميتين وهما بيوصلوا الشاشة عن طريق خريطة أكواد المشاكل. الفلتر
    بيتشال في strings.py بس، وباقي الشجرة بتتقري زي ما هي.
    """
    if path is not None and os.path.abspath(path) != os.path.abspath(TABLE_FILE):
        return text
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


# المفاتيح اللي العربي فيها هو الإنجليزي **عن قصد**: رموز تنسيق وأسماء صيغ
# وأسماء برامج. القايمة دي بتتقري في الاتجاهين: مفتاح جديد بيطابق الإنجليزي
# بيفشل، ومفتاح هنا بقى مختلف (يعني اترجم) بيفشل كمان عشان السطر يتشال.
SAME_IN_BOTH = {
    "watch_activity_place", "file_state", "editor_col_index", "setup_ffmpeg",
    "download_percent", "vertical_preset", "fmt_srt", "fmt_vtt", "fmt_txt",
    "fmt_docx", "fmt_ass", "fmt_ssa", "fmt_pdf",
}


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

    def test_no_key_answers_the_english_text_in_arabic(self):
        """مفتاح موجود ومترجمش: العربي فيه نفس الإنجليزي، فالشخص بيقرا إنجليزي.

        الحارس القديم كان بيتأكد إن الخانة مش فاضية، وده بيعدّي على مفتاح
        اتحط فيه نص الإنجليزي زي ما هو. 13 مفتاح بيطابقوا عن قصد (رموز
        تنسيق وأسماء صيغ)، والقايمة بتتقري في الاتجاهين عشان ما تبقاش سايبة
        استثناء على مفتاح اتشال.
        """
        untranslated = []
        for key, pair in sorted(strings._TABLE.items()):
            if not isinstance(pair, tuple) or len(pair) != 2:
                continue
            if str(pair[0]).strip() != str(pair[1]).strip():
                continue
            if key not in SAME_IN_BOTH:
                untranslated.append("%s: %r" % (key, pair[0]))
        self.assertEqual(untranslated, [],
                         "keys whose Arabic is the English text, so an Arabic "
                         "reader gets English: %r" % (untranslated,))

    def test_the_keys_that_read_the_same_in_both_languages_are_still_the_same(self):
        """القايمة المسموحة ما بتبقاش عفا عليها الزمن."""
        stale = []
        for key in sorted(SAME_IN_BOTH):
            pair = strings._TABLE.get(key)
            if not isinstance(pair, tuple) or len(pair) != 2:
                stale.append("%s: no longer in the table" % key)
            elif str(pair[0]).strip() != str(pair[1]).strip():
                stale.append("%s: the Arabic differs now" % key)
        self.assertEqual(stale, [],
                         "entries in SAME_IN_BOTH that no longer belong there: %r"
                         % (stale,))

    def test_every_key_in_the_table_is_read_somewhere(self):
        text = "\n".join(without_definitions(blob, path) for path, blob in sources())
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


DYNAMIC_SITES = {"dc_", "dc_note_", "dc_verdict_"}


def dynamic_prefixes():
    """البادئات اللي بيتعمل منها مفتاح وقت التشغيل: `tr("prefix_%s" % x)`."""
    found = set()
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
            # `dc_note_` بيتبني في `_label` مش في `tr` مباشرة، والاتنين بيروحوا
            # لنفس الجدول، فالاتنين بيتعدّوا.
            if name not in ("tr", "_label") or not node.args:
                continue
            first = node.args[0]
            if isinstance(first, ast.BinOp) and isinstance(first.op, ast.Mod) \
               and isinstance(first.left, ast.Constant) and isinstance(first.left.value, str) \
               and "%" in first.left.value:
                found.add(first.left.value.split("%")[0])
    return found


class EveryDynamicKeyResolves(unittest.TestCase):
    """المفتاح اللي بيتعمل من بادئة ما بيمشيش على نفس الفحص.

    `tr("dc_verdict_%s" % verdict)` مش سلسلة مكتوبة، فسكان المفاتيح المكتوبة
    ما بيشوفهاش - ومفتاح يتشال والقراءة الوحيدة له ديناميكية بيعدّي الاتجاهين
    والاختبار بيفضل أخضر والواجهة بتعرض اسم المفتاح. و`_label` في
    pages_tools.py بترجّع المفتاح نفسه لما ما تلاقيهوش، فالمستخدم بيشوف
    `dc_note_tail_cut` على الشاشة.

    الفحص هنا بيعدّد مواقع البناء الديناميكي (موقع جديد بيفشل لحد ما يتضاف)،
    وبيقرا القيم اللي كل موقع بيقدر يطلعها من مصدرها: أحكام `delivery_qa`،
    وملاحظاته المكتوبة `note="..."` في نفس الملف.
    """

    def test_a_new_dynamic_site_is_declared_before_it_passes(self):
        self.assertEqual(dynamic_prefixes(), DYNAMIC_SITES,
                         "a dynamic tr() site was added or removed: the keys it can "
                         "produce are not covered by the written-key scan")

    def test_every_verdict_the_report_can_carry_has_a_key(self):
        import delivery_qa
        values = {delivery_qa.VERDICT_PASS, delivery_qa.VERDICT_FAIL,
                  delivery_qa.VERDICT_UNVERIFIED, "unverified"}
        missing = [value for value in sorted(values)
                   if "dc_verdict_%s" % value not in strings._TABLE]
        self.assertEqual(missing, [],
                         "the report can say these verdicts and the interface would "
                         "show the raw key: %r" % (missing,))

    def test_every_note_the_checks_can_carry_has_a_key(self):
        import delivery_qa
        path = os.path.join(ROOT, "delivery_qa.py")
        with io.open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        notes = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg == "note" and isinstance(keyword.value, ast.Constant) \
                   and isinstance(keyword.value.value, str):
                    notes.add(keyword.value.value)
        # `_note` في pages_tools.py بيسقط على "unknown" لما الملاحظة تبقى فاضية
        notes.add("unknown")
        missing = [note for note in sorted(notes)
                   if "dc_note_%s" % note not in strings._TABLE]
        self.assertEqual(missing, [],
                         "a check can carry these notes and the interface would show "
                         "the raw key: %r" % (missing,))


    def test_every_check_the_report_can_name_has_a_title(self):
        """`dc_%s` بيتبني من معرّف الفحص، والفحص الجديد لازم يبقى له عنوان."""
        path = os.path.join(ROOT, "delivery_qa.py")
        with io.open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        ids = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_result" \
               and node.args and isinstance(node.args[0], ast.Constant) \
               and isinstance(node.args[0].value, str):
                ids.add(node.args[0].value)
        missing = [name for name in sorted(ids)
                   if "dc_%s" % name not in strings._TABLE]
        self.assertEqual(missing, [],
                         "these checks have no title, so the report shows the raw key: %r"
                         % (missing,))


if __name__ == "__main__":
    unittest.main()
