# -*- coding: utf-8 -*-
"""المعاينة هي نفس الحرق، مش حرق تاني بيشبهه.

العيب: الحرقتين كانتا تنفيذين منفصلين. حرق الدفعة (`_burn_subs`) بيحط الستايل
الافتراضي `DEFAULT_BURN_STYLE` وبيوقف عند ملف مافيهوش سطر نص، وحرق النافذة
(`_run_ffmpeg`) بيحط ستايل تاني مكتوب في مكانه (`"FontName=Arial,FontSize=18"`)
ومافيش عنده البوابة. يعني الشخص بيبص على معاينة مش هي نفس اللي هيتسلّم، والملف
اللي بيقيس عليه بيطلع بلا كابشن.

الاختبار بيقيس الأمر اللي بيتنفذ فعلاً، مش شكل الكود: بيمسك الأمر اللي بيوصل
لـffmpeg في الحالتين.
"""
import ast
import io
import shutil
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402

SOURCE = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()


def write_srt(path, rows):
    blocks = []
    for index, (start, end, text) in enumerate(rows, 1):
        blocks.append("%d\n%s --> %s\n%s\n" % (index, video_clean.srt_time(start),
                                               video_clean.srt_time(end), text))
    io.open(path, "w", encoding="utf-8", newline="\n").write("\n".join(blocks))


