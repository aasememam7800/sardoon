# -*- coding: utf-8 -*-
"""سطر التصدير بيسمّي كل اللي خرج، مش آخر صيغة خلصت.

الشريط كان بيتكتب من كل صيغة لوحدها، فآخر صيغة تخلص هي اللي بتتكلم: تصدير
VTT وTXT كان بيسيب سطر بيسمّي ملف واحد والثاني بيتلاقاه الشخص بنفسه. والصف
بيقول كمان إن صيغة فشلت لازم تتقال معاها، مش تتسكت عشان التانية نجحت.

الفحص بيمشي من الباب اللي الشخص بيستخدمه: بيدوس زرار التصدير بصيغتين
مختارتين، وبيرد على النافذة، وبيقرا السطر اللي وصل للشريط.

والمحرك - الحقيقي والمزيّف - بيرجّع (المسار، عدد السطور). الفحص بيمشي
بالشكل ده زي ما هو: طبقة في الواجهة كانت بتقرا نص، فكل صيغة بتعدّي من
`_export_as` كانت بتتقال «من غير اسم ملف» - والسطر كان بيقول «ما اتكتبش ملف»
عن ملفات اتكتبت.
"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

import tkstub  # noqa: E402

tkstub.install()

from PySide6 import QtCore, QtWidgets  # noqa: E402

from test_qt import WorkspaceFixture, make_srt, make_video, wait_until  # noqa: E402


class TheExportLineNamesEveryFile(WorkspaceFixture, unittest.TestCase):
    def ready(self):
        engine, window = self.make(lang="en")
        path = make_srt(None, "clip.srt", lines=3)
        window.add_paths([make_video(os.path.dirname(path), "clip.mp4")])
        window.show_file(0)
        window.lineset.load(path)
        self.app.processEvents()
        return engine, window

    def press_export(self, window, kinds):
        bar = window.workspace.export_bar
        for key, box in bar.checks.items():
            box.setChecked(key in kinds)

        def accept():
            modal = QtWidgets.QApplication.activeModalWidget()
            if modal is not None:
                modal.accept()

        QtCore.QTimer.singleShot(0, accept)
        bar.export_btn.click()
        self.app.processEvents()

    def said(self, window):
        return str(window.workspace.lines.strip_text.text() or "")

    def test_two_formats_are_both_named(self):
        _engine, window = self.ready()
        self.press_export(window, ("vtt", "txt"))
        wait_until(self.app, lambda: "out.vtt" in self.said(window)
                   and "out.txt" in self.said(window))
        said = self.said(window)
        self.assertIn("out.vtt", said,
                      "the export line does not name the VTT it wrote: %r" % (said,))
        self.assertIn("out.txt", said,
                      "the export line names one format and leaves the other for the "
                      "person to find: %r" % (said,))
        self.assertNotIn("No file was written",
                         said,
                         "two files were written and the line says none were: %r" % (said,))

    def test_a_format_that_failed_is_named_beside_the_one_that_worked(self):
        engine, window = self.ready()
        original = engine.export_subs

        def refuse_txt(path_arg, kind):
            if kind == "txt":
                raise RuntimeError("the disk said no")
            return original(path_arg, kind)

        engine.export_subs = refuse_txt
        self.addCleanup(lambda: setattr(engine, "export_subs", original))
        self.press_export(window, ("vtt", "txt"))
        wait_until(self.app, lambda: "TXT" in self.said(window))
        said = self.said(window)
        self.assertIn("out.vtt", said, "the format that worked is not named: %r" % (said,))
        self.assertIn("TXT", said,
                      "a format failed and the line does not say so, so the person "
                      "believes the export is complete: %r" % (said,))
        self.assertIn("the disk said no", said,
                      "the line names the failure without its reason: %r" % (said,))


if __name__ == "__main__":
    unittest.main()
