# -*- coding: utf-8 -*-
"""The runner's own stop reaches the tree it started, and says so when it cannot.

`tests/test_childproc_scope.py` drives `childproc.Scope` directly, so the case
that was missing is the one on `_run_cmd`'s own kill path: the parent exits
first, the grandchild is still running, and the stop has to reach it through the
identity recorded at spawn. The second case is the other half of the same
promise - when the kill cannot be done, the runner logs it and raises instead of
returning as if the tree had stopped.
"""
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))

import tkstub  # noqa: E402

tkstub.install()

import childproc  # noqa: E402
import video_clean as vc  # noqa: E402

# الأب بيطلّع ابن، بيسجّل رقمه، وبيموت. ده الشكل اللي ffmpeg بيعمله: الأب بيخلص
# والـencoder اللي طلّعه بيفضل شغال - ولو الهوية ما اتسجلتش وقت الولادة، القتل
# بيحصل بعد ما الأب مات ومش بيلاقي حاجة.
PARENT_EXITS_FIRST = (
    "import subprocess, sys\n"
    "kid = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'],\n"
    "                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
    "open(sys.argv[1], 'w').write(str(kid.pid))\n"
    "sys.exit(0)\n"
)


# القارئ اللي بيسأل «العملية لسه شغالة؟» موجود في الشجرة مرة واحدة بالفعل،
# وبيفرّق ويندوز: `tasklist` هناك، و`/proc` هنا. النسخة المحلية كانت بتسأل
# `os.kill(pid, 0)` و`/proc` على كل حال - على ويندوز مفيش `/proc`، فالقارئ
# كان بيرجع False لأي رقم، و`os.kill` نفسه بيقتل العملية اللي بيسأل عنها.
# فالحالة كانت بتفشل في فرضها على ويندوز، وأسوأ من كده كانت بتقتل اللي بتقيسه.
from test_a_command_cannot_run_forever import alive as _alive  # noqa: E402


def _wait_alive(pid, seconds=10.0):
    """بيستنى العملية تبان حية، وبيقول إنه شافها.

    على ويندوز العملية اللي لسه بتتولّد ما بتبانش في `tasklist` في نفس اللحظة،
    فالحالة كانت بتفشل في فرضها هي - مش في القتل اللي بتقيسه. اللي يهم إنها
    اتشافت حية مرة واحدة: من غير كده الحالة ممكن تعدّي لأن العملية ماتت لوحدها.
    """
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _alive(pid):
            return True
        time.sleep(0.2)
    return False


def _wait_gone(pid, seconds=10.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.2)
    return False


class RunnerKillTests(unittest.TestCase):
    def setUp(self):
        self._log = vc.log
        self.lines = []
        vc.log = self.lines.append

    def tearDown(self):
        vc.log = self._log

    def test_the_stop_reaches_the_grandchild_after_the_parent_has_gone(self):
        pidfile = os.path.join(self._dir(), "grandchild.pid")
        holder = {}
        cmd = [sys.executable, "-c", PARENT_EXITS_FIRST, pidfile]
        vc._run_cmd(cmd, None, None, None, None, 1, 0, None, holder, 0)
        proc = holder["proc"]
        with open(pidfile) as handle:
            grandchild = int(handle.read().strip())
        self.assertTrue(_wait_gone(proc.pid), "the parent never exited, so this is not the case")
        # بتتشاف حية الأول، وبعدين تتقتل: الحالة اللي بتعدّي لأن العملية ماتت
        # لوحدها مش حالة على القتل.
        self.assertTrue(_wait_alive(grandchild),
                        "the grandchild never appeared, so this case proves nothing about "
                        "the stop")
        vc._kill_or_say(proc)
        self.assertTrue(_wait_gone(grandchild),
                        "the grandchild survived the runner's stop: the stop killed nothing "
                        "it could not find, and the processor keeps burning after the app "
                        "says the work stopped")

    def test_a_kill_that_cannot_be_done_is_logged_and_raised(self):
        # عملية اتولدت من غير `childproc.spawn`: مفيش هوية مسجّلة، فالق Kill
        # مش ممكن. النداء لازم يقولها ويرفع، مش يرجع كأن الشجرة ماتت.
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            with self.assertRaises(childproc.KillFailed):
                vc._kill_or_say(proc)
            said = [line for line in self.lines
                    if "Kill failed, the tree may still be running" in line]
            self.assertTrue(said, "the failed kill was swallowed: the log says %r" % (self.lines,))
        finally:
            proc.kill()
            proc.wait()

    def _dir(self):
        import tempfile
        path = tempfile.mkdtemp(prefix="runner-kill-")
        self.addCleanup(lambda: __import__("shutil").rmtree(path, ignore_errors=True))
        return path


if __name__ == "__main__":
    unittest.main()
