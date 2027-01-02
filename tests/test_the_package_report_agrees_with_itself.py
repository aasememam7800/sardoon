# -*- coding: utf-8 -*-
"""تقرير الحزم ما يخالفش نفسه: اللي بيتطبع واللي بيرجع من قراءة واحدة.

العيب اللي الحالة دي اتولدت منه: `install_packages()` بيسأل عن الحزمة الواحدة
مرتين - مرة للسطر اللي بيتطبع (`package_status`) ومرة للقيمة اللي بترجع
(`core_packages_available`). على جهاز، السطر قال `FAILED  pysubs2` والجلسة
رجعت نجاح؛ وعلى جهاز تاني، السطر قال «كل حزم بايثون موجودة» والجلسة رجعت فشل.
المستخدم بيقرا السطر، و`setup.bat` بيمشي على القيمة - فالاتنين لازم يبقوا نفس
القراءة، وإلا الشاشة بتقول حاجة والبرنامج بيعمل حاجة تانية.

القراءات في الحالات دي متسلّمة بالترتيب، لأن العيب نفسه هو إن فيه أكتر من
قراءة: قراءة بتقول موجود والتانية بتقول ناقص هي الحالة اللي بتطلع تناقض.
"""
import unittest
from unittest.mock import patch

import bootstrap


def run_with(reads, pip_code=0, pinned="/pinned/requirements.txt"):
    """تشغيل `install_packages` بقراءات محدّدة.

    بيرجّع (القيمة اللي رجعت، السطور اللي اتطبعوا، نداءات pip). القراءات بتاعة
    `pysubs2` بالترتيب، وآخر قراءة بتفضل هي الجواب بعد ما القايمة تخلص - زي
    ما الجهاز بيفضل على حالته.
    """
    values = list(reads)
    lines = []
    pip = []

    def fake_have(module):
        if module != "pysubs2":
            return True
        if len(values) > 1:
            return values.pop(0)
        return values[0] if values else True

    def fake_run(argv):
        pip.append(argv)
        return pip_code, ""

    with patch.object(bootstrap, "have_module", fake_have), \
            patch.object(bootstrap, "out", lines.append), \
            patch.object(bootstrap, "run", fake_run), \
            patch.object(bootstrap, "pinned_requirements", return_value=pinned):
        ok = bootstrap.install_packages()
    return ok, "\n".join(lines), pip


class TheReportAgreesWithItself(unittest.TestCase):
    def test_the_line_it_prints_and_the_answer_it_returns_are_one_reading(self):
        for reads in ([True, False], [False, True], [False, True, False],
                      [False, False], [True, True]):
            with self.subTest(reads=reads):
                ok, text, _ = run_with(reads)
                said_failed = "FAILED" in text
                self.assertEqual(ok, not said_failed,
                                 "the run printed FAILED=%r and returned %r: the person "
                                 "reads the line and setup.bat follows the value, so the "
                                 "two cannot disagree. Output:\n%s"
                                 % (said_failed, ok, text))

    def test_a_missing_package_is_still_installed(self):
        ok, text, pip = run_with([False, False])
        self.assertEqual(1, len(pip), "the installer did not run for a package that is missing")
        self.assertFalse(ok)
        self.assertIn("FAILED", text, "a package that is still missing was not reported")

    def test_a_complete_install_runs_nothing_and_says_so(self):
        ok, text, pip = run_with([True, True])
        self.assertEqual([], pip, "the installer ran when every package was present")
        self.assertTrue(ok)
        self.assertIn("كل حزم بايثون موجودة", text)

    def test_a_run_that_cannot_install_still_agrees_with_itself(self):
        for reads in ([False, False], [False, True]):
            with self.subTest(reads=reads):
                ok, text, pip = run_with(reads, pinned="")
                self.assertEqual([], pip, "the installer ran with no pinned requirements file")
                self.assertEqual(ok, "FAILED" not in text, text)


if __name__ == "__main__":
    unittest.main()
