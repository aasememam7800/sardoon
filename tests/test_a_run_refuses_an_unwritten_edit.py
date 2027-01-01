# -*- coding: utf-8 -*-
"""الدفعة ما بتبدأش على تعديل في المحرر ما اتكتبش على القرص.

`start_batch` بينادي `lineset.flush()` وبيرمي اللي رجع منه. النداء الواحد
والتبديل بيعتّروا في الحالة دي (`leave_current` بيسأل `has_unsaved` وبعدين
بيرجّع `flush()`)، فالدفعة كانت الحتة الوحيدة اللي بتشتغل على الملف اللي على
القرص وبتقول إنها بدأت - يعني نسخة قديمة من غير ما حد يقول.

الحالتين هنا بتقيسوا السطح اللي الشخص بيقراه: الملف على القرص، والدفعة اللي
ما بدأتش. اللي مش بيتقاس هو القيمة اللي رجعت من `flush` لوحدها، لأن برنامج
بيرجّع الصح وبيشتغل برضه بيعدّي الحالة دي.
"""
import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tkstub  # noqa: E402

tkstub.install()

from test_qt import HAVE_QT, WorkspaceFixture, make_video  # noqa: E402

SRT = """1
00:00:01,000 --> 00:00:02,000
one

2
00:00:03,000 --> 00:00:04,000
two
"""


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ARunRefusesAnUnwrittenEdit(WorkspaceFixture, unittest.TestCase):
    def loaded(self):
        """نافذة، ملف على القرص، والملف مفتوح في المحرر مع تعديل لسه في المهلة."""
        engine, window = self.make(behavior={}, lang="en")
        folder, paths = self.files("a.srt")
        with open(paths[0], "w", encoding="utf-8") as handle:
            handle.write(SRT)
        # الطابور لازم يكون فيه شغل، وإلا الرفض جايز يكون «مفيش ملفات» مش الحارس
        window.add_paths([make_video(folder, "clip.mp4")])
        self.assertEqual(1, len(window.batch.files), "the queue did not take the file")
        window.lineset.load(paths[0])
        self.app.processEvents()
        # تعديل في المحرر مش مكتوب على القرص، وحفظه بيفشل
        window.lineset.lines[0].text = "edited in the editor"
        window.lineset.mark_dirty() if hasattr(window.lineset, "mark_dirty") else None
        window.lineset._dirty = True

        def refuse(path, rows):
            raise IOError("the disk said no")
        window.engine.save_subs = refuse
        self.assertTrue(window.lineset.has_unsaved(),
                        "the case did not manage to leave an unwritten edit")
        return engine, window, paths[0]

    def test_a_batch_does_not_start_over_an_edit_that_was_never_written(self):
        engine, window, path = self.loaded()
        before = open(path, encoding="utf-8").read()

        started = window.start_batch()

        self.assertFalse(
            started,
            "the batch started over a file whose edit was never written, so it would run on the "
            "old bytes and report as if it had started")
        self.assertEqual(before, open(path, encoding="utf-8").read(),
                         "the run changed the file on disk, so this case is not measuring the "
                         "state it claims to")
        self.assertEqual([], engine.calls,
                         "the batch reached the engine, so it started rather than refusing")

    def test_a_batch_over_a_clean_editor_starts_and_reaches_the_engine(self):
        """المحرر نضيف: مفيش تعديل، فـ`flush()` بترجّع False وده مش فشل.

        من غير `and unwritten` في الحارس، الشرط بيبقى «flush رجعت False» -
        وده بيحصل في كل محرر نضيف - فالدفعة العادية كانت هتترفض كلها.
        """
        engine, window = self.make(behavior={}, lang="en")
        folder, paths = self.files("a.srt")
        with open(paths[0], "w", encoding="utf-8") as handle:
            handle.write(SRT)
        window.add_paths([make_video(folder, "clip.mp4")])
        window.lineset.load(paths[0])
        self.app.processEvents()
        self.assertFalse(window.lineset.has_unsaved(), "the editor is not clean")

        started = window.start_batch()

        self.assertTrue(started,
                        "a batch over a clean editor was refused, which is every ordinary run")
        window.cancel()

    def test_the_refusal_says_why_on_the_status_line(self):
        """الرفض الساكت مش رفض: السطر اللي الشخص بيقراه لازم يقول السبب."""
        from subflow_qt.strings import tr
        _engine, window, _path = self.loaded()

        window.start_batch()

        self.assertIn("did not start", window.workspace.lines.strip_text.text(),
                      "the batch refused without saying why on the status line, so the person "
                      "sees a start button that did nothing")
        self.assertEqual(tr("run_refused_unsaved"), window.workspace.lines.strip_text.text())

    def test_a_batch_starts_when_the_edit_did_reach_the_disk(self):
        engine, window, path = self.loaded()
        window.engine.save_subs = lambda path, rows: path

        started = window.start_batch()

        self.assertTrue(started, "a batch was refused although the edit could be written")

    def test_an_export_does_not_run_over_an_edit_that_was_never_written(self):
        """التصدير بيقرا الملف من القرص، فالحارس لازم يقف قدامه كمان.

        `export` كان تاني نداء بيرمي نتيجة `flush`: التعديل في المهلة، والملف
        اللي بيخرج هو القديم، والسطر بيقول إن التصدير خلص.
        """
        from subflow_qt.strings import tr
        engine, window, path = self.loaded()
        before = open(path, encoding="utf-8").read()
        exported = []
        window.engine.export_subs = lambda *a, **k: exported.append(a) or ("/tmp/never.srt", 1)

        ran = window.export(["vtt"])

        self.assertFalse(ran,
                         "the export ran over a file whose edit was never written, so it shipped "
                         "the old bytes and reported as if it had exported")
        self.assertEqual([], exported, "the export reached the engine, so it ran rather than refusing")
        self.assertEqual(before, open(path, encoding="utf-8").read(),
                         "the export changed the file on disk, so this case is not measuring the "
                         "state it claims to")
        self.assertEqual(tr("export_refused_unsaved"), window.workspace.lines.strip_text.text(),
                         "the export refused without saying why on the status line")

    def test_an_export_over_a_clean_editor_runs(self):
        """من غير `and unwritten`، كل تصدير من محرر نضيف كان هيترفض."""
        engine, window, path = self.loaded()
        window.lineset._dirty = False
        self.assertFalse(window.lineset.has_unsaved(), "the editor is not clean")
        exported = []
        window.engine.export_subs = lambda *a, **k: exported.append(a) or ("/tmp/out.srt", 1)

        window.export(["vtt"])

        # The export runs on a spawned runner, so the stub is reached after the
        # call returns - the same shape every ordinary export has. Bounded, so a
        # runner that never runs fails here instead of hanging the shard.
        deadline = time.time() + 5.0
        while time.time() < deadline and not exported:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertEqual(1, len(exported),
                         "an export over a clean editor was refused, which is every ordinary export")
        self.assertFalse(window.lineset.has_unsaved(),
                         "the edit is still unwritten although the batch started")
        window.cancel()


if __name__ == "__main__":
    unittest.main()
