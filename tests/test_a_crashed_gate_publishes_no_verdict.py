# -*- coding: utf-8 -*-
"""بوابة ما قررتش لازم تسد الدمج، والاختبار بيسأل عن الحالة مش عن الاسم.

ده الملف اللي كان بيحرس الحالة دي وطلع غلط. نسخته الأولى كانت بتتأكد من نص
الـYAML: إن الشرط فيه كذا، وإن `always()` مش موجود، وإن اسم الوقعة مش من
الأسماء المطلوبة. كله كان صح على الورق، والحالة اللي بيحميها كانت مفتوحة:

الجوب اللي شرطه false بيتسجل `skipped`، و`skipped` بيعدّي الفحص المطلوب زي
`success` بالظبط. فالطبقتين اللي بطلوا يشتغلوا عند الوقعة ما بقوش «غايبين»
- بقوا `skipped`، والدمج مشي. على `main` في 27 ديسمبر 2026 الصفين الجداد
كانوا `skipped`، وGitHub عدّاهم.

فالاختبار هنا بيشغّل نص الخطوة نفسه بـ`gh` مزيّف، وبيسأل عن الحالة الناتجة:
- مفيش قرار واقف على الـhead → الطبقة بتفشل، والدمج بيتقفل.
- قرار حقيقي واقف → الطبقة بتعمل زيه، وما بتزحزحهوش.
- رفض واقف → الطبقة بتفشل، والرفض بيفضل هو السبب.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = (
    os.path.join(HERE, ".github", "workflows", "verdict-gate.yml"),
    os.path.join(HERE, ".github", "workflows", "verdict-gate-rehearsal.yml"),
)
REQUIRED_NAMES = ("verdict/code", "verdict/readiness")
HEAD = "a" * 40


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def job_block(text, name):
    match = re.search(r"^  %s:\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)" % re.escape(name),
                      text, re.MULTILINE | re.DOTALL)
    assert match, "no job %r in this workflow" % name
    return match.group(1)


def step_script(block):
    """The bash of a job's single step, from `run: |` to the end of the block."""
    match = re.search(r"^        run: \|\n((?:          .*\n|\n)+)", block, re.MULTILINE)
    assert match, "this step has no run: | block"
    return "\n".join(line[10:] for line in match.group(1).splitlines())


def condition_of(block):
    match = re.search(r"^    if: (.+)$", block, re.MULTILINE)
    assert match, "this job has no if: line"
    return match.group(1).strip()


def usable_shell():
    """(a bash that really runs, or "", and what each candidate answered).

    `bash` on PATH is not evidence of a bash. The Windows runner has the WSL
    launcher in System32 first, which answers "Windows Subsystem for Linux has
    no installed distributions" and returns 1: it is on PATH and it can run
    nothing. So each candidate is asked to run a command whose output is known,
    and the answer, not the path, decides. Git Bash ships with the Windows image
    and is tried second, which is what lets these three tests run there instead
    of being skipped. The candidates and the probe are the same ones
    tests/test_publish_steps.py uses, for the same reason.
    """
    candidates = []
    found = shutil.which("bash")
    if found:
        candidates.append(found)
    if os.name == "nt":
        candidates += [r"C:\Program Files\Git\bin\bash.exe",
                       r"C:\Program Files (x86)\Git\bin\bash.exe"]
    tried = []
    for path in candidates:
        if not path or not os.path.exists(path):
            tried.append("%s: not present" % (path,))
            continue
        try:
            probe = subprocess.run([path, "-c", "echo ok"], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, timeout=60)
        except OSError as error:
            tried.append("%s: %s" % (path, error))
            continue
        if probe.returncode == 0 and probe.stdout.strip() == b"ok":
            return path, tried
        tried.append("%s: exit %d, said %r"
                     % (path, probe.returncode, probe.stdout[:120]))
    return "", tried


SHELL, SHELL_TRIED = usable_shell()


