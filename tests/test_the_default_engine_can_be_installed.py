# -*- coding: utf-8 -*-
"""المحرك اللي الافتراضي بيسمّيه لازم يكون له طريق تنزيل في الواجهة.

الافتراضي `auto`، واللافتة بتقول «Auto (Hy-MT3, Argos fallback)». بس
`hymt3.download_model` بيرفض من غير `consent=True`، و`manager.install` افتراضيًا
`consent=False`، ومفيش أي مسار في الواجهة بيمرّر True - يعني البرنامج بيوعد
بمحرك مفيش طريقة تجيبه بيها، و`auto` عمليًا Argos دايمًا.

المطلوب واحد من اتنين، والاتنين مقبولين: طريق تنزيل للمحرك ده بنفس بوابة
الموافقة اللي Argos بيستخدمها، أو لافتة ما تسمّيش محرك مش موجود. اللي مش
مقبول إن الكلام يقول Hy-MT3 والبرنامج ما يقدرش يوصله.
"""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    from PySide6 import QtWidgets
    from subflow_qt import pages_tools
    HAVE_QT = True
except Exception:  # pragma: no cover
    HAVE_QT = False

import translate


class _StubEngine:
    """محرك بشكل المسار ده، ومن غير نموذج ولا ffmpeg."""

    APP_VERSION = "0.0.0"

    def __init__(self, settings):
        self.settings = settings
        self.installed = []

    def translate_languages(self):
        return [("Arabic", "ar"), ("English", "en")]

    def translate_engines(self, settings=None):
        return translate.engine_choices(settings if settings is not None else self.settings)

    def default_engine(self):
        return "auto"

    def online_engine(self, name):
        return translate.is_online_engine(name)

    def online_allowed(self):
        return translate.online_allowed()

    def translate_has_route(self, src, dst):
        return True

    def translate_missing(self, src, dst):
        return []

    def translate_model_mb(self, pairs):
        return 0

    def save_settings(self, settings=None):
        return True

    def log_exception(self, message):
        return None

    # حالة Hy-MT3: مش منزّل، وبعد التنزيل بقى منزّل.
    def hymt3_ready(self):
        return bool(self.installed)

    def hymt3_install(self, consent=False, progress=None, cancel=None):
        if not consent:
            raise AssertionError("the interface installed Hy-MT3 without consent")
        self.installed.append(True)
        return True


@unittest.skipUnless(HAVE_QT, "PySide6 is not available here")
class TheDefaultEngineCanBeInstalled(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def make(self, settings=None):
        settings = dict(settings or {})
        page = pages_tools.TranslatePage(_StubEngine(settings), settings)
        page.retranslate()
        return page

    def select(self, page, code):
        names = [page.engine_box.itemData(i) for i in range(page.engine_box.count())]
        page.engine_box.setCurrentIndex(names.index(code))
        self.app.processEvents()

    def test_the_default_engine_offers_a_way_to_get_what_its_label_names(self):
        page = self.make()
        self.select(page, "auto")
        self.assertTrue(page.download_btn.isVisibleTo(page),
                        "the default engine names Hy-MT3 and the page offers no way to "
                        "install it: the button stays hidden, so auto is always Argos")

    def test_the_install_goes_through_the_consent_gate_on_a_click(self):
        page = self.make()
        self.select(page, "auto")
        page.download_btn.click()
        # التنزيل بيشتغل على runner، فالانتظار هنا جزء من الاختبار مش تسامح.
        deadline = time.time() + 10.0
        while time.time() < deadline and not page.engine.installed:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(page.engine.installed,
                        "pressing the button did not install the engine it names")


if __name__ == "__main__":
    unittest.main()
