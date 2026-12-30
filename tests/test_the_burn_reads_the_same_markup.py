# -*- coding: utf-8 -*-
"""الحرق بيقرا وسوم الشخص بنفس القراءة اللي التصدير بيقراها.

العيب: نسخة الحرق كانت بتسلّم `<i>` و`<b>` و`<u>` لـlibass زي ما هي، وlibass
بيفسّرها بقواعده هو - الوسم اللي مالوش قفلة بيميل لآخر السطر، والسطر اللي كله
وسوم بيتكتب فاضي - بينما التصدير بيقرا الوسوم بـ`subtitles.markup_lines`
وقرّر حاجة تانية: الوسم غير المتطابق نص زي ما هو، والسطر اللي كله وسوم بيفضل
النص اللي الشخص كتبه. يعني نفس الكارت بيطلع بشكلين مختلفين: على الشاشة بحكم
libass، وفي الملف بحكم القراءة بتاعتنا.

البوابة: `subtitles.burn_ready_rows` بيحوّل نص الكارت بالدالة اللي
`exports.write_ssa` بينادي عليها، وهي `subtitles.ass_markup_lines` - قراءة
واحدة، والفرق الوحيد بين السطحين هو الفاصل: `\\N` في ملف SSA، وسطر جديد في
نسخة الحرق. الوسم اللي مالوش قفلة بيتكتب `<{}i>` فما بيتفسّرش، زي ما التصدير
بيكتبه بالظبط.

واللي البوابة ما بتقررهوش: إن libass بيرسم البلوك اللي بنكتبه. ده مقيس على
libass نفسه في `tests/test_burn_text_is_text.py`، ومش بيتمثّل هنا.
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

try:  # pragma: no cover - depends on the box
    import tkinter  # noqa: F401
except Exception:  # noqa: BLE001
    import tkstub

    tkstub.install()

import exports     # noqa: E402
import subtitles   # noqa: E402
import video_clean  # noqa: E402


# نصوص الكارت اللي السطحين لازم يقرأوها قراءة واحدة.
TEXTS = [
    "<i>italic</i> and plain",
    "<i>open",                      # وسم ما اتقفلش: نص، مش ميل لحد آخر السطر
    "<i></i>",                      # سطر كله وسوم: النص اللي الشخص كتبه
    "<b>bold</b> then <u>under</u>",
    "plain with no tag",
    "{braces} and a \\ backslash",  # مش وسم، بس لازم يفضل مهرّب زي ما هو
]


def write_source(path, text):
    """ملف srt فيه كارت واحد، عشان القراءة تتقاس على كارت واحد."""
    body = "1\n00:00:00,000 --> 00:00:02,000\n%s\n" % text
    io.open(path, "w", encoding="utf-8", newline="\n").write(body)


class TheBurnReadsTheSameMarkup(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="burn-markup-")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def burn_body(self, text):
        """نص الكارت في نسخة الحرق: الملف اللي ffmpeg بيقراه."""
        source = os.path.join(self.folder, "subs.srt")
        target = os.path.join(self.folder, "burn.srt")
        write_source(source, text)
        video_clean.write_burnable_srt(source, target)
        lines = io.open(target, encoding="utf-8-sig").read().splitlines()
        return "\n".join(line for line in lines
                         if line.strip() and "-->" not in line
                         and not line.strip().isdigit())

    def ssa_body(self, text):
        """نص الـDialogue في ملف SSA: نفس الكارت من السطح التاني."""
        target = os.path.join(self.folder, "talk.ssa")
        exports.write_ssa(target, [[0.0, 2.0, text]])
        with io.open(target, encoding="utf-8-sig") as handle:
            line = [l for l in handle.read().splitlines()
                    if l.startswith("Dialogue")][0]
        return line.split(",", 9)[9]

    def test_an_unmatched_tag_is_text_in_the_burn_copy(self):
        """`<i>open` بيفضل نص في نسخة الحرق، مش ميل بيفسّره libass."""
        body = self.burn_body("<i>open")
        self.assertNotIn("{\\i1}", body,
                         "the burn copy carried an italic command for a tag that was never closed")
        self.assertIn("<{}i>open", body,
                      "the unmatched tag was left where a renderer reads it as markup: %r" % (body,))

    def test_a_line_that_is_only_tags_is_not_blank_in_the_burn_copy(self):
        """السطر اللي كله وسوم بيتكتب النص اللي الشخص كتبه، مش سطر فاضي."""
        body = self.burn_body("<i></i>")
        self.assertTrue(body.strip(),
                        "the tags-only line reached the burn copy as a blank line")
        self.assertIn("<{}i><{}/i>", body,
                      "the tags-only line was not written as the text the person wrote: %r" % (body,))

    def test_a_matched_pair_is_drawn_from_the_reading(self):
        """الوسم المتطابق بيتحوّل لبلوك ASS من القراءة، مش وسم سايبه libass."""
        body = self.burn_body("<i>italic</i> and plain")
        self.assertIn("{\\b0\\i1\\u0}italic", body)
        self.assertIn("{\\b0\\i0\\u0} and plain", body,
                      "the italic was never closed before the plain words: %r" % (body,))
        self.assertNotIn("<i>", body, "the tag was written as text the renderer reads")

    def test_each_line_carries_its_own_state(self):
        """كل سطر بيفتح حالته ويقفلها، فالبلوك ما بيسرّبش ولا بيضيع على القطع.

        `markup_lines` بيدّي السطر التاني الحالة اللي كانت مفتوحة، فالوسم اللي
        بيفتح في سطر ويقفل في اللي بعده بيكمل مايل في الاتنين - وده بيشتغل بس
        لو السطر الأول قفل حالته، لأن libass بيكمّل الحالة على السطر الجديد.
        """
        body = self.burn_body("<i>one\nand a second</i>")
        first, second = body.split("\n")
        self.assertTrue(first.startswith("{\\b0\\i1\\u0}"), first)
        self.assertTrue(first.endswith("{\\b0\\i0\\u0}"), first)
        self.assertTrue(second.startswith("{\\b0\\i1\\u0}"), second)
        self.assertTrue(second.endswith("{\\b0\\i0\\u0}"), second)

    def test_the_two_surfaces_read_the_same_text(self):
        """نفس الكارت: نسخة الحرق وملف SSA بيقولوا نفس الحاجة بالظبط."""
        for text in TEXTS:
            with self.subTest(text=text):
                self.assertEqual(
                    self.ssa_body(text).replace("\\N", "\n"),
                    self.burn_body(text),
                    "the burn and the export read one cue two different ways: %r" % (text,))


if __name__ == "__main__":
    unittest.main()
