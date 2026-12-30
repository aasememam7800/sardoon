# -*- coding: utf-8 -*-
"""الحالة اللي بعد الحالة ما بتورّثش لغتها.

`tests/test_qt.py` بيبني نافذة بلغة الواجهة، واللغة دي حالة على مستوى العملية -
مش على مستوى النافذة. من غير إرجاع، كل حالة بعد كده في نفس العملية بتشوف
العربية: اتقاس على 30 ديسمبر بأن `test_qt` بعدين `test_completeness` في عملية
واحدة خلّى `test_truncated_transcript_fails_but_keeps_partial_files` يدوّر على
نص إنجليزي ويلاقي عربي. الحالتين بيعدّوا لوحدهم، وبيعدّوا تحت عزل الملفات بتاع
المستودع، فالعيب في التسرّب بين الحالات مش في المنتج.

الحالة هنا هي التشغيل المدمج نفسه: الحالتين في عملية واحدة، بالترتيب اللي
بيظهر فيه التسرّب. لو الإرجاع اتشال من `make`، الحالة التانية بتفشل هنا.

**والحالتين بيتشغّلوا بـunittest مش بـpytest:** الشارد بيدير الاختبارات بـ
unittest وماعندهوش pytest، فالعملية اللي بتتبني على `-m pytest` بتموت قبل ما
تشغّل أي حالة - وده اللي حصل على #844 (run 52827475077، شارد 3 من 4:
"No module named pytest"). والفرق بين «السبّاكة ما اشتغلتش» و«التسرّب حصل»
لازم يبان في الرسالة: الحالة دي بتتأكد إن الحالتين اشتغلوا فعلًا قبل ما تدّعي
تسرّب، عشان فشل في التشغيل ما يتحولش إلى اتهام للسبّاكة.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FIRST = "test_qt.WorkspaceTest.test_one_window_three_zones_and_no_steps"
SECOND = ("test_completeness.ProcessOneCompletenessTests"
          "::test_truncated_transcript_fails_but_keeps_partial_files".replace("::", "."))

# بيدير الحالتين في عملية واحدة بالترتيب، وبيرجّع 0 لما يعدّوا.
RUNNER = """
import sys, unittest
sys.path.insert(0, 'tests')
names = [%r, %r]
suite = unittest.TestLoader().loadTestsFromNames(names)
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
"""


def have_qt():
    try:
        import PySide6  # noqa: F401
    except Exception:
        return False
    return True


@unittest.skipUnless(have_qt(), "PySide6 not installed")
class TheLanguageDoesNotLeakBetweenCases(unittest.TestCase):

    def test_the_case_after_the_qt_fixture_still_reads_its_own_language(self):
        with tempfile.TemporaryDirectory() as data:
            env = dict(os.environ)
            # مجلد بيانات فاضي: احتياط، مش الميكانيزم. اللغة حالة على مستوى
            # العملية بتبدأ إنجليزي، وملف الإعدادات ما بيحطهاش - قيس على 30
            # ديسمبر: `{"language": "ar"}` في مجلد البيانات خلّى
            # `engine.load_settings()` ترجّع ar و`i18n.language()` فضلت en،
            # والحالتين عدّوا والملف موجود. الفولدر بيفضل هنا لو اللغة اتنقلت
            # للإعدادات يوم من الأيام.
            env["LOCALAPPDATA"] = data
            env["QT_QPA_PLATFORM"] = "offscreen"
            env.pop("PYTHONPATH", None)
            result = subprocess.run(
                [sys.executable, "-c", RUNNER % (FIRST, SECOND)],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        output = (result.stdout or "") + (result.stderr or "")

        # قبل أي كلام عن التسرّب: الحالتين اشتغلوا فعلًا؟ الرسالة اللي بتقول
        # «السبّاكة بتسرّب» على تشغيل ما حصلش هي نفس العيب اللي الحالة دي اتكتبت
        # عشانه. ذكر الاسم في رسالة خطأ مش دليل إن الحالة اشتغلت.
        #
        # والسطر اللي unittest بيطبعه مش واحد على كل بايثون: على 3.10 هو
        # `<method> (<module>.<class>) ... ok`، وعلى اللي في الشارد بيحط الاسم
        # الكامل جوه القوسين - `<method> (<module>.<class>.<method>) ... ok`.
        # قيس الاتنين على #844: run 52829774867، شارد 3 من 4، والحالتين
        # اشتغلوا وعدّوا والسطر كان بالشكل التاني، فالمطابقة على الشكل الأول
        # بس خلّت الحالة تقول «السبّاكة ما اشتغلتش» على تشغيل نجح. عشان كده
        # المطابقة على اللي بيعرّف السطر - اسم الحالة في أوله و`module.class`
        # جوه القوسين - مش على الشكل الكامل ولا على كلمة الحكم: الحكم ممكن
        # يكون على سطر بعده (Qt بيطبع تحذير في نص السطر) وأي طباعة زيادة من
        # العملية مش من حق الحالة تتوقعها.
        executed = []
        for name in (FIRST, SECOND):
            module, cls, method = name.rsplit(".", 2)
            line = re.compile(r"^%s \(%s\.%s[.)]"
                              % (re.escape(method), re.escape(module), re.escape(cls)),
                              re.MULTILINE)
            if not line.search(output):
                executed.append(name)
        if executed:
            self.fail(
                "the harness could not run the pair, so this case measured "
                "nothing about the fixture: %s never ran and the runner exited "
                "%d:\n%s"
                % (", ".join(executed), result.returncode, output[-3000:]))

        self.assertEqual(
            0, result.returncode,
            "the case that runs after the Qt fixture did not pass in the same "
            "process, so the fixture is leaking the interface language it sets:\n"
            + output[-3000:])


if __name__ == "__main__":
    unittest.main()
