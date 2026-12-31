# -*- coding: utf-8 -*-
"""الرفض بيوصل للشخص جملة، على كل طريق، ومش بيتقال كأنه نجاح.

الرفض (`qc.UnfillableSpan`) كان بيتمسك على تسع طرق، وأربعة منهم بس بيحوّلوه
لجملة. الباقي كان بيعرض `str(error)`، وده «cue 1 at 60.00 s»: رقم الكارت من غير
ما يقول إيه الغلط. واتنين أسوأ: طريق `_export_srt` كان بيرجّع `None` فيتسجّل
الصيغة في «خلصت»، وطريق الدمج كان بيعدّي على `friendly_engine_error` فيطلع
فشل ترجمة.

مفيش باب واحد بتمر منه الطرق: الترجمة بتتعمل في مكانها، والفحص اللي بيمنع
طريق جديد من إنه يعرض إحداثي هو الحالة اللي تحت. الحالات اللي فوق بتقيس الطرق
نفسها - من الزرار اللي الشخص بيدوسه - مش دالة وسيطة: ملف `errors.py` اللي كان
بيقول إن الطرق بتمر منه مكانش بيستورده غير الملف ده، فالجملة كانت بتتحقّق
على وحدة محدش بينادي عليها.
"""
import ast
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_qt import HAVE_QT, make_srt  # noqa: E402

import qc  # noqa: E402
import video_clean  # noqa: E402

REASON = "claims a span its text cannot fill"


def _refusal(action="export"):
    """نفس الرفض اللي بيطلع من السطر التالت: مداه أطول من اللي نصّه بيملاه."""
    return qc.UnfillableSpan(3, 61.0, 60.0, 2.0, action=action)


class _Engine(object):
    """محرك بيفشل عند الطلب، وبيرجّع السطور الثلاثة وقت التحميل."""

    APP_VERSION = "0.0.0"

    def __init__(self, fail=None):
        self.fail = fail
        self.exported = []

    def read_subs(self, path):
        return [[1.0, 2.0, "one"], [3.0, 4.0, "two"], [5.0, 6.0, "three"]]

    def export_subs(self, path, kind):
        if self.fail is not None:
            raise self.fail
        self.exported.append((path, kind))
        return path, 3

    def save_subs(self, path, rows):
        if self.fail is not None:
            raise self.fail
        return path

    def friendly_error(self, error):
        return video_clean.friendly_error(error)

    def log_exception(self, note):
        pass

    def output_dir(self):
        return os.path.dirname(self.exported[0][0]) if self.exported else "."

    def pdf_available(self):
        return True


if HAVE_QT:
    from PySide6 import QtWidgets  # noqa: E402

    from subflow_qt import pages_editor  # noqa: E402
    from subflow_qt.state import LineSet  # noqa: E402


