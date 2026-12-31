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
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import python_pin  # noqa: E402

MANIFEST = [
    {"version": "3.11.9", "files": [{"platform": "win32"}, {"platform": "linux"},
                                    {"platform": "darwin"}]},
    {"version": "3.11.18", "files": [{"platform": "linux"}, {"platform": "rhel"}]},
    {"version": "3.11.20", "files": [{"platform": "linux"}]},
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
        thin = [{"version": "3.11.9", "files": [{"platform": "linux"}]}]
        code, lines = python_pin.check(fetch=lambda: thin, folder=folder)
        self.assertEqual(1, code, lines)
        self.assertIn("darwin", " ".join(lines), lines)

    def test_an_unreadable_manifest_is_not_a_pass(self):
        folder = self._workflows([("build.yml", "windows-latest", "3.11.9")])

        def unreadable():
            raise OSError("no network")
        code, lines = python_pin.check(fetch=unreadable, folder=folder)
        self.assertEqual(1, code, "a pin whose age is unknown was reported as fine: %r"
                         % (lines,))
        self.assertIn("unknown", " ".join(lines).lower(), lines)

    def test_the_age_is_checked_by_something_that_runs(self):
        """التثبيت اللي بيتقادم بصمت محتاج تشغيل، مش تعليق فيه تاريخ."""
        path = os.path.join(ROOT, ".github", "workflows", "interpreter-pin.yml")
        self.assertTrue(os.path.exists(path),
                        "nothing runs the pin's age check, so it cannot notice a stale pin")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        live = "\n".join(line for line in text.splitlines()
                         if not line.strip().startswith("#"))
        self.assertIn("cron:", live, "the age check has no live cron line")
        self.assertIn("python tools/python_pin.py", live,
                      "the scheduled workflow does not run the check")
        triggers = live.split("permissions:", 1)[0]
        for forbidden in ("  push:", "  pull_request:", "  merge_group:"):
            self.assertNotIn(forbidden, triggers,
                             "the age check is triggered by %r, so it reds heads that "
                             "have already merged" % forbidden.strip())


if __name__ == "__main__":
    unittest.main()
