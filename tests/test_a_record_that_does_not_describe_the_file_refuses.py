# -*- coding: utf-8 -*-
"""سجل حجب موجود وما بيوصفش الملف: التصدير والحرق يرفضوا، مش يطلّعوا المصدر.

الحجب كله في السجل اللي جنب الملف، فالسجل اللي ما بيوصفش الملف معناه إن
السطور المحجوبة مش معروفة. الكود كان بيسجّل سطر ويطلّع الملف زي ما هو - يعني
المصدر بيوصل للمشاهد مع سطر في اللوج محدش بيقراه. القرار هنا: فشل مغلق. اللي
مالوش سجل خالص (ملف ترجمة عادي) بيفضل زي ما هو، وده الفرق اللي الحالة
الأخيرة بتحرسه: الرفض للسجل الغلط، مش لكل ملف.
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import editor_document as edoc  # noqa: E402
import engine  # noqa: E402
import subtitles  # noqa: E402
from test_blocked_lines_do_not_ship import ROWS, blocked_file  # noqa: E402


class ARecordThatDoesNotDescribeTheFile(unittest.TestCase):
    def test_the_export_refuses_instead_of_shipping_the_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = blocked_file(folder)
            changed = subtitles.read_subs(path)
            changed[1] = (changed[1][0], changed[1][1], "This line was translated after all.")
            subtitles.write_srt(path, changed)
            rows = subtitles.read_subs(path)
            with self.assertRaises(RuntimeError) as caught:
                engine.export_rows(path, rows)
            self.assertIn("does not describe", str(caught.exception),
                          "the refusal does not say why: %r" % (caught.exception,))

    def test_the_burn_refuses_instead_of_burning_the_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = blocked_file(folder)
            changed = subtitles.read_subs(path)
            changed[1] = (changed[1][0], changed[1][1], "This line was translated after all.")
            subtitles.write_srt(path, changed)
            with self.assertRaises(RuntimeError) as caught:
                engine.burn_source(path)
            self.assertIn("does not describe", str(caught.exception),
                          "the refusal does not say why: %r" % (caught.exception,))

    def test_a_record_that_describes_a_different_number_of_lines_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            path = blocked_file(folder)
            rows = subtitles.read_subs(path)
            subtitles.write_srt(path, rows[:-1])
            with self.assertRaises(RuntimeError) as caught:
                engine.burn_source(path)
            self.assertIn("different number of lines", str(caught.exception))

    def test_an_unreadable_record_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            path = blocked_file(folder)
            with open(edoc.sidecar_path(path), "w", encoding="utf-8") as handle:
                handle.write("{not json")
            with self.assertRaises(RuntimeError) as caught:
                engine.burn_source(path)
            self.assertIn("unreadable", str(caught.exception))

    def test_a_file_with_no_record_is_still_exported_and_burned_as_it_is(self):
        """الملف اللي مالهوش سجل خالص مش ملف مكسور: ده ملف ترجمة عادي."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "plain.srt")
            subtitles.write_srt(path, ROWS)
            rows = subtitles.read_subs(path)
            out, blocked = engine.export_rows(path, rows)
            self.assertEqual([], blocked)
            self.assertEqual([row[2] for row in rows], [row[2] for row in out],
                             "a file with no record at all lost its text")
            source, temp, reason = engine.burn_source(path)
            self.assertEqual(source, path)
            self.assertEqual(temp, "")
            self.assertEqual(reason, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
