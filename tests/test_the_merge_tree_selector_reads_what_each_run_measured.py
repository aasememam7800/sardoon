# -*- coding: utf-8 -*-
"""الاختيار في «merge tree is deterministic» بيقارن اللي كل run قاسه، مش بيعدّ.

الحادثة: فرع رجع لكوميت كان شايله قبل كده، فطلع على نفس الرأس run أخضر تاني
لنفس الـworkflow. البوّابة كانت بتعدّ المرشحين وترفض لما يبقوا اتنين، فسقط
هبوط شجرته سليمة (d9987c9e، والـruns 52310945673 و52311071468).

الملف ده بياخد جسم الخطوة من الـworkflow نفسه — زي test_verdict_gate_workflow.py —
وبيشغّله في مستودع git حقيقي مع `gh` مزيّف. مفيش شبكة ولا YAML parser.
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(HERE, ".github", "workflows", "quality-gates.yml")
STEP_NAME = "Rebuild the landing and check what this trigger can vouch for"

def bash_that_works():
    """الـbash اللي الجهاز ده بيشغّل بيه فعلًا.

    على runner ويندوز `bash` على الـPATH هو مشغّل WSL، وبيرجع «no installed
    distributions» قبل ما ينفّذ أي حاجة. الملف ده كان بينادي `bash` على طول،
    فالأربعتاشر حالة كلهم فشلوا هناك في 15:22Z - والشجرة الخضراء على لينكس
    مكانتش بتقول حاجة عن الـrunner اللي بيشغّلهم. الحلّال موجود في
    tests/test_display_name.py، وبيتستورد مش بيتنسخ.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        # الملف بيتحمّل كـtests.<name> على الـrunner، فمجلد tests مش على
        # الـpath، والاستيراد بيفشل هناك وبيشتغل على الجهاز اللي بيضيفه.
        sys.path.insert(0, here)
    from test_display_name import publish_shell
    found = publish_shell()
    if not found:
        raise RuntimeError(
            "no bash on this machine can run a script: PATH bash and Git Bash "
            "were both tried and neither answered. A test that cannot run is "
            "not a test that passed")
    return found


FAKE_GH = r"""# gh مزيّف: بيرد من مجلد fixtures، وبيفشل بصوت عالي على أي نداء مش متوقع.
# مكتوب بايثون مش sh: على ويندوز مفيش sh، وسكربت شل على الـPATH مش بيتنفّذ.
import os
import shutil
import sys

here = os.environ.get("FIXTURES") or os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[1:]


def fail(message):
    sys.stderr.write("fake gh: %s\n" % message)
    raise SystemExit(1)


if argv[:1] == ["api"]:
    target = argv[1]
    if "/commits/" in target and target.endswith("/pulls"):
        sys.stdout.write(open(os.path.join(here, "pulls.json"), encoding="utf-8").read())
    elif "/actions/runs" in target:
        sys.stdout.write(open(os.path.join(here, "runs.json"), encoding="utf-8").read())
    else:
        fail("unexpected api call %s" % target)
    raise SystemExit(0)

if argv[:2] == ["run", "download"]:
    run_id = argv[2]
    rest = argv[3:]
    directory = ""
    while rest:
        if rest[0] == "-D" and len(rest) > 1:
            directory = rest[1]
            rest = rest[2:]
        else:
            rest = rest[1:]
    if not directory:
        fail("download with no -D")
    source = os.path.join(here, "identity-%s.json" % run_id)
    altered = os.path.join(here, "identity-%s-altered.json" % run_id)
    if os.path.exists(altered):
        source = altered
    if not os.path.exists(source):
        fail("no identity for run %s" % run_id)
    os.makedirs(directory, exist_ok=True)
    shutil.copyfile(source, os.path.join(directory, "ci-identity-merge-tree.json"))
    raise SystemExit(0)

fail("unexpected call %s" % " ".join(argv))
"""