@unittest.skipUnless(HAVE_QT, "needs PySide6")
class AnExportRefusalReachesTheStatusLineAsTheSentence(unittest.TestCase):
    """الزرار اللي في صفحة المحرر، واللي بيقول للمستخدم إيه اللي حصل.

    الطريق ده كان بيترجم رفض الحفظ ويسيب رفض التصدير `str(error)`، على بعد
    سطور من بعض.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _page(self, engine):
        page = pages_editor.EditorPage(engine, {})
        self.addCleanup(page.deleteLater)
        page.load_file(make_srt())
        self.app.processEvents()
        return page

    def test_the_export_button_says_what_is_wrong_and_which_line(self):
        page = self._page(_Engine(_refusal()))
        page.export_buttons["vtt"].click()
        self.app.processEvents()
        said = page.status.text()
        self.assertIn(REASON, said,
                      "the export button showed something that does not say what is "
                      "wrong: %r" % (said,))
        self.assertIn("line 3", said,
                      "the sentence does not name the line: %r" % (said,))
        self.assertNotIn("cue 1 at", said,
                         "the coordinate the exception carries reached the screen: %r"
                         % (said,))

    def test_a_good_export_still_says_the_file_was_written(self):
        engine = _Engine()
        page = self._page(engine)
        page.export_buttons["vtt"].click()
        self.app.processEvents()
        self.assertTrue(engine.exported, "the button never reached the engine")
        self.assertIn(os.path.basename(engine.exported[0][0]), page.status.text(),
                      "the export happened and the status line does not say so: %r"
                      % (page.status.text(),))


@unittest.skipUnless(HAVE_QT, "needs PySide6")
class ASaveRefusalReachesTheSaveFailedSignalAsTheSentence(unittest.TestCase):
    """طريق الحفظ التلقائي: `saveFailed` هو اللي بيتعرض في الشباك زي ما هو."""

    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_the_save_failure_signal_carries_the_sentence(self):
        path = make_srt()
        lines = LineSet(_Engine(_refusal("save")), path)
        lines.load(path)
        said = []
        lines.saveFailed.connect(said.append)
        self.assertTrue(lines.set_text(0, "edited, and the write will refuse"))
        self.assertFalse(lines.save(), "the save said it wrote a refused line")
        self.assertEqual(1, len(said), said)
        self.assertIn(REASON, said[0],
                      "the save failure arrived without saying what is wrong: %r"
                      % (said[0],))
        self.assertIn("line 3", said[0],
                      "the save sentence does not name the line: %r" % (said[0],))


class TheMergeRouteDoesNotBlameTheEngine(unittest.TestCase):
    """الرفض اللي بيطلع من مستند الشخص وقت الدمج كان بيوصل كفشل ترجمة.

    الطريق الكامل محتاج الشباك والدمج شغّال؛ اللي بيتقاس هنا المُترجِم اللي
    الطريق بيمرّر له، وهو اللي بيبني الجملة اللي الشخص بيقراها.
    """

    def test_the_engine_error_translator_recognises_the_refusal(self):
        said = video_clean.friendly_engine_error(_Engine(), _refusal())
        self.assertIn(REASON, said,
                      "a refusal in the merge path still reads as something else: %r"
                      % (said,))
        self.assertIn("line 3", said, said)
        self.assertNotIn("cue 1 at", said, said)


class EveryRouteGoesThroughATranslator(unittest.TestCase):
    """الحالة اللي بتفضل بعد ما حد يضيف طريق جديد.

    الطريق اللي بيشوف الاستثناء بنفسه هو الطريق اللي ممكن يعرض إحداثي. الفحص
    ده بيمنع واحد جديد: كل نداء لـ`export_subs`/`save_subs` في `subflow_qt/`
    لازم يكون جوه `try` معالجها بينادي `friendly_error` أو `_error_text`، أو
    جوه دالة بتتمرّر لـ`runner.start` ومعالجها بيترجم.
    """

    def _calls(self, tree):
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in ("export_subs", "save_subs"):
                yield node

    TRANSLATORS = ("friendly_error", "_error_text", "friendly_engine_error")

    def _translates(self, node):
        for inner in ast.walk(node):
            name = None
            if isinstance(inner, ast.Attribute):
                name = inner.attr
            elif isinstance(inner, ast.Name):
                name = inner.id
            if name in self.TRANSLATORS:
                return True
        return False

    def _guarded_functions(self, tree):
        """أسماء الدوال اللي بتتمرّر لـ`runner.start` ومعالجها بيترجم."""
        names = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (isinstance(func, ast.Attribute) and func.attr == "start"):
                continue
            translating = any(keyword.arg == "on_error" and self._translates(keyword.value)
                              for keyword in node.keywords)
            if not translating:
                continue
            for arg in node.args:
                if isinstance(arg, ast.Name):
                    names.add(arg.id)
                elif isinstance(arg, ast.Lambda):
                    pass
        return names

    def _enclosing_function(self, node, parents):
        child = node
        while child in parents:
            parent = parents[child]
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return parent.name
            child = parent
        return None

    def _in_translating_try(self, node, parents):
        child = node
        while child in parents:
            parent = parents[child]
            if isinstance(parent, ast.Try) and child in parent.body:
                return any(self._translates(handler) for handler in parent.handlers)
            child = parent
        return False

    def test_no_interface_module_shows_a_raw_exception_from_these_calls(self):
        folder = os.path.join(ROOT, "subflow_qt")
        offenders = []
        seen = []
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=name)
            parents = {}
            for node in ast.walk(tree):
                for child in ast.iter_child_nodes(node):
                    parents[child] = node
            guarded = self._guarded_functions(tree)
            # ودالة بتنادي واحدة محروسة: `work` هي اللي بتتمرّر للـrunner،
            # وهي اللي بتنادي الدمج - فالنداء جوه الدمج محمي بالمعالج بتاعها.
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in guarded:
                    for inner in ast.walk(node):
                        if isinstance(inner, ast.Call):
                            func = inner.func
                            called = getattr(func, "attr", None) or getattr(func, "id", None)
                            if called:
                                guarded.add(called)
            for call in self._calls(tree):
                seen.append("%s:%d" % (name, call.lineno))
                if self._in_translating_try(call, parents):
                    continue
                if self._enclosing_function(call, parents) in guarded:
                    continue
                offenders.append("%s:%d" % (name, call.lineno))
        # العدد جزء من الحالة: مسار بيعدّ صفر نداء ويقول «مفيش مخالف» بيمرّ
        # لما الأسماء اللي بيدوّر عليها تتغيّر، وساعتها الفحص بيتقفل من غير
        # ما حد يعرف. الرسالة بتقول العدد اللي اتشاف، فالقراءة بتفرّق بين
        # «صفر مخالف من تسعة» و«صفر من صفر».
        self.assertTrue(seen,
                        "the walk found no call site of export_subs or save_subs in "
                        "subflow_qt, so the names it looks for have moved and this case "
                        "is checking nothing")
        self.assertEqual([], offenders,
                         "these %d of %d call sites can show the person a raw exception: %s"
                         % (len(offenders), len(seen), ", ".join(offenders)))


class TheSrtRouteReportsItInsteadOfFilingItAsFinished(unittest.TestCase):
    """طريق `_export_srt` كان بيرجّع `None`، واللي بيستقبله بيسجّل الصيغة في
    «خلصت» - فالرفض كان بيتقال للشخص كأن الملف اتكتب.

    الحالة بتقرا الشكل اللي بيمنع ده: كل `return` في الطريق بيرجّع (الملف،
    الخطأ)، والنداء بيفرّدهم على `_note_export` اللي بياخد الاتنين. `None`
    لوحده هو اللي كان بيتسجّل صيغة خلصت.
    """

    def _tree(self):
        path = os.path.join(ROOT, "subflow_qt", "window.py")
        with open(path, encoding="utf-8") as handle:
            return ast.parse(handle.read(), filename="window.py")

    def _method(self, name):
        for node in ast.walk(self._tree()):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        raise AssertionError("no %s in window.py" % name)

    def test_every_return_from_the_srt_route_carries_the_reason(self):
        method = self._method("_export_srt")
        returns = [node for node in ast.walk(method) if isinstance(node, ast.Return)]
        self.assertTrue(returns, "the route returns nothing at all")
        for node in returns:
            self.assertIsInstance(node.value, ast.Tuple,
                                  "a bare return at line %d is the shape that filed a "
                                  "refusal as a finished format" % node.lineno)
            self.assertEqual(2, len(node.value.elts),
                             "the return at line %d does not carry (file, reason)"
                             % node.lineno)

    def test_the_caller_hands_both_to_the_report(self):
        with open(os.path.join(ROOT, "subflow_qt", "window.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn('self._note_export("srt", *self._export_srt(entry))', source,
                      "the caller no longer hands the route's reason to the report")


if __name__ == "__main__":
    unittest.main()
