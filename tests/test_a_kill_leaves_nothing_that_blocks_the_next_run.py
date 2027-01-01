# -*- coding: utf-8 -*-
"""What a killed process leaves is swept, and the sweep and the number agree.

F3: `claim_output` took the next free name whenever a `.part-` claim was there,
so a claim left by a killed run did not just sit on the disk - it pushed every
later run to `_2`, `_3`, a name the outputs list has never heard of. And the
sweep that removes old run folders walked `work/runs` only: the burn folder and
the work kept for resuming stayed in `work` for good if the person never came
back to that file.

F4: the work kept for resuming is meant to be picked up by the next attempt. If
that attempt never comes, an extracted audio for a two-hour video stays on the
disk with nothing on screen saying it is there. So the same walk that removes
it also measures it, and the setup panel prints the number.

F8: the clean copy and the audio copy are claimed, written to a temp and renamed
(the extra output has to leave nothing under the final name). A BaseException
inside the write - the app closing, a kill that unwinds - was not one of the
branches that removed that temp, so the claim survived until the next sweep.
"""
import io
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402

HOUR = 3600
DAY = 24 * HOUR


def age(path, seconds):
    """Set a path's mtime to `seconds` ago."""
    when = time.time() - seconds
    os.utime(path, (when, when))


class AStaleClaimDoesNotTakeTheName(unittest.TestCase):
    """F3: the claim is swept before it decides the name."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.wanted = os.path.join(self.folder, "clip_subtitled.mp4")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_a_claim_a_kill_left_does_not_push_the_output_to_a_second_name(self):
        stale = os.path.join(self.folder, ".part-clip_subtitled.mp4")
        with io.open(stale, "wb") as handle:
            handle.write(b"")
        age(stale, HOUR + 60)
        path, temp = video_clean.claim_output(self.wanted)
        self.assertEqual(path, self.wanted,
                         "a claim older than an hour is not a claim, so the name is free")
        self.assertEqual(temp, os.path.join(self.folder, ".part-clip_subtitled.mp4"))
        # الملف المؤقت اللي رجع هو حجزنا إحنا: نفس الاسم، بس عمره دلوقتي صفر
        self.assertLess(time.time() - os.path.getmtime(temp), 60,
                        "the temp under that name is this run's claim, not the old one")

    def test_a_claim_from_a_run_that_is_still_writing_is_left_alone(self):
        fresh = os.path.join(self.folder, ".part-clip_subtitled.mp4")
        with io.open(fresh, "wb") as handle:
            handle.write(b"")
        path, _temp = video_clean.claim_output(self.wanted)
        self.assertEqual(path, os.path.join(self.folder, "clip_subtitled_2.mp4"),
                         "a claim younger than an hour still belongs to a running write")
        self.assertTrue(os.path.exists(fresh), "and it is not deleted")

    def test_a_finished_output_still_takes_the_next_name(self):
        with io.open(self.wanted, "wb") as handle:
            handle.write(b"done")
        path, _temp = video_clean.claim_output(self.wanted)
        self.assertEqual(path, os.path.join(self.folder, "clip_subtitled_2.mp4"))


class TheSweepCoversWhatAKillLeavesInWork(unittest.TestCase):
    """F3 and F4: burn folders and kept work are swept with the old run folders."""

    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.patch = mock.patch.object(video_clean, "WORK_DIR", self.work)
        self.patch.start()
        os.makedirs(os.path.join(self.work, "runs"))

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.work, ignore_errors=True)

    def make(self, relative, seconds, text=b"x"):
        path = os.path.join(self.work, relative)
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        with io.open(path, "wb") as handle:
            handle.write(text)
        age(path, seconds)
        age(folder or self.work, seconds)
        return path

    def test_a_burn_folder_left_by_a_kill_is_swept(self):
        burn = self.make(os.path.join("burn-abc123", "subs.srt"), DAY + 60)
        video_clean.sweep_stale_runs()
        self.assertFalse(os.path.exists(os.path.dirname(burn)),
                         "the burn folder a killed run left is removed with the run folders")

    def test_the_work_kept_for_resuming_is_swept_when_it_is_old(self):
        kept = self.make("audio.wav", DAY + 60, b"0" * 4096)
        video_clean.sweep_stale_runs()
        self.assertFalse(os.path.exists(kept),
                         "an extracted audio nobody came back for does not stay for good")

    def test_work_kept_for_a_file_the_person_may_still_continue_is_left(self):
        kept = self.make("audio.wav", 60, b"0" * 4096)
        video_clean.sweep_stale_runs()
        self.assertTrue(os.path.exists(kept),
                        "the next attempt is still allowed to continue from it")

    def test_the_resume_marker_and_the_cache_are_covered_too(self):
        transcript = self.make("transcript.json", DAY + 60, b"{}")
        cache = self.make("cache.json", DAY + 60, b"{}")
        video_clean.sweep_stale_runs()
        self.assertFalse(os.path.exists(transcript))
        self.assertFalse(os.path.exists(cache))

    def test_the_saved_work_under_its_own_folder_is_swept_too(self):
        """الشغل المحفوظ للاستكمال بيسكن في `saved/<digest>`، مش في WORK_DIR.

        القايمة اللي بتقول «إيه المخلفات» بتقرا أسماء WORK_DIR بس، فالفولدر
        `saved/` نفسه مش بند فيها - واللي جوّاه بيتشال من المسار التالت في
        `run_leftovers`. الحالة دي بتثبت إن الاتنين متسقين: اللي بيتشال هو اللي
        بيتقال، والفولدر اللي مالوش صاحب قديم بيفضل.
        """
        digest = os.path.join(video_clean.SAVED_DIR_NAME, "0123456789abcdef")
        kept = self.make(os.path.join(digest, "audio.wav"), DAY + 60, b"0" * 4096)
        video_clean.sweep_stale_runs()
        self.assertFalse(os.path.exists(os.path.join(self.work, digest)),
                         "work kept for resuming under saved/ outlived the run that made it")

    def test_saved_work_under_its_folder_that_is_fresh_is_left(self):
        digest = os.path.join(video_clean.SAVED_DIR_NAME, "fedcba9876543210")
        kept = self.make(os.path.join(digest, "audio.wav"), 60, b"0" * 4096)
        video_clean.sweep_stale_runs()
        self.assertTrue(os.path.exists(kept),
                        "work a person may still resume from was swept on its first minute")

    def test_something_in_work_that_is_not_a_leftover_is_not_touched(self):
        other = self.make("notes.txt", DAY + 60)
        video_clean.sweep_stale_runs()
        self.assertTrue(os.path.exists(other), "the sweep removes its own leftovers only")


class TheNumberOnScreenIsTheWalkThatSweeps(unittest.TestCase):
    """F4: the setup panel's reserved MB is measured by the same walk."""

    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.patch = mock.patch.object(video_clean, "WORK_DIR", self.work)
        self.patch.start()
        os.makedirs(os.path.join(self.work, "runs"))

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.work, ignore_errors=True)

    def test_reserved_bytes_counts_the_kept_work_the_burn_folder_and_the_run_folders(self):
        self.assertEqual(video_clean.reserved_bytes(), 0)
        kept = os.path.join(self.work, "audio.wav")
        with io.open(kept, "wb") as handle:
            handle.write(b"0" * 1000)
        os.makedirs(os.path.join(self.work, "burn-xyz"))
        with io.open(os.path.join(self.work, "burn-xyz", "subs.srt"), "wb") as handle:
            handle.write(b"0" * 24)
        run = os.path.join(self.work, "runs", "run-abc")
        os.makedirs(run)
        with io.open(os.path.join(run, "audio.wav"), "wb") as handle:
            handle.write(b"0" * 200)
        self.assertEqual(video_clean.reserved_bytes(), 1000 + 24 + 200)

    def test_the_engine_hands_the_panel_the_same_number(self):
        import engine
        kept = os.path.join(self.work, "audio.wav")
        with io.open(kept, "wb") as handle:
            handle.write(b"0" * 512)
        self.assertEqual(engine.reserved_bytes(), 512)


