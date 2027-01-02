# -*- coding: utf-8 -*-
"""اسم المنتج واحد، ومفيش موديول بيكتبه كنص - بالعربي ولا باللاتيني.

القاعدة اللي الحجم اتبني عليها: القيمة في مكان واحد، والكود بيقراها. التست ده
مش بيسأل «الاسم الجديد مكتوب صح» - ده هيعدّي لو حد كتبه في عشرين مكان. بيسأل
إن محدش كتبه كنص بره `brand.py`، وبره الهوية اللي مش بتتغيّر.

وبيسأل الاتنين: لو كان بيدوّر على الاسم القديم بس، موديول جديد بيكتب الاسم
الجديد كنص بيعدّي، والضمانة بتبقى «مفيش الاسم القديم» مش «الاسم في مكان واحد».

الهوية اللي مش بتتغيّر (اسم الـexe والمثبّت والمشغّل، الـAppId، فولدر البيانات،
مفاتيح إزالة التثبيت، الـmutex، `.subflow`، اسم المستودع) عناوين على جهاز
الشخص، فتغييرها بيكسر الترقية - فدي المسموح بيها، وكل سطر مسموح بيقول السبب.
"""
import ast
import io
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import brand  # noqa: E402

OLD = "Mihbar"
# الاسم اللي البرنامج كان اسمه قبل كده. البحث عنه مش زيادة: من غير السطر ده
# الحارس بيسأل «الاسم القديم مش مكتوب» بس، فموديول جديد بيكتب الاسم الوسيط
# كنص بيعدي، والحارس بيقول تمام وهو مش شايفه أصلًا.
LEGACY = "SubFlow"
NEW = brand.PRODUCT_NAME
NEW_AR = brand.PRODUCT_NAME
SUFFIXES = (".py", ".iss", ".nsi", ".spec", ".bat", ".vbs", ".json")
SKIP_DIRS = {".git", "__pycache__", "build", "dist", "node_modules"}
# الملف الوحيد اللي مسموح له يكتب الاسم: هو مصدره.
SKIP_FILES = {"brand.py", "tests/test_the_product_name_is_one_constant.py"}
# الـlauncher سكربت VBScript ومايقدرش يستورد `brand`، فالاسم الحالي جواه لازم
# يتكتب - وده مسموح له هو بس. الاسم القديم ممنوع فيه برضه، والبايتات بتحرسها
# حالة #942، فالاستثناء ده واللي هناك تغطية مش استثناء. ملف تاني عايز نفس
# الحاجة يكتب سطره بسببه، مش قاعدة على الامتداد.
LAUNCHER = "Sardoon.vbs"

# الهوية اللي مش بتتغيّر: السطر فيه الاسم القديم لأن ده اسم ملف على الجهاز أو
# مفتاح في الريجستري، مش اسم بيقراه الشخص. كل بديل هنا سببه مكتوب جنبه.
IDENTITY = re.compile(
    r"Mihbar\.exe"          # اسم الـexe اللي الترقية بتعرفه
    r"|Mihbar4"             # مجلد ومشغّل نسخة Qt
    r"|Mihbar_Setup"        # اسم ملف المثبّت
    r"|dist\\Mihbar"        # مجلد البناء
    r"|Sardoon_Setup"       # اسم ملف المثبّت الجديد: عنوان بيتنزّل بالاسم ده
    r"|Programs\\Sardoon"   # فولدر التسطيب: عنوان على الجهاز، والترقية بتعرفه بيه
    r"|Sardoon\.exe"         # اسم الـexe الجديد: taskkill والمسح بينادوا عليه
    r"|dist\\Sardoon"       # مجلد البناء الجديد
    r"|Mihbar\.lnk"         # الاختصار القديم اللي بيتشال بالاسم القديم
    r"|Mihbar 4\.lnk"       # واختصار نسخة Qt، بيتشال عند التركيب برضه
    r"|Mihbar4\.bat"        # مشغّل النسخة
    r'|exe_name="Mihbar"'   # الستامب في الـspec
    r'|_generated_version_resource\("Mihbar"'  # التست بيبني الستامب بنفس الاسم
    r'|name="Mihbar"'                           # اسم الـexe في الـspec
    "|subflow\\.spec\", '\"Mihbar\"'"          # الـexe اسمه في جدول التست
    r"|Sardoon\.bat"        # اسم ملف مشغّل بيتسلّم: عنوان على الجهاز
    r"|Sardoon\.vbs"        # واسم السكربت اللي الاختصار بينادي عليه
    r"|APP_DATA = "         # فولدر بيانات البرنامج: عنوان على الجهاز، واتنقل مرة واحدة
    r"|SubFlow4"            # الـmutex والـAppId والـexe بتاع نسخة Qt
    r"|SubFlow\.exe"        # اسم الـexe القديم، والـtaskkill بينادي عليه
    r"|SubFlow\.lnk"        # الاختصار القديم اللي بيتشال
    r"|SubFlow\.bat"        # مشغّل النسخة القديمة
    r"|SubFlow 4\.lnk"      # اختصار نسخة Qt
    r"|\\SubFlow[\\\")]"  # فولدر التسطيب والبيانات ومفتاح إزالة التثبيت
    r"|'SubFlow'"            # اسم الفولدر جوه Join-Path
    r"|\*SubFlow\*"          # فلتر الاختصارات اللي بتشاور على النسخة القديمة
    r"|SubFlow-\("          # اسم ملف المثبّت المنشور اللي التحديث بيدوّر عليه
    r"|SubFlow-Updater"      # الـUser-Agent اللي بيوصل لـGitHub
    r"|aasememam7800/sardoon"
    r"|\.subflow")

