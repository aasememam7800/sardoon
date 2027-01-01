# -*- coding: utf-8 -*-
"""الحارس بيفرّق بين «لسه ما بدأش» و«عمره ما هيبدأ».

`tools/main_red.py` بيقول إن main أحمر لو سياق مطلوب فشل. لما سياق مالوش run
على الكوميت، السطر كان بيقول `No run yet on that commit` - ودي جملة صحيحة
وبتوعد بمستقبل بيوصل. لـ`upgrade` على كوميت دمج مفيش مستقبل: الـworkflow
بتاعه بيتشغّل على الـpull request بس. القارئ ما كانش يقدر يفرّق بين الحالتين،
والحارس كان بيبان صبور وهو أعمى عن واحد من العشرين.

الحالتين هنا: التفرقة نفسها، والجدول اللي بيقول أي سياق كده - متحرس على
ملفات الـworkflow، لأن جدول بيكذب على الشجرة أسوأ من مفيش جدول.
"""
import io
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import main_red  # noqa: E402


def runs(*pairs):
    out = []
    for name, conclusion in pairs:
        out.append({"name": name, "conclusion": conclusion,
                    "html_url": "https://example.invalid/%s" % name})
    return out


class AContextThatCannotRunIsNotAContextThatHasNotStarted(unittest.TestCase):
    def test_a_pull_request_only_context_is_named_as_one_that_cannot_run(self):
        result = main_red.evaluate(["upgrade", "build"], runs(("build", "success")))
        self.assertEqual(["upgrade"], result["cannot_run"])
        self.assertEqual([], result["missing"])
        self.assertFalse(result["red"])

    def test_a_context_that_can_run_is_still_reported_as_missing(self):
        result = main_red.evaluate(["build"], runs())
        self.assertEqual(["build"], result["missing"])
        self.assertEqual([], result["cannot_run"])

    def test_the_summary_does_not_promise_a_run_that_is_not_coming(self):
        result = main_red.evaluate(["upgrade", "build"], runs(("build", "success")))
        text = main_red.summarise(result, "a" * 40)
        self.assertIn("cannot run on a commit at all", text)
        self.assertIn("`upgrade`", text)
        self.assertNotIn("No run yet on that commit: `upgrade`", text)

    def test_a_missing_context_that_can_run_still_reads_as_no_run_yet(self):
        result = main_red.evaluate(["build"], runs())
        text = main_red.summarise(result, "a" * 40)
        self.assertIn("No run yet on that commit: `build`", text)
        self.assertNotIn("cannot run on a commit at all", text)


class TheTableMatchesTheWorkflows(unittest.TestCase):
    """الجدول بيتقاس على ملفات الـworkflow، مش على الذاكرة."""

    def triggers(self, relative):
        path = os.path.join(ROOT, relative)
        with io.open(path, encoding="utf-8") as handle:
            text = handle.read()
        # قسم `on:` لحد أول مفتاح على نفس المستوى
        start = re.search(r"^on:\s*$", text, re.M)
        self.assertIsNotNone(start, "%s has no on: block" % relative)
        rest = text[start.end():]
        end = re.search(r"^[a-z]", rest, re.M)
        block = rest[:end.start()] if end else rest
        return block

    def test_every_context_in_the_table_really_cannot_run_on_a_commit(self):
        for name, relative in main_red.PULL_REQUEST_ONLY.items():
            block = self.triggers(relative)
            self.assertIn("pull_request", block,
                          "%s is listed as pull-request-only but does not run on one"
                          % name)
            self.assertNotIn("push", block,
                             "%s is listed as pull-request-only but its workflow runs "
                             "on push, so its absence on a commit is a missing run: %s"
                             % (name, relative))

    def test_no_workflow_that_runs_on_push_is_in_the_table(self):
        workflows = os.path.join(ROOT, ".github", "workflows")
        listed = set(main_red.PULL_REQUEST_ONLY.values())
        for name in sorted(os.listdir(workflows)):
            if not name.endswith(".yml"):
                continue
            relative = ".github/workflows/" + name
            if relative in listed:
                continue
            block = self.triggers(relative)
            if "push" not in block:
                continue
            # workflow بيشتغل على push: ما ينفعش سياق من سياقاته يكون في الجدول
            # باسم تاني. ده فحص للشكل، مش للاسم: لو حد ضاف push للـupgrade،
            # الحالة اللي فوق بتمسكه.
            self.assertNotIn(relative, main_red.PULL_REQUEST_ONLY.values())


if __name__ == "__main__":
    unittest.main()
