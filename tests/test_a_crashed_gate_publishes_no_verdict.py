# -*- coding: utf-8 -*-
"""بوابة وقعت مش بوابة رفضت، والفرق لازم يبان على اللوحة.

في 27 ديسمبر 2026 البوابة وقعت على `ModuleNotFoundError` قبل ما تقرر أي حاجة،
والجوبين اللي بيحملوا الاسمين المطلوبين نشروا «مفيش قرار من البوابة» كفشل.
النتيجة إن `main` بقت حمراء على فحص مطلوب، وكل PR اتقفل، والتشخيص خد تلات
محاولات - مش لأن العيب كان صعب، لأن لوحة الفحوص عرضت تلات حالات مختلفة بنفس
الصف الأحمر: البوابة وقعت، والبوابة رفضت، والبوابة حكمت ضد.

التلاتة هنا:
1. تشغيل مالوش قرار ما ينشرش صف. مش فشل، ومش skip - مفيش.
2. ولو ما نشرش، ما يقدرش يزحزح قرار حقيقي أحدث على نفس الـhead.
3. والوقعة ليها صف باسمها، بيفشل، ومش باسم واحد من الاتنين المطلوبين - فاللي
   بيقرا اللوحة يعرف إن البوابة مكسورة، مش إنها رفضت الشغل.
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = (
    os.path.join(HERE, ".github", "workflows", "verdict-gate.yml"),
    os.path.join(HERE, ".github", "workflows", "verdict-gate-rehearsal.yml"),
)
REPORTING_JOBS = ("verdict-code", "verdict-readiness")
REQUIRED_NAMES = ("verdict/code", "verdict/readiness")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def job_block(text, name):
    match = re.search(r"^  %s:\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)" % re.escape(name),
                      text, re.MULTILINE | re.DOTALL)
    assert match, "no job %r in this workflow" % name
    return match.group(1)


def condition_of(block):
    match = re.search(r"^    if: (.+)$", block, re.MULTILINE)
    assert match, "this job has no if: line"
    return match.group(1).strip()


def job_name(block):
    match = re.search(r"^    name: (.+)$", block, re.MULTILINE)
    return match.group(1).strip() if match else ""


class ACrashedGatePublishesNoVerdict(unittest.TestCase):
    def test_the_reporting_jobs_run_only_when_the_gate_decided(self):
        """`always()` مع نتيجة مش مضمونة هو اللي نشر الوقعة كأنها قرار."""
        for path in WORKFLOWS:
            text = read(path)
            for job in REPORTING_JOBS:
                block = job_block(text, job)
                condition = condition_of(block)
                self.assertIn(
                    "needs.verdict.result == 'success'", condition,
                    "%s in %s publishes a verdict row whatever the gate did: %s"
                    % (job, os.path.basename(path), condition))
                self.assertNotIn(
                    "always()", condition,
                    "%s in %s runs even when the gate crashed: %s"
                    % (job, os.path.basename(path), condition))

    def test_a_crash_has_a_row_of_its_own_and_it_is_not_a_required_one(self):
        """الوقعة لازم تبان، وباسم ما يكونش فحص مطلوب."""
        for path in WORKFLOWS:
            text = read(path)
            block = job_block(text, "verdict-crashed")
            name = job_name(block)
            self.assertTrue(name, "the crash job has no name")
            self.assertNotIn(
                name, REQUIRED_NAMES,
                "the crash is published under a required name, so a broken gate "
                "reads as a refused pull request")
            condition = condition_of(block)
            self.assertIn("needs.verdict.result != 'success'", condition,
                          "the crash row does not say when it is the right row: %s"
                          % condition)

    def test_the_crash_row_says_the_gate_did_not_decide(self):
        """الصف الأحمر لازم يقول «البوابة ما قررتش»، مش «الشغل ما عداش»."""
        for path in WORKFLOWS:
            block = job_block(read(path), "verdict-crashed")
            self.assertRegex(
                block.lower(), r"crash|did not decide|could not decide",
                "the crash row does not distinguish itself from a refusal")

    def test_a_refusal_still_fails_under_its_own_name(self):
        """الاتجاه التاني: القرار اللي رفض يفضل صف أحمر بالاسم المطلوب."""
        text = read(WORKFLOWS[0])
        for job, name in zip(REPORTING_JOBS, REQUIRED_NAMES):
            block = job_block(text, job)
            self.assertIn(name, job_name(block))
            self.assertIn("exit 1", block,
                          "%s never fails, so a refusal would read as a pass" % job)


if __name__ == "__main__":
    unittest.main(verbosity=2)
