# -*- coding: utf-8 -*-
"""الشاهد على الجلسة اللي فاتت بيشتغل عند الإقلاع، ومش بيموت في صمت.

العيب اللي الحالة دي اتولدت منه: `subflow_qt_main.py` بينده `os.path.dirname`
و`os.path.basename` والملف ما بيعملش `import os`. النداء جوّه `try`، والـexcept
بيسجّل «reading the previous session failed» ويكمّل - فالإقلاع بيكمل، والسجل
بيقول فشل عابر، و`closelog.report_previous` عمره ما اشتغل. يعني الشاهد اللي
بيقول إن الجلسة اللي قبل دي ماتت وهي بتقول إنها شغالة، ما اشتغلش من يوم ما
اتكتب.

الحالات هنا بتمشي الإقلاع الحقيقي لحد `app.exec` متستوب، وبتقيس النداء نفسه
مش وجوده في النص: الشاهد اتنادى، ومفيش استثناء اتسجل، والإقلاع ما وقعش.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtWidgets  # noqa: E402

import engine  # noqa: E402
import events  # noqa: E402
import i18n  # noqa: E402
import subflow_qt_main  # noqa: E402
from subflow_qt import closelog, theme  # noqa: E402


SESSION_DIR = os.path.join(os.sep, "tmp", "sardoon-logs", "2027-01-02-045000")


class FakeWindow:
    def __init__(self):
        self.announced = 0

    def apply_direction(self):
        return None

    def show(self):
        return None

    def announce_startup(self):
        self.announced += 1

    def open_paths(self, paths):
        return None

    def attach_update_notice(self, notice):
        return None


class AppProxy:
    """الـQApplication الحقيقي، و`exec` بترجع فورًا: الاختبار مش هيفتح برنامج."""

    def __init__(self, real):
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)

    def exec(self):
        return 0


class App:
    """بديل `QApplication`: بيرجّع الـinstance الحقيقي ملفوف، فالرسم يشتغل."""

    def __init__(self, real):
        self._real = real

    @staticmethod
    def setHighDpiScaleFactorRoundingPolicy(policy):
        return None

    def __call__(self, argv):
        return AppProxy(self._real.instance())


class ThePreviousSessionWitnessRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def start(self, report_previous, session_dir=SESSION_DIR):
        """إقلاع واحد كامل: بترجّع (نتيجة main، نداءات الشاهد، الاستثناءات المسجلة)."""
        calls = []
        exceptions = []
        saved = []
        window = FakeWindow()

        def patch(target, name, value):
            saved.append((target, name, getattr(target, name)))
            setattr(target, name, value)

        def witness(logs_root, name):
            calls.append((logs_root, name))
            return report_previous(logs_root, name)

        argv = sys.argv
        excepthook = sys.excepthook
        try:
            patch(QtWidgets, "QApplication", App(QtWidgets.QApplication))
            patch(engine, "start_log", lambda: None)
            patch(engine, "log", lambda text: None)
            patch(engine, "log_exception", lambda text: exceptions.append(text))
            patch(engine, "load_settings", lambda: {})
            patch(engine, "move_data_folder", lambda: "")
            patch(engine, "claim_session", lambda: True)
            patch(engine, "watch", lambda name: None)
            patch(events, "session_dir", lambda: session_dir)
            patch(engine, "end_session", lambda code: None)
            patch(i18n, "load", lambda: None)
            patch(i18n, "set_language", lambda language: None)
            patch(i18n, "settings_language", lambda settings: "en")
            patch(theme, "apply", lambda app, dark, scale: None)
            patch(subflow_qt_main, "create_window", lambda engine_module, settings, notice: window)
            patch(closelog, "report_previous", witness)
            patch(closelog, "state_after_loop", lambda code: None)
            sys.argv = ["subflow_qt_main.py"]
            code = subflow_qt_main.main()
        finally:
            sys.argv = argv
            sys.excepthook = excepthook
            for target, name, value in reversed(saved):
                setattr(target, name, value)
        return code, calls, exceptions

    def test_the_witness_is_asked_at_startup(self):
        code, calls, exceptions = self.start(lambda logs_root, name: False)
        self.assertEqual(1, len(calls), "the previous session was never reported at startup")
        self.assertNotIn("reading the previous session failed", exceptions,
                         "the witness path logged an exception: %r" % (exceptions,))
        self.assertEqual(0, code)

    def test_the_witness_is_given_the_logs_root_and_the_session_name(self):
        code, calls, exceptions = self.start(lambda logs_root, name: False)
        self.assertEqual(1, len(calls))
        self.assertEqual((os.path.dirname(SESSION_DIR), os.path.basename(SESSION_DIR)), calls[0],
                         "the witness was not given the logs root and the session name")
        self.assertNotIn("reading the previous session failed", exceptions,
                         "the witness path logged an exception: %r" % (exceptions,))

    def test_a_witness_that_raises_does_not_stop_the_startup(self):
        def boom(logs_root, name):
            raise RuntimeError("the session log could not be read")

        code, calls, exceptions = self.start(boom)
        self.assertEqual(1, len(calls), "the witness was never asked, so the guard proves nothing")
        self.assertEqual(0, code, "a failing witness stopped the startup")
        self.assertIn("reading the previous session failed", exceptions,
                      "a failing witness was swallowed without a word in the log")


if __name__ == "__main__":
    unittest.main()
