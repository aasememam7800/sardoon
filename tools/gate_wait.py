#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""هل خلصت فحوص الرأس؟ سؤال بيتجاوب على مدخل حقيقي، مش على نص في workflow.

صف 123: الـreadiness كانت بتقرر قبل ما مجموعة فحوص الرأس تخلص، فتفشل على سياق
لسه ما اشتغلش. الانتظار لازم يوقف لما مفيش فحص شغال - وده بيحتاج استثناء فحوص
البوابة نفسها: `verdict/code` و`verdict/readiness` بيتكتبوا من نفس الـrun، فلو
اتحسبوا في القايمة، القايمة ما تفضاش أبدًا وفرع المهلة يبقى الفرع الوحيد.

المدخل: JSON زي اللي بيرجع من `commits/<sha>/check-runs` على stdin.
المخرج: أسماء الفحوص اللي لسه شغالة (من غير فحوص البوابة)، وسطر حالة.
الكود الخارج: 0 لما مفيش حاجة شغالة، 1 لما فيه.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from verdict_gate import GATE_CONTEXTS  # noqa: E402


def from_this_run(run, run_id):
    """هل الصف ده البوابة نفسها كتبته في الـrun اللي بيسأل؟

    الاسم مش كفاية: نسخة الـrehearsal بتكتب `rehearsal/verdict/code` و
    `rehearsal/verdict/readiness`، و`verdict` باسم الـjob id، فمفيش واحد فيهم في
    GATE_CONTEXTS - يعني الـrehearsal (المكان الوحيد اللي بيتجرّب فيه الانتظار
    قبل ما ينزل) كان بيوصل للمهلة كل مرة. السؤال الصح: الصف ده من الـrun اللي
    بيسأل؟ الـrun id بيبان في `details_url` بتاع كل صف.
    """
    if not run_id:
        return False
    marker = "/actions/runs/%s" % run_id
    return marker in (run.get("details_url") or "") or \
        marker in (run.get("external_id") or "")


def pending_names(payload, run_id=None, gate_contexts=GATE_CONTEXTS):
    """الفحوص اللي لسه ما خلصتش، من غير اللي البوابة نفسها بتكتبها.

    الاستثناء على حاجتين: الاسم المعروف، والصف اللي جه من نفس الـrun اللي بيسأل
    (بأي اسم). التانية هي اللي بتخلّي أي نسخة من البوابة تشتغل من غير ما حد
    يسجّل أسماءها بالإيد.
    """
    names = []
    for run in (payload or {}).get("check_runs") or []:
        name = run.get("name") or ""
        if not name or name in gate_contexts:
            continue
        if from_this_run(run, run_id):
            continue
        if run.get("status") != "completed":
            names.append(name)
    return names


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    run_id = None
    if "--run" in argv:
        run_id = argv[argv.index("--run") + 1]
    text = sys.stdin.read()
    if not text.strip():
        print("unreadable: no check runs were handed in, so nothing can be said "
              "about whether the head has settled")
        return 2
    try:
        payload = json.loads(text)
    except ValueError:
        print("unreadable: the check runs are not JSON")
        return 2
    pending = pending_names(payload, run_id=run_id)
    if pending:
        print("waiting for: %s" % ", ".join(pending))
        return 1
    print("settled: every check on this head has concluded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