class ThePreviewIsTheBurn(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.video = os.path.join(self.folder, "clip.mp4")
        io.open(self.video, "wb").write(b"not really a video")
        self.srt = os.path.join(self.folder, "clip.srt")
        write_srt(self.srt, [(0.0, 2.0, u"سطر")])
        self.empty = os.path.join(self.folder, "empty.srt")
        write_srt(self.empty, [(0.0, 2.0, u"   ")])
        self.calls = []
        self.saved = {name: getattr(video_clean, name) for name in
                      ("tool_path", "has_video_stream", "audio_codecs", "burn_stream_maps",
                       "run_cmd")}
        video_clean.tool_path = lambda name: "ffmpeg" if name == "ffmpeg" else ""
        video_clean.has_video_stream = lambda path: True
        video_clean.audio_codecs = lambda path: None
        video_clean.burn_stream_maps = lambda path: []

        def fake_run(command, job, cwd=None, on_line=None, **_rest):
            self.calls.append(list(command))
            io.open(command[-1], "wb").write(b"burned")

        video_clean.run_cmd = fake_run

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(video_clean, name, value)

    def burn(self, srt, preview):
        return video_clean._burn_subs(self.video, srt, None, lambda text: None,
                                      self.folder, preview=preview)

    def filter_of(self, command):
        return command[command.index("-vf") + 1]

    def test_the_preview_burns_with_the_style_the_final_uses(self):
        """نفس الستايل: اللي بيتشاف هو اللي بيتسلّم."""
        self.burn(self.srt, preview=True)
        self.assertEqual(1, len(self.calls), "the preview never reached ffmpeg")
        self.assertIn(video_clean.DEFAULT_BURN_STYLE, self.filter_of(self.calls[0]),
                      "the preview burned with a style of its own, so what a person sees is "
                      "not what the burn produces")

    def test_the_preview_and_the_final_run_the_same_command(self):
        """مسار واحد: الفرق الوحيد هو اسم الملف ومدة المعاينة."""
        self.burn(self.srt, preview=True)
        self.burn(self.srt, preview=False)
        preview, final = self.calls[0], self.calls[1]
        self.assertEqual(self.filter_of(preview), self.filter_of(final))
        # آخر عنصر هو مسار الملف المؤقت، وهو مختلف بالتصميم (اسم المعاينة غير
        # اسم الناتج)؛ الباقي هو الأمر نفسه.
        keep = lambda command: [part for part in command[:-1] if part not in ("-t", "30")]
        self.assertEqual(keep(preview), keep(final),
                         "the two burns build different commands, so the preview is not the burn")
        self.assertTrue(preview[preview.index("-t") + 1] == "30",
                        "the preview is not limited to its first thirty seconds")

    def test_a_preview_with_nothing_to_burn_is_refused(self):
        """البوابة في المسارين: ملف بلا نص ما يطلعش معاينة اسمها معاينة."""
        with self.assertRaises(RuntimeError) as caught:
            self.burn(self.empty, preview=True)
        # الرسالة مترجمة، فالمعنى هو اللي بيتقاس: مفيش سطر فيه نص.
        self.assertTrue(any(word in str(caught.exception) for word in
                            ("Nothing to burn", u"مفيش حاجة تتحرق")),
                        "the refusal did not say why: %r" % str(caught.exception))
        self.assertEqual([], self.calls, "ffmpeg ran on a subtitle file with no text in it")

    def test_the_panel_preview_is_refused_too(self):
        """ونفس الشيء من النافذة: البوابة مش في مسار واحد بس."""
        holder = type("Holder", (), {"job": None, "log": lambda *args, **kwargs: None})()
        with self.assertRaises(RuntimeError) as caught:
            video_clean.BurnTab._run_ffmpeg(holder, True, self.video, self.empty,
                                           self.folder, "", False)
        self.assertTrue(any(word in str(caught.exception) for word in
                            ("Nothing to burn", u"مفيش حاجة تتحرق")),
                        "the panel preview did not refuse: %r" % str(caught.exception))
        self.assertEqual([], self.calls)


    def test_the_panel_runs_the_same_command_as_the_one_burn_path(self):
        """النافذة بتتنفّذ فعلاً، مش بيتقرأ اسمها في المصدر.

        الحرس القديم كان بيدوّر على `_burn_subs(` جوه نص `_run_ffmpeg` - سؤال
        عن شكل الكود. حاجتين بيفوتوه: النافذة تنادي `_burn_subs` من غير
        `preview=preview`، فالپرڤيو بيبقى حرق كامل وكل الاختبارات بتعدّي؛
        والنافذة تنادي `_burn_subs` وبعدها تبني أمر بتاعها. الاتنين بيتقاسوا
        هنا بالأمر اللي بيوصل لـffmpeg: واحد، ونفس أمر المسار الواحد.
        """
        holder = type("Holder", (), {"job": None, "log": lambda *args, **kwargs: None})()
        video_clean.BurnTab._run_ffmpeg(holder, True, self.video, self.srt,
                                        self.folder, "", False)
        self.assertEqual(1, len(self.calls),
                         "the panel preview reached ffmpeg %d time(s), not once: the panel is "
                         "building a command of its own beside the one burn path"
                         % len(self.calls))
        panel = self.calls[0]
        self.calls = []
        self.burn(self.srt, preview=True)
        self.assertEqual(1, len(self.calls))
        direct = self.calls[0]
        keep = lambda command: [part for part in command[:-1]
                                if part not in ("-t", "30")]
        self.assertEqual(keep(panel), keep(direct),
                         "the panel preview and the one burn path build different commands")
        self.assertIn("-t", panel,
                      "the panel preview carries no duration limit, so the preview flag never "
                      "reached the burn path and the panel burned the whole file")
        self.assertEqual(panel[panel.index("-t") + 1], "30",
                         "the panel preview is not limited to its first thirty seconds")

    def test_the_panel_preview_is_named_as_a_preview(self):
        """الاسم نص الحكاية: اللي بيتسلّم مش هو اللي بيتشاف.

        معاينة اسمها `_subtitled.mp4` بتقلب الحكاية في الاتجاه الغلط: الشخص
        بيفتح ملف ويحسبه اللي هيتسلّم. النص مش كفاية - النافذة ممكن تعدّي
        الپرڤيو صح وتسمّي الناتج غلط - فالاسم بيتقاس هنا على اللي راجع من
        المسار نفسه.
        """
        holder = type("Holder", (), {"job": None, "log": lambda *args, **kwargs: None})()
        preview = video_clean.BurnTab._run_ffmpeg(holder, True, self.video, self.srt,
                                                 self.folder, "", False)
        name = os.path.basename(preview or "")
        self.assertIn("_preview", name,
                      "the panel preview returns %r: a preview that is not named as one is "
                      "the file a person judges the delivered one by" % name)
        self.assertNotIn("_subtitled", name,
                         "the panel preview returns %r: a thirty-second preview saved under "
                         "the name of a delivered file" % name)

    def test_every_helper_is_defined_once(self):
        """التكرار مش بيتشاف بأي اختبار تاني: بايثون بياخد آخر تعريف ويسكت.

        الحاجة دي حصلت فعلاً على أول نسخة من الفرع: بلوك كامل اتزق بدل ما
        السطور اللي كانت هناك تتعدّل، فبقى فيه 16 دالة مساعدة مرتين،
        و`EditorTab` مرتين، و`BurnTab` مرتين - والنسخة اللي بتشتغل هي الأخيرة،
        واختبار التاب كان بيقع على نفس النسخة فما شافش حاجة.
        """
        tree = ast.parse(SOURCE)
        # الأسماء اللي المسار ده بيمسكها: لو أي واحد منها اتعرّف مرتين، النسخة
        # اللي بتشتغل هي الأخيرة، والاختبارات بتقع على نفس النسخة فما بتشوفش.
        names = {"color_hex", "color_code", "family_from_language", "family_from_srt",
                 "ass_color", "burn_style", "parse_time", "parse_srt_text", "write_ass_file",
                 "write_srt_rows", "short_path", "probe_video", "open_folder_path", "beep",
                 "newest_srt", "open_path_in_subtitle_edit", "EditorTab", "BurnTab",
                 "_burn_subs", "_run_ffmpeg"}
        seen, duplicates = {}, []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
                if node.name in seen:
                    duplicates.append("%s (%d and %d)" % (node.name, seen[node.name], node.lineno))
                else:
                    seen[node.name] = node.lineno
        self.assertEqual([], duplicates,
                         "these names are defined twice at module level, so the last one wins "
                         "and every earlier body is dead: %s" % ", ".join(duplicates))

    def test_the_tab_the_app_builds_is_the_one_this_test_exercises(self):
        """التاب اللي التطبيق بيبنيه هو نفس الكلاس اللي الاختبار بيمسكه."""
        tree = ast.parse(SOURCE)
        burn_tabs = [node.lineno for node in tree.body
                     if isinstance(node, ast.ClassDef) and node.name == "BurnTab"]
        self.assertEqual(1, len(burn_tabs),
                         "BurnTab is defined %d times at module level: the App builds the last "
                         "one and a test that names video_clean.BurnTab lands on it too, so a "
                         "duplicate is invisible" % len(burn_tabs))
        builds = [node.lineno for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "BurnTab"]
        self.assertTrue(builds, "nothing constructs the module-level BurnTab")
        # الاسم في المصدر مايتقاسش هنا: `_burn_subs(` ممكن تكون موجودة والنافذة
        # تبني أمر بتاعها بعدها، أو تناديها من غير `preview=preview`. اللي
        # بيتقاس هو الأمر اللي بيوصل لـffmpeg، في
        # test_the_panel_runs_the_same_command_as_the_one_burn_path.


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TheQtPreviewIsTheBurn(unittest.TestCase):
    """المعاينة اللي الشخص بيدوس عليها في نافذة Qt، مش اللي جنبها في Tk.

    الملف اللي فوق بيقيس `video_clean._burn_subs`، والنافذة في Qt مش بتعدي عليه:
    `subflow_qt/window.py` بتنادي `engine.preview_burn`، وده كان بيبني أمر ffmpeg
    بتاعه هو - ستايل مكتوب في مكانه (`FontName=Arial,FontSize=18`) بدل
    `DEFAULT_BURN_STYLE`، ومافيش عنده بوابة «Nothing to burn»، يعني ملف بلا نص
    بيطلع منه mp4 بلا كابشن. الحالتين هنا بيقيسوا الأمر اللي بيوصل لـffmpeg من
    الطريق ده، مش شكل الكود.
    """

    def setUp(self):
        import engine
        self.engine = engine
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.video = os.path.join(self.folder, "clip.mp4")
        io.open(self.video, "wb").write(b"not really a video")
        self.srt = os.path.join(self.folder, "clip.srt")
        write_srt(self.srt, [(0.0, 2.0, u"سطر")])
        self.empty = os.path.join(self.folder, "empty.srt")
        write_srt(self.empty, [(0.0, 2.0, u"   ")])
        self.calls = []
        self.saved = {name: getattr(video_clean, name) for name in
                      ("tool_path", "has_video_stream", "run_cmd", "OUT_DIR", "WORK_DIR")}
        video_clean.tool_path = lambda name: "ffmpeg" if name == "ffmpeg" else ""
        video_clean.has_video_stream = lambda path: True
        video_clean.OUT_DIR = os.path.join(self.folder, "out")
        video_clean.WORK_DIR = os.path.join(self.folder, "work")

        def fake_run(command, job, cwd=None, on_line=None, **_rest):
            self.calls.append(list(command))
            io.open(command[-1], "wb").write(b"burned")

        video_clean.run_cmd = fake_run

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(video_clean, name, value)

    def preview(self, srt, style="", seconds=None):
        if seconds is None:
            return self.engine.preview_burn(self.video, srt, None, lambda text: None, style, False)
        return self.engine.preview_burn(self.video, srt, None, lambda text: None, style, False,
                                        seconds)

    def test_the_qt_preview_burns_with_the_default_the_batch_uses(self):
        """نفس الستايل الافتراضي: اللي بيتشاف هو اللي بيتسلّم."""
        self.preview(self.srt, style="")
        self.assertEqual(1, len(self.calls), "the Qt preview never reached ffmpeg")
        burned = self.calls[0][self.calls[0].index("-vf") + 1]
        self.assertIn(video_clean.DEFAULT_BURN_STYLE, burned,
                      "the Qt preview burned with a style of its own (%r), so the file a person "
                      "previews is not the file the batch will burn" % burned)

    def test_a_qt_preview_with_nothing_to_burn_is_refused(self):
        """نفس البوابة: ملف بلا نص ما يوصلش لـffmpeg من الطريق ده كمان."""
        with self.assertRaises(RuntimeError) as caught:
            self.preview(self.empty, style=video_clean.DEFAULT_BURN_STYLE)
        self.assertTrue(any(word in str(caught.exception) for word in
                            ("Nothing to burn", u"مفيش حاجة تتحرق")),
                        "the refusal did not say why: %r" % str(caught.exception))
        self.assertEqual([], self.calls, "ffmpeg ran on a subtitle file with no text in it")

    def length_of(self, command):
        return command[command.index("-t") + 1]

    def test_a_preview_asked_for_two_seconds_burns_two(self):
        """الطول اللي الطالب طلبه: الرقم مش مكتوب جوه التنفيذ المشترك."""
        self.preview(self.srt, style=video_clean.DEFAULT_BURN_STYLE, seconds=2)
        self.assertEqual(1, len(self.calls), "the Qt preview never reached ffmpeg")
        self.assertEqual("2", self.length_of(self.calls[0]),
                         "the preview burned %s seconds although the caller asked for 2, so the "
                         "length is a literal inside the shared burn rather than a value passed to "
                         "it" % (self.length_of(self.calls[0]),))

    def test_the_default_preview_burns_thirty_seconds(self):
        """والافتراضي 30: اللي النافذة بتنادي بيه ما بيتغيّرش."""
        self.preview(self.srt, style=video_clean.DEFAULT_BURN_STYLE)
        self.assertEqual(1, len(self.calls), "the Qt preview never reached ffmpeg")
        self.assertEqual("30", self.length_of(self.calls[0]))
