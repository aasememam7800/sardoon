# -*- coding: utf-8 -*-
"""صفحة المحركات: التنسيقات وOCR وTTS، بشريط تقدّم وزرار إلغاء وجملة خطأ.

الصفحة دي هي السطح اللي الشخص بيضغط فيه على المحركات التلاتة. القرارات كلها
تحت `engine_bridge`، واللي هنا عرض: وضع (اقرا نص / ولّد صوت / حوّل ملف)،
ملف، ولغة أو صيغة، وزرار يبدأ وزرار يوقف.

اللي الصفحة بتضمنه بالنص اللي بتقوله:
  * الاختيارات اللي في القوايم بتيجي من إعلان المحرك نفسه، مش قائمة مكتوبة هنا:
    اللي المحرك بيقول إنه مش متاح بيتقال سببه في سطر، مش بيتشال بصمت؛
  * الصوت الأونلاين بيسأل قبل ما يبدأ، و"لأ" معناها إن مفيش حاجة اتبعتت؛
  * الإلغاء بيروح للطبقة، والناتج بيقول إن الشغل اتوقف؛
  * الخطأ بيوصل جملة، والتفصيل بتاع الطبقة في سطر تحتها - مش traceback.
"""
import os

from PySide6 import QtCore, QtWidgets

import engine_bridge
from .pages_tools import _ToolPage
from .strings import tr
from .widgets import PathPicker, card, label

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp")
PDF_EXTS = (".pdf",)
VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts")
SUBTITLE_EXTS = (".srt", ".ass", ".ssa", ".vtt")
MEDIA_EXTS = (".mp4", ".mkv", ".mov", ".mp3", ".wav", ".m4a", ".flac", ".ogg",
              ".opus", ".aac", ".wma", ".webm")

READABLE = IMAGE_EXTS + PDF_EXTS + VIDEO_EXTS
CONVERTIBLE = MEDIA_EXTS

MODES = ((engine_bridge.READ, "engines_mode_read"),
         (engine_bridge.DUB, "engines_mode_speak"),
         (engine_bridge.CONVERT, "engines_mode_convert"))


