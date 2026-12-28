# -*- coding: utf-8 -*-
"""ملف الترجمة اللي بيتشارك ما بيحملش نص المصدر على السطر المحجوب.

الحجب حقيقة على السطر في مستند الترجمة، والملف اللي بيتصدّر كان بيتكتب من
سطور الشباك زي ما هي، والحجب بيتبعت في ملف جانبي. اللي بياخد الـsrt من غير
الملف الجانبي بيقرا السطر غير المترجم بلغة المصدر - وده بالظبط اللي الحجب
اتعمل عشان يمنعه في كل الصيغ التانية.

والملف اللي الشخص شغال عليه بيفضل فيه نص المصدر: هو اللي بيصلّح فيه. الاختبار
بيسأل عن الحاجتين: الملف المصدَّر مفيهوش النص، وملف العمل لسه بيحجب عند الحرق.
"""
import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

try:
    from PySide6 import QtWidgets  # noqa: E402
    import editor_document  # noqa: E402
    import engine  # noqa: E402
    import i18n  # noqa: E402
    import subtitles  # noqa: E402
    from subflow_qt import theme  # noqa: E402
    from subflow_qt.window import MainWindow  # noqa: E402
    from test_qt import FakeEngine, make_video  # noqa: E402
    from qt_teardown import destroy  # noqa: E402
    HAVE_QT = True
except Exception:                                     # pragma: no cover
    HAVE_QT = False

SOURCE = [(0.0, 1.4, "Hello there."),
          (1.6, 3.2, "This line was never translated."),
          (3.4, 4.8, "This one is fine.")]
TRANSLATED = [(0.0, 1.4, "مرحبًا."),
              (1.6, 3.2, "هذا السطر لم يُترجم."),
              (3.4, 4.8, "هذا جيد.")]


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheSharedSrtDoesNotCarryTheSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def make(self):
        i18n.set_language("en")
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.out, True)
        fake = FakeEngine(folder=self.folder)
        values = fake.load_settings()
        values["ui_language"] = "en"
        theme.apply(self.app, True, 100)
        window = MainWindow(fake, values)
        self.addCleanup(destroy, window)

        self.source = os.path.join(self.folder, "talk.srt")
        subtitles.write_srt(self.source, SOURCE)
        # السطر 1 محجوب في مستند الترجمة اللي جنب ملف العمل
        document = editor_document.record_translation(SOURCE, TRANSLATED,
                                                      source_file="talk.mp4",
                                                      target_lang="ar",
                                                      target_file=self.source)
        document.cues[1].blocked = True
        self.assertTrue(editor_document.save_sidecar(document, self.source))

        video = make_video(self.folder, "talk.mp4")
        window.add_paths([video])
        self.entry = window.batch.files[0]
        window.lineset.load(self.source)
        window.batch.preset.naming = "{name}"
        window.batch.preset.out_dir = self.out
        return window

    def test_the_exported_srt_has_no_source_text_on_the_blocked_line(self):
        window = self.make()
        self.assertTrue(window.lineset.lines[1].blocked,
                        "the editor did not pick the blocked line up from the record")
        window.export(["srt"])
        target = os.path.join(self.out, window.batch.preset.output_name(self.entry.path) + ".srt")
        self.assertTrue(os.path.isfile(target), "the export wrote no file at %s" % target)
        rows = subtitles.read_subs(target)
        self.assertEqual(3, len(rows))
        self.assertNotIn("never translated", rows[1][2],
                         "the shared file carries the source text of the blocked line: %r"
                         % (rows[1][2],))
        self.assertIn(rows[1][2], ("", " "),
                      "the blocked line is not blank in the shared file: %r" % (rows[1][2],))
        self.assertEqual(SOURCE[0][2], rows[0][2])
        self.assertEqual(SOURCE[2][2], rows[2][2])

    def test_the_working_file_keeps_its_source_text(self):
        window = self.make()
        window.export(["srt"])
        working = subtitles.read_subs(self.source)
        self.assertEqual(SOURCE[1][2], working[1][2],
                         "the export rewrote the file the person is working in")

    def test_the_record_beside_the_exported_file_describes_it(self):
        """السجل لازم يوصف السطور اللي اتكتبت فعلًا، وإلا الحرق بيرفض الملف."""
        window = self.make()
        window.export(["srt"])
        target = os.path.join(self.out, window.batch.preset.output_name(self.entry.path) + ".srt")
        rows = subtitles.read_subs(target)
        # بيرفع لو السجل ما بيوصفش الملف - وده اللي كان هيحصل لو اتكتب على
        # السطور قبل الحجب بدل بعديه.
        out, blocked = engine.export_rows(target, rows)
        self.assertEqual([1], blocked,
                         "the record beside the exported file lost the blocked line")
        self.assertIn(out[1][2], ("", " "))

    def test_a_burn_of_the_working_file_still_blanks_the_line(self):
        """ملف الشخص وملف المشاركة ما يختلفوش على المحجوب."""
        window = self.make()
        window.export(["srt"])
        source_path, temp, _reason = engine.burn_source(self.source)
        try:
            burned = subtitles.read_subs(temp or source_path)
            self.assertNotIn("never translated", burned[1][2],
                             "a burn of the working file put the source text in the video")
            self.assertIn(burned[1][2], ("", " "))
        finally:
            engine._discard(temp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
