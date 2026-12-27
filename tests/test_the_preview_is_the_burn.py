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
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import tkstub  # noqa: E402

tkstub.install()

import video_clean  # noqa: E402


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

        def fake_run(command, job, cwd=None):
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
        holder = type("Holder", (), {"job": None, "log": lambda text: None})()
        with self.assertRaises(RuntimeError) as caught:
            video_clean.BurnTab._run_ffmpeg(holder, True, self.video, self.empty,
                                           self.folder, "", False)
        self.assertTrue(any(word in str(caught.exception) for word in
                            ("Nothing to burn", u"مفيش حاجة تتحرق")),
                        "the panel preview did not refuse: %r" % str(caught.exception))
        self.assertEqual([], self.calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
