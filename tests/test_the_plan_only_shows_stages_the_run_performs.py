# -*- coding: utf-8 -*-
"""The plan shows only stages the automatic run performs, and nothing else.

F5: "Sync the timing" was added to the plan from `settings["sync_after"]` - and
nothing in the program writes that key. No page sets it, no default sets it, and
`rg` finds that one line and no other. So the switch the finding describes does
not exist on this tree, and the stage could not appear at all; what did exist was
a plan branch that would have shown a stage nothing performs. The sync itself is
reachable only from the editor's button, which is a different path and is not
touched here.

So the branch goes, and the rule that let it sit there goes with it: a stage
enters the plan only if it is in `stages.AUTOMATIC`, the stages the automatic
run actually performs. A maximal run must plan exactly `AUTOMATIC` - no more, no
less - so a stage cannot be added to the plan without being added there, and a
stage cannot sit in `AUTOMATIC` without being planned.

What this does not prove: that each stage in `AUTOMATIC` really happens in the
run. That is a question for the engine's own tests, which drive the steps; this
file holds the two-way agreement between the plan and the list.
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import runplan  # noqa: E402
from subflow_qt import stages  # noqa: E402

EVERYTHING = {"demucs": True, "denoise": True, "clean_video": True,
              "auto_burn": True, "sync_after": True}


class ThePlanOnlyHoldsStagesTheRunPerforms(unittest.TestCase):

    def test_a_maximal_run_plans_exactly_the_automatic_stages(self):
        planned = stages.plan(EVERYTHING, "transcribe_translate", has_video=True)
        self.assertEqual(list(planned), list(stages.AUTOMATIC),
                         "the plan and the list of performed stages are one answer")

    def test_no_plan_holds_a_stage_outside_the_list(self):
        for settings in ({}, EVERYTHING, {"sync_after": True}, {"auto_burn": True},
                         {"demucs": True, "denoise": True}):
            for mode in ("transcribe", "transcribe_translate", "translate"):
                for has_video in (True, False, None):
                    planned = stages.plan(settings, mode, has_video)
                    for stage_id in planned:
                        self.assertIn(stage_id, stages.AUTOMATIC,
                                      "a planned stage the run does not perform: %r" % (stage_id,))

    def test_the_plan_keeps_the_order_the_run_takes(self):
        planned = stages.plan(EVERYTHING, "transcribe_translate", has_video=True)
        self.assertEqual(planned, sorted(planned, key=stages.ORDER.index),
                         "the plan follows the engine's own order")


class TheListAndTheConditionsAreOneThing(unittest.TestCase):
    """المرحلة وشرطها بيتكتبوا مع بعض، فما ينفعش واحد منهم يبقى لوحده."""

    def test_every_performed_stage_has_its_condition_and_nothing_else_does(self):
        self.assertEqual(set(stages.WANTED), set(stages.AUTOMATIC),
                         "a stage with no condition, or a condition with no stage")

    def test_a_stage_with_no_condition_cannot_be_planned(self):
        with mock.patch.dict(stages.WANTED, clear=False):
            stages.WANTED.pop(stages.BURN)
            with self.assertRaises(KeyError):
                stages.plan(EVERYTHING, "transcribe_translate", has_video=True)

    def test_every_condition_is_callable_with_the_same_three_arguments(self):
        for stage_id, wanted in stages.WANTED.items():
            self.assertTrue(callable(wanted), stage_id)
            self.assertIn(wanted({}, True, "transcribe"), (True, False), stage_id)


THE_ORDER_THE_ENGINE_TAKES = ("audio", "separate", "denoise", "clean_video",
                              "transcribe", "translate", "sync", "burn")


class TheOrderIsWrittenDownHereNotDerivedFromTheModule(unittest.TestCase):
    """الترتيب مكتوب هنا كبيانات، مش مقروء من الموديول اللي بيتاخد عليه.

    ليه: التستات اللي فوق بتقارن الخطة بـ`stages.AUTOMATIC` وترتيبها
    بـ`stages.ORDER.index` - لو حد بدّل مرحلتين في الاتنين مع بعض، التوقّع
    بيتحرك مع التعديل والتست يفضل أخضر. ده اتقاس: تبديل DENOISE/SEPARATE في
    ORDER وAUTOMATIC ساب الملف كله أخضر، والفشل جه من ملف تاني مش من صاحب
    الخطة. التوقّع هنا ما بيتغيّرش لما الموديول يتغيّر.
    """

    def test_the_engine_order_is_the_one_written_here(self):
        self.assertEqual(list(stages.ORDER), list(THE_ORDER_THE_ENGINE_TAKES),
                         "the order the plan claims is not the engine's order")
        self.assertEqual(list(stages.AUTOMATIC), list(THE_ORDER_THE_ENGINE_TAKES),
                         "the performed stages are not in the engine's order")

    def test_a_maximal_run_plans_the_stages_in_that_order(self):
        planned = stages.plan(EVERYTHING, "transcribe_translate", has_video=True)
        self.assertEqual(list(planned), list(THE_ORDER_THE_ENGINE_TAKES),
                         "a run with every switch on does not plan this order")


class ThePlanAndTheRuleAgreeOnTheBurn(unittest.TestCase):
    """شرط الحرق واحد: `runplan.burns`. الخطة بتقراه، والمحرك بيقراه.

    كان مكتوب مرتين، والاتنين اختلفوا من غير أي تعديل: المحرك بيعتبر
    `auto_burn` شغال لما المفتاح مش موجود، والخطة كانت بتعتبره مقفول.
    """

    def test_the_plan_holds_a_burn_exactly_when_the_rule_says_it_happens(self):
        for settings in ({}, {"auto_burn": True}, {"auto_burn": False},
                         {"auto_burn": None}):
            for has_video in (True, False, None):
                planned = stages.plan(settings, "transcribe_translate", has_video)
                # None معناها «ما اتقاسش»: الاتنين بيعتبروها «ممكن يكون فيه
                # فيديو»، عشان المرحلة تتعرض لو حصلت.
                measured = True if has_video is None else has_video
                self.assertEqual(
                    stages.BURN in planned, runplan.burns(settings, measured),
                    "the plan and the rule disagree on the burn: %r has_video=%r"
                    % (settings, has_video))

    def test_the_plan_does_not_advertise_a_burn_on_a_file_with_no_video(self):
        planned = stages.plan({"auto_burn": True}, "transcribe_translate", has_video=False)
        self.assertNotIn(stages.BURN, planned,
                         "the plan offers a burn on a file the run will not burn")


if __name__ == "__main__":
    unittest.main()
