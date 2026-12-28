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
  --run     لكل مدخل: يتشغّل التست الأول (لازم يعدّي)، يتغيّر الملف، يتشغّل تاني،
            لازم يفشل في التأكيد اللي المدخل سمّاه، والملف يرجع زي ما كان في الحالتين.
            كل تست بيتشغّل في طفل محدود بـTEST_TIMEOUT_SECONDS: تست بيعلّق بيتقتل
            ويتصنّف `timeout` - مش إثبات، ومش job واقف.
            سطر واحد لكل قاعدة، والنتيجة `ok` أو `NOT A RULE` بالسبب.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", "rule_coverage.json")

# كل تست بيتشغّل في طفل، والطفل بيتقتل عند الحد ده. تست بيعلّق من غير حد بيوقف
# الـjob كله، والـfinally اللي بيرجّع الملف ما بيوصلش لسطر - فالحد هو اللي بيخلي
# التصنيف والاسترجاع يحصلوا في كل الحالات.
TEST_TIMEOUT_SECONDS = 180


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
            replace = mutation.get("replace") or ""
            if find and find == replace:
                found.append("%s: the mutation's find and replace are the same "
                             "text, so it changes nothing" % name)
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
    """لكل مدخل: التست لازم يعدّي الأول، وبعد التغيير لازم **يفشل** - مش يقع.

    الأحمر اللي مش دليل: تغيير بيكسر الـsyntax، فالملف ما بيتحمّلش والتست بيموت
    وهو بيستورد، والـrunner كان بيعدّ ده إثبات. وكمان تست كان أحمر أصلًا قبل
    التغيير كان هيعدّي بنفس الطريقة. فالاتنين بقوا شرط: خط أساس أخضر قبل
    التغيير، وبعده فشل في التأكيد اللي اتسمّى - مش error ولا collection error
    ولا timeout. والتست اللي بيعلّق بيتقتل عند TEST_TIMEOUT_SECONDS ويرجع
    `timeout`، فالـfinally بيرجّع الملف حتى لو الطفل ما خلّصش.
    """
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
        baseline = runner(entry["test"], root)
        if baseline[0] != "pass":
            stream.write("%-40s NOT A RULE: %s is already %s before the rule is "
                         "touched, so a red after it would prove nothing\n"
                         % (name, entry["test"], baseline[0]))
            red += 1
            continue
        try:
            with io.open(path, "w", encoding="utf-8") as handle:
                handle.write(broken)
            outcome = runner(entry["test"], root)
        finally:
            with io.open(path, "w", encoding="utf-8") as handle:
                handle.write(original)
        if outcome[0] != "fail":
            stream.write("%-40s NOT A RULE: the rule was removed and %s did not "
                         "fail on its assertion (%s)\n"
                         % (name, entry["test"], outcome[0]))
            red += 1
        elif not _names_the_case(entry["test"], outcome[1]):
            stream.write("%-40s NOT A RULE: %s failed, but not at the case this "
                         "entry names\n" % (name, entry["test"]))
            red += 1
        else:
            stream.write("%-40s ok: %s reddened\n" % (name, entry["test"]))
    return red


def _names_the_case(test, output):
    """هل الفشل اللي في المخرجات هو الحالة اللي المدخل سمّاها؟"""
    case = (test.partition("::")[2] or "").split(".")[-1]
    return bool(case) and ("FAIL: %s " % case) in output


def _as_text(stream):
    if not stream:
        return ""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", "replace")
    return stream


def _run_test(test, root, timeout=TEST_TIMEOUT_SECONDS):
    """("pass" | "fail" | "error" | "timeout", المخرجات): إيه اللي حصل بالظبط.

    الطفل بيتقتل عند `timeout`. الـTimeoutExpired بيتقري هنا ويرجع `timeout`،
    مش يطلع بره الدالة: لو طلع، الـfinally في `run` هيرجّع الملف بس الـrun كله
    هيقع، والمدخل اللي بعده ما بيتشغّلش.
    """
    module, _, case = test.partition("::")
    name = module.replace("/", ".").replace(".py", "")
    if case:
        name = "%s.%s" % (name, case)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [os.path.join(root, "tests"), os.path.join(root, "tools"), root,
         env.get("PYTHONPATH", "")]).strip(os.pathsep)
    try:
        result = subprocess.run([sys.executable, "-m", "unittest", name],
                                cwd=root, env=env, capture_output=True, text=True,
                                timeout=timeout)
    except subprocess.TimeoutExpired as expired:
        # الطفل اتقتل عند الحد: معلّق مش دليل على القاعدة.
        return "timeout", _as_text(expired.stdout) + _as_text(expired.stderr)
    output = (result.stdout or "") + (result.stderr or "")
    if result.returncode == 0:
        return "pass", output
    # فشل التأكيد دليل؛ error (import، collection، timeout) مش دليل على القاعدة.
    if re.search(r"^FAIL: ", output, re.MULTILINE):
        return "fail", output
    return "error", output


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
