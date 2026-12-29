# -*- coding: utf-8 -*-
"""الحجز مش دليل على إن فيه مستمع: نسخة ما قدرتش تحجز بورت ما تاخدش الجلسة.

الحالة اللي اتقاست في الطابور: بورتات القفل التلاتة في TIME_WAIT (أو ماسكاهم
حد ومش بيرد)، فالنسخة بتحجز ملف الجلسة، و`_bind_lock` بيفشل على التلاتة،
و`LOCK_SOCKET` بيفضل None - والنسخة بترجع True كأنها ماسكة الجلسة. بعد كده
أي نسخة تانية ما بتلاقيش ملف (لو اتشال) ولا رد على بورت، فبتاخد الجلسة هي
كمان، والاتنين بيكتبوا في نفس مجلد الخروج.

كل حالة بتشغّل نسخ حقيقية في عمليات منفصلة، لأن ده اللي بيحصل للمستخدم: مش
دالة بترجع boolean، لكن عمليتين على نفس مجلد الخروج.
"""
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

# video_clean imports tkinter at module level, and a box without python3-tk has
# no tkinter at all. CI installs it, so a file that only runs there passes for
# the wrong reason; the tree's own stub is installed here when the real one is
# missing, so this module imports and runs on a bare box too.
try:  # pragma: no cover - which branch runs depends on the box
    import tkinter  # noqa: F401
except Exception:  # noqa: BLE001 - any failure to import tkinter means no tkinter
    import tkstub

    tkstub.install()

import video_clean  # noqa: E402

CHILD_BOOTSTRAP = """
import sys
sys.path.insert(0, %r)
sys.path.insert(0, %r)
import tkstub
tkstub.install()
"""

# نسخة واحدة: بتحاول تاخد الجلسة، وبتقول النتيجة، وبتكتب في مجلد الخروج لو
# خدتها. الكتابة هي اللي بتفرق: نسخة خدت الجلسة من غير مستمع هي نسخة بتكتب
# في نفس المجلد اللي نسخة تانية بتكتب فيه.
COPY = """
import os, sys, time
sys.path.insert(0, %r)
import video_clean
video_clean.LOCK_FILE = os.environ["LOCK_FILE"]
video_clean.LOCK_PORTS = tuple(int(p) for p in os.environ["LOCK_PORTS"].split(","))
video_clean.LOCK_SOCKET = None
video_clean.SESSION_HEARTBEAT = 30.0
claimed = video_clean.acquire_single_instance()
print("CLAIM", claimed, "listener", video_clean.LOCK_SOCKET is not None,
      "port", video_clean.LOCK_PORTS[0], flush=True)
if claimed:
    with open(os.path.join(os.environ["OUT_DIR"], "burn.txt"), "a",
              encoding="utf-8") as handle:
        handle.write("copy %%d\\n" %% os.getpid())
        handle.flush()
    print("WROTE", flush=True)
    time.sleep(float(os.environ.get("HOLD", "3")))
"""


def _silent_ports(count=3):
    """بورتات ماسكاها حاجة بترفض الرد: bind بيفشل، ومفيش إجابة على أي سؤال.

    ده اللي بيحصل لما بورت يبقى في TIME_WAIT أو ماسكه برنامج تاني: الربط
    بيفشل، والسؤال بيقعد يستنى رد ما بييجيش.
    """
    socks = []
    ports = []
    for _ in range(count):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        socks.append(sock)
        ports.append(sock.getsockname()[1])
    return socks, ports


