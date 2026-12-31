# -*- coding: utf-8 -*-
"""The timing sync runs in the automatic path, and the burn reads its output.

The owner's decision on the 25th: the sync runs before the burn in the automatic
path instead of being shown and skipped. Four things follow from it, and this
file holds them:

- the burn reads the synced file, not the transcript it came from;
- the original subtitle is never overwritten - the synced file is written beside
  it, because overwriting something a person may have edited is the loudest way
  to break "anything the app does by itself it says out loud";
- the row says it happened;
- the switch is a normal setting, on by default.

The test that matters is the first one: it goes red if the burn reads the
unsynced file while the synced one exists, which is a failure a person would
never notice - the video would come out with the timing they asked to have fixed.
"""
import io
import os
import sys
import threading
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import engine  # noqa: E402
import video_clean as vc  # noqa: E402
from subflow_qt import stages  # noqa: E402
from subflow_qt.strings import tr  # noqa: E402

SRT = """1
00:00:01,000 --> 00:00:02,000
first line

2
00:00:03,000 --> 00:00:04,000
second line
"""


class TheBurnReadsTheSyncedFile(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.srt = os.path.join(self.folder, "clip.srt")
        with io.open(self.srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)
        self.video = os.path.join(self.folder, "clip.mp4")
        with io.open(self.video, "wb") as handle:
            handle.write(b"video")
        self.burned_from = []
        self.settings = {"sync_after": True, "auto_burn": True, "auto_flow": True}

        def fake_sync(srt, video, on_status=None, cancel=None):
            target = str(srt) + ".synced.srt"
            with io.open(target, "w", encoding="utf-8") as handle:
                handle.write(SRT.replace("00:00:01,000", "00:00:01,400"))
            return target

        def fake_burn(video, srt, job, on_status, style, top=False, on_progress=None):
            self.burned_from.append(srt)
            return os.path.join(self.folder, "clip_subtitled.mp4")

        patcher = mock.patch.multiple(
            engine, has_video_stream=lambda path: True,
            sync_with_video=fake_sync, burn=fake_burn,
            auto_style=lambda settings, srt: "", log=lambda text: None,
            log_exception=lambda text: None)
        patcher.start()
        patcher.start() if False else None
        self.addCleanup(patcher.stop)
        # القرار المشترك بيسأل video_clean عن الأداة، فالتست بيقولها إنها موجودة
        import video_clean
        self.vc = video_clean
        tool = mock.patch.object(video_clean, "ffsubsync_available", lambda: True)
        tool.start()
        self.addCleanup(tool.stop)
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))

    def run_it(self, settings=None):
        return engine.auto_after(self.video, self.srt, settings or self.settings,
                                 lambda text: None)

    def test_the_burn_reads_the_synced_file(self):
        out = self.run_it()
        self.assertEqual(self.burned_from, [self.srt + ".synced.srt"],
                         "the burn read the unsynced transcript while a synced one existed")
        self.assertEqual(out["synced"], self.srt + ".synced.srt")

    def test_the_original_subtitle_is_not_overwritten(self):
        # الترتيب بيعيد كتابة الملف بنفسه (سلوك قديم، مش من المزامنة)، فالسؤال
        # هنا هو التوقيت: الأصل لسه بوقته، والمزامن هو اللي اتحرك.
        self.run_it()
        with io.open(self.srt, encoding="utf-8") as handle:
            original = handle.read()
        with io.open(self.srt + ".synced.srt", encoding="utf-8") as handle:
            synced = handle.read()
        self.assertIn("00:00:01,000", original, "the original keeps its own timing")
        self.assertNotIn("00:00:01,400", original, "the sync did not write over it")
        self.assertIn("00:00:01,400", synced, "the synced file carries the adjustment")

    def test_the_switch_off_burns_the_transcript_itself(self):
        out = self.run_it({"sync_after": False, "auto_burn": True, "auto_flow": True})
        self.assertEqual(self.burned_from, [self.srt])
        self.assertEqual(out["synced"], "")

    def test_no_ffsubsync_still_burns_and_says_why(self):
        with mock.patch.object(self.vc, "ffsubsync_available", lambda: False):
            out = self.run_it()
        self.assertEqual(self.burned_from, [self.srt],
                         "a missing tool does not cost the burn")
        self.assertIn("sync", out["notes"])
        self.assertEqual(out["sync_reason"], "ffsubsync is not installed")
        self.assertEqual(out["errors"], [],
                         "a tool that is not installed is not a step that failed")
        self.assertTrue(out["sync_missing"], "a missing tool is told apart from a failure")

    def test_a_failed_sync_still_burns_and_says_why(self):
        def broken(*args, **kwargs):
            raise RuntimeError("ffsubsync exited 1")

        with mock.patch.object(engine, "sync_with_video", broken):
            out = self.run_it()
        self.assertEqual(self.burned_from, [self.srt])
        self.assertIn("sync", out["notes"])
        self.assertIn("ffsubsync exited 1", out["sync_reason"])


