# -*- coding: utf-8 -*-
"""رد «raised» من عملية ميتة مش نافذة مفتوحة.

النسخة اللي ماسكة الجلسة بترد «raised» على بورت القفل بعد ما نافذتها تترفع
فعلًا. الرد ده بيوصل الطالب، والطالب بيقول للشخص «النافذة التانية قدامك» -
جملة عن الحاضر. لكن الرد بيوصف لحظة فاتت: صاحب الجلسة ممكن يكون قفل البرنامج
بعد ما رد، والنافذة مش موجودة. ساعتها الجملة بتقول للشخص إن نافذة مفتوحة وهو
مش لاقيها، واللي بيدوّر على نافذة مش موجودة مش هيلاقي حاجة.

الحالتين بيتقاسوا برد حقيقي على بورت حقيقي: رد بيخص عملية ميتة (اللي بيحصل لما
صاحب الجلسة يقفل بعد ما رد)، ورد بيخص عملية حية (الحالة العادية، ولازم تفضل
شغالة).
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

try:  # pragma: no cover - depends on the box
    import tkinter  # noqa: F401
except Exception:  # noqa: BLE001
    import tkstub

    tkstub.install()

import video_clean  # noqa: E402


def _pid_that_has_gone():
    """pid لعملية اشتغلت وخلصت: اللي بيفضل بعد ما صاحب الجلسة يقفل."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


