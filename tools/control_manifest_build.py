# -*- coding: utf-8 -*-
"""Write the measured half of tools/control_manifest.json from the window itself.

The manifest is two kinds of row in one file, and they are treated differently:

  * measured facts - key, kind, label, class, enabled_at_start, visible_at_start,
    tooltip - are read off the real window and the seven dialogs on every run.
    Nobody types them, so they cannot describe a program that no longer exists;
  * prose - purpose, answers, enabled_when, where, verdict, area, object, probe,
    display_only - is preserved by key, neither invented nor deleted.

Keys must match in both directions. A control the walk finds and the file does not
name is an error naming it (a control nobody recorded); a row the walk does not
find is an error too (a row that outlived its control). Neither is repaired by
overwriting: the run stops and prints both lists.

  python3 tools/control_manifest_build.py --check    # exit 1 if the file is stale
  python3 tools/control_manifest_build.py --write    # rewrite the measured fields
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

MANIFEST = os.path.join(ROOT, "tools", "control_manifest.json")
MEASURED = ("key", "kind", "label", "class", "enabled_at_start", "visible_at_start", "tooltip")


def _kind(widget):
    """The kind is a fact about the widget, so the walk decides it, not the row."""
    from PySide6 import QtGui, QtWidgets
    if isinstance(widget, QtGui.QAction):
        return "menu_item"
    if isinstance(widget, QtWidgets.QAbstractButton):
        return "check" if widget.isCheckable() else "button"
    if isinstance(widget, QtWidgets.QComboBox):
        return "combo"
    if isinstance(widget, QtWidgets.QLineEdit):
        return "edit"
    if isinstance(widget, QtWidgets.QAbstractSpinBox):
        return "spin"
    if isinstance(widget, QtWidgets.QSlider):
        return "slider"
    if isinstance(widget, QtWidgets.QTableWidget):
        return "display"
    return "button"


TEMP = re.compile(r"(/tmp/[A-Za-z0-9_.-]+|[A-Za-z]:\\\\Users\\\\[^\\\\]+\\\\AppData\\\\Local\\\\Temp\\\\[A-Za-z0-9_.-]+)")


def _stable(text):
    """A path the run invents is not a fact about the control, so it is not recorded.

    The output box's tooltip is the folder it will write to, which is a fresh temp
    directory every run: measuring it verbatim made --check fail on every second
    run and would have taught everyone to ignore the check.
    """
    return TEMP.sub("<tmp>", text)


def measure():
    """key -> the measured fields, read off the window the app actually builds."""
    from test_qt import WorkspaceFixture
    from control_walk import walk, DIALOGS

    class _Fixture(WorkspaceFixture):
        def addCleanup(self, *args, **kwargs):
            pass

    _Fixture.setUpClass()
    fixture = _Fixture()
    engine, window = fixture.make(lang="en")
    keep, found, seen = [], {}, {}
    for key, widget in walk(window).items():
        found[key] = widget
        seen[key] = (bool(widget.isEnabled()), bool(widget.isVisible()))
    for name, build in DIALOGS.items():
        dialog = build(window, engine)
        keep.append(dialog)
        dialog.show()
        fixture.app.processEvents()
        for key, widget in walk(dialog, name).items():
            found[key] = widget
            seen[key] = (bool(widget.isEnabled()), bool(widget.isVisible()))
        dialog.hide()

    measured = {}
    for key, widget in found.items():
        enabled, visible = seen[key]
        # A text field's current value is its content, not its name: recording it
        # made the check fail on every run because the output folder is a fresh
        # temp directory each time. Only a control whose caption is fixed has one.
        from PySide6 import QtGui, QtWidgets
        label = ""
        if isinstance(widget, QtWidgets.QAbstractButton) or isinstance(widget, QtGui.QAction):
            try:
                label = str(widget.text())
            except Exception:
                label = ""
        try:
            tooltip = _stable(str(widget.toolTip() or ""))
        except Exception:
            tooltip = ""
        measured[key] = {
            "key": key,
            "kind": _kind(widget),
            "label": label,
            "class": type(widget).__name__,
            "enabled_at_start": enabled,
            "visible_at_start": visible,
            "tooltip": tooltip,
        }
    return measured


def merge(measured, rows):
    """Prose kept by key, measured fields overwritten, both directions checked."""
    by_key = {row["key"]: row for row in rows}
    only_on_screen = sorted(key for key in measured if key not in by_key)
    only_in_file = sorted(key for key in by_key if key not in measured)
    merged = []
    for key in sorted(measured):
        row = dict(by_key.get(key, {}))
        row.setdefault("purpose", "")
        row.setdefault("answers", "")
        row.setdefault("enabled_when", "")
        row.setdefault("probe", None)
        row.setdefault("display_only", "")
        row.update(measured[key])
        merged.append(row)
    return merged, only_on_screen, only_in_file


def load():
    with open(MANIFEST, encoding="utf-8") as handle:
        return json.load(handle)


def main(argv):
    write = "--write" in argv
    measured = measure()
    rows = load()
    merged, only_on_screen, only_in_file = merge(measured, rows)
    if only_on_screen:
        print("controls on the screen that the manifest does not name:")
        for key in only_on_screen:
            print("   ", key)
    if only_in_file:
        print("manifest rows whose control the walk did not find:")
        for key in only_in_file:
            print("   ", key)
    if only_on_screen or only_in_file:
        print("\n%d unrecorded, %d gone. Nothing written." % (len(only_on_screen), len(only_in_file)))
        return 1
    if write:
        with open(MANIFEST, "w", encoding="utf-8") as handle:
            json.dump(merged, handle, indent=1, ensure_ascii=False)
            handle.write("\n")
        print("wrote %d rows" % len(merged))
        return 0
    in_file = {row["key"]: row for row in rows}
    changed = [row["key"] for row in merged
               if {k: row.get(k) for k in MEASURED}
               != {k: in_file[row["key"]].get(k) for k in MEASURED}]
    if changed:
        print("stale measured fields on %d rows:" % len(changed))
        for key in changed[:20]:
            print("   ", key)
        return 1
    print("%d rows, all measured fields current" % len(merged))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
