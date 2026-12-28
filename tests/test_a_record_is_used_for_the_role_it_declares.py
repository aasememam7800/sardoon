# -*- coding: utf-8 -*-
"""الريكورد بيتستخدم للدور اللي بيعلنه، والدور هو اللي بيتحاكم مش الشكل.

#687 اندمج على ريكوردين من عندنا مكتوبين في شكل المراجع، والحجز كان بيطلب
المراجع الخارجي. الدرس ماكانش إن الشكل غلط - الشكل هو اللي بيقول مين كتب
الريكورد - الدرس إن البوابة كانت بتقرا الشكل وتسيب الدور.

الريكورد بقى بيعلن دوره: `author` أو `reviewer`. وريكورد بيعلن `author` ما
يقدرش يكون المراجعة المستقلة حتى لو السطور اللي جواه بالشكل اللي البوابة
بتقبله، لأن اللي بيقوله عن نفسه إنه من ناحية الكاتب.

الاختبارات دي بتقيس الاتجاهين على `independence_problem` و`validate`: الرفض
باسم الدور، والقبول لما الدور يطابق الشكل، والرفض لما الدور مش من الاتنين.
"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)

import verdict_record as vr  # noqa: E402

HEAD = "a" * 40
BASE = "b" * 40
COMMENT = 900001


def _body(role_line, record_extra=None):
    """ريكورد في شكل المراجع بالظبط، والدور هو اللي بيتغيّر."""
    record = {"schema": "subflow.verdict/v1", "pr": 7, "layer": "code",
              "verdict": "approve", "issuer": "aasememam7800",
              "issued_at": "2026-12-28T07:00:00Z", "head_sha": HEAD,
              "base_sha": BASE, "scope": "the role decides what a record is for",
              "evidence": ["a record that declares its role is used for that role"],
              "not_tested": ["nothing else"]}
    record.update(record_extra or {})
    import json
    return ("%s\n\n- Aasem Emam, written by his assistant\n\n"
            "<!-- subflow-verdict v1\n%s\n-->\n"
            % (role_line, json.dumps(record, indent=1)))


REVIEWER_FORM = ("Role: permanent external reviewer A, the independent review\n"
                 "Agent: agent-01MABER3DDGB4N3K5CGJ7D074F")


def _ctx(body):
    return {"pr": 7, "head_sha": HEAD, "base_tip": BASE, "issuers": {"aasememam7800"},
            "author": "aasememam7800", "comment_at": None,
            "comments_by_id": {COMMENT: {"body": body}}, "comment_ids": {COMMENT},
            "comment_id": COMMENT}


def _record(extra=None):
    record = {"schema": "subflow.verdict/v1", "pr": 7, "layer": "code",
              "verdict": "approve", "issuer": "aasememam7800",
              "issued_at": "2026-12-28T07:00:00Z", "head_sha": HEAD,
              "base_sha": BASE, "scope": "the role decides what a record is for",
              "evidence": ["a record that declares its role is used for that role"],
              "not_tested": ["nothing else"]}
    record.update(extra or {})
    return vr.validate(record)


def test_a_record_declaring_author_side_is_not_the_independent_review():
    """الشكل بتاع المراجع موجود، والدور بيقول كاتب - فما يعدّيش."""
    body = _body(REVIEWER_FORM, {"role": "author"})
    # الشكل لوحده كان بيعدّي: الحارس على الريكورد بلا دور بيقبل السطور دي.
    without_role = _body(REVIEWER_FORM)
    assert vr.independence_problem(_record(), _ctx(without_role)) is None
    problem = vr.independence_problem(_record({"role": "author"}), _ctx(body))
    assert problem and "author side" in problem, problem


def test_a_record_declaring_reviewer_passes_when_it_carries_the_form():
    body = _body(REVIEWER_FORM, {"role": "reviewer"})
    assert vr.independence_problem(_record({"role": "reviewer"}), _ctx(body)) is None


def test_a_reviewer_declaration_without_the_form_is_still_refused():
    body = _body("Aasem Emam, the independent review", {"role": "reviewer"})
    problem = vr.independence_problem(_record({"role": "reviewer"}), _ctx(body))
    assert problem and "no independent record" in problem, problem


def test_a_role_that_is_neither_is_refused_at_validation():
    for bad in ("owner", "Author ", "review"):
        try:
            _record({"role": bad})
        except vr.VerdictError as error:
            assert "role must be one of" in str(error), error
        else:
            raise AssertionError("role %r was accepted" % (bad,))


def test_a_record_with_no_role_keeps_the_old_reading():
    """الريكوردات المنشورة قبل الحقل لسه بتتقري زي ما كانت."""
    body = _body(REVIEWER_FORM)
    assert vr.independence_problem(_record(), _ctx(body)) is None


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=1)
