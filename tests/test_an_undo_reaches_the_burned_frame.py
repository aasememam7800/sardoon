# -*- coding: utf-8 -*-
"""الحرق بيحرق اللي على الشاشة، حتى بعد تراجع.

الصف اللي بيوصف العيب ده: ولا فحص بيدوس زرار الحرق ويبص على اللي خرج، ومفيش
فحص في الشجرة كلها بيجمع تراجع مع حرق. فحصة «الحرق بيوافق المحرر» كانت بتتقري
من مواضع النداء، مش بتتقاس.

الفحص ده بيمشي من الباب اللي الشخص بيستخدمه: بيشيل السطر من المحرر، بيرجع
بالتراجع، وبعدين بيدوس زرار الحرق في لوحة الحرق. الفرق اللي بيقيسه في الكادر
هو وجود الترجمة نفسها، لأن ده اللي بيفرّق بين الملف اللي فيه السطر والملف
اللي اتكتب والسطر مشيل منه.

الفحص بيحمر في الحالتين اللي الملف ممكن يبقى فيهم نص قديم: `undo()` مش بيعلم
الملف إنه متغيّر (`state.py:650`)، فالفلاش اللي في `window.py:2550` بيعدّي من
غير كتابة والحرق بيقرا النص القديم؛ أو الفلاش نفسه مشيل، فالحرق بيقرا نص قديم
لحد ما المؤقت التلقائي (`AUTOSAVE_MS = 700`) يكتبه - سباق بيبان سليم لأن
المؤقت عادة بيكسب قبل ما حد يبص.
"""
import os
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), ROOT, os.path.join(ROOT, "tests")]

import tkstub  # noqa: E402
from qt_teardown import destroy  # noqa: E402

tkstub.install()

try:
    from PySide6 import QtWidgets
    import engine
    HAVE = True
    WHY = ""
except Exception as error:  # pragma: no cover
    HAVE, WHY = False, str(error)


@unittest.skipUnless(HAVE, "needs PySide6 + the real engine: %s" % WHY)
class AnUndoReachesTheBurnedFrame(unittest.TestCase):
    def setUp(self):
        import translate
        translate.set_key_state({})
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.home = tempfile.mkdtemp()
        for name, folder in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"),
                             ("XDG_DATA_HOME", os.path.join(".local", "share"))):
            os.environ[name] = os.path.join(self.home, folder) if folder else self.home

    def _ffmpeg(self):
        import video_clean
        return video_clean.tool_path("ffmpeg")

    def test_the_burn_carries_the_text_the_person_undid_back_onto_the_screen(self):
        ffmpeg = self._ffmpeg()
        if not ffmpeg:
            self.skipTest("ffmpeg is not installed in this environment")
        from subflow_qt import theme
        from subflow_qt.window import MainWindow
        from test_qt import wait_until

        video = os.path.join(self.home, "lecture.mp4")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error",
                        "-f", "lavfi", "-i", "color=c=0x203040:s=426x240:d=2",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", video], check=True)
        srt = os.path.join(self.home, "lecture.srt")
        with open(srt, "w", encoding="utf-8") as handle:
            handle.write("1\n00:00:00,000 --> 00:00:02,000\nkeep this line\n")

        engine.start_log()
        settings = engine.load_settings()
        theme.apply(self.app, False)
        window = MainWindow(engine, settings)
        window.show()
        self.addCleanup(destroy, window)
        window.ask_quit = lambda: True
        window.add_paths([video])
        window.show_file(0)
        window.lineset.load(srt)
        self.app.processEvents()
        entry = window.batch.files[0]

        # النص بيتفضّى ويتحفظ، وبعدين بيترجع بالتراجع: الشاشة فيها السطر،
        # والملف على القرص لسه فاضي لحد ما حد يكتبه. الفرق ده هو اللي الفحص
        # بيقيسه في الكادر - لو الحرق قرا الملف بدل الشاشة، مفيش ترجمة تتحرق.
        window.lineset.set_text(0, "")
        self.app.processEvents()
        self.assertTrue(window.lineset.flush(), "the emptied line was not written")
        with open(srt, encoding="utf-8") as handle:
            self.assertNotIn("keep this line", handle.read(),
                             "the file still holds the text the person is about to undo")
        window.lineset.undo()
        self.app.processEvents()
        self.assertTrue(window.lineset.lines, "undo did not bring the line back")
        self.assertEqual(window.lineset.lines[0].text, "keep this line")

        # مجلد الناتج بيتفضّى قبل الحرق: ملف محروق من تشغيل سابق بنفس الاسم كان
        # بيملّي الانتظار، والفحص كان بيقرا كادر قديم ويعدّي.
        import shutil
        out_dir = window.engine.output_dir()
        shutil.rmtree(out_dir, ignore_errors=True)
        # زرار الحرق في لوحة الحرق - نفس الباب اللي الشخص بيدوس منه.
        window.workspace.burn_panel.burn_btn.click()
        self.app.processEvents()
        # الملف اللي الحرق بيقراه، في اللحظة اللي الزرار اتداس فيها: التراجع
        # لازم يكون وصل للقرص قبل الحرق، وإلا الحرق بيقرا النسخة القديمة.
        with open(srt, encoding="utf-8") as handle:
            at_press = handle.read()
        self.assertIn("keep this line", at_press,
                      "the burn was asked to run while the file still held the text the "
                      "person undid: %r" % (at_press,))

        def written():
            if not os.path.isdir(out_dir):
                return None
            # الحرق بيكتب ملف `.part-` الأول؛ ده مش ناتج، والانتظار عليه
            # بيسلّم الفحص ملف نصّه مكتوب.
            found = [os.path.join(out_dir, name) for name in os.listdir(out_dir)
                     if name.endswith(".mp4") and not name.startswith(".")]
            return found[0] if found else None

        # الدليل هو ملف على القرص، مش علامة على الصف: `entry.burned` ممكن تكون
        # محفوظة من تشغيل سابق، والفحص ساعتها بيقرا كادر قديم ويقول إنه شاف.
        wait_until(self.app, lambda: written() is not None, timeout=90)
        burned = written()
        self.assertTrue(burned, "the burn control wrote no video in %s" % (out_dir,))

        def frame(path, name):
            out = os.path.join(self.home, name)
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", "1",
                            "-i", path, "-frames:v", "1", out], check=True)
            from PIL import Image
            return Image.open(out).convert("RGB")

        from PIL import ImageChops
        plain, with_subs = frame(video, "plain.png"), frame(burned, "burned.png")
        self.assertIsNotNone(
            ImageChops.difference(plain, with_subs).getbbox(),
            "the burned frame carries no subtitle: the burn read the file without the "
            "line the person undid back onto the screen")


if __name__ == "__main__":
    unittest.main()
