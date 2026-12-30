# -*- coding: utf-8 -*-
"""قفل مالوش جلسة غير اللي اتطلب فيها، والنافذة اللي بيتحرّرها الفيكستشر مابتقفلش.

الحادثة: حالة واحدة في `tests/test_close_events.py` جالها سطرين `close.forced`
في نفس المجلد، `nobody_to_ask` وبعده `no_answer` بـ8 مللي بينهم. نافذة واحدة
مابتكتبش السطرين: `_force_close` بترجع على طول لو `_force_closing` مرفوع،
والحالة اللي بتعدّي `_force_close` مرتين على نفس النافذة موجودة ومابتشوفش غير
سطر واحد.

اللي حصل إن القفل جه من نافذة تانية: نافذة حالة قديمة عاشت بعد جلستها، ومؤقت
`_closing` بتاعها لسه شغال، فلما انتهت المدة كتب سطرها في الجلسة اللي كانت
مفتوحة ساعتها - جلسة الحالة اللي بعدها. `closelog.forced` بيكتب في
`events.session_dir()`، وده أي جلسة مفتوحة وقت الكتابة، مش اللي القفل اتطلب
فيها.

التلات حالات هنا بيمسكوا الحاجتين اللي بيمنعوه:

- `closelog.forced` بيرفض السطر اللي جلسة طلبه مش الجلسة المفتوحة.
- النافذة بتاخد الجلسة وقت الطلب، فالقفل اللي عاش بعد جلسته بيتكتب له سطر في
  مكانه بس - والاختبار ده بيمشي على مسار النافذة، مش على الموديول.
- `qt_teardown.destroy` بيوقف مؤقت القفل وبيشيل `_close_pending` قبل ما يحرّر
  النافذة، فالنافذة اللي الحالة سابتها ما بيفضلش عندها قفل مستني.

اللي مش متغطي: البرنامج نفسه عنده نافذة واحدة وجلسة واحدة في التشغيل، فالحارس
ده ما بيمنعش حاجة في التشغيل العادي؛ هو بيمنع نافذة عاشت بعد جلستها - وده
الفيكستشر بيعمله، مش البرنامج.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import events  # noqa: E402
from subflow_qt import closelog  # noqa: E402

from test_qt import HAVE_QT, WorkspaceFixture  # noqa: E402
from qt_teardown import destroy  # noqa: E402


def records(folder):
    found = []
    if not os.path.isdir(folder):
        return found
    for name in sorted(os.listdir(folder)):
        if name == "events.jsonl" or (name.startswith("events.") and name.endswith(".jsonl")):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if line:
                        found.append(json.loads(line))
    return found


def forced_lines(folder):
    return [line for line in records(folder) if line["ev"] == "close.forced"]


class ACloseBelongsToItsSession(unittest.TestCase):
    """السطر بيتكتب للجلسة اللي القفل اتطلب فيها، ومش لغيرها."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(self.root, "logs")
        os.makedirs(self.folder)
        events.stop_session()

    def tearDown(self):
        events.stop_session()
        shutil.rmtree(self.root, ignore_errors=True)

    def open_session(self):
        path = events.start_session(self.folder, version="4.0.0", source="tests",
                                    watchdog=False)
        self.assertTrue(path, "the session did not open")
        return path

    def test_a_close_from_another_session_writes_nothing_here(self):
        first = self.open_session()
        closelog.requested("window_control")
        asked_in = closelog.current_session()
        events.stop_session()
        second = self.open_session()
        self.assertNotEqual(first, second, "the two sessions share a folder")

        written = closelog.forced("nobody_to_ask", int(time.time() * 1000),
                                  session=asked_in)

        self.assertFalse(
            written,
            "a close requested in one session wrote its forced line into the next "
            "session's log, which is how one case's close ends up in another case's record")
        self.assertEqual([], forced_lines(second),
                         "the next session carries a forced close from a window that is not its own")

    def test_a_close_from_this_session_still_writes(self):
        self.open_session()
        closelog.requested("window_control")
        asked_in = closelog.current_session()

        written = closelog.forced("nobody_to_ask", int(time.time() * 1000),
                                  session=asked_in)

        self.assertTrue(written, "a close in its own session was refused")
        self.assertEqual(["nobody_to_ask"],
                         [line["data"]["reason"] for line in forced_lines(events.session_dir())],
                         "the forced close of its own session is missing from its own log")

    def test_a_close_with_no_recorded_request_is_not_refused(self):
        """قفل مالوش طلب مسجّل: مفيش جلسة نقارنها، والسطر بيتكتب زي الأول."""
        self.open_session()

        written = closelog.forced("nobody_to_ask", int(time.time() * 1000))

        self.assertTrue(written, "a close with no recorded request was refused")
        self.assertEqual(1, len(forced_lines(events.session_dir())))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheWindowCarriesItsOwnSession(WorkspaceFixture, unittest.TestCase):
    """المسار الحقيقي: نافذة اتطلب قفلها في جلسة، والجلسة اتغيّرت قبل ما السطر يتكتب."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(self.root, "logs")
        os.makedirs(self.folder)
        events.stop_session()
        events.start_session(self.folder, version="4.0.0", source="tests", watchdog=False)

    def tearDown(self):
        events.stop_session()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_a_window_that_outlived_its_session_cannot_write_its_forced_close(self):
        engine, window = self.make(behavior={}, lang="en")
        window._request_quit = lambda: None
        window.busy = True
        window._begin_stopping_close()
        asked_in = window._close_session
        self.assertTrue(asked_in, "the window did not record the session its close started in")

        events.stop_session()
        events.start_session(self.folder, version="4.0.0", source="tests", watchdog=False)
        self.assertNotEqual(asked_in, closelog.current_session(),
                            "the second session reused the first one's id")

        window._force_close("nobody_to_ask")

        self.assertEqual(
            [], forced_lines(events.session_dir()),
            "a window left alive by an earlier session wrote its forced close into this "
            "session, which is the line a case reads as its own")
        self.assertEqual(engine.exited, 0, "a forced close still ends the process")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheFixtureLeavesNoCloseArmed(WorkspaceFixture, unittest.TestCase):
    """اللي الفيكستشر بيحرّره ما بيفضلش وراه مؤقت قفل شغال."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(self.root, "logs")
        os.makedirs(self.folder)
        events.stop_session()
        events.start_session(self.folder, version="4.0.0", source="tests", watchdog=False)

    def tearDown(self):
        events.stop_session()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_destroying_a_window_stops_the_close_it_had_pending(self):
        _engine, window = self.make(behavior={}, lang="en")
        window.busy = True
        window._close_pending = True
        window._close_asked_by_a_person = False
        window._closing.start(window.cancel)
        self.assertTrue(window._closing.is_waiting(), "the armed close is not waiting")

        destroy(window)

        self.assertFalse(window._close_pending,
                         "the window still holds a pending close after it was released, "
                         "so its timer can fire into whatever session is open by then")
        self.assertFalse(window._closing.is_waiting(),
                         "the close timer is still running after the window was released")
        self.assertEqual([], forced_lines(events.session_dir()),
                         "releasing a window with an armed close wrote a forced line")
