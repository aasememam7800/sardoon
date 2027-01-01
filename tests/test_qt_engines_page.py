# -*- coding: utf-8 -*-
"""سطح المحركات بيتضغط من مكانه، والشاشة بتقول اللي حصل.

قاعدة 31 ديسمبر: اللي بيتبني جوّه البرنامج وبيوصل للواجهة لازم يبان وهو بيعمل
شغله في مكانه - الزرار اللي مسؤول بيتضغط، واللي بعده على الشاشة بيتقرا. فالاختبار
ده بيفتح الصفحة من مدخل القايمة نفسه، وبيضغط «ابدأ» و«وقّف»، وبيقرا النص اللي
الشخص بيشوفه - مش بيستدعي الدالة اللي تحت الزرار ويسمّي ده نفس الحاجة.

المحركات هنا مزيّفة: اللي بيتقاس هو الواجهة (بتضغط، بتعرض، بتوقف)، واللي
بيتكلم مع المحركات الحقيقية هو `engine_bridge` واختباره في
`test_the_engines_ask_before_a_network_voice.py`.
"""
import os
import sys
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except Exception:                                     # pragma: no cover
    HAVE_QT = False

import engine_bridge


class _Result(object):
    def __init__(self, status="ok", files=("/tmp/out.txt",), key="engines_finished",
                 params=(1,), detail="Finished. 1 output(s) read back and checked."):
        self.status = status
        self.files = list(files)
        self.key = key
        self.params = tuple(params)
        self.detail = detail
        self.cancelled = status == "cancelled"


class _FakeEngines(object):
    """محركات مزيّفة: بتسجّل اللي وصلها وبترجّع نتيجة جاهزة."""

    def __init__(self, ready=True, ids="ocr, tts, formats", provider="",
                 block_until_cancel=False):
        self._ready = ready
        self._ids = ids
        self._provider = provider
        self.block_until_cancel = block_until_cancel
        self.calls = []
        self.consent_answers = []

    def ready(self):
        if not self._ready:
            return False, "engines_not_installed", "/home/me/engines"
        return True, "", self._ids

    def options(self, operation, inputs=None):
        return [("language", "ar", "Arabic", True, ""),
                ("language", "en", "English", True, ""),
                ("language", "hi", "Hindi", False, "quality not measured"),
                ("format", "mp3", "MP3", True, ""),
                ("format", "wav", "WAV", True, "")]

    def online_provider(self):
        return self._provider

    def _answer(self, kind, cancel):
        self.calls.append(kind)
        if self.block_until_cancel:
            deadline = time.time() + 5
            while time.time() < deadline:
                if cancel is not None and cancel.is_set():
                    return _Result(status="cancelled", files=[], key="engines_cancelled",
                                   params=(), detail="Stopped.")
                time.sleep(0.01)
        return _Result()

    def read(self, path, language, out_dir, progress=None, cancel=None):
        if progress is not None:
            progress(40, "read")
        return self._answer("read", cancel)

    def speak(self, subtitles, language, out_dir, fmt="mp3", consent=None,
              progress=None, cancel=None):
        self.consent_answers.append(None if consent is None else consent("edge-tts", language))
        return self._answer("speak", cancel)

    def convert(self, path, target_format, out_dir, intent="video", progress=None,
                cancel=None):
        return self._answer("convert", cancel)


class _Engine(object):
    """بديل محرك البرنامج: الصفحة بتكلّمه على الحفظ بس."""

    def save_settings(self, settings):
        return True

    def log_exception(self, text):
        pass


