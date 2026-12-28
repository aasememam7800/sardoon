# -*- coding: utf-8 -*-
"""الترقية لازم تلاقي بيانات النسخة القديمة، ولو ما قدرتش تقول للمستخدم فين.

العيب اللي الحالة دي اتولدت منه: مجلد البيانات بقى باسم المنتج الجديد، والكود
اللي كان المفروض ينقل القديم كان بيسأل عن متغير `moved` مش معرّف في أي مكان،
والاستثناء بيتبلع. يعني النقل ما اشتغلش ولا مرة، والبرنامج بيفتح فاضي وبيقول
للمستخدم إن بياناته راحت - وهي موجودة في المجلد القديم.

الحالة الأولى: مجلد قديم فيه إعدادات ونماذج ومخرجات، ومافيش مجلد جديد - بعد
النقل الشغل بيبان. الحالة التانية: نقل ما قدرش يتم - الرسالة بتسمي المجلدين
والملفات بتفضل مكانها. الحالة التالتة: النافذة بتعرض الرسالة دي عند البدء.
"""
import ast
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "subflow_qt_main.py"


INVERTED_MAIN = """
def main():
    settings = engine.load_settings()
    window = create_window(engine, settings, None)
    data_notice = engine.move_data_folder()
    window.announce_startup()
    return 0
"""


def _main_body(source):
    """جسم `main` من نص، عشان نفس القارئ ياخد الجسم الحقيقي والجسم المقلوب."""
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            return node.body
    raise AssertionError("no main() in the source given")


def startup_order_problems(body):
    """مشاكل ترتيب بدء التشغيل في جسم `main`، أو [] لما الترتيب صح."""
    order = {}
    for index, statement in enumerate(body):
        for node in ast.walk(statement):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                order.setdefault(node.func.attr, index)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "create_window"):
                order.setdefault("create_window", index)
    problems = []
    for name in ("move_data_folder", "load_settings", "create_window", "announce_startup"):
        if name not in order:
            problems.append("main() never calls %s, so the notice has no path to the "
                            "person" % name)
    if problems:
        return problems
    if order["move_data_folder"] > order["load_settings"]:
        problems.append("the data folder is moved after settings are read, so the first "
                        "launch after an upgrade writes defaults over the person's settings")
    if order["move_data_folder"] > order["create_window"]:
        problems.append("the window is built before the move, so it cannot carry the notice")
    if order["create_window"] > order["announce_startup"]:
        problems.append("the notice is announced before the window that shows it exists")
    return problems


