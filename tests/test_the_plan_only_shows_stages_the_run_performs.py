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

    def test_the_setting_that_asked_for_the_timing_stage_plans_nothing(self):
        self.assertNotIn("sync", stages.plan({"sync_after": True}, "transcribe_translate", True),
                         "there is no automatic sync, so there is no stage for it")

    def test_the_timing_stage_is_not_in_the_vocabulary_at_all(self):
        # المرحلة اتشالت من القاموس، مش مخفية: مفيش معرف ولا عنوان ولا رسالة
        self.assertFalse(hasattr(stages, "SYNC"))
        self.assertNotIn("sync", stages.ORDER)
        self.assertNotIn("sync", stages.TITLES)
        self.assertNotIn("sync", stages.MESSAGES)

    def test_the_sync_message_cannot_start_a_stage(self):
        # المحرك بيبعت الرسالة دي من زرار المحرر؛ لو وصلت لخط تلقائي، مش
        # هتلاقي مرحلة تعلّمها - والبديل كان مرحلة تفضل «جايّة» للأبد.
        self.assertEqual(stages.classify("Syncing the subtitles with the audio..."), "")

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


if __name__ == "__main__":
    unittest.main()
