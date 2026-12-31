# -*- coding: utf-8 -*-
"""الأرقام اللي التشغيل بيقيسها بتوصل للشاشة: نسبة، وسرعة، ووقت فاضل.

الحرق كان بيدخل ffmpeg من غير `-progress`، فملف 38 ثانية قعد 7:33 على
«مرحلة 4 من 4» والشريط واقف على صفر. والوقت الفاضل اللي التفريغ بيقيسه كان
بيتبعت جملة مصياغة، والشاشة بتحوّله رقم بـfloat فبيرميها - يعني حتى المسار
اللي بيقيس ما وصلش ولا مرة.
"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
import video_clean  # noqa: E402
from subflow_qt import queue as queue_module  # noqa: E402
from subflow_qt import worker  # noqa: E402
from subflow_qt import bidi  # noqa: E402
from subflow_qt.state import RUNNING  # noqa: E402
from test_qt import WorkspaceFixture, make_srt, make_video, wait_until  # noqa: E402


class TheReaderReadsWhatFFmpegSays(unittest.TestCase):
    """سطر واحد من ffmpeg مش قراءة: النسبة والسرعة بيوصلوا في بلوك واحد."""

    def test_the_block_gives_a_share_a_speed_and_a_remaining_time(self):
        tracker = video_clean.FFmpegProgress(100.0)
        # ده اللي ffmpeg بيكتبه فعلًا، بنفس الترتيب
        for line in ("frame=12", "fps=0", "out_time_us=25000000", "out_time=00:00:25.000000",
                     "speed=2.5x", "progress=continue"):
            self.assertFalse(tracker.feed(line) and line != "progress=continue",
                             "a line before the block closed reported progress: %r" % (line,))
        self.assertTrue(tracker.feed("progress=continue"))
        self.assertAlmostEqual(0.25, tracker.share(), places=6)
        self.assertAlmostEqual(2.5, tracker.speed, places=6)
        self.assertAlmostEqual(30.0, tracker.remaining(), places=6)

    def test_a_cut_line_does_not_walk_the_bar_backwards(self):
        """سطر مقطوع بيبان رقم صغير سليم، فالشريط ما يرجعش لورا بسببه."""
        tracker = video_clean.FFmpegProgress(100.0)
        for line in ("out_time_us=50000000", "speed=2.0x", "progress=continue"):
            tracker.feed(line)
        self.assertAlmostEqual(0.5, tracker.share(), places=6)
        # الخط اتقطع في نص السطر: 2500 ميكروثانية، مش 50 ثانية
        tracker.feed("out_time_us=2500")
        self.assertTrue(tracker.feed("progress=continue"))
        self.assertAlmostEqual(0.5, tracker.share(), places=6,
                               msg="a cut line walked the bar backwards to %r"
                                   % (tracker.share(),))

    def test_a_speed_of_na_is_not_a_speed(self):
        tracker = video_clean.FFmpegProgress(100.0)
        tracker.feed("out_time_us=10000000")
        tracker.feed("speed=N/A")
        self.assertIsNone(tracker.speed)
        self.assertIsNone(tracker.remaining(),
                          "a remaining time was invented out of a speed ffmpeg did not give")


class TheBurnMeasuresItself(unittest.TestCase):
    """الحرق بيسأل ffmpeg عن تقدّمه بدل ما يسيب الشريط واقف سبع دقايق."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def burn(self, **kwargs):
        reports = []
        commands = []
        target = os.path.join(self.tmp, "out_subtitled.mp4")
        temp = os.path.join(self.tmp, "out_subtitled.part.mp4")

        def run_cmd(cmd, job=None, cwd=None, on_line=None, **rest):
            commands.append(list(cmd))
            if on_line is not None:
                for line in ("out_time_us=5000000", "speed=2.0x", "progress=continue"):
                    on_line(line)
            with open(temp, "w", encoding="utf-8") as handle:
                handle.write("x")
            return 0

        patches = [
            mock.patch.object(video_clean, "tool_path", lambda name: "/usr/bin/ffmpeg"),
            mock.patch.object(video_clean, "has_video_stream", lambda path: True),
            mock.patch.object(video_clean, "probe_video", lambda path: ("video", "00:00:10")),
            mock.patch.object(video_clean, "write_burnable_srt", lambda *a, **k: None),
            mock.patch.object(video_clean, "burnable_rows", lambda path: [[0, 1000, "line"]]),
            mock.patch.object(video_clean, "claim_output", lambda path: (target, temp)),
            mock.patch.object(video_clean, "audio_codecs", lambda path: {"aac"}),
            mock.patch.object(video_clean, "burn_stream_maps", lambda path: []),
            mock.patch.object(video_clean, "OUT_DIR", self.tmp),
            mock.patch.object(video_clean, "run_cmd", run_cmd),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        result = video_clean.burn_subs(
            "/tmp/video.mp4", "/tmp/subs.srt", {"cancel": __import__("threading").Event()},
            lambda text: None, on_progress=lambda *args: reports.append(args), **kwargs)
        return reports, commands, result

    def test_the_burn_asks_ffmpeg_for_its_progress(self):
        _reports, commands, _result = self.burn()
        self.assertTrue(commands, "the burn ran no command at all")
        self.assertIn("-progress", commands[0],
                      "the burn ran ffmpeg with no progress output, so nothing measured it: %r"
                      % (commands[0],))
        self.assertIn("pipe:1", commands[0])

    def test_the_burn_reports_the_percentage_the_time_left_and_the_speed(self):
        reports, _commands, _result = self.burn()
        self.assertTrue(reports, "the burn reported nothing while it ran")
        percent, eta, _note, busy, speed = reports[-1]
        self.assertEqual(50, percent, "the burn reported %r for five of ten seconds" % (percent,))
        self.assertFalse(busy)
        self.assertAlmostEqual(2.0, speed, places=6)
        self.assertAlmostEqual(2.5, eta, places=6)


class TheRowShowsThem(WorkspaceFixture, unittest.TestCase):
    """الصف اللي بيتحرك: الرقم والسرعة والوقت الفاضل على السطر اللي تحته."""

    def test_the_row_shows_the_percentage_the_speed_and_the_time_left(self):
        _engine, window = self.make(behavior={"a.mp4": "normal", "b.mp4": "normal"},
                                    lang="en")
        folder, paths = self.files("a.mp4", "b.mp4")
        window.add_paths(paths)
        window.resize(window.workspace.both_open_need(), 760)
        self.app.processEvents()
        entry = window.batch.files[0]
        entry.state = RUNNING
        window.batch.fileChanged.emit(0)
        window._on_progress(worker.Progress(45, 151.0, 1.2, "", False))
        end = time.time() + 2.0
        while time.time() < end and not window._progress_emit.isActive():
            self.app.processEvents()
            time.sleep(0.01)
        end = time.time() + 2.0
        while time.time() < end:
            self.app.processEvents()
            time.sleep(0.01)
        row = window.workspace.queue.rows[0]
        meta = row.meta.text()
        self.assertIn("45", meta,
                      "the row says nothing about how far the run has got: %r" % (meta,))
        self.assertIn("1.2", meta,
                      "the row says nothing about how fast it is going: %r" % (meta,))
        self.assertIn(bidi.duration(151.0), meta,
                      "the row says nothing about the time left: %r" % (meta,))
        self.assertAlmostEqual(151.0, entry.eta, places=3)
        self.assertAlmostEqual(1.2, entry.speed, places=3)


class ThePageShowsThem(unittest.TestCase):
    """شاشة الملف الواحد: الرقم على الشريط، والوقت والسرعة تحته."""

    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def page(self):
        """الصفحة اللي المستخدم شايفها، مبنية بمحرك مزيّف - مش شريط معمول هنا."""
        from subflow_qt import pages
        from test_qt import FakeEngine
        engine = FakeEngine({"a.mp4": "normal"}, tempfile.mkdtemp())
        page = pages.TranscribePage(engine, engine.load_settings())
        self.addCleanup(page.deleteLater)
        return page

    def test_the_page_shows_the_remaining_time_and_the_speed(self):
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("en")
        page = self.page()
        page._on_progress(worker.Progress(45, 151.0, 1.2, "", False))
        text = page.eta.text()
        self.assertIn(bidi.duration(151.0), text,
                      "the page does not say how much is left: %r" % (text,))
        self.assertIn("1.2", text, "the page does not say how fast it is going: %r" % (text,))
        self.assertTrue(page.bar.isTextVisible(),
                        "the bar moves with no number on it")

    def test_an_indeterminate_step_still_spins(self):
        page = self.page()
        page._on_progress(worker.Progress(0, None, None, "working", True))
        self.assertEqual(0, page.bar.maximum())
        self.assertIn("working", page.eta.text())


class TheTranslateOnlyPathShowsIt(WorkspaceFixture, unittest.TestCase):
    """«ترجمة فقط» بتبلّغ بعدد الملفات اللي خلصت، مش بوقت فاضل.

    المسار ده كان بيبلّغ على إشارة محدش واصلها، فالصف ما كانش بيتحرك. ولما
    اتوصل، الشكل اللي بيتحط في خانة الوقت هو اللي بيتقاس: عدد الملفات في
    خانة الثواني بيطلع «فاضل 0:00:40» وهو ما فيش وقت، ما فيش غير ملفين.
    """

    def test_the_translate_only_path_puts_a_count_in_the_percentage_and_no_time(self):
        from subflow_qt.state import MODE_TRANSLATE
        engine, window = self.make(behavior={"clip.srt": "slow"}, lang="en")
        folder = tempfile.mkdtemp()
        video = make_video(folder, "clip.mp4")
        make_srt(folder, "clip.srt", lines=3)
        window.add_paths([video])
        window.batch.mode = MODE_TRANSLATE
        self.assertTrue(window.start_batch())
        entry = window.batch.files[0]
        seen, moved = [], []
        end = time.time() + 20
        while time.time() < end and window.is_busy():
            self.app.processEvents()
            if entry.eta:
                seen.append(entry.eta)
            if entry.progress:
                moved.append(entry.progress)
            time.sleep(0.01)
        self.app.processEvents()
        self.assertTrue(moved, "the translate-only path's row never moved: its progress "
                               "signal reaches nothing")
        self.assertEqual([], [eta for eta in seen if float(eta or 0) > 0],
                         "a file count landed in the remaining-time slot: %r" % (seen,))
        self.assertAlmostEqual(0.0, float(entry.eta or 0.0), places=3)


class TheToolsPageShowsIt(unittest.TestCase):
    """صفحة الأدوات ليها شريطها هي، وكانت هي كمان من غير رقم."""

    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def test_the_tools_page_bar_shows_its_number(self):
        from subflow_qt import pages_tools
        from test_qt import FakeEngine
        engine = FakeEngine({}, tempfile.mkdtemp())
        page = pages_tools.BurnPage(engine, engine.load_settings())
        self.addCleanup(page.deleteLater)
        self.assertTrue(page.bar.isTextVisible(),
                        "the tools page bar moves with no number on it")


class TheManualBurnShowsThem(WorkspaceFixture, unittest.TestCase):
    """الحرق اليدوي بيمرّ على ctx.progress، والترتيب هناك هو اللي بيتقاس.

    المحرك بينادي (نسبة، وقت، ملاحظة، بيلف، سرعة)، وctx.progress بياخد
    (نسبة، وقت، ملاحظة، بيلف، سرعة). لو الترتيبين ما اتطابقوش، الوقت بيدخل
    مكان الملاحظة، والملاحظة بتقرأ كـ«بيلف»، فالصف بيقول صفر وملوش وقت.
    """

    def test_a_preview_puts_its_numbers_on_the_row(self):
        """المعاينة نداء تاني على نفس الوصلة، فبتتقاس لوحدها."""
        engine, window = self.make(lang="en")
        path = make_srt(None, "clip.srt", lines=3)
        window.add_paths([make_video(os.path.dirname(path), "clip.mp4")])
        window.show_file(0)
        window.lineset.load(path)
        self.app.processEvents()
        entry = window.batch.files[0]

        def reporting(video, srt, job, on_status, style, top=False, seconds=30,
                      on_progress=None):
            if on_progress is not None:
                on_progress(60, 12.0, "Preview", False, 3.0)
            return os.path.join(tempfile.mkdtemp(), "preview.mp4")

        real = engine.preview_burn
        engine.preview_burn = reporting
        self.addCleanup(setattr, engine, "preview_burn", real)
        window.burn_mp4(entry, preview=True)
        self.assertTrue(wait_until(self.app, lambda: not window.busy, timeout=20))
        self.app.processEvents()
        self.assertEqual(60, entry.progress,
                         "the preview's percentage did not reach the row: %r" % (entry.progress,))
        self.assertAlmostEqual(12.0, float(entry.eta or 0.0), places=3)
        self.assertAlmostEqual(3.0, float(entry.speed or 0.0), places=3)

    def test_a_manual_burn_puts_its_numbers_on_the_row(self):
        engine, window = self.make(lang="en")
        path = make_srt(None, "clip.srt", lines=3)
        window.add_paths([make_video(os.path.dirname(path), "clip.mp4")])
        window.show_file(0)
        window.lineset.load(path)
        self.app.processEvents()
        entry = window.batch.files[0]

        def reporting(video, srt, job, on_status, style, top=False, on_progress=None):
            # نفس الشكل اللي المحرك بيبعته بالحرف
            if on_progress is not None:
                on_progress(45, 151.0, "Burning", False, 1.2)
            return os.path.join(tempfile.mkdtemp(), "burned.mp4")

        real = engine.burn
        engine.burn = reporting
        self.addCleanup(setattr, engine, "burn", real)
        window.burn_mp4(entry)
        self.assertTrue(wait_until(self.app, lambda: not window.busy, timeout=20))
        self.app.processEvents()
        self.assertEqual(45, entry.progress,
                         "the manual burn's percentage did not reach the row: %r"
                         % (entry.progress,))
        self.assertAlmostEqual(151.0, float(entry.eta or 0.0), places=3,
                               msg="the time left landed somewhere else: %r" % (entry.eta,))
        self.assertAlmostEqual(1.2, float(entry.speed or 0.0), places=3)
        entry.state = RUNNING
        window.batch.fileChanged.emit(0)
        self.app.processEvents()
        meta = window.workspace.queue.rows[0].meta.text()
        self.assertIn("45", meta)
        self.assertIn("1.2", meta)
        self.assertIn(bidi.duration(151.0), meta)


if __name__ == "__main__":
    unittest.main()
