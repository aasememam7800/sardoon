# -*- coding: utf-8 -*-
"""A stage that did not run says why.

The reviewer's first follow-up on the timing-stage branch: a planned stage that
legitimately does not run still ended as "skipped" with nothing beside it.
`Pipeline.finish_all()` turned every remaining coming stage into skipped with an
empty result, and only translation and failure attached a reason.

The case that shows it: a transcript that stops early in burn mode. The plan
holds BURN, the worker skips the whole chain when the transcript is suspect, and
the stage ended skipped with nothing beside it while the row's state said "check
the tail". A person sees a stage that did not run and is told nothing about why.

The reason now has one owner, `stages.skip_reason`, and `finish_all` carries it
onto every stage it turns into skipped.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

from subflow_qt import stages  # noqa: E402
from subflow_qt.strings import tr  # noqa: E402

PLAN = (stages.AUDIO, stages.TRANSCRIBE, stages.TRANSLATE, stages.BURN)


class ASkippedStageCarriesItsReason(unittest.TestCase):

    def test_every_stage_the_run_never_started_says_why(self):
        pipeline = stages.Pipeline(PLAN)
        pipeline.start(stages.AUDIO)
        pipeline.finish(stages.AUDIO, stages.DONE, "done")
        pipeline.start(stages.TRANSCRIBE)
        pipeline.finish(stages.TRANSCRIBE, stages.DONE, "2 cues")
        pipeline.finish_all(reason="the transcript stops early")
        for stage_id in (stages.TRANSLATE, stages.BURN):
            stage = pipeline.get(stage_id)
            self.assertEqual(stage.state, stages.SKIPPED)
            self.assertEqual(stage.result, "the transcript stops early",
                             "%s was skipped and said nothing" % stage_id)

    def test_a_stage_that_already_said_something_keeps_its_own_words(self):
        pipeline = stages.Pipeline(PLAN)
        pipeline.skip(stages.TRANSLATE, "already in English")
        pipeline.finish_all(reason="the transcript stops early")
        self.assertEqual(pipeline.get(stages.TRANSLATE).result, "already in English")

    def test_no_reason_leaves_the_rows_as_they_were(self):
        # من غير سبب معروف، السطر بيفضل فاضي زي الأول - مش بنخترع كلام
        pipeline = stages.Pipeline(PLAN)
        pipeline.finish_all()
        self.assertEqual(pipeline.get(stages.BURN).result, "")


class TheReasonComesFromTheCompletenessVerdict(unittest.TestCase):

    def test_a_transcript_that_stops_early_is_a_reason(self):
        reason = stages.skip_reason({"verdict": "suspect"}, ran_auto=False)
        self.assertEqual(reason, tr("stage_result_stopped_early"))
        self.assertTrue(reason.strip(), "the sentence is not empty in either language")

    def test_a_truncated_or_unknown_transcript_is_the_same_reason(self):
        for verdict in ("truncated", "unknown"):
            self.assertEqual(stages.skip_reason({"verdict": verdict}, ran_auto=False),
                             tr("stage_result_stopped_early"), verdict)

    def test_a_run_that_did_its_stages_has_no_skip_reason(self):
        self.assertEqual(stages.skip_reason({"verdict": "suspect"}, ran_auto=True), "",
                         "the stages ran, so nothing is being skipped for that reason")

    def test_a_complete_transcript_is_no_reason(self):
        self.assertEqual(stages.skip_reason({"verdict": "complete"}, ran_auto=False), "")

    def test_no_verdict_at_all_is_no_reason(self):
        self.assertEqual(stages.skip_reason({}, ran_auto=False), "")
        self.assertEqual(stages.skip_reason(None, ran_auto=False), "")


class TheRowIsFinishedWithThatReason(unittest.TestCase):
    """`finish_with_reasons` هي اللي الواجهة بتناديها، مش `finish_all` مباشرة."""

    def plan(self):
        pipeline = stages.Pipeline(PLAN)
        pipeline.start(stages.AUDIO)
        pipeline.finish(stages.AUDIO, stages.DONE, "done")
        pipeline.start(stages.TRANSCRIBE)
        pipeline.finish(stages.TRANSCRIBE, stages.DONE, "2 cues")
        return pipeline

    def test_a_suspect_transcript_with_no_chain_leaves_the_reason_on_the_row(self):
        pipeline = self.plan()
        stages.finish_with_reasons(pipeline, {"completeness": {"verdict": "suspect"},
                                              "auto": {}})
        self.assertEqual(pipeline.get(stages.BURN).state, stages.SKIPPED)
        self.assertEqual(pipeline.get(stages.BURN).result, tr("stage_result_stopped_early"))

    def test_a_run_that_ran_its_chain_skips_without_that_reason(self):
        pipeline = self.plan()
        stages.finish_with_reasons(pipeline, {"completeness": {"verdict": "suspect"},
                                              "auto": {"burned": "x.mp4"}})
        self.assertEqual(pipeline.get(stages.BURN).result, "")

    def test_no_info_at_all_still_finishes_the_rows(self):
        pipeline = self.plan()
        stages.finish_with_reasons(pipeline, None)
        self.assertTrue(pipeline.finished)
        self.assertEqual(pipeline.get(stages.BURN).state, stages.SKIPPED)


if __name__ == "__main__":
    unittest.main()
