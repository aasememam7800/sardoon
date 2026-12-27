# -*- coding: utf-8 -*-
"""الافتراضي إنجليزي، ومكانه واحد: الثابت، مش حرفي بيقول نفس الكلام.

الشكل اللي اتكرر تلات مرات: القيمة مكتوبة حرفيًا في مكان تاني، فالتنات بتعدي
لأنها بتقيس الحرفي. هنا `i18n` كان بيبدأ بـ`_current = "en"` والثابت
`DEFAULT_UI_LANGUAGE` معرّف بعده في نفس الملف - غيّر الثابت لعربي، والواجهة
بتفضل إنجليزي، ومفيش تست بياخد باله.

الاختبار بيغيّر الثابت في نسخة من الملفات ويستورد الموديول من جديد: الموديول
لازم يتبع الثابت. وبيرفض كمان أي حرفي "en" في مسار اللغة اللي عنده ثابت.
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# الملفات اللي `i18n` محتاجها عشان يقوم لوحده في مجلد مؤقت.
NEEDED = ("i18n.py", "brand.py", "diag.py", "lang.json")


def copy_module(directory, default):
    for name in NEEDED:
        shutil.copy(os.path.join(ROOT, name), os.path.join(directory, name))
    path = os.path.join(directory, "i18n.py")
    with io.open(path, encoding="utf-8") as handle:
        source = handle.read()
    patched, count = re.subn(r'^DEFAULT_UI_LANGUAGE\s*=\s*"[a-z]+"',
                             'DEFAULT_UI_LANGUAGE = "%s"' % default,
                             source, count=1, flags=re.M)
    assert count == 1, "i18n.py has no DEFAULT_UI_LANGUAGE line to change"
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(patched)


def language_of(directory):
    done = subprocess.run(
        [sys.executable, "-c", "import i18n; print(i18n.language())"],
        cwd=directory, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=120,
        env=dict(os.environ, PYTHONPATH=directory))
    assert done.returncode == 0, done.stderr[-800:]
    return done.stdout.strip().splitlines()[-1]


class TheDefaultIsOneConstantTest(unittest.TestCase):

    def test_the_module_follows_the_constant(self):
        """غيّر الثابت، والموديول يتبعه. الحرفي هو اللي بيمنع ده."""
        directory = tempfile.mkdtemp(prefix="sardoon-default-")
        copy_module(directory, "ar")
        self.assertEqual("ar", language_of(directory),
                         "the module starts from a literal, not from "
                         "DEFAULT_UI_LANGUAGE: the constant says Arabic and the "
                         "interface still opens English")

    def test_the_constant_is_what_ships(self):
        directory = tempfile.mkdtemp(prefix="sardoon-default-")
        copy_module(directory, "en")
        self.assertEqual("en", language_of(directory))

    def test_the_language_path_writes_no_literal_where_a_constant_exists(self):
        """`_current` / `_previous` بيمشوا على الثابت، مش على حرفي."""
        with io.open(os.path.join(ROOT, "i18n.py"), encoding="utf-8") as handle:
            source = handle.read()
        for name in ("_current", "_previous"):
            found = re.search(r"^%s\s*=\s*(.+)$" % name, source, re.M)
            self.assertIsNotNone(found, "i18n.py has no %s line" % name)
            self.assertNotRegex(found.group(1).strip(), r'^["\']',
                                "%s starts from a literal: %s" % (name, found.group(1)))
        self.assertLess(source.index("DEFAULT_UI_LANGUAGE"),
                        source.index("_current ="),
                        "the constant is defined after the line that uses it")

    def test_an_unknown_saved_language_falls_back_to_the_constant(self):
        """قيمة مش لغة بترجع للثابت، مش لحرفي "en"."""
        import tkstub
        tkstub.install()
        import i18n
        import video_clean
        before = i18n.DEFAULT_UI_LANGUAGE
        directory = tempfile.mkdtemp(prefix="sardoon-settings-")
        path = os.path.join(directory, "settings.json")
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write('{"ui_language": "xx"}')
        original = video_clean.SETTINGS_PATH
        video_clean.SETTINGS_PATH = path
        i18n.DEFAULT_UI_LANGUAGE = "ar"
        try:
            self.assertEqual("ar", video_clean.load_settings()["ui_language"])
        finally:
            i18n.DEFAULT_UI_LANGUAGE = before
            video_clean.SETTINGS_PATH = original


if __name__ == "__main__":
    unittest.main()
