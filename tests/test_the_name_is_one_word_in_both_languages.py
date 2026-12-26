# -*- coding: utf-8 -*-
"""الاسم واحد في اللغتين، والتركيب بيشيل اللي هو كتبه.

الاسم القديم فضل في تلات أماكن بعد ما البرنامج اتنقل لاسمه الجديد، وكل واحدة
منهم بيشوفها شخص: اختصارات التركيب، ومفتاح الريجستري اللي التركيب بيكتبه
وإلغاء التركيب ما بيمسحهوش (فيبقى صف ميت في Settings > Apps)، وفولدر البيانات
اللي مكتوب في الـspecs إنه اسم تاني.

واسم المنتج نفسه: عربي كان بياخد شكل بحروف عربية والإنجليزي شكل لاتيني، فشاشتين
بيكتبوا اسمين. القرار إن الاسم واحد، بالحرف، في اللغتين - ومفيش نقل حرفي.
"""
import io
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import brand  # noqa: E402


def read(*parts):
    with io.open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


class TheNameIsOneWord(unittest.TestCase):

    def test_the_name_is_one_latin_word_and_there_is_no_second_one(self):
        self.assertEqual(brand.PRODUCT_NAME, "Sardoon")
        self.assertFalse(hasattr(brand, "PRODUCT_NAME_AR"),
                         "the Arabic spelling of the product name came back")

    def test_a_sentence_asks_for_the_name_in_either_language_and_gets_one_answer(self):
        self.assertEqual(brand.say("{product} 4", "en"), "Sardoon 4")
        self.assertEqual(brand.say("{product} 4", "ar"), "Sardoon 4",
                         "the Arabic sentence spells the name differently")

    def test_no_user_facing_string_carries_the_old_name(self):
        # النصوص اللي الشخص بيقراها: قيم lang.json، ونصوص strings.py، وbrand.
        old = re.compile(r"SubFlow|سب فلو", re.IGNORECASE)
        offenders = []
        for key, value in json.load(io.open(os.path.join(ROOT, "lang.json"),
                                            encoding="utf-8")).items():
            for text in (value if isinstance(value, list) else [value]):
                if isinstance(text, str) and old.search(text):
                    offenders.append("lang.json:%s" % key)
        source = read("subflow_qt", "strings.py")
        for match in re.finditer(r'"([^"\\]*(?:\\.[^"\\]*)*)"', source):
            text = match.group(1)
            if old.search(text) and not text.startswith(("stage_", "nav_")):
                # مفتاح مش نص: المفاتيح زي stage_audio بتفضل زي ما هي.
                if " " in text or old.search(text):
                    offenders.append("subflow_qt/strings.py:%r" % text)
        self.assertEqual(offenders, [],
                         "the old name still reaches a person: %s" % offenders[:5])


class TheInstallAndUninstallUseThatName(unittest.TestCase):

    def test_the_installer_creates_its_shortcuts_from_the_product_name(self):
        text = read("installer_qt.iss")
        self.assertIn('Name: "{autoprograms}\\{#ProductName} 4"', text,
                      "the Start Menu shortcut is not built from the product name")
        self.assertIn('Name: "{autodesktop}\\{#ProductName} 4"', text)

    def test_the_installers_delete_list_keeps_the_old_shortcut_names(self):
        # دول مش أسماء بتتعرض: دول أسماء اختصارات نسخ قديمة بيتشالوا وقت
        # الترقية. لو اتحوّلوا للاسم الجديد، اختصار النسخة القديمة بيفضل مكانه.
        text = read("installer_qt.iss")
        self.assertIn("Names[0] := 'SubFlow 4.lnk'", text)
        self.assertIn("Names[1] := 'SubFlow.lnk'", text)

    def test_uninstall_removes_the_key_the_install_writes(self):
        text = read("uninstall.bat")
        self.assertIn('reg delete "HKCU\\Software\\%NAME%"', text,
                      "uninstall leaves the key its own install wrote")
        self.assertIn('Uninstall\\%NAME%', text,
                      "uninstall leaves the Settings > Apps entry behind")

    def test_the_mutex_is_left_alone_and_says_why(self):
        text = read("installer_qt.iss")
        self.assertIn("AppMutex=SubFlow4_Running_9C1B4A2E", text,
                      "the mutex is what an open copy is recognised by")
        head = read("installer_qt.iss").split("[Setup]", 1)[0]
        self.assertIn("AppMutex", head,
                      "nothing in the installer says why the mutex keeps the old name")

    def test_the_specs_name_the_folder_the_app_really_uses(self):
        for name in ("subflow.spec", "subflow_qt.spec"):
            text = read(name)
            self.assertNotIn("%LOCALAPPDATA%\\SubFlow", text,
                             "%s names a folder the app does not write" % name)


if __name__ == "__main__":
    unittest.main()
