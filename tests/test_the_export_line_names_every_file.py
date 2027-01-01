# -*- coding: utf-8 -*-
"""سطر التصدير بيسمّي كل اللي خرج، مش آخر صيغة خلصت.

الشريط كان بيتكتب من كل صيغة لوحدها، فآخر صيغة تخلص هي اللي بتتكلم: تصدير
VTT وTXT كان بيسيب سطر بيسمّي ملف واحد والثاني بيتلاقاه الشخص بنفسه. والصف
بيقول كمان إن صيغة فشلت لازم تتقال معاها، مش تتسكت عشان التانية نجحت.

الفحص بيمشي من الباب اللي الشخص بيستخدمه - `window.export([...])` - وبيستنى
الطابور الحقيقي يخلص، وبيقرا السطر اللي وصل للشريط.
"""
import os
import unittest

from test_qt import (FakeEngine, HAVE_QT, WorkspaceFixture, make_srt, make_video,
                     wait_until)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheExportLineNamesEveryFile(WorkspaceFixture, unittest.TestCase):
    def ready(self):
        engine, window = self.make(lang="en")
        # `_export_as` بيستقبل مسار (نص) من المحرك، مش (مسار، عدد) زي ما
        # `FakeEngine.export_subs` بيرجّع. المحرك المزيّف كان بيرجّع tuple،
        # فالسطر كان بيقول «صيغة خلصت من غير اسم ملف» في كل فحص للتصدير -
        # الفحص هنا بيستخدم الشكل اللي المسار بيقراه.
        _raw = engine.export_subs
        engine.export_subs = lambda path, kind: str(_raw(path, kind)[0])
        path = make_srt(None, "clip.srt", lines=3)
        window.add_paths([make_video(os.path.dirname(path), "clip.mp4")])
        window.show_file(0)
        window.lineset.load(path)
        self.app.processEvents()
        return engine, window

    def said(self, window):
        return window.workspace.lines.strip_text.text()

    def test_two_formats_are_both_named(self):
        _engine, window = self.ready()
        window.export(["vtt", "txt"])
        wait_until(self.app, lambda: "out.vtt" in self.said(window)
                   and "out.txt" in self.said(window))
        said = self.said(window)
        self.assertIn("out.vtt", said,
                      "the export line does not name the VTT it wrote: %r" % (said,))
        self.assertIn("out.txt", said,
                      "the export line names one format and leaves the other for the "
                      "person to find: %r" % (said,))

    def test_a_format_that_failed_is_named_beside_the_one_that_worked(self):
        engine, window = self.ready()
        original = engine.export_subs

        def refuse_txt(path_arg, kind):
            if kind == "txt":
                raise RuntimeError("the disk said no")
            return original(path_arg, kind)

        engine.export_subs = refuse_txt
        window.export(["vtt", "txt"])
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
