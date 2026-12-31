# -*- coding: utf-8 -*-
"""الشاشة الواحدة: رأس، شريط حالة، تلات أعمدة، وشريط تصدير تحت.

مفيش ويزارد ومفيش تاب لكل خطوة: الطابور على اليمين (في العربي)، السطور في النص،
الفيديو والموجة وتفاصيل السطر على الشمال، والتصدير تحت. أي حاجة عايزها المستخدم
موجودة في نفس الشاشة.
"""
import brand
import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import bidi, theme
from .lines import LinesPanel
from .pipeline_view import PipelineStrip
from .logview import LogDialog
from .media import LineDetail, PlayerCard, Waveform
from .burnpanel import BurnSettings
from .preflight import PreflightDialog
from .queue import QueuePanel
from .state import (DONE, FAILED, REVIEW, RUNNING, WAITING, MODE_TRANSCRIBE,
                    MODE_TRANSCRIBE_TRANSLATE, MODE_TRANSLATE)
from .statusstrip import ToolsStrip
from .strings import tr
from . import widgets
from .widgets import button, label

MODE_KEYS = {MODE_TRANSCRIBE: "mode_transcribe_chip",
             MODE_TRANSCRIBE_TRANSLATE: "mode_transcribe_translate_short",
             MODE_TRANSLATE: "mode_translate_short"}

FORMATS = (("mp4", "fmt_mp4"), ("srt", "fmt_srt"), ("vtt", "fmt_vtt"),
           ("txt", "fmt_txt"), ("docx", "fmt_docx"), ("ass", "fmt_ass"),
           ("ssa", "fmt_ssa"), ("pdf", "fmt_pdf"))