def write_fake_gh(directory):
    """gh المزيّف على الـPATH: بايثون، ومعه مُشغّل بالشكل اللي النظام بيدوّره.

    على لينكس اسمه `gh` وسكربت sh صغير بينادي البايثون، وعلى ويندوز `gh.cmd`.
    """
    script = os.path.join(directory, "gh.py")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(FAKE_GH)
    # على الاتنين: `gh` سكربت sh (Git Bash بينفّذه على ويندوز كمان)،
    # و`gh.cmd` للي بيدوّر بـPATHEXT. الأسماء الاتنين بيتكتبوا عشان اللي
    # بيدوّر على gh ما يلاقيش الـgh.exe بتاع الـrunner بدلهم.
    launcher = os.path.join(directory, "gh")
    with open(launcher, "w", encoding="utf-8") as handle:
        handle.write('#!/bin/sh\n'
                     'PY=python3\n'
                     'command -v python3 >/dev/null 2>&1 || PY=python\n'
                     'DIR="$(dirname "$0")"\n'
                     '# Git Bash بيدّي مسار POSIX، وبايثون ويندوز مش بيفهمه.\n'
                     'command -v cygpath >/dev/null 2>&1 && DIR="$(cygpath -w "$DIR")"\n'
                     'exec "$PY" "$DIR/gh.py" "$@"\n')
    os.chmod(launcher, 0o755)
    cmd = os.path.join(directory, "gh.cmd")
    with open(cmd, "w", encoding="utf-8") as handle:
        handle.write('@python "%~dp0gh.py" %*\n')
    return launcher


def read_workflow(path=WORKFLOW):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def job_block(text, name):
    import re
    match = re.search(r"^  %s:\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)" % re.escape(name),
                      text, re.MULTILINE | re.DOTALL)
    assert match, "no job %r in the workflow" % name
    return match.group(1)


def step_script(text, step_name=STEP_NAME, job="merge-tree"):
    """جسم `run: |` بتاع خطوة واحدة، من غير الـindent بتاع YAML."""
    block = job_block(text, job)
    start = block.index("- name: %s" % step_name)
    lines = block[start:].splitlines()
    header = next(index for index, line in enumerate(lines) if line.strip() == "run: |")
    indent = len(lines[header]) - len(lines[header].lstrip())
    body = []
    for line in lines[header + 1:]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        body.append(line[indent + 2:] if line.strip() else "")
    return "\n".join(body)


