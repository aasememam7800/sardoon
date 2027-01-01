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

    def test_a_second_export_does_not_drop_the_file_the_first_one_wrote(self):
        """الزرار شغال طول ما فيه ملفات في الطابور، فضغطة تانية واردة.

        العيب: التصدير الجديد كان بياخد مكان تقرير اللي لسه شغال، فالصيغة اللي
        خلصت من الأول كانت بتعدّ في تقرير التاني وتقفله بدري، وسطرها كان بيرجع
        لسطر الصيغة الواحدة ويغطّي على الملف اللي التصدير الأول كتبه.
        """
        window, folder = self.ready_window()
        # الضغطتين ورا بعض من غير ما ندّي دورة أحداث للأولى: ده اللي بيحصل لما
        # الشخص يدوس مرتين والتقرير لسه مفتوح. الحرق هنا هو اللي بيفضل شغال
        # بعد الضغطة، وده اللي بيخلي التصديرين يتلاقوا في نفس التقرير.
        window.export(["mp4"])
        window.export(["srt"])
        said = wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        wait_until(self.app, lambda: ".mp4" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertTrue(said, "the second export said nothing: %r" % (text,))
        self.assertIn(".srt", text,
                      "the second export dropped the subtitle it wrote: %r" % (text,))
        self.assertIn(".mp4", text,
                      "the second export dropped the file the first one wrote: %r" % (text,))

    def test_a_format_that_finished_without_a_name_is_named_beside_the_files(self):
        """صيغة خلصت من غير اسم ملف كانت بتختفي من سطر فيه ملفات اتكتبت.

        الحالة دي بتوصل من المحرك لما التصدير يرجع من غير مسار، والصف بيقول
        إن كل صيغة اتطلب منها حاجة بتتسمّى - مش اللي كتب ملف بس.
        """
        window, folder = self.ready_window()
        # الصيغة اللي خلصت من غير مسار: المحرك بيرجّع (None, 0)، وده الشكل اللي
        # الواجهة بتقراه - مش نص ولا tuple فيه مسار. السطر لازم يسمّي الصيغة
        # ويقول إنها خلصت من غير اسم ملف، مش يسكت عنها.
        engine = window.engine
        original = engine.export_subs

        def without_a_path(path_arg, kind):
            if kind == "vtt":
                return None, 0
            return original(path_arg, kind)

        engine.export_subs = without_a_path
        self.addCleanup(lambda: setattr(engine, "export_subs", original))
        window.export(["vtt", "srt"])
        said = wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        self.assertTrue(said, "the export said nothing: %r" % (self.status_text(window),))
        wait_until(self.app, lambda: "VTT" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertIn(".srt", text, "the file that was written is not named: %r" % (text,))
        self.assertIn("VTT", text,
                      "the format that finished is dropped from the line: %r" % (text,))
        self.assertIn("finished without reporting a file name", text,
                      "the line names the format but not that it reported no file: %r" % (text,))

    def test_an_mp4_and_srt_export_names_nothing_it_was_not_asked_for(self):
        """سطر تصدير MP4 وSRT ما بيسمّيش صيغة تالتة.

        التقرير اللي جاب الصف ده كان فيه سطر لتصدير MP4 وSRT بس وهو بيسمّي
        `.vtt`. الحالة دي بتمشي من الزرار بالصيغتين بس وبتقرا السطر: أي صيغة
        تانية كانت هتتسمّى لو التصدير طلبها، لأن المزيّف بيرجّع مسار لكل صيغة
        بتتطلب. فالسطر هو الدليل إن الـvtt ما اتطلبش.
        """
        window, folder = self.ready_window()
        self.press_export(window, ("mp4", "srt"))
        said = wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        self.assertTrue(said, "the export said nothing: %r" % (self.status_text(window),))
        wait_until(self.app, lambda: ".mp4" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertIn(".srt", text, "the subtitle it wrote is not named: %r" % (text,))
        self.assertIn(".mp4", text, "the video it wrote is not named: %r" % (text,))
        for other in (".vtt", "VTT", ".txt", ".ass", ".ssa", ".docx", ".pdf"):
            self.assertNotIn(other, text,
                             "an MP4-and-SRT export named %r, which was not asked "
                             "for: %r" % (other, text))

    def test_a_burn_that_cannot_start_because_one_is_running_does_not_blame_the_video(self):
        """الحرق ما بدأش لأن فيه حرق شغال، والسبب اللي بيتقال هو ده.

        العيب: `burn_mp4` بترجع None من حاجز الشغل الواحد، والنداء فوقها كان
        بيقراها زي False ويقول «مفيش فيديو مربوط بالملف» - والفيديو مربوط
        والحرق شغال. سبب غلط جنب ملف اتكتب فعلًا، في السطر اللي موضوعه إنه ما
        يقولش أقل من اللي يعرفه.
        """
        window, folder = self.ready_window()
        # حالة حرق حقيقي: الزرار بيفضل شغال وهو بيحرق، والحالة دي بتفضل دقايق.
        window.busy = True
        self.addCleanup(lambda: setattr(window, "busy", False))
        window.export(["mp4", "srt"])
        self.app.processEvents()
        said = wait_until(self.app, lambda: ".srt" in self.status_text(window), timeout=20)
        text = self.status_text(window)
        self.assertTrue(said, "the export said nothing about the subtitle: %r" % (text,))
        self.assertIn("MP4 failed", text,
                      "the burn that could not start is not named: %r" % (text,))
        self.assertIn("already running", text,
                      "the line does not say why the burn did not start: %r" % (text,))
        self.assertNotIn("no video", text.lower(),
                         "the line blames the video while the video is attached: %r" % (text,))


if __name__ == "__main__":
    unittest.main()
