#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""كل قاعدة في البوابة معاها إثبات: تست بيحمّر لما القاعدة تتشال أو تتعكس.

المشكلة اللي الملف ده بيحلها: #669 نزّل نص قاعدة «بلوك من غير مؤلف» وعشر حالات
خضرا مش بتلمسها، والمراجع عكس القاعدة على الرأس المدموج وكل التستات فضلت خضرا.
وجود تست مش إثبات؛ الإثبات هو إن التست يحمّر لما القاعدة تتغيّر.

الشكل: `tools/rule_coverage.json` فيه مدخل لكل قاعدة:
  id       اسم قصير
  file     الملف اللي فيه القاعدة
  branch   الجملة اللي القاعدة بتقررها، بكلمات
  marker   نص لازم يكون موجود في الملف، عشان المدخل ما يبقى قديم في صمت
  mutation {"find": ..., "replace": ...}  التغيير اللي بيلغي القاعدة
  test     `tests/test_x.py::Class.test_name` اللي لازم يحمّر بعد التغيير
  mode     "mutation" أو "manual" (و"manual" لازم معاه reason و test ظاهر)

الأوامر:
  --check   كل مدخل بيطابق الشجرة: الملف والـmarker والتست موجودين، والمعرّفات وحيدة.
  --run     لكل مدخل: يتغيّر الملف، يتشغّل التست، لازم يفشل، والملف يرجع زي ما كان.
            سطر واحد لكل قاعدة، والنتيجة `ok` أو `NOT A RULE` بالسبب.
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", "rule_coverage.json")


def load(path=MANIFEST):
    with io.open(path, encoding="utf-8") as handle:
        return json.load(handle)


def problems(entries, root=ROOT):
    """كل ما يخلي المدخل غير صالح، قبل أي تشغيل."""
    found = []
    seen = set()
    for entry in entries:
        name = entry.get("id") or "<no id>"
        if name in seen:
            found.append("%s: the id is used twice" % name)
        seen.add(name)
        path = os.path.join(root, entry.get("file") or "")
        if not entry.get("file") or not os.path.exists(path):
            found.append("%s: the file %r is not in the tree" % (name, entry.get("file")))
            continue
        text = io.open(path, encoding="utf-8").read()
        marker = entry.get("marker") or ""
        if not marker or marker not in text:
            found.append("%s: the marker %r is not in %s, so this entry is stale"
                         % (name, marker, entry.get("file")))
        mode = entry.get("mode") or "mutation"
        if mode not in ("mutation", "manual"):
            found.append("%s: mode %r is not one of mutation, manual" % (name, mode))
        if mode == "manual":
            if not (entry.get("reason") or "").strip():
                found.append("%s: a manual entry has to say why a mutation cannot "
                             "be applied" % name)
            if not entry.get("test"):
                found.append("%s: a manual entry still needs a test that is visible"
                             % name)
        mutation = entry.get("mutation") or {}
        if mode == "mutation":
            find = mutation.get("find") or ""
            if not find or find not in text:
                found.append("%s: the mutation's find text is not in %s, so the "
                             "mutation would change nothing"
                             % (name, entry.get("file")))
        module, _, case = (entry.get("test") or "").partition("::")
        test_path = os.path.join(root, module)
        if not module or not os.path.exists(test_path):
            found.append("%s: the test file %r is not in the tree" % (name, module))
        elif case:
            body = io.open(test_path, encoding="utf-8").read()
            klass, _, method = case.rpartition(".")
            if not method or ("def %s(" % method) not in body:
                found.append("%s: %s does not define %s" % (name, module, method))
            if klass and ("class %s(" % klass) not in body:
                found.append("%s: %s has no class %s, so the test path names a "
                             "case that is not there" % (name, module, klass))
    return found


def run(entries, root=ROOT, stream=sys.stdout, runner=None):
    """لكل مدخل: غيّر، شغّل التست، لازم يحمّر. ولازم الملف يرجع زي ما كان."""
    runner = runner or _run_test
    red = 0
    for entry in entries:
        name = entry.get("id") or "<no id>"
        if (entry.get("mode") or "mutation") == "manual":
            stream.write("%-40s manual: %s\n" % (name, entry.get("reason", "").strip()))
            continue
        path = os.path.join(root, entry["file"])
        original = io.open(path, encoding="utf-8").read()
        mutation = entry["mutation"]
        broken = original.replace(mutation["find"], mutation["replace"], 1)
        if broken == original:
            stream.write("%-40s NOT A RULE: the mutation changed nothing\n" % name)
            red += 1
            continue
        try:
            with io.open(path, "w", encoding="utf-8") as handle:
                handle.write(broken)
            passed = runner(entry["test"], root)
        finally:
            with io.open(path, "w", encoding="utf-8") as handle:
                handle.write(original)
        if passed:
            stream.write("%-40s NOT A RULE: %s stayed green with the rule removed\n"
                         % (name, entry["test"]))
            red += 1
        else:
            stream.write("%-40s ok: %s reddened\n" % (name, entry["test"]))
    return red


def _run_test(test, root):
    """True لو التست عدّى، False لو حمّر."""
    module, _, case = test.partition("::")
    name = module.replace("/", ".").replace(".py", "")
    if case:
        name = "%s.%s" % (name, case)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [os.path.join(root, "tests"), os.path.join(root, "tools"), root,
         env.get("PYTHONPATH", "")]).strip(os.pathsep)
    result = subprocess.run([sys.executable, "-m", "unittest", name],
                            cwd=root, env=env, capture_output=True, text=True)
    return result.returncode == 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    entries = load()
    if args.check or not args.run:
        found = problems(entries)
        for line in found:
            print(line)
        print("%d rule(s) in the manifest, %d problem(s)" % (len(entries), len(found)))
        if found:
            return 1
    if args.run:
        red = run(entries)
        print("%d rule(s) run, %d not proven" % (len(entries), red))
        if red:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
