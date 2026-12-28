# -*- coding: utf-8 -*-
"""القرار بيتقري على القاعدة اللي اتاخد عليها، مش على main اللي هي دلوقتي.

البوابة بتقرر على tip القاعدة في لحظة القرار، وده صح: التركيب اللي الدمج هيعمله
هو ده. بس الدمج نفسه بيحرّك الـtip، فأي فحص بعدي بيقارن القاعدة اللي في الريكورد
بـmain الحالية هيلاقيها اتحركت، وده مش فشل - ده الدمج اللي حصل.

`decision_still_stands` بتجاوب سؤال التدقيق: هل الدمج اللي نزل هو اللي القرار
كان عنه؟ الجواب بيتقري على `base_sha` اللي القرار سجله. الاختبارات دي بتقيس
التلات حالات: قاعدة اتسجلت وهي لسه الـtip، وقاعدة اتحركت بعد القرار، وقرار
مالوش قاعدة أصلًا (وده اللي ما ينفعش يعدّي).
"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)

import verdict_gate  # noqa: E402

OLD_BASE = "b" * 40
TIP = "c" * 40
HEAD = "a" * 40


def _decision(**overrides):
    decision = {"pull_request": 7, "head_sha": HEAD, "base_sha": OLD_BASE,
                "passed": True}
    decision.update(overrides)
    return decision


def test_a_decision_on_the_current_tip_stands():
    ok, why = verdict_gate.decision_still_stands(_decision(base_sha=TIP), TIP)
    assert ok, why
    assert "still the tip" in why, why


def test_a_base_that_moved_after_the_decision_does_not_invalidate_it():
    ok, why = verdict_gate.decision_still_stands(_decision(), TIP)
    assert ok, why
    assert "not a retroactive failure" in why, why
    # والبكسل اللي في الرسالة هو اللي القرار سجله، مش الـtip
    assert OLD_BASE[:7] in why and TIP[:7] in why, why


def test_a_decision_that_records_no_base_proves_nothing():
    ok, why = verdict_gate.decision_still_stands(_decision(base_sha=None), TIP)
    assert not ok, why
    assert "records no base" in why, why


def test_a_decision_that_records_no_head_is_bound_to_nothing():
    ok, why = verdict_gate.decision_still_stands(_decision(head_sha=""), TIP)
    assert not ok, why
    assert "records no head" in why, why


def test_the_answer_does_not_change_when_main_moves_again():
    """السؤال مش بيتغيّر مع كل دمج: نفس القرار، نفس الجواب، tip مختلف."""
    first = verdict_gate.decision_still_stands(_decision(), TIP)
    second = verdict_gate.decision_still_stands(_decision(), "d" * 40)
    assert first[0] is True and second[0] is True
    assert first[1] != second[1], "the message names the tip it was asked about"
    assert OLD_BASE[:7] in second[1]