# العنوان اللي على جهاز الشخص لما الحرفي نفسه هو العنوان: اسم ملف، فولدر، مفتاح
# ريجستري، أو اسم أصل منشور. `fullmatch` مش `search`: الحرفي اللي *فيه* اسم ملف
# جوه جملة بيقراها شخص مش عنوان، ولازم يتحسب.
ADDRESS = re.compile(
    r"Mihbar(\.exe|\.lnk|\.bat|4(\.exe|\.bat|\.lnk)?|_Setup)"
    r"|SubFlow(4(_\w+)?|\.exe|\.lnk|\.bat| 4\.lnk|-Updater|_\w+)"
    r"|SubFlow-\("
    r"|Sardoon(\.exe|\.lnk|\.bat|\.vbs|_Setup(_v%s)?\.exe)"
    r"|\\Sardoon[\\\")]"
    r"|\\SubFlow[\\\")]"
    r"|subflow\.spec"
    r"|\.subflow"
    r"|aasememam7800/sardoon")
# الاسم لوحده مش عنوان: العنوان اسم ملف أو فولدر أو مفتاح، والاسم العريان عنوان
# الشاشة اللي الدفعة دي كلها موجودة عشان تغيّره. 

# حرفي فيه عنوان جواه: مسار أو أمر أو مفتاح ريجستري. علامة إنه مش جملة: فيه
# فاصل مسار، أو بيبدأ بـ`-` (وسيط سطر أوامر)، أو بيبدأ بـ`dist`.
PATHLIKE = re.compile(r"[\\/]|^-|^dist")


def excused(value, code_line, line_unit):
    """العنوان على الجهاز، مش النص اللي بيقراه شخص.

    في بايثون الحرفي هو الوحدة، فالحرفي لازم *يبقى* عنوان: `TITLE = "SubFlow"`
    مع تعليق جانبي فيه `SubFlow.exe` مش عنوان، والتعليق مش جزء من الحرفي. في
    ملفات التسطيب والبناء السطر هو الوحدة، لأنه أمر أو إعداد مش جملة.
    """
    literal = (value or "").strip()
    if ADDRESS.fullmatch(literal):
        return True
    if PATHLIKE.search(literal) and ADDRESS.search(literal):
        return True
    if ADDRESS.match(literal) and re.match(r"[^\s]*\s+-{1,2}[\w-]", literal):
        # سطر استخدام: الاسم في أوله وبعده وسيط سطر أوامر. جملة بتبدأ بالاسم -
        # "SubFlow.exe could not start" - جملة، مش سطر استخدام.
        return True
    if line_unit:
        return bool(IDENTITY.search((literal + " " + (code_line or "")).replace("\\\\", "\\")))
    return False


def cut_comment(line, suffix):
    """التعليق اللي في آخر السطر مش جزء من السطر اللي بيتحاكم.

    في ملفات التسطيب `;` بيبدأ تعليقًا، وفي الـspec `#`. من غير القص، سطر
    `MessageBox MB_OK "SubFlow is running" ; SubFlow.exe` كان بيتعدّي لأن
    العنوان اللي في التعليق كان بيكفي. اللي جوه علامات تنصيص مش تعليق.
    """
    marker = {".nsi": ";", ".iss": ";", ".spec": "#"}.get(suffix)
    if not marker:
        return line
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == marker and not quoted:
            return line[:index]
    return line