def _binder_is_refused(port):
    """بيرجّع True لو ربط بورت جديد بالبورت ده بيرفض دلوقتي."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", port))
    except OSError:
        return True
    finally:
        try:
            probe.close()
        except Exception:
            pass
    return False


def _time_wait_ports(count=3):
    """بورتات عليها اتصال في TIME_WAIT، أو ماسكاها الحالة دي نفسها لو مش ممكن.

    الفكرة: البورت يرفض ربط مستمع جديد ومفيش حد بيرد عليه. على لينكس الوقت ده
    بييجي من اتصال في TIME_WAIT (الطرف اللي بيقفل الأول هو اللي بيروح TIME_WAIT).
    على ويندوز الحكاية مختلفة: إعادة استخدام العنوان بتتصرّف بغير كده، فممكن
    البورت يقبل مستمع تاني بعد ما نقفل - يعني الحالة ما اتبنتش أصلًا.

    عشان كده الشرط بيتقاس مش بيتفترض: بعد ما نبني الحالة بنجرّب نربط فعلاً.
    لو الربط عدّى، الحالة مش موجودة - وبنمسك البورتات من ناحية الاختبار نفسها،
    فالنسخة بتلاقي بورت مش قادرة تحجزه ومحدش بيرد عليه، وده نفس الشكل اللي
    العيب بيتكلم عنه. الدالة بترجّع (sockets, ports, kind) والـkind بتقول أي
    حالة اتبنت، عشان الحالة تشوفها وتقولها بدل ما تدّعي TIME_WAIT.
    """
    socks = []
    ports = []
    for _ in range(count):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # على ويندوز: SO_EXCLUSIVEADDRUSE بيمنع أي مستمع تاني ياخد البورت،
        # وهو الفرق بين «قفلت» و«البورت بقى متاح» هناك.
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            try:
                server.setsockopt(socket.SOL_SOCKET, exclusive, 1)
            except OSError:
                pass
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.connect(("127.0.0.1", port))
        connection, _ = server.accept()
        connection.close()
        server.close()
        client.close()
        ports.append(port)

    if all(_binder_is_refused(port) for port in ports):
        return [], ports, "time_wait"

    # الوقت ده ما اتبنيش على النظام ده: بنمسك البورتات نفسها، فالنسخة برضه
    # مش قادرة تحجز ومحدش بيرد - وده اللي العيب بيعتمد عليه.
    for port in ports:
        holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        holder.bind(("127.0.0.1", port))
        holder.listen(1)
        socks.append(holder)
    return socks, ports, "held"


class AcquisitionIsNotAListener(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.out = os.path.join(self.home, "output")
        os.makedirs(self.out)
        self.lock = os.path.join(self.home, "session.lock")
        self.held = []
        self.children = []

    def tearDown(self):
        for sock in self.held:
            try:
                sock.close()
            except Exception:
                pass
        for child in self.children:
            try:
                child.kill()
                child.wait(timeout=5)
            except Exception:
                pass

    def _start(self, ports):
        script = os.path.join(tempfile.mkdtemp(), "one_copy.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(CHILD_BOOTSTRAP % (ROOT, os.path.join(ROOT, "tools")))
            handle.write(COPY % ROOT)
        env = dict(os.environ)
        env.update({"LOCK_FILE": self.lock,
                    "LOCK_PORTS": ",".join(str(port) for port in ports),
                    "OUT_DIR": self.out,
                    "HOLD": "3"})
        child = subprocess.Popen([sys.executable, script], env=env,
                                 stdout=subprocess.PIPE, text=True)
        self.children.append(child)
        line = child.stdout.readline().strip()
        parts = line.split()
        # CLAIM <True|False> listener <True|False> port <n>
        claimed = len(parts) > 1 and parts[1] == "True"
        listener = len(parts) > 3 and parts[3] == "True"
        port = int(parts[5]) if len(parts) > 5 else 0
        return child, claimed, listener, port

    def _wrote(self):
        path = os.path.join(self.out, "burn.txt")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [line for line in handle.read().splitlines() if line.strip()]

    def _wait_for_writes(self, count, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if len(self._wrote()) >= count:
                return
            time.sleep(0.05)

    def test_two_copies_on_one_output_folder_and_the_second_loses(self):
        """نسختين على نفس مجلد الخروج: واحدة بتكتب، والتانية ما بتكتبش.

        الاتجاهين في حالة واحدة: بورتات فاضية - نسخة واحدة بتاخد وبتكتب، وده
        اللي بيخلي «مفيش حد كتب» دليل على عيب مش على نجاح. وبورتات ماسكاها حاجة
        صامتة وملف الجلسة بيتشال - مجلد الخروج ما يتكتبش مرتين، ومفيش نسخة
        بتدّعي الجلسة من غير مستمع.
        """
        # الاتجاه الأول: بورتات فاضية. نسخة واحدة، وواحدة بس، بتكتب.
        free_socks, free_ports = _silent_ports()
        for sock in free_socks:
            sock.close()
        _, claimed_free, listener_free, _ = self._start(free_ports)
        self.assertTrue(claimed_free, "a copy could not take the session on free ports")
        self.assertTrue(listener_free, "a copy took the session on free ports with no listener")
        self._wait_for_writes(1)
        self.assertEqual(len(self._wrote()), 1,
                         "the control case wrote the folder %d times: %r"
                         % (len(self._wrote()), self._wrote()))

        # الاتجاه التاني: نفس مجلد الخروج، بورتات صامتة، وملف الجلسة بيتشال.
        os.unlink(self.lock)
        with open(os.path.join(self.out, "burn.txt"), "w", encoding="utf-8"):
            pass
        socks, ports = _silent_ports()
        self.held.extend(socks)

        first, claimed_first, listener_first, _ = self._start(ports)
        self._wait_for_writes(1)
        try:
            os.unlink(self.lock)
        except OSError:
            pass
        second, claimed_second, listener_second, _ = self._start(ports)
        self._wait_for_writes(2)

        writers = self._wrote()
        self.assertFalse(
            claimed_first and not listener_first,
            "a copy that could not bind any lock port claimed the session anyway, "
            "with no listener to answer the next copy")
        self.assertFalse(
            claimed_second and claimed_first,
            "two copies both claimed the session, so both write the same output "
            "folder: %r" % (writers,))
        self.assertLessEqual(
            len(writers), 1,
            "one output folder was written by %d copies: %r" % (len(writers), writers))

    def test_all_three_ports_in_time_wait_do_not_take_the_session(self):
        """التلاتة مش قابلة للحجز ومحدش بيرد: النسخة ما بتاخدش الجلسة.

        الحالة اللي بيتبني عليها العيب - بورت بيرفض الربط ومفيش مستمع - بتتقاس
        هنا مش بتتفترض: لو النظام ما بيبنيهاش (ويندوز بيعيد استخدام العنوان
        بغير كده)، بنمسك البورتات من ناحية الاختبار ونقيس نفس اللي العيب
        بيعتمد عليه، والحالة بتقول أي شكل اتبنى.
        """
        socks, ports, kind = _time_wait_ports()
        self.held.extend(socks)
        for port in ports:
            self.assertTrue(_binder_is_refused(port),
                            "%s: port %d accepted a binder, so this case did not "
                            "build the state it measures" % (kind, port))
        _, claimed, listener, _ = self._start(ports)
        self.assertFalse(listener, "a lock port answered, so this case measured nothing")
        self.assertFalse(
            claimed,
            "%s: with all three lock ports unholdable the copy claimed the session "
            "with no listener, which is what lets a second copy take it too" % kind)

    def test_a_deleted_session_file_does_not_hand_the_session_to_a_second_copy(self):
        """ملف اتشال وصاحبه لسه بيرد على بورت: النسخة التانية ما بتاخدش الجلسة.

        ده الفرق عن الحالة اللي فوقه: هنا صاحب الجلسة مستمع حقيقي، فالسؤال
        بيوصله، والرد هو اللي بيمنع النسخة التانية - مش الملف، لأنه اتشال.
        """
        holder, claimed_holder, listener_holder, port = self._start(["0"])
        self.assertTrue(claimed_holder, "the holder could not claim the session")
        self.assertTrue(listener_holder, "the holder claimed the session with no listener")
        time.sleep(0.2)
        os.unlink(self.lock)

        _, claimed_second, _, _ = self._start([port])
        self.assertFalse(
            claimed_second,
            "the session file was gone but the holder was still answering on port "
            "%d, and the new copy took the session anyway" % port)


if __name__ == "__main__":
    unittest.main()
