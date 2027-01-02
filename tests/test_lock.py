# -*- coding: utf-8 -*-
"""قفل النسخة الواحدة: نسخة حية → مفيش تشغيل، قفل ميت → بيتاخد.

كل حالة بتشتغل على ملف جلسة وبورتات مؤقتة في مجلد مؤقت، عشان ما نلمسش جلسة حقيقية.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import textwrap
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "stubs"))

import video_clean

# الـstub اللي بيخلي الطفل يستورد video_clean على صندوق مفيش فيه tkinter
CHILD_BOOTSTRAP = """
import sys
sys.path.insert(0, %r)
sys.path.insert(0, %r)
import tkstub
tkstub.install()
"""

HOLDER = """
import sys, time, os
sys.path.insert(0, %r)
import video_clean
video_clean.LOCK_FILE = os.environ["LOCK_FILE"]
video_clean.LOCK_PORTS = tuple(int(p) for p in os.environ["LOCK_PORTS"].split(","))
video_clean.LOCK_SOCKET = None
print("CLAIM", video_clean.acquire_single_instance(), video_clean.LOCK_PORTS[0],
      flush=True)
time.sleep(float(os.environ.get("HOLD", "10")))
"""

EXITING = """
# نفس مسار خروج تاب Tk بالظبط: shutdown() وبعدها os._exit(0)
import sys, os
sys.path.insert(0, %r)
import video_clean
video_clean.LOCK_FILE = os.environ["LOCK_FILE"]
video_clean.LOCK_PORTS = tuple(int(p) for p in os.environ["LOCK_PORTS"].split(","))
video_clean.LOCK_SOCKET = None
print("CLAIM", video_clean.acquire_single_instance(), video_clean.LOCK_PORTS[0],
      flush=True)
video_clean.shutdown()
os._exit(0)
"""

HOLDER_BEAT = """
# صاحب الجلسة وبيبعت نبض بسرعة الاختبار
import sys, os, time
sys.path.insert(0, %r)
import video_clean
video_clean.LOCK_FILE = os.environ["LOCK_FILE"]
video_clean.LOCK_PORTS = tuple(int(p) for p in os.environ["LOCK_PORTS"].split(","))
video_clean.LOCK_SOCKET = None
video_clean.SESSION_HEARTBEAT = float(os.environ.get("BEAT", "0.1"))
print("CLAIM", video_clean.acquire_single_instance(), video_clean.LOCK_PORTS[0],
      flush=True)
time.sleep(float(os.environ.get("HOLD", "10")))
"""

RAISER = """
# نسخة ماسكة الجلسة وبتسحب طلبات رفع النافذة زي ما الواجهة بتعمل
import sys, os, time
import video_clean
video_clean.LOCK_FILE = os.environ["LOCK_FILE"]
video_clean.LOCK_PORTS = (0,)
video_clean.LOCK_SOCKET = None
video_clean.SESSION_HEARTBEAT = 30.0
print("CLAIM", video_clean.acquire_single_instance(), video_clean.LOCK_PORTS[0], flush=True)
log = os.environ["RAISE_LOG"]
drain = os.environ.get("DRAIN", "1") == "1"
deadline = time.time() + float(os.environ.get("HOLD", "8"))
while time.time() < deadline:
    if drain:
        pending = video_clean.take_raise_requests()
        if pending:
            with open(log, "a", encoding="utf-8") as handle:
                handle.write("RAISED\\n")
            for request in pending:
                request.set()
    time.sleep(0.05)
