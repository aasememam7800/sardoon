# -*- coding: utf-8 -*-
"""ملف واحد بيخرج من الطابور، وزرار الإيقاف موجود طول ما الطابور مش فاضي.

كان فيه طريقتين بس: وقفة للدفعة كلها، وتفريغ للطابور كله. الملف الغلط في
وسط عشرين ملف كان بيتشال بالطريقتين دول، ومعاهم شغل صح.
"""
import os
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import i18n  # noqa: E402
from test_qt import WorkspaceFixture, make_video, wait_until  # noqa: E402


class OneFileLeavesTheQueue(WorkspaceFixture, unittest.TestCase):
    def queue_of_three(self, behavior=None):
        engine, window = self.make(behavior=behavior or {}, lang="en")
        folder, paths = self.files("a.mp4", "b.mp4", "c.mp4")
        window.add_paths(paths)
        window.resize(window.workspace.both_open_need(), 760)
        self.app.processEvents()
        return engine, window, paths

    def on_screen(self, window):
        """الصفوف اللي على الشاشة، بالأسماء اللي بتتعرض."""
        return [os.path.basename(row.entry.path) for row in window.workspace.queue.rows]

    def test_a_waiting_file_can_be_taken_out_of_the_queue(self):
        _engine, window, paths = self.queue_of_three()
        rows = window.workspace.queue.rows
        self.assertEqual(3, len(rows))
        target = os.path.basename(paths[1])
        rows[1].cancel_btn.click()
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertNotIn(target, left,
                         "the file the person took out is still in the queue: %r" % (left,))
        self.assertEqual(2, len(left), "taking one file out took more than one: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the list lost a file the screen still shows: %r on screen, %r in the queue"
                         % (self.on_screen(window), left))

    def test_the_running_file_is_stopped_and_taken_out(self):
        _engine, window, paths = self.queue_of_three({"a.mp4": "slow"})
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: window.batch.files[0].state == "running",
                                   timeout=15))
        rows = window.workspace.queue.rows
        target = os.path.basename(paths[0])
        rows[0].cancel_btn.click()
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertNotIn(target, left,
                         "the running file was not taken out: %r" % (left,))
        self.assertEqual(2, len(left),
                         "taking the running file out lost the ones behind it: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the list and the screen disagree after the stop: %r on screen, %r in the queue"
                         % (self.on_screen(window), left))

    def test_the_running_row_stays_until_the_run_has_stopped(self):
        """الصف الشغال ما بيتحركش من مكانه والوقفة لسه بتمشي.

        لو اتشال وهو بيتنفّذ، اللي تحته بيتزحزح تحت إيد اللي بيدوس، والضغطة
        الجاية تبقى على ملف تاني.
        """
        _engine, window, paths = self.queue_of_three({"a.mp4": "slow"})
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: window.batch.files[0].state == "running",
                                   timeout=15))
        window.workspace.queue.rows[0].cancel_btn.click()
        names = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["a.mp4", "b.mp4", "c.mp4"], names,
                         "the row moved out from under the press while the stop was still "
                         "running: %r" % (names,))
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["b.mp4", "c.mp4"], left,
                         "the file did not leave once the run had stopped: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the row stayed on the screen after it left the queue: %r" % (self.on_screen(window),))

    def test_a_second_press_on_the_same_row_takes_nothing_else(self):
        _engine, window, paths = self.queue_of_three({"a.mp4": "slow"})
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: window.batch.files[0].state == "running",
                                   timeout=15))
        window.workspace.queue.rows[0].cancel_btn.click()
        # الضغطة التانية قبل ما الشغل يخلص: الصف اللي اتضغط لسه مكانه، فدي
        # نفس الصف مش صف تاني زحف تحته.
        self.assertEqual("a.mp4", os.path.basename(window.batch.files[0].path),
                         "the row under the second press is not the one that was pressed")
        window.workspace.queue.rows[0].cancel_btn.click()
        # الضغطة التانية مش بتعمل حاجة خالص: الصف زي ما هو لحد ما الشغل يخلص،
        # مش بيتشال على طول وبعدين الشغل يمشي على اللي بعده.
        names = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["a.mp4", "b.mp4", "c.mp4"], names,
                         "the second press moved the queue while the stop was still running: "
                         "%r" % (names,))
        self.assertEqual(names, self.on_screen(window),
                         "the screen moved while the stop was still running: %r"
                         % (self.on_screen(window),))
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["b.mp4", "c.mp4"], left,
                         "two presses on one row took more than the one file: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the screen and the list disagree after two presses: %r"
                         % (self.on_screen(window),))

    def test_the_pressed_row_is_the_one_that_leaves(self):
        """الصف اللي اتداس عليه هو اللي بيخرج، مش اللي وقع على رقمه.

        الملفات كلها شغالة في دفعة بتبدأ، فاللي بيتشال لازم يتعرف بنفسه: لو
        اتعرف برقمه، الضغط على التالت وهو شغال كان بيشيل الأول.
        """
        _engine, window, paths = self.queue_of_three({"a.mp4": "slow"})
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: window.batch.files[0].state == "running",
                                   timeout=15))
        window.workspace.queue.rows[2].cancel_btn.click()
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["a.mp4", "b.mp4"], left,
                         "the wrong file left the queue: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the screen lost a different row from the queue: %r" % (self.on_screen(window),))

    def test_a_press_inside_the_double_click_window_is_not_a_second_removal(self):
        """الضغطة اللي بتيجي بعد السحب على طول مش ضغطة على الملف اللي زحف مكانه.

        والضغطة اللي بعد النافذة دي سحب عادي: الجدار مش بياكل الضغط.
        """
        _engine, window, paths = self.queue_of_three({"a.mp4": "slow"})
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: window.batch.files[0].state == "running",
                                   timeout=15))
        window.workspace.queue.rows[0].cancel_btn.click()
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))
        self.app.processEvents()
        self.assertEqual(["b.mp4", "c.mp4"],
                         [os.path.basename(entry.path) for entry in window.batch.files])
        window.workspace.queue.rows[0].cancel_btn.click()
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["b.mp4", "c.mp4"], left,
                         "a press right after the removal took the file that moved up: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the screen lost a row the press should not have taken: %r"
                         % (self.on_screen(window),))
        # وبعد النافذة، نفس الضغطة بتشيل الملف اللي تحتها
        interval = QtWidgets.QApplication.doubleClickInterval() / 1000.0
        end = time.time() + interval + 0.2
        while time.time() < end:
            self.app.processEvents()
            time.sleep(0.01)
        window.workspace.queue.rows[0].cancel_btn.click()
        self.app.processEvents()
        left = [os.path.basename(entry.path) for entry in window.batch.files]
        self.assertEqual(["c.mp4"], left,
                         "a deliberate press after the window was swallowed: %r" % (left,))
        self.assertEqual(left, self.on_screen(window),
                         "the deliberate press left the screen and the list disagreeing: %r"
                         % (self.on_screen(window),))

    def test_the_stop_is_there_while_the_queue_is_not_idle(self):
        _engine, window, paths = self.queue_of_three({"a.mp4": "slow"})
        bar = window.workspace.export_bar
        self.assertFalse(bar.stop_btn.isVisible(),
                         "the stop was showing with nothing running")
        self.assertTrue(window.start_batch())
        self.assertTrue(wait_until(self.app, lambda: bar.stop_btn.isVisible(), timeout=15),
                        "there is nothing to press while the run is waiting or working")
        self.assertTrue(wait_until(self.app, lambda: not window.is_busy(), timeout=20))


if __name__ == "__main__":
    unittest.main()
