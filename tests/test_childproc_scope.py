# -*- coding: utf-8 -*-
"""The owner of a child process: it sets the group, and the stop kills the group.

The defect these tests exist for is not bookkeeping. A child spawned without
its own process group cannot be killed as a tree on POSIX: `terminate()` on the
parent leaves the grandchild running, the app says the work stopped, and the
processor keeps burning. So the tests spawn a real grandchild and ask whether
it is still there after the scope stops.
"""
import ctypes
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import childproc  # noqa: E402

# الأب بيطلّع ابن، وبيطبع رقمه، وبيفضل عايش: ده الشكل اللي ffmpeg وdemucs
# بيعملوه - عملية بتطلّع عملية تانية.
PARENT = (
    "import subprocess, sys, time\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
    "print(child.pid, flush=True)\n"
    "time.sleep(120)\n"
)


def _alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                             capture_output=True, text=True)
        return str(pid) in (out.stdout or "")
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # العملية اللي بقت زومبي مش شغالة: الـpid لسه محجوز بس مفيش تنفيذ. في
    # حاوية مافيهاش init بيعيد الالتقاط، الزومبي بيفضل موجود، فالسؤال الحقيقي
    # هو «بتشتغل؟» مش «الرقم موجود؟».
    try:
        with open("/proc/%d/stat" % pid, "r") as handle:
            state = handle.read().split(") ", 1)[1].split(" ", 1)[0]
    except (OSError, IndexError):
        return False
    return state != "Z"


def _wait_gone(pid, seconds=10.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.2)
    return False


class ScopeTests(unittest.TestCase):
    def test_the_stop_kills_the_grandchild_too(self):
        scope = childproc.Scope()
        proc = scope.spawn([sys.executable, "-c", PARENT], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        line = proc.stdout.readline().strip()
        self.assertTrue(line.isdigit(), "the child did not report its own child: %r" % line)
        grandchild = int(line)
        self.assertTrue(_alive(grandchild), "the grandchild never started")
        scope.stop()
        self.assertTrue(_wait_gone(proc.pid), "the parent survived the stop")
        self.assertTrue(_wait_gone(grandchild),
                        "the grandchild survived the stop: the stop killed the parent "
                        "and left the tree, which is the defect")

    def test_a_scope_that_stopped_reports_nothing_alive(self):
        scope = childproc.Scope()
        proc = scope.spawn([sys.executable, "-c", "import time; time.sleep(60)"])
        self.assertTrue(scope.alive())
        scope.stop()
        self.assertFalse(scope.alive(), "a stopped scope still reports work")
        self.assertTrue(_wait_gone(proc.pid))

    def test_a_second_scope_is_not_touched_by_the_first_stop(self):
        # السكوب مش سجل عام: إلغاء تشغيل قديم ما بيموّتش تشغيل جديد.
        old, new = childproc.Scope(), childproc.Scope()
        first = old.spawn([sys.executable, "-c", "import time; time.sleep(60)"])
        second = new.spawn([sys.executable, "-c", "import time; time.sleep(60)"])
        old.stop()
        try:
            self.assertTrue(_wait_gone(first.pid))
            self.assertTrue(_alive(second.pid),
                            "stopping one scope killed another scope's child")
        finally:
            new.stop()

    def test_the_spawn_sets_its_own_process_group(self):
        """المجموعة بتتحط عند الولادة، وكل نظام ليه الدليل بتاعه.

        على POSIX الدليل إن الـpgid بتاع الطفل هو رقمه هو. على ويندوز مفيش
        مجموعات بنفس الشكل، فالدليل هو إن العلامة اللي `taskkill /T` بيحتاجها
        بتتعدّى فعلًا - والعملية اللي اتولدت بتتنضف في الحالتين.
        """
        scope = childproc.Scope()
        proc = scope.spawn([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            if childproc.WINDOWS:
                flags = childproc.spawn_kwargs()["creationflags"]
                self.assertTrue(flags & childproc.NEW_GROUP,
                                "the child was spawned without its own process group, "
                                "so taskkill /T has no tree to walk")
            else:
                self.assertEqual(proc.pid, os.getpgid(proc.pid),
                                 "the child was left in the parent's group, so it "
                                 "cannot be killed as a tree")
        finally:
            scope.stop()


class TheKillLeavesNothingUnreaped(unittest.TestCase):
    """القتل بيخلص بنفس الطريقة على المنصتين: العملية ماتت، والـPopen اتعمل
    له reap. من غير الـreap، اللي ماسك العملية بيفضل شايفها شغالة - وده اللي
    شرده الأول: `run_cmd` رجع و`Popen` لسه «still running»."""

    @staticmethod
    def _reap(proc):
        try:
            if proc.poll() is None:
                proc.kill()
            proc.wait(5)
        except Exception:
            pass

    def test_the_process_is_reaped_when_the_kill_returns(self):
        proc = childproc.spawn([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(self._reap, proc)
        childproc.kill_tree(proc)
        self.assertIsNotNone(
            proc.returncode,
            "kill_tree returned with pid %d unreaped, so the caller still sees it "
            "running and Popen warns 'subprocess %d is still running' when it is "
            "collected" % (proc.pid, proc.pid))

    def test_the_windows_branch_waits_like_the_posix_one(self):
        """فرع ويندوز بيتشغّل من هنا بـ`CloseHandle` مستعار بيعمل اللي بيعمله
        النظام - بيقتل الشجرة. اللي مش مستعار هو الانتظار اللي بعده، وهو
        الموضوع: من غيره العملية بتتقتل والـPopen بيفضل غير مستلم."""
        proc = childproc.spawn([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(self._reap, proc)
        proc.tree_job = object()

        class _Kernel(object):
            @staticmethod
            def CloseHandle(handle):
                proc.kill()
                return 1

        real_windows = childproc.WINDOWS
        had_dll = hasattr(ctypes, "WinDLL")
        real_dll = getattr(ctypes, "WinDLL", None)
        try:
            childproc.WINDOWS = True
            ctypes.WinDLL = lambda *args, **kwargs: _Kernel()
            childproc.kill_tree(proc)
        finally:
            childproc.WINDOWS = real_windows
            if had_dll:
                ctypes.WinDLL = real_dll
            else:
                del ctypes.WinDLL
        self.assertIsNotNone(
            proc.returncode,
            "the Windows branch killed pid %d and returned without reaping it: the "
            "POSIX branch waits and this one has to end the same way, or every caller "
            "that holds the Popen sees a process still running" % proc.pid)


if __name__ == "__main__":
    unittest.main()