class ThePlanHoldsTheStageNowThatItRuns(unittest.TestCase):

    def test_the_sync_stage_is_planned_when_the_switch_is_on(self):
        planned = stages.plan({"sync_after": True, "auto_burn": True}, "transcribe", True)
        self.assertIn(stages.SYNC, planned)
        self.assertLess(planned.index(stages.SYNC), planned.index(stages.BURN),
                        "the sync happens before the burn")

    def test_the_switch_off_takes_the_stage_out_of_the_plan(self):
        planned = stages.plan({"sync_after": False, "auto_burn": True}, "transcribe", True)
        self.assertNotIn(stages.SYNC, planned)

    def test_the_stage_has_its_title_and_its_sentence(self):
        self.assertEqual(stages.TITLES[stages.SYNC], "stage_sync")
        self.assertTrue(tr("stage_sync").strip())
        self.assertTrue(tr("stage_result_synced").strip())


class TheSyncedFileIsARealOutput(unittest.TestCase):

    def test_the_outputs_list_names_the_synced_file(self):
        import tempfile
        folder = tempfile.mkdtemp()
        srt = os.path.join(folder, "input.srt")
        with io.open(srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)
        with io.open(srt + ".synced.srt", "w", encoding="utf-8") as handle:
            handle.write(SRT)
        outputs = engine.outputs_for(os.path.join(folder, "input.mp4"), srt=srt)
        kinds = [item["kind"] for item in outputs]
        self.assertIn("synced", kinds, "the app made a file and hid it")
        path = [item["path"] for item in outputs if item["kind"] == "synced"][0]
        self.assertEqual(os.path.basename(path), "input.srt.synced.srt",
                         "the name is the one the code writes, not a tidier one")

    def test_no_synced_file_means_no_row_for_it(self):
        import tempfile
        folder = tempfile.mkdtemp()
        srt = os.path.join(folder, "input.srt")
        with io.open(srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)
        outputs = engine.outputs_for(os.path.join(folder, "input.mp4"), srt=srt)
        self.assertNotIn("synced", [item["kind"] for item in outputs])


class TheDecisionIsOneFunctionForBothBuilds(unittest.TestCase):
    """Tk وQt بيتنادوا نفس القرار، فما ينفعش يقولوا حاجتين."""

    def setUp(self):
        import video_clean
        self.vc = video_clean
        self.folder = tempfile.mkdtemp()
        self.srt = os.path.join(self.folder, "input.srt")
        with io.open(self.srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)
        self.video = os.path.join(self.folder, "input.mp4")
        with io.open(self.video, "wb") as handle:
            handle.write(b"video")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_a_successful_sync_returns_the_file_the_burn_should_read(self):
        target = self.srt + ".synced.srt"

        def run(video, srt, on_status=None):
            with io.open(target, "w", encoding="utf-8") as handle:
                handle.write(SRT)
            return target

        with mock.patch.object(self.vc, "ffsubsync_available", lambda: True):
            result = self.vc.sync_for_burn(self.srt, self.video, {}, run=run)
        self.assertEqual(result["srt"], target)
        self.assertEqual(result["synced"], target)
        self.assertEqual(result["reason"], "")
        self.assertFalse(result["missing"])

    def test_the_switch_off_returns_the_transcript_and_runs_nothing(self):
        called = []
        with mock.patch.object(self.vc, "ffsubsync_available", lambda: True):
            result = self.vc.sync_for_burn(self.srt, self.video, {"sync_after": False},
                                           run=lambda *a, **k: called.append(1))
        self.assertEqual(result["srt"], self.srt)
        self.assertEqual(called, [], "the sync ran while the switch was off")

    def test_a_missing_tool_is_told_apart_from_a_failure(self):
        with mock.patch.object(self.vc, "ffsubsync_available", lambda: False):
            result = self.vc.sync_for_burn(self.srt, self.video, {})
        self.assertTrue(result["missing"])
        self.assertEqual(result["srt"], self.srt)
        self.assertNotIn("pip install", result["reason"],
                         "the row does not carry an install command")

    def test_a_failure_keeps_the_reason_and_the_transcript(self):
        def run(video, srt, on_status=None):
            raise RuntimeError("ffsubsync exited 1")

        with mock.patch.object(self.vc, "ffsubsync_available", lambda: True):
            result = self.vc.sync_for_burn(self.srt, self.video, {}, run=run)
        self.assertEqual(result["srt"], self.srt)
        self.assertFalse(result["missing"])
        self.assertIn("ffsubsync exited 1", result["reason"])


