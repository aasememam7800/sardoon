# -*- coding: utf-8 -*-
"""الإلغاء بيوصل لكل عامل، مش لأربعة منهم بالاسم.

الإلغاء كان بينادي `self._runner` و`_burn_runner` و`_sync_runner` و
`_download_runner` بالاسم، وتصليح الأدوات بيعمل عامله بـ`_spawn_runner`
مباشرة ومش بيحفظه في أي اسم. فعامله كان بيفضل شغال: الإغلاق بينده `cancel()`
ونسخة تانية تاخد الجلسة بينده `_watch_session` -> `cancel()`، وفي الحالتين
تنزيل الأدوات بيكمّل وبيكتب في نفس مجلد المخرجات اللي نسخة تانية بقت مالكانه.

الاختبار التاني بيثبت السؤال التاني كمان: القفل بيتاخد قبل ما أي نافذة تتبني،
فنسخة تانية ما بتقدرش تبدأ تنزيل ولا تصليح أصلًا. ده كان صح في الشجرة،
والاختبار بيمنعه يرجع.
"""
import ast
import io
import os
import sys
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAIN = os.path.join(ROOT, "subflow_qt_main.py")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)

import test_qt_close_lock as harness  # noqa: E402  (sets up the stub, Qt and the fake engine)

QtWidgets = harness.QtWidgets

HAVE_QT = harness.HAVE_QT


def _main_module_tree():
    path = os.path.join(ROOT, "subflow_qt_main.py")
    with open(path, encoding="utf-8") as handle:
        return ast.parse(handle.read(), path)


def _line_of_first_call(tree, name):
    """أول سطر بينادي `name` كـ...name(...) أو name(...)."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if called == name:
            found.append(node.lineno)
    return min(found) if found else None


class FakeRunner(object):
    """عامل بيسجّل إن اتلغى - مش خيط حقيقي، فالاختبار حتمي ومش بيسيب خيط حي."""

    def __init__(self):
        self.cancelled = False
        self.running = True

    def is_running(self):
        return self.running

    def cancel(self):
        self.cancelled = True
        self.running = False


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed here")
class EveryRunnerIsCancelled(unittest.TestCase):
    """الجلسة بتضيع: كل عامل بيموت، مش أربعة بالاسم.

    الوراثة من unittest.TestCase مباشرة مش من harness.SessionLossTest: البوّابة
    الساكنة بتعرف unittest.TestCase بالاسم، وأب عادي - حتى لو هو TestCase - مش
    بتعرفه، فكانت هتقرا الفصل ده كأنه مش اختبار والـrunner يجمعه.
    """

    @classmethod
    def setUpClass(cls):
        import i18n
        from subflow_qt import theme
        cls.i18n, cls.theme = i18n, theme
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def _window(self):
        import tempfile
        from subflow_qt.window import MainWindow
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("en")
        folder = tempfile.mkdtemp()
        logs = os.path.join(folder, "logs")
        os.makedirs(logs)
        fake = harness.test_qt.FakeEngine(folder=logs)
        values = fake.load_settings()
        values["ui_language"] = "en"
        self.theme.apply(self.app, True, 100)
        window = MainWindow(fake, values)
        self.addCleanup(window.close)
        # _watch_session بيعرض رسالة ويقفل؛ من غير كده الاختبار بيقف على نافذة
        real = QtWidgets.QMessageBox.information
        QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: None)
        self.addCleanup(lambda: setattr(QtWidgets.QMessageBox, "information", real))
        return fake, window

    def test_the_session_loss_cancels_a_runner_nobody_named(self):
        """تصليح الأدوات بيعمل عامله بـ_spawn_runner ومش بيحفظه في أي اسم."""
        fake, window = self._window()
        repair = FakeRunner()
        window._runners.append(repair)
        # fix_missing_tools بيفتح بوابة الإلغاء بنفسه
        window.busy = True
        fake.session_is_lost = True

        window._watch_session()

        self.assertTrue(repair.cancelled,
                        "the tool-repair runner kept running after the session was lost")

    def test_a_named_runner_is_still_cancelled(self):
        # الحماية: القايمة ما خدتش مكان السلوك القديم - تنزيل مسجّل في
        # _download_runner لسه بيتلغى، والمصفوفة لسه بترجع لـWAITING.
        fake, window = self._window()
        download = FakeRunner()
        window._download_runner = download
        window.busy = True
        fake.session_is_lost = True

        window._watch_session()

        self.assertTrue(download.cancelled, "a download runner survived the session loss")

    def test_a_quiet_window_cancels_nothing(self):
        # الإلغاء ما بيبقاش أوسع من اللازم: نافذة مفيش فيها شغل ما بتلغيش عامل
        # شغال في الخلفية لمجرد إن حد نادى cancel().
        fake, window = self._window()
        quiet = FakeRunner()
        window._runners.append(quiet)
        window.busy = False
        window._syncing = False
        window._download_runner = None

        window.cancel()

        self.assertFalse(quiet.cancelled, "cancel() reached a runner while the window was idle")


class TheClaimComesBeforeAnyWork(unittest.TestCase):
    def test_the_session_is_claimed_before_the_window_is_built(self):
        # الترتيب من جسم `main` نفسه: أرقام السطور بتتغيّر لما دالة مساعدة
        # تتنقل، والنتيجة كانت بتقول إن النافذة بتتبني في سطر تعريفها.
        body = _main_body(io.open(MAIN, encoding="utf-8").read())
        claim = _index_of_call(body, "claim_session")
        window = _index_of_call(body, "create_window", "MainWindow")
        update = _index_of_call(body, "UpdateNotice")
        self.assertIsNotNone(claim, "subflow_qt_main.py no longer claims the session")
        self.assertIsNotNone(window, "subflow_qt_main.py no longer builds MainWindow")
        self.assertLess(claim, window,
                        "the window is built before the session is claimed: a second "
                        "copy could start a download")
        if update is not None:
            self.assertLess(claim, update,
                            "the updater is attached before the session is claimed")

    def test_the_losing_copy_returns_before_it_builds_anything(self):
        """النسخة اللي ما خدتش الجلسة بترجع قبل ما تبني نافذة.

        الحالة القديمة كانت بتقسّم النص عند `window = MainWindow` - وده مش
        موجود بعد ما النافذة بقت بتتبني في `create_window` - فكانت بتقرا باقي
        الملف وتلاقي `return` ملهاش علاقة، وتعدّي حتى لو النسخة الخسرانة بتبني
        نافذة الأول. القارئ هنا بيشتغل على العقدة نفسها: جسم الـ`if` اللي
        جواه النداء، وبيتقفل عند آخره.
        """
        body = _main_body(io.open(MAIN, encoding="utf-8").read())
        self.assertEqual([], losing_copy_problems(body))

    def test_the_losing_copy_reader_refuses_a_body_that_builds_a_window(self):
        """نفس القارئ على جسم غلط: بيقوله، فالرفض متشاهد مش مُدّعى."""
        problems = losing_copy_problems(_main_body(BUILDS_A_WINDOW_WHEN_LOSING))
        self.assertTrue(problems,
                        "the reader accepted a losing copy that builds a window "
                        "before it returns, so it proves nothing about the real one")


BUILDS_A_WINDOW_WHEN_LOSING = """
def main():
    if not engine.claim_session():
        window = build(engine, {}, None)
        return 0
    window = create_window(engine, {}, None)
    return 0