class TheSelectorReadsWhatEachRunMeasured(unittest.TestCase):
    """الخطوة بتتشاف على مستودع حقيقي: دمج، وشهادة، و`gh` بيرد من ملفات."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="selector-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repo = os.path.join(self.root, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.base = self.commit("base.txt", "base", "the base")
        self.head = self.commit("head.txt", "head", "the head")
        self.git("checkout", "-q", "-b", "landing", self.base)
        self.merge = self.merge_head()
        # tools/ مطلوبة عشان merge_tree_gate.py، ومش جزء من الشجرة المدموجة
        # اللي البوّابة بتقارنها: البوّابة بتقرا HEAD من المستودع. بننسخ مش
        # بنعمل symlink: على ويندوز الإنشاء محتاج صلاحية، والفحص ما ينفعش
        # يفشل عشان كده بدل ما يفشل عشان اللي بيفحصه.
        os.makedirs(os.path.join(self.repo, "tools"))
        shutil.copyfile(os.path.join(HERE, "tools", "merge_tree_gate.py"),
                        os.path.join(self.repo, "tools", "merge_tree_gate.py"))
        self.tree = self.git("rev-parse", "HEAD^{tree}").strip()
        with open(os.path.join(self.repo, "ci-identity-merge-tree.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"commit": self.merge, "tree": self.tree,
                       "parents": [self.base, self.head]}, handle)
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.bin)
        # المدخلات جنب الأمر المزيّف في نفس المجلد: لو الـenv ما وصلش ليه
        # لأي سبب، gh.py بيلاقيها جنبه بدل ما يقول «مفيش شهادة للـrun ده».
        self.fixtures = self.bin
        with open(os.path.join(self.fixtures, "pulls.json"), "w", encoding="utf-8") as handle:
            json.dump([{"number": 708, "state": "closed", "merged_at": "2026-12-28T14:40:02Z",
                        "head": {"sha": self.head}}], handle)
        write_fake_gh(self.bin)
        self.script = os.path.join(self.root, "step.sh")
        with open(self.script, "w", encoding="utf-8") as handle:
            handle.write("set -euo pipefail\n" + step_script(read_workflow()) + "\n")

    def git(self, *args):
        return subprocess.run(("git",) + args, cwd=self.repo, check=True,
                              capture_output=True, text=True).stdout

    def commit(self, name, text, message):
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as handle:
            handle.write(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def merge_head(self):
        self.git("merge", "-q", "--no-ff", "-m", "the landing", self.head)
        return self.git("rev-parse", "HEAD").strip()

    def identity(self, run_id, tree=None, commit=None):
        """شهادة run: نفس اللي ci_identity.py بيكتبه، بالأبوين."""
        record = {"commit": commit or self.merge, "tree": tree or self.tree,
                  "parents": [self.base, self.head]}
        with open(os.path.join(self.fixtures, "identity-%s.json" % run_id), "w",
                  encoding="utf-8") as handle:
            json.dump(record, handle)

    def runs(self, *ids):
        """الـruns المرشحة بالترتيب اللي الـAPI بيرجّعه: الأحدث الأول."""
        records = [{"id": run_id, "name": "Quality gates", "event": "pull_request",
                    "status": "completed", "conclusion": "success",
                    "head_sha": self.head,
                    "created_at": "2026-12-28T14:0%d:00Z" % (len(ids) - index)}
                   for index, run_id in enumerate(ids)]
        with open(os.path.join(self.fixtures, "runs.json"), "w", encoding="utf-8") as handle:
            json.dump({"total_count": len(records), "workflow_runs": records}, handle)

    def run_step(self):
        env = dict(os.environ)
        env.update({"GITHUB_EVENT_NAME": "push", "GITHUB_REPOSITORY": "o/r",
                    "GITHUB_JOB": "merge-tree", "FIXTURES": self.fixtures,
                    # الأمر المزيّف بمسار مطلق: مفيش PATH، ومفيش gh بتاع
                    # الـrunner بيحجب حاجة.
                    "SUBFLOW_GH": os.path.join(self.bin, "gh")})
        return subprocess.run((bash_that_works(), self.script), cwd=self.repo,
                              env=env, capture_output=True, text=True, timeout=180)

    def test_two_green_runs_that_measured_the_same_tree_are_one_tested_identity(self):
        """الرأس اللي عليه runين أخضر شافوا نفس الشجرة: فيه شجرة واحدة متجرّبة.

        ده الهبوط اللي سقط: d9987c9e، والـruns 52310945673 و52311071468،
        والاتنين على 34936e7b بنفس القاعدة. البوّابة كانت بتعدّهم وترفض.

        الكوميتين مختلفين هنا زي الواقع بالظبط: refs/pull/708/merge اتبنى
        تاني لما الفرع رجع للرأس، فبقى 60149e3b بعد ما كان c91368e0،
        والشجرة واحدة. المقارنة على الكوميت كانت هترفض الحالة دي كمان.
        """
        self.identity(52310945673, commit="6" * 40)
        self.identity(52311071468, commit="c" * 40)
        self.runs(52311071468, 52310945673)
        result = self.run_step()
        self.assertEqual(0, result.returncode,
                         "the gate refused two green runs that measured the same tree: %s"
                         % (result.stdout + result.stderr)[-800:])
        self.assertIn("52310945673", result.stdout,
                      "the gate did not say which run it used: %s" % result.stdout[-400:])
        self.assertIn("52311071468", result.stdout,
                      "the gate did not name the run it merged over: %s" % result.stdout[-400:])

    def test_two_green_runs_that_measured_different_trees_are_refused_by_name(self):
        """الشجرتين مختلفتين: مفيش شجرة واحدة نطالب بيها، والرفض بيسمّي الاتنين."""
        self.identity(52310945673)
        self.identity(52311071468, tree="0" * 40)
        self.runs(52311071468, 52310945673)
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode,
                            "the gate accepted two runs that measured different trees: %s"
                            % output[-800:])
        self.assertIn("52310945673", output, "the refusal does not name the first run")
        self.assertIn("52311071468", output, "the refusal does not name the second run")

    def test_a_run_whose_artifact_did_not_arrive_is_refused_by_name(self):
        """run أخضر بلا شهادة: المجهول مش اتفاق، والرفض بيسمّي الـrun.

        الشهادة الغايبة كانت بتتخطّى زي لو إنها طابقت، أو بتتشال من القائمة
        زي لو إن الـrun ما حصلش. الاتنين غلط: اللي مش معروف ما بيتحسبش موافقة.
        """
        self.identity(52310945673)
        self.runs(52311071468, 52310945673)
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode,
                            "a run with no identity was accepted: %s" % output[-800:])
        self.assertIn("52311071468", output,
                      "the refusal does not name the run whose identity is missing")
        self.assertIn("52310945673", output,
                      "the refusal does not name the run that did arrive")

    def test_an_identity_with_no_tree_is_refused_by_name(self):
        """ملف بيتقرا JSON ومفيهوش شجرة: ده مجهول، مش صفر ولا اتفاق."""
        self.identity(52310945673)
        with open(os.path.join(self.fixtures, "identity-52311071468.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"commit": "c" * 40, "parents": [self.base, self.head]}, handle)
        self.runs(52311071468, 52310945673)
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode,
                            "an identity without a tree was accepted: %s" % output[-800:])
        self.assertIn("52311071468", output,
                      "the refusal does not name the run whose identity carries no tree")

    def _refuse_a_malformed_identity(self, payload, note, reason):
        """runين أخضر بنفس الشهادة المش هوية: لازم يرفض، ومش ممكن يطابق.

        الشكل ده هو اللي بيسأل عن الحارس نفسه: الشهادتين متطابقتين، فمقارنة
        الشجرة والأبوين لوحدها هتقول «اتفاق». اللي بيرفض هو إن السجل مش هوية
        أصلًا - ولو الحارس ده اتشال، الحالة دي بتعدّي.
        """
        for run_id in (52310945673, 52311071468):
            path = os.path.join(self.fixtures, "identity-%s.json" % run_id)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(payload if isinstance(payload, str) else json.dumps(payload))
        self.runs(52311071468, 52310945673)
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode,
                            "%s was accepted as agreement: %s" % (note, output[-800:]))
        self.assertIn("52310945673", output,
                      "the refusal does not name the run it read first")
        self.assertIn(reason, output,
                      "the refusal does not say what is wrong with the identity: %s"
                      % output[-600:])

    def test_an_identity_that_is_not_json_is_refused_by_name(self):
        """ملف مش JSON: مفيش قياس، فمفيش اتفاق."""
        self._refuse_a_malformed_identity("{this is not json", "an identity that is not JSON",
                                         "cannot be read as JSON")

    def test_an_identity_with_no_parents_field_is_refused_by_name(self):
        """شجرة من غير أبوين: الشجرة لوحدها مش هوية دمج."""
        self._refuse_a_malformed_identity(
            {"commit": "c" * 40, "tree": self.tree}, "an identity with no parents",
            "carries parents that are not a list of two")

    def test_an_identity_with_one_parent_is_refused_by_name(self):
        """أب واحد: «فيه حاجة» مش «اتنين بترتيبهم»."""
        self._refuse_a_malformed_identity(
            {"commit": "c" * 40, "tree": self.tree, "parents": [self.base]},
            "an identity with one parent", "carries 1 parent(s)")

    def test_an_identity_with_parents_as_a_string_is_refused_by_name(self):
        """الأبوين كنص: «موجود» مش «لستة»."""
        self._refuse_a_malformed_identity(
            {"commit": "c" * 40, "tree": self.tree,
             "parents": "%s,%s" % (self.base, self.head)},
            "an identity whose parents are a string",
            "carries parents that are not a list of two")

    def test_an_identity_whose_tree_is_not_an_id_is_refused_by_name(self):
        """الشجرة رقم أو true: الشكل بيقول معرّف 40 حرف، مش أي حاجة موجودة."""
        self._refuse_a_malformed_identity(
            {"commit": "c" * 40, "tree": 12345, "parents": [self.base, self.head]},
            "an identity whose tree is not an id",
            "carries a tree that is not a forty-character id")

    def test_a_tool_older_than_the_flag_does_not_blame_the_identity(self):
        """أداة قديمة مش شهادة بايظة: الرفض لازم يقول اللي حصل فعلًا.

        الـcheckout اللي فيه أداة أقدم من --identity-summary بيخرج بـ
        «unrecognized arguments»، والرسالة العامة كانت بتقول إن الشهادة مش
        هوية - سبب غلط بيبعت اللي بيقرا يدوّر في المكان الغلط. الشيم هنا
        بيرفض العلم الجديد وينفّذ الباقي بالأداة الحقيقية، فالخطوة بتوصل
        للاختيار بدل ما تقع عند أول نداء.
        """
        self.identity(52310945673)
        self.identity(52311071468)
        self.runs(52311071468, 52310945673)
        real = os.path.join(HERE, "tools", "merge_tree_gate.py")
        shim_dir = os.path.join(self.root, "old_tools")
        os.makedirs(shim_dir, exist_ok=True)
        shim = (
            "import subprocess, sys\n"
            "if '--identity-summary' in sys.argv:\n"
            "    sys.stderr.write('merge_tree_gate.py: error: unrecognized "
            "arguments: --identity-summary\\n')\n"
            "    raise SystemExit(2)\n"
            "raise SystemExit(subprocess.run([sys.executable, %r] + sys.argv[1:]).returncode)\n"
            % real)
        with open(os.path.join(shim_dir, "merge_tree_gate.py"), "w", encoding="utf-8") as handle:
            handle.write(shim)
        # الـcheckout بيحل tools من الشجرة، فبنبدّل الملف نفسه بالشيم
        shutil.copyfile(os.path.join(shim_dir, "merge_tree_gate.py"),
                        os.path.join(self.repo, "tools", "merge_tree_gate.py"))
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode, "an old tool was accepted: %s" % output[-600:])
        self.assertIn("predates", output,
                      "the refusal does not say the tool is older than the flag: %s"
                      % output[-600:])
        self.assertNotIn("carried an identity that is not one", output,
                         "the refusal blames the identity for an old tool: %s"
                         % output[-600:])

    def test_the_same_tree_with_the_parents_in_another_order_is_refused(self):
        """نفس الشجرة وأبوين مقلوبين: الترتيب جزء من اللي اتقاس، فمش اتفاق."""
        self.identity(52310945673)
        self.identity(52311071468)
        with open(os.path.join(self.fixtures, "identity-52311071468.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"commit": "c" * 40, "tree": self.tree,
                       "parents": [self.head, self.base]}, handle)
        self.runs(52311071468, 52310945673)
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode,
                            "parents in another order were accepted as agreement: %s"
                            % output[-800:])
        self.assertIn("52310945673", output, "the refusal does not name the first run")
        self.assertIn("52311071468", output, "the refusal does not name the second run")

    def test_two_pull_requests_claiming_one_landing_are_named(self):
        """هبوط عليه PRين مقفولين: الرفض بيسمّي رقمي الاتنين، مش العدّ بس.

        مفيش run يتسمّى في الحالة دي، فاللي محتاج يروح يشوف هو أرقام الـPRs.
        """
        self.identity(52310945673)
        self.runs(52310945673)
        with open(os.path.join(self.fixtures, "pulls.json"), "w", encoding="utf-8") as handle:
            json.dump([{"number": 708, "state": "closed", "merged_at": "2026-12-28T14:40:02Z",
                        "head": {"sha": self.head}},
                       {"number": 709, "state": "closed", "merged_at": "2026-12-28T14:41:02Z",
                        "head": {"sha": self.head}}], handle)
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode, "two claims on one landing were accepted")
        self.assertIn("#708", output, "the refusal does not name the first pull request")
        self.assertIn("#709", output, "the refusal does not name the second pull request")

    def test_this_run_s_own_identity_that_is_not_json_names_the_file(self):
        """شهادة الـrun نفسه بايظة: الخطوة بتوقف وبتسمّي الملف، مش traceback."""
        self.identity(52310945673)
        self.runs(52310945673)
        with open(os.path.join(self.repo, "ci-identity-merge-tree.json"), "w",
                  encoding="utf-8") as handle:
            handle.write("{not json")
        result = self.run_step()
        output = result.stdout + result.stderr
        self.assertNotEqual(0, result.returncode, "a broken identity was accepted")
        self.assertIn("ci-identity-merge-tree.json", output,
                      "the failure does not name the file it could not read: %s"
                      % output[-500:])
        self.assertIn("cannot be read as JSON", output,
                      "the failure does not say what is wrong with the file: %s"
                      % output[-500:])

    def test_one_green_run_still_uses_that_run(self):
        """الحالة اللي كانت شغالة تفضل شغالة: مرشح واحد، شهادته هي المتجرّبة."""
        self.identity(52311071468)
        self.runs(52311071468)
        result = self.run_step()
        self.assertEqual(0, result.returncode,
                         "a single green run stopped working: %s"
                         % (result.stdout + result.stderr)[-800:])
        self.assertIn("52311071468", result.stdout + result.stderr,
                      "the gate did not name the run it used")


BASH_NAMES = {"bash", "bash.exe", "sh", "sh.exe"}
SPAWNERS = {"run", "Popen", "call", "check_call", "check_output",
            "getoutput", "getstatusoutput"}


def _basename(word):
    return os.path.basename(word.strip().strip("'\"")).lower()


def _binds(tree):
    """الاسم -> (نوع، قيمة) لربط بسيط: نص، أول عنصر في لستة، أو دالة.

    من غير ده، قائمة في متغيّر أو دالة في متغيّر بيمرّوا من غير ما يتشافوا.
    """
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        if not isinstance(node.targets[0], ast.Name):
            continue
        name, value = node.targets[0].id, node.value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            found[name] = ("text", value.value)
        elif isinstance(value, (ast.List, ast.Tuple)) and value.elts:
            first = value.elts[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                found[name] = ("argv", first.value)
        elif isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
            found[name] = ("call", "%s.%s" % (value.value.id, value.attr))
    return found


def _called(node, binds):
    if isinstance(node, ast.Attribute):
        return "%s.%s" % (getattr(node.value, "id", ""), node.attr)
    if isinstance(node, ast.Name):
        bound = binds.get(node.id)
        return bound[1] if bound and bound[0] == "call" else node.id
    return ""


def _argv0(node, binds):
    """أول كلمة في الأمر: نص، أو أول عنصر في لستة، أو متغيّر مربوط بواحد منهم."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
        first = node.elts[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
        if isinstance(first, ast.Name) and first.id in binds:
            bound = binds[first.id]
            return bound[1] if bound[0] in ("text", "argv") else ""
    if isinstance(node, ast.Name) and node.id in binds:
        bound = binds[node.id]
        if bound[0] in ("text", "argv"):
            return bound[1]
    return ""


def bash_calls_in(source):
    """(السطر، السبب) لكل نداء بيشغّل bash أو sh بالاسم في ملف اختبار."""
    tree = ast.parse(source)
    binds = _binds(tree)
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _called(node.func, binds)
        if name.startswith("os.") and name.split(".", 1)[1] in ("system", "popen"):
            word = _argv0(node.args[0], binds) if node.args else ""
            if _basename(word.split()[0] if word.split() else "") in BASH_NAMES:
                problems.append((node.lineno, "os.%s runs %s" % (name.split(".")[1], word)))
            continue
        if name.split(".")[0] != "subprocess" and name not in SPAWNERS:
            continue
        if not node.args:
            continue
        word = _argv0(node.args[0], binds)
        head = word.split()[0] if word.split() else ""
        if _basename(head) in BASH_NAMES:
            problems.append((node.lineno, "%s runs %s" % (name, word)))
    return problems


class TheRunIdSurvivesACarriageReturn(unittest.TestCase):
    """jq على runner بيطلع CRLF: المعرّف بيتقشّر قبل ما يبقى اسم ملف."""

    def test_a_jq_that_emits_crlf_still_finds_the_identity(self):
        from test_the_merge_tree_selector_reads_what_each_run_measured import (
            TheSelectorReadsWhatEachRunMeasured as Cases)
        case = Cases("test_two_green_runs_that_measured_the_same_tree_are_one_tested_identity")
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.identity(52310945673)
        case.identity(52311071468)
        case.runs(52311071468, 52310945673)
        real = shutil.which("jq")
        self.assertTrue(real, "no jq on this machine to wrap")
        # jq بيطلّع CRLF، زي ما بيعمل على runner ويندوز
        wrapper = os.path.join(case.bin, "jq")
        with open(wrapper, "w", encoding="utf-8") as handle:
            handle.write('#!/bin/sh\nexec "%s" "$@" | sed "s/$/\\r/"\n' % real)
        os.chmod(wrapper, 0o755)
        result = case.run_step()
        output = result.stdout + result.stderr
        self.assertEqual(0, result.returncode,
                         "a CRLF run id broke the lookup: %s" % output[-800:])
        self.assertIn("52310945673", output,
                      "the run id did not survive the carriage return")


class TheStepCallsGhUnlessItIsToldOtherwise(unittest.TestCase):
    """الافتراضي في الـworkflow: `gh`. التحقيق بيدّي مسار مطلق، والإنتاج لأ."""

    def test_the_default_is_gh_and_every_call_uses_it(self):
        script = step_script(read_workflow())
        self.assertIn('GH="${SUBFLOW_GH:-gh}"', script,
                      "the step does not default to gh when SUBFLOW_GH is unset")
        self.assertIn('echo "gh executable: $GH"', script,
                      "the step does not log the executable it used")
        self.assertNotIn("$(gh ", script,
                         "a call still names gh directly instead of $GH")
        self.assertNotIn("! gh run download", script,
                         "a download still names gh directly instead of $GH")


class NoTestCallsBashDirectly(unittest.TestCase):
    """حارس على الحلّال: أي نداء لـbash أو sh بالاسم في ملف اختبار بيفشل هنا.

    النداء مش لازم يكون نص في أول لستة: أمر نصي بـshell=True، أو قائمة في
    متغيّر، أو os.system، أو sh بدل bash، أو دالة subprocess في متغيّر -
    كلهم بيشغّلوا bash من غير ما يعدّوا على الحلّال، وكلهم بيقعوا على
    ويندوز. الحارس بيقرا الشجرة، مش بيدوّر على شكل واحد.
    """

    def test_no_test_file_runs_bash_or_sh_by_name(self):
        here = os.path.dirname(os.path.abspath(__file__))
        offenders = []
        for name in sorted(os.listdir(here)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(here, name), encoding="utf-8") as handle:
                source = handle.read()
            try:
                problems = bash_calls_in(source)
            except SyntaxError:
                continue
            for line, reason in problems:
                offenders.append("%s:%d %s" % (name, line, reason))
        self.assertEqual([], offenders,
                         "these test files run bash or sh without the resolver: %s"
                         % (offenders,))

    def test_the_five_shapes_are_each_caught(self):
        """خمس أشكال للنداء غير المباشر: كل واحد لازم يتلقط، مش الشكل اللي كتبناه."""
        shapes = {
            "a text command with shell=True":
                "subprocess.run('bash step.sh', shell=True)\n",
            "a command list held in a variable":
                "cmd = ['bash', 'step.sh']\nsubprocess.run(cmd)\n",
            "os.system":
                "os.system('bash step.sh')\n",
            "a direct sh":
                "subprocess.run(['sh', 'step.sh'])\n",
            "an indirect subprocess call":
                "runner = subprocess.run\nrunner(['bash', 'step.sh'])\n",
        }
        for label, source in shapes.items():
            with self.subTest(shape=label):
                self.assertTrue(bash_calls_in(source),
                                "the guard did not catch %s: %r" % (label, source))


if __name__ == "__main__":
    unittest.main()
