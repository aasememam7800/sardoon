# -*- coding: utf-8 -*-
"""كل job متثبّت على أحدث patch عند منصته، والتثبيت بيتقاس بحاجة بترجع فشل.

`python-version: '3.11'` عيلة مش إصدار. وتثبيت رقم واحد للكل غلط بشكل تاني:
`actions/python-versions` مش بتبني كل patch لكل منصة - 3.11.18 موجود لـ linux
و rhel بس، وأحدث 3.11 على win32 هو 3.11.9 - فتثبيت 3.11.18 في شغل ويندوز
بيفشل على كل job ويندوز. القاعدة هنا: أحدث patch متاح للمنصة، والتثبيت بيتقارن
بقايمة المنصة نفسها.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import python_pin  # noqa: E402

MANIFEST = [
    {"version": "3.11.9", "files": [{"platform": "win32", "arch": "x64"}, {"platform": "linux", "arch": "x64"},
                                    {"platform": "darwin", "arch": "x64"}]},
    {"version": "3.11.18", "files": [{"platform": "linux", "arch": "x64"}, {"platform": "rhel", "arch": "x64"}]},
    {"version": "3.11.20", "files": [{"platform": "linux", "arch": "x64"}]},
]


class TheWorkflowsPinOnePython(unittest.TestCase):
    def _workflows(self, rows):
        """مجلد workflows صغير: الحالات دي بتقيس الحساب، مش الشجرة الحقيقية."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for name, runner, version in rows:
            with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
                handle.write("jobs:\n  %s:\n    runs-on: %s\n    steps:\n"
                             "      - uses: actions/setup-python@v5\n        with:\n"
                             "          python-version: '%s'\n"
                             % (name.replace(".yml", ""), runner, version))
        return folder

    def _manifest_file(self, rows=None):
        path = os.path.join(tempfile.mkdtemp(), "manifest.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(rows if rows is not None else MANIFEST, handle)
        return path

    def test_every_pin_in_the_tree_is_a_full_patch_on_a_known_platform(self):
        entries = python_pin.pins()
        self.assertTrue(entries, "no workflow asks for a Python version at all")
        for name, job, runner, value in entries:
            self.assertRegex(value, r"^\d+\.\d+\.\d+$",
                             "%s (%s) does not pin a full patch: %r" % (name, job, value))
            self.assertTrue(python_pin.platform_for(runner),
                            "%s (%s) runs on %r, which the pin check cannot map to a platform"
                            % (name, job, runner))

    def test_a_patch_with_no_build_for_the_platform_is_named(self):
        """الحالة اللي فشلت على ست runners: ويندوز مثبّت على patch مالوش ملف هناك."""
        folder = self._workflows([("build.yml", "windows-latest", "3.11.18")])
        code, lines = python_pin.check(
            fetch=lambda: MANIFEST, folder=folder)
        self.assertEqual(1, code, lines)
        said = " ".join(lines)
        self.assertIn("win32", said, "the platform is not named: %r" % (said,))
        self.assertIn("3.11.18", said, "the pinned patch is not named: %r" % (said,))

    def test_a_platform_at_its_newest_patch_passes(self):
        folder = self._workflows([("build.yml", "windows-latest", "3.11.9"),
                                  ("other.yml", "ubuntu-latest", "3.11.20")])
        code, lines = python_pin.check(fetch=lambda: MANIFEST, folder=folder)
        self.assertEqual(0, code, lines)

    def test_a_pin_older_than_its_platform_newest_is_named(self):
        folder = self._workflows([("build.yml", "ubuntu-latest", "3.11.18")])
        code, lines = python_pin.check(fetch=lambda: MANIFEST, folder=folder)
        self.assertEqual(1, code, lines)
        self.assertIn("3.11.20", " ".join(lines),
                      "the newer patch on that platform is not named: %r" % (lines,))

    def test_a_platform_with_no_builds_at_all_is_named(self):
        folder = self._workflows([("build.yml", "macos-latest", "3.11.9")])
        thin = [{"version": "3.11.9", "files": [{"platform": "linux", "arch": "x64"}]}]
        code, lines = python_pin.check(fetch=lambda: thin, folder=folder)
        self.assertEqual(1, code, lines)
        self.assertIn("darwin", " ".join(lines), lines)

    def test_a_patch_built_only_for_another_architecture_is_refused_by_name(self):
        """الـpatch اللي موجود، بس ببناء معماري تاني، مش تثبيت شغّال.

        ده اللي حصل فعلًا: القايمة فيها 3.11.18 لـ linux، والقاعدة على
        (platform, arch) هي اللي بتفرّق بين «الـpatch مش موجود» و«موجود لمعمارية
        تانية» - والرسالة لازم تقول المعمارية والـpatch، مش الكود بس.
        """
        arm_only = [
            {"version": "3.11.18", "files": [{"platform": "win32", "arch": "arm64"},
                                             {"platform": "linux", "arch": "x64"}]},
        ]
        folder = self._workflows([("build.yml", "windows-latest", "3.11.18")])
        code, lines = python_pin.check(fetch=lambda: arm_only, folder=folder)
        self.assertEqual(1, code, lines)
        said = " ".join(lines)
        self.assertIn("3.11.18", said, "the message does not name the patch: %r" % (said,))
        self.assertIn("x64", said, "the message does not name the architecture: %r" % (said,))
        self.assertIn("win32", said, "the message does not name the platform: %r" % (said,))

    def test_a_commented_runner_below_the_real_one_does_not_decide_the_platform(self):
        """الكومنت بيتشال قبل أي مفتاح، مش بعده.

        `# runs-on: ubuntu-latest` تحت `runs-on: windows-latest` الحقيقي كان
        بيغيّر المنصة لآخر سطر اتقري - فالـjob اتقاس لينكس - والتثبيت يعدّي على 3.11.18 اللي ويندوز ما عندوش
        بناء ليه. الحالة بتقيس المنصة اللي اتقاست، والرفض اللي بيتبعها.
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, "build.yml"), "w", encoding="utf-8") as handle:
            handle.write("jobs:\n  build:\n    runs-on: windows-latest\n"
                         "    # runs-on: ubuntu-latest  (an alternative kept for the day\n"
                         "    # the image moves - not the runner this job uses)\n"
                         "    steps:\n"
                         "      - uses: actions/setup-python@v5\n        with:\n"
                         "          python-version: '3.11.18'\n")
        entries = python_pin.pins(folder)
        self.assertEqual(1, len(entries), entries)
        self.assertEqual("win32", python_pin.platform_for(entries[0][2]),
                         "the commented runner decided the platform: %r" % (entries[0][2],))
        code, lines = python_pin.check(fetch=lambda: MANIFEST, folder=folder)
        self.assertEqual(1, code, lines)
        said = " ".join(lines)
        self.assertIn("win32", said,
                      "the pin was checked against the wrong platform: %r" % (said,))

    def test_a_runner_named_inside_a_run_step_is_not_the_runner(self):
        """`run: echo "runs-on: ubuntu-24.04"` جوه step مش runner.

        القارئ النصي كان بياخد آخر سطر فيه `runs-on:` في الملف، فالـecho ده كان
        بيقلب job ويندوز لينكس - والتثبيت بيعدّي على 3.11.9 اللي موجود للاتنين،
        فالإجابة الغلط بتبقى خضرا. البنيان بيفرّق بين مفتاح ونص.
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, "build.yml"), "w", encoding="utf-8") as handle:
            handle.write("jobs:\n  build:\n    runs-on: windows-latest\n    steps:\n"
                         "      - name: say it\n"
                         "        run: 'echo \"runs-on: ubuntu-24.04\"'\n"
                         "      - uses: actions/setup-python@v5\n        with:\n"
                         "          python-version: '3.11.9'\n")
        entries = python_pin.pins(folder)
        self.assertEqual(1, len(entries), entries)
        self.assertEqual("win32", python_pin.platform_for(entries[0][2]),
                         "the echoed string decided the platform: %r" % (entries[0][2],))
        code, lines = python_pin.check(fetch=lambda: MANIFEST, folder=folder)
        self.assertEqual(0, code, lines)
        self.assertIn("win32", " ".join(lines),
                      "the pin was checked against the wrong platform: %r" % (lines,))

    def test_an_unrecognised_runner_is_named_rather_than_passed(self):
        """رسالة الحالة هي اللي بتتقاس، مش رمز الخروج.

        فرع تاني بيرجّع 1 كمان، فحالة بتقيس الكود بس ما تقدرش تفرّق بين
        «التسمية مش معروفة» و«الـpatch مالوش بناء» - والحالتين بيبعتوا القارئ
        لمكانين مختلفين.
        """
        folder = self._workflows([("build.yml", "self-hosted-runner", "3.11.9")])
        code, lines = python_pin.check(fetch=lambda: MANIFEST, folder=folder)
        self.assertEqual(1, code, lines)
        said = " ".join(lines)
        self.assertIn("not mapped to a platform", said,
                      "the message does not say the runner label is the problem: %r" % (said,))
        self.assertIn("self-hosted-runner", said,
                      "the message does not name the label it could not place: %r" % (said,))

    def test_a_runner_that_asks_for_arm_is_checked_against_arm_builds(self):
        """الليبل اللي بيقول arm بيتقاس على بناء arm64، مش على x64."""
        folder = self._workflows([("build.yml", "windows-11-arm", "3.11.20")])
        manifest = [{"version": "3.11.20",
                     "files": [{"platform": "win32", "arch": "x64"}]}]
        code, lines = python_pin.check(fetch=lambda: manifest, folder=folder)
        self.assertEqual(1, code,
                         "an arm runner was checked against an x64 build: %r" % (lines,))
        self.assertIn("arm64", " ".join(lines),
                      "the failure does not name the architecture: %r" % (lines,))

    def test_a_missing_parser_is_a_sentence_not_a_traceback(self):
        """اللي ما اتقراش ما بيتقالش عنه تمام - وده يشمل الحاجة اللي بتقرا."""
        folder = self._workflows([("build.yml", "ubuntu-24.04", "3.11.18")])
        original = python_pin.yaml
        python_pin.yaml = None
        self.addCleanup(setattr, python_pin, "yaml", original)
        code, lines = python_pin.check(fetch=lambda: [], folder=folder)
        self.assertEqual(1, code, lines)
        self.assertIn("PyYAML", " ".join(lines),
                      "the failure does not say what is missing: %r" % (lines,))

    def test_an_unreadable_manifest_is_not_a_pass(self):
        folder = self._workflows([("build.yml", "windows-latest", "3.11.9")])

        def unreadable():
            raise OSError("no network")
        code, lines = python_pin.check(fetch=unreadable, folder=folder)
        self.assertEqual(1, code, "a pin whose age is unknown was reported as fine: %r"
                         % (lines,))
        self.assertIn("unknown", " ".join(lines).lower(), lines)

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
