# -*- coding: utf-8 -*-
"""الحالة اللي بعد الحالة ما بتورّثش لغتها.

`tests/test_qt.py` بيبني نافذة بلغة الواجهة، واللغة دي بتتغيّر للعملية كلها - مش
للنافذة. من غير إرجاع، كل حالة بعد كده في نفس العملية بتشوف العربية: اتقاس على
30 ديسمبر بأن `test_qt` بعدين `test_completeness` في عملية واحدة خلّى
`test_truncated_transcript_fails_but_keeps_partial_files` يدوّر على نص إنجليزي
ويلاقي عربي. الحالتين بيعدّوا لوحدهم، وبيعدّوا تحت عزل الملفات بتاع المستودع،
فالعيب في التسرّب بين الحالات مش في المنتج.

الحالة هنا هي التشغيل المدمج نفسه: العمليتين في عملية واحدة، بالترتيب اللي
بيظهر فيه التسرّب. لو الإرجاع اتشال من `make`، الحالة التانية بتفشل هنا.
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FIRST = "tests/test_qt.py::WorkspaceTest::test_one_window_three_zones_and_no_steps"
SECOND = ("tests/test_completeness.py::ProcessOneCompletenessTests"
          "::test_truncated_transcript_fails_but_keeps_partial_files")


def have_qt():
    try:
        import PySide6  # noqa: F401
    except Exception:
        return False
    return True


@unittest.skipUnless(have_qt(), "PySide6 not installed")
class TheLanguageDoesNotLeakBetweenCases(unittest.TestCase):

    def test_the_case_after_the_qt_fixture_still_reads_its_own_language(self):
        # مجلد بيانات فاضي: الترجمة بتتقرا من إعدادات البرنامج، وإعدادات
        # موجودة على الجهاز بتخلي الحالة تقيس الجهاز بدل ما تقيس التسرّب.
        with tempfile.TemporaryDirectory() as data:
            env = dict(os.environ)
            env["LOCALAPPDATA"] = data
            env["QT_QPA_PLATFORM"] = "offscreen"
            env.pop("PYTHONPATH", None)
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                 FIRST, SECOND],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        output = (result.stdout or "") + (result.stderr or "")
        self.assertEqual(
            0, result.returncode,
            "the case that runs after the Qt fixture did not pass in the same "
            "process, so the fixture is leaking the interface language it sets:\n"
            + output[-3000:])


if __name__ == "__main__":
    unittest.main()
