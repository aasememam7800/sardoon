# -*- coding: utf-8 -*-
"""ريكورد الكاتب ما بيزيحش ريكورد المراجع بالوقت.

حصل في 28 ديسمبر على #692: ريكورد من عندنا اتنشر بعد ريكورد المراجع الخارجي بـ107
ثانية، فقاعدة «الأحدث بيفوز» خلّته هو اللي بيحكم الـhead - والـreadiness اللي كان
بيستند على ريكورد المراجع اترفض لأنه بقى مش بيستند على اللي بيحكم.

القاعدة الصح هي اللي بتطابق السؤال: الاستقلال بيجاوبه ريكورد المراجع، فريكورد
مش مراجعة ما يقدرش يتفوّق عليه بالوقت. «الأحدث» بيفضل فاصل بين ريكوردين من نفس
الدور.
"""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)

import verdict_record as vr  # noqa: E402

HEAD = "a" * 40
BASE = "b" * 40
EARLY = datetime.datetime(2026, 12, 28, 8, 15, 30, tzinfo=datetime.timezone.utc)
LATE = datetime.datetime(2026, 12, 28, 8, 17, 17, tzinfo=datetime.timezone.utc)


def _body(role, comment_id):
    record = {"schema": "subflow.verdict/v1", "pr": 692, "layer": "code",
              "verdict": "approve", "issuer": "aasememam7800",
              "issued_at": "2026-12-28T08:15:00Z", "head_sha": HEAD,
              "base_sha": BASE, "scope": "the reviewer record decides the head",
              "evidence": ["a record that is not the review cannot outrank it"],
              "not_tested": ["nothing else"]}
    if role:
        record["role"] = role
    signature = ("Role: permanent external reviewer A, the independent review\n"
                 "Agent: agent-01MABER3DDGB4N3K5CGJ7D074F\n"
                 if role == "reviewer" else
                 "- role: independent-reviewer-B, agent: agent-01M9Y2B9A8KW3XNGTSP1HYCFVC, "
                 "written by his assistant\n")
    return ("Record for head %s\n\n%s\n<!-- subflow-verdict v1\n%s\n-->\n"
            % (HEAD, signature, json.dumps(record, indent=1)))


def _candidate(role, comment_id, at):
    body = _body(role, comment_id)
    record = vr.parse_body(body)[0]
    validated = vr.validate(record)
    return {"record": validated, "comment_id": comment_id,
            "author": "aasememam7800", "comment_at": at,
            "url": "https://example.invalid/%d" % comment_id}


def _ctx(bodies):
    return {"pr": 692, "head_sha": HEAD, "base_tip": BASE,
            "issuers": {"aasememam7800"},
            "comments_by_id": bodies, "comment_ids": set(bodies),
            "lands": lambda head, tip: (True, "nothing moved"),
            "disjoint": None, "merge_parents": {}}


def test_an_author_record_posted_later_does_not_displace_the_reviewer():
    reviewer = _candidate("reviewer", 1001, EARLY)
    author = _candidate("author", 1002, LATE)
    bodies = {1001: {"body": _body("reviewer", 1001)},
              1002: {"body": _body("author", 1002)}}
    result = vr.evaluate([reviewer, author], _ctx(bodies))
    chosen = result["layers"]["code"]["chosen"]
    assert chosen is not None, result["layers"]["code"]["reason"]
    assert chosen["comment_id"] == 1001, chosen


def test_without_a_reviewer_record_the_newest_is_named_and_decides_nothing():
    """ريكوردين كتاب على نفس الـhead: الأحدث بيتقال بالـid، وما بيحكمش.

    قبل 31 ديسمبر كان الأحدث بيحكم الطبقة، و#871 و#872 اتمروا كده: `verdict/code`
    سمّى بلوك الكاتب كإنه حكم الكود، والمراجع نشر بعده بأربعتاشر ثانية. الاسم
    هنا بيقول الحقيقة الجديدة: الأحدث بيتقال - عشان اللي بيقرا يعرف هو اتبصّ على
    إيه - والطبقة بتترفض لأن مفيش ريكورد مراجع.
    """
    older = _candidate("author", 2001, EARLY)
    newer = _candidate("author", 2002, LATE)
    bodies = {2001: {"body": _body("author", 2001)},
              2002: {"body": _body("author", 2002)}}
    result = vr.evaluate([older, newer], _ctx(bodies))
    layer = result["layers"]["code"]
    assert layer["passed"] is False, layer
    assert layer["verdict"] == "no_reviewer_record", layer
    assert "comment 2002" in layer["reason"], layer["reason"]
    assert "comment 2001" not in layer["reason"], layer["reason"]
    assert layer["chosen"] is None, layer


def test_two_reviewer_records_are_ordered_by_time():
    older = _candidate("reviewer", 3001, EARLY)
    newer = _candidate("reviewer", 3002, LATE)
    bodies = {3001: {"body": _body("reviewer", 3001)},
              3002: {"body": _body("reviewer", 3002)}}
    result = vr.evaluate([older, newer], _ctx(bodies))
    assert result["layers"]["code"]["chosen"]["comment_id"] == 3002


def test_a_record_with_no_role_cannot_displace_the_reviewer():
    """الريكوردات القديمة بلا دور ما بتزيحش ريكورد المراجع كمان."""
    reviewer = _candidate("reviewer", 4001, EARLY)
    plain = _candidate(None, 4002, LATE)
    bodies = {4001: {"body": _body("reviewer", 4001)},
              4002: {"body": _body(None, 4002)}}
    result = vr.evaluate([reviewer, plain], _ctx(bodies))
    assert result["layers"]["code"]["chosen"]["comment_id"] == 4001
