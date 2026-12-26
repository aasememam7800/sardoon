# -*- coding: utf-8 -*-
"""The text of a subtitle has one writer, so exporting it replaces it.

F7: the transcription wrote `name.txt` itself, and the export wrote a different
file with the same text - `build_txt` joined the raw rows with LF and normalised
whitespace, `write_txt` writes one line per cue with CRLF and puts the RLM mark
where Arabic needs it. So the byte rule in `export_subs` never fired for the case
the finding named: a real transcription followed by an export of that same
subtitle left two files, same text, different bytes.

The fix is one writer, not a smarter comparison. The transcription's `.txt` now
goes out through `exports.write_txt` over the same rows the subtitle file
contains, so the two files are equal by construction and the export replaces the
one already there. A comparison that strips line endings would have been a proxy
for "same text" that drifts the moment either writer changes.

This file drives a real `process_one` over the chain fixture the suspect tests
use, with a complete transcript, and then exports the subtitle the run wrote.
"""
import io
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))

import tkstub  # noqa: E402

tkstub.install()

import engine  # noqa: E402
import exports  # noqa: E402
import subtitles  # noqa: E402
import video_clean as vc  # noqa: E402
from test_suspect_stops_the_chain import _ChainFixture  # noqa: E402


class TheTranscriptionAndTheExportShareOneWriter(_ChainFixture, unittest.TestCase):
    """A complete transcription, then an export of the subtitle it wrote.

    The chain fixture carries the real process_one run; TestCase is named here
    because the static gate resolves inheritance inside the module it reads.
    """

    def setUp(self):
        super().setUp()
        self.use_complete_transcript()
        self.transcribe()

    def texts(self):
        return sorted(path.name for path in self.out.iterdir() if path.suffix == ".txt")

    def test_the_transcription_writes_its_text_through_the_export_writer(self):
        srt = self.out / "input.srt"
        self.assertTrue(srt.exists(), "the run wrote a subtitle")
        wanted = exports.txt_lines(subtitles.read_subs(str(srt)))
        with io.open(str(self.out / "input.txt"), "rb") as handle:
            written = handle.read()
        self.assertEqual(written.decode("utf-8"),
                         "".join(line + "\r\n" for line in wanted),
                         "the transcription's text is the writer's text, CRLF and all")

    def test_exporting_that_subtitle_leaves_one_text_file(self):
        srt = self.out / "input.srt"
        with io.open(str(self.out / "input.txt"), "rb") as handle:
            before = handle.read()
        path, _lines = engine.export_subs(str(srt), "txt")
        self.assertEqual(Path(path).name, "input.txt",
                         "the export replaces the file the transcription wrote")
        self.assertEqual(self.texts(), ["input.txt"],
                         "no second text file with the same words")
        with io.open(path, "rb") as handle:
            self.assertEqual(handle.read(), before, "and the bytes did not change")


if __name__ == "__main__":
    unittest.main()
