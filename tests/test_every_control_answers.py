# -*- coding: utf-8 -*-
"""Every control on the screen the app builds: it exists, it is wired, and it answers.

The manifest in tools/control_manifest.json is the inventory. It is checked in
both directions - a control on the screen that the manifest does not name, and
a manifest row whose control is gone, both fail - so a new button that nobody
wired cannot slip in and a deleted button cannot leave a stale promise behind.

Then three things are asked of each control, in order:

  1. is anything connected to it at all (a signal with a receiver, a menu, or a
     reader named for the controls whose value is read when something else is
     pressed);
  2. does driving it produce the effect the manifest says it produces (the
     probes below, run against the window the app actually builds);
  3. would the probe notice if the handler were removed (the mutation pass:
     every probe is run again with the control's signals disconnected and must
     then fail).

Point 3 is the one that keeps this file honest. A test that asserts a copy of
the thing - a symbol in a file, a label, a shape - passes with the handler
deleted, and that is the defect this file exists to refuse.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

from test_qt import HAVE_QT, WorkspaceFixture, wait_until  # noqa: E402

MANIFEST = os.path.join(ROOT, "tools", "control_manifest.json")

if HAVE_QT:
    from PySide6 import QtWidgets

    ACTIONABLE = (QtWidgets.QAbstractButton, QtWidgets.QComboBox,
                  QtWidgets.QAbstractSpinBox, QtWidgets.QSlider,
                  QtWidgets.QLineEdit, QtWidgets.QTableWidget)
    # Qt's own internals, not controls the person sees.
    IGNORED_OBJECTS = ("qt_spinbox_lineedit", "qt_menubar_ext_button",
                       "qt_tableview_cornerbutton")


def load_manifest():
    with open(MANIFEST, encoding="utf-8") as handle:
        return json.load(handle)


def walk(window, prefix="window"):
    """key -> widget, for every actionable widget, keyed the way the manifest is.

    A key is the attribute path from the window (window.workspace.queue.start_btn),
    an item path for widgets held in a dict or a list, or parent key + ordinal
    for widgets the app builds without keeping a name for them.
    """
    found = {}
    candidates = {}

    def remember(widget, path):
        candidates.setdefault(id(widget), []).append(path)

    def walk_attrs(obj, prefix, depth=0):
        if depth > 5:
            return
        for name, value in list(vars(obj).items()):
            if isinstance(value, QtWidgets.QWidget):
                remember(value, "%s.%s" % (prefix, name))
                walk_attrs(value, "%s.%s" % (prefix, name), depth + 1)
            elif isinstance(value, dict):
                for item_key, item in value.items():
                    if isinstance(item, QtWidgets.QWidget):
                        remember(item, "%s.%s[%r]" % (prefix, name, item_key))
                    elif isinstance(item, (tuple, list)) and item and isinstance(item[0], QtWidgets.QWidget):
                        remember(item[0], "%s.%s[%r][0]" % (prefix, name, item_key))
            elif isinstance(value, (tuple, list)):
                for index, item in enumerate(value):
                    if isinstance(item, QtWidgets.QWidget):
                        remember(item, "%s.%s[%d]" % (prefix, name, index))

    walk_attrs(window, prefix)
    # the same widget is reachable by more than one attribute path; the
    # shortest one is the name a person would use and the one the manifest keeps
    for widget_id, paths in candidates.items():
        found[widget_id] = min(paths, key=lambda path: (path.count("."), len(path)))
    controls = {}
    counters = {}
    for widget in window.findChildren(QtWidgets.QWidget):
        if not isinstance(widget, ACTIONABLE):
            continue
        if widget.objectName() in IGNORED_OBJECTS:
            continue
        key = found.get(id(widget))
        if key is None:
            parent = widget.parentWidget()
            parent_key = found.get(id(parent), parent.objectName() or type(parent).__name__)
            index = counters.get(parent_key, 0)
            counters[parent_key] = index + 1
            key = "%s:<unnamed %d>" % (parent_key, index)
        controls[key] = widget
    return controls


DIALOGS = {
    "preflight": lambda window, engine: _preflight(window),
    "log": lambda window, engine: _log(window, engine),
    "download": lambda window, engine: _download(window),
    "settings": lambda window, engine: _settings(window, engine),
    "translate": lambda window, engine: _translate(window, engine),
    "music": lambda window, engine: _music(window, engine),
    "burn": lambda window, engine: _burn(window, engine),
}


def _preflight(window):
    from subflow_qt.preflight import PreflightDialog
    return PreflightDialog(window.batch, window)


def _log(window, engine):
    from subflow_qt.logview import LogDialog
    return LogDialog(engine, engine.log_file, window)


def _download(window):
    from subflow_qt.download_window import DownloadWindow
    return DownloadWindow(window)


def _settings(window, engine):
    from subflow_qt.pages import SettingsPage
    return SettingsPage(engine, dict(engine.load_settings()))


def _translate(window, engine):
    from subflow_qt.pages_tools import TranslatePage
    return TranslatePage(engine, dict(engine.load_settings()))


def _music(window, engine):
    from subflow_qt.pages_music import MusicPage
    return MusicPage(engine, dict(engine.load_settings()))


def _burn(window, engine):
    return window.workspace.burn_panel


def receivers(widget, signal):
    try:
        return widget.receivers(signal)
    except Exception:
        return 0


def wired(widget, row):
    """Is anything connected to this control?"""
    kind = row["kind"]
    if kind == "menu":
        return widget.menu() is not None
    if kind == "button":
        return bool(receivers(widget, "2clicked(bool)") or receivers(widget, "2toggled(bool)")
                    or receivers(widget, "2pressed()"))
    if kind == "check":
        return bool(receivers(widget, "2toggled(bool)") or receivers(widget, "2clicked(bool)")) \
            or row.get("answers", "").startswith("read")
    if kind == "combo":
        return any(receivers(widget, signal) for signal in (
            "2currentIndexChanged(int)", "2currentTextChanged(QString)", "2activated(int)")) \
            or row.get("answers", "").startswith("read")
    if kind == "spin":
        return bool(receivers(widget, "2valueChanged(double)") or receivers(widget, "2valueChanged(int)")) \
            or row.get("answers", "").startswith("read")
    if kind == "edit":
        return bool(receivers(widget, "2textEdited(QString)") or receivers(widget, "2editingFinished()")
                    or receivers(widget, "2returnPressed()")) \
            or row.get("answers", "").startswith("read")
    return True


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class EveryControlAnswers(WorkspaceFixture, unittest.TestCase):
    def setUp(self):
        self.manifest = {row["key"]: row for row in load_manifest()}

    # ---- 1. the manifest and the screen agree, both ways -------------------
    def _everywhere(self, window, engine):
        # the dialogs have to stay alive while the rows are checked: a widget
        # whose parent was garbage collected answers 0 receivers to everything
        self._dialogs = getattr(self, "_dialogs", [])
        found = dict(walk(window))
        for name, build in DIALOGS.items():
            dialog = build(window, engine)
            dialog.show()
            self.app.processEvents()
            self._dialogs.append(dialog)
            found.update(walk(dialog, name))
            dialog.hide()
        return found

    def test_every_control_on_the_screen_is_in_the_manifest(self):
        engine, window = self.make(lang="en")
        on_screen = self._everywhere(window, engine)
        missing = sorted(key for key in on_screen if key not in self.manifest)
        self.assertEqual(missing, [],
                         "controls on the screen that the manifest does not name: %r" % (missing,))

    def test_every_manifest_row_is_still_on_the_screen(self):
        engine, window = self.make(lang="en")
        on_screen = self._everywhere(window, engine)
        gone = sorted(key for key in self.manifest if key not in on_screen)
        self.assertEqual(gone, [],
                         "manifest rows whose control no longer exists: %r" % (gone,))

    # ---- 2. every control is wired ----------------------------------------
    def test_every_control_has_a_handler(self):
        engine, window = self.make(lang="en")
        on_screen = self._everywhere(window, engine)
        dead = []
        for key, row in sorted(self.manifest.items()):
            widget = on_screen.get(key)
            if widget is None:
                continue
            if row["kind"] == "display":
                continue
            if not wired(widget, row):
                dead.append("%s (%s, %r)" % (key, row["kind"], row.get("label")))
        self.assertEqual(dead, [], "controls with nothing connected to them: %r" % (dead,))

    # ---- 3. the probes ----------------------------------------------------
    def test_probes_produce_their_effect(self):
        failures = []
        for key, probe in sorted(PROBES.items()):
            ok, detail = self._run(key, probe)
            if not ok:
                failures.append("%s: %s" % (key, detail))
        self.assertEqual(failures, [], "controls that did not answer: %r" % (failures,))

    def test_each_probe_would_notice_a_removed_handler(self):
        """The mutation pass: disconnect the control, the probe must go red."""
        still_green = []
        for key, probe in sorted(PROBES.items()):
            ok, _detail = self._run(key, probe, disconnect=True)
            if ok:
                still_green.append(key)
        self.assertEqual(still_green, [],
                         "probes that pass with the handler disconnected, so they assert a copy "
                         "of the control instead of the control: %r" % (still_green,))

    def test_dialog_probes_produce_their_effect(self):
        failures = []
        for key, probe in sorted(DIALOG_PROBES.items()):
            name = key.split(".")[0]
            _engine, window = self.make(lang="en")
            dialog = DIALOGS[name](window, _engine)
            dialog.show()
            self.app.processEvents()
            widget = walk(dialog, name).get(key)
            if widget is None:
                failures.append("%s: not on the dialog" % key)
                continue
            ok, detail = probe(self, dialog, window, _engine, widget, self.app)
            if not ok:
                failures.append("%s: %s" % (key, detail))
            dialog.hide()
        self.assertEqual(failures, [], "dialog controls that did not answer: %r" % (failures,))

    def test_each_dialog_probe_would_notice_a_removed_handler(self):
        still_green = []
        for key, probe in sorted(DIALOG_PROBES.items()):
            name = key.split(".")[0]
            _engine, window = self.make(lang="en")
            dialog = DIALOGS[name](window, _engine)
            dialog.show()
            self.app.processEvents()
            widget = walk(dialog, name).get(key)
            if widget is None:
                continue
            for signal_name in ("clicked", "toggled", "pressed"):
                try:
                    getattr(widget, signal_name).disconnect()
                except Exception:
                    pass
            ok, _detail = probe(self, dialog, window, _engine, widget, self.app)
            if ok:
                still_green.append(key)
            dialog.hide()
        self.assertEqual(still_green, [], "dialog probes that pass with the handler disconnected: %r" % (still_green,))

    def _run(self, key, probe, disconnect=False):
        _engine, window = self.make(lang="en")
        app = self.app
        on_screen = walk(window)
        widget = on_screen.get(key)
        if widget is None:
            return False, "not on the screen"
        if disconnect:
            # QObject.disconnect() with no arguments raises in PySide6; each
            # signal has to be disconnected by name or nothing happens and the
            # mutation pass would pass everything.
            for signal in ("clicked", "toggled", "pressed", "released",
                           "currentIndexChanged", "currentTextChanged", "activated",
                           "valueChanged", "textEdited", "editingFinished", "returnPressed"):
                try:
                    getattr(widget, signal).disconnect()
                except Exception:
                    pass
        return probe(self, window, widget, app)


# ---- the probes ---------------------------------------------------------
# Each returns (True, "") when the control produced the effect the manifest
# names, and (False, "what was expected and what happened") when it did not.

def _labels(window):
    return [label.text() for label in window.findChildren(QtWidgets.QLabel) if label.isVisible() and label.text()]


def probe_opens_export_options(test, window, widget, app):
    """طابور فاضي: الزرار مقفول وبيقول ليه. ولما يتعرض متاح، الضغطة بتفتح النافذة.

    الپروب ده كان بيضغط ويستنى نافذة التصدير تظهر. بعد ما الزرار بقى مقفول على
    طابور فاضي، الضغطة على زرار مقفول مالهاش معنى - فاللي بيتقاس هو الحالتين:
    مقفول بسبب مكتوب، ومتاح بيفتح. الحالة التانية هي اللي بتفشل لو المعالج
    اتفصل، عشان كده الپروب بيعرض الزرار متاح بنفسه قبل ما يدوس.
    """
    if widget.isEnabled():
        return (False, "Export is offered with nothing in the queue")
    if not widget.toolTip().strip():
        return (False, "Export is unavailable and does not say why")
    before = _labels(window)
    widget.setEnabled(True)
    widget.click()
    app.processEvents()
    after = _labels(window)
    widget.setEnabled(False)
    opened = [text for text in after if text not in before]
    return (bool(opened), "expected the export options to appear, nothing changed")


def probe_opens_setup(test, window, widget, app):
    widget.click()
    app.processEvents()
    panel = getattr(window, "_setup_panel", None)
    shown = panel is not None and panel.isVisible()
    return (shown, "expected the setup panel to be shown")


def probe_opens_dialog(test, window, widget, app):
    seen = []
    original = QtWidgets.QDialog.exec

    def record(dialog):
        seen.append(type(dialog).__name__)
        return 0
    QtWidgets.QDialog.exec = record
    try:
        widget.click()
        app.processEvents()
    finally:
        QtWidgets.QDialog.exec = original
    return (bool(seen), "expected a dialog, none opened")


def probe_toggles_burn_card(test, window, widget, app):
    before = window.workspace.burn_panel.isVisible()
    widget.click()
    app.processEvents()
    return (window.workspace.burn_panel.isVisible() != before,
            "expected the burn style card to appear or disappear")


def probe_adds_a_line(test, window, widget, app):
    before = len(window.lineset.lines)
    widget.click()
    app.processEvents()
    return (len(window.lineset.lines) == before + 1,
            "expected one more line, %d -> %d" % (before, len(window.lineset.lines)))


def probe_undo_takes_it_back(test, window, widget, app):
    window.lineset.add_row(0)
    app.processEvents()
    before = len(window.lineset.lines)
    widget.click()
    app.processEvents()
    return (len(window.lineset.lines) == before - 1,
            "expected the added line to go, %d -> %d" % (before, len(window.lineset.lines)))


def probe_filter_changes_the_view(test, window, widget, app):
    window.lineset.add_row(0)
    app.processEvents()
    widget.click()
    app.processEvents()
    # the chip's own checked state flips inside Qt whether or not anything is
    # connected, so the effect to assert is the model's filter - which only
    # changes through the handler.
    model = window.workspace.lines.model
    return (model.filter == "low",
            "expected the lines model to switch to the low-confidence filter, it is %r"
            % (model.filter,))


def probe_clears_the_queue(test, window, widget, app):
    folder, paths = test.files("one.mp4")
    window.add_paths(paths)
    app.processEvents()
    before = len(window.batch.files)
    original = QtWidgets.QMessageBox.question
    QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
    try:
        widget.click()
        app.processEvents()
    finally:
        QtWidgets.QMessageBox.question = original
    return (before > 0 and len(window.batch.files) == 0,
            "expected the queue to empty, %d -> %d" % (before, len(window.batch.files)))


def probe_opens_preflight(test, window, widget, app):
    folder, paths = test.files("one.mp4")
    window.add_paths(paths)
    app.processEvents()
    return probe_opens_dialog(test, window, widget, app)


def probe_play_flips(test, window, widget, app):
    """بلا فيديو الزرار مش متاح، والضغطة عليه بترجّعه مش متاح وتقول ليه.

    الپروب ده كان بيضغط ويستنى النص يتغيّر. بعد ما بقى الزرار متاح بس لما
    يكون فيه حاجة تتشغّل، الضغطة على زرار متاح بلا فيديو مالهاش معنى - فبقى
    اللي بيتقاس هو رد الفعل نفسه: الزرار بيعرض نفسه متاح (زي ما بيحصل لو
    الفيديو قفل تحت إيده)، والضغطة بترجّعه مقفول ومعاها السبب. لو المعالج
    اتفصل، الزرار بيفضل متاح والپروب بيفشل.
    """
    if widget.isEnabled():
        return (False, "the play button is offered with no video open")
    if not widget.toolTip().strip():
        return (False, "the play button is unavailable and does not say why")
    before = widget.text()
    widget.setEnabled(True)
    widget.click()
    app.processEvents()
    if widget.isEnabled():
        return (False, "the play button answered a press with no video to play")
    if not widget.toolTip().strip():
        return (False, "the play button went back to unavailable and stopped saying why")
    if widget.text() != before:
        return (False, "the play button claims %r with nothing playing" % widget.text())
    return (True, "")


def probe_flags_the_line(test, window, widget, app):
    window.lineset.add_row(0)
    app.processEvents()
    window.lineset.selectionChanged.emit(0)
    app.processEvents()
    before = window.lineset.flagged_count()
    widget.click()
    app.processEvents()
    return (window.lineset.flagged_count() != before,
            "expected the flagged count to change, it stayed %d" % before)


def probe_mode_chip_changes_the_cards_choice(test, dialog, window, engine, widget, app):
    """الشيبس بتغيّر اختيار البطاقة، والـbatch ما بيتلمسش لحد Start.

    كانت بتتوقع `batch.mode` يتغيّر على الضغطة، وده سلوك اتشال في #586 عن قصد:
    الكتابة على الـbatch بقت في Start عشان إلغاء الشاشة يبقى إلغاء. الپروب ده
    كان بيقيس السلوك القديم، مش عيب في البرنامج.
    """
    before_choice = dialog.modes.mode
    before_batch = window.batch.mode
    widget.click()
    app.processEvents()
    if dialog.modes.mode == before_choice:
        return (False, "expected the card's choice to change, it stayed %r"
                % (before_choice,))
    return (window.batch.mode == before_batch,
            "the card wrote the batch before Start: batch.mode became %r"
            % (window.batch.mode,))


def probe_settings_toggle_is_saved(test, dialog, window, engine, widget, app):
    before = dict(dialog.settings)
    widget.toggle()
    app.processEvents()
    changed = [k for k in dialog.settings if dialog.settings.get(k) != before.get(k)]
    return (bool(changed), "expected a setting to change, none did")


def probe_swap_exchanges_the_languages(test, dialog, window, engine, widget, app):
    before = (dialog.from_box.currentData(), dialog.to_box.currentData())
    widget.click()
    app.processEvents()
    after = (dialog.from_box.currentData(), dialog.to_box.currentData())
    return (after == (before[1], before[0]), "expected the two languages to swap, %r -> %r" % (before, after))


def probe_auto_font_governs_the_font_box(test, dialog, window, engine, widget, app):
    before = dialog.font.isEnabled()
    widget.toggle()
    app.processEvents()
    return (dialog.font.isEnabled() != before, "expected the font box to follow the automatic switch")


DIALOG_PROBES = {
    "preflight.modes.buttons['translate']": probe_mode_chip_changes_the_cards_choice,
    "settings.denoise_cb": probe_settings_toggle_is_saved,
    "translate.swap_btn": probe_swap_exchanges_the_languages,
    "burn.auto_font": probe_auto_font_governs_the_font_box,
}


def probe_build(name):
    return DIALOGS[name]


PROBES = {
    "window.workspace.export_bar.export_btn": probe_opens_export_options,
    "window.workspace.export_bar.setup_btn": probe_opens_setup,
    "window.workspace.export_bar.log_btn": probe_opens_dialog,
    "window.workspace.settings_btn": probe_opens_dialog,
    "window.workspace.export_bar.style_btn": probe_toggles_burn_card,
    "window.workspace.lines.tool_buttons['add'][0]": probe_adds_a_line,
    "window.workspace.lines.strip_undo": probe_undo_takes_it_back,
    "window.workspace.lines.filters.buttons['low']": probe_filter_changes_the_view,
    "window.workspace.queue.clear_btn": probe_clears_the_queue,
    "window.workspace.mode_chip": probe_opens_preflight,
    "window.workspace.player.play_btn": probe_play_flips,
    "window.workspace.detail.flag_btn": probe_flags_the_line,
}


# ---- the defects the inventory found, asserted the way they should behave --
# These are red on main today. Each one names a control that is enabled or
# wired in a way that leaves the person without an answer.

@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class DefectsTheInventoryFound(WorkspaceFixture, unittest.TestCase):
    def test_clear_queue_is_disabled_when_there_is_nothing_to_clear(self):
        _engine, window = self.make(lang="en")
        button = window.workspace.queue.clear_btn
        self.assertFalse(button.isEnabled(),
                         "Clear queue is enabled on an empty queue, and pressing it does nothing")

    def test_find_replace_opens_with_no_lines(self):
        _engine, window = self.make(lang="en")
        lines = window.workspace.lines
        lines.tool_buttons["find"][0].click()
        self.app.processEvents()
        self.assertTrue(lines.find_row.isVisible(),
                        "Find / Replace does not open on an empty editor: the line guard runs "
                        "before the find branch in run_editor_action")

    def test_burn_and_export_is_disabled_with_no_file(self):
        _engine, window = self.make(lang="en")
        bar = window.workspace.export_bar
        self.assertFalse(bar.export_btn.isEnabled(),
                         "Burn and export is enabled with no file in the queue")
        self.assertTrue(bar.export_btn.toolTip().strip(),
                        "Burn and export is disabled with nothing to export and does not say why")

    def test_play_with_no_video_does_not_claim_to_be_playing(self):
        # مفيش فيديو: الزرار مقفول من الأول وبيقول ليه، ومهما اتداس ما بيقولش
        # إنه بيشتغل. الضغطة على زرار مقفول مش إجراء، والرسالة في التلميح.
        _engine, window = self.make(lang="en")
        player = window.workspace.player
        self.assertFalse(player.play_btn.isEnabled(),
                         "Play is enabled with no video open")
        self.assertTrue(player.play_btn.toolTip().strip(),
                        "Play is disabled with no video and does not say why")
        player.play_btn.click()
        self.app.processEvents()
        self.assertFalse(player.playing,
                         "The play button says it is playing with no video open")

    def test_the_follow_toggle_is_remembered(self):
        # النافذة التانية بتتبني من الإعدادات اللي المتجر فيه فعلًا. البناء
        # بمحرك جديد (زي ما كان هنا) بيقرا متجر تاني، فكان بيقول «المفتاح مش
        # محفوظ» وهو محفوظ: المحرك نفسه بيرجّع False بعد الضغطة.
        engine, window = self.make(lang="en")
        window.workspace.player.follow_btn.click()
        self.app.processEvents()
        self.assertFalse(window.workspace.player.follow,
                         "the toggle is off on screen")
        self.assertIs(engine.load_settings().get("video_follows_line"), False,
                      "the switch did not reach the settings store")
        again = self.make(lang="en", settings=dict(engine.load_settings()))[1]
        self.assertFalse(again.workspace.player.follow,
                         "the follow toggle is not saved: it starts on again after a restart")

    def test_the_flag_button_says_why_with_no_line(self):
        # Flag من غير سطر: مش متاح، والسبب مكتوب في التلميح - بدل ما يبقى
        # زرار شغال وضغطته من غير رد.
        _engine, window = self.make(lang="en")
        detail = window.workspace.detail
        self.assertFalse(detail.flag_btn.isEnabled(),
                         "Flag is enabled with no line selected")
        self.assertTrue(detail.flag_btn.toolTip().strip(),
                        "Flag is unavailable with no line and does not say why")

    def test_the_mode_chip_says_why_with_an_empty_queue(self):
        _engine, window = self.make(lang="en")
        chip = window.workspace.mode_chip
        seen = []
        original = QtWidgets.QDialog.exec
        QtWidgets.QDialog.exec = lambda dialog: (seen.append(type(dialog).__name__), 0)[1]
        try:
            chip.click()
            self.app.processEvents()
        finally:
            QtWidgets.QDialog.exec = original
        self.assertTrue(seen or not chip.isEnabled(),
                        "the mode chip does nothing on an empty queue: it neither opens the "
                        "before-you-start screen nor says why it cannot")

    def test_cancelling_the_before_you_start_screen_keeps_the_mode_it_wrote(self):
        engine, window = self.make(lang="en")
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        self.app.processEvents()
        before = window.batch.mode
        dialog = _preflight(window)
        dialog.show()
        self.app.processEvents()
        other = [key for key in dialog.modes.buttons if key != before][0]
        dialog.modes.buttons[other].click()
        self.app.processEvents()
        dialog.reject()
        self.app.processEvents()
        self.assertEqual(window.batch.mode, before,
                         "cancelling the before-you-start screen leaves the run mode it changed "
                         "on the way in: %r -> %r" % (before, window.batch.mode))

    def test_cancelling_the_before_you_start_screen_keeps_the_source_language_it_wrote(self):
        engine, window = self.make(lang="en")
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        self.app.processEvents()
        before = window.batch.preset.src
        dialog = _preflight(window)
        dialog.show()
        self.app.processEvents()
        box = dialog.preset_card.src
        index = next((i for i in range(box.count())
                      if box.itemData(i) not in (before, "auto", None, "mixed")), None)
        if index is None:
            self.skipTest("no second source language to switch to")
        box.setCurrentIndex(index)
        self.app.processEvents()
        dialog.reject()
        self.app.processEvents()
        self.assertEqual(window.batch.preset.src, before,
                         "cancelling the before-you-start screen leaves the source language it "
                         "wrote into the batch and the queue: %r -> %r" % (before, window.batch.preset.src))

    def test_a_line_tool_with_no_line_says_why(self):
        # الستة اللي بيحتاجوا سطر: merge وsplit وdelete وprotect وaccept في
        # الشريط والقايمة، وflag في كارت التفاصيل (اتصلح قبله). كلهم مقفولين
        # بلا سطر، وكل واحد بيقول ليه.
        _engine, window = self.make(lang="en")
        lines = window.workspace.lines
        for name in ("merge", "split"):
            widget = lines.tool_buttons[name][0]
            self.assertFalse(widget.isEnabled(),
                             "%s is offered with no line selected" % name)
            self.assertTrue(widget.toolTip().strip(),
                            "%s is disabled with no line and does not say why" % name)
        for name in ("delete", "protect", "accept"):
            action = lines.menu_actions[name][0]
            self.assertFalse(action.isEnabled(),
                             "%s is offered with no line selected" % name)
            self.assertTrue(action.toolTip().strip(),
                            "%s is disabled with no line and does not say why" % name)
        # واللي ما بيحتاجش سطر بيفضل متاح
        self.assertTrue(lines.tool_buttons["add"][0].isEnabled(),
                        "Add a line was disabled although it needs no line")


if __name__ == "__main__":
    unittest.main()


MARKED_AS_DEFECTS = {}


class TheMarkedSetIsOneList(unittest.TestCase):
    """المجموعة المعلَّمة بتتأكد في مكان واحد، والقايمة دي هي المكان.

    الخطر مش علامة بتفضل بعد الإصلاح - `expectedFailure` بيفشل لما التست تنجح،
    فالعلامة اللي اتصلّح عيبها بتتقال لوحدها. الخطر إن عيب جديد يتعلَّم بدل ما
    يتصلّح. عشان كده القايمة مكتوبة هنا، وأي اسم جديد فيها أو ناقص منها بيفشل
    التست دي: العلامة بتبقى تعديل متعمَّد على قايمة بتقول هي ليه.
    """

    def test_the_marked_set_is_exactly_the_list(self):
        marked = set()
        for name in dir(DefectsTheInventoryFound):
            if not name.startswith("test_"):
                continue
            method = getattr(DefectsTheInventoryFound, name)
            if getattr(method, "__unittest_expecting_failure__", False):
                marked.add("DefectsTheInventoryFound." + name)
        self.assertEqual(marked, set(MARKED_AS_DEFECTS),
                         "the marked set and MARKED_AS_DEFECTS disagree: a "
                         "defect was marked without being listed, or a listed "
                         "marker was removed without fixing it")

    def test_every_marker_says_what_is_broken_and_where_it_lives(self):
        for name, reason in MARKED_AS_DEFECTS.items():
            self.assertGreater(len(reason.split()), 8,
                               "%s has no plain-words reason" % name)
            self.assertIn("interface block", reason,
                          "%s does not name the queue item that owns it" % name)