def ask_online_voice(parent, provider, language):
    """السؤال اللي بيسبق أي صوت من الشبكة. الأزرار بكلام البرنامج، مش كلام Qt."""
    box = QtWidgets.QMessageBox(parent)
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setWindowTitle(tr("tts_consent_title"))
    box.setText(tr("tts_consent_ask") % (language, provider))
    yes = box.addButton(tr("tts_consent_yes"), QtWidgets.QMessageBox.AcceptRole)
    no = box.addButton(tr("tts_consent_no"), QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(no)
    box.exec()
    return box.clickedButton() is yes


class EnginesPage(_ToolPage):
    """واجهة المحركات. الطبقة بتتحقن عشان الحالة تتقاس من غير محركات متثبتة."""

    def __init__(self, engine, settings, engines=None, ask=None):
        super().__init__(engine, settings)
        self.engines = engines if engines is not None else engine_bridge.Engines()
        self._ask = ask or ask_online_voice
        self.last_result = None

        self.file_card, fl = card()
        self.file_title = label("", "H2")
        self.picker = PathPicker(READABLE + SUBTITLE_EXTS + CONVERTIBLE)
        self.picker.pathChanged.connect(lambda _path: self._fill_options())
        fl.addWidget(self.file_title)
        fl.addWidget(self.picker)
        self.engine_note = label("", "Muted", wrap=True)
        fl.addWidget(self.engine_note)
        self.root.addWidget(self.file_card)

        self.opt_card, ol = card()
        self.mode_label = label("", "H2")
        self.mode = QtWidgets.QComboBox()
        self.mode.currentIndexChanged.connect(lambda _index: self._mode_changed())
        self.language_label = label("", "H2")
        self.language = QtWidgets.QComboBox()
        self.language.currentIndexChanged.connect(lambda _index: self._option_changed())
        self.format_label = label("", "H2")
        self.format = QtWidgets.QComboBox()
        self.format.currentIndexChanged.connect(lambda _index: self._option_changed())
        self.options_note = label("", "Muted", wrap=True)
        ol.addWidget(self.mode_label)
        ol.addWidget(self.mode)
        self.language_row = QtWidgets.QWidget()
        language_layout = QtWidgets.QVBoxLayout(self.language_row)
        language_layout.setContentsMargins(0, 0, 0, 0)
        language_layout.addWidget(self.language_label)
        language_layout.addWidget(self.language)
        ol.addWidget(self.language_row)
        self.format_row = QtWidgets.QWidget()
        format_layout = QtWidgets.QVBoxLayout(self.format_row)
        format_layout.setContentsMargins(0, 0, 0, 0)
        format_layout.addWidget(self.format_label)
        format_layout.addWidget(self.format)
        ol.addWidget(self.format_row)
        ol.addWidget(self.options_note)
        self.root.addWidget(self.opt_card)

        self.result_detail = label("", "Muted", wrap=True)
        self.result_card.layout().addWidget(self.result_detail)
        self.finish_layout()

        for code, key in MODES:
            self.mode.addItem(tr(key), code)
        self.retranslate()

    # ---- النصوص ----
    def retranslate(self):
        self.title.setText(tr("nav_engines"))
        self.file_title.setText(tr("engines_file"))
        self.picker.set_texts(tr("engines_drop"), tr("choose"), tr("engines_pick"))
        self.mode_label.setText(tr("engines_mode"))
        for index, (_code, key) in enumerate(MODES):
            self.mode.setItemText(index, tr(key))
        self.language_label.setText(tr("engines_language"))
        self.format_label.setText(tr("engines_format"))
        self.start_btn.setText(tr("engines_start"))
        self.cancel_btn.setText(tr("cancel"))
        self._mode_changed()

    # ---- الحالة ----
    def can_start(self):
        if not self.picker.path():
            return False
        ready, _key, _detail = self.engines.ready()
        return bool(ready)

    def _chosen_mode(self):
        return self.mode.currentData() or engine_bridge.READ

    def _extensions(self):
        return CONVERTIBLE if self._chosen_mode() == engine_bridge.CONVERT else READABLE + SUBTITLE_EXTS

    def _mode_changed(self):
        mode = self._chosen_mode()
        self.language_row.setVisible(mode != engine_bridge.CONVERT)
        self.format_row.setVisible(mode == engine_bridge.CONVERT)
        self._fill_options()

    def _fill_options(self):
        """القوايم من إعلان المحرك: المتاح في القايمة، والمش متاح بسببه في سطر."""
        ready, key, detail = self.engines.ready()
        if not ready:
            self.engine_note.setText(self.problem_text(key, detail))
            self.engine_note.show()
            self.options_note.setText("")
            self._sync()
            return
        self.engine_note.setText(tr("engines_ready") % detail)
        self.engine_note.show()
        mode = self._chosen_mode()
        path = self.picker.path()
        try:
            rows = self.engines.options(mode, self._inputs(path))
        except engine_bridge.EnginesProblem as problem:
            self.options_note.setText(self.sentence(problem))
            self._sync()
            return
        languages = [row for row in rows if row[0] == "language"]
        formats = [row for row in rows if row[0] == "format"]
        self._fill(self.language, languages)
        self._fill(self.format, formats)
        refused = [row for row in (languages if mode != engine_bridge.CONVERT else formats)
                   if not row[3]]
        self.options_note.setText("" if not refused else tr("engines_options_refused") % "; ".join(
            "%s: %s" % (row[2], row[4] or "") for row in refused[:4]))
        self._sync()

    @staticmethod
    def _fill(box, rows):
        """المتاح بس بيدخل القايمة، والاختيار القديم بيفضل لو لسه موجود."""
        keep = box.currentData()
        box.blockSignals(True)
        box.clear()
        chosen = -1
        for _dimension, value, text, available, _reason in rows:
            if not available:
                continue
            box.addItem(text or value, value)
            if value == keep:
                chosen = box.count() - 1
        box.setCurrentIndex(chosen if chosen >= 0 else (0 if box.count() else -1))
        box.blockSignals(False)

    def _inputs(self, path):
        if not path:
            return {}
        extension = os.path.splitext(path)[1].lower()
        if extension in PDF_EXTS:
            return {"pdf": path}
        if extension in VIDEO_EXTS:
            return {"video": path}
        if extension in SUBTITLE_EXTS:
            return {"subtitles": path}
        return {"image": path}

    def _option_changed(self):
        """اختيار اتغيّر بعد نتيجة: الجملة اللي على الشاشة بقت بتاعة اختيار تاني.

        النتيجة اللي بتفضل معروضة جنب اختيار مختلف بتتقري كأنها نتيجة الاختيار
        الجديد - وده أسوأ من إنها تختفي، لأن اللي شايفها مش هيدوّر على سبب.
        """
        if self.busy:
            return
        if self.result_card.isVisible():
            self.result_card.hide()
            self.result_detail.setText("")
            self.status.setText(tr("idle"))
        self._sync()

    def _out_dir(self):
        chosen = ""
        try:
            chosen = str((self.settings or {}).get("out") or "")
        except Exception:
            chosen = ""
        if chosen and os.path.isdir(chosen):
            return chosen
        return os.path.dirname(self.picker.path()) or os.path.expanduser("~")

    def sentence(self, problem):
        """جملة البرنامج، والتفصيل بتاع الطبقة في سطر تحتها."""
        return self.problem_text(problem.key, problem.detail)

    @staticmethod
    def problem_text(key, detail=""):
        """جملة من جدول البرنامج، وتحتها كلام الطبقة زي ما هو.

        التفصيل ما بيتحوّلش لجملة البرنامج: هو دليل على اللي حصل، والبرنامج
        بيعرضه في سطر لوحده بدل ما يخترع سبب بدله.
        """
        text = tr(key)
        if detail and "%s" in text:
            return text % detail
        return "%s\n%s" % (text, detail) if detail else text

    # ---- التشغيل ----
    def start(self):
        if self.busy or self.locked:
            return
        path = self.picker.path()
        if not path or not os.path.isfile(path):
            self.status.setText(tr("engines_need_file"))
            return
        if not path.lower().endswith(self._extensions()):
            self.status.setText(tr("engines_wrong_file"))
            return
        ready, key, detail = self.engines.ready()
        if not ready:
            self.status.setText(self.problem_text(key, detail))
            return
        mode = self._chosen_mode()
        language = self.language.currentData() or ""
        target = self.format.currentData() or ""
        if mode != engine_bridge.CONVERT and not language:
            self.status.setText(tr("engines_no_language"))
            return
        if mode == engine_bridge.CONVERT and not target:
            self.status.setText(tr("engines_no_format"))
            return
        # الموافقة بتتسأل هنا، في اللحظة، وقبل ما أي حاجة تتبعت. اللي بيتبعت
        # للطبقة بعدها `True` لأن السؤال اتسأل دلوقتي - مش لأن حد وافق قبل كده.
        if mode == engine_bridge.DUB:
            provider = self.engines.online_provider()
            if provider and not self._ask(self, provider, language):
                self.status.setText(tr("tts_consent_refused"))
                return
        self._begin(mode, tr("engines_running"))
        self.runner.start(lambda ctx: self._work(ctx, mode, path, language, target),
                          on_error=self._error_sentence)

    def _work(self, ctx, mode, path, language, target):
        def progress(percent, stage):
            ctx.progress(percent, note=stage or "")

        out_dir = self._out_dir()
        if mode == engine_bridge.READ:
            return self.engines.read(path, language, out_dir, progress=progress,
                                     cancel=ctx.cancel)
        if mode == engine_bridge.DUB:
            return self.engines.speak(path, language, out_dir, fmt="mp3",
                                      consent=lambda _provider, _language: True,
                                      progress=progress, cancel=ctx.cancel)
        return self.engines.convert(path, target, out_dir, progress=progress,
                                    cancel=ctx.cancel)

    def _error_sentence(self, error):
        if isinstance(error, engine_bridge.EnginesProblem):
            return self.sentence(error)
        return "%s\n%s" % (tr("engines_failed"), str(error)[:300])

    # ---- إشارات الشغل ----
    def _on_result(self, value):
        self.last_result = value
        if getattr(value, "cancelled", False):
            self._show_result(tr("engines_cancelled"), ok=False)
            return
        text = tr(value.key) % value.params if value.params else tr(value.key)
        self._show_result(text, ok=True)
        self.result_detail.setText(value.detail or "")

    def _on_failed(self, message):
        self.result_detail.setText("")
        self._show_result(message, ok=False)

    def _on_cancelled(self):
        self.result_detail.setText("")
        self._show_result(tr("engines_cancelled"), ok=False)
