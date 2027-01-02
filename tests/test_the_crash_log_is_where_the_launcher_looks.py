# -*- coding: utf-8 -*-
"""ملف سبب الوقوف في نفس المكان اللي المشغّل بيدوّر فيه، والرسالة باسم البرنامج.

العيب اللي الحالة دي اتولدت منه: التطبيق بيكتب `startup-error.txt` في
`%LOCALAPPDATA%\<اسم المنتج>\logs`، والمشغّل (`Sardoon.vbs`) بيدوّر عليه في
`%LOCALAPPDATA%\SubFlow\logs` - الفولدر القديم. يعني لما البرنامج يفتح وبعدين
يقف، التطبيق بيكتب السبب، والمشغّل ما بيلاقيهوش، والشخص ما بيشوفش السبب خالص.
والرسالة اللي بتظهر في الحالتين التانية عنوانها الاسم الأقدم.

الحالات هنا بتقيس تلات مسارات: المشغّل، والتطبيق، والـREADME - لازم يكونوا نفس
المسار، ومشتقّ من `brand.PRODUCT_NAME` مش مكتوب تاني.
"""
import io
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import brand  # noqa: E402

LAUNCHER = os.path.join(ROOT, "Sardoon.vbs")


OLD_NAMES = ("Mihbar", "SubFlow")


def launcher_bytes():
    with io.open(LAUNCHER, "rb") as handle:
        return handle.read()


def launcher_text():
    """نص المشغّل من أول بايت. الملف UTF-16LE، و`grep` بيعتبره بايناري فيسكته."""
    text = launcher_bytes().decode("utf-16-le", "replace")
    return text[1:] if text.startswith("\ufeff") else text


def old_name_hits():
    """كل مرة الاسم القديم موجود فيها، من البايتات مش من فكّ واحد.

    الملف فيه أسطر بتخلّي البايتات متزحلقة بعديها، وفكّ UTF-16LE واحد بيشوف جزء
    والتاني بيشوف الباقي: فكّ من أول بايت لاقى أربعة، ومن تاني بايت لاقى اتنين،
    والملف فيه ستة. الحالة اللي بتفكّ مرة واحدة كانت بتقول «مفيش» والاسم موجود
    ست مرات - نفس عيب الـcensus اللي الحالة دي جزء منه.
    """
    raw = launcher_bytes()
    hits = []
    for name in OLD_NAMES:
        for encoding in ("utf-16-le", "ascii"):
            try:
                needle = name.encode(encoding)
            except UnicodeEncodeError:
                continue
            start = raw.find(needle)
            while start >= 0:
                hits.append((name, encoding, start))
                start = raw.find(needle, start + 1)
    return hits


def launcher_errfile():
    """القيمة اللي المشغّل بيحسبها لملف سبب الوقوف."""
    match = re.search(r'errfile\s*=\s*sh\.ExpandEnvironmentStrings\("%LOCALAPPDATA%"\)\s*&\s*"([^"]*)"',
                      launcher_text())
    assert match, "the launcher no longer computes errfile the way this case reads it"
    return match.group(1)


def expected_path():
    return "\\%s\\logs\\startup-error.txt" % brand.PRODUCT_NAME


def _is_registry_value(raw, offset):
    """هل الموضع ده جوّه قيمة الريجستري اللي المثبّت بيكتبها؟

    العنوان ده على جهاز الشخص، والمثبّت هو اللي بيكتبه، فالاسمين بيتغيّروا مع
    بعض - وده شغل هيد إعادة التسمية، مش الحالة دي.
    """
    window = raw[max(0, offset - 120):offset + 120].decode("utf-16-le", "replace")
    return "Software" in window and "Python" in window


class TheCrashLogIsWhereTheLauncherLooks(unittest.TestCase):
    def test_the_launcher_reads_the_file_the_app_writes(self):
        self.assertEqual(expected_path(), launcher_errfile(),
                         "the launcher looks for the crash log somewhere the app does not write it")

    def test_the_app_writes_it_to_the_same_place(self):
        """التطبيق بيبني نفس الفولدر من `brand.PRODUCT_NAME` - الحالة بتقرا الكود.

        من غير استيراد: `video_clean` بيسحب tkinter، والحالة دي مش محتاجة تشغّل
        البرنامج عشان تعرف فين بيكتب.
        """
        source = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
        block = source[source.index("def _startup_error"):]
        block = block[:block.index("\ndef ", 10)]
        self.assertIn("brand.PRODUCT_NAME", block,
                      "the app no longer builds the crash-log folder from the one constant")
        self.assertIn('"logs"', block)
        self.assertIn('"startup-error.txt"', block)

    def test_the_readme_sends_a_person_to_the_same_place(self):
        readme = io.open(os.path.join(ROOT, "README.txt"), encoding="utf-8").read()
        self.assertIn("%LOCALAPPDATA%" + expected_path(), readme,
                      "the README does not name the file the launcher shows")

    def test_the_launcher_says_the_product_name_in_its_messages(self):
        titles = re.findall(r',\s*48,\s*"([^"]+)"', launcher_text())
        self.assertTrue(titles, "the launcher no longer has a message box this case can read")
        for title in titles:
            self.assertEqual(brand.PRODUCT_NAME, title,
                             "a message box is titled %r, which is not the product name" % title)

    def test_the_old_name_is_not_in_the_launcher_at_all(self):
        """من البايتات، بالاسمين وبالتشفيرين: المشغّل ما بيقولش الاسم القديم.

        `SubFlow` لسه مسموح في مكان واحد بس - قيمة الريجستري اللي المثبّت
        بيكتبها - وده مسجّل هنا صراحة بدل ما الحالة تسكته.
        """
        hits = [hit for hit in old_name_hits()
                if not (hit[0] == "SubFlow" and _is_registry_value(launcher_bytes(), hit[2]))]
        self.assertEqual([], hits,
                         "the launcher still carries the old name at %r" % (hits[:4],))


if __name__ == "__main__":
    unittest.main()
