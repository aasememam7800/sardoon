#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""الفحصان اللي وقّفوا رأس النهارده، في أمر واحد قبل الدفع.

    python3 tools/prepush_check.py <base-sha> [repo-root]

الفحص ده عايش في الشجرة مع الكود اللي بيحرسه: النسخة اللي بره الشجرة ما بتتحركش
مع الـhead اللي بيدفع، فبتفضل تقيس قواعد قديمة. `tools/push.sh` بينادي عليه
وبيرفض الدفع لو خرج بغير صفر.

الأربع فحوص:
1. الأساس لازم يكون sha كامل - اسم فرع بيتحرك، والمقارنة اللي بتتحرك معاه ما
   بتقيسش نفس الحاجة في كل مرة؛
2. الأساس لازم يكون موجود في النسخة اللي بندفع منها، ولازم يكون سلف للـHEAD؛
3. كل اسم تست موجود عند الأساس ومش موجود هنا لازم يكون له سطر في
   tools/test_removals.json، من الشجرة كلها بالـAST؛
4. tools/rule_coverage.py --check و tools/shard_plan.py --check.

الأطفال هنا كلهم جيت وأدوات بتتنفذ وتستنى نتيجتها، ومفيش طفل واحد بيولد في
البرنامج اللي بيتسلّم: مجلد `tools/` بتاع المستودع مش هو اللي بيتسلّم - اللي
بيتسلّم فيه مجلد اسمه `tools` جوّاه ffmpeg وffprobe ورخصتهم. الدليل في السجل
ومكتوب مع كل دالة تحت.
"""
import ast
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_tests


def _git(root, *args):
    """أمر جيت واحد، بيتنفذ ويستنى نتيجته. مفيش طفل بيفضل شغال بعده."""
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)


def _names(src):
    """أسماء التستات في ملف، من الشجرة مش من نص البحث.

    الشكلين اللي الـrunner بيجمعهم: دالة `test_*` على مستوى الوحدة، وطريقة
    `test_*` جوه class. كان بيقرا الطرق بس، فكل حالة على مستوى الوحدة - وكثير
    من الملفات كل حالاتها بالشكل ده - كانت غير مرئية للفحص: اسم بيتغيّر في
    واحد منهم ما بيتقالش إنه ضاع، والبوّابة الساكنة في CI بتقوله - يعني الفحص
    المحلي كان بيعدّي شجرة CI هيرفضها. الأعداد ما تتكتبش هنا: رقم في تعليق
    ماحدش بيقراه هيبقى غلط تاني أول ما الشجرة تكبر. والبادئة `test_` مش `test`: `testing_helper` مش اختبار،
    وعدّه واحد كان بيطلب سطر في الجرد لحاجة الـrunner ما بيجمعهاش.
    """
    tree = ast.parse(src)
    out = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name.startswith("test_"):
            out.add(node.name)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                    out.add("%s.%s" % (node.name, item.name))
    return out


def _lost_names(root, base, removals):
    """الأسماء اللي كانت عند الأساس ومش هنا ومالهاش سطر في test_removals.

    ملف ما اتقريش مش «مفيش تست اتشال»: هو فحص ما اشتغلش. لو عدّى بصمت، الاسم
    اللي جواه بيعدّي معاه - نفس عيب الـprobe اللي ما وصلش للكود.
    """
    files = subprocess.run(["git", "-C", root, "ls-tree", "-r", "--name-only", base, "tests/"],
                           capture_output=True, text=True).stdout.split()
    lost = []
    discovery = []
    for name in files:
        # نفس السؤال اللي CI بيسأله: الملف ده من ملفات الاختبار اللي الـrunner
        # بيجمعها؟ الملف اللي برّه المجموعة دي - سكربت زي
        # `tests/asr_no_speech_e2e.py` بيتشغّل من وركفلو مجدول - مش في جرد
        # الـbaseline أصلًا، فاسمه «ضايع» هنا معناه إن الفحص بيحسب مجموعة
        # تانية غير اللي البوّابة بتحسبها. الفحصين لازم يسألوا نفس السؤال،
        # وإلا واحد بيطلب سطر في `test_removals.json` والتاني بيرفضه.
        if not run_tests.is_test_file(name):
            continue
        try:
            before = _names(subprocess.run(
                ["git", "-C", root, "show", "%s:%s" % (base, name)],
                capture_output=True, text=True).stdout)
        except SyntaxError as error:
            discovery.append("%s at the base: %s" % (name, error))
            continue
        try:
            after = _names(open(root + "/" + name, encoding="utf-8").read())
        except Exception as error:
            # الملف اللي ما اتقراش ما بيتعدّش أسماءه ضايعة: المشكلة الحقيقية هي
            # إنه ما اتقراش، ودفنها تحت ٩٩ سطر «ضايع» بيخلي اللي بيقرا يدوّر
            # في الغلط.
            discovery.append("%s in this tree: %s" % (name, error))
            continue
        for case in sorted(before - after):
            key = "%s::%s" % (name, case)
            if key not in removals:
                lost.append(key)
    return lost, discovery


def _rule_coverage(root):
    """فحص التغطية على نفس الشجرة، بأمر واحد."""
    return subprocess.run([sys.executable, root + "/tools/rule_coverage.py", "--check"],
                          capture_output=True, text=True)


def _shard_plan(root):
    """خطة الشرايط على نفس الشجرة: ملف جديد لازم يكون له وزن أو يكون في _unmeasured."""
    return subprocess.run([sys.executable, root + "/tools/shard_plan.py", "--check", "--of", "4"],
                          capture_output=True, text=True, cwd=root)


def main(argv):
    base = argv[1]
    # الأساس لازم يكون sha مثبّت. اسم فرع بيتحرك مع كل دمج، والمقارنة اللي
    # بتتحرك معاه ما بتقيسش نفس الحاجة في كل مرة.
    if not re.fullmatch(r"[0-9a-f]{40}", base):
        raise SystemExit("prepush_check: the base must be a full 40-hex sha, not %r - "
                         "a branch name moves and the comparison would silently change meaning"
                         % (base,))
    root = argv[2] if len(argv) > 2 else "."

    # الأساس اللي المقارنة بتعتمد عليه: لازم يكون موجود في النسخة اللي بندفع
    # منها، ولازم يكون سلف للـHEAD. من غير السؤالين دول الفحص بيمرّ وهو أعمى:
    # أساس مش موجود هنا معناها إن `git ls-tree`/`git show` رجعوا فاضي، فالفحص
    # قال «صفر أسماء ضايعة» وهو ما قراش حاجة - وده اللي حصل في 29 ديسمبر على
    # شجرة الـclone ما كانش فيها الـtip. وأساس مش سلف معناه إن الـhead مبني على
    # شجرة تانية، فالفرق اللي بيتقاس مش فرق التغيير.
    if _git(root, "cat-file", "-e", base + "^{commit}").returncode != 0:
        raise SystemExit("prepush_check: this clone does not have the base %s - the "
                         "comparison would read nothing and report no losses, which is "
                         "not the same as no losses. Fetch the base first." % base)
    if _git(root, "merge-base", "--is-ancestor", base, "HEAD").returncode != 0:
        raise SystemExit("prepush_check: the base %s is not an ancestor of HEAD - the "
                         "head is not built on that tree, so the comparison is not about "
                         "this change. Merge the tip in, or hand over the base the head "
                         "is actually built on." % base)

    removals = json.load(open(root + "/tools/test_removals.json", encoding="utf-8"))
    lost, discovery = _lost_names(root, base, removals)

    print("base: %s" % base)
    print("lost-name check: %d name(s) lost with no entry" % len(lost))
    if discovery:
        print("discovery problems: %d file(s) could not be read, so their names were "
              "not compared" % len(discovery))
        for problem in discovery:
            print("   ", problem)
    for key in lost:
        print("   ", key)

    rule = _rule_coverage(root)
    print("rule coverage (same tree): " + (rule.stdout.strip().splitlines() or ["no output"])[-1])

    shard = _shard_plan(root)
    shard_lines = (shard.stdout.strip().splitlines() or ["no output"])
    print("shard plan (same tree): " + shard_lines[-1])
    if shard.returncode:
        for line in shard_lines:
            if "PROBLEM" in line or "problem" in line:
                print("   ", line.strip())
    return 1 if lost or discovery or rule.returncode or shard.returncode else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