class ARaiseReplyNeedsALiveHolder(unittest.TestCase):
    def setUp(self):
        self.servers = []
        self.lease = video_clean._lease_id()

    def tearDown(self):
        for server in self.servers:
            try:
                server.close()
            except Exception:
                pass

    def _answering_port(self, reply, close_after=False, close_after_delay=0.0):
        """بورت بيرد على أول اتصال بالرد ده مرة واحدة، زي صاحب الجلسة.

        `close_after` بيقفل البورت بعد الرد: ده اللي بيحصل لما صاحب الجلسة
        يقفل البرنامج بعد ما رد، والبورت بيبقى فاضي تاني.
        """
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        self.servers.append(server)
        port = server.getsockname()[1]

        def serve():
            try:
                connection, _ = server.accept()
                try:
                    connection.recv(256)
                    connection.sendall(reply.encode("ascii"))
                finally:
                    connection.close()
                if close_after:
                    if close_after_delay:
                        time.sleep(close_after_delay)
                    server.close()
            except Exception:
                pass

        threading.Thread(target=serve, daemon=True).start()
        return port

    def test_a_reply_from_a_process_that_has_gone_is_not_an_open_window(self):
        """صاحب الجلسة رد «raised» وبعدين قفل: مفيش نافذة مفتوحة تتحكى للشخص."""
        gone = _pid_that_has_gone()
        port = self._answering_port("subflow %d raised %s\n" % (gone, self.lease))
        raised = video_clean.raise_running_copy(port=port, wait=2.0)
        self.assertFalse(
            raised,
            "a holder that had already exited answered raised, and the copy told "
            "the person the other window is open now: %r"
            % (video_clean.session_taken_message(raised),))
        self.assertNotIn(
            "open now", video_clean.session_taken_message(raised),
            "the sentence a person reads claims a window that is not there")

    def test_a_reply_from_a_live_process_is_an_open_window(self):
        """الحالة العادية: صاحب الجلسة حي، فالرد معناه إن النافذة مفتوحة."""
        port = self._answering_port("subflow %d raised %s\n" % (os.getpid(), self.lease))
        raised = video_clean.raise_running_copy(port=port, wait=2.0)
        self.assertTrue(
            raised,
            "a live holder answered raised and the copy did not accept it, so this "
            "case would pass without measuring anything")
        self.assertIn("open now", video_clean.session_taken_message(raised))

    def _with_own_lock(self, port):
        """LOCK_FILE و LOCK_PORTS بتوع الاختبار، والرجوع بيهم في الآخر."""
        saved = (video_clean.LOCK_FILE, video_clean.LOCK_PORTS, video_clean.LOCK_SOCKET)
        video_clean.LOCK_FILE = os.path.join(tempfile.mkdtemp(), "session.lock")
        if port is not None:
            video_clean.LOCK_PORTS = (port,)
        video_clean.LOCK_SOCKET = None
        return saved

    def _restore_lock(self, saved):
        try:
            if video_clean.LOCK_SOCKET is not None:
                video_clean.LOCK_SOCKET.close()
        except Exception:
            pass
        video_clean.LOCK_FILE, video_clean.LOCK_PORTS, video_clean.LOCK_SOCKET = saved

    def test_the_copy_takes_the_session_when_the_holder_answered_and_then_went(self):
        """رد «raised» من عملية ماتت: الجلسة بتتاخد والبرنامج بيفتح، بلا رسالة."""
        gone = _pid_that_has_gone()
        port = self._answering_port("subflow %d raised %s\n" % (gone, self.lease),
                                    close_after=True)
        saved = self._with_own_lock(None)
        try:
            raised = video_clean.raise_running_copy(port=port, wait=2.0)
            self.assertFalse(
                raised,
                "a dead holder's reply was treated as a raised window")
            claimed = video_clean.acquire_single_instance()
        finally:
            self._restore_lock(saved)
        self.assertTrue(
            claimed,
            "the holder had gone and the session was free, and the copy still did "
            "not take it - so the person gets a message instead of the program")

    def test_a_dead_reply_on_a_port_someone_still_holds_says_the_window_is_closing(self):
        """رد من ميت والبورت لسه ماسكه حد: الجلسة ما بتتاخدش، والجملة عن القفل."""
        gone = _pid_that_has_gone()
        port = self._answering_port("subflow %d raised %s\n" % (gone, self.lease))
        saved = self._with_own_lock(port)
        try:
            claimed, raised, closing = video_clean.claim_after_refusal(
                port=port, wait=2.0, attempts=1, delay=0.0)
        finally:
            self._restore_lock(saved)
        self.assertFalse(claimed, "the session was taken while the port still answered")
        self.assertFalse(raised, "a dead holder's reply was treated as a raised window")
        self.assertTrue(
            closing,
            "the only true thing left - that the previous window is still closing - "
            "was not what the copy would have said")

    def test_dismissing_the_box_twice_does_not_loop(self):
        """أول ضغطة بتعيد المحاولة، والتانية بتسيب البرنامج يخرج بالجملة الأخيرة."""
        said = []
        tried = []

        def say():
            said.append(1)

        def claim():
            tried.append(1)
            return False, True  # لسه بتقفل: المحاولة فشلت تاني

        claimed, closing = video_clean.ask_again_while_closing(say, claim)
        self.assertFalse(claimed, "the session was taken by a claim that kept failing")
        self.assertTrue(closing, "the last thing said is not that the window is closing")
        self.assertEqual(len(said), 2,
                         "the sentence was shown %d times, so the box either loops or "
                         "never offers a retry" % len(said))
        self.assertEqual(len(tried), 2, "each dismissal has to run the acquisition again")

    def test_a_claim_that_succeeds_on_the_retry_stops_the_box(self):
        """لو المحاولة التانية نجحت، الصندوق بيقف والبرنامج بيفتح."""
        said = []
        tried = []

        def claim():
            tried.append(1)
            return (True, False) if len(tried) == 2 else (False, True)

        claimed, closing = video_clean.ask_again_while_closing(
            lambda: said.append(1), claim)
        self.assertTrue(claimed, "the second attempt took the session and the copy ignored it")
        self.assertFalse(closing, "the copy kept saying the window is closing after it opened")
        self.assertEqual(len(said), 2)
        self.assertEqual(len(tried), 2)


if __name__ == "__main__":
    unittest.main()
