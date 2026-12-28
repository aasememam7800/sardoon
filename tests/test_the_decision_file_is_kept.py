# -*- coding: utf-8 -*-
"""القرار اللي البوابة بتكتبه لازم يفضل موجود بعد ما الجوب يخلص.

`verdict-gate.yml` بيكتب `verdict-decision.json` وبيقراه في نفس الجوب، وبعدها
الملف بيموت مع الـrunner: رن `52350030548` (قرار #717 على `60d56b47`) عنده
**0 artifacts`، والـworkflow مافيهوش خطوة `upload-artifact` أصلًا. يعني الدليل
الدائم على أي قرار هو السطر المطبوع، والقرار اللي بيتقرا بالآلة بيترمي.

#729 بيطلب رفع الملف كـartifact مع كل رن بيكتبه. الملف ده بيقرا الـworkflow كنص،
زي `test_verdict_gate_workflow.py`، عشان ما يحتاجش YAML parser ولا شبكة.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
WORKFLOW = os.path.join(HERE, ".github", "workflows", "verdict-gate.yml")
DECISION = "verdict-decision.json"


def read():
    with open(WORKFLOW, "r", encoding="utf-8") as handle:
        return handle.read()


def job_block(text, name):
    match = re.search(r"^  %s:\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)" % re.escape(name),
                      text, re.MULTILINE | re.DOTALL)
    assert match, "no job %r" % name
    return match.group(1)


def step_blocks(block):
    parts = re.split(r"(?m)^      - name: ", block)
    return ["- name: " + part for part in parts[1:]]


def upload_step(text):
    for step in step_blocks(job_block(text, "verdict")):
        if "actions/upload-artifact" in step:
            return step
    return None


def test_the_job_that_writes_the_decision_uploads_it():
    text = read()
    assert "--decision %s" % DECISION in text, "the gate no longer writes the file"
    step = upload_step(text)
    assert step is not None, "the verdict job never uploads the decision file"
    assert "path: %s" % DECISION in step, step


def test_the_artifact_name_says_which_head_and_which_run():
    step = upload_step(read())
    assert step is not None, "no upload step"
    name = re.search(r"(?m)^\s+name: (.+)$", step)
    assert name, step
    value = name.group(1)
    assert "steps.base.outputs.head" in value, value
    assert "github.run_id" in value, value


def test_a_run_that_wrote_no_file_does_not_fail_on_the_upload():
    step = upload_step(read())
    assert step is not None, "no upload step"
    assert re.search(r"(?m)^\s+if-no-files-found: ignore$", step), step


def test_a_blocked_decision_is_kept_too():
    step = upload_step(read())
    assert step is not None, "no upload step"
    condition = re.search(r"(?m)^\s+if: (.+)$", step)
    assert condition, step
    assert condition.group(1).strip().startswith("always()"), condition.group(1)
