# -*- coding: utf-8 -*-
"""الخطوة اللي ساكتة وشغالة بتقولها، واللي اتوقفت بتقول إيه اللي فضل.

#396 خلى المهلة تسأل «لسه بتاكل معالج؟» بدل ما تحكم من السكوت، وبكده بقى فيه
حالتين جديدتين، والاتنين ما كانش ليهم كلام على الشاشة:

- ساكت وشغال: المهلة بتتمدد، واللوج بس هو اللي بيقول. الشخص قدامه شريط واقف
  ومفيش أي تفسير، وده بالظبط اللي كان بيخليه يقفل البرنامج.
- اتوقفت: الرسالة كانت بتقول إنه اتوقف وبس. اللي اتحفظ من الشغل (الصوت
  المستخرج، الكاش، الصوت المفصول) هو اللي بيفرق بين «اتوقف وضاع» و«اتوقف
  وتكمل من هنا»، ومحدش كان بيقوله.

الاختبارات دي بتقيس النص اللي الشخص بيقراه، مش المفتاح: كل جملة بتترجم بـrender
وبعدها بتتقارن، وبنفس الدالة اللي شريط الحالة في Tk وصفحة Qt بياخدوا منها.
"""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import i18n  # noqa: E402
import video_clean  # noqa: E402


BUSY_CHILD = ("import time\n"
              "end = time.time() + 3.5\n"
              "value = 0\n"
              "while time.time() < end:\n"
              "    value += 1\n"
              "print('finished')\n")
IDLE_CHILD = ("import time\n"
              "time.sleep(3)\n"
              "print('finished')\n")


