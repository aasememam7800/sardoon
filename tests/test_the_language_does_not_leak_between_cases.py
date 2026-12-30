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
"No module named pytest").

**والحالة ما بتقراش وصف unittest للحالة:** الصياغة بتختلف بين إصدارات بايثون
(3.10 بيحط `module.class` جوه القوسين، و3.11 بيحط الاسم الكامل) وQt بيطبع
تحذير في نص السطر، فقراءتها خلّت الحالة تقول «السبّاكة ما اشتغلتش» على تشغيل
نجح (run 52829774867). السبّاك بقى بيطبع علامة من عندنا - `RESULT <id>
ok|fail|skip` من `addSuccess`/`addFailure`/`addError`/`addSkip` - وبيرجّع كود
خروج بيقرره هو: 0 لما الاتنين يشتغلوا ويقولوا ok، و1 لما الاتنين يشتغلوا وواحد
ما قالش ok، و2 لما واحد منهم ما اشتغلش. والحالة بتتأكد من تلات حاجات: إن
الاتنين طبعوا علامة، وإن مفيش واحد منهم skip، وإن الكود صفر - عشان «السبّاكة
ما اشتغلتش» و«الحالة اتخطّت» ما يتحوّلوش لاتهام للسبّاكة.
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FIRST = "test_qt.WorkspaceTest.test_one_window_three_zones_and_no_steps"
SECOND = ("test_completeness.ProcessOneCompletenessTests"
          "::test_truncated_transcript_fails_but_keeps_partial_files".replace("::", "."))

# بيدير الحالتين في عملية واحدة بالترتيب، وبيقرر بنفسه: 0 عدّوا،
# 1 اشتغلوا وواحد ما عدّاش، 2 واحد منهم ما اشتغلش.
RUNNER = """
import sys, unittest
sys.path.insert(0, 'tests')
names = [%r, %r]

seen = {}


class Recording(unittest.TextTestResult):
    # العلامة دي مكتوبة هنا، مش وصف unittest للحالة: الصياغة بتختلف بين
    # إصدارات بايثون، والعلامة دي بنتحكم فيها.
    def _say(self, test, word):
        tid = test.id()
        seen[tid] = word
        print('RESULT ' + tid + ' ' + word)
        sys.stdout.flush()

    def addSuccess(self, test):
        unittest.TextTestResult.addSuccess(self, test)
        self._say(test, 'ok')

    def addFailure(self, test, err):
        unittest.TextTestResult.addFailure(self, test, err)
        self._say(test, 'fail')

    def addError(self, test, err):
        unittest.TextTestResult.addError(self, test, err)
        self._say(test, 'fail')

    def addSkip(self, test, reason):
        unittest.TextTestResult.addSkip(self, test, reason)
        self._say(test, 'skip')


def flatten(suite):
    out = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            out.extend(flatten(item))
        else:
            out.append(item)
    return out


loader = unittest.TestLoader()
suite = unittest.TestSuite()
loadable = True
for name in names:
    part = loader.loadTestsFromName(name)
    found = flatten(part)
    if not found or any(type(c).__name__ == '_FailedTest' for c in found):
        print('COULD NOT LOAD ' + name)
        loadable = False
    suite.addTest(part)

if loadable:
    unittest.TextTestRunner(stream=sys.stderr, verbosity=2,
                            resultclass=Recording).run(suite)

outcomes = [seen.get(n) for n in names]
if None in outcomes:
    sys.exit(2)
sys.exit(0 if all(o == 'ok' for o in outcomes) else 1)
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

        # الحالة دي ما بتقراش وصف unittest للحالة، لأن الصياغة بتختلف بين
        # الإصدارات (3.10 بيحط `module.class` جوه القوسين، و3.11 بيحط الاسم
        # الكامل) وQt بيطبع تحذير في نص السطر. السبّاك بيطبع علامة كتبناها
        # إحنا - `RESULT <id> ok|fail|skip` - والحالة بتقرا العلامات دي وكود
        # الخروج اللي السبّاك بيقرره: 0 لما الاتنين يشتغلوا ويقولوا ok، و1 لما
        # الاتنين يشتغلوا وواحد ما قالش ok، و2 لما واحد منهم ما اشتغلش أصلًا.
        # والعلامة بتحمل الحكم عشان حالة skipped ما تعدّيش على إنها «اشتغلت».
        markers = {}
        for line in output.splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[0] == "RESULT":
                markers[parts[1]] = parts[2]

        missing = [n for n in (FIRST, SECOND) if n not in markers]
        self.assertFalse(
            missing,
            "the harness could not run the pair, so this case measured nothing "
            "about the fixture: %s produced no result line and the runner exited "
            "%d:\n%s" % (", ".join(missing), result.returncode, output[-3000:]))

        skipped = [n for n in (FIRST, SECOND) if markers[n] == "skip"]
        self.assertFalse(
            skipped,
            "a skipped case is not a measured case, so this run says nothing "
            "about the fixture: %s was skipped and the runner exited %d:\n%s"
            % (", ".join(skipped), result.returncode, output[-3000:]))

        self.assertEqual(
            0, result.returncode,
            "the case that runs after the Qt fixture did not pass in the same "
            "process, so the fixture is leaking the interface language it sets: "
            "the results were %s and the runner exited %d:\n%s"
            % (markers, result.returncode, output[-3000:]))


if __name__ == "__main__":
    unittest.main()
