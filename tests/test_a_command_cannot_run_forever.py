# -*- coding: utf-8 -*-
"""An external command gets a deadline, and stopping it stops what it started.

The door here is run_cmd, which every external step goes through (extraction,
demucs, denoise, clean-video, burn, pip). Before this file, run_cmd had a
timeout branch that exactly one of its call sites passed: a hung ffmpeg sat
there until the user gave up, and cancelling killed the process we spawned and
left its children running.

The deadline is idle time, not total time: a two-hour burn keeps printing
progress and must not be killed at the mark, while a command that prints
nothing for the idle window is stopped.
"""
import inspect
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

# على صندوق لينكس tkinter مش مسطّب، وvideo_clean بيسحبه
import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402


def alive(pid):
    """العملية لسه بتشتغل؟

    os.kill(pid, 0) لوحده مش كفاية: العملية اللي اتقتلت ولسه ما اتمسحتش من
    الجدول (زومبي) بترد عليه بنجاح، فكان الاختبار بيقول «لسه شغالة» عن عملية
    ميتة. الحالة من /proc هي اللي بتفرّق.
    """
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                             capture_output=True, text=True)
        return str(pid) in (out.stdout or "")
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open("/proc/%d/stat" % pid, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False
    except Exception:
        return True


def kill_now(pid):
    """القتل بنفس المنطق: `os.kill` على ويندوز بيفتح العملية بمقبض واسع وبيفشل
    على العمليات اللي مش من نفس المستخدم، و`taskkill` هو اللي بيشتغل."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        return
    os.kill(pid, 9)


# The number below is deliberately broad and is not a promise to anyone reading
# it later: it is a bound on a stop that is itself slow, not on the idle policy
# and not a performance target. What this case proves about behaviour is the
# exception, the sentence and the kept list - never the clock.
#
# حد التعليق، واسع عمدًا ومش قياس للموعد: اللي بيثبت إن الموعد هو اللي أنهى
# الأمر هو نوع الخطأ اللي وصل للطالب، مش الساعة.
#
# من فين الستة: عشرة تشغيلات للـfixture ده على لينكس في 29 ديسمبر، و`_still_working`
# و`_end_process` ملفوفين بعدّاد، والحدود هي mtime ملف الـpid، ودخول وخروج
# `_still_working`، وخروج `_end_process`، ولحظة رفع الخطأ. الحد الأقصى للكل
# 1.092 ثانية: 0.589 انتظار الكشف (نص ثانية سكوت + خطوة الـ0.2)، 0.502 عيّنة
# المعالج، 0.001 إنهاء، 0.000 الباقي. أبطأ تشغيل شفناه على ويندوز بنفس الساعة
# 2.0228 ثانية. الستة 5.5 أضعاف أبطأ تشغيل هنا و3 أضعاف أبطأ تشغيل على ويندوز،
# ولسه بتفشل تغيير يبطّأ الموعد نفسه (خطوة كشف بعشر ثواني، أو إنهاء بيسيب
# العملية). أمر ما اتوقفش خالص ما بيوصلش للحد ده: بيكمّل عمره (خمس ثواني)
# وبيرجع من غير خطأ، والفحص اللي فوق هو اللي بيمسكه.
HANG_CEILING_SECONDS = 6.0


class ACommandCannotRunForever(unittest.TestCase):
    def setUp(self):
        # الرسالة بتتترجم: الاختبار بيقرا الكلام الإنجليزي عشان يقول إن الفرع
        # الصح هو اللي اشتغل، مش عشان يثبّت الصياغة (ده شغل check_release).
        self.previous_language = video_clean.i18n.language()
        video_clean.i18n.set_language("en")
        self.addCleanup(video_clean.i18n.set_language, self.previous_language)

    def test_every_call_site_gets_a_deadline_without_asking_for_one(self):
        """الافتراضي هو الإصلاح: الأماكن اللي مش بتعدّي مهلة هي الأغلبية."""
        default = inspect.signature(video_clean.run_cmd).parameters["idle_timeout"].default
        self.assertIsNotNone(default, "run_cmd still runs forever unless the caller remembers")
        self.assertEqual(default, video_clean.DEFAULT_IDLE_TIMEOUT)
        self.assertGreater(video_clean.DEFAULT_IDLE_TIMEOUT, 60)

    def test_a_silent_hung_command_is_stopped(self):
        """الأمر بيسكت، والوقت المسموح نص ثانية، والأمر نفسه عايش خمسة.

        الخمسة دي عمر الـfixture نفسه مش حد أداء: من غير الإصلاح الأمر بيعيش
        الخمسة ويخلص عادي، فالاختبار بيفشل («سبناه يخلص، يبقى مفيش حاجة وقفته»)
        وما بيتعلّقش.

        الدليل على إن الابن مات هو ملف بيكتبه هو لو كمّل لعمره (تلات ثواني)،
        مش سؤال لنظام التشغيل عن الـpid: على ويندوز os.kill(pid, 0) مش فحص
        حياة، بيرمي OSError على pid مش قادر يفتحه بدل ما يقول مات.

        اللي بيتأكد هنا هو اللي البرنامج بيعده: الموعد هو اللي أنهى الأمر،
        والطالب عنده سبب يقراه - نوع الخطأ، والجملة، واللي اتحفظ. مفيش ساعة
        بتقيس الموعد: قياس من برّه على 66a531ff (شارد 1 على ويندوز، الجوب
        162238038773) طلع 2.0227816104888916 على حد 2.0، والشجرة اللي قبله
        - نفس البرنامج بالظبط - عدّت نفس الجوب. فالرقم اللي فضل هنا حد تعليق
        واسع، مش قياس للموعد.
        """
        home = tempfile.mkdtemp(prefix="subflow-deadline-")
        self.addCleanup(shutil.rmtree, home, True)
        pid_file = os.path.join(home, "child.pid")
        finished_file = os.path.join(home, "child.finished")
        child_code = ("import sys, time\n"
                      "time.sleep(3)\n"
                      "open(sys.argv[1], 'w').write('finished')\n")
        code = ("import subprocess, sys, time\n"
                "child = subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[1]])\n"
                "open(sys.argv[3], 'w').write(str(child.pid))\n"
                "time.sleep(5)\n")
        seen = {}

        def cleanup():
            try:
                with open(pid_file, "r", encoding="utf-8") as handle:
                    pid = int(handle.read().strip() or 0)
            except Exception:
                return
            if pid:
                try:
                    kill_now(pid)
                except Exception:
                    pass

        self.addCleanup(cleanup)
        try:
            video_clean.run_cmd([sys.executable, "-u", "-c", code,
                                 finished_file, child_code, pid_file],
                                idle_timeout=0.5)
        except video_clean.StoppedWhileQuiet as error:
            seen["stopped"] = error
        except RuntimeError as error:
            # أي خطأ تاني معناه إن حاجة غير الموعد أنهت الأمر.
            seen["other"] = error
        if "other" in seen:
            self.fail("the command ended, but not by the idle deadline: %s"
                      % seen["other"])
        self.assertIn("stopped", seen,
                      "the command was allowed to finish, so nothing ended it")
        error = seen["stopped"]
        self.assertIn("stopped responding", str(error),
                      "the caller was given no sentence saying the command "
                      "stopped responding: %s" % error)
        self.assertEqual([], error.kept,
                         "the deadline carries what it kept, and this command "
                         "wrote nothing")
        # مفيش بديل صامت: لو ملف الـpid مش موجود، الاختبار بيفشل ويقول كده،
        # مش بيقيس حاجة تانية. وده نفسه اللي بيتقاس: الموعد لازم يوقف الطفل،
        # والطفل بيكتب الـpid قبل ما ينام.
        self.assertTrue(os.path.exists(pid_file),
                        "the child never wrote its pid file, so there is nothing to "
                        "measure the deadline from - a deadline that did not start "
                        "the command cannot be shown to have ended it")
        # من أول ما الطفل اشتغل، مش من أول ما البايثون قام: على رَنَّر ويندوز بارد
        # قيام المفسّر وحدو بياخد أكتر من ثانيتين، فقياس من أول الاستدعاء بيقيس
        # سرعة الرَنَّر مش الموعد. الحد نفسه واسع (شوف HANG_CEILING_SECONDS)،
        # فده حد تعليق مش قياس.
        #
        # 27 ديسمبر 2026: الفحص ده بقى أحمر على main (e1d4bfde) الساعة 20:04:55Z
        # بـ 3.29826021194458 not less than 2.5، وأخضر على إعادة نفس الجوب الساعة
        # 20:17:58Z والشجرة ما اتغيرتش. و29 ديسمبر: 2.0227816104888916 على 2.0
        # على 66a531ff، والشجرة اللي قبله بنفس البرنامج عدّت. الحد اللي بيفشل
        # مرتين على نفس الشجرة مش بيثبت حاجة عن الشجرة.
        elapsed = time.time() - os.path.getmtime(pid_file)
        self.assertLess(elapsed, HANG_CEILING_SECONDS,
                        "the command took %.1f s to be ended by a half-second deadline: "
                        "the stop itself is slow, which is a real defect and not the "
                        "runner" % elapsed)
        deadline = time.time() + 4
        while time.time() < deadline and not os.path.exists(finished_file):
            time.sleep(0.1)
        self.assertFalse(os.path.exists(finished_file),
                         "the command's child finished its own work, so the deadline "
                         "did not stop it")

    def test_a_command_that_keeps_talking_is_not_stopped(self):
        """الحكم على السكوت مش على الطول: ترميز طويل بيكتب تقدّمه لازم يكمّل."""
        code = ("import sys, time\n"
                "for i in range(20):\n"
                "    print('tick', i, flush=True)\n"
                "    time.sleep(0.2)\n")
        output = video_clean.run_cmd([sys.executable, "-u", "-c", code], idle_timeout=1)
        self.assertIn("tick 19", output, "a command that kept printing was killed anyway")

    def test_the_stop_goes_through_the_owner(self):
        """القتل بيمشي على المالك، والمجموعة المسجّلة هي اللي بتتقتل.

        شكل ويندوز (Job Object وtaskkill) انتقل لـ`childproc` لما `_run_cmd`
        و`_end_process` اتنقلوا عليه؛ الاختبار هنا بيسأل السؤال اللي لسه على
        الحدود: `video_clean._end_process` لازم تنادي المالك، ومتصلحش المجموعة
        بنفسها. الشكل الويندوزي نفسه بيتغطى في `test_childproc_scope`.
        """
        calls = []

        class FakeProc(object):
            pid = 4242

        with mock.patch.object(video_clean.childproc, "kill_tree",
                               side_effect=lambda proc, **kw: calls.append(proc)):
            video_clean._end_process(FakeProc())

        self.assertEqual(1, len(calls),
                         "the stop did not go through the owner: %r" % (calls,))
        self.assertEqual(4242, calls[0].pid)

    def test_cancelling_takes_the_children_with_it(self):
        """demucs بيشغّل بايثون تاني: قتل الأب لوحده بيسيب التفريغ شغال في الخلفية."""
        if os.name == "nt":
            self.skipTest("this checks the process-group path, which is POSIX-only")
        home = tempfile.mkdtemp(prefix="subflow-children-")
        self.addCleanup(shutil.rmtree, home, True)
        marker = os.path.join(home, "child.pid")
        code = ("import subprocess, sys, time\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
                "open(sys.argv[1], 'w').write(str(child.pid))\n"
                "time.sleep(120)\n")
        job = {"cancel": threading.Event(), "proc": None}
        seen = {}
        child = {"pid": None}

        def work():
            try:
                video_clean.run_cmd([sys.executable, "-u", "-c", code, marker], job)
            except video_clean.Cancelled:
                seen["cancelled"] = True
            except Exception as error:
                seen["error"] = repr(error)

        def cleanup():
            # الاختبار القديم بيسيب الطفل عايش: منمسحوش بنفسنا هيقعد 120 ثانية
            pid = child["pid"]
            if pid and alive(pid):
                try:
                    kill_now(pid)
                except Exception:
                    pass

        self.addCleanup(cleanup)
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                with open(marker, "r", encoding="utf-8") as handle:
                    text = handle.read().strip()
            except Exception:
                text = ""
            if text:
                child["pid"] = int(text)
                break
            time.sleep(0.05)
        self.assertIsNotNone(child["pid"], "the fake command never wrote its child's pid")
        job["cancel"].set()
        thread.join(30)
        self.assertTrue(seen.get("cancelled"), seen)
        deadline = time.time() + 10
        while time.time() < deadline and alive(child["pid"]):
            time.sleep(0.1)
        self.assertFalse(alive(child["pid"]),
                         "cancelling left the command's child running (pid %s)" % child["pid"])


if __name__ == "__main__":
    unittest.main()