def pump(app, page, seconds=6):
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        if not page.is_busy():
            app.processEvents()
            return True
        time.sleep(0.01)
    return False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheEnginesSurfaceIsWhereAPersonPressesIt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        import i18n
        i18n.load()
        i18n.set_language("en")

    def setUp(self):
        import tempfile
        self.folder = tempfile.mkdtemp(prefix="engines-page-")
        self.addCleanup(__import__("shutil").rmtree, self.folder, True)
        self.subtitles = os.path.join(self.folder, "one.srt")
        with open(self.subtitles, "w", encoding="utf-8") as handle:
            handle.write("1\n00:00:01,000 --> 00:00:02,000\nhello\n")
        self.image = os.path.join(self.folder, "page.png")
        with open(self.image, "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n")

    def page(self, engines=None, ask=None):
        from subflow_qt.engines_page import EnginesPage
        page = EnginesPage(_Engine(), {}, engines=engines or _FakeEngines(), ask=ask)
        page.show()
        self.app.processEvents()
        self.addCleanup(page.hide)
        self.addCleanup(page.wait_for_thread, 2000)
        return page

    # ---- مدخل القايمة ----
    def test_the_menu_entry_opens_the_page(self):
        from test_qt import WorkspaceFixture

        class _Fixture(WorkspaceFixture):
            def addCleanup(self, *args, **kwargs):
                pass

        _Fixture.setUpClass()
        fixture = _Fixture()
        _engine, window = fixture.make(lang="en")
        self.assertTrue(window.app_engines_action.text(), "the menu entry has no words")
        window.app_engines_action.trigger()
        self.app.processEvents()
        dialog = window._engines
        self.assertIsNotNone(dialog, "the menu entry opened nothing")
        self.assertTrue(dialog.isVisible(), "the engines dialog was built but not shown")
        page = dialog.page
        # مفيش محركات متثبتة على الجهاز اللي بيشغّل الاختبار: الصفحة لازم تقول
        # كده وتقول فين، والزرار ما يبقاش متاح - مش تفضل ساكتة.
        self.assertIn("engines", page.status.text().lower() + page.engine_note.text().lower())
        self.assertFalse(page.start_btn.isEnabled())
        dialog.hide()

    # ---- الضغط على «ابدأ» وقراءة النتيجة ----
    def test_start_shows_the_sentence_the_engine_returned(self):
        engines = _FakeEngines()
        page = self.page(engines)
        page.picker.set_path(self.image)
        self.app.processEvents()
        self.assertTrue(page.start_btn.isEnabled(), page.status.text())
        page.start_btn.click()
        self.assertTrue(pump(self.app, page), "the run never finished")
        self.assertEqual(engines.calls, ["read"])
        self.assertIn("Finished", page.result_text.text())
        self.assertIn("read back", page.result_detail.text())

    def test_the_languages_on_screen_come_from_the_engine_and_refusals_are_said(self):
        page = self.page(_FakeEngines())
        page.picker.set_path(self.image)
        self.app.processEvents()
        shown = [page.language.itemText(index) for index in range(page.language.count())]
        self.assertEqual(shown, ["Arabic", "English"])
        self.assertIn("Hindi", page.options_note.text())
        self.assertIn("not measured", page.options_note.text())

    # ---- الإلغاء ----
    def test_cancel_stops_the_run_and_the_screen_says_so(self):
        engines = _FakeEngines(block_until_cancel=True)
        page = self.page(engines)
        page.picker.set_path(self.image)
        self.app.processEvents()
        page.start_btn.click()
        self.app.processEvents()
        self.assertTrue(page.is_busy(), "the run did not start")
        self.assertTrue(page.cancel_btn.isVisible(), "there is no stop button while the job runs")
        page.cancel_btn.click()
        self.assertTrue(pump(self.app, page), "the run did not stop after the cancel")
        self.assertIn("stopped", page.result_text.text().lower())

    # ---- الموافقة قبل الصوت ----
    def test_a_no_to_the_question_sends_nothing(self):
        asked = []

        def ask(parent, provider, language):
            asked.append((provider, language))
            return False

        engines = _FakeEngines(provider="edge-tts")
        page = self.page(engines, ask=ask)
        page.mode.setCurrentIndex(1)                       # ولّد صوت
        page.picker.set_path(self.subtitles)
        self.app.processEvents()
        page.start_btn.click()
        self.app.processEvents()
        self.assertEqual(asked, [("edge-tts", "ar")])
        self.assertEqual(engines.calls, [], "a network voice ran after the person said no")
        self.assertIn("Nothing was sent", page.status.text())

    def test_a_yes_lets_the_voice_run(self):
        engines = _FakeEngines(provider="edge-tts")
        page = self.page(engines, ask=lambda parent, provider, language: True)
        page.mode.setCurrentIndex(1)
        page.picker.set_path(self.subtitles)
        self.app.processEvents()
        page.start_btn.click()
        self.assertTrue(pump(self.app, page), "the run never finished")
        self.assertEqual(engines.calls, ["speak"])

    # ---- الخطأ جملة، مش traceback ----
    def test_an_engine_that_refuses_is_a_sentence_with_its_reason_below(self):
        class _Refusing(_FakeEngines):
            def read(self, path, language, out_dir, progress=None, cancel=None):
                raise engine_bridge.EnginesProblem(
                    "engines_no_engine", "no engine can read 'image' with lang 'ar'")

        page = self.page(_Refusing())
        page.picker.set_path(self.image)
        self.app.processEvents()
        page.start_btn.click()
        self.assertTrue(pump(self.app, page), "the failure never reached the screen")
        text = page.result_text.text()
        self.assertIn("No engine can do this task", text)
        self.assertIn("no engine can read", text)

    def test_with_no_engines_the_page_says_where_they_go_and_will_not_start(self):
        page = self.page(_FakeEngines(ready=False))
        page.picker.set_path(self.image)
        self.app.processEvents()
        self.assertIn("/home/me/engines", page.engine_note.text())
        self.assertFalse(page.start_btn.isEnabled())


if __name__ == "__main__":
    unittest.main()
