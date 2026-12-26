# -*- coding: utf-8 -*-
"""A transcript that stopped early does not take the final name.

F2: a run whose transcript stops well before the end of the file wrote
`name.srt` like a finished one, and the next run - which resumes from the
truncated cache - found the name taken and wrote `name_2.srt` with the same one
line. Two files, both looking finished, and neither is the file.

The fix is in the name and in the marker: a truncated run writes
`name.partial.srt` and `name.partial.txt`, so the final name is still free, and
the resume marker says its rows are truncated, so the next attempt knows it is
continuing a partial rather than reading a result.
"""
import os
import sys
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import resume_marker  # noqa: E402
from test_suspect_stops_the_chain import _ChainFixture, segment  # noqa: E402


class ATruncatedTranscriptIsNamedPartial(_ChainFixture, unittest.TestCase):
    """The chain fixture carries the real process_one run; TestCase is named here
    because the static gate resolves inheritance inside the module it reads."""
    """A twenty-second file whose transcript stops after the first second."""

    def setUp(self):
        super().setUp()
        module = sys.modules.get("faster_whisper")
        model = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                iter([segment(0, 1, "the only line")]),
                types.SimpleNamespace(duration=20, duration_after_vad=20,
                                      language="en", language_probability=0.9)))
        self._model = model
        if module is not None:
            module.WhisperModel = model

    def run_it(self):
        with self.assertRaises(RuntimeError):
            self.transcribe()

    def names(self):
        return sorted(path.name for path in self.out.iterdir())

    def test_the_partial_does_not_take_the_final_name(self):
        self.run_it()
        names = self.names()
        self.assertIn("input.partial.srt", names)
        self.assertIn("input.partial.txt", names)
        self.assertNotIn("input.srt", names,
                         "a truncated transcript took the name of a finished file")

    def test_a_second_run_does_not_make_a_second_file(self):
        self.run_it()
        self.run_it()
        names = self.names()
        self.assertEqual([name for name in names if name.startswith("input_2")], [],
                         "the second run wrote a second file with the same line")
        self.assertIn("input.partial.srt", names)

    def test_the_marker_says_its_rows_are_truncated(self):
        self.run_it()
        marker = resume_marker.read(str(self.root / "work"), str(self.video))
        self.assertTrue(marker, "the run kept no marker, so a retry cannot continue")
        self.assertTrue(marker.get("truncated"),
                        "the marker does not say the saved rows stopped early")
        self.assertFalse(marker.get("complete"))

    def test_a_complete_transcript_still_takes_the_final_name(self):
        self.use_complete_transcript()
        srt, _txt, _extras, _rows = self.transcribe()
        self.assertEqual(os.path.basename(str(srt)), "input.srt")
        self.assertIn("input.srt", self.names())


if __name__ == "__main__":
    unittest.main()
