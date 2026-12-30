# -*- coding: utf-8 -*-
"""الأمر اللي شغّله التطبيق بيتقتل بشجرته، حتى لو الأب مات الأول.

العيب اللي الملف ده اتكتب عشانه: `video_clean._run_cmd` بيعمل `Popen` بنفسه
وبيحط العملية في مجموعة (`start_new_session`)، و`_end_process` بيحل المجموعة
وقت القتل بـ`os.getpgid(proc.pid)`. لو الأب مات قبل القتل - وده بيحصل في
التشغيل الحقيقي: ffmpeg بيخرج ويسيب encoder - التحليل بيرمي
ProcessLookupError، والرمي مبلوع، والشجرة بتفضل عايشة والبروسيسور بيتحرق
والشخص فاكر الشغل وقف.

المالك (`childproc`) عنده العلاج كله: `remember_group` بيسجّل الهوية وقت
الولادة، و`kill_tree` بيقتل بالهوية المسجّلة، و`KillFailed` بيتقال لما مفيش
هوية - مش بينجح وهو مش قاتل. الملف ده بيسأل السؤال اللي الشخص بيشوفه: الأب
مات، والحفيد لسه شغال، والقتل لازم يوصله.
"""
import builtins
import os
import subprocess
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import video_clean as vc  # noqa: E402

# أب بيطلّع حفيد بيعيش، بيطبع الـpid بتاعه، وبعدين بيخرج على طول. الأب ميت
# والحفيد حي: دي الحالة اللي `os.getpgid(proc.pid)` بتفشل فيها.
PARENT = (
    "import subprocess, sys\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
    "print(child.pid, flush=True)\n"
)


def alive(pid):
    """حي فعلًا، مش زومبي: العملية اللي اتقتلت ومحدش استلمها بترد على الإشارة
    صفر وهي ميتة، والحكم على الشجرة لازم يفرّق بين الاتنين.

    وعلى ويندوز السؤال بيتسأل بـ`tasklist`، مش بإشارة: `os.kill` هناك بيقتل
    العملية بدل ما يسأل عنها، فالمسبار نفسه كان بيقتل الشاهد. الشكل ده متاخد
    من `tests/test_childproc_scope.py`، اللي بيسأل السؤال ده من الأول.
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
        with open("/proc/%d/stat" % pid, encoding="utf-8", errors="replace") as handle:
            state = handle.read().rsplit(")", 1)[1].split()[0]
        return state != "Z"
    except OSError:
        return False


def gone(pid, seconds=5.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if not alive(pid):
            return True
        time.sleep(0.1)
    return not alive(pid)


class TheCommandIsKilledAsATree(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.pids = []

    def tearDown(self):
        for pid in self.pids:
            try:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                                   capture_output=True)
                else:
                    os.kill(pid, 9)
            except Exception:
                pass

    def test_a_grandchild_outlives_its_parent_until_the_kill_reaches_it(self):
        holder = {}
        vc._run_cmd([sys.executable, "-c", PARENT], None, None,
                    self.seen.append, None, 0.1, 20, None, holder, 20)
        line = ""
        for text in self.seen:
            for part in str(text).split():
                if part.strip().isdigit():
                    line = part.strip()
        self.assertTrue(line, "the parent never reported its child: %r" % (self.seen,))
        grandchild = int(line)
        self.pids.append(grandchild)
        self.assertTrue(alive(grandchild), "the grandchild never started")
        proc = holder.get("proc")
        self.assertIsNotNone(proc, "the command did not leave a process to kill")
        # الأب خرج: القتل دلوقتي لازم يمشي على الهوية المسجّلة، مش على حل جديد.
        vc._end_process(proc)
        self.assertTrue(gone(grandchild),
                        "the grandchild survived the kill: the parent had already "
                        "exited, so the group was looked up at kill time and the "
                        "failure was swallowed")

    def test_a_process_with_no_recorded_group_says_so_instead_of_pretending(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.pids.append(proc.pid)
        try:
            with self.assertRaises(Exception) as caught:
                vc._end_process(proc)
            self.assertIn("recorded", str(caught.exception).lower(),
                          "the failure does not say the group was never recorded: %s"
                          % caught.exception)
        finally:
            proc.kill()
            proc.wait(5)


class TheLivenessProbeAnswersOnBothPlatforms(unittest.TestCase):
    """المسبار اللي بيسأل «العملية لسه عايشة؟» لازم يكون جدير بالثقة على
    المنصتين، وإلا الحكم على الشجرة بيبقى حكم على حاجة تانية. الحالة دي بتقع
    لو الفرع الويندوزي اتشال: العملية اللي ملهاش وجود بترجع False من مسار
    الإشارة، والحالة بتطلب True من مسار `tasklist`."""

    def test_the_windows_probe_asks_tasklist_instead_of_signalling(self):
        calls = []

        class _Ran(object):
            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(argv, **kwargs):
            calls.append(list(argv))
            return _Ran("cmd.exe  %d  Console  1  3,204 K\n" % pid)

        # رقم أعلى من أي pid ممكن: مسار الإشارة بيقول مش عايشة، فالحالة بتفشل
        # لو الفرع الويندوزي اتشال.
        pid = 2147483632

        def refuse(*args, **kwargs):
            raise AssertionError("the Windows probe used a POSIX-only path: %r"
                                 % (args,))

        real_name, real_run = os.name, subprocess.run
        real_kill, real_open = os.kill, builtins.open
        try:
            os.name, subprocess.run = "nt", fake_run
            # مسار ويندوز ما يلمسش لا إشارة ولا `/proc`: الاتنين مش موجودين هناك.
            os.kill, builtins.open = refuse, refuse
            self.assertTrue(alive(pid),
                            "the Windows probe did not ask the system whether pid %d "
                            "is alive, so the tree verdict is judged by a call that "
                            "kills the witness on Windows" % pid)
        finally:
            os.name, subprocess.run = real_name, real_run
            os.kill, builtins.open = real_kill, real_open
        self.assertEqual(calls[0][:4],
                         ["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                         "the Windows probe does not ask tasklist for this pid: %r"
                         % (calls,))
        self.assertFalse(alive(pid),
                         "the probe reports a pid that cannot exist as alive on POSIX")


if __name__ == "__main__":
    unittest.main()
