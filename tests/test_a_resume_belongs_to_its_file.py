# -*- coding: utf-8 -*-
"""الشغل المحفوظ للاستكمال بتاع الملف اللي عمله، مش بتاع اللي جه بعده.

العيب: مكان واحد في جذر WORK_DIR. `take_saved_work` كان بينقل اللي فيه لفولدر
التشغيل الجديد من غير ما يسأل بتاع مين، فملف في الدفعة كان بياخد صوت وكاش
الملف اللي قبله؛ و`keep_work_for_retry` كان بيرجّع خلطة المحاولة الفاشلة لنفس
المكان. الاختبارات دي بتشغّل ملفين في دفعة واحدة وتطلب من كل واحد يكمّل من
شغله هو.
"""
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402


def write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


class AResumeBelongsToItsFileTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="resume-slot-")
        self.previous = video_clean.WORK_DIR
        video_clean.WORK_DIR = os.path.join(self.folder, "work")
        os.makedirs(video_clean.WORK_DIR, exist_ok=True)
        self.addCleanup(setattr, video_clean, "WORK_DIR", self.previous)
        self.first = os.path.join(self.folder, "first.mp4")
        self.second = os.path.join(self.folder, "second.mp4")
        write(self.first, "first")
        write(self.second, "second")
        self.settings = {"lang": "ar", "model": "small"}

    def run_folder(self, name):
        path = os.path.join(self.folder, name)
        os.makedirs(path, exist_ok=True)
        return path

    def test_one_file_never_gets_another_files_saved_work(self):
        left = self.run_folder("run-a")
        write(os.path.join(left, "audio.wav"), "first audio")
        video_clean.keep_work_for_retry(left, self.first, self.settings)

        other = self.run_folder("run-b")
        moved = video_clean.take_saved_work(other, self.second, self.settings)
        self.assertEqual([], moved,
                         "the second file was handed the first file's saved work")
        self.assertFalse(os.path.exists(os.path.join(other, "audio.wav")))

        again = self.run_folder("run-a2")
        moved = video_clean.take_saved_work(again, self.first, self.settings)
        self.assertIn("audio.wav", moved, "the file lost its own saved work")
        with open(os.path.join(again, "audio.wav"), encoding="utf-8") as handle:
            self.assertEqual("first audio", handle.read())

    def test_a_failed_run_writes_back_only_its_own_slot(self):
        first_run = self.run_folder("run-a")
        write(os.path.join(first_run, "audio.wav"), "first audio")
        video_clean.keep_work_for_retry(first_run, self.first, self.settings)

        second_run = self.run_folder("run-b")
        write(os.path.join(second_run, "cache.json"), "second cache")
        video_clean.keep_work_for_retry(second_run, self.second, self.settings)

        first_slot = video_clean.saved_work_slot(self.first, self.settings)
        second_slot = video_clean.saved_work_slot(self.second, self.settings)
        self.assertNotEqual(first_slot, second_slot)
        self.assertTrue(os.path.exists(os.path.join(first_slot, "audio.wav")))
        self.assertFalse(os.path.exists(os.path.join(first_slot, "cache.json")),
                         "the second file's failure wrote into the first file's slot")
        self.assertTrue(os.path.exists(os.path.join(second_slot, "cache.json")))
        self.assertFalse(os.path.exists(os.path.join(second_slot, "audio.wav")))

    def test_different_settings_are_a_different_slot(self):
        run = self.run_folder("run-a")
        write(os.path.join(run, "audio.wav"), "first audio")
        video_clean.keep_work_for_retry(run, self.first, self.settings)

        changed = dict(self.settings, model="large")
        other = self.run_folder("run-a-changed")
        moved = video_clean.take_saved_work(other, self.first, changed)
        self.assertEqual([], moved,
                         "work extracted with other settings was handed over as a resume")

    def age(self, path, seconds):
        when = time.time() - seconds
        os.utime(path, (when, when))

    def test_a_slot_nobody_came_back_for_is_swept(self):
        """المسح لسه بيلاقي الشغل المحفوظ بعد ما بقى فولدر لكل ملف، مش ملفات في الجذر."""
        slot = video_clean.saved_work_slot(self.first, self.settings)
        write(os.path.join(slot, "audio.wav"), "first audio")
        self.age(slot, video_clean.STALE_RUN_SECONDS + 60)
        video_clean.sweep_stale_runs()
        self.assertFalse(os.path.exists(slot),
                         "saved work nobody came back for stayed on the disk for good")

    def test_a_fresh_slot_is_left_for_the_next_attempt(self):
        slot = video_clean.saved_work_slot(self.first, self.settings)
        write(os.path.join(slot, "audio.wav"), "first audio")
        video_clean.sweep_stale_runs()
        self.assertTrue(os.path.exists(os.path.join(slot, "audio.wav")),
                        "the next attempt was not allowed to continue from its own work")

    def test_the_slots_live_under_the_work_folder(self):
        slot = video_clean.saved_work_slot(self.first, self.settings)
        self.assertTrue(slot.startswith(video_clean.WORK_DIR + os.sep), slot)
        self.assertIn(video_clean.SAVED_DIR_NAME, slot)


if __name__ == "__main__":
    unittest.main()