class ExportBar(QtWidgets.QWidget):
    """الشريط السفلي: المسار، الصيغ، عدد السطور المنخفضة، وزرار تصدير واحد."""

    exportRequested = QtCore.Signal(list)
    burnStyleToggled = QtCore.Signal(bool)
    pathRequested = QtCore.Signal()
    lastRunRequested = QtCore.Signal()
    logRequested = QtCore.Signal()
    setupRequested = QtCore.Signal()
    openFileRequested = QtCore.Signal(str)
    stopRequested = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue_empty = False
        self.setObjectName("ExportBar")
        # سطر واحد، والصيغ التمانية في قايمة: الشريط ده كان بيطلب 1367 بكسل
        # على شاشة 1060، والتشيك بوكس لوحده كان 446 منها. القايمة بتحل العرض
        # من غير ما تزوّد سطر (الطول في العمود اللي جنبه محسوب بالملّي)،
        # وكل صيغة لسه بتتظبط من نفس الـcheckbox اللي كانت في السطر.
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        self.export_btn = button("", "PrimaryBlue")
        self.export_btn.setMinimumHeight(38)
        self.export_btn.clicked.connect(self._export)
        # المسار بيتقصّ بـ(…) من النص بدل ما يتقطع عند الحافة، والقص من النص
        # بيسيب الجذر وآخر مجلد - وهما اللي بيقولوا الملف رايح فين.
        self.path = widgets.ElidedLabel("", QtCore.Qt.ElideMiddle)
        self.path.setObjectName("ExportPath")
        # العرض الأدنى (١٢٠) جزء من السلوك: على ٤٠ بكسل القص من النص بياكل
        # الطرفين اللي المفروض يفضلوا.
        self.path.setMinimumWidth(120)
        self.path.mouseReleaseEvent = lambda _e: self.pathRequested.emit()
        self.count = label("", "ExportCount")
        self.title = label("", "DetailMeta")
        self.checks = {}
        # الصناديق دي بتتحط في نافذة التصدير (ExportOptions تحت)، مش في قايمة
        # منبثقة. القايمة والـQWidgetAction اللي كانوا حوالينها فضلوا من
        # التصميم القديم: `setDefaultWidget` بيملك الويدجت، فالويدجت بيفضل
        # مخفي حتى بعد ما النافذة تحطه في تخطيطها - وثمانية صناديق صيغة
        # اختفوا من المنتج كله والسويت كلها خضراء.
        for key, text_key in FORMATS:
            box = QtWidgets.QCheckBox()
            box.setObjectName("ExportCheck")
            box.setProperty("text_key", text_key)
            box.setChecked(key in ("mp4", "srt"))
            self.checks[key] = box
        self.last_run_btn = button("", "Mini")
        self.last_run_btn.clicked.connect(self.lastRunRequested.emit)
        self.last_run_btn.setEnabled(False)
        self._last_run_kind = "none"
        self._last_run_reason = ""
        self.setup_btn = button("", "Mini")
        self.setup_btn.clicked.connect(self.setupRequested.emit)
        self.log_btn = button("", "Mini")
        self.log_btn.clicked.connect(self.logRequested.emit)
        # زرار إيقاف ظاهر طول ما فيه شغل (دفعة، حرق، مزامنة). كان فيه
        # cancelRequested في النافذة وما كانش فيه أي حاجة بتبعته.
        self.stop_btn = button("", "Danger")
        self.stop_btn.clicked.connect(self.stopRequested.emit)
        self.stop_btn.hide()
        self.style_btn = QtWidgets.QPushButton("\u2699")
        self.style_btn.setObjectName("Mini")
        self.style_btn.setCheckable(True)
        self.style_btn.setToolTip(tr("burn_style"))
        self.last_run_btn.setText(tr("last_run_folder") if self._last_run_kind == "folder"
                                  else tr("last_run_open"))
        self.log_btn.setText(tr("nav_log"))
        self.setup_btn.setText(tr("setup_open"))
        self.style_btn.toggled.connect(self.burnStyleToggled.emit)

        # الشريط زرار واحد بس. الصيغ وفولدر الحفظ انتقلوا للنافذة اللي
        # الزرار بيفتحها: كانوا بيدفعوا الشريط لـ١٢٤٠ بكسل ويخلّوا الزرار
        # والكلام يتزنقوا فوق بعض.
        self.options = ExportOptions(self)
        self.options.accepted.connect(self._export_accepted)
        for box in self.checks.values():
            box.toggled.connect(self._refresh_label)
        layout.addWidget(self.export_btn)
        layout.addWidget(self.stop_btn)
        layout.addStretch(0)
        layout.addWidget(self.count)
        layout.addWidget(self.last_run_btn)
        layout.addWidget(self.setup_btn)
        layout.addWidget(self.log_btn)
        layout.addWidget(self.style_btn)
        self.retranslate()
        # الشريط بيتعمل قبل ما الطابور يتحمّل: الحالة الأولى «مفيش ملف».
        self.set_queue_empty(True)

    def set_running(self, running):
        """بيبان زرار الإيقاف بس وقت الشغل، وبيختفي أول ما يخلص."""
        self.stop_btn.setVisible(bool(running))

    def set_queue_empty(self, empty):
        """طابور فاضي: مفيش حاجة تتصدّر، فالزرار بيتقفل وبيقول ليه.

        الزرار كان بيفتح نافذة التصدير كاملة ويسأل عن الصيغة، وبعدها يقول
        مفيش ملف - ضغطة على زرار شغّال بتنتهي برسالة إن مفيش حاجة تعملها.
        الحالة بتتخزن عشان `retranslate` و`_refresh_label` ما يرجّعوش الزرار
        مفتوح من غير ما يعرفوا.
        """
        self._queue_empty = bool(empty)
        self.export_btn.setEnabled(not self._queue_empty)
        self._refresh_label()

    def retranslate(self):
        self.stop_btn.setText(tr("stop_word"))
        self.title.setText(tr("export_word"))
        self.export_btn.setText(tr("burn_and_export"))
        # الزرارين دول كانوا بيتكتبوا وقت البناء بس، فكانوا بيفضلوا عربي
        # بعد ما الواجهة تتحوّل إنجليزي.
        self.log_btn.setText(tr("nav_log"))
        self.setup_btn.setText(tr("setup_open"))
        for key, text_key in FORMATS:
            self.checks[key].setText(tr(text_key))
        self.style_btn.setToolTip(tr("burn_style"))
        self.last_run_btn.setText(tr("last_run_folder") if self._last_run_kind == "folder"
                                  else tr("last_run_open"))
        self.last_run_btn.setToolTip(self._last_run_reason or
                                     ("" if self.last_run_btn.isEnabled()
                                      else tr("why_last_run_disabled")))
        self.options.retranslate()
        self._refresh_label()

    def set_last_run(self, kind, enabled, reason=""):
        """آخر حرق: الزرار بيقول «فيديو» أو «فولدر»، ومقفول لما مفيش حاجة.

        والمقفول بيقول سببه في التلميح: زرار موجود وميت من غير سبب هو نفسه
        العيب اللي في التقرير، والمستخدم مش عارف ينطره إيه.
        """
        self._last_run_kind = str(kind or "none")
        self._last_run_reason = "" if enabled else str(reason or tr("why_last_run_disabled"))
        self.last_run_btn.setText(tr("last_run_folder") if kind == "folder"
                                  else tr("last_run_open"))
        self.last_run_btn.setEnabled(bool(enabled))
        self.last_run_btn.setToolTip(self._last_run_reason)

    def set_path(self, path):
        self._full = str(path or "")
        # المسار كله في عزل LTR جوّه الجملة: المقاطعات بترجع ترتيبها من الجذر
        # لآخر مجلد، والجملة نفسها بتفضل باتجاه الواجهة - لو قلبنا اتجاه
        # اللابل كله، حرف الجر «إلى» بيروح على الشمال والجملة تتقري من آخرها.
        self.path.setText(tr("to_path") % bidi.isolate(bidi.path_segments(self._full)))
        self.path.setToolTip(self._full)

    def set_counts(self, low, total):
        # مفيش سطور خالص: مفيش حاجة تتقال. «كل السطور تمام» على طابور فاضي
        # جملة بتطمن على حاجة مش موجودة.
        if not int(total or 0):
            self.count.setText("")
            return
        if low:
            self.count.setText("\u25cf " + (tr("low_left") % int(low)))
        else:
            self.count.setText(tr("low_none"))

    def set_format_available(self, key, available, reason=""):
        """صيغة مش متاحة على الجهاز ده: الشيب يتقفل والسبب في التلميح."""
        box = self.checks.get(key)
        if box is None:
            return
        box.setEnabled(bool(available))
        box.setToolTip("" if available else str(reason or ""))
        if not available:
            box.setChecked(False)

    def chosen(self):
        return [key for key, _text in FORMATS if self.checks[key].isChecked()]

    def _refresh_label(self):
        """الزرار بيقول هيتعمل إيه: الصيغ المختارة جنبه."""
        keys = [key.upper() for key in self.chosen()]
        text = tr("export_go")
        if keys:
            text = "%s  \u00b7  %s" % (text, " + ".join(keys))
        self.export_btn.setText(text)
        self.export_btn.setToolTip(tr("export_no_file")
                                   if self._queue_empty else text)

    def _export(self):
        # Non-blocking on purpose. exec() cannot return without a human or an
        # event loop driving the dialog, so anything that reaches this button on
        # a headless runner waits forever, and a modal that freezes the window
        # while the user picks a format is worse than one that does not. open()
        # returns at once and the accepted signal carries the choice; the
        # connection is made once, next to the dialog it belongs to.
        self.options.open()

    def _export_accepted(self):
        self.exportRequested.emit(self.chosen())