def run_script(script, standing, result=""):
    """Run a reporting step with a fake gh that answers with `standing`."""
    folder = tempfile.mkdtemp(prefix="gate-crash-")
    runs = {"conclusion": standing}
    # الـworkflow بيقرا `--jq` فبيرجّع كلمة واحدة: الحالة الواقفة على الـhead.
    # المزيّف بيرجّع نفس الكلمة، مش الـJSON الخام، عشان الاختبار يقيس المسار
    # اللي بيتنفذ فعلًا.
    gh = os.path.join(folder, "gh")
    with io.open(gh, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("#!/bin/sh\necho '%s'\n" % standing)
    os.chmod(gh, 0o755)
    env = dict(os.environ)
    env.update({
        "PATH": folder + os.pathsep + env["PATH"],
        "GITHUB_REPOSITORY": "owner/repo",
        "HEAD": HEAD,
        "RESULT": result,
        "REASON": "",
        "VERDICT_RESULT": "failure" if result == "" else "success",
        "EVENT": "pull_request_target",
        "GITHUB_EVENT_NAME": "pull_request_target",
    })
    script_path = os.path.join(folder, "step.sh")
    with io.open(script_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script)
    done = subprocess.run([SHELL, script_path], env=env, capture_output=True, text=True)
    return done


class ACrashedGateBlocksTheMerge(unittest.TestCase):
    def _needs_a_shell(self):
        if not SHELL:
            self.skipTest("no bash on this machine can run a script, so the state a crash "
                          "leaves cannot be produced here; each candidate was asked to run "
                          "`echo ok` and this is what each answered: "
                          + "; ".join(SHELL_TRIED))

    def test_the_reporting_layers_run_whatever_the_gate_did(self):
        for path in WORKFLOWS:
            text = read(path)
            for job in ("verdict-code", "verdict-readiness"):
                condition = condition_of(job_block(text, job))
                self.assertIn("always()", condition,
                              "%s in %s does not run on a crash: %s"
                              % (job, os.path.basename(path), condition))
                self.assertNotIn(
                    "needs.verdict.result == 'success'", condition,
                    "%s in %s only runs when the gate succeeded, so a crash "
                    "publishes skipped, and skipped satisfies the required "
                    "context: %s" % (job, os.path.basename(path), condition))

    def test_a_gate_that_did_not_decide_fails_the_layer_and_blocks(self):
        self._needs_a_shell()
        for path in WORKFLOWS:
            for job in ("verdict-code", "verdict-readiness"):
                script = step_script(job_block(read(path), job))
                done = run_script(script, standing="none")
                output = done.stdout + done.stderr
                self.assertNotEqual(
                    0, done.returncode,
                    "%s in %s published a pass when the gate did not decide:\n%s"
                    % (job, os.path.basename(path), output))
                self.assertIn("did not decide", output)
                self.assertIn("not this pull request being refused", output)

    def test_a_real_decision_is_mirrored_and_not_displaced(self):
        self._needs_a_shell()
        for path in WORKFLOWS:
            for job in ("verdict-code", "verdict-readiness"):
                script = step_script(job_block(read(path), job))
                done = run_script(script, standing="success")
                output = done.stdout + done.stderr
                self.assertEqual(
                    0, done.returncode,
                    "%s in %s failed although a real decision stands on the "
                    "head:\n%s" % (job, os.path.basename(path), output))
                self.assertIn("already stands on this head", output)

    def test_a_refusal_standing_on_the_head_is_not_replaced(self):
        self._needs_a_shell()
        for path in WORKFLOWS:
            for job in ("verdict-code", "verdict-readiness"):
                script = step_script(job_block(read(path), job))
                done = run_script(script, standing="failure")
                output = done.stdout + done.stderr
                self.assertNotEqual(0, done.returncode, output)
                # كل صف ليه جملته: صف الكود بيقول إن رفض واقف على الـhead،
                # والمرآة بتقول إن رفض صف الكود هو اللي واقف. كلمتين موجودين
                # في المخرَج من أي مكان مش دليل - الحالة دي بتقيس الجملة
                # بتاعة الصف اللي بتشتغل عليه، واحدة واحدة.
                says = {"verdict-code": "A refusal already stands on this head",
                        "verdict-readiness": "verdict/code already refused this head"}
                self.assertIn(says[job], output,
                              "the %s row no longer says a standing refusal is "
                              "left in place" % job)

    def test_the_crash_row_stays_and_is_not_a_required_name(self):
        for path in WORKFLOWS:
            block = job_block(read(path), "verdict-crashed")
            match = re.search(r"^    name: (.+)$", block, re.MULTILINE)
            self.assertTrue(match, "the crash job has no name")
            self.assertNotIn(match.group(1).strip(), REQUIRED_NAMES)

    def test_the_tree_does_not_state_the_rule_that_failed(self):
        """التعليق اللي قال «غياب الفحص المطلوب بيمنع الدمج» لازم يختفي."""
        for path in WORKFLOWS:
            text = read(path)
            self.assertNotIn("غياب\n  # الفحص المطلوب بيمنع الدمج", text,
                             "%s still states that an absent required check "
                             "blocks a merge, which is false: a job whose "
                             "condition is false is recorded skipped, and "
                             "skipped satisfies the required context"
                             % os.path.basename(path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