class TheEngineAndThePlanAgreeOnTheBurn(unittest.TestCase):
    """المحرك والخطة بيقروا نفس الحكم: `runplan.burns`.

    قبل كده كان الحكم مكتوب مرتين والاتنين اختلفوا من غير أي تعديل: المحرك
    بيعتبر `auto_burn` شغال لما المفتاح مش موجود، والخطة كانت بتعتبره مقفول -
    يعني ملف بلا مفتاح كان بيتحرق والمستخدم بيشوف خطة من غيره.
    """

    setUp = TheBurnReadsTheSyncedFile.setUp
    run_it = TheBurnReadsTheSyncedFile.run_it

    def test_a_settings_dict_with_no_auto_burn_key_burns_nothing_and_the_plan_agrees(self):
        # الإعدادات اللي بتتسلّم ما بتحرقش حاجة حد ما طلبهاش، والحرق ما بيحصلش
        # من غير مفتاح شغال - والمحرك والخطة بيقروا نفس الحكم.
        settings = {"sync_after": True, "auto_flow": True}
        self.run_it(settings)
        self.assertEqual(self.burned_from, [],
                         "the engine burned a video nobody asked to burn")
        self.assertNotIn(stages.BURN, stages.plan(settings, "transcribe", True),
                         "the plan offers a burn the run will not do")

    def test_an_audio_file_is_not_burned_and_the_plan_says_so(self):
        with mock.patch.object(engine, "has_video_stream", lambda path: False):
            self.run_it({"sync_after": True, "auto_burn": True, "auto_flow": True})
        self.assertEqual(self.burned_from, [], "an audio file was burned")
        self.assertNotIn(stages.BURN, stages.plan({"auto_burn": True}, "transcribe", False),
                         "the plan offers a burn on a file the run does not burn")


class _NoWindowTk(object):
    """اللي after_transcribe بيقراه من التطبيق، من غير نافذة Tk."""

    def __init__(self, settings):
        self.settings = settings
        self.job = {"cancel": threading.Event()}
        self.root = None
        self.statuses = []
        self.busy = True
        self.cancelled = False
        self.burned_file = None
        self.burn_skipped_audio = False
        self.tail_skipped = False

    def ui(self, function):
        function()

    def set_status(self, text, color=None):
        self.statuses.append(str(text))

    def sync_translate_pair(self, language):
        pass

    def on_burned_file(self, path):
        self.burned_file = path

    def start_auto_burn(self):
        pass

    def stop_auto_burn(self):
        pass

    auto_style = staticmethod(lambda srt: "")


_NoWindowTk.after_transcribe = vc.App.after_transcribe
_NoWindowTk.current_family = vc.App.current_family


class TheTkChainRunsTheSameDecision(unittest.TestCase):
    """نداء المزامنة في Tk نفسه، مش الدالة لوحدها.

    النداء كان ماشي في الشجرة ومحدش بيشغّله: استبداله بقاموس ما بيعملش مزامنة
    ساب 100 تست أخضر. التست ده بيشغّل `after_transcribe` الحقيقي، والمزامنة
    الحقيقية (`sync_for_burn`)، وبيقول على الحرق إيه اللي وصله.
    """

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.srt = os.path.join(self.folder, "clip.srt")
        with io.open(self.srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)
        self.video = os.path.join(self.folder, "clip.mp4")
        with io.open(self.video, "wb") as handle:
            handle.write(b"video")
        self.burned_from = []
        burned = os.path.join(self.folder, "clip_subtitled.mp4")

        def fake_sync(video, srt, on_status=None):
            target = str(srt) + ".synced.srt"
            with io.open(target, "w", encoding="utf-8") as handle:
                handle.write(SRT.replace("00:00:01,000", "00:00:01,400"))
            return target

        def fake_burn(video, srt, job, on_status, style=None, top=False, on_progress=None):
            self.burned_from.append(srt)
            return burned

        patcher = mock.patch.multiple(
            vc, LAST_DETECTED="en", OUT_DIR=self.folder,
            log=lambda text: None, ui_call=lambda widget, function: function(),
            has_video_stream=lambda path: True, beep=lambda *args: None,
            ffsubsync_available=lambda: True, sync_subtitles=fake_sync,
            burn_subs=fake_burn)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder, ignore_errors=True))

    def app(self, **overrides):
        settings = {"auto_flow": True, "auto_burn": True, "sync_after": True,
                    "auto_translate_to": "off", "language": "en"}
        settings.update(overrides)
        return _NoWindowTk(settings)

    def test_tk_burns_the_synced_file(self):
        app = self.app()
        app.after_transcribe(self.video, self.srt)
        self.assertEqual(self.burned_from, [self.srt + ".synced.srt"],
                         "Tk burned the transcript while a synced file existed")

    def test_tk_does_not_sync_when_the_switch_is_off(self):
        app = self.app(sync_after=False)
        app.after_transcribe(self.video, self.srt)
        self.assertEqual(self.burned_from, [self.srt],
                         "Tk synced while the switch was off")
        self.assertFalse(os.path.exists(self.srt + ".synced.srt"),
                         "Tk wrote a synced file with the switch off")


if __name__ == "__main__":
    unittest.main()