"""


def _index_of_call(body, *names):
    """أول بيان في جسم `main` بينده واحد من الأسماء دي، أو None."""
    import ast
    for index, statement in enumerate(body):
        for node in ast.walk(statement):
            if isinstance(node, ast.Call):
                called = (node.func.attr if isinstance(node.func, ast.Attribute)
                          else getattr(node.func, "id", ""))
                if called in names:
                    return index
    return None


def _main_body(source):
    import ast
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            return node.body
    raise AssertionError("no main() in the source given")


# الأشياء اللي النسخة الخسرانة بتعملها فعلًا. القايمة دي مش أسماء نوافذ: أي
# نداء تاني جوه الفرع - بما فيهم نافذة بتتبني عن طريق مساعد بأي اسم - بيترفض.
LOSING_COPY_MAY = ("claim_session", "log", "raise_other_window",
                   "open_in_running_copy", "say", "tr", "warning", "information",
                   "setWindowIcon", "close", "len", "join", "format")


def losing_copy_problems(body):
    """مشاكل فرع «ما خدتش الجلسة» في جسم `main`، أو [] لما الفرع بيرجع فاضي."""
    import ast
    for statement in body:
        if not isinstance(statement, ast.If):
            continue
        test = ast.dump(statement.test)
        if "claim_session" not in test:
            continue
        strangers = []
        for node in ast.walk(statement):
            if not isinstance(node, ast.Call):
                continue
            called = (node.func.attr if isinstance(node.func, ast.Attribute)
                      else getattr(node.func, "id", ""))
            if called and called not in LOSING_COPY_MAY:
                strangers.append(called)
        if strangers:
            return ["the copy that lost the session calls %s, which is not something "
                    "that copy does; a window built through any helper name lands "
                    "here" % ", ".join(sorted(set(strangers)))]
        returns = [node for node in statement.body if isinstance(node, ast.Return)]
        if not returns:
            return ["the copy that lost the session does not return before the rest of "
                    "main() runs"]
        return []
    return ["main() no longer asks claim_session, so nothing gates the losing copy"]


if __name__ == "__main__":
    unittest.main()
