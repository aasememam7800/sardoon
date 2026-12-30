# -*- coding: utf-8 -*-
"""كارت مداه أطول من اللي نصّه يقدر يملاه ما بيخرجش من البرنامج.

الفحص كان بيتنادى على مسار التفريغ ومسار الترجمة بس. الملف اللي بيخرج - تصدير
أو حفظ من المحرر - ما كانش بيتسأل، فالشخص بيسلّم ملف بيدّعي مدى نصّه نفسه
بيكذّبه. البوابة هنا: التصدير والحفظ بيسألوا قبل ما يكتبوا أي بايت، وبيرفضوا
برقم الكارت ووقته عشان الشخص يلاقيه.

واللي البوابة ما بتقررهوش: الفرع التاني للفحص - كارت مداه جوّه السقف وكلامه
لسه ما بيملاهوش - محتاج أوقات الكلمات، والتصدير ما بيوصلهوش أوقات كلمات. ده
مكتوب في `refuse_unfillable_spans` نفسه، ومش بيتمثّل هنا على إنه مقيس.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

try:  # pragma: no cover - depends on the box
    import tkinter  # noqa: F401
except Exception:  # noqa: BLE001
    import tkstub

    tkstub.install()

import engine  # noqa: E402
import qc  # noqa: E402
import video_clean  # noqa: E402


BAD = [[0.0, 60.0, "one word"]]          # 60 ثانية لكلمة واحدة: أطول من السقف بكتير
GOOD = [[0.0, 2.0, "a line that fits"]]  # مدى قصير ونصّه بيملاه


class ASpanTheTextCannotFillIsNotExported(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.saved_out = video_clean.OUT_DIR
        video_clean.OUT_DIR = self.folder

    def tearDown(self):
        video_clean.OUT_DIR = self.saved_out

    def _files(self):
        found = []
        for root, _dirs, names in os.walk(self.folder):
            for name in names:
                found.append(os.path.join(root, name))
        return sorted(found)

    def test_the_editor_save_refuses_before_it_writes(self):
        """الحفظ بيرفض، والملف ما بيتكتبش خالص."""
        target = os.path.join(self.folder, "lines.srt")
        with self.assertRaises(qc.UnfillableSpan) as raised:
            engine.save_subs(target, BAD)
        self.assertEqual(raised.exception.cue, 1,
                         "the refusal does not name the cue it refused")
        self.assertFalse(os.path.exists(target),
                         "the file was written before the refusal")
        self.assertEqual(self._files(), [],
                         "the save left something behind: %r" % (self._files(),))

    def test_the_export_refuses_before_it_writes(self):
        """التصدير بيرفض، ومفيش ملف تصدير بيتكتب."""
        source = os.path.join(self.folder, "source.srt")
        video_clean.write_srt_rows(source, BAD)
        before = self._files()
        with self.assertRaises(qc.UnfillableSpan):
            engine.export_subs(source, "vtt")
        after = self._files()
        self.assertEqual(after, before,
                         "the export wrote something before refusing: %r"
                         % ([name for name in after if name not in before],))

    def test_a_file_whose_spans_fit_still_saves_and_exports(self):
        """ملف سليم بيعدّي: الرفض مش رفض لكل حاجة."""
        target = os.path.join(self.folder, "good.srt")
        saved = engine.save_subs(target, GOOD)
        self.assertTrue(os.path.exists(saved), "a good file did not save")
        exported, count = engine.export_subs(saved, "vtt")
        self.assertTrue(os.path.exists(exported), "a good file did not export")
        self.assertEqual(count, 1)

    def test_the_message_names_the_cue_and_its_time(self):
        """الرسالة بتقول رقم الكارت ووقته، عشان الشخص يلاقيه."""
        error = qc.UnfillableSpan(42, 751.0, 60.0, 2.0)
        message = video_clean.unfillable_span_message(error)
        self.assertIn("line 42", message, "the message does not name the line: %r" % (message,))
        self.assertIn("12:31", message, "the message does not name the time: %r" % (message,))

    def _tk_editor(self, path):
        """محرر Tk من غير نافذة: الكائن بالسمات اللي المسار بيقراها بس."""
        editor = video_clean.EditorTab.__new__(video_clean.EditorTab)
        editor.rows = BAD
        editor.path = path
        editor.log = lambda *_args, **_kwargs: None
        return editor

    def test_the_tk_editor_save_refuses_and_leaves_nothing_behind(self):
        """حفظ المحرر بيرفض، والمجلد زي ما هو: لا كتابة ولا نسخة احتياطية.

        الحالة دي بتقيس المجلد مش محتوى الملف: النسخة الاحتياطية ملف تاني،
        وحالة بتقيس المحتوى ما بتشوفهاش - وده اللي خلّى الفحص اللي بعد النسخة
        الاحتياطية يبان أخضر.
        """
        path = os.path.join(self.folder, "tk.srt")
        video_clean.write_srt_rows(path, GOOD)
        before = sorted(os.listdir(self.folder))
        editor = self._tk_editor(path)
        with mock.patch.object(video_clean.messagebox, "showwarning") as warned:
            editor.save()
        self.assertTrue(warned.called, "the editor did not tell the person why it refused")
        self.assertEqual(sorted(os.listdir(self.folder)), before,
                         "the refused save left something behind: %r"
                         % ([name for name in os.listdir(self.folder) if name not in before],))

    def test_the_sentence_says_which_verb_failed(self):
        """جملتين، واحدة لكل فعل: الحفظ ما بيقولش «مش هنقدر نصدّر»."""
        save = video_clean.friendly_error(qc.UnfillableSpan(7, 65.0, 60.0, 2.0, "save"))
        export = video_clean.friendly_error(qc.UnfillableSpan(7, 65.0, 60.0, 2.0, "export"))
        self.assertIn("Cannot save", save, "the save path does not say it was a save: %r" % (save,))
        self.assertIn("Cannot export", export, "the export path does not say it was an export: %r" % (export,))
        for text in (save, export):
            self.assertIn("line 7", text, "the sentence does not name the line: %r" % (text,))
            self.assertIn("1:05", text, "the sentence does not name the clock time: %r" % (text,))

    def test_the_tk_editor_export_refuses_before_asking_for_a_name(self):
        """التصدير بيرفض قبل ما يسأل عن اسم الملف: مفيش حوار ولا ملف."""
        editor = self._tk_editor(os.path.join(self.folder, "tk.srt"))
        with mock.patch.object(video_clean.filedialog, "asksaveasfilename") as asked:
            with mock.patch.object(video_clean.messagebox, "showwarning") as warned:
                editor.export_as("vtt")
        self.assertFalse(asked.called, "the export asked for a file name before refusing")
        self.assertTrue(warned.called, "the export refused without telling the person")



if __name__ == "__main__":
    unittest.main()
