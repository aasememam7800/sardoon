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
sys.path.insert(0, %r)
names = [%r, %r]

seen = {}
before = {}
after = {}


class Recording(unittest.TextTestResult):
    # العلامة دي مكتوبة هنا، مش وصف unittest للحالة: الصياغة بتختلف بين
    # إصدارات بايثون، والعلامة دي بنتحكم فيها.
    def _say(self, test, word):
        tid = test.id()
        seen[tid] = word
        print('RESULT ' + tid + ' ' + word)
        sys.stdout.flush()

    def startTest(self, test):
        import i18n
        before[test.id()] = i18n.language()
        unittest.TextTestResult.startTest(self, test)

    def stopTest(self, test):
        import i18n
        after[test.id()] = i18n.language()
        print('LANGUAGE ' + test.id() + ' ' + str(before.get(test.id()))
              + ' ' + str(after.get(test.id())))
        sys.stdout.flush()
        unittest.TextTestResult.stopTest(self, test)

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


def language_lines(output):
    """اللغة قبل وبعد كل حالة، من العلامات اللي السبّاك بيطبعها."""
    seen = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] == "LANGUAGE":
            seen[parts[1]] = (parts[2], parts[3])
    return seen


def verdict_message(markers, languages, code, output):
    """سبب الفشل اللي الحالة بتقوله، ومكتوب فيه اللي اتقاس بس.

    الحالة كانت بتقول «السبّاكة بتسرّب اللغة» على أي فشل للحالة التانية - وده
    اتهام مش مقاس: في 1 يناير فشلت الحالة التانية بـ`100 unexpectedly found`
    والرسالة بعتت اتنين يدوّروا على تسرّب مش موجود. الرسالة بقت تقول الفشل،
    وتقول التسرّب بس لما اللغة فعلًا اتغيّرت في القياس.
    """
    leaked = {name: pair for name, pair in languages.items() if pair[0] != pair[1]}
    if leaked:
        return ("the interface language changed between the start and the end of a case "
                "in this process, so a case after it reads a language it did not set: "
                "%r; the results were %s and the runner exited %d:\n%s"
                % (leaked, markers, code, output[-3000:]))
    return ("the case that runs after the Qt fixture did not pass in the same process. "
            "The interface language was the same before and after every case that ran "
            "(%r), so this failure is not a language leak and the message does not "
            "claim one; the results were %s and the runner exited %d:\n%s"
            % (languages, markers, code, output[-3000:]))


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
                [sys.executable, "-c", RUNNER % ("", FIRST, SECOND)],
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
            verdict_message(markers, language_lines(output), result.returncode, output))


class TheMessageDoesNotAccuseTheWrongThing(unittest.TestCase):
    """حالة تانية بتفشل لسبب مالوش علاقة باللغة: الرسالة ما تقولش تسرّب.

    اللي بيحرسه الاختبار ده هو نص الفشل نفسه. قبل كده كان أي فشل للحالة
    التانية بيتقال عليه «السبّاكة بتسرّب اللغة» - وفي 1 يناير كان الفشل
    `100 unexpectedly found in [3, 89, 100, 100, 14, 14, 30, 96]`، والرسالة
    بعتت اتنين يدوّروا على تسرّب مش موجود.
    """

    def test_an_unrelated_failure_does_not_get_accused_of_a_language_leak(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "tmp_unrelated_case.py"), "w",
                      encoding="utf-8") as handle:
                handle.write(
                    "import unittest\n"
                    "class Unrelated(unittest.TestCase):\n"
                    "    def test_fails_for_a_reason_that_is_not_language(self):\n"
                    "        self.assertNotIn(100, [100, 14])\n")
            env = dict(os.environ)
            env["LOCALAPPDATA"] = folder
            env["QT_QPA_PLATFORM"] = "offscreen"
            env.pop("PYTHONPATH", None)
            result = subprocess.run(
                [sys.executable, "-c",
                 RUNNER % (folder, FIRST, "tmp_unrelated_case.Unrelated."
                           "test_fails_for_a_reason_that_is_not_language")],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        output = (result.stdout or "") + (result.stderr or "")
        markers = {}
        for line in output.splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[0] == "RESULT":
                markers[parts[1]] = parts[2]
        self.assertEqual(1, result.returncode,
                         "the synthetic pair did not run as expected: %r\n%s"
                         % (markers, output[-2000:]))
        message = verdict_message(markers, language_lines(output), result.returncode, output)
        self.assertIn("not a language leak", message,
                      "the message does not say the failure is unrelated to language: %s"
                      % message)
        self.assertNotIn("changed between the start and the end", message,
                         "the message still accuses the fixture of a leak it did not "
                         "measure: %s" % message)
        self.assertTrue(language_lines(output), "the run recorded no language measurement")


if __name__ == "__main__":
    unittest.main()
