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


def posix_shell():
    """The shell the reporting steps run in, if this runner has a working one.

    The steps are bash and the gate runs them on ubuntu-latest. A Windows
    runner also has a `bash` on PATH - the WSL launcher - and with no
    distribution installed it prints "Windows Subsystem for Linux has no
    installed distributions" and exits 1. So "bash is on PATH" is not the
    question and the answer to it is the wrong one: the question is whether
    bash runs. Where it does not, the state assertions below cannot be made on
    that runner, and the test says so instead of failing on the runner's shell.
    """
    for shell in ("bash", "sh"):
        try:
            done = subprocess.run([shell, "-c", "echo ok"],
                                  capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        if done.returncode == 0 and "ok" in done.stdout:
            return shell
    return None


SHELL = posix_shell()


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
        if SHELL is None:
            self.skipTest("no working POSIX shell on this runner: the reporting steps are "
                          "bash and this runner's bash does not run, so the state a crash "
                          "leaves cannot be produced here")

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
                self.assertIn("refusal already stands", output)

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
