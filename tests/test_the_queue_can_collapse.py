# -*- coding: utf-8 -*-
"""الطابور بيتطبق لشريط، والفشل بيفتحه لوحده."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from test_qt import WorkspaceFixture  # noqa: E402

try:
    from PySide6 import QtWidgets  # noqa: F401
    HAVE_QT = True
except Exception:  # pragma: no cover
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheQueueCanCollapse(WorkspaceFixture, unittest.TestCase):
    def test_the_strip_still_says_what_is_happening(self):
        _engine, window = self.make(lang="en")
        folder, (a, b) = self.files("a.mp4", "b.mp4")
        window.add_paths([a, b])
        window.batch.set_state(0, "failed", error="bad audio track")
        # الفشل الحقيقي بيحط الحالة والـphase مع بعض؛ سطر الأعداد بيقرا
        # الـphase، فالتست بتحط الاتنين زي ما بيحصل في التشغيل.
        window.batch.files[0].phase = "failed"
        self.app.processEvents()
        queue = window.workspace.queue
        queue.set_collapsed(True)
        self.app.processEvents()
        self.assertFalse(queue.area.isVisible(), "the list is still open")
        self.assertTrue(queue.summary_states.isVisible(),
                        "the collapsed strip shows no counts")
        self.assertIn("1", queue.summary_states.text(),
                      "the strip does not name the failed file: %r"
                      % queue.summary_states.text())

    def test_the_strip_is_one_height_in_both_languages(self):
        """الشريط بار في التخطيط، فطوله واحد في اللغتين عند كل مقاس.

        المقاس قبل التوحيد: 72 إنجليزي و76 عربي عند 100%، و92 مقابل 102 عند
        140%. يعني كل اللي تحت الطابور بيتزحزح 10 بكسل لما الشخص بيغيّر
        اللغة - نفس عيب شريط الحرق، ونفس الحل: الاتنين بياخدوا المقاس الأكبر.
        """
        heights = {}
        for lang in ("en", "ar"):
            for pct in (100, 140):
                _engine, window = self.make(lang=lang)
                self.theme.apply(self.app, True, pct)
                window.set_font_scale(pct)
                folder, (a,) = self.files("a.mp4")
                window.add_paths([a])
                window.batch.set_state(0, "failed", error="bad audio track")
                window.batch.files[0].phase = "failed"
                queue = window.workspace.queue
                queue.set_collapsed(True)
                for _ in range(4):
                    self.app.processEvents()
                heights[(lang, pct)] = queue.summary.height()
        for pct in (100, 140):
            self.assertEqual(
                heights[("en", pct)], heights[("ar", pct)],
                "at %d%% the strip is %d px in English and %d in Arabic: a bar "
                "that changes height with the language moves everything below it"
                % (pct, heights[("en", pct)], heights[("ar", pct)]))
        self.assertGreater(
            heights[("en", 140)], heights[("en", 100)],
            "the strip is %d px at 140%% and %d at 100%%: the scale does not "
            "reach it" % (heights[("en", 140)], heights[("en", 100)]))

    def test_a_failure_opens_the_panel_by_itself(self):
        _engine, window = self.make(lang="en")
        folder, (a,) = self.files("a.mp4")
        window.add_paths([a])
        queue = window.workspace.queue
        queue.set_collapsed(True)
        self.app.processEvents()
        self.assertTrue(queue.collapsed())
        window.batch.set_state(0, "failed", error="bad audio track")
        self.app.processEvents()
        self.assertFalse(queue.collapsed(),
                         "a file failed and the queue stayed collapsed")

    def test_collapsing_during_a_run_keeps_the_run_and_the_progress(self):
        _engine, window = self.make(lang="en")
        folder, (a,) = self.files("a.mp4")
        window.add_paths([a])
        window.batch.set_state(0, "running")
        self.app.processEvents()
        queue = window.workspace.queue
        queue.set_collapsed(True)
        self.app.processEvents()
        self.assertEqual("running", window.batch.files[0].state,
                         "collapsing changed the state of the run")
        self.assertTrue(queue.summary_line.isVisible(),
                        "the strip does not show the run's progress")

    def test_reopening_keeps_the_selection(self):
        _engine, window = self.make(lang="en")
        folder, (a, b) = self.files("a.mp4", "b.mp4")
        window.add_paths([a, b])
        window.batch.set_state(0, "failed", error="bad audio track")
        window.batch.set_state(1, "done")
        self.app.processEvents()
        queue = window.workspace.queue
        queue.select(1)
        self.app.processEvents()
        queue.set_collapsed(True)
        self.app.processEvents()
        queue.set_collapsed(False)
        self.app.processEvents()
        self.assertEqual(1, queue._selected, "reopening lost the selected row")
    def test_the_failure_opens_on_the_failed_row(self):
        """الفتح بيوصل للصف الفاشل، مش لأول القايمة.

        أربعتاشر ملف: لو الفشل في آخر واحد والفتح ساب القايمة على أولها، الصف
        اللي الفشل عشانه لسه بره الشاشة. التمرير بيحصل بعد ما التخطيط يخلص،
        فالتست بيستنى بدل ما يفترض إن أول نداء كفاية.
        """
        import time
        _engine, window = self.make(lang="en")
        folder, paths = self.files(*["f%d.mp4" % i for i in range(14)])
        window.add_paths(list(paths))
        queue = window.workspace.queue
        window.batch.files[-1].phase = "failed"
        window.batch.set_state(len(paths) - 1, "failed", error="bad audio track")
        queue.set_collapsed(True)
        self.app.processEvents()
        window.batch.files[-1].phase = "failed"
        window.batch.set_state(len(paths) - 1, "failed", error="still bad")
        deadline = time.time() + 1.0
        while time.time() < deadline:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertFalse(queue.collapsed(), "the panel did not open")
        from PySide6 import QtCore
        failed = [row for row in queue.rows if row.entry.state == "failed"]
        self.assertTrue(failed, "no failed row in the list")
        viewport = queue.area.viewport()
        top = failed[-1].mapTo(viewport, QtCore.QPoint(0, 0)).y()
        bottom = top + failed[-1].height()
        self.assertTrue(
            top >= 0 and bottom <= viewport.height(),
            "the panel opened and the failed row is not on screen: it sits at %d..%d "
            "in a viewport %d tall, so the person still has to find it"
            % (top, bottom, viewport.height()))