def texts_of(raw):
    """نصوص الملف، كلها. ملف UTF-16 بيتقرا مرتين في كل اتجاه.

    سطر واحد فيه بايت واحد بيزح الاستريم بيفصل الملف نصين: قراءة واحدة شافت
    أربعة من ستة، والتانية شافت الاتنين اللي فاتوا. الحارس اللي بيقرا مرة واحدة
    بيسيب نص الملف مش مقروء وهو بيقول تمام.
    """
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        order = "utf-16-le" if raw[:2] == b"\xff\xfe" else "utf-16-be"
        body = raw[2:]
        return [body.decode(order, "replace"), body[1:].decode(order, "replace")]
    return [raw.decode("utf-8")]


def files(root):
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            if name.endswith(SUFFIXES):
                yield os.path.join(folder, name)


def literals(path, text):
    """النصوص اللي الكود بيكتبها فعلًا، مع رقم السطر.

    في بايثون: نصوص الكود، مش الـdocstrings - الـdocstring كلام عن الكود، مش
    نص بيوصل لشخص. وفي ملفات التسطيب والبناء: كل سطر مش تعليق.
    """
    if not path.endswith(".py"):
        # `'` تعليق في VBScript بس. في .bat مش تعليق (REM و`::` بس)، وفي .nsi
        # و.iss كمان لأ (`;` هو التعليق) - فالبادئات لكل امتداد، مش قائمة واحدة
        # لكل ملف غير بايثون: قاعدة بتعدّي سطرًا في .bat بتعدّ سطورًا أقل من
        # اللي الحارس اللي قبله عدّها.
        prefixes = (";", "#", "//", "::") + (("'",) if path.endswith(".vbs") else ())
        suffix = os.path.splitext(path)[1]
        for number, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(prefixes) or stripped.upper().startswith("REM "):
                continue
            cut = cut_comment(line, suffix)
            yield number, cut, cut
        return
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        yield 0, "does not parse: %s" % error, ""
        return
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
               and isinstance(body[0].value.value, str):
                skip.add(id(body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            yield node.lineno, node.value, text.splitlines()[node.lineno - 1]


def census(root):
    """كل نص فيه اسم المنتج بأي خط، ومش من الهوية اللي مش بتتغيّر."""
    found = []
    seen = set()
    for path in files(root):
        relative = os.path.relpath(path, root).replace(os.sep, "/")
        if relative in SKIP_FILES:
            continue
        # التستات هي المكان اللي التوقّع بيتكتب فيه كبيانات، فالحرفي فيها مش
        # عيب: العيب إن الموديول نفسه يكتب الاسم بدل ما يقراه من brand.
        if relative.startswith("tests/"):
            continue
        raw = io.open(path, "rb").read()
        try:
            candidates = texts_of(raw)
        except UnicodeDecodeError as error:
            # ملف مش مقروء بيقول إنه مش مقروء. السكوت هو العيب: الحارس اللي
            # بيعدي ملفًا بيشهد له.
            found.append("%s: could not be read: %s" % (relative, error))
            continue
        line_unit = not path.endswith(".py")
        for text in candidates:
            for number, value, line in literals(path, text):
                if not any(name in value for name in (OLD, LEGACY, NEW, NEW_AR)):
                    continue
                if relative == LAUNCHER and NEW in value and not any(
                        name in value for name in (OLD, LEGACY)):
                    continue
                if excused(value, line, line_unit):
                    continue
                entry = "%s:%d: %s" % (relative, number, value.strip()[:90])
                if entry in seen:
                    continue
                seen.add(entry)
                found.append(entry)
    return found


class TheNameIsOneConstant(unittest.TestCase):
    def test_the_constant_is_the_new_name(self):
        self.assertEqual("Sardoon", brand.PRODUCT_NAME)
        self.assertFalse(hasattr(brand, "PRODUCT_NAME_AR"),
                         "a second spelling of the product name is back")

    def test_no_module_writes_the_name_as_text(self):
        found = census(ROOT)
        self.assertEqual([], found,
                         "%d place(s) still write the name as text:\n%s"
                         % (len(found), "\n".join(found[:40])))

    def test_the_census_sees_the_old_name_reintroduced_in_one_place(self):
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "surface.py"), "w",
                encoding="utf-8").write('TITLE = "%s"\n' % OLD)
        self.assertEqual(1, len(census(scratch)),
                         "the census missed the old name: %r" % (census(scratch),))

    def test_the_census_sees_the_new_name_reintroduced_in_one_place(self):
        # الضمانة «الاسم في مكان واحد»، مش «الاسم القديم مش مكتوب».
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "surface.py"), "w",
                encoding="utf-8").write('TITLE = "%s"\n' % NEW)
        self.assertEqual(1, len(census(scratch)),
                         "the census missed the new name written as text: %r"
                         % (census(scratch),))

    def test_the_census_reads_the_translations(self):
        # lang.json هو المكان اللي الدفعة دي لقيته فيه تسع مفاتيح قديمة.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "lang.json"), "w", encoding="utf-8").write(
            '{"Open %s": "افتح %s"}\n' % (OLD, OLD))
        self.assertEqual(1, len(census(scratch)),
                         "the census did not read the translation file: %r"
                         % (census(scratch),))


    def test_the_census_sees_the_legacy_name_reintroduced_in_one_place(self):
        # الاسم الوسيط. من غير البحث عنه، الحارس بيسأل «الاسم القديم مش مكتوب»
        # وبيدّي تمام لموديول بيكتب الاسم الوسيط كنص.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "surface.py"), "w",
                encoding="utf-8").write('TITLE = "%s"\n' % LEGACY)
        self.assertEqual(1, len(census(scratch)),
                         "the census missed the legacy name written as text: %r"
                         % (census(scratch),))

    def test_the_census_leaves_the_addresses_on_the_machine_alone(self):
        # العكس: العنوان اللي على جهاز الشخص - فولدر التسطيب، مفتاح إزالة
        # التثبيت - مش نص بيقراه، فمايتحسبش. الحارس الضيّق اللي بيحمر على
        # العناوين دي كان هيتشال من الطريق بأول استثناء.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "installer.nsi"), "w", encoding="utf-8").write(
            'InstallDir "$LOCALAPPDATA\\Programs\\SubFlow"\n'
            'RMDir /r "$LOCALAPPDATA\\SubFlow"\n')
        self.assertEqual([], census(scratch),
                         "the census read an address on the machine as text: %r"
                         % (census(scratch),))

    def test_the_census_skips_a_batch_comment(self):
        # سطر REM تعليق مش نص بيوصل لحد - نفس القاعدة اللي الملف بيعلنها.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "uninstall.bat"), "w", encoding="utf-8").write(
            "REM the old installer used a SubFlow folder\n"
            "echo done\n")
        self.assertEqual([], census(scratch),
                         "the census counted a REM comment as text: %r" % (census(scratch),))


    def test_the_census_reads_a_utf16_file(self):
        # السكربت اللي على ويندوز UTF-16، وقراءة واحدة بتشوف نصه بس لما البايتات
        # تتقرا في اتجاهها. الملف اللي مبيتقراش كان بيعدي وهو ساكت.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "launcher.vbs"), "wb").write(
            ('MsgBox "%s\u0627\u062a\u0641\u062a\u062d"\r\n' % LEGACY).encode("utf-16"))
        self.assertEqual(1, len(census(scratch)),
                         "the census skipped a UTF-16 file: %r" % (census(scratch),))

    def test_the_census_reads_a_utf16_file_whose_stream_is_shifted(self):
        # السكربت الحقيقي فيه بايت سطر واحد في وسط الرسالة، والباقي متزحلق بعده:
        # قراءة واحدة من أول بايت شافت أربعة من ستة، والتانية شافت الاتنين اللي
        # فاتوا. الحالة دي بتقيس الاتجاهين على نفس الشكل: فك واحد بيشوف []،
        # وفكين بيشوفوا الاسم - والحرفي اللي اتكتب صح مش كفاية، لازم يتقرا.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        raw = (b"\xff\xfe"
               + 'MsgBox "hello"\r'.encode("utf-16-le")
               + b"\n"
               + ('MsgBox "%s"\r\n' % LEGACY).encode("utf-16-le"))
        io.open(os.path.join(scratch, "shifted.vbs"), "wb").write(raw)
        self.assertNotIn(LEGACY, texts_of(raw)[0],
                         "the fixture is not shifted: one decode already sees the name")
        self.assertEqual(1, len(census(scratch)),
                         "the census read one alignment and missed the name: %r"
                         % (census(scratch),))

    def test_the_census_says_so_when_it_cannot_read_a_file(self):
        # ملف مش مقروء بيقول إنه مش مقروء. السكوت هو العيب: الحارس اللي بيعدي
        # ملفًا بيشهد له وهو مش شايفه.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "settings.json"), "wb").write(b"\xff\xff\xff{}")
        found = census(scratch)
        self.assertEqual(1, len(found), "an unreadable file was skipped: %r" % (found,))
        self.assertIn("could not be read", found[0])

    def test_the_census_does_not_take_an_address_in_a_comment_as_an_excuse(self):
        # العنوان اللي في تعليق جانبي مش عنوان الحرفي: الحرفي هو اللي بيتقرا.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "panel.py"), "w", encoding="utf-8").write(
            'TITLE = "%s"  # same as %s.exe\n' % (LEGACY, LEGACY))
        self.assertEqual(1, len(census(scratch)),
                         "a comment excused the literal: %r" % (census(scratch),))

    def test_the_census_does_not_take_an_address_inside_a_sentence_as_an_excuse(self):
        # اسم ملف جوه جملة بيقراها شخص مش عنوان على الجهاز.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "panel.py"), "w", encoding="utf-8").write(
            'LABEL = "the %s.exe program"\n' % LEGACY)
        self.assertEqual(1, len(census(scratch)),
                         "an address inside a sentence was excused: %r" % (census(scratch),))


    def test_a_bat_line_starting_with_a_quote_is_still_counted(self):
        # `'` مش تعليق في .bat، وقاعدة بتعدّيه تعليق بتعدّ سطورًا أقل من اللي
        # الحارس القديم عدّاها - والحارس ده هو اللي هيشهد للاسم الجديد.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "uninstall.bat"), "w", encoding="utf-8").write(
            "' the %s folder\n" % LEGACY)
        self.assertEqual(1, len(census(scratch)),
                         "a .bat line was taken for a comment: %r" % (census(scratch),))

    def test_a_vbs_comment_is_a_comment_and_a_vbs_line_is_not(self):
        # القاعدة الوحيدة اللي بتخفي سطر: `'` في VBScript. لازم تخفي التعليق
        # بس - سطر .vbs عادي فيه الاسم القديم بيتحسب.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "comment.vbs"), "w", encoding="utf-8").write(
            "' the %s launcher\n" % LEGACY)
        self.assertEqual([], census(scratch),
                         "a .vbs comment was counted as text: %r" % (census(scratch),))
        io.open(os.path.join(scratch, "line.vbs"), "w", encoding="utf-8").write(
            'MsgBox "%s"\n' % LEGACY)
        self.assertEqual(1, len(census(scratch)),
                         "a .vbs line was hidden as a comment: %r" % (census(scratch),))

    def test_a_sentence_that_starts_with_the_exe_name_is_not_a_usage_line(self):
        # جملة بتبدأ باسم الـexe جملة، مش سطر استخدام.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "panel.py"), "w", encoding="utf-8").write(
            'MSG = "%s.exe could not start"\n' % LEGACY)
        self.assertEqual(1, len(census(scratch)),
                         "a sentence starting with the exe name was excused: %r" % (census(scratch),))

    def test_a_usage_line_with_a_flag_is_still_an_address(self):
        # والعكس: سطر استخدام حقيقي - الاسم وبعده وسيط - بيفضل عنوان.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "smoke.py"), "w", encoding="utf-8").write(
            'USAGE = "%s4.exe --e2e --media x.mp4"\n' % LEGACY)
        self.assertEqual([], census(scratch),
                         "a real usage line was counted as text: %r" % (census(scratch),))

    def test_an_installer_trailing_comment_does_not_excuse_the_line(self):
        # `;` في ملف تسطيب بيبدأ تعليقًا، والتعليق مش جزء من السطر اللي بيتحاكم.
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        io.open(os.path.join(scratch, "installer.nsi"), "w", encoding="utf-8").write(
            'MessageBox MB_OK "%s is running" ; %s.exe\n' % (LEGACY, LEGACY))
        self.assertEqual(1, len(census(scratch)),
                         "a trailing installer comment excused the line: %r" % (census(scratch),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
