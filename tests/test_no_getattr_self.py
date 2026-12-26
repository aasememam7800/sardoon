# -*- coding: utf-8 -*-
"""مفيش `getattr(self, "x", default)` على سمات الكائن نفسه.

الشكل ده حارس **ما بيقدرش يفشل**: لو الاسم غلط أو السمة لسه مااتعرّفتش، بيرجّع
الافتراضي في كل مرة، والكود بيكمّل كأن كل حاجة تمام. حصل مرتين في head واحد:

* `_toggle_play` كان بيحرس بـ`getattr(self, "player", None)` والمشغّل على
  `self.surface` - الزرار بيتعرض متاح والضغطة ما بتعملش حاجة.
* `attach_video` كان بيقرا `self.play_btn` والزرار بتاع الكارت - الـ
  `AttributeError` اتبلع في `except`، فكل ملف بقى يفشل في الفتح.

القاعدة (DECISIONS 36): السمة اللي ممكن تكون اختيارية **بتتعرّف `None` في
الـ`__init__`** وبتتقري مباشرة؛ واللي لازم تكون موجودة بتتقري مباشرة عشان الـ
`AttributeError` يحصل في مكان فيه تست بيشوفه.

الاستثناءات في `tools/getattr_self_allowlist.json` بسبب مكتوب، وبيفشل الاختبار
لو الاستثناء بقى مش مستخدم - فالقايمة ما بتتحوّلش لأرشيف.
"""
import ast
import io
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWLIST = os.path.join(ROOT, "tools", "getattr_self_allowlist.json")
SKIP_DIRS = {".git", "__pycache__", "build", "dist", ".venv", "node_modules",
             "tests", ".mypy_cache", ".pytest_cache"}


def production_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(base, name)


def sites():
    """(مفتاح، سطر) لكل `getattr(self, "اسم", ...)` أو `hasattr(self, "اسم")`.

    `hasattr` هو نفس الشكل مكتوب بطريقة تانية: بيبلع الغلط ويرجّع False، فحارس
    بيمسك `getattr` وبيسيب `hasattr` بيتلف من حواليه بسطر واحد.
    """
    for path in production_files():
        try:
            with io.open(path, encoding="utf-8") as handle:
                text = handle.read()
            tree = ast.parse(text)
        except (OSError, SyntaxError):
            continue
        relative = os.path.relpath(path, ROOT).replace(os.sep, "/")
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not (isinstance(node.func, ast.Name)
                    and node.func.id in ("getattr", "hasattr")):
                continue
            needed = 3 if node.func.id == "getattr" else 2
            if len(node.args) < needed:
                continue
            first, second = node.args[0], node.args[1]
            if not (isinstance(first, ast.Name) and first.id == "self"):
                continue
            if isinstance(second, ast.Constant) and isinstance(second.value, str):
                yield "%s::%s" % (relative, second.value), node.lineno


def allowlist():
    try:
        with io.open(ALLOWLIST, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


class NoGetattrOnOwnAttributes(unittest.TestCase):
    def test_nothing_probes_its_own_attributes_with_a_default(self):
        allowed = allowlist()
        found = {}
        for key, line in sites():
            found.setdefault(key, []).append(line)
        def exempt(key):
            # الاستثناء إما للموقع بعينه (`path::attr`) أو للملف كله (`path`)
            # لما يكون الملف كله لسه برّه نطاق الشغل ده.
            return key in allowed or key.split("::")[0] in allowed

        unexpected = sorted(key for key in found if not exempt(key))
        self.assertEqual(unexpected, [],
                         "getattr(self, \"x\", default) can never fail, so it is not a "
                         "guard. Declare the attribute as None in the initialiser and "
                         "read it directly: %r"
                         % (["%s (line %d)" % (k, found[k][0]) for k in unexpected],))

    def test_every_allowlisted_site_is_still_there_and_says_why(self):
        allowed = allowlist()
        found = {key for key, _line in sites()}
        for key, reason in allowed.items():
            present = (key in found) if "::" in key else any(
                found_key.split("::")[0] == key for found_key in found)
            self.assertTrue(present,
                            "%s is allowlisted but no longer in the tree; drop the "
                            "entry rather than leaving an exemption behind" % key)
            self.assertGreater(len(str(reason).split()), 8,
                               "%s is allowlisted without a real reason" % key)


if __name__ == "__main__":
    unittest.main()
