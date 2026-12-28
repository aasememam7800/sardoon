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


def pending_names(payload):
    """الفحوص اللي لسه ما خلصتش، من غير اللي البوابة نفسها بتكتبها."""
    names = []
    for run in (payload or {}).get("check_runs") or []:
        name = run.get("name") or ""
        if not name or name in GATE_CONTEXTS:
            continue
        if run.get("status") != "completed":
            names.append(name)
    return names


def main(argv=None):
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
    pending = pending_names(payload)
    if pending:
        print("waiting for: %s" % ", ".join(pending))
        return 1
    print("settled: every check on this head has concluded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