class AQuietStepSaysItIsWorking(unittest.TestCase):
    def setUp(self):
        i18n.load()
        self.addCleanup(i18n.set_language, i18n.get_language() if hasattr(i18n, "get_language") else "en")
        i18n.set_language("en")
        self.home = tempfile.mkdtemp(prefix="quiet-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.job = {"cancel": __import__("threading").Event()}

    def _child(self, source):
        return [sys.executable, "-c", source]

    def test_the_still_working_note_reaches_the_status_line(self):
        seen = []
        # مهلة كاملة (2.0) مش 2.5: الحالة دي بتقيس إن النص بيقول مدة السكوت،
        # والتقريب عند النص ليه حالاته هو.
        video_clean.run_cmd(self._child(BUSY_CHILD), self.job, cwd=self.home,
                            idle_timeout=2.0, on_status=seen.append)
        self.assertTrue(seen, "a quiet step that kept working said nothing on screen")
        text = video_clean.render(seen[0])
        self.assertIn("Still working", text,
                      "the note on screen does not say the step is still working: %r" % text)
        self.assertIn("no output for 2 seconds", text,
                      "the note does not say how long it has been quiet: %r" % text)
        self.assertIn("python", text,
                      "the note does not name the step: %r" % text)

    def test_the_note_is_in_the_person_s_language(self):
        """نفس الرسالة المؤجلة، واللغة اللي الشخص بيقرا بيها هي اللي بتفرق."""
        seen = []
        video_clean.run_cmd(self._child(BUSY_CHILD), self.job, cwd=self.home,
                            idle_timeout=2.5, on_status=seen.append)
        self.assertTrue(seen, "nothing was said, so there is no text to translate")
        i18n.set_language("ar")
        text = video_clean.render(seen[0])
        self.assertIn("لسه شغال", text,
                      "the same note is not translated, so the screen shows English: %r" % text)

    def test_a_stopped_step_says_what_was_kept(self):
        for name in ("audio.wav", "cache.json"):
            open(os.path.join(self.home, name), "w").close()
        with self.assertRaises(video_clean.StoppedWhileQuiet) as caught:
            video_clean.run_cmd(self._child(IDLE_CHILD), self.job, cwd=self.home,
                                idle_timeout=0.5)
        message = str(caught.exception)
        self.assertIn("stopped responding", message)
        self.assertIn("audio.wav", message,
                      "the message does not say what was kept: %r" % message)
        self.assertIn("cache.json", message,
                      "the message names only part of what was kept: %r" % message)
        self.assertEqual(caught.exception.kept, ["audio.wav", "cache.json"])

    def test_a_half_second_wait_is_not_reported_as_no_wait(self):
        """الموعد نص ثانية، والجملة كانت بتقول «0 ثانية» - جملة مالهاش معنى.

        `stopped_note` كانت بتطبع `int(seconds)`، فأي انتظار أقل من ثانية كان
        بيطلع صفر، والشخص بيقرا إن الأمر ماسكتش خالص.
        """
        with self.assertRaises(video_clean.StoppedWhileQuiet) as caught:
            video_clean.run_cmd(self._child(IDLE_CHILD), self.job, cwd=self.home,
                                idle_timeout=0.5)
        message = str(caught.exception)
        self.assertEqual(
            "The command stopped responding (no output for 0.5 seconds) and was "
            "stopped: %s. It had written nothing yet, so nothing was kept."
            % " ".join(self._child(IDLE_CHILD)),
            message,
            "the whole sentence is the promise, not a substring of it: %r" % message)

    def test_the_still_working_note_says_a_sub_second_wait(self):
        """النص التاني في الزوج: لسه شغال، والمهلة نص ثانية.

        `%d` في الجملة دي كان بيقول «0 ثانية» لنفس السبب: الرقم بيتقرب قبل ما
        يتكتب، فالشخص بيقرا إن الأمر ماسكتش خالص وهو ماسك.
        """
        seen = []
        video_clean.run_cmd(self._child(BUSY_CHILD), self.job, cwd=self.home,
                            idle_timeout=0.5, on_status=seen.append)
        self.assertTrue(seen, "a quiet step that kept working said nothing")
        text = video_clean.render(seen[0])
        self.assertEqual(
            "Still working, no output for 0.5 seconds: %s" % " ".join(self._child(BUSY_CHILD)),
            text,
            "the whole note is the promise, not a substring of it: %r" % text)

    def test_the_sentence_says_the_unit_once(self):
        """الوحدة بتتقال مرة واحدة: لو رجعت في الجملة كمان تبقى «0.5 seconds seconds».

        الحالات اللي فوق بتقارن الجملة كلها، ودي بتثبت نفس الحاجة على الأرقام
        التلاتة اللي الجملة بتاخدها: عُشر، ومفرد، وصحيح.
        """
        for seconds, wait in ((0.5, "0.5 seconds"), (1, "1 second"), (3, "3 seconds")):
            text = video_clean.render(video_clean.stopped_note(seconds, "ffmpeg", []))
            self.assertEqual(
                "The command stopped responding (no output for %s) and was stopped: "
                "ffmpeg. It had written nothing yet, so nothing was kept." % wait,
                text,
                "the sentence and the phrase do not say the wait the same way: %r" % text)
        self.assertEqual(1, text.count("seconds"),
                         "the unit is said more than once: %r" % text)

    def test_the_note_says_the_unit_once_in_arabic_too(self):
        i18n.set_language("ar")
        text = video_clean.render(video_clean.stopped_note(0.5, "ffmpeg", []))
        self.assertEqual(1, text.count("ثانية"),
                         "the Arabic sentence says the unit more than once: %r" % text)

    def test_a_wait_of_one_is_singular(self):
        """«1 seconds» مش إنجليزي."""
        self.assertEqual("1 second", video_clean.quiet_wait_words(1))
        self.assertEqual("1 second", video_clean.quiet_wait_words(1.0))

    def test_a_tie_rounds_up(self):
        """2.5 بتقرب لفوق، مش للزوجي زي `round`."""
        self.assertEqual("3 seconds", video_clean.quiet_wait_words(2.5))
        self.assertEqual("4 seconds", video_clean.quiet_wait_words(3.5))

    def test_a_value_above_the_half_rounds_up(self):
        self.assertEqual("4 seconds", video_clean.quiet_wait_words(3.7))
        self.assertEqual("3 seconds", video_clean.quiet_wait_words(2.6))

    def test_a_whole_second_wait_keeps_a_whole_number(self):
        """والثانية الكاملة بتفضل صحيحة: الإصلاح مش «كل حاجة بالعُشر»."""
        text = video_clean.render(video_clean.stopped_note(3, "ffmpeg", []))
        self.assertIn("3 seconds", text, "a whole-second wait lost its number: %r" % text)
        self.assertNotIn("3.0 seconds", text,
                         "a whole-second wait is printed as a fraction: %r" % text)

    def test_the_wait_reads_in_the_person_s_language(self):
        """نفس الرقم في الجملة العربية، من غير ما يتحول لصفر."""
        i18n.set_language("ar")
        text = video_clean.render(video_clean.stopped_note(0.5, "ffmpeg", []))
        self.assertIn("0.5", text, "the Arabic sentence lost the tenths: %r" % text)
        self.assertIn("ثانية", text, "the Arabic sentence is not Arabic: %r" % text)

    def test_a_stopped_step_with_nothing_written_says_so(self):
        with self.assertRaises(video_clean.StoppedWhileQuiet) as caught:
            video_clean.run_cmd(self._child(IDLE_CHILD), self.job, cwd=self.home,
                                idle_timeout=0.5)
        message = str(caught.exception)
        self.assertIn("nothing was kept", message,
                      "an empty work folder must say nothing was kept, not stay silent: %r"
                      % message)
        self.assertEqual(caught.exception.kept, [])


if __name__ == "__main__":
    unittest.main()
