#!/usr/bin/env python3
"""Both checks that killed a head today, in one command, before the push.

    python3 tools/prepush_check.py <base-sha> [repo-root]

الفحص ده عايش في الشجرة مع الكود اللي بيحرسه: النسخة اللي بره الشجرة ما بتتحركش
مع الـhead اللي بيدفع، فبتفضل تقيس قواعد قديمة. اللي بينادي عليه (`push.sh`)
بيفضّل النسخة اللي في الشجرة ويرجع للنسخة اللي بره بس لو ما لقاهاش - والرجوع
ده يتشال بعد ما يشتغل على كام رأس، مش على رأس واحد.

1. the inventory comparison the static job runs: every test name present at the
   base commit and absent in this tree must have an entry in
   tools/test_removals.json, checked over the whole tree from the AST;
2. tools/rule_coverage.py --check: every rule in the manifest points at a case
   that exists.
"""
import ast, json, re, subprocess, sys

base = sys.argv[1]
# الأساس لازم يكون sha مثبّت. اسم فرع بيتحرك مع كل دمج، والمقارنة اللي بتتحرك
# معاه ما بتقيسش نفس الحاجة في كل مرة.
if not re.fullmatch(r"[0-9a-f]{40}", base):
    raise SystemExit("prepush_check: the base must be a full 40-hex sha, not %r - "
                     "a branch name moves and the comparison would silently change meaning"
                     % (base,))
root = sys.argv[2] if len(sys.argv) > 2 else "."

# 4. الأساس اللي المقارنة بتعتمد عليه: لازم يكون موجود في النسخة اللي بندفع
# منها، ولازم يكون سلف للـHEAD. من غير السؤالين دول الفحص بيمرّ وهو أعمى:
# أساس مش موجود هنا معناها إن `git ls-tree`/`git show` رجعوا فاضي، فالفحص
# قال «صفر أسماء ضايعة» وهو ما قراش حاجة - وده اللي حصل في 29 ديسمبر على
# شجرة الـclone ما كانش فيها الـtip. وأساس مش سلف معناه إن الـhead مبني على
# شجرة تانية، فالفرق اللي بيتقاس مش فرق التغيير.
def _git(*args):
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)

if _git("cat-file", "-e", base + "^{commit}").returncode != 0:
    raise SystemExit("prepush_check: this clone does not have the base %s - the "
                     "comparison would read nothing and report no losses, which is "
                     "not the same as no losses. Fetch the base first." % base)
if _git("merge-base", "--is-ancestor", base, "HEAD").returncode != 0:
    raise SystemExit("prepush_check: the base %s is not an ancestor of HEAD - the "
                     "head is not built on that tree, so the comparison is not about "
                     "this change. Merge the tip in, or hand over the base the head "
                     "is actually built on." % base)

def names(src):
    tree = ast.parse(src)
    out = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("test"):
                    out.add("%s.%s" % (node.name, item.name))
    return out

files = subprocess.run(["git", "-C", root, "ls-tree", "-r", "--name-only", base, "tests/"],
                       capture_output=True, text=True).stdout.split()
removals = json.load(open(root + "/tools/test_removals.json", encoding="utf-8"))
lost = []
# ملف ما اتقريش مش «مفيش تست اتشال»: هو فحص ما اشتغلش. لو عدّى بصمت،
# الاسم اللي جواه بيعدّي معاه - نفس عيب الـprobe اللي ما وصلش للكود.
discovery = []
for f in files:
    if not f.endswith(".py"):
        continue
    try:
        before = names(subprocess.run(["git", "-C", root, "show", "%s:%s" % (base, f)],
                                      capture_output=True, text=True).stdout)
    except SyntaxError as error:
        discovery.append("%s at the base: %s" % (f, error))
        continue
    try:
        after = names(open(root + "/" + f, encoding="utf-8").read())
    except Exception as error:
        # الملف اللي ما اتقراش ما بيتعدّش أسماءه ضايعة: المشكلة الحقيقية هي إنه
        # ما اتقراش، ودفنها تحت ٩٩ سطر «ضايع» بيخلي اللي بيقرا يدوّر في الغلط.
        discovery.append("%s in this tree: %s" % (f, error))
        continue
    for name in sorted(before - after):
        key = "%s::%s" % (f, name)
        if key not in removals:
            lost.append(key)

print("base: %s" % base)
print("lost-name check: %d name(s) lost with no entry" % len(lost))
if discovery:
    print("discovery problems: %d file(s) could not be read, so their names were "
          "not compared" % len(discovery))
    for problem in discovery:
        print("   ", problem)
for key in lost:
    print("   ", key)
rule = subprocess.run([sys.executable, root + "/tools/rule_coverage.py", "--check"],
                      capture_output=True, text=True)
print("rule coverage (same tree): " + (rule.stdout.strip().splitlines() or ["no output"])[-1])
# 3. مخطط الشرايط: الملف الجديد لازم يكون له وزن أو يكون في _unmeasured،
# وإلا الفحص بيفشل في CI بس - وهو الفحص اللي ما كانش هنا وفشل مرتين.
shard = subprocess.run([sys.executable, root + "/tools/shard_plan.py", "--check", "--of", "4"],
                       capture_output=True, text=True, cwd=root)
shard_lines = (shard.stdout.strip().splitlines() or ["no output"])
print("shard plan (same tree): " + shard_lines[-1])
if shard.returncode:
    for line in shard_lines:
        if "PROBLEM" in line or "problem" in line:
            print("   ", line.strip())
sys.exit(1 if lost or discovery or rule.returncode or shard.returncode else 0)
