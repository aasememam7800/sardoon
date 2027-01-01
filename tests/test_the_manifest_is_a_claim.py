# -*- coding: utf-8 -*-
"""The manifest is a claim about the program, and every part of it can fail.

Three rules, each one a way the file used to describe a program that no longer
existed:

  1. the measured fields are read off the window, so they cannot drift; a run
     that finds them stale, or a control on one side and not the other, fails;
  2. every row says what it is for and what the person sees - a row with no
     prose is a control nobody described;
  3. every row carries the probe that proves it, or a reason it has nothing to
     prove, or a place in UNPROVABLE naming the queue row that owes it. A row
     that can be none of the three cannot be added.

UNPROVABLE is the honest middle: 134 controls have a receiver check and no probe
yet. Each entry names the queue row that owes it, so the list can only shrink by
closing one, and a new unprovable row cannot arrive without an owner.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

MANIFEST = os.path.join(ROOT, "tools", "control_manifest.json")

UNPROVABLE = {
    'QDialogButtonBox:<unnamed 0>': 'QUEUE.md 94 window side',
    'burn.auto_font': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.burn_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.color': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.font': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.outline': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.pos': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.preview_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.recheck_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.size': 'QUEUE.md 94 batch 3 (translate, burn)',
    'burn.subtitle_edit_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'download.change_btn': 'QUEUE.md 94 batch 4 (log, download, music)',
    'download.stop_btn': 'QUEUE.md 94 batch 4 (log, download, music)',
    'log.close_btn': 'QUEUE.md 94 batch 4 (log, download, music)',
    'log.copy_btn': 'QUEUE.md 94 batch 4 (log, download, music)',
    'log.folder_btn': 'QUEUE.md 94 batch 4 (log, download, music)',
    'music.action_btn': 'QUEUE.md 94 batch 4 (log, download, music)',
    'music.demucs_cb': 'QUEUE.md 94 batch 4 (log, download, music)',
    'preflight.cancel_btn': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.close_btn': 'QUEUE.md 94 batch 1 (preflight)',
    "preflight.modes.buttons['transcribe']": 'QUEUE.md 94 batch 1 (preflight)',
    "preflight.modes.buttons['transcribe_translate']": 'QUEUE.md 94 batch 1 (preflight)',
    "preflight.modes.buttons['transcribe_translate_burn']": 'QUEUE.md 94 batch 1 (preflight)',
    "preflight.modes.buttons['translate']": 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.cloud_chip': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.device': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.download_btn': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.dst': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.engine': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.local_chip': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.music_btn': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.name': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.naming': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.out': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.quality': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.src': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.preset_card.style': 'QUEUE.md 94 batch 1 (preflight)',
    'preflight.start_btn': 'QUEUE.md 94 batch 1 (preflight)',
    'settings.audio_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.clean_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.dark_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.deepl_edit': 'QUEUE.md 94 batch 2 (settings)',
    'settings.denoise_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.font_box': 'QUEUE.md 94 batch 2 (settings)',
    'settings.gcloud_edit': 'QUEUE.md 94 batch 2 (settings)',
    'settings.glossary_export_btn': 'QUEUE.md 94 batch 2 (settings)',
    'settings.glossary_import_btn': 'QUEUE.md 94 batch 2 (settings)',
    'settings.lang_box': 'QUEUE.md 94 batch 2 (settings)',
    'settings.model_by_language_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.open_after_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.precise_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.quality_box': 'QUEUE.md 94 batch 2 (settings)',
    'settings.reading_pass_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.skip_silence_cb': 'QUEUE.md 94 batch 2 (settings)',
    'settings.tm_clear_btn': 'QUEUE.md 94 batch 2 (settings)',
    'settings.tm_export_btn': 'QUEUE.md 94 batch 2 (settings)',
    'settings.tm_import_btn': 'QUEUE.md 94 batch 2 (settings)',
    'settings.update_cb': 'QUEUE.md 94 batch 2 (settings)',
    'translate.cancel_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.download_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.engine_box': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.from_box': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.go_burn_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.keep_edited_box': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.open_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.picker.button': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.start_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.swap_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.to_box': 'QUEUE.md 94 batch 3 (translate, burn)',
    'translate.use_last_btn': 'QUEUE.md 94 batch 3 (translate, burn)',
    'window.watch.activity_button': 'QUEUE.md 94 window side',
    'window.watch.choose': 'QUEUE.md 94 window side',
    'window.watch.disable': 'QUEUE.md 94 window side',
    'window.watch.period': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.auto_font': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.burn_btn': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.color': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.font': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.outline': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.pos': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.preview_btn': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.recheck_btn': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.size': 'QUEUE.md 94 window side',
    'window.workspace.burn_panel.subtitle_edit_btn': 'QUEUE.md 94 window side',
    'window.workspace.detail.from_edit': 'QUEUE.md 94 window side',
    'window.workspace.detail.to_edit': 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['ass']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['docx']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['mp4']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['pdf']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['srt']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['ssa']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['txt']": 'QUEUE.md 94 window side',
    "window.workspace.export_bar.checks['vtt']": 'QUEUE.md 94 window side',
    'window.workspace.export_bar.last_run_btn': 'QUEUE.md 94 window side',
    'window.workspace.export_bar.options.change_btn': 'QUEUE.md 94 window side',
    'window.workspace.export_bar.options.go_btn': 'QUEUE.md 94 window side',
    'window.workspace.export_bar.stop_btn': 'QUEUE.md 94 window side',
    "window.workspace.lines.filters.buttons['all']": 'QUEUE.md 94 window side',
    "window.workspace.lines.filters.buttons['flagged']": 'QUEUE.md 94 window side',
    'window.workspace.lines.find_field': 'QUEUE.md 94 window side',
    'window.workspace.lines.find_next_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/0': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/1': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/2': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/3': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/4': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/5': 'QUEUE.md 94 window side',
    'window.workspace.lines.more_btn#menu/6': 'QUEUE.md 94 window side',
    'window.workspace.lines.preview.header_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.preview.pick_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.preview.render_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.preview.retry_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.redo_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.replace_all_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.replace_field': 'QUEUE.md 94 window side',
    'window.workspace.lines.replace_one_btn': 'QUEUE.md 94 window side',
    'window.workspace.lines.shift_apply': 'QUEUE.md 94 window side',
    'window.workspace.lines.shift_box': 'QUEUE.md 94 window side',
    "window.workspace.lines.tool_buttons['find'][0]": 'QUEUE.md 94 window side',
    "window.workspace.lines.tool_buttons['merge'][0]": 'QUEUE.md 94 window side',
    "window.workspace.lines.tool_buttons['saveas'][0]": 'QUEUE.md 94 window side',
    "window.workspace.lines.tool_buttons['split'][0]": 'QUEUE.md 94 window side',
    'window.workspace.lines.undo_btn': 'QUEUE.md 94 window side',
    'window.workspace.media_toggle': 'QUEUE.md 94 window side',
    'window.workspace.player.follow_btn': 'QUEUE.md 94 window side',
    'window.workspace.preset_chip': 'QUEUE.md 94 window side',
    'window.workspace.queue.add_btn': 'QUEUE.md 94 window side',
    'window.workspace.queue.collapse_btn': 'QUEUE.md 94 window side',
    'window.workspace.queue.pause_btn': 'QUEUE.md 94 window side',
    'window.workspace.queue.start_btn': 'QUEUE.md 94 window side',
    'window.workspace.tools.fix_btn': 'QUEUE.md 94 window side',
}


def load():
    with open(MANIFEST, encoding="utf-8") as handle:
        return json.load(handle)


class TheManifestIsAClaim(unittest.TestCase):
    def setUp(self):
        self.rows = load()

    def test_the_measured_fields_are_what_the_window_says(self):
        import control_manifest_build as build
        measured = build.measure()
        merged, only_on_screen, only_in_file = build.merge(measured, self.rows)
        self.assertEqual(only_on_screen, [],
                         "controls on the screen that the manifest does not name: %r" % (only_on_screen,))
        self.assertEqual(only_in_file, [],
                         "manifest rows whose control the walk did not find: %r" % (only_in_file,))
        in_file = {row["key"]: row for row in self.rows}
        stale = [row["key"] for row in merged
                 if {k: row.get(k) for k in build.MEASURED}
                 != {k: in_file[row["key"]].get(k) for k in build.MEASURED}]
        self.assertEqual(stale, [], "rows whose measured fields are stale: %r" % (stale,))

    def test_no_row_calls_itself_wired_without_a_probe(self):
        """`wired` was a claim about a receiver, not about the effect.

        A receiver proves something is attached. It does not prove the thing
        attached does what the row says - the burn button has one receiver and its
        row said "the burn starts" with no probe behind it. So the verdict column
        has three words and no others: proved, unproven, display only.
        """
        allowed = {"proved", "unproven", "display only"}
        wrong = [(row["key"], row.get("verdict")) for row in self.rows
                 if str(row.get("verdict") or "") not in allowed]
        self.assertEqual(wrong, [],
                         "verdicts that are not one of proved / unproven / display only: %r"
                         % (wrong,))
        lying = [row["key"] for row in self.rows
                 if str(row.get("verdict") or "").startswith("wired")]
        self.assertEqual(lying, [], "rows still calling themselves wired: %r" % (lying,))

    def test_the_verdict_matches_what_the_row_carries(self):
        for row in self.rows:
            if row.get("probe"):
                self.assertEqual(row.get("verdict"), "proved", row["key"])
            elif row.get("display_only"):
                self.assertEqual(row.get("verdict"), "display only", row["key"])
            else:
                self.assertEqual(row.get("verdict"), "unproven", row["key"])

    def test_the_old_wording_is_kept_where_it_was_replaced(self):
        lost = [row["key"] for row in self.rows
                if row.get("verdict") == "unproven" and not row.get("verdict_detail")
                and row.get("answers")]
        self.assertEqual(lost, [],
                         "rows whose verdict was replaced and whose old wording was dropped: %r"
                         % (lost,))

    def test_every_row_says_what_it_is_for(self):
        silent = [row["key"] for row in self.rows
                  if not str(row.get("purpose", "")).strip()
                  or not str(row.get("answers", "")).strip()]
        self.assertEqual(silent, [], "rows with no purpose or no answer: %r" % (silent,))

    def test_every_row_is_probed_explained_or_owed(self):
        missing = [row["key"] for row in self.rows
                   if not row.get("probe") and not row.get("display_only")
                   and row["key"] not in UNPROVABLE]
        self.assertEqual(missing, [],
                         "rows with no probe, no display-only reason and no owner: %r" % (missing,))

    def test_unprovable_is_exactly_the_rows_in_that_state(self):
        in_that_state = {row["key"] for row in self.rows
                         if not row.get("probe") and not row.get("display_only")}
        self.assertEqual(in_that_state, set(UNPROVABLE),
                         "the unprovable set and the list disagree: a row was made provable "
                         "without leaving the list, or made unprovable without naming who owes it")

    def test_every_unprovable_row_names_an_owner(self):
        for key, owner in UNPROVABLE.items():
            self.assertTrue(owner.strip(), "%s has no owner" % key)
            self.assertIn("QUEUE.md", owner, "%s does not name the queue row that owes it" % key)


# Controls the interface promises in words. Each entry is a string the person can
# read and the control that has to exist for it to be true. A promise with no
# control is the shape the 4.1.0 machine test found: a message naming a button the
# window does not show. This list is the only place that can be added to, so a new
# promise has to name its control here.
PROMISED = {
    # the line editor's Redo: its own label, and the sentence it shows when there
    # is nothing to redo, both name a control that exists
    "redo_short": "window.workspace.lines.redo_btn",
    "why_redo_nothing": "window.workspace.lines.redo_btn",
}


class EveryPromiseNamesAControl(unittest.TestCase):
    def test_every_promised_control_exists(self):
        import control_manifest_build as build
        from control_walk import DIALOGS, walk
        from test_qt import WorkspaceFixture

        class _Fixture(WorkspaceFixture):
            def addCleanup(self, *args, **kwargs):
                pass

        _Fixture.setUpClass()
        fixture = _Fixture()
        engine, window = fixture.make(lang="en")
        keep, on_screen = [], {}
        on_screen.update(walk(window))
        for name, build_dialog in DIALOGS.items():
            dialog = build_dialog(window, engine)
            keep.append(dialog)
            dialog.show()
            fixture.app.processEvents()
            on_screen.update(walk(dialog, name))
            dialog.hide()
        rows = {row["key"] for row in load()}
        # The queue card's own buttons are built per file and are not in the walk,
        # so a promise that names one cannot be checked here yet: the queue card
        # has to become part of the walk before its Redo can be pinned. That is
        # named rather than skipped, so nobody reads this list as covering it.
        missing = []
        for promise, control in PROMISED.items():
            if control not in rows or control not in on_screen:
                missing.append((promise, control))
        self.assertEqual(missing, [],
                         "promises with no control behind them: %r" % (missing,))


if __name__ == "__main__":
    unittest.main()


class ARunInventedPathIsNotAFact(unittest.TestCase):
    """The stabiliser has to recognise the shape a path takes on every platform.

    The measured tooltip of the output box is the folder the run will write to,
    so it is different on every machine. Recording it verbatim made --check fail
    on every second run, which is why the field is stabilised at all. The
    stabiliser was written with a pattern whose backslashes were doubled, so the
    Windows alternative could never match a real Windows path: the field was
    stabilised on Linux and a literal machine path on Windows, and a manifest can
    only hold one. These three inputs are the shapes a run actually produces, and
    the last one is the case that would have caught it on Linux, where the bug was
    invisible because Linux was the branch that worked.
    """

    def stable(self, text):
        import control_manifest_paths
        return control_manifest_paths.stable(text)

    def test_a_posix_temp_path_is_stabilised(self):
        self.assertEqual(self.stable("/tmp/subflow-asr-abc123/out"), "<tmp>/out")

    def test_a_windows_user_temp_path_is_stabilised(self):
        self.assertEqual(
            self.stable(r"C:\Users\runneradmin\AppData\Local\Temp\tmpabc123\out"),
            "<tmp>/out")

    def test_the_windows_work_folder_is_stabilised(self):
        self.assertEqual(self.stable(r"D:\a\sardoon\sardoon\out"), "<tmp>/out")

    def test_a_folder_a_person_chose_is_left_alone(self):
        """The stabiliser is for paths the run invents, not for paths a person set."""
        self.assertEqual(self.stable(r"C:\Program Files\Sardoon\out"),
                         r"C:\Program Files\Sardoon\out")
        self.assertEqual(self.stable("/home/aasem/subtitles/out"),
                         "/home/aasem/subtitles/out")