class TheOldDataFolder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        env = patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        import brand
        import engine
        self.brand = brand
        self.engine = engine

    def old_folder(self, name="SubFlow"):
        folder = self.root / name
        (folder / "models").mkdir(parents=True)
        (folder / "output").mkdir(parents=True)
        (folder / "settings.json").write_text('{"font_scale": 140}', encoding="utf-8")
        (folder / "models" / "small.bin").write_text("weights", encoding="utf-8")
        (folder / "output" / "done.mp4").write_text("video", encoding="utf-8")
        return folder

    def test_an_upgrade_finds_the_work_in_the_old_folder(self):
        """مجلد قديم فيه شغل ومافيش جديد: الشغل بيظهر بعد النقل، بلا رسالة."""
        old = self.old_folder()
        notice = self.engine.move_data_folder()
        new = Path(self.brand.data_dir())
        self.assertTrue((new / "settings.json").is_file(),
                        "the old settings are not in %s after the move, so the "
                        "program opens empty on an upgraded machine" % new)
        self.assertTrue((new / "models" / "small.bin").is_file(),
                        "the models the person already downloaded are not at the "
                        "new data folder")
        self.assertTrue((new / "output" / "done.mp4").is_file(),
                        "the person's finished output did not come across")
        self.assertFalse(old.exists(),
                         "the old folder is still there as well, so the same work "
                         "now exists twice")
        self.assertFalse(notice,
                         "the move worked and the program still has something to "
                         "tell the person: %r" % (notice,))

    def test_a_move_that_cannot_run_says_where_the_work_is(self):
        """نقل ما قدرش يتم: رسالة بتسمي المجلدين، والملفات ما اتلمستش."""
        old = self.old_folder()
        # المجلد الجديد موجود كملف: النقل ما يقدرش يتم، وده اللي بيحصل على
        # جهاز فيه ملف بالاسم ده أو صلاحية مرفوضة.
        (self.root / self.brand.PRODUCT_NAME).write_text("not a folder", encoding="utf-8")
        notice = self.engine.move_data_folder()
        self.assertTrue(notice, "a move that could not run said nothing at all")
        text = " ".join(str(part) for part in notice) if isinstance(notice, tuple) else str(notice)
        self.assertIn(str(old), text,
                      "the message does not name the folder the work is still in: %r"
                      % (text,))
        self.assertIn(self.brand.PRODUCT_NAME, text,
                      "the message does not say where the program was trying to put "
                      "it: %r" % (text,))
        self.assertTrue((old / "settings.json").is_file(),
                        "a failed move lost the settings it was trying to move")

    def test_a_folder_that_vanishes_mid_move_does_not_kill_the_launch(self):
        """مجلد بيختفي بين اللستة والوقت: البرنامج بيفتح، والباقي بيتنقل."""
        old = self.old_folder("SubFlow")
        gone = self.root / "SubFlow4"
        (gone / "models").mkdir(parents=True)
        real = os.path.getmtime

        def flaky(path, _real=real):
            if "SubFlow4" in str(path):
                raise OSError(2, "No such file or directory", str(path))
            return _real(path)

        with patch("engine.os.path.getmtime", side_effect=flaky):
            notice = self.engine.move_data_folder()
        new = Path(self.brand.data_dir())
        self.assertTrue((new / "settings.json").is_file(),
                        "a folder that vanished took the launch down before the "
                        "window existed, and the folder that was still there was "
                        "not moved")
        self.assertFalse(old.exists(), "the old folder was moved and left behind too")

    def test_an_unexpected_error_does_not_kill_the_launch(self):
        """أي استثناء غير متوقع في النقل: البرنامج بيفتح وبقول حصل إيه."""
        old = self.old_folder()
        with patch.object(self.engine, "legacy_data_dirs",
                          side_effect=RuntimeError("boom")):
            notice = self.engine.move_data_folder()
        self.assertTrue(notice, "an unexpected error in the move said nothing")
        self.assertTrue((old / "settings.json").is_file(),
                        "nothing was moved and the settings were touched anyway")

    def test_a_second_folder_with_work_is_named_not_left_silently(self):
        """مجلدين فيهم شغل: واحد بيتنقل، والتاني بيتقال اسمه."""
        first = self.old_folder("SubFlow")
        second = self.old_folder("Mihbar4")
        os.utime(str(second / "settings.json"), (4102444800, 4102444800))
        notice = self.engine.move_data_folder()
        new = Path(self.brand.data_dir())
        self.assertTrue((new / "settings.json").is_file(), "nothing was moved")
        self.assertTrue(notice, "a second folder was left behind and nobody was told")
        # القايمة بتتقارن كمسارات، مش كنص: مسار ويندوز فيه `\` هو مسار، مش
        # escape، والتست اللي بيقرا جملة مركّبة بيتكسر على الجهاز اللي البرنامج
        # بيشتغل عليه فعلًا.
        left = first if second.exists() is False else second
        self.assertEqual([str(left)], [str(path) for path in notice[3]],
                         "the folder left behind is not named in the notice's own "
                         "list: %r" % (notice,))

    def test_a_destination_that_already_holds_data_is_left_alone(self):
        """مجلد جديد فيه شغل: مفيش حاجة بتتنقل، واللي فيه بيفضل زي ما هو."""
        legacy = self.old_folder()
        new = Path(self.brand.data_dir())
        (new / "models").mkdir(parents=True)
        (new / "settings.json").write_text('{"font_scale": 90}', encoding="utf-8")
        (new / "models" / "big.bin").write_text("newer weights", encoding="utf-8")
        before = {path: path.read_bytes() for path in new.rglob("*") if path.is_file()}
        notice = self.engine.move_data_folder()
        after = {path: path.read_bytes() for path in new.rglob("*") if path.is_file()}
        self.assertEqual(before, after,
                         "the move wrote into a data folder that already held work")
        self.assertTrue((legacy / "settings.json").is_file(),
                        "the legacy folder was moved or emptied into a destination "
                        "that was already in use")
        self.assertFalse(notice,
                         "nothing was moved and the program still claims it did: %r"
                         % (notice,))

    def test_the_window_says_it_at_startup(self):
        """الرسالة بتوصل للواجهة، مش للسجل بس."""
        from PySide6 import QtWidgets
        import test_qt
        from subflow_qt.window import MainWindow

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertIsNotNone(app)
        engine = test_qt.FakeEngine({})
        window = MainWindow(engine, engine.load_settings())
        self.addCleanup(window._request_quit)
        window.startup_notice = ("C:/old/SubFlow", "C:/new/Sardoon",
                                 "the folder could not be created", [])
        shown = []
        with patch.object(QtWidgets.QMessageBox, "warning",
                          side_effect=lambda *args, **kwargs: shown.append(args)):
            window.announce_startup()
        self.assertTrue(shown,
                        "the window never told the person where their work is, so an "
                        "upgraded machine opens empty with no explanation")
        said = " ".join(str(part) for call in shown for part in call)
        self.assertIn("C:/old/SubFlow", said,
                      "the message the window shows does not name the old folder: %r"
                      % (said,))

    def test_the_window_says_which_folder_was_left_behind(self):
        """مجلد تاني فيه شغل: النافذة بتسميه، مش السجل بس."""
        from PySide6 import QtWidgets
        import test_qt
        from subflow_qt.window import MainWindow

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertIsNotNone(app)
        engine = test_qt.FakeEngine({})
        window = MainWindow(engine, engine.load_settings())
        self.addCleanup(window._request_quit)
        window.startup_notice = ("C:/old/SubFlow", "C:/new/Sardoon", "",
                                 ["C:/old/Mihbar4"])
        shown = []
        with patch.object(QtWidgets.QMessageBox, "warning",
                          side_effect=lambda *args, **kwargs: shown.append(args)):
            window.announce_startup()
        said = " ".join(str(part) for call in shown for part in call)
        self.assertIn("Mihbar4", said,
                      "the window never names the folder that was left behind: %r"
                      % (said,))

    def test_the_notice_the_move_produces_is_the_one_the_window_shows(self):
        """الطريق الحقيقي: نقل بيطلع رسالة، ونافذة بتتبني بيها، ورسالة بتظهر."""
        from PySide6 import QtWidgets
        import test_qt
        import subflow_qt_main
        from subflow_qt.window import MainWindow  # noqa: F401 - the real class

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertIsNotNone(app)
        legacy = self.old_folder()
        (self.root / self.brand.PRODUCT_NAME).write_text("not a folder", encoding="utf-8")
        notice = self.engine.move_data_folder()
        self.assertTrue(notice, "the move that cannot run produced no notice")
        engine = test_qt.FakeEngine({})
        window = subflow_qt_main.create_window(engine, engine.load_settings(), notice)
        self.addCleanup(window._request_quit)
        self.assertEqual(notice, window.startup_notice,
                         "the notice the move produced did not reach the window, so a "
                         "person opening the program is told nothing")
        shown = []
        with patch.object(QtWidgets.QMessageBox, "warning",
                          side_effect=lambda *args, **kwargs: shown.append(args)):
            window.announce_startup()
        said = " ".join(str(part) for call in shown for part in call)
        self.assertIn(str(legacy), said,
                      "the window did not show the folder the work is still in: %r"
                      % (said,))

    def test_main_hands_the_notice_to_the_window(self):
        """النداء في `main` بيمرّر الرسالة؛ لو اتمرّرت فاضية الحالة فوق بتفشل."""
        tree = ast.parse(io.open(MAIN, encoding="utf-8").read())
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                 and node.func.id == "create_window"]
        self.assertTrue(calls, "subflow_qt_main.py never builds a window through "
                               "create_window, so the notice has no path to it")
        self.assertTrue(any(isinstance(arg, ast.Name) and arg.id == "data_notice"
                            for arg in calls[0].args),
                        "main() builds the window without the notice the move produced")

    def test_the_startup_reads_the_old_folder_before_it_reads_settings(self):
        """ترتيب التنفيذ في `main`، وبيتقرا من الجسم نفسه مش من أرقام السطور."""
        body = _main_body(io.open(MAIN, encoding="utf-8").read())
        self.assertEqual([], startup_order_problems(body))

    def test_the_ordering_check_refuses_a_body_that_inverts_it(self):
        """نفس القارئ على جسم مقلوب: النداء بيرفض، فالرفض متشاهد مش مُدّعى."""
        body = _main_body(INVERTED_MAIN)
        problems = startup_order_problems(body)
        self.assertTrue(problems,
                        "the ordering check accepted a body that reads settings "
                        "before it moves the data folder, so it proves nothing about "
                        "the real one")
        self.assertIn("settings", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
