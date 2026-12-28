# -*- coding: utf-8 -*-
"""القرار اللي البوابة بتكتبه لازم يفضل موجود بعد ما الجوب يخلص.

`verdict-gate.yml` بيكتب `verdict-decision.json` وبيقراه في نفس الجوب، وبعدها
الملف بيموت مع الـrunner: رن `52350030548` (قرار #717 على `60d56b47`) عنده
**0 artifacts`، والـworkflow مافيهوش خطوة `upload-artifact` أصلًا. يعني الدليل
الدائم على أي قرار هو السطر المطبوع، والقرار اللي بيتقرا بالآلة بيترمي.

#729 بيطلب رفع الملف كـartifact مع كل رن بيكتبه. الملف ده بيقرا الـworkflow كنص،
زي `test_verdict_gate_workflow.py`، عشان ما يحتاجش YAML parser ولا شبكة.

Red before the change: all four shape cases fail on `2e9d0a6`, where the job has
no upload step at all. The last two are red against the first version of this
change, where the name carried the head and the run but not the attempt: two
attempts of one run rendered the same name, which is the collision that would
fail the deciding job on a re-run.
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


def _render(value, head="a" * 40, run_id="52350030548", attempt="1"):
    """الشكل اللي الاسم بيطلع بيه، من غير GitHub: نفس الدلالة، أول قيمة غير فاضية."""
    table = {"steps.base.outputs.head": head,
             "github.event.pull_request.head.sha": head,
             "github.sha": head,
             "github.run_id": run_id,
             "github.run_attempt": attempt}

    def one(expression):
        for part in [p.strip() for p in expression.split("||")]:
            if part in table and table[part]:
                return table[part]
        return ""

    return re.sub(r"\$\{\{(.+?)\}\}", lambda m: one(m.group(1)), value)


def _name_template():
    step = upload_step(read())
    assert step is not None, "no upload step"
    match = re.search(r"(?m)^\s+name: (.+)$", step)
    assert match, step
    return match.group(1).strip()


def test_the_artifact_name_carries_the_attempt():
    """من غير الـattempt، إعادة التشغيل بتحاول ترفع على اسم محجوز.

    أسماء الـartifacts ما بتتغيرش و`overwrite` افتراضه `false`، وإعادة التشغيل
    بتحتفظ بنفس `run_id`، فالمحاولة التانية بتلاقي اسم المحاولة الأولى موجود
    والخطوة بترجّع فشل - على المسار اللي جوب التعليق موجود عشانه.
    """
    template = _name_template()
    assert "github.run_attempt" in template, template


def test_two_attempts_of_one_run_do_not_share_a_name():
    template = _name_template()
    first = _render(template, attempt="1")
    second = _render(template, attempt="2")
    assert first != second, (first, second)
    assert first.endswith("-1") and second.endswith("-2"), (first, second)
    assert "52350030548" in first and "52350030548" in second, (first, second)
