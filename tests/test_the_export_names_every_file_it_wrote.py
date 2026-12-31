# -*- coding: utf-8 -*-
"""التصدير بيقول كل اللي خرج، مش آخر ملف كتبه.

العيب: كل صيغة كانت بتكتب سطرها في الشريط لوحدها، فآخر واحدة تخلص هي اللي
بتتكلم. تصدير MP4 وSRT كان بيسيب سطر بيسمّي ملف واحد، واللي قدامه يفتح
الفولدر يدوّر على الباقي - أو ما يعرفش إن فيه باقي.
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

from test_qt import WorkspaceFixture, wait_until  # noqa: E402

SUBS = "1\n00:00:00,000 --> 00:00:01,000\nhello\n"


class TheExportNamesEveryFileItWrote(WorkspaceFixture, unittest.TestCase):
    def ready_window(self):
        _engine, window = self.make(lang="en")
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        srt = os.path.join(folder, "a.srt")
        with open(srt, "w", encoding="utf-8") as handle:
            handle.write(SUBS)
        window.lineset.load(srt)
        self.app.processEvents()
        return window, folder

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

    def status_text(self, window):
        return str(window.workspace.lines.strip_text.text() or "")

    def test_two_formats_are_both_named_in_one_line(self):
        window, folder = self.ready_window()
        self.press_export(window, ("mp4", "srt"))
        said = wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertTrue(said, "the export said nothing about the file it wrote: %r" % (text,))
        self.assertIn(".srt", text,
                      "the line does not name the subtitle that was written: %r" % (text,))
        self.assertIn(".mp4", text,
                      "the line names one file where two formats were asked for: %r" % (text,))
        self.assertIn("Wrote", text,
                      "the line does not say what was written: %r" % (text,))

    def test_a_single_subtitle_export_does_not_fall_over(self):
        """أشهر تصدير: SRT لوحده.

        العيب اللي الحالة دي بتمسكه: التصدير المتزامن بيخلص جوه `export()`،
        فالتقرير كان بيتشالش وهو بيتقفل، والنداء اللي فوقه كان لسه بيقراه -
        `TypeError: 'NoneType' object is not subscriptable`. إصلاح بيحتفظ
        بحالة بين النداءات وبعدين بيقراها بعد ما مسحها هو نفس عيب العدّ
        أثناء الشغل: الميكانيزم شكله بيمسك وهو ماسك حاجة فاضية.
        """
        window, folder = self.ready_window()
        # النداء المباشر، مش ضغطة الزرار: الاستثناء جوه slot بتبلعه Qt، فالحالة
        # كانت بتعدّي وهي بتقع - وده اللي خلّى العيب يوصل للريموت.
        window.export(["srt"])
        self.app.processEvents()
        said = wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertTrue(said, "exporting one subtitle said nothing: %r" % (text,))
        self.assertIn(".srt", text)
        self.assertTrue([name for name in os.listdir(folder) if name.endswith(".srt")],
                        "the subtitle was not written")

    def test_two_failures_are_both_named(self):
        """سطر بيسمّي فشل واحد وفيه اتنين شكله كامل ومش كامل - نفس عيب الصف."""
        window, folder = self.ready_window()
        engine = window.engine
        original = engine.export_subs

        def failing(path, kind):
            if kind in ("vtt", "docx"):
                raise RuntimeError("boom-%s" % kind)
            return original(path, kind)

        engine.export_subs = failing
        self.addCleanup(lambda: setattr(engine, "export_subs", original))
        self.press_export(window, ("srt", "vtt", "docx"))
        wait_until(self.app, lambda: "failed" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertIn("VTT failed", text, "the first failure is not named: %r" % (text,))
        self.assertIn("DOCX failed", text, "the second failure is dropped: %r" % (text,))
        self.assertIn("Wrote", text,
                      "the line reports failures and forgets what was written: %r" % (text,))

    def test_a_format_that_failed_is_said_out_loud_beside_the_one_that_worked(self):
        window, folder = self.ready_window()
        # الحرق بيفشل هنا لأن المحرك المزيّف ما بيعملش فيديو: اللي يهم هو إن
        # السطر بيقول الاتنين - اللي اتكتب واللي فشل - مش النجاح لوحده.
        self.press_export(window, ("mp4", "srt"))
        wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertIn(".srt", text)
        self.assertIn(".mp4", text.lower())
        if "failed" in text.lower():
            self.assertIn("Wrote", text,
                          "a failure replaced the news about what was written: %r" % (text,))


if __name__ == "__main__":
    unittest.main()
