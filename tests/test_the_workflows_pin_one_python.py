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

    def _live(self, text):
        """الملف بلا سطور الكومنت: مفتاح متعلّق في كومنت مش جدولة."""
        return "\n".join(line for line in text.splitlines()
                         if not line.strip().startswith("#"))

    def _cron_problem(self, text):
        """سبب واحد إن الجدولة دي مش جدولة بتشتغل كل يوم، أو '' لو تمام.

        المفتاح لوحده مش جدولة: `schedule: []` و`# schedule:` وcron سنوي كلهم
        بيعدّوا على فحص نصي. اللي بيتأكد هنا إن فيه cron خماسي صالح، وإن
        يوم-الشهر والشهر واليوم-في-الأسبوع كلهم `*`، فأي واحد منهم متثبّت
        معناه الجدولة أندر من يومية.
        """
        live = self._live(text)
        if "schedule:" not in live:
            return "the age check has no schedule"
        entries = [line.split("cron:", 1)[1].strip()
                   for line in live.splitlines() if "cron:" in line]
        if not entries:
            return "the schedule carries no cron entry, so the workflow never fires"
        for entry in entries:
            fields = entry.strip("'\"").split()
            if len(fields) != 5:
                return "the cron %r is not five fields" % (entry,)
            for field in fields:
                if not re.match(r"^[0-9*/,\-]+$", field):
                    return "the cron %r has a field that is not a number, *, /, , or -" % (entry,)
            if fields[2] != "*" or fields[3] != "*" or fields[4] != "*":
                return ("the cron %r pins the day of the month, the month or the weekday, "
                        "so it fires rarer than daily" % (entry,))
        return ""

    def test_the_age_is_checked_by_something_that_runs(self):
        """التثبيت اللي بيتقادم بصمت محتاج تشغيل، مش تعليق فيه تاريخ."""
        path = os.path.join(ROOT, ".github", "workflows", "interpreter-pin.yml")
        self.assertTrue(os.path.exists(path),
                        "nothing runs the pin's age check, so it cannot notice a stale pin")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertEqual("", self._cron_problem(text),
                         "the age check is not scheduled to run every day: %s"
                         % (self._cron_problem(text),))
        self.assertIn("python tools/python_pin.py", self._live(text),
                      "the scheduled workflow does not run the check")
        triggers = self._live(text).split("permissions:", 1)[0]
        for forbidden in ("  push:", "  pull_request:", "  merge_group:"):
            self.assertNotIn(forbidden, triggers,
                             "the age check is triggered by %r, so it reds heads that "
                             "have already merged" % forbidden.strip())

    def test_the_schedule_check_can_tell_the_shapes_apart(self):
        """الجدولة اللي بتتقرا بالنص ما بتعرفش الجدولة اللي مش بتشتغل.

        كل شكل من دول كان بيعدّي على `"schedule:" in text`: قايمة فاضية، cron
        سنوي، cron متثبّت على أول الشهر، cron أسبوعي، والمفتاح متعلّق في كومنت.
        الحالة بتقيس إن الفحص بيرفضهم وبيقبل الشكل اليومي، فالفرق بين «فيه
        مفتاح» و«فيه تشغيل» هو اللي بيتقاس.
        """
        daily = ("on:\n  schedule:\n    - cron: '17 4 * * *'\n  workflow_dispatch:\n"
                 "\npermissions:\n  contents: read\n")
        self.assertEqual("", self._cron_problem(daily), "the daily shape was refused")
        shapes = {
            "an empty schedule list":
                "on:\n  schedule: []\n\npermissions:\n",
            "a cron that fires once a year":
                "on:\n  schedule:\n    - cron: '17 4 1 1 *'\n\npermissions:\n",
            "a cron pinned to the first of the month":
                "on:\n  schedule:\n    - cron: '0 4 1 * *'\n\npermissions:\n",
            "a cron that fires once a week":
                "on:\n  schedule:\n    - cron: '17 4 * * 1'\n\npermissions:\n",
            "a cron with six fields":
                "on:\n  schedule:\n    - cron: '17 4 * * * *'\n\npermissions:\n",
            "a cron with a named weekday":
                "on:\n  schedule:\n    - cron: '17 4 * * MON'\n\npermissions:\n",
            "the schedule commented out":
                "on:\n  # schedule:\n  #   - cron: '17 4 * * *'\n  workflow_dispatch:\n\npermissions:\n",
            "the schedule deleted":
                "on:\n  workflow_dispatch:\n\npermissions:\n",
        }
        for name, text in shapes.items():
            self.assertTrue(self._cron_problem(text),
                            "%s passed a check that is supposed to refuse it: %r"
                            % (name, text))


if __name__ == "__main__":
    unittest.main()