class ExportOptions(QtWidgets.QDialog):
    """نافذة التصدير: الصيغ وفولدر الحفظ.

    الشريط السفلي بقى زرار واحد؛ اللي كان متكدّس جنبه (٨ صناديق صيغة
    والمسار) مكانه هنا، مرة واحدة، والاختيار بيفضل محفوظ في الصناديق.
    """

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.setObjectName("ExportOptions")
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)
        self.title = label("", "H2")
        self.hint = label("", "Muted", wrap=True)
        root.addWidget(self.title)
        root.addWidget(self.hint)

        grid = QtWidgets.QGridLayout()
        grid.setSpacing(8)
        for index, (key, _text) in enumerate(FORMATS):
            grid.addWidget(bar.checks[key], index // 4, index % 4)
        root.addLayout(grid)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.folder_caption = label("", "Muted")
        row.addWidget(self.folder_caption)
        row.addWidget(bar.path, 1)
        self.change_btn = button("", "Mini")
        self.change_btn.clicked.connect(bar.pathRequested.emit)
        row.addWidget(self.change_btn)
        root.addLayout(row)

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.go_btn = buttons.button(QtWidgets.QDialogButtonBox.Ok)
        self.go_btn.setObjectName("PrimaryBlue")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self.retranslate()

    def retranslate(self):
        self.setWindowTitle(tr("export_options_title"))
        self.title.setText(tr("export_options_title"))
        self.hint.setText(tr("export_options_hint"))
        self.folder_caption.setText(tr("to_path_short"))
        self.change_btn.setText(tr("export_change_folder"))
        self.go_btn.setText(tr("export_go"))


class Workspace(QtWidgets.QWidget):
    """النافذة كلها من جوه. MainWindow بيلفّها وبيوصلها بالمحرك."""

    addFilesRequested = QtCore.Signal()
    clearQueueRequested = QtCore.Signal()
    startRequested = QtCore.Signal()
    pauseRequested = QtCore.Signal()
    redoRequested = QtCore.Signal(int)
    # ملف واحد بيخرج من الطابور: الرقم هو اللي بيقول أنهي ملف. إشارة تانية
    # غير cancelRequested، لأن دي بتوقف الشغل كله ومفيهاش رقم.
    removeFileRequested = QtCore.Signal(int)
    cancelRequested = QtCore.Signal()
    fileSelected = QtCore.Signal(int)
    logRequested = QtCore.Signal(int)
    setupRequested = QtCore.Signal()
    retryRequested = QtCore.Signal(int)
    exportRequested = QtCore.Signal(list)
    previewRequested = QtCore.Signal()
    recheckRequested = QtCore.Signal()
    subtitleEditRequested = QtCore.Signal()
    seekRequested = QtCore.Signal(float)
    settingsRequested = QtCore.Signal()
    presetRequested = QtCore.Signal()
    # قالب العميل: الشيب في شريط العنوان بيفتح قايمة القوالب المحفوظة.
    # قبل كده كان بيفتح حوار «قبل البدء» - يعني زرار اسمه قالب بيفتح نافذة
    # قبل ما الشغل يبدأ، ومفيش مكان تختار منه قالب وأنت شايف اللي عندك.
    presetPicked = QtCore.Signal(str)
    presetSaveRequested = QtCore.Signal()
    pathRequested = QtCore.Signal()
    lastRunRequested = QtCore.Signal()
    openFileRequested = QtCore.Signal(str)

    def __init__(self, engine, settings, batch, lineset, parent=None):
        super().__init__(parent)
        # الشريط بيتحدّث قبل ما الليبل ده يتولد، والقراءة المباشرة محتاجة
        # إنه يكون معرّف من الأول - None معناها «لسه مفيش»، مش «مش موجود».
        self.media_state = None
        self.queue_layout = None
        # الطي اللي التخطيط عمله بيتفك لما النافذة تتوسّع؛ الطي اللي الشخص
        # عمله ما بيتفكّش. من غير التمييز ده، نافذة صغيرة في أول رسمة بتسيب
        # البانلين مطويين على شاشة كبيرة، وكل قياس بعدها بيتاخد على الطي.
        self._folded_by_layout = False
        # أثناء قياس الحارس: لا طي تلقائي، البانلين بيتقاسوا في حالتهم المفتوحة.
        self._measuring = False
        self._from_playback = False
        self.engine = engine
        self.settings = settings
        self.batch = batch
        self.lineset = lineset
        self._asking_media_need = False
        self.setObjectName("Root")

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())

        self.tools = ToolsStrip(engine)
        wrap = QtWidgets.QWidget()
        wrap_layout = QtWidgets.QVBoxLayout(wrap)
        wrap_layout.setContentsMargins(10, 0, 10, 0)
        wrap_layout.setSpacing(4)
        wrap_layout.addWidget(self.tools)
        root.addWidget(wrap)

        body = QtWidgets.QWidget()
        body_layout = QtWidgets.QHBoxLayout(body)
        body_layout.setContentsMargins(10, 6, 10, 6)
        body_layout.setSpacing(10)
        self.queue = QueuePanel(batch)
        # البدء من جنب القايمة بيبدأ على طول. الوضع والقالب متسابين في
        # الشرائح فوق لو الشخص عايز يغيّرهم قبل ما يدوس.
        self.queue.startRequested.connect(self.startRequested.emit)
        self.queue.pauseRequested.connect(self.pauseRequested.emit)
        self.queue.redoRequested.connect(self.redoRequested.emit)
        self.queue.cancelRequested.connect(self.removeFileRequested.emit)
        self.queue.addRequested.connect(self.addFilesRequested.emit)
        self.queue.clearRequested.connect(self.clearQueueRequested.emit)
        self.queue.fileSelected.connect(self.fileSelected.emit)
        self.queue.logRequested.connect(self.logRequested.emit)
        self.queue.openFileRequested.connect(self.openFileRequested.emit)
        self.queue.retryRequested.connect(self.retryRequested.emit)
        self.lines = LinesPanel(lineset)
        self.pipeline_strip = PipelineStrip()
        self.queue.add_progress(self.pipeline_strip)
        self.lines.seekRequested.connect(self.seekRequested.emit)
        self.lines.undoRequested.connect(self._undo)
        self.lines.redoRequested.connect(self._redo)
        self.media = self._build_media()
        # عمود الطابور: الطابور فوق، وبانل المتابعة تحته. المتابعة بتحط
        # ناتجها في الطابور، فمكانها جنبه مش في التطبيق كله.
        queue_column = QtWidgets.QWidget()
        queue_layout = QtWidgets.QVBoxLayout(queue_column)
        queue_layout.setContentsMargins(0, 0, 0, 0)
        queue_layout.setSpacing(6)
        queue_layout.addWidget(self.queue, 1)
        self.queue_layout = queue_layout
        # الطي بيفتح ويقفل من غير resize، فالعرض بيتظبط عند التغيير نفسه.
        self.queue.collapsedChanged.connect(lambda _on: self._apply_column_widths())
        self.watch_slot = QtWidgets.QVBoxLayout()
        self.watch_slot.setContentsMargins(0, 0, 0, 0)
        self.watch_slot.setSpacing(6)
        queue_layout.addLayout(self.watch_slot)
        body_layout.addWidget(queue_column)
        body_layout.addWidget(self.lines, 1)
        body_layout.addWidget(self.media)
        root.addWidget(body, 1)

        self.burn_panel = BurnSettings(engine, settings)
        self.burn_panel.hide()
        self.burn_panel.styleChanged.connect(self._style_changed)
        self.burn_panel.previewRequested.connect(self.previewRequested.emit)
        self.burn_panel.recheckRequested.connect(self.recheckRequested.emit)
        self.burn_panel.subtitleEditRequested.connect(self.subtitleEditRequested.emit)
        self.burn_panel.burnRequested.connect(lambda: self.exportRequested.emit(["mp4"]))
        panel_wrap = QtWidgets.QWidget()
        panel_layout = QtWidgets.QVBoxLayout(panel_wrap)
        panel_layout.setContentsMargins(10, 0, 10, 6)
        panel_layout.setSpacing(0)
        panel_layout.addWidget(self.burn_panel)
        root.addWidget(panel_wrap)

        self.export_bar = ExportBar()
        self.export_bar.exportRequested.connect(self.exportRequested.emit)
        self.export_bar.stopRequested.connect(self.cancelRequested.emit)
        self.export_bar.burnStyleToggled.connect(self._toggle_burn_panel)
        self.export_bar.pathRequested.connect(self.pathRequested.emit)
        self.export_bar.lastRunRequested.connect(self.lastRunRequested.emit)
        self.export_bar.logRequested.connect(lambda: self.logRequested.emit(-1))
        self.export_bar.setupRequested.connect(self.setupRequested.emit)
        # الشريط بيتحط في تخطيط النافذة تحت منطقة السكرول (window.py)، مش هنا:
        # جوه المساحة كان بيسكرول مع المحتوى ويطلع برّه النافذة.

        self.batch.changed.connect(self.refresh)
        # العتبة بتتحسب من طلب البانل مفتوح، وطلب الطابور بيكبر لما تدخله
        # ملفات - فإضافة ملفات بتغيّر العتبة من غير أي resize، والقرار لازم
        # يتاخد تاني وإلا نافذة ضيقة بيفضل فيها البانلين مفتوحين والمحتوى
        # مش داخل.
        self.batch.changed.connect(self._fold_the_panels_if_narrow)
        self.batch.changed.connect(self._apply_column_widths)
        self.lineset.changed.connect(self.refresh_counts)
        self.lineset.selectionChanged.connect(self._selection)
        self.retranslate()
        self.refresh()

    # ---------- بناء ----------
    def _build_header(self):
        header = QtWidgets.QWidget()
        header.setObjectName("Header")
        header.setFixedHeight(44)
        layout = QtWidgets.QHBoxLayout(header)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)
        self.brand = label(brand.ui("{product}"), "Brand")
        self.preset_chip = QtWidgets.QPushButton()
        self.preset_chip.setObjectName("HeaderChip")
        self.preset_chip.setCursor(QtCore.Qt.PointingHandCursor)
        self.preset_menu = QtWidgets.QMenu(self.preset_chip)
        self.preset_menu.setObjectName("PresetMenu")
        self.preset_menu.aboutToShow.connect(self.fill_preset_menu)
        self.preset_chip.setMenu(self.preset_menu)
        self.preset_pick_actions = []
        self.mode_chip = QtWidgets.QPushButton()
        self.mode_chip.setObjectName("HeaderChip")
        self.mode_chip.setProperty("mode", "true")
        self.mode_chip.setCursor(QtCore.Qt.PointingHandCursor)
        self.mode_chip.clicked.connect(self.presetRequested.emit)
        self.settings_btn = QtWidgets.QPushButton("\u2699")
        self.settings_btn.setObjectName("HeaderChip")
        self.settings_btn.setCursor(QtCore.Qt.PointingHandCursor)
        self.settings_btn.clicked.connect(self.settingsRequested.emit)
        layout.addWidget(self.brand)
        layout.addWidget(self.preset_chip)
        layout.addWidget(self.mode_chip)
        layout.addStretch(1)
        layout.addWidget(self.settings_btn)
        return header

    def _build_media(self):
        panel = QtWidgets.QWidget()
        panel.setObjectName("MediaPanel")
        self.media = panel
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        # راس المعاينة: زرار الطي وحالة بتفضل ظاهرة وهو مطوي. الحالتين اللي
        # المعاينة هي المكان الوحيد ليهم: شغل ماشي، وفيديو مش عارف يفتح.
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(6)
        self.media_state = label("", "Hint")
        self.media_toggle = widgets.keep_its_width(button("", "Mini"))
        self.media_toggle.clicked.connect(
            lambda: self.set_media_collapsed(not self.media_collapsed()))
        head.addWidget(self.media_state, 1)
        head.addWidget(self.media_toggle)
        layout.addLayout(head)
        self.media_head = head
        body = QtWidgets.QWidget()
        body_layout = QtWidgets.QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(8)
        self.media_body = body
        layout.addWidget(body, 1)
        layout = body_layout
        self.player = PlayerCard()
        # الحالة المحفوظة هي اللي المفتاح بيقف عليها، مش الافتراضي: كان
        # بيرجع مفتوح كل إقلاع مهما كان الشخص قافله.
        self.player.set_follow(bool(self.settings.get("video_follows_line", True)))
        self.player.followChanged.connect(self._follow_changed)
        # الصورة بتتبع الوقت: كل ما المشغّل يتقدّم، السطر اللي تحت المؤشر
        # بيتعرض على الصورة، والقايمة بتتعلّم عليه، والموجة بتتحرك.
        self.player.set_cue_lookup(self.cue_at)
        self.player.cueFollowed.connect(self._on_cue_followed)
        layout.addWidget(self.player)
        self.waveform = Waveform()
        self.player.positionMoved.connect(self.waveform.set_position)
        self.waveform.seekRequested.connect(self.seekRequested.emit)
        self.waveform.lineClicked.connect(self.lines.select_source)
        layout.addWidget(self.waveform)
        self.detail = LineDetail()
        self.detail.timeChanged.connect(self._time_changed)
        self.detail.flagToggled.connect(self.lineset.toggle_flag)
        layout.addWidget(self.detail, 1)
        self._media_collapsed = False
        self.set_media_collapsed(False)
        return panel

    def media_collapsed(self):
        return bool(self._media_collapsed)

    def set_media_collapsed(self, collapsed):
        """المعاينة بتتطبق لشريط: اللي بيحصل فيها بيفضل مكتوب.

        الشريط بيعرض حاجتين بس، لأنهم الحاجتين اللي مفيش مكان تاني ليهم:
        إن فيه شغل ماشي، وإن الفيديو مش عارف يفتح. الأعداد نفسها في الطابور.
        """
        self._media_collapsed = bool(collapsed)
        self.media_body.setVisible(not self._media_collapsed)
        # العرض بيتبع الحالة، مش بينتظر resize يجي من نفسه.
        self._apply_column_widths()
        self.media_toggle.setText(tr("queue_expand") if self._media_collapsed
                                  else tr("queue_collapse"))
        self.media_toggle.setToolTip(tr("media_expand_tip") if self._media_collapsed
                                     else tr("media_collapse_tip"))
        policy = (QtWidgets.QSizePolicy.Maximum if self._media_collapsed
                  else QtWidgets.QSizePolicy.Expanding)
        self.media.setSizePolicy(QtWidgets.QSizePolicy.Preferred, policy)
        self.refresh_media_state()

    def refresh_media_state(self):
        """نص الشريط: الفشل الأول، وبعده الشغل الماشي، وبعده ولا حاجة."""
        if self.media_state is None:
            return
        text = ""
        message = str(getattr(self.player, "message", "") or "")
        if message:
            text = message
        elif getattr(self.queue, "batch", None) is not None:
            files = self.queue.batch.files
            if any(entry.state in (WAITING, RUNNING) for entry in files) and files:
                text = bidi.count("%d" % self.queue.batch.finished_count(),
                                  tr("of_word") + " " + bidi.isolate(str(len(files))))
        self.media_state.setText(text)
        self.media_state.setVisible(bool(text))

    # ---------- نصوص ----------
    def add_watch_panel(self, panel):
        """بانل المتابعة بيدخل تحت الطابور، لأن ناتجه بيتحوّل لملف في الطابور."""
        self.watch_slot.addWidget(panel)

    def retranslate(self):
        # الاسم بيتقرا بخط اللغة اللي شغالة، فتبديل اللغة لازم يعيد كتابته
        # زي أي لابل تاني في النافذة - وإلا النافذة بتقول اسمين.
        self.brand.setText(brand.ui("{product}"))
        # زرار طي الوسائط زيه زي زرار الطي في الطابور: نصه كان بيتكتب وقت
        # البناء ووقت الطي بس، فبيفضل بلغة قديمة بعد تغيير اللغة.
        self.media_toggle.setText(tr("queue_expand") if self._media_collapsed
                                  else tr("queue_collapse"))
        self.media_toggle.setToolTip(tr("media_expand_tip") if self._media_collapsed
                                     else tr("media_collapse_tip"))
        widgets.keep_its_width(self.media_toggle)
        self.queue.retranslate()
        self.lines.retranslate()
        self.player.retranslate()
        self.detail.retranslate()
        self.burn_panel.retranslate()
        self.export_bar.retranslate()
        self.tools.retranslate()
        self.settings_btn.setToolTip(tr("nav_settings"))
        self.refresh()

    def fill_preset_menu(self):
        """قايمة الشيب: القوالب المحفوظة، والقالب الحالي، ومدخل تعديله.

        الشيب بيدّعي إنه قايمة (الاسم + ▾)، فبيبقى قايمة فعلًا: كل قالب
        محفوظ بيتبدّل من هنا على طول، من غير أي نافذة. الحوار بيفضل للحاجة
        اللي محتاجة كتابة: اسم قالب جديد، أو تعديل القالب نفسه.
        """
        menu = self.preset_menu
        menu.clear()
        self.preset_pick_actions = []
        current = self.batch.preset.name
        try:
            saved = sorted(self.batch.presets())
        except Exception:
            saved = []
        if current and current not in saved:
            # القالب اللي شغال مش محفوظ باسم: يبان في القايمة علامة على اللي
            # هو شغال بيه، من غير ما يبقى اختيار بيعمل حاجة
            live = menu.addAction(current)
            live.setCheckable(True)
            live.setChecked(True)
            live.setEnabled(False)
            self.preset_pick_actions.append(live)
        for name in saved:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name == current)
            action.setData(name)
            action.triggered.connect(lambda _checked=False, picked=name: self.presetPicked.emit(picked))
            self.preset_pick_actions.append(action)
        if not saved and not current:
            empty = menu.addAction(tr("preset_none"))
            empty.setEnabled(False)
        menu.addSeparator()
        save = menu.addAction(tr("preset_menu_save"))
        save.triggered.connect(lambda _checked=False: self.presetSaveRequested.emit())
        edit = menu.addAction(tr("preset_menu_edit"))
        edit.triggered.connect(lambda _checked=False: self.presetRequested.emit())
        return menu

    def refresh(self):
        preset = self.batch.preset
        # السهم مش في النص: الزرار اللي ليه قايمة بيرسم سهمه بنفسه، والاتنين
        # مع بعض بيبقوا سهمين ورا بعض
        self.preset_chip.setText(preset.name or tr("preset_none"))
        self.preset_chip.setToolTip(tr("preset_chip_hint"))
        self.mode_chip.setText(tr(MODE_KEYS.get(self.batch.mode, "mode_transcribe_chip")))
        # شيبس الوضع بتفتح شاشة «قبل البدء»، والشاشة دي عن تشغيل. من غير ملفات
        # مفيش تشغيل، فالزرار بيتقفل وبيقول ليه بدل ما يبقى ضغطة من غير رد.
        has_files = bool(getattr(self.batch, "files", ()))
        self.mode_chip.setEnabled(has_files)
        self.mode_chip.setToolTip(
            tr("mode_chip_hint") if has_files else tr("why_start_empty"))
        self.export_bar.set_path(preset.out_dir or self._default_out())
        # نفس الحالة اللي شيبس الوضع بتقراها: من غير ملفات مفيش حاجة تتصدّر.
        self.export_bar.set_queue_empty(not has_files)
        self.refresh_counts()
        self.player.set_style(self._style())
        self.detail.set_style(self._style())

    def refresh_counts(self):
        self.export_bar.set_counts(self.lineset.low_count(), len(self.lineset))

    def _default_out(self):
        try:
            return self.engine.output_dir()
        except Exception:
            return ""

    def _style(self):
        style = self.burn_panel.style()
        style["color"] = dict(self._colors()).get(style.get("color_label"), "#FFFFFF")
        style["label"] = self.burn_panel.preset.currentText() or tr("style_word")
        return style

    def _colors(self):
        try:
            return list(self.engine.burn_colors())
        except Exception:
            return [("White", "#FFFFFF")]

    # ---------- أحداث ----------
    def _toggle_burn_panel(self, shown):
        self.burn_panel.setVisible(bool(shown))

    def _style_changed(self, _style):
        self.player.set_style(self._style())
        self.detail.set_style(self._style())

    def _undo(self):
        if self.lineset.undo():
            self.refresh_counts()

    def _redo(self):
        if self.lineset.redo():
            self.refresh_counts()

    def _time_changed(self, index, field, seconds):
        self.lineset.set_time(index, field, seconds)
        self.show_line(index)

    def _follow_changed(self, follow):
        # المفتاح بيتحفظ: مفتاح بيرجع لحالته الافتراضية كل إقلاع مش مفتاح.
        self.settings["video_follows_line"] = bool(follow)
        try:
            saved = self.engine.save_settings(self.settings)
        except Exception:
            saved = False
        if saved is False:
            # الرفض بيتقال في اللوج، والضغطة نفسها بتشتغل: مفيش حاجة بتتبلع.
            try:
                self.engine.log("Settings not saved: video_follows_line=%r"
                                % (bool(follow),))
            except Exception:
                pass
        if follow:
            self._selection(self.lineset.selected)

    def cue_at(self, seconds):
        """السطر اللي بيغطي اللحظة دي: (فهرسه، السطر) أو لا شيء.

        السطور مرتبة بالبداية، فبنقف على آخر سطر بدايته ≤ اللحظة بدل ما نمشي
        على الملف كله مع كل إطار (ملف ٢٣ دقيقة فيه ١٣١ سطر).
        """
        rows = self.lineset.lines
        if not rows:
            return None
        moment = float(seconds or 0.0)
        low, high = 0, len(rows) - 1
        found = -1
        while low <= high:
            middle = (low + high) // 2
            if float(rows[middle].start) <= moment:
                found = middle
                low = middle + 1
            else:
                high = middle - 1
        for index in range(max(0, found), -1, -1):
            row = rows[index]
            if float(row.start) <= moment <= float(row.end):
                return index, row
            if found - index > 40:
                break
        return None

    def _on_cue_followed(self, index):
        """القايمة بتتعلّم على السطر اللي الفيديو واقف عنده، من غير ما ترجّعه."""
        if not (0 <= int(index) < len(self.lineset.lines)):
            return
        self._from_playback = True
        try:
            self.lines.select_source(int(index), seek=False)
        finally:
            self._from_playback = False

    def _selection(self, index):
        line = self.lineset.at(index)
        self.detail.show_line(index, line, self._style())
        self.detail.set_style(self._style())
        self.waveform.set_selected(index + 1)
        if line is not None:
            self.player.show_cue(index, line.text)
            self.waveform.set_position(line.start)
            # السطر اللي المستخدم اختاره بإيده هو اللي بيرجّع المشغّل.
            # الاختيار اللي جاي من الفيديو نفسه ما بيرجّعوش.
            if self.player.follow and not self._from_playback:
                self.player.seek(line.start)

    def refresh_pipeline(self, entry):
        """المراحل بتتحدّث في الطابور وفي النص مع بعض."""
        self.queue.refresh_stages(entry)
        if entry is not None and self.batch.current() is entry:
            self.pipeline_strip.refresh(entry)

    # ---------- تحميل ملف في الشاشة ----------
    def show_line(self, index):
        line = self.lineset.at(index)
        self.detail.show_line(index, line, self._style())

    def load_file(self, entry):
        """ملف اتختار من الطابور: نحمّل ترجمته ونرسم موجته وفيديوه.

        False لما المحرر يرفض التبديل: تعديل في الملف المفتوح ما اتكتبش،
        وسطر من الملف التاني كان هياخد مكانه من غير ما حد يشوف.
        """
        if entry is None:
            return True
        if entry.srt and os.path.isfile(entry.srt):
            if self.lineset.load(entry.srt) is None:
                return False
        elif self.lineset.clear() is None:
            return False
        rows = self.lineset.lines
        self.waveform.set_data(rows, entry.duration or (rows[-1].end if rows else 0.0),
                              selected=self.lineset.selected + 1)
        self.player.set_duration(entry.duration or (rows[-1].end if rows else 0.0))
        self.player.set_position(0)
        # المحروق لو موجود: المستخدم يشوف اللي هيشحنه، مش الأصل بس
        burned = str(getattr(entry, "burned", "") or "")
        loaded = bool(burned and os.path.isfile(burned) and self.player.load_burned(burned))
        if not loaded:
            loaded = self.player.load_video(entry.path)
        # الفيديو بقى على السطح وبيحرق السطر حي: المعاينة الصغيرة بتتنازل
        self.detail.set_has_video(bool(loaded))
        if rows:
            self.lines.select_source(0)
            self._selection(0)
        else:
            self.detail.show_line(-1, None, self._style())
            self.player.show_cue(None, "")
        self.refresh_counts()
        self.pipeline_strip.refresh(entry)
        return True

    def set_waveform_peaks(self, peaks):
        self.waveform.peaks = list(peaks or [])
        self.waveform.update()

    # أقل عرض بيشيل البانلين مفتوحين، مقاس على 1280x800 بالملفات في الطابور:
    # 100% -> 1163 إنجليزي / 1172 عربي، 140% -> 1563 / 1549. الرقم ده هو
    # العتبة: تحتيه المحتوى بيطلب أكتر من اللي النافذة بتديه، فالبانلين
    # بيتطبقوا لوحدهم. تست في tests/test_the_queue_can_collapse.py بيقيس
    # الجدول ده تاني، فلو الجدول والقياس اختلفوا التست بيحمر.
    # المقاس نقطة ثابتة: العرض اللي عنده "المحتوى بيطلب اللي هو بياخده" - لأن
    # عرض البانلين نفسه بيتحسب من عرض المساحة. بالسكان: 100% -> 1199 إنجليزي /
    # 1160 عربي، 140% -> 1563 / 1549.
    BOTH_OPEN_NEED = {100: (1199, 1160), 140: (1563, 1549)}

    def media_open_need(self):
        """أقل عرض للوسائط مفتوحة - بنفس طريقة الطابور."""
        if not self.media_collapsed():
            return self.media.minimumSizeHint().width()
        if self._asking_media_need:
            return self.media.minimumSizeHint().width()
        self._asking_media_need = True
        try:
            self.set_media_collapsed(False)
            return self.media.minimumSizeHint().width()
        finally:
            self.set_media_collapsed(True)
            self._asking_media_need = False

    def both_open_need(self):
        """أقل عرض للمحتوى والبانلين مفتوحين، عند مقاس الخط الحالي."""
        scale = QtWidgets.QApplication.instance().font().pointSizeF()
        scale = max(80.0, min(200.0, scale * 10.0))
        low, high = min(self.BOTH_OPEN_NEED), max(self.BOTH_OPEN_NEED)
        en_low, ar_low = self.BOTH_OPEN_NEED[low]
        en_high, ar_high = self.BOTH_OPEN_NEED[high]
        import i18n
        arabic = i18n.language() == "ar"
        if scale <= low:
            return ar_low if arabic else en_low
        if scale >= high:
            return ar_high if arabic else en_high
        ratio = (scale - low) / float(high - low)
        base = ar_low if arabic else en_low
        top = ar_high if arabic else en_high
        return int(round(base + (top - base) * ratio))

    def _body_chrome(self):
        """هوامش جسم المساحة والفراغات بين الأعمدة - من التخطيط مش رقم."""
        layout = self.lines.parentWidget().layout()
        margins = layout.contentsMargins()
        return margins.left() + margins.right() + layout.spacing() * 2

    def both_open_need(self):
        """اللي المحتوى بيطلبه: مجموع أقل عرض لكل بانل **مفتوح** + الهوامش.

        كل رقم من Qt نفسها (`minimumSizeHint` مع العناصر المخفية محسوبة)،
        فمفيش قواعد أحجام نعيد كتابتها ومفيش جدول ومفيش معادلة. الحارس
        والطي بيقروا الرقم ده نفسه.
        """
        return (self.queue.open_need()
                + self.lines.minimumSizeHint().width()
                + self.media_open_need()
                + self._body_chrome())

    def _a_file_failed(self):
        """فيه ملف فشل في القايمة؟ الطي التلقائي بيسأل قبل ما يطبق الطابور."""
        try:
            return any(entry.state == FAILED for entry in self.queue.batch.files)
        except Exception:
            return False

    def _fold_the_panels_if_narrow(self):
        """نافذة أضيق من اللي المحتوى بيطلبه: البانلين بيتطبقوا لوحدهم.

        مش بيرجعوا لوحدهم لما النافذة تتوسّع: الطي قرار الشخص كمان، والرجوع
        الغصب بياخد منه الاختيار.
        """
        # قبل أول عرض النافذة لسه بتتقاس بمقاسات مؤقتة، ولو اتطوت هنا بتفضل
        # مطوية على شاشة كبيرة. القرار بيتاخد على مقاس حقيقي بس.
        if not self.isVisible() or self._measuring:
            return
        if self.width() >= self.both_open_need():
            return
        self._folded_by_layout = True
        # الطي التلقائي ما بيخفاش فشل: لو فيه ملف فشل، الطابور بيفضل مفتوح مهما
        # كان عرض النافذة. الوعد اللي الطي بيقدمه هو إنه ما يخبيش فشل، وطي
        # الطابور تاني بعد ما الفشل فتحه هو بالظبط اللي بيكسر الوعد ده - على
        # 1024×720 عند ١٤٠٪ الطابور كان بيرجع مطوي في نفس اللحظة.
        if not self.queue.collapsed() and not self._a_file_failed():
            self.queue.set_collapsed(True)
        if not self.media_collapsed():
            self.set_media_collapsed(True)

    def _release_the_automatic_fold(self):
        """النافذة بقت واسعة تكفي البانلين: الطي اللي التخطيط فرضه بيتفك.

        الطي اللي الشخص عمله بيفضل: القرار بتاعه ما بيتاخدش منه.
        """
        if not self._folded_by_layout:
            return
        if not self.isVisible() or self.width() < self.both_open_need():
            return
        self._folded_by_layout = False
        if self.queue.collapsed():
            self.queue.set_collapsed(False)
        if self.media_collapsed():
            self.set_media_collapsed(False)

    # ---------- الحجم ----------
    def _apply_column_widths(self):
        """عرض العمودين من الحالة الحالية، في مكان واحد.

        القيود هنا بتتظبط بـsetFixedWidth، يعني بتحدد الأدنى والأقصى مع بعض.
        لما الحالة تتغيّر من غير resize، الأقصى القديم بيفضل - والعمود بيتفتح
        وهو لسه على عرض الشريط. عشان كده التغيير بينادي الدالة دي، مش بيستنى
        resize يجي من نفسه.
        """
        # أثناء البناء لسه مفيش تخطيط للعمودين، والقياس على النص مش قياس.
        # وأثناء قياس الحارس: العرض المثبّت هنا بيتحسب من عرض النافذة الحالي،
        # فلو اشتغل جوّه القياس بيرجّع الحارس يعتمد على مكان النافذة اللي
        # بدأت منه - ١٣٥٣ من مكان و١٣٧٧ من مكان تاني لنفس المحتوى.
        if self.queue_layout is None or self._measuring:
            return
        width = self.width()
        queue = max(312, min(380, int(width * 0.28)))
        media = max(320, min(480, int(width * 0.32)))
        # الأدنى = اللي البانل محتاجه. العرض الفعلي = النسبة. الاتنين مش حاجة
        # واحدة: setFixedWidth كان بيحط النسبة في الحد الأدنى كمان، فالحارس
        # بيقيس تفضيل تصميم مش المحتوى (عند 1600: ١٢١٤ بدل ١٠٠٨).
        # الأرضيات بتتحسب تاني هنا: الدالة دي بتشتغل مع كل resize وكل تغيير
        # لغة، وهي المكان الوحيد اللي بيعيد حساب عرض العمود. الحد الأدنى
        # للزرار بيتغيّر مع الخط، والخط بيتغيّر بعد البناء - فاللي بيعيد
        # السؤال لازم يكون اللي بيعيد التخطيط، مش حدث على الزرار.
        for control in (self.media_toggle, self.queue.collapse_btn,
                        self.queue.start_btn, self.queue.pause_btn,
                        self.queue.add_btn, self.queue.clear_btn):
            widgets.keep_its_width(control)
        if self.queue.collapsed():
            self.queue.setFixedWidth(max(180, self.queue.sizeHint().width(),
                                         self.queue.minimumSizeHint().width()))
            self.queue_layout.setStretch(0, 0)
        else:
            need = self.queue.open_need()
            self.queue.setMinimumWidth(need)
            self.queue.setMaximumWidth(max(queue, need))
            self.queue_layout.setStretch(0, 1)
        if self.media_collapsed():
            self.media.setFixedWidth(max(140, self.media.sizeHint().width(),
                                         self.media.minimumSizeHint().width()))
        else:
            need = self.media_open_need()
            self.media.setMinimumWidth(need)
            self.media.setMaximumWidth(max(media, need))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.width()
        # الطابور محتاج ٣٠٠ عشان زراير راسه والشيب تبان كاملة، والفيديو
        # ٣٢٠. الباقي للسطور، وعند ١٠٦٠ بيفضل للسطور ٤٠٠ — أكتر من الحد
        # الأدنى اللي بقى ٣٧٠.
        queue = max(312, min(380, int(width * 0.28)))
        media = max(320, min(480, int(width * 0.32)))
        # النسبة مش حكم على المحتوى: زراير الطابور والعمود اللي جنبه بتكبر مع
        # حجم الخط، وsetFixedWidth بتخفي الحد الحقيقي بتاعهم عن التخطيط، فمهما
        # وسّعت النافذة العمود بيفضل على ٣٨٠ واللي جواه بيتقصّ.
        # الطابور المطبق شريط: عرضه عرض الشريط، والباقي بيروح للمساحة. من غير
        # السطر ده كان setFixedWidth بيرجّعه لعرض العمود الكامل في كل resize،
        # فالطي بيوفّر طول بس - والعمود مش بيرجع.
        self._apply_column_widths()
        # سطح الفيديو بياخد نسبته، وبينزل مع نافذة قصيرة بدل ما يزق اللي تحته
        self._fold_the_panels_if_narrow()
        self._release_the_automatic_fold()
        self._apply_column_widths()
        height = int(max(120, min(180, (media - 20) * 9 / 16.0)))
        self.player.surface.setMinimumHeight(120)
        self.player.surface.setMaximumHeight(height)
        # الفيديو بياخد مساحته من sizeHint بتاعه (16:9)، والتفاصيل بتاخد
        # الباقي. من غير setMaximumHeight هنا: تغيير حدّ جوه resizeEvent
        # بيعمل دورة تخطيط تانية ويرجّع resize من الأول.