"""

SLEEPER = """
import time
print("UP", flush=True)
time.sleep(float(__import__("os").environ.get("HOLD", "10")))
"""



def remove_when_free(path, timeout=2.0):
    """بيشيل الملف، وبستنى لحد ما مفيش حد ماسكه.

    على ويندوز مسح ملف فيه مقبض مفتوح بيرجع `WinError 32` حتى لو المقبض اتفتح
    لجزء من الثانية - والنبضة بتكتب ملف الجلسة كل نبضة (`_rewrite_session_file`
    بيفتحه بـO_EXCL وبيقفله). المنتج نفسه بيمسح بنفس الطريقة المحروسة
    (`_drop_session_file`)، والحالة كانت بتمسح بـ`os.remove` عريان، فالسباق
    بينها وبين النبضة كان بيطلع استثناءً على ويندوز.

    والاستثناء مش بيتبلع: اللي بعد الوقت ده بيرتفع، عشان الحالة اللي بعدها
    تقول إن الملف لسه موجود بدل ما تقول تمام.
    """
    deadline = time.time() + timeout
    while True:
        try:
            os.remove(path)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if time.time() >= deadline:
                raise
            time.sleep(0.02)

class LockTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.old = (video_clean.LOCK_FILE, video_clean.LOCK_PORTS, video_clean.LOCK_SOCKET)
        video_clean.LOCK_FILE = os.path.join(self.home, "session.lock")
        # صفر: النظام هو اللي يختار البورت. مدى ثابت كان بيخلي تشغيلين متوازيين
        # يتخانقوا على نفس الرقم، واللي بيخسر بيبان كأنه عيب في القفل.
        video_clean.LOCK_PORTS = (0,)
        video_clean.LOCK_SOCKET = None
        # حالة القفل بتعيش في العملية كلها، والاختبارات بتشغّل جلسات في نفس
        # العملية: من غير التصفير ده خيط نبض من اختبار سابق بيكمل يشوف الجلسة
        # بتاعتنا ويكتب على المسار اللي الجلسة الجديدة خدته.
        video_clean._stop_heartbeat()
        video_clean._SESSION_HELD[0] = False
        video_clean._SESSION_PATH[0] = ""
        video_clean._SESSION_LOST[0] = False
        # على الشجرة اللي قبل الإصلاح العلمين مش موجودين؛ السطرين بيتخطّوا بدل
        # ما الملف كله يفشل في setUp لسبب مش بتاع العيب اللي الحالات بتحرسه.
        getattr(video_clean, "_SESSION_RESTORE_DONE", [False])[0] = False
        getattr(video_clean, "_SESSION_RESTORE_SAID", [False])[0] = False
        getattr(video_clean, "_SESSION_RESTORE_FAILED_SAID", [False])[0] = False
        video_clean._DENIED_PID[0] = 0
        video_clean._ANSWERED_PORT[0] = 0
        self._old_beat = (video_clean.SESSION_HEARTBEAT, video_clean.SESSION_STALE_SECONDS)
        self.addCleanup(self._restore)

    def _restore(self):
        sock = video_clean.LOCK_SOCKET
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        video_clean.LOCK_FILE, video_clean.LOCK_PORTS, video_clean.LOCK_SOCKET = self.old

    def _run(self, source, hold="10", ports="0", lock_file=None):
        script = os.path.join(tempfile.mkdtemp(), "child.py")
        with open(script, "w", encoding="utf-8") as handle:
            # الطفل بيستورد video_clean، وvideo_clean بيسحب tkinter: على صندوق
            # لينكس مفيش tkinter، فالطفل كان بيقف على «Sardoon could not load
            # its own files» قبل سطر CLAIM - والأربع حالات اللي بتشغّل طفل
            # كانت بتفشل لسبب مش بتاع القفل، أو تعدّي من غير ما تقيس حاجة.
            # المشغّل بيعمل الـstub ده للعملية الأم، فالطفل بيعمله بنفسه.
            handle.write(CHILD_BOOTSTRAP % (ROOT, os.path.join(ROOT, "tools")))
            handle.write(source % ROOT if "%r" in source else source)
        env = dict(os.environ)
        env.update({"LOCK_FILE": lock_file or video_clean.LOCK_FILE,
                    "LOCK_PORTS": ports,
                    "HOLD": hold,
                    "BEAT": os.environ.get("BEAT", "0.1")})
        child = subprocess.Popen([sys.executable, script], env=env,
                                 stdout=subprocess.PIPE, text=True)
        first = child.stdout.readline().strip()
        # الابن بيقول البورت اللي النظام اداهوله، والأب بيتبناه: من غير كده
        # الأب بيسأل بورت مش بتاع حد ويقرا «مفيش نسخة» وهو فيه.
        parts = first.split()
        if len(parts) == 3 and parts[2].isdigit() and int(parts[2]):
            video_clean.LOCK_PORTS = (int(parts[2]),)
            first = " ".join(parts[:2])
        def cleanup():
            child.kill()
            child.wait(timeout=10)
            child.stdout.close()
        self.addCleanup(cleanup)
        return child, first

    def _age_the_file(self, seconds):
        """بيرجّع وقت تعديل ملف الجلسة لورا، عشان يبقى «بايت من زمان»."""
        stamp = time.time() - seconds
        os.utime(video_clean.LOCK_FILE, (stamp, stamp))

    def _holder(self, hold="10"):
        child, line = self._run(HOLDER, hold)
        self.assertEqual(line, "CLAIM True", "the helper could not take the session")
        return child

    def _sleeping_pid(self, hold="10"):
        child, line = self._run(SLEEPER, hold)
        self.assertEqual(line, "UP")
        return child

    def test_free_session_is_taken(self):
        self.assertTrue(video_clean.acquire_single_instance())
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(int(handle.read().split()[0]), os.getpid())

    def test_the_port_the_system_chose_is_the_one_that_gets_asked(self):
        """بورت صفر معناه «سيب النظام يختار»: السؤال بعد كده لازم يروح للبورت
        اللي اتاخد فعلًا، مش لصفر اللي محدش بيرد عليه."""
        self.assertTrue(video_clean.acquire_single_instance())
        self.assertNotEqual(0, video_clean.LOCK_PORTS[0],
                            "the port the system chose was never recorded")
        self.assertEqual(os.getpid(), video_clean._live_subflow_pid(),
                         "nobody answered on the port we actually own")

    def test_a_live_copy_blocks_the_new_one(self):
        self._holder()
        self.assertFalse(video_clean.acquire_single_instance())

    def test_a_stale_file_with_a_dead_pid_is_taken(self):
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(dead.pid))
        self.assertTrue(video_clean.acquire_single_instance())
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(int(handle.read().split()[0]), os.getpid())

    def test_a_file_with_nonsense_inside_is_taken(self):
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("not a pid")
        self._age_the_file(200)
        self.assertTrue(video_clean.acquire_single_instance())

    def test_a_bare_pid_with_nobody_answering_is_taken(self):
        """ملف قديم فيه pid لوحده (من غير بصمة) والـpid بقى لعملية تانية: قفل ميت.

        كل البورتات اتسألت ومحدش رد، يعني اللي شايل الرقم ده مش SubFlow. قبل كده
        البرنامج كان بيرفض يفتح ويقول «النسخة التانية مفتوحة» وهي مش مفتوحة.
        """
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        self._age_the_file(200)          # ملف بايت من زمان: قفل ميت
        self.assertTrue(video_clean.acquire_single_instance())
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(int(handle.read().split()[0]), os.getpid())

    def test_the_session_is_taken_again_after_the_holder_exits(self):
        holder = self._holder(hold="1")
        holder.wait(timeout=10)
        time.sleep(0.2)
        self.assertTrue(video_clean.acquire_single_instance())

    def test_a_reused_pid_does_not_lock_him_out(self):
        """نفس الرقم، عملية تانية (ويندوز بيعيد استخدام الـpid): بناخد الجلسة."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            # بصمة وقت بدء غلط: العملية اللي شايلة الرقم دي مش اللي كتبت الملف
            handle.write("%d 123456789" % sleeper.pid)
        self.assertTrue(video_clean.acquire_single_instance())
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(int(handle.read().split()[0]), os.getpid())

    def test_an_old_empty_file_is_not_a_lock(self):
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("")
        self._age_the_file(200)          # فاضي وبايت من زمان: قفل ميت
        self.assertTrue(video_clean.acquire_single_instance())

    def test_a_fresh_empty_file_blocks_us(self):
        """ملف لسه بيتكتب دلوقتي: ممكن يكون نسخة بتكتبه، فبنستنى بدل ما ناخده."""
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("")
        self.assertFalse(video_clean.acquire_single_instance())

    def test_a_clean_exit_releases_the_session(self):
        child, line = self._run(EXITING, "1")
        self.assertEqual(line, "CLAIM True")
        child.wait(timeout=15)
        self.assertFalse(os.path.exists(video_clean.LOCK_FILE),
                         "the lock file survived a clean exit")

    def test_a_marker_that_cannot_be_read_keeps_a_fresh_lock(self):
        """بصمة مش مقروءة وملف طازج: بنرفض، لأن الرفض أرحم من نافذتين."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("%d 999999" % sleeper.pid)      # بصمة مخزّنة، ومش هتتقرا
        real = video_clean._process_start_marker
        video_clean._process_start_marker = lambda pid: ""
        self.addCleanup(lambda: setattr(video_clean, "_process_start_marker", real))
        self.assertFalse(video_clean.acquire_single_instance())

    def test_a_marker_that_cannot_be_read_and_is_old_is_taken(self):
        """نفس الحالة بس الملف بايت من زمان ومحدش بيرد على البورتات: قفل ميت."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("%d 999999" % sleeper.pid)
        self._age_the_file(200)
        real = video_clean._process_start_marker
        video_clean._process_start_marker = lambda pid: ""
        self.addCleanup(lambda: setattr(video_clean, "_process_start_marker", real))
        self.assertTrue(video_clean.acquire_single_instance())

    def test_a_copy_that_answers_keeps_the_session_when_its_file_is_gone(self):
        """المسار فاضي بس فيه نسخة بترد على البورت: الجلسة بتاعت صاحبها.

        مسح ملف الجلسة بيسيب صاحبه شغال من غير ملف. النسخة الجديدة كانت بتاخد
        المسار الفاضي وتفتح، والصاحب الحي بيسحب نفسه بعدها - نافذة المستخدم
        القديمة بتقفل من غير سبب. سؤال البورتات هو اللي بيمنعها، ومش بيدور على
        الملف: الملف هو اللي ناقص أصلًا.
        """
        os.environ["BEAT"] = "30"        # نبضة بطيئة: المسار بيفضل فاضي
        self.addCleanup(lambda: os.environ.pop("BEAT", None))
        child, line = self._run(HOLDER_BEAT, hold="8")
        self.assertEqual(line, "CLAIM True", "the helper could not take the session")
        remove_when_free(video_clean.LOCK_FILE)
        self.assertFalse(video_clean.acquire_single_instance(),
                         "a second copy opened beside a live holder whose file was gone")
        self.assertTrue(child.poll() is None, "the live holder exited on its own")
        self.assertFalse(os.path.exists(video_clean.LOCK_FILE),
                         "the copy that gave the session back left its file behind")

    def _raiser(self, hold="8", drain=True):
        """نسخة ماسكة الجلسة وبتسحب طلبات الرفع؛ بتكتب RAISED في ملف لما ترفع.

        drain=False = خيط واجهة متجمّد: بياخد الطلبات ولا بيعمل حاجة - الحالة
        اللي الواحد بيدوّر فيها على النافذة.
        """
        self.raise_log = os.path.join(self.home, "raise.log")
        os.environ["RAISE_LOG"] = self.raise_log
        os.environ["DRAIN"] = "1" if drain else "0"
        self.addCleanup(lambda: os.environ.pop("RAISE_LOG", None))
        self.addCleanup(lambda: os.environ.pop("DRAIN", None))
        child, line = self._run(RAISER, hold=hold)
        self.assertEqual(line, "CLAIM True", "the helper could not take the session")
        return child

    def _raised_lines(self):
        try:
            with open(self.raise_log, encoding="utf-8") as handle:
                return [l for l in handle.read().split("\n") if l.strip()]
        except FileNotFoundError:
            return []

    def test_the_newcomer_asks_the_holder_to_raise_its_window(self):
        """النسخة الجديدة بتطلب من صاحب الجلسة يرفع نافذته بنفسه.

        نافذة قاعدة في التراي مخفية، وتعداد النوافذ بيفلتر على IsWindowVisible -
        فبيرمي بالظبط النافذة اللي الشخص مش لاقيها. اللي ماسك الجلسة عنده نافذته.
        """
        child = self._raiser()
        asked = []
        real = (video_clean.WINDOWS, video_clean._find_window_for_pid)
        video_clean.WINDOWS = True
        video_clean._find_window_for_pid = lambda pid: (asked.append(pid), 0)[1]

        def restore():
            video_clean.WINDOWS, video_clean._find_window_for_pid = real
        self.addCleanup(restore)
        self.assertTrue(video_clean.raise_running_copy(),
                        "the newcomer could not get the holder to raise its own window")
        deadline = time.time() + 3
        while time.time() < deadline and not self._raised_lines():
            time.sleep(0.05)
        self.assertEqual(["RAISED"], self._raised_lines(),
                         "the holder never took the raise request")
        self.assertEqual([], asked, "the newcomer enumerated windows instead of asking")
        self.assertTrue(child.poll() is None, "the holder exited on its own")

    def test_a_holder_that_never_raises_is_not_reported_as_raised(self):
        """خيط واجهة متجمّد: الرد «queued» مش «raised»، والنسخة التانية ما بتقولش
        إن النافذة التانية قدامك.

        الرد كان بيتكتب وقت ما الطلب يدخل الطابور، فالنسخة الجديدة كانت بترجّع
        True والنافذة ما اترفعتش - نفس الغلط اللي الصف ده موجود عشانه، بس على
        الطبقة اللي تحت.
        """
        child = self._raiser(drain=False)
        self.assertFalse(video_clean._ask_to_raise(),
                         "a request nobody served was reported as raised")
        self.assertEqual([], self._raised_lines(), "the holder raised something")
        self.assertNotEqual(video_clean.t("The other {product} window is open now."),
                            video_clean.session_taken_message(False),
                            "the message claims a window in front when none was raised")
        self.assertTrue(child.poll() is None, "the holder exited on its own")

    def test_a_pending_raise_does_not_stop_the_port_answering(self):
        """طلب رفع مستني الواجهة ما يقفلش البورت: القفل لازم يفضل يرد.

        خيط واحد بيخدم اتصال واحد كان بيخلي طلب الرفع يحجب أي سؤال تاني على
        نفس البورت، والقفل يبقى أعمى وقت ما حد بيطلب رفع.
        """
        child = self._raiser(drain=False)
        port = video_clean.LOCK_PORTS[0]
        self.assertNotEqual(0, port, "the holder never took a lock port")
        pending = []
        asker = threading.Thread(
            target=lambda: pending.append(video_clean._ask_to_raise()))
        asker.start()
        try:
            time.sleep(0.2)                  # الطلب بقى مستني في الخيط
            info = video_clean._probe_lock(port, accept_unverified=True)
            self.assertTrue(info.get("alive"),
                            "the port stopped answering while a raise was pending")
            self.assertFalse(video_clean.acquire_single_instance(),
                             "a second copy opened beside a live holder that was "
                             "answering a raise request")
        finally:
            asker.join(10)
        self.assertEqual([False], pending, "a request nobody served was reported as raised")
        self.assertTrue(child.poll() is None, "the holder exited on its own")

    def _mute_port(self):
        """مستمع بيقبل الاتصال وما بيردش أبدًا - النسخة اللي مش هترد على أي سؤال."""
        mute = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        mute.bind(("127.0.0.1", 0))
        mute.listen(5)
        self.addCleanup(mute.close)
        return mute

    def test_a_mute_port_does_not_spend_the_whole_ask_timeout(self):
        """مستمع أخرس ما بياخدش مهلة الطلب كاملة.

        الاتصال بينجح و`recv` بيستنى - فقبل الإصلاح كل بورت أخرس كان بياخد
        2.5 ثانية، والرفض اللي المفروض يسيب الشخص يستنى أقل من تلاتة ثواني
        كان بيقف ستة. مستمع ما بيديش pid ولا بصمة جلسة، فمفيش حاجة نسألها فيه.
        """
        mute = self._mute_port()
        video_clean.LOCK_PORTS = (mute.getsockname()[1],)
        started = time.time()
        self.assertFalse(video_clean.raise_running_copy(wait=0.3),
                         "a mute port was reported as a raised window")
        elapsed = time.time() - started
        self.assertLess(elapsed, 1.5,
                        "the ask spent %.2f s on a port that never answered" % elapsed)

    def test_the_ask_goes_to_the_port_that_answered_and_no_other(self):
        """الطلب بيروح للبورت اللي رد على السؤال، مش لكل بورت على الجهاز."""
        child = self._raiser()
        holder_port = video_clean.LOCK_PORTS[0]
        mute = self._mute_port()
        video_clean.LOCK_PORTS = (mute.getsockname()[1], holder_port)
        video_clean._ANSWERED_PORT[0] = holder_port
        started = time.time()
        self.assertTrue(video_clean.raise_running_copy(),
                        "the holder that answered was never asked")
        elapsed = time.time() - started
        self.assertLess(elapsed, 1.5,
                        "the ask spent %.2f s before reaching the port that answered"
                        % elapsed)
        mute.settimeout(0.2)
        self.assertRaises(socket.timeout, mute.accept)
        self.assertTrue(child.poll() is None, "the holder exited on its own")

    def test_the_ask_and_the_fallback_share_one_budget(self):
        """ميزانية واحدة للطريقين: اللي الطلب خده مش بيرجع للتعداد.

        صاحب جلسة بيرد «queued» بعد ثانيتين، والتعداد بعده. قبل الإصلاح كان
        الطلب بياخد 2.5 والتعداد بياخد مهلة كاملة بعدها، فالرفض اللي وعد
        بميزانية نص ثانية كان بياخد تلاتة.
        """
        child = self._raiser(drain=False)
        real = (video_clean.WINDOWS, video_clean._find_window_for_pid,
                video_clean._allow_foreground)
        video_clean.WINDOWS = True
        video_clean._find_window_for_pid = lambda pid: 0
        video_clean._allow_foreground = lambda pid: None

        def restore():
            (video_clean.WINDOWS, video_clean._find_window_for_pid,
             video_clean._allow_foreground) = real
        self.addCleanup(restore)
        video_clean._DENIED_PID[0] = child.pid
        # الحد مشتق من الميزانية نفسها: مسار واحد بيسيب الميزانية مرة (حوالي
        # 1.0)، ومسارين بيسيبوها مرتين (حوالي 2.0)، فالحد 1.5 بيقع بينهم.
        # رقم ثابت زي 1.2 كان بيعدّي الاتنين، والفحص اللي بيفضل أخضر لما
        # تصلحه مش فحص.
        budget = 1.0
        started = time.time()
        self.assertFalse(video_clean.raise_running_copy(wait=budget),
                         "a holder that never raised was reported as raised")
        elapsed = time.time() - started
        self.assertLess(elapsed, budget * 1.5,
                        "the whole path took %.2f s on a %.1f s budget: the ask and "
                        "the fallback are two waits, not one" % (elapsed, budget))

    def test_a_raise_request_for_another_lease_does_not_raise(self):
        """طلب رفع على مسار تاني ما بيرفعش، والنسخة التانية ما بتعتبرهوش نجاح.

        البورت على الجهاز، وبصمة المسار حاجة تتخمّن. الرفض قبل كده كان مقبول لأن
        أسوأ حالة «فيه نسخة شغالة»؛ الرفع بيجيب نافذة حد قدام حد تاني.
        """
        child = self._raiser()
        self.assertFalse(video_clean._ask_to_raise(lease="0" * 16),
                         "a request for another lease raised the window")
        time.sleep(0.4)
        self.assertEqual([], self._raised_lines(),
                         "the holder raised its window on a request for another lease")
        self.assertTrue(child.poll() is None, "the holder exited on its own")

    def test_a_copy_with_another_lease_is_not_denied_on_the_shared_port(self):
        """بورت القفل على الجهاز، وملف الجلسة لكل مجلد بيانات.

        نسختين بمجلدي بيانات مختلفين على نفس الجهاز مش نسختين لنفس الجلسة:
        حسابين ويندوز، أو مجلدين لشخص واحد. الرد على البورت لازم يقول الجلسة
        بتاعة أي مسار، وإلا التانية بتترفض بملف جلسة تخصها هي.
        """
        os.environ["BEAT"] = "30"
        self.addCleanup(lambda: os.environ.pop("BEAT", None))
        holder, line = self._run(HOLDER_BEAT, hold="8")
        self.assertEqual(line, "CLAIM True", "the helper could not take the session")
        port = video_clean.LOCK_PORTS[0]
        other_home = tempfile.mkdtemp()
        other_lock = os.path.join(other_home, "session.lock")
        second, line2 = self._run(HOLDER, hold="2", ports=str(port), lock_file=other_lock)
        self.assertEqual(line2, "CLAIM True",
                         "a copy with another lease was denied on the shared port")
        self.assertTrue(holder.poll() is None, "the first copy exited on its own")

    def test_the_qt_path_knows_the_pid_the_refusal_kept(self):
        """مسار Qt بياخد رقم النسخة التانية من الرفض، مش من ملف الرفض شايله.

        engine.other_window_pid() هو اللي مسار Qt بيستخدمه عشان يرفع النافذة،
        وكان بيقرا ملف الجلسة - والرفض بيشيله - فبيرجع 0 وما بيحاولش يرفع.
        """
        import engine
        os.environ["BEAT"] = "30"
        self.addCleanup(lambda: os.environ.pop("BEAT", None))
        holder, line = self._run(HOLDER_BEAT, hold="8")
        self.assertEqual(line, "CLAIM True", "the helper could not take the session")
        remove_when_free(video_clean.LOCK_FILE)
        self.assertFalse(video_clean.acquire_single_instance())
        self.assertEqual(0, video_clean._live_subflow_pid(),
                         "the file was not gone, so the old path would have found the pid")
        self.assertEqual(holder.pid, engine.other_window_pid(),
                         "the Qt path has no pid to raise after a refusal")

    def test_the_refusal_brings_the_other_window_forward(self):
        """الرفض عنده الـpid اللي رد عليه، وبيستخدمه في رفع نافذة النسخة التانية.

        الرفع كان بيدوّر على الـpid في ملف الجلسة، والرفض نفسه هو اللي شاله.
        فالمستخدم كان بيقرا «النافذة التانية قدامك» ومفيش نافذة اتقدّمت.
        """
        os.environ["BEAT"] = "30"
        self.addCleanup(lambda: os.environ.pop("BEAT", None))
        holder, line = self._run(HOLDER_BEAT, hold="8")
        self.assertEqual(line, "CLAIM True", "the helper could not take the session")
        remove_when_free(video_clean.LOCK_FILE)
        self.assertFalse(video_clean.acquire_single_instance())
        self.assertEqual(holder.pid, video_clean._DENIED_PID[0],
                         "the refusal did not keep the pid that answered")
        # الطلب على القناة بيتم الأول؛ الحالة دي بتقيس الخطة التانية: نسخة قديمة
        # ما بتردش على طلب الرفع، فالرفع بيرجع لتعداد النوافذ بالـpid اللي معاه.
        real_ask = video_clean._ask_to_raise
        video_clean._ask_to_raise = lambda *args, **kwargs: False
        self.addCleanup(lambda: setattr(video_clean, "_ask_to_raise", real_ask))
        self.assertEqual(0, video_clean._live_subflow_pid(),
                         "the file was not gone, so the raise would find the pid anyway")
        asked = []
        real = (video_clean.WINDOWS, video_clean._find_window_for_pid,
                video_clean._raise_window, video_clean._allow_foreground)
        video_clean.WINDOWS = True
        video_clean._find_window_for_pid = lambda pid: (asked.append(pid), 4242)[1]
        video_clean._raise_window = lambda hwnd: hwnd == 4242
        video_clean._allow_foreground = lambda pid: None

        def restore():
            (video_clean.WINDOWS, video_clean._find_window_for_pid,
             video_clean._raise_window, video_clean._allow_foreground) = real
        self.addCleanup(restore)
        self.assertTrue(video_clean.raise_running_copy(),
                        "the refusal did not bring the other window forward")
        self.assertEqual([holder.pid], asked,
                         "the window that was raised is not the one that answered")
        self.assertEqual(video_clean.t("The other {product} window is open now."),
                         video_clean.session_taken_message(True))
        self.assertNotEqual(video_clean.session_taken_message(False),
                            video_clean.session_taken_message(True),
                            "the message claims a window is in front when none was raised")

    def test_the_ordinary_refusal_keeps_the_pid_the_file_named(self):
        """الرفض العادي - صاحب حي، ملف طازج، بورت لسه ساكت - بيسجّل رقمه.

        النسخة التانية بتكتب ملفها قبل ما تفتح بورت الرد، فالنسخة اللي بتفتح في
        اللحظة دي بتقرا ملف باسم عملية عايشة ومفيش حد بيرد. الرفع بيرجع في الحالة
        دي لـ_live_subflow_pid، اللي بيرد بالرقم بس لما حد يرد على البورت - يعني
        صفر بالظبط وقت ما الحامل حي وما بيردش. الفرع اللي بيسجّل DENIED_PID كان
        فرع الملف الغايب بس؛ الفرع العادي كان بيرجع من غير ما يسجّل حاجة،
        فالمستخدم بيقرا «النافذة التانية قدامك» ومفيش نافذة اتقدّمت.
        """
        import engine
        sleeper = self._sleeping_pid(hold="8")
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        self.assertEqual(0, video_clean._live_subflow_pid(),
                         "a port answered, so this is not the silent-holder case")
        self.assertFalse(video_clean.acquire_single_instance())
        self.assertEqual(sleeper.pid, video_clean._DENIED_PID[0],
                         "the ordinary refusal dropped the pid the file named")
        self.assertEqual(sleeper.pid, engine.other_window_pid(),
                         "the Qt path has no pid to raise after an ordinary refusal")

    def test_a_confirmed_live_holder_keeps_its_pid_on_the_last_branch(self):
        """الفرع الأخير - بصمة مطابقة وملف طازج - بيسجّل الرقم برضه.

        الرفض بيوصل هنا لما البصمة اللي في الملف تطابق بصمة العملية الحية: مفيش
        سؤال تاني للبورت، والملف لسه طازج، فالحكم «حامل حي» وخلاص. الحالة اللي
        فوق بتوصل للفرع اللي قبله - بصمة مش مقروءة - فده فرع تاني، ومن غير
        الحالة دي السطر اللي بيسجّل الرقم هنا يتشال وما حدش يحس.
        """
        sleeper = self._sleeping_pid(hold="8")
        marker = video_clean._process_start_marker(sleeper.pid)
        self.assertTrue(marker, "this case needs a start marker it can write")
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("%d %s %s" % (sleeper.pid, marker, "token"))
        self.assertEqual(0, video_clean._live_subflow_pid(),
                         "a port answered, so this is not the confirmed-live branch")
        self.assertFalse(video_clean.acquire_single_instance())
        self.assertEqual(sleeper.pid, video_clean._DENIED_PID[0],
                         "the confirmed-live refusal dropped the pid the file named")

    def test_a_released_copy_does_not_answer_for_the_session(self):
        """نسخة فكت الجلسة ولسه عايشة ما تفضلش ترد على بورت القفل.

        الرد بعد الفك بيخلي النسخة اللي بعدها ترجّع الجلسة لصاحب مش موجود. في
        البرنامج ده شباك بين release_lock في مقبض الإغلاق وموت العملية، وإعادة
        الفتح السريعة بتوقع فيه. نسختين حقيقيتين، من غير أي بديل مزوّر.
        """
        self.assertTrue(video_clean.acquire_single_instance())
        port = video_clean.LOCK_PORTS[0]
        self.assertNotEqual(0, port, "the copy never took a lock port")
        self.assertTrue(video_clean.release_lock())
        child, line = self._run(HOLDER, hold="2", ports=str(port))
        self.assertEqual(line, "CLAIM True",
                         "a released copy still denied the copy that came after it")
        self.assertIsNone(video_clean.LOCK_SOCKET,
                          "the released copy kept its lock port open")

    def test_a_session_taken_by_another_copy_is_refused(self):
        """بعد الحجز بنقرا الملف تاني: لو بقى مش بتاعنا، بننسحب."""
        real = video_clean._take_session_file

        def thief():
            real()
            with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
                handle.write("424242 999")          # نسخة تانية كتبت اسمها
            return True

        video_clean._take_session_file = thief
        self.addCleanup(lambda: setattr(video_clean, "_take_session_file", real))
        self.assertFalse(video_clean.acquire_single_instance())

    # ---------- نبض الجلسة ----------
    def test_a_fresh_bare_pid_file_is_not_taken(self):
        """ملف لسه بيتكتب حالًا (pid لوحده) مش دليل على قفل ميت: بنرفض نفتح."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        self.assertFalse(video_clean.acquire_single_instance())

    def test_a_file_with_a_future_time_counts_as_fresh(self):
        """تغيير ساعة أو توقيت صيفي ممكن يخلي الوقت في المستقبل: بنعتبره طازج."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        ahead = time.time() + 300
        os.utime(video_clean.LOCK_FILE, (ahead, ahead))
        self.assertFalse(video_clean.acquire_single_instance())

    def test_an_old_bare_pid_file_is_taken(self):
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        self._age_the_file(200)
        self.assertTrue(video_clean.acquire_single_instance())

    def test_a_copy_that_answers_the_second_probe_blocks_us(self):
        """سؤال البورتات بيتكرر بعد نص ثانية: نسخة صحيت من النوم بترد في التاني."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))       # من غير بصمة
        self._age_the_file(200)                  # ولا حتى طازج
        real = video_clean._live_subflow_pid
        answers = [0, sleeper.pid]
        video_clean._live_subflow_pid = lambda: answers.pop(0) if answers else 0
        self.addCleanup(lambda: setattr(video_clean, "_live_subflow_pid", real))
        self.assertFalse(video_clean.acquire_single_instance())

    def _fast_beat(self, beat=0.05, stale=60.0):
        video_clean.SESSION_HEARTBEAT = beat
        video_clean.SESSION_STALE_SECONDS = stale
        self.addCleanup(self._restore_beat)
        return beat

    def _restore_beat(self):
        video_clean.SESSION_HEARTBEAT, video_clean.SESSION_STALE_SECONDS = self._old_beat

    def test_taking_the_session_twice_in_one_process_keeps_one_heartbeat(self):
        """جلسة بتتاخد وتتفك وتتاخد تاني في نفس العملية: نبض واحد، مش اتنين."""
        self._fast_beat()
        video_clean._stop_heartbeat()
        self.addCleanup(video_clean._stop_heartbeat)
        self.assertTrue(video_clean.acquire_single_instance())
        video_clean._release_session()          # زي ما التطبيق بيفك الجلسة وهو بيقفل
        self.assertTrue(video_clean.acquire_single_instance())
        beats = [thread for thread in threading.enumerate()
                 if thread.name == "subflow-session-heartbeat" and thread.is_alive()]
        self.assertEqual(len(beats), 1,
                         "a second claim in the same process must reuse the running heartbeat")

    def test_releasing_the_session_stops_the_heartbeat(self):
        """الفك بيمشي قبل الخروج: مفيش نبض بيفضل شغال بعد ما الجلسة تتقفل."""
        self._fast_beat()
        video_clean._stop_heartbeat()
        self.addCleanup(video_clean._stop_heartbeat)
        self.assertTrue(video_clean.acquire_single_instance())
        video_clean._release_session()
        beats = [thread for thread in threading.enumerate()
                 if thread.name == "subflow-session-heartbeat" and thread.is_alive()]
        self.assertEqual(beats, [],
                         "releasing the session must stop the heartbeat, not leave it running")

    def test_a_beat_waiting_on_a_slow_interval_picks_up_a_fast_one(self):
        """نبض مستني على 30 ثانية ما يمنعش الالتقاط السريع لما المدة تبقى 0.05.

        ده الشكل اللي سقّط الشارد التاني على ويندوز: الاختبار بيقصّر المدة،
        والخيط كان لسه نايم على المدة القديمة، فما لاحظش إن الجلسة بقت باسم
        pid تاني داخل الوقت اللي الاختبار مستنيه.
        """
        video_clean._stop_heartbeat()
        self.addCleanup(video_clean._stop_heartbeat)
        self._fast_beat(0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        # المدة ترجع لـ30 (زي ما cleanup بيعمل بين الاختبارات) والخيط بيدخل يستنى
        # عليها، وبعدين ترجع 0.05 تاني: الخيط لسه نايم على 30 والمدة المسجّلة 0.05.
        video_clean.SESSION_HEARTBEAT = 30.0
        time.sleep(0.15)
        video_clean.SESSION_HEARTBEAT = 0.05
        video_clean._start_heartbeat()          # الطالب بقى مستعجل تاني
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("424242 999")
        deadline = time.time() + 3
        while time.time() < deadline and not video_clean.session_lost():
            time.sleep(0.02)
        self.assertTrue(video_clean.session_lost(),
                        "a beat left waiting on the old interval never noticed the new owner")

    def test_the_heartbeat_keeps_touching_the_file(self):
        self._fast_beat()
        self.assertTrue(video_clean.acquire_single_instance())
        first = os.path.getmtime(video_clean.LOCK_FILE)
        time.sleep(0.35)
        second = os.path.getmtime(video_clean.LOCK_FILE)
        self.assertGreater(second, first, "the heartbeat never touched the file")
        self.assertFalse(video_clean.session_lost())

    def test_the_holder_stands_down_when_the_file_names_another_pid(self):
        self._fast_beat()
        self.assertTrue(video_clean.acquire_single_instance())
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("424242 999")           # نسخة تانية خدت الجلسة
        deadline = time.time() + 5
        while time.time() < deadline and not video_clean.session_lost():
            time.sleep(0.05)
        self.assertTrue(video_clean.session_lost(), "the holder never stood down")

    def test_an_unreadable_file_is_not_evidence_of_another_copy(self):
        """قفل أنتي فيرس لحظي بيخلي الملف مش مقروء: بنفتكر إنه بتاعنا ونكمل."""
        self._fast_beat()
        self.assertTrue(video_clean.acquire_single_instance())
        remove_when_free(video_clean.LOCK_FILE)
        os.mkdir(video_clean.LOCK_FILE)          # القراءة بترمي استثناء
        time.sleep(0.35)
        self.assertFalse(video_clean.session_lost())

    def test_a_file_that_cannot_be_touched_keeps_the_holder_running(self):
        self._fast_beat()
        self.assertTrue(video_clean.acquire_single_instance())
        real = os.utime

        def refuse(path, times=None, **kwargs):
            raise OSError("locked")

        os.utime = refuse
        self.addCleanup(lambda: setattr(os, "utime", real))
        time.sleep(0.35)
        self.assertFalse(video_clean.session_lost(),
                         "a file we cannot touch is not proof of another copy")

    def test_a_beating_holder_blocks_a_new_copy_even_with_a_bare_pid(self):
        """صاحب الجلسة بيبعت نبض والبورتات بترد: النسخة التانية ما تفتحش."""
        child, line = self._run(HOLDER_BEAT, hold="12")
        self.assertEqual(line, "CLAIM True")
        first = os.path.getmtime(video_clean.LOCK_FILE)
        time.sleep(0.4)
        self.assertGreater(os.path.getmtime(video_clean.LOCK_FILE), first,
                           "the helper was not heartbeating")
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))       # ملف من غير بصمة، وصاحبه لسه شغال
        self.assertFalse(video_clean.acquire_single_instance())
        self.assertTrue(child.poll() is None, "the holder exited on its own")

    def test_the_holder_puts_its_file_back_when_it_is_deleted(self):
        """ملف القفل اتشال والصاحب شغال: بيرجع، مش نسيب نسخة شغالة بلا قفل."""
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        remove_when_free(video_clean.LOCK_FILE)
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(video_clean.LOCK_FILE):
            time.sleep(0.05)
        self.assertTrue(os.path.exists(video_clean.LOCK_FILE),
                        "the session file was deleted and the holder never put it back")
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(os.getpid(), int(handle.read().split()[0]))

    def test_a_second_deletion_is_not_undone(self):
        """المسح التاني بيتم على طول: الرجوع مرة واحدة، مش كل نبضة للأبد.

        مسح ملف القفل من Explorer هو نصيحة «البرنامج بايت» القياسية. لما يرجع كل
        نبضة، المستخدم شاف إن حاجة حصلت وهي ما حصلتش، والسطر الوحيد اللي بيقول
        كده في اللوج اللي مش بيشوفه. مرة واحدة بتعدّي الحادثة، والتانية بتفضل
        متمسوحة.
        """
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        path = video_clean.LOCK_FILE
        remove_when_free(path)
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(path):
            time.sleep(0.05)
        self.assertTrue(os.path.exists(path), "the first deletion was not put back")
        remove_when_free(path)
        time.sleep(0.5)                  # عشر نبضات
        self.assertFalse(os.path.exists(path),
                         "the second deletion was undone: the file comes back on every "
                         "beat for the life of the process")

    def test_a_new_session_puts_its_file_back_again(self):
        """«مرة واحدة» لكل جلسة، مش لكل عملية: جلسة تانية ليها رجعتها هي كمان.

        العلم اللي بيتحط وما بيتصفّرش معناه إن أول جلسة في العملية بس هي اللي
        بترجّع ملفها؛ وده مش بيبان غير لما جلسة تانية تبدأ في نفس العملية.
        """
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        path = video_clean.LOCK_FILE
        remove_when_free(path)
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(path):
            time.sleep(0.05)
        self.assertTrue(os.path.exists(path), "the first deletion was not put back")
        remove_when_free(path)
        time.sleep(0.5)
        self.assertFalse(os.path.exists(path), "the second deletion came back")
        video_clean._release_session()
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        remove_when_free(path)
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(path):
            time.sleep(0.05)
        self.assertTrue(os.path.exists(path),
                        "a new session did not put its own file back after a deletion")

    def test_a_restore_that_failed_is_tried_again(self):
        """كتابة فشلت مش «رجّعناه»: المحاولة اللي بعدها لسه مسموحة.

        العلم معناه «اترجّع مرة خلاص». لو اتحط على الفرع اللي فشل، أول فشل
        (ملف مقفول، قرص بطيء، صلاحية) بيقفل الفرصة الوحيدة، والملف ما بيرجعش
        أبدًا في الجلسة - والمستخدم شاف سطر «ما قدرناش نرجّعه».
        """
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        real = video_clean._rewrite_session_file
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] == 1:
                return False              # القرص رفض المرة الأولى
            return real()

        video_clean._rewrite_session_file = flaky
        self.addCleanup(lambda: setattr(video_clean, "_rewrite_session_file", real))
        path = video_clean.LOCK_FILE
        remove_when_free(path)
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(path):
            time.sleep(0.05)
        self.assertTrue(os.path.exists(path),
                        "a restore that failed once was never tried again: the one chance "
                        "was consumed by the failure")
        self.assertGreaterEqual(calls["n"], 2, "the rewrite was never retried")

    def test_the_deletion_that_stays_is_said_once(self):
        """المسح اللي مش بيترجع لازم يتقال: مرة واحدة، مش في صمت ولا كل نبضة."""
        self._fast_beat(beat=0.05)
        lines = []
        real = video_clean.log
        video_clean.log = lambda text: lines.append(text)
        self.addCleanup(lambda: setattr(video_clean, "log", real))
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        path = video_clean.LOCK_FILE
        remove_when_free(path)
        deadline = time.time() + 5
        while time.time() < deadline and not os.path.exists(path):
            time.sleep(0.05)
        remove_when_free(path)
        time.sleep(0.5)
        said = [line for line in lines if "removed again" in line]
        self.assertEqual(1, len(said),
                         "the deletion that stayed was said %d times: %r" % (len(said), lines))

    def test_the_startup_path_does_not_wait_for_a_handle_it_cannot_free(self):
        """مسار البداية محاولة واحدة: البرنامج مايقفش عشان ملف قفل مقبضه مش بإيده.

        الانتظار هناك بيتحسّ كإن البرنامج باظ، واللي بنحمي منه ملف - فمحاولة
        واحدة، والجملة، والنبضة اللي بعدها بتحاول تاني. الانتظار المحدود بيفضل
        للمسار اللي جوه جلسة، اللي الوقوف فيه مجاني.
        """
        import errno
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        path = os.path.join(folder, "session.lock")
        open(path, "w").write("x")
        real = os.remove
        said = []
        real_log = video_clean.log
        video_clean.log = lambda text: said.append(text)
        self.addCleanup(lambda: setattr(video_clean, "log", real_log))
        flag = video_clean._SESSION_DELETE_FAILED_SAID
        real_flag = flag[0]
        self.addCleanup(lambda: flag.__setitem__(0, real_flag))
        flag[0] = False

        def never_frees(target, *a, **k):
            if os.path.abspath(str(target)) != os.path.abspath(path):
                return real(target, *a, **k)
            raise PermissionError(errno.EACCES, "in use", path)
        os.remove = never_frees
        self.addCleanup(lambda: setattr(os, "remove", real))
        started = time.time()
        self.assertFalse(video_clean._drop_session_file(path, wait=0))
        waited = time.time() - started
        self.assertLess(waited, 1.0,
                        "the startup path waited %.2fs for a handle it cannot free" % waited)
        self.assertEqual(1, len([l for l in said if "could not be removed" in l]),
                         "the startup path did not say it: %r" % (said,))

    def test_acquire_single_instance_does_not_wait_for_a_handle_it_cannot_free(self):
        """المسار اللي البرنامج بيبدأ منه مايقفش عشان ملف قفل مقبضه مش بإيده.

        الحالة اللي فوق بتقيس `wait=0` على الدالة نفسها، والحالة دي بتقيس المسار
        الحقيقي: ملف جلسة باسم pid مش عايش، و`os.remove` بيرمي `PermissionError`،
        و`acquire_single_instance` من بره بالساعة. الست نداءات اللي جوه كانت
        بتمرّر الانتظار الافتراضي، فالبداية كانت بتقف 8.02 ثانية - وده اللي
        الشخص بيحسّه إن البرنامج باظ، مش إن ملف قفل قديم على القرص.
        """
        import errno
        import subprocess
        import sys
        path = video_clean.LOCK_FILE
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        self.assertFalse(video_clean._pid_alive(child.pid),
                         "the child is still alive, so this case would test nothing")
        open(path, "w").write("%d 0 token\n" % child.pid)
        real = os.remove
        said = []
        real_log = video_clean.log
        video_clean.log = lambda text: said.append(text)
        self.addCleanup(lambda: setattr(video_clean, "log", real_log))
        flag = video_clean._SESSION_DELETE_FAILED_SAID
        real_flag = flag[0]
        self.addCleanup(lambda: flag.__setitem__(0, real_flag))
        flag[0] = False

        def never_frees(target, *a, **k):
            if os.path.abspath(str(target)) == os.path.abspath(path):
                raise PermissionError(errno.EACCES, "in use", path)
            return real(target, *a, **k)
        os.remove = never_frees
        self.addCleanup(lambda: setattr(os, "remove", real))
        started = time.time()
        self.assertFalse(video_clean.acquire_single_instance(),
                         "a session was taken while its stale file could not be removed")
        waited = time.time() - started
        self.assertLess(waited, 1.0,
                        "startup waited %.2fs for a handle it cannot free" % waited)
        self.assertEqual(1, len([l for l in said if "could not be removed" in l]),
                         "startup did not say the delete failed once: %r" % (said,))

    def test_a_second_session_says_the_delete_failure_again(self):
        """العلم بيتصفّر مع الفك: الجلسة اللي بعدها بتسمع الجملة تاني.

        تلاتة أعلام بيتصفّروا في `_release_session` وواحد لأ معناه إن الجملة
        بتتقال مرة في العملية كلها، فاللي يصطدم بيها مرتين يسمعها مرة.
        """
        flag = video_clean._SESSION_DELETE_FAILED_SAID
        real_flag = flag[0]
        self.addCleanup(lambda: flag.__setitem__(0, real_flag))
        flag[0] = True
        video_clean._release_session()
        self.assertFalse(flag[0], "the flag survived the release, so the next session stays silent")

    def test_the_product_waits_for_the_handle_and_says_it_once(self):
        """المنتج بيستنى المقبض، واللي بيفضل مفتوح بيتقال مرة واحدة.

        `_drop_session_file` كان بيمسح في `except` عريض: على ويندوز السباق مع
        النبضة كان بيسيب الملف مكانه في صمت. القفل اللي بيفضل بعد خروج نظيف
        بيسيب البرنامج مقفول على الشخص، فالفشل لازم يتقال - مرة واحدة، زي جملة
        الرجوع الفاشل اللي جنبها.
        """
        import errno
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        path = os.path.join(folder, "session.lock")
        real = os.remove
        said = []
        real_log = video_clean.log
        video_clean.log = lambda text: said.append(text)
        self.addCleanup(lambda: setattr(video_clean, "log", real_log))
        flag = getattr(video_clean, "_SESSION_DELETE_FAILED_SAID", None)
        if flag is not None:
            real_flag = flag[0]
            self.addCleanup(lambda: flag.__setitem__(0, real_flag))
            flag[0] = False

        # 1) المقبض بيتفك بعد محاولتين: المسح بينجح وما بيتقالش حاجة
        open(path, "w").write("x")
        tries = []
        def frees_after_two(target, *a, **k):
            if os.path.abspath(str(target)) != os.path.abspath(path):
                return real(target, *a, **k)
            tries.append(1)
            if len(tries) < 3:
                raise PermissionError(errno.EACCES, "in use", path)
            return real(target, *a, **k)
        os.remove = frees_after_two
        self.addCleanup(lambda: setattr(os, "remove", real))
        self.assertTrue(video_clean._drop_session_file(path))
        self.assertFalse(os.path.exists(path))
        self.assertEqual([], said, "a delete that landed still said something: %r" % (said,))

        # 2) المقبض ما بيتفكش: المسح بيرجع False والجملة بتتقال مرة واحدة
        open(path, "w").write("x")
        def never_frees(target, *a, **k):
            if os.path.abspath(str(target)) != os.path.abspath(path):
                return real(target, *a, **k)
            raise PermissionError(errno.EACCES, "in use", path)
        os.remove = never_frees
        old_wait = getattr(video_clean, "SESSION_DELETE_WAIT", None)
        video_clean.SESSION_DELETE_WAIT = 0.1
        self.addCleanup(lambda: setattr(video_clean, "SESSION_DELETE_WAIT", old_wait))
        self.assertFalse(video_clean._drop_session_file(path))
        video_clean._drop_session_file(path)
        said_once = [line for line in said if "could not be removed" in line]
        self.assertEqual(1, len(said_once),
                         "the delete that never landed was said %d times: %r" % (len(said_once), said))

    def test_a_delete_that_hits_an_open_handle_is_tried_again(self):
        """المسح اللي بيصطدم بمقبض مفتوح بيتعاد، واللي بيفضل مفتوح بيرفع.

        ويندوز بيرجع `WinError 32` لملف مفتوح، والنبضة بتفتح ملف الجلسة كل
        نبضة. من غير إعادة المحاولة، السباق بيطلع استثناءً في الحالة بدل ما
        يكون اختبارًا للسلوك. والطرف التاني مهم برضه: إعادة محاولة بتسكت عن
        ملف ما اتشالش بتخلي الحالة تعدي على ملف لسه موجود.
        """
        import errno
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        path = os.path.join(folder, "session.lock")
        open(path, "w").write("x")
        real = os.remove
        attempts = []

        def open_handle_then_free(target, *a, **k):
            if os.path.abspath(str(target)) != os.path.abspath(path):
                return real(target, *a, **k)
            attempts.append(1)
            if len(attempts) < 3:
                raise PermissionError(errno.EACCES, "The process cannot access the file", path)
            return real(target, *a, **k)

        os.remove = open_handle_then_free
        self.addCleanup(lambda: setattr(os, "remove", real))
        remove_when_free(path)
        self.assertFalse(os.path.exists(path), "the delete never landed")
        self.assertEqual(3, len(attempts), "the retry did not wait for the handle: %r" % (attempts,))

    def test_a_delete_that_never_lands_raises_instead_of_going_quiet(self):
        """ملف مقبضه مفتوح للأبد: إعادة المحاولة بترفع، مش بتسكت."""
        import errno
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder, True)
        path = os.path.join(folder, "session.lock")
        open(path, "w").write("x")
        real = os.remove

        def always_open(target, *a, **k):
            if os.path.abspath(str(target)) != os.path.abspath(path):
                return real(target, *a, **k)
            raise PermissionError(errno.EACCES, "The process cannot access the file", path)

        os.remove = always_open
        self.addCleanup(lambda: setattr(os, "remove", real))
        with self.assertRaises(PermissionError):
            remove_when_free(path, timeout=0.1)

    def test_a_slow_beat_does_not_put_the_file_back_after_a_clean_exit(self):
        """جسم النبضة بيتأخر (قرص بطيء) والفك بيحصل في النص: الملف ما يرجعش.

        `_release_session` بيوقف النبض بـjoin، ومهلة الإيقاف خمس ثواني. نبضة
        جسمها أطول من كده كانت بتكمّل بعد ما الملف اتشال، فترجّعه - وقفل شبح
        بيسيب البرنامج مقفول على المستخدم.
        """
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        real = video_clean._rewrite_session_file
        entered = threading.Event()
        finish = threading.Event()

        def slow():
            entered.set()
            finish.wait(30)              # القرص بياخد وقته: مجلد على OneDrive
            return real()

        video_clean._rewrite_session_file = slow
        self.addCleanup(lambda: setattr(video_clean, "_rewrite_session_file", real))
        self.addCleanup(finish.set)
        remove_when_free(video_clean.LOCK_FILE)
        self.assertTrue(entered.wait(10), "the beat never entered the rewrite")
        started = time.time()
        video_clean._release_session()   # الفك بيرجع والجسم لسه جوّه
        waited = time.time() - started
        thread = video_clean._HEARTBEAT_THREAD[0]
        self.assertIsNotNone(thread, "the release forgot the thread it had to wait for")
        self.assertTrue(thread.is_alive(),
                        "the release waited for the stalled beat - the case no longer "
                        "measures the window")
        self.assertGreaterEqual(waited, 4.0,
                                "the release returned before the five-second finish "
                                "timeout - the beat was not stalled inside the window")
        self.assertLess(waited, 15.0,
                        "the release took far longer than the finish timeout")
        finish.set()
        thread.join(10)
        self.assertFalse(os.path.exists(video_clean.LOCK_FILE),
                         "a beat that was still running put the file back after a clean exit")

    def test_an_unreadable_file_is_left_alone(self):
        """ملف مش مقروء ≠ ملف مش موجود: بايتاته وحالته ما يتغيّروش، والجلسة تفضل بتاعتنا."""
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        with open(video_clean.LOCK_FILE, "rb") as handle:
            before = handle.read()
        mode = os.stat(video_clean.LOCK_FILE).st_mode
        os.chmod(video_clean.LOCK_FILE, 0)
        self.addCleanup(os.chmod, video_clean.LOCK_FILE, mode)
        time.sleep(0.3)
        os.chmod(video_clean.LOCK_FILE, mode)
        with open(video_clean.LOCK_FILE, "rb") as handle:
            self.assertEqual(before, handle.read(),
                             "the holder rewrote a file it could not read")
        self.assertFalse(video_clean._SESSION_LOST[0],
                         "the holder stood down on an unreadable file")

    def test_the_put_back_goes_to_the_path_the_session_was_taken_on(self):
        """الجلسة بتملك مسار، مش LOCK_FILE: مسار بيتغيّر بعد الحجز ما يتلمسش.

        النبض كان بيقرا LOCK_FILE كل نبضة، فلو المسار اتغيّر بعد الحجز بيعمل ملف
        على المسار الجديد بمعلومات العملية الحية من غير ما يحجز عليه - نفس غلطة
        الملكية بلبس تاني.
        """
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        taken = video_clean.LOCK_FILE
        with open(taken, "rb") as handle:
            before = handle.read()
        other = os.path.join(self.home, "other.lock")
        video_clean.LOCK_FILE = other
        self.addCleanup(lambda: setattr(video_clean, "LOCK_FILE", taken))
        time.sleep(0.3)                  # نبضتين
        self.assertFalse(os.path.exists(other),
                         "the heartbeat made a file at a path it never took")
        with open(taken, "rb") as handle:
            self.assertEqual(before, handle.read())
        remove_when_free(taken)
        time.sleep(0.3)                  # نبضتين: الملف اللي اتاخد هو اللي يرجع
        self.assertTrue(os.path.exists(taken),
                        "the holder did not put back the path it took")
        self.assertFalse(os.path.exists(other),
                         "the put-back landed on the changed path")
        self.assertEqual(os.getpid(), video_clean._session_file_pid(taken))

    def test_a_foreign_pid_at_the_changed_path_does_not_stand_the_holder_down(self):
        """النبض بيقرأ ويلمس المسار اللي الجلسة اتاخدت عليه، مش LOCK_FILE.

        لو المسار اتغيّر وفيه pid غريب، الصاحب كان بيقف على ملف ما خدوش أصلًا -
        ويسيب الجلسة لصاحب الـpid الغريب اللي مالوش علاقة.
        """
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        self.addCleanup(video_clean._release_session)
        taken = video_clean.LOCK_FILE
        sleeper = self._sleeping_pid()
        other = os.path.join(self.home, "other.lock")
        with open(other, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        video_clean.LOCK_FILE = other
        self.addCleanup(lambda: setattr(video_clean, "LOCK_FILE", taken))
        time.sleep(0.3)
        self.assertFalse(video_clean._SESSION_LOST[0],
                         "the holder stood down on a file it never took")
        first = os.path.getmtime(taken)
        time.sleep(0.3)
        self.assertGreater(os.path.getmtime(taken), first,
                           "the holder stopped touching the path it took")
        self.assertEqual(os.getpid(), video_clean._session_file_pid(taken))

    def test_the_rewrite_cannot_truncate_a_file_that_appeared_after_the_read(self):
        """الملف ظهر بين القراءة والفتح: الإنشاء ما بيوقعش عليه. القراءة شافت المسار
        فاضي، والملف بقى باسم نسخة تانية قبل الفتح - O_TRUNC كانت بتمسح سطرها."""
        other = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(other.pid))
        video_clean._SESSION_HELD[0] = True
        self.addCleanup(lambda: video_clean._SESSION_HELD.__setitem__(0, False))
        real_pid = video_clean._session_file_pid
        video_clean._session_file_pid = lambda: 0
        self.addCleanup(lambda: setattr(video_clean, "_session_file_pid", real_pid))
        self.assertFalse(video_clean._rewrite_session_file(),
                         "the holder wrote over a file that appeared after the read")
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(other.pid, int(handle.read().split()[0]))

    def test_the_rewrite_does_not_overwrite_a_copy_that_took_the_session(self):
        """نسخة تانية خدت الملف في الشباك بين الشوفة والكتابة: ما بنكتبش فوقها."""
        other = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(other.pid))
        video_clean._SESSION_HELD[0] = True
        self.addCleanup(lambda: video_clean._SESSION_HELD.__setitem__(0, False))
        self.assertFalse(video_clean._rewrite_session_file(),
                         "the holder wrote over a file that names another copy")
        with open(video_clean.LOCK_FILE, encoding="utf-8") as handle:
            self.assertEqual(other.pid, int(handle.read().split()[0]))

    def test_a_released_session_is_not_put_back(self):
        """بعد الفك الملف ما يرجعش: نبضة في النص ما تسيبش قفل شبح."""
        self._fast_beat(beat=0.05)
        self.assertTrue(video_clean.acquire_single_instance())
        video_clean._release_session()
        time.sleep(0.4)
        self.assertFalse(os.path.exists(video_clean.LOCK_FILE),
                         "a released session left its file behind")

    def test_no_termination_path_is_left(self):
        """مفيش مسار بيقفل نسخة تانية: الدالة القديمة اتشالت خلاص."""
        self.assertFalse(hasattr(video_clean, "_kill_pid"))

    # ---------------------------------------------------------------- الخروج
    def test_release_lock_removes_our_own_file(self):
        """الخروج بيفك القفل بنفسه: atexit مش بيشتغل على os._exit."""
        self.assertTrue(video_clean.acquire_single_instance())
        self.assertTrue(video_clean.release_lock())
        self.assertFalse(os.path.exists(video_clean.LOCK_FILE),
                         "the lock file survived a release")

    def test_release_lock_reports_on_the_path_the_session_was_taken_on(self):
        """اللي بيفك هو اللي بيرد: نفس المسار، مش LOCK_FILE اللي ممكن يكون اتغيّر."""
        self.assertTrue(video_clean.acquire_single_instance())
        taken = video_clean.LOCK_FILE
        other = os.path.join(self.home, "other.lock")
        video_clean.LOCK_FILE = other
        self.addCleanup(lambda: setattr(video_clean, "LOCK_FILE", taken))
        self.assertTrue(video_clean.release_lock(),
                        "the release acted on the taken path and reported on another")
        self.assertFalse(os.path.exists(taken), "the lock file survived a release")

    def test_release_lock_leaves_another_copys_file_alone(self):
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(sleeper.pid))
        self.assertFalse(video_clean.release_lock())
        self.assertTrue(os.path.exists(video_clean.LOCK_FILE),
                        "a copy removed a lock that was not its own")

    def test_stop_child_cuts_the_running_command(self):
        """قطع الأمر الجاري: ده اللي بيخلي الخروج ما يستناش خطوة طويلة."""
        stopped = []

        class Proc(object):
            def terminate(self):
                stopped.append("terminate")

        self.assertTrue(video_clean.stop_child({"cancel": None, "proc": Proc()}))
        self.assertEqual(["terminate"], stopped)
        self.assertFalse(video_clean.stop_child({"cancel": None, "proc": None}))

    def test_a_wedged_holder_does_not_lock_him_out(self):
        """نسخة عايشة ومتجمّدة: ملفها ما اتلمسش من SESSION_STALE_SECONDS ومحدش بيرد.

        ده الشكل اللي المستخدم بيسميه «نسخة شبح»: العملية موجودة، النافذة مش
        موجودة، والقفل بيمنع الفتح للأبد. صاحب الجلسة بيمسح الملف كل نبضة،
        فالعمر هو الدليل إن النبض وقف.
        """
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("%d %s" % (sleeper.pid,
                                    video_clean._process_start_marker(sleeper.pid)))
        self._age_the_file(200)
        self.assertTrue(video_clean.acquire_single_instance())

    def test_a_live_holder_with_a_fresh_file_still_blocks(self):
        """نفس الحالة بس الملف لسه طازج: النبض شغال، فالنسخة شغالة - بنرفض."""
        sleeper = self._sleeping_pid()
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("%d %s" % (sleeper.pid,
                                    video_clean._process_start_marker(sleeper.pid)))
        self.assertFalse(video_clean.acquire_single_instance())


if __name__ == "__main__":
    unittest.main()


class OneHeartbeatTest(unittest.TestCase):
    """نبض واحد للعملية، ومفيش نبض بيفضل شغال بعد ما الجلسة تتقفل.

    العيب اللي الاختبارات دي بتحرسه: كل نداء حجز كان بيفتح خيط نبض جديد وما
    بيقفلوش. الشارد اللي بيشغّل كذا ملف بيحرق فيديو في نفس العملية كان بيخلص
    بستة خيوط نايمة بتشتغل وهي بتتقفل، والعملية بتقع على ويندوز بفساد في
    الـheap (0xc0000374) من غير أي استثناء - الشارد التاني مات كده مرتين.
    """

    NAME = "subflow-session-heartbeat"

    def setUp(self):
        video_clean._stop_heartbeat()
        self.addCleanup(video_clean._stop_heartbeat)

    def beats(self):
        return [t for t in threading.enumerate()
                if t.name == self.NAME and t.is_alive()]

    def test_two_burns_in_one_process_keep_exactly_one_heartbeat(self):
        video_clean._start_heartbeat()
        video_clean._start_heartbeat()
        self.assertEqual(len(self.beats()), 1,
                         "a second claim must reuse the running heartbeat, not start another")

    def test_teardown_stops_the_heartbeat_and_waits_for_it(self):
        video_clean._start_heartbeat()
        self.assertTrue(video_clean._stop_heartbeat(),
                        "the heartbeat has to be gone before the process exits")
        self.assertEqual(self.beats(), [],
                         "no heartbeat thread may survive the session teardown")


class ListenerAuthenticationTests(unittest.TestCase):
    """بورت القفل بيثبت مين بيتكلم: توكن الجلسة هو الباب.

    العيب اللي المجموعة دي بتمسكه: البورت كان بياخد «subflow open [...]» من أي
    عملية محلية ويدفع لحد 32 مسار للطابور، وأي عملية ماسكة البورت كانت ترد
    «subflow <pid>» وتخلي النسخة الجديدة تفتح. الاختبارات هنا بتشتغل على
    مستمع حقيقي في نفس العملية وعلى بورت عشوائي، وبتتكلم معاه بسوكيت زي أي
    عملية تانية - نفس الباب اللي العملية الغريبة بتدخل منه.
    """

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.saved = (video_clean.LOCK_FILE, video_clean.LOCK_PORTS)
        video_clean.LOCK_FILE = os.path.join(self.folder, "session.lock")
        video_clean.take_open_paths()
        self.addCleanup(self._restore)
        self._write_session()
        self.sock = video_clean._bind_lock(0)
        video_clean._answer_probes(self.sock)
        self.port = self.sock.getsockname()[1]
        video_clean.LOCK_PORTS = (self.port,)

    def _restore(self):
        try:
            self.sock.close()
        except Exception:
            pass
        video_clean.take_open_paths()
        (video_clean.LOCK_FILE, video_clean.LOCK_PORTS) = self.saved

    def _write_session(self, pid=None, token=None):
        with open(video_clean.LOCK_FILE, "w", encoding="utf-8") as handle:
            handle.write("%d %s %s" % (os.getpid() if pid is None else pid, "1",
                                       video_clean.session_token() if token is None
                                       else token))

    def _say(self, line, expect=128):
        probe = socket.create_connection(("127.0.0.1", self.port), timeout=2)
        try:
            probe.settimeout(2)
            probe.sendall(line)
            return probe.recv(expect).decode("ascii", "ignore").strip()
        finally:
            probe.close()

    def _signed_open(self, paths, token=None):
        payload = json.dumps(paths)
        nonce = "n0nce"
        mac = video_clean._mac("open %s %s" % (nonce, payload),
                               video_clean.session_token() if token is None else token)
        return ("subflow open %s %s %s\n" % (nonce, mac, payload)).encode("utf-8")

    def test_an_open_without_the_token_never_reaches_the_queue(self):
        """الطلب القديم، من عملية محلية: مرفوض، والطابور فاضي."""
        reply = self._say(b'subflow open ["C:\\\\x\\\\evil.mp4"]\n')
        self.assertIn("ignored unauthenticated", reply)
        self.assertNotIn("took", reply)
        self.assertEqual([], video_clean.take_open_paths(),
                         "an unauthenticated request put paths in the queue")

    def test_an_open_signed_with_the_session_token_is_taken(self):
        """النسخة اللي معاها التوكن (من ملف الجلسة) لسه بتسلّم عادي."""
        paths = [r"C:\x\a.mp4", r"C:\x\b.srt"]
        reply = self._say(self._signed_open(paths))
        self.assertIn("took 2", reply)
        self.assertEqual(paths, video_clean.take_open_paths(),
                         "a signed request did not reach the queue")

    def test_a_session_file_from_an_earlier_session_does_not_work(self):
        """التوكن بيموت مع الجلسة: ملف جلسة قديم ما بيسلّمش لحاجة جديدة.

        المستمع شغال بتوكن الجلسة دي، والملف اللي بيروح للنسخة اللي بعدها
        بيحمل توكن الجلسة اللي كتبته. ملف قديم بتوكن جلسة سابقة بيتبعت
        ويتترفض - فالملف القديم مش مفتاح.
        """
        self._write_session(token="token-from-an-earlier-session")
        self.assertFalse(video_clean.open_in_running_copy([r"C:\x\a.mp4"], wait=0),
                         "a request signed with an old session's token was accepted")
        self.assertEqual([], video_clean.take_open_paths())

    def test_a_probe_does_not_leak_the_token(self):
        """سؤال عادي بيرد بالـpid وبإثبات، والتوكن نفسه ما بيمشيش على السلك."""
        reply = self._say(b"subflow? n0nce\n")
        token = video_clean.session_token()
        self.assertTrue(reply.startswith("subflow "), reply)
        self.assertNotIn(token, reply, "the session token went over the socket")
        self.assertIn(video_clean._mac("probe n0nce", token), reply)

    def test_a_foreign_process_on_the_port_is_not_a_live_copy(self):
        """عملية تانية ماسكة البورت وبترد «subflow <pid>»: مش دليل حياة."""
        self._write_session(pid=os.getpid())
        fake = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        fake.bind(("127.0.0.1", 0))
        fake.listen(2)
        port = fake.getsockname()[1]
        video_clean.LOCK_PORTS = (port,)
        self.addCleanup(fake.close)

        def answer():
            try:
                connection, _ = fake.accept()
                connection.settimeout(1.0)
                connection.recv(128)
                connection.sendall(b"subflow 4242 took 1 deadbeef\n")
                connection.close()
            except Exception:
                pass

        threading.Thread(target=answer, daemon=True).start()
        self.assertFalse(video_clean._probe_lock(port).get("alive"),
                         "a reply with no matching MAC was accepted as a live copy")
        self.assertEqual(0, video_clean._live_subflow_pid())

    def test_a_foreign_took_does_not_take_the_files(self):
        """«took» من عملية تانية ما بتاخدش الملفات: الحارس على جهة العميل.

        `_try_open_ports` بيرفض «took» الـMAC بتاعه مش مطابق للـnonce اللي
        بعتناه، ومحدش كان بيقيس الحارس ده: الاختبار اللي فوق بيقيس `_probe_lock`،
        وده مسار تاني. من غيره، أي عملية محلية ترد «took» كانت بتخلي النسخة دي
        تقفل وتسيب الملف في الطابور بتاعها.
        """
        self._write_session(pid=os.getpid())
        fake = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        fake.bind(("127.0.0.1", 0))
        fake.listen(4)
        port = fake.getsockname()[1]
        video_clean.LOCK_PORTS = (port,)
        self.addCleanup(fake.close)

        def answer():
            while True:
                try:
                    connection, _ = fake.accept()
                except Exception:
                    return
                try:
                    connection.settimeout(1.0)
                    connection.recv(128)
                    connection.sendall(b"subflow 4242 took 1 deadbeef\n")
                except Exception:
                    pass
                finally:
                    try:
                        connection.close()
                    except Exception:
                        pass

        threading.Thread(target=answer, daemon=True).start()
        while video_clean.take_open_paths():
            pass
        handed = video_clean.open_in_running_copy(["clip.srt"], timeout=0.5, wait=0.0)
        self.assertFalse(handed,
                         "a 'took' with no matching MAC was accepted as a handoff")
        self.assertEqual([], video_clean.take_open_paths(),
                         "the files were handed to a process that did not prove it "
                         "was the running copy")

    def test_a_session_file_whose_process_is_gone_is_not_probed(self):
        """ملف باسم عملية ميتة مش جلسة: مفيش سؤال بورت أصلًا."""
        self._write_session(pid=999999)
        fake = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        fake.bind(("127.0.0.1", 0))
        fake.listen(2)
        port = fake.getsockname()[1]
        video_clean.LOCK_PORTS = (port,)
        self.addCleanup(fake.close)
        accepted = []

        def answer():
            try:
                connection, _ = fake.accept()
                accepted.append(True)
                connection.close()
            except Exception:
                pass

        threading.Thread(target=answer, daemon=True).start()
        self.assertEqual(0, video_clean._live_subflow_pid())
        time.sleep(0.2)
        self.assertEqual([], accepted,
                         "a session file naming a dead process was still probed")
