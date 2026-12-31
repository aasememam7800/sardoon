# -*- coding: utf-8 -*-
"""الـinterpreter متثبّت على patch، وسنّه بيتقاس بشيء بيرجع فشل.

`python-version: '3.11'` عيلة مش إصدار: نفس الاختبار بيرفض حالتين على 3.11.10
وواحدة على 3.11.18، واللي بيقرر الدمج لازم يبقى إصدار واحد. والحالتين اللي
الأداة بتتقاس عليها: patch ورا python.org بأكتر من المسموح، وقايمة إصدارات ما
اتقرتش - والتانية فشل مش نجاح، لأن تثبيت محدش عارف هو ورا ولا لأ تثبيت متقادم.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import python_pin  # noqa: E402


class TheWorkflowsPinOnePython(unittest.TestCase):
    def test_every_workflow_pins_a_full_patch_and_they_all_agree(self):
        entries = python_pin.pins()
        self.assertTrue(entries, "no workflow asks for a Python version at all")
        self.assertEqual([], python_pin.problems(entries),
                         "the tree does not pin one full patch: %r" % (entries,))
        self.assertEqual(1, len({value for _name, value in entries}))

    def _workflows(self, value="3.11.18"):
        """مجلد workflows صغير: الحالات دي بتقيس الحساب، مش الشجرة الحقيقية.

        من غير كده الحالة بتقرا `.github/workflows` الحقيقي، فأي تعديل في
        workflow بيحمّرها - وحالة «قايمة ما اتقرتش» تقدر تحمر لسبب مش بتاعها.
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, "one.yml"), "w", encoding="utf-8") as handle:
            handle.write("jobs:\n  t:\n    steps:\n      - uses: actions/setup-python@v5\n"
                         "        with:\n          python-version: '%s'\n" % value)
        return folder

    def _fetch_up_to(self, newest):
        """python.org وهمي: الصفحات موجودة لحد الـpatch اللي نقوله."""
        def fetch(url):
            tail = url.rstrip("/").rsplit("python-", 1)[1]   # '31120'
            return int(tail[3:]) <= newest
        return fetch

    def test_a_pin_behind_by_more_than_allowed_is_named(self):
        code, lines = python_pin.check(fetch=self._fetch_up_to(22), max_behind=3,
                                folder=self._workflows())
        self.assertEqual(1, code, lines)
        said = " ".join(lines)
        self.assertIn("3.11.18", said, "the pin is not named: %r" % (said,))
        self.assertIn("3.11.22", said, "the release that exists is not named: %r" % (said,))

    def test_a_pin_within_the_allowance_passes(self):
        code, lines = python_pin.check(fetch=self._fetch_up_to(20), max_behind=3,
                                folder=self._workflows())
        self.assertEqual(0, code, lines)

    def test_an_unreadable_release_list_is_not_a_pass(self):
        def unreadable(_url):
            raise OSError("no network")
        code, lines = python_pin.check(fetch=unreadable, folder=self._workflows())
        self.assertEqual(1, code, "a pin whose age is unknown was reported as fine: %r"
                         % (lines,))
        self.assertIn("unknown", " ".join(lines).lower(),
                      "the failure does not say the age is unknown: %r" % (lines,))

    def test_the_age_is_checked_by_something_that_runs(self):
        """التثبيت اللي بيتقادم بصمت محتاج تشغيل، مش تعليق فيه تاريخ."""
        path = os.path.join(ROOT, ".github", "workflows", "interpreter-pin.yml")
        self.assertTrue(os.path.exists(path),
                        "nothing runs the pin's age check, so it cannot notice a stale pin")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("schedule:", text, "the age check has no schedule")
        self.assertIn("python tools/python_pin.py", text,
                      "the scheduled workflow does not run the check")
        triggers = text.split("permissions:", 1)[0]
        for forbidden in ("  push:", "  pull_request:", "  merge_group:"):
            self.assertNotIn(forbidden, triggers,
                             "the age check is triggered by %r, so it reds heads that "
                             "have already merged" % forbidden.strip())


if __name__ == "__main__":
    unittest.main()