class AClosingAppStillRemovesTheTemp(unittest.TestCase):
    """F8: every exception branch, including the ones that are not Exception."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.patch = mock.patch.object(video_clean, "OUT_DIR", self.folder)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_a_base_exception_during_the_audio_copy_leaves_no_temp(self):
        speech = os.path.join(self.folder, "speech.wav")
        with io.open(speech, "wb") as handle:
            handle.write(b"0" * 32)
        extras, fallbacks = [], []
        with mock.patch.object(video_clean.shutil, "copyfile",
                               side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                video_clean._copy_audio_output(speech, "clip", mock.Mock(), extras, fallbacks)
        leftovers = [name for name in os.listdir(self.folder) if name.startswith(".part-")]
        self.assertEqual(leftovers, [],
                         "the claim is removed on the way out, not left for the next sweep")
        self.assertEqual(extras, [])
        self.assertEqual(fallbacks, [],
                         "an interrupted run is not a step that failed")

    def test_an_exception_during_the_audio_copy_still_reaches_the_state(self):
        speech = os.path.join(self.folder, "speech.wav")
        with io.open(speech, "wb") as handle:
            handle.write(b"0" * 32)
        extras, fallbacks = [], []
        with mock.patch.object(video_clean.shutil, "copyfile",
                               side_effect=OSError("disk full")):
            video_clean._copy_audio_output(speech, "clip", mock.Mock(), extras, fallbacks)
        leftovers = [name for name in os.listdir(self.folder) if name.startswith(".part-")]
        self.assertEqual(leftovers, [])
        self.assertEqual([row["step"] for row in fallbacks], ["audio_copy"])


if __name__ == "__main__":
    unittest.main()
