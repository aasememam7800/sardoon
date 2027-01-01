# -*- coding: utf-8 -*-
"""The 31 December audit's evidence still resolves at this head.

The pre-trial audit drove 64 of the window's controls by hand in an offscreen
session and recorded, for each one, the function that actually ran when it was
pressed - file, function and line. That record is the only measured baseline this
audit has, and until now nothing checked that it still describes the program.

This test does not press anything. It asks the question the record can answer on
every head: does the function the audit saw still exist, in that file, at that
place? A control whose evidence no longer resolves is a control the audit can no
longer vouch for - either it was rewired, or the thing it reached was renamed and
moved - and that is a finding, not a stale table.

It is deliberately not a probe. A probe is what proves the effect; this proves the
evidence is still about this tree, and it costs a second.
"""
import ast
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASELINE = os.path.join(ROOT, "tools", "control_audit_baseline.json")
MANIFEST = os.path.join(ROOT, "tools", "control_manifest.json")
QT = os.path.join(ROOT, "subflow_qt")


def load():
    """The table's 64 rows (with evidence), and the names the raw text adds.

    The extractor could only pair an evidence token with identifiers of the ws.
    form, so its table carries 64 of the audit's 140 rows. The audit's own raw
    section 4 names the rest, and those names are recovered here without their
    evidence: a control whose name is known and whose function is not is still a
    control the probes owe.
    """
    with open(BASELINE, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, list):
        return data, []
    return data.get("table", []), data.get("raw_only", [])


def definitions(path):
    """name -> (start, end) for every function the file defines, nested ones too."""
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.setdefault(node.name, (node.lineno, node.end_lineno or node.lineno))
    return found


# The extraction's line column is unusable for these twelve; the function still resolves.
KNOWN_LINE_DISAGREEMENTS = {
    "ws.preset_chip", "ws.mode_chip", "ws.settings_btn", "ws.queue.start_btn",
    "ws.queue.pause_btn", "ws.lines.more_btn", "ws.lines.shift_box",
    "ws.export_bar.options.chang", "ws.export_bar.options.go_bt", "ws.export_bar.stop_btn",
    "ws.export_bar.last_run_btn", "ws.export_bar.setup_btn",
}


class TheAuditsEvidenceStillResolves(unittest.TestCase):
    def setUp(self):
        self.rows, self.raw_only = load()
        self.manifest = {row["key"]: row for row in json.load(open(MANIFEST, encoding="utf-8"))}

    def test_every_audited_control_is_still_a_row(self):
        gone = [row["audit_name"] for row in self.rows
                if not row.get("key") or row["key"] not in self.manifest]
        self.assertEqual(gone, [],
                         "controls the audit drove that the manifest no longer has: %r" % (gone,))

    def test_every_recorded_function_still_exists(self):
        missing = []
        for row in self.rows:
            name, path = row["function"], os.path.join(QT, row["file"])
            if not name or name == "<lambda>":
                continue                      # a lambda has no name to find
            if not os.path.exists(path):
                missing.append((row["audit_name"], "%s is gone" % row["file"]))
                continue
            found = definitions(path)
            if not any(defined.startswith(name) for defined in found):
                missing.append((row["audit_name"], "%s:%s no longer exists" % (row["file"], name)))
        self.assertEqual(missing, [],
                         "evidence that no longer resolves - the audit drove a function this "
                         "head does not have: %r" % (missing,))

    def test_every_recorded_line_is_a_line_that_exists(self):
        for row in self.rows:
            if not row["line"].isdigit():
                continue
            path = os.path.join(QT, row["file"])
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as handle:
                count = len(handle.read().splitlines())
            self.assertLessEqual(int(row["line"]), count,
                                 "%s: %s:%s is past the end of the file"
                                 % (row["audit_name"], row["file"], row["line"]))

    def test_the_lines_that_disagree_with_their_function_are_the_known_ones(self):
        """The PDF's line column is not usable for twelve rows, and that is pinned.

        The extraction stacked the table's columns, so a line number sometimes
        arrives truncated (window.py:987 for a function that starts at 999) or
        belongs to a different member of the same class. Twelve rows are in that
        state. They are listed rather than skipped: the evidence for those twelve
        is the function, not the line, and a thirteenth cannot appear unnoticed.
        """
        disagreeing = set()
        for row in self.rows:
            if not row["line"].isdigit() or not row["function"] or row["function"] == "<lambda>":
                continue
            path = os.path.join(QT, row["file"])
            if not os.path.exists(path):
                continue
            found = definitions(path)
            span = next((found[name] for name in found if name.startswith(row["function"])), None)
            if span is None:
                continue
            if not (span[0] <= int(row["line"]) <= span[1]):
                disagreeing.add(row["audit_name"])
        self.assertEqual(disagreeing, set(KNOWN_LINE_DISAGREEMENTS),
                         "the set of rows whose recorded line disagrees with its function changed: %r"
                         % (sorted(disagreeing ^ set(KNOWN_LINE_DISAGREEMENTS)),))

    def test_the_raw_text_names_controls_the_table_could_not(self):
        """The audit's table carries 64 ws. rows; its raw section names the rest."""
        self.assertEqual(len(self.rows), 64)
        self.assertEqual(len(self.raw_only), 74,
                         "the recovered names beyond the table changed: %d" % len(self.raw_only))
        known = {row["key"] for row in self.rows}
        missing = [row["audit_name"] for row in self.raw_only if row["key"] not in self.manifest]
        self.assertEqual(missing, [],
                         "controls the audit named that the manifest no longer has: %r" % (missing,))
        union = known | {row["key"] for row in self.raw_only}
        self.assertEqual(len(union), 136,
                         "the audit's recovered controls are %d, not 136" % len(union))

    def test_the_baseline_names_what_it_does_not_cover(self):
        probed = [row["key"] for row in self.rows if self.manifest[row["key"]].get("probe")]
        self.assertEqual(len(probed), 12,
                         "the probe count against the audit's baseline changed: %d" % len(probed))


if __name__ == "__main__":
    unittest.main()
