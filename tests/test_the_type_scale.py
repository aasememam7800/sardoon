# -*- coding: utf-8 -*-
"""جدول الأدوار هو المصدر، والعربي بياخد درجة أكبر، ومفيش مقاس برّه الجدول.

الواجهة كانت ٤٩ مقاس مكتوب في الـQSS، وكل واحد بيتظبط لوحده. النتيجة إن العربي
بيطلع أصغر من اللاتيني جنبه (نفس المقاس، خط عربي أرفع) وإن ملف بيغيّر مقاس
واحد وينسى الباقي. الجدول ده (`theme.ROLE_SCALE`) بيسّمّي كل دور، والحارس هنا
بيفشل لو حد كتب مقاس مش في الجدول، أو لو درجة العربي بقت أصغر من اللاتيني، أو
لو الخط المشحون (Noto Sans Arabic) اتشال من مقدمة الـmono.
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import i18n  # noqa: E402
from subflow_qt import theme  # noqa: E402

# مقاس واحد مش دور: ليبل بيتقلّص بـ1px وبيبقى شفاف، مستخدم كآلية مش كنص.
NOT_A_ROLE = {1}


def sizes_in(text):
    return {int(value) for value in re.findall(r"font-size:\s*(\d+)px", text)}


def role_values():
    values = set()
    for latin_px, _lw, arabic_px, _aw in theme.ROLE_SCALE.values():
        values.add(latin_px)
        values.add(arabic_px)
    return values


class TheTypeScale(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("ar")

    def test_every_size_in_the_sheet_is_a_role_value(self):
        i18n.set_language("en")
        english = theme.stylesheet(True, 100)
        stray = sizes_in(english) - role_values() - NOT_A_ROLE
        self.assertEqual(stray, set(),
                         "the stylesheet sets sizes that no role names, so the next "
                         "change cannot find them: %r" % (sorted(stray),))

    def test_the_arabic_sheet_steps_up_and_stays_inside_the_table(self):
        i18n.set_language("ar")
        arabic = theme.stylesheet(True, 100)
        i18n.set_language("en")
        english = theme.stylesheet(True, 100)
        self.assertNotEqual(sizes_in(arabic), sizes_in(english),
                            "Arabic renders at the Latin sizes, which is the defect: "
                            "the same number is smaller in Arabic")
        stray = sizes_in(arabic) - role_values() - NOT_A_ROLE
        self.assertEqual(stray, set(),
                         "the Arabic step produced sizes outside the table: %r"
                         % (sorted(stray),))

    def test_every_size_in_the_sheet_is_a_role_size_at_the_scale_asked_for(self):
        """كل مقاس في الشيت = قيمة دور من الجدول × نسبة المستخدم.

        الحارس القديم كان بيقيس الشيت عند 100% بس. والمقاس بيتغيّر من
        الإعدادات، فالشيت عند 140% لازم يبقى الجدول مضروب في 1.4 - مش
        الجدول زي ما هو. المقاس اللي بيفلت من النسبة (زي ما الأشرطة كانت
        بتفضل 136 عند 140%) بيتقري هنا كرقم مش في الجدول ولا في نِسَبه.
        """
        for scale in (100, 140):
            allowed = {int(round(px * scale / 100.0))
                       for latin_px, _lw, arabic_px, _aw in theme.ROLE_SCALE.values()
                       for px in (latin_px, arabic_px)}
            allowed |= NOT_A_ROLE
            for language in ("en", "ar"):
                i18n.set_language(language)
                emitted = sizes_in(theme.stylesheet(True, scale))
                self.assertEqual(
                    emitted - allowed, set(),
                    "%s at %d%%: the sheet carries sizes that are not a role "
                    "size at that scale: %r" % (language, scale,
                                                sorted(emitted - allowed)))

    def test_every_font_size_rule_is_named_by_a_role(self):
        """كل قاعدة بتكتب مقاس لازم يكون لها دور في ROLE_OF.

        القاعدة اللي مش في الجدول بتسيب رقمها في القالب، وده اللي خلّى
        الجدول زينة: تغيير دور في ROLE_SCALE ما كانش بيحرّك الشيت خالص.
        """
        unmapped = []
        for match in re.finditer(r"([^{}]+)\{([^{}]*)\}",
                                 theme._QSS.template + theme._QSS_WORKSPACE.template):
            selector = " ".join(match.group(1).split())
            size = re.search(r"font-size:\s*(\d+)px", match.group(2))
            if not size or int(size.group(1)) in NOT_A_ROLE:
                continue          # مقاس 1 مش دور: ليبل بيتقلّص ويبقى شفاف
            if selector not in theme.ROLE_OF:
                unmapped.append(selector)
        self.assertEqual(unmapped, [],
                         "rules that write a size and are not named by a role: %r"
                         % (unmapped,))

    def test_moving_a_role_moves_the_sheet_for_that_role_only(self):
        """الجدول بيدير الشيت: حرّك دور، الشيت بيتحرك - ولوحده.

        ده الحارس اللي mutation بيثبته. الحارس القديم كان بيتأكد إن كل مقاس
        في الشيت = قيمة دور × النسبة، وده بيعدّي للأبد لو الشيت بياخد أرقامه
        من القالب والجدول مش متوصّل بحاجة - وهو اللي كان بيحصل فعلًا: تغيير
        `body` من 14 لـ15 ما كانش بيغيّر ولا سطر.
        """
        i18n.set_language("en")
        before = theme.stylesheet(True, 100)
        original = theme.ROLE_SCALE["body"]
        theme.ROLE_SCALE["body"] = (original[0] + 1, original[1], original[2], original[3])
        try:
            after = theme.stylesheet(True, 100)
        finally:
            theme.ROLE_SCALE["body"] = original
        self.assertTrue(before != after,
                        "moving a role in ROLE_SCALE left the sheet unchanged: "
                        "the table is not what the sheet reads")
        body_rules = {selector for selector, role_name in theme.ROLE_OF.items()
                      if role_name == "body"}
        moved = []
        for match in __import__("re").finditer(r"([^{}]+)\{([^{}]*)\}", before):
            selector = " ".join(match.group(1).split())
            if selector in body_rules:
                moved.append(selector)
        self.assertTrue(moved, "no rule is named by the body role")
        for selector in moved:
            self.assertIn("font-size: %dpx" % (original[0] + 1), after,
                          "the body role moved but %s did not follow it" % selector)

    def test_the_arabic_weight_reaches_the_stylesheet(self):
        """الوزن العربي في الجدول لازم يوصل للشيت، مش يفضل حبر على ورق.

        الجدول بيقول إن الجسم بالعربي وزن 500، وده الفرق اللي بيعوّض إن الخط
        العربي في نفس المقاس بيبان أرفع. واللي كان بيحصل إن `arabic_step`
        بتعدّل `font-size` بس، فالوزن ما كانش بيوصل خالص: الشيت كان
        {600, 700} في اللغتين، والعربي بيتعرض بوزن اللاتيني. الحارس ده
        بيقرا **الشيت المطبوع** مش الجدول، عشان يقدر يفشل.
        """
        wanted = sorted({arabic_weight for _lp, latin_weight, _ap, arabic_weight
                         in theme.ROLE_SCALE.values()
                         if arabic_weight != latin_weight})
        self.assertTrue(wanted, "the role table has no Arabic weight step to prove")
        for weight in wanted:
            i18n.set_language("ar")
            arabic_sheet = theme.stylesheet(True, 100)
            self.assertIn("font-weight: %d" % weight, arabic_sheet,
                          "the Arabic sheet never carries weight %d, so the "
                          "Arabic step in the role table does not reach the "
                          "stylesheet" % weight)
            i18n.set_language("en")
            latin_sheet = theme.stylesheet(True, 100)
            self.assertNotIn("font-weight: %d" % weight, latin_sheet,
                             "the Latin sheet carries the Arabic weight %d" % weight)

    def test_arabic_is_never_smaller_than_latin_for_a_role(self):
        for name, (latin_px, latin_weight, arabic_px, arabic_weight) in \
                sorted(theme.ROLE_SCALE.items()):
            self.assertGreaterEqual(arabic_px, latin_px,
                                    "%s is %dpx in Arabic and %dpx in Latin"
                                    % (name, arabic_px, latin_px))
            self.assertGreaterEqual(arabic_weight, latin_weight,
                                    "%s is lighter in Arabic than in Latin" % name)

    def test_a_role_answers_in_the_language_it_is_asked_in(self):
        i18n.set_language("en")
        self.assertEqual(theme.role("body"), theme.ROLE_SCALE["body"][0])
        i18n.set_language("ar")
        self.assertEqual(theme.role("body"), theme.ROLE_SCALE["body"][2])

    MONOSPACE = ("Consolas", "DejaVu Sans Mono", "Courier New", "monospace")

    def test_the_mono_stack_resolves_to_a_monospaced_face(self):
        """الـmono لازم يفضل mono: سطر السجل بيعتمد على محاذاة الأعمدة.

        الخط المشحون (Noto Sans Arabic) مش mono، فوضعه أول القايمة بيخلّي
        QPlainTextEdit يرسم نص بالبروبشنشال - والوقت والمستوى ما بيتحاذوش.
        العربية تيجي كـfallback بعد عائلات الـmono، مش قبلها.
        """
        text = theme._QSS.template + theme._QSS_WORKSPACE.template
        stacks = [match.group(1).split(",") for match in
                  re.finditer(r"font-family:\s*([^;]+);", text)]
        self.assertTrue(stacks, "no font stack in the sheet at all")
        mono = [stack for stack in stacks
                if any("mono" in family.lower() or "consolas" in family.lower()
                       for family in stack)]
        self.assertTrue(mono, "no monospace stack in the sheet")
        for stack in mono:
            first = stack[0].strip().strip('"')
            self.assertIn(first, self.MONOSPACE,
                          "the monospace stack starts with %r, so it is not "
                          "monospaced any more" % first)

    def test_the_interface_stacks_start_with_the_shipped_family(self):
        text = theme._QSS.template + theme._QSS_WORKSPACE.template
        for match in re.finditer(r"font-family:\s*([^;]+);", text):
            stack = [part.strip().strip('"') for part in match.group(1).split(",")]
            if any("mono" in family.lower() or "consolas" in family.lower()
                   for family in stack):
                continue
            self.assertIn(stack[0], ("Noto Sans Arabic", "Segoe UI"),
                          "an interface stack starts with %r, which is not the "
                          "family the program ships" % stack[0])


if __name__ == "__main__":
    unittest.main()

class TheShippedFontIsReallyThere(unittest.TestCase):
    """الخط المشحون لازم يكون موجود فعلًا، مش مفترض.

    حارس مقاس التصميم بيفشل على الرَينَر في العربي وبينجح هنا بنفس الـhead:
    القياس المحلي بخط Noto Sans Arabic بيدّي 1020 بكسل، وبنفس التست بخط بديل
    (DejaVu Sans) بيدّي 1046 - يعني الفرق كله في الخط المستخدم، مش في التخطيط.
    """

    def test_the_shipped_family_resolves_after_loading(self):
        from PySide6 import QtGui, QtWidgets
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        theme.load_fonts()
        families = set(QtGui.QFontDatabase.families())
        self.assertIn("Noto Sans Arabic", families,
                      "the shipped Arabic family is not available, so every Arabic "
                      "measurement on this machine is a fallback font's measurement")
