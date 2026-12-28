# -*- coding: utf-8 -*-
"""حراسة المقارنة: الفحص اللي على الـhead لازم يقول نفس اللي القرار بيقوله.

في 2026-12-26 دمج حصل على head فيه رفض، والفحص اللي كان عليه أخضر. مافيش حاجة
في المستودع كانت بتقارن الاتنين: الناس هي اللي لاحظت. الملف ده بيحرس المقارنة
نفسها - الحالة اللي فيها اتفاق، والحالة اللي فيها خلاف، والحالة اللي فيها
context مش موجود، واللي مافيش فيها مقارنة أصلًا.
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import replay_verdict_gate as rg  # noqa: E402


def decision(code, readiness, code_reason="code reason"):
    return {
        "passed": bool(code and readiness),
        "layers": {
            "code": {"passed": code, "reason": code_reason},
            "readiness": {"passed": readiness, "reason": "readiness reason"},
        },
    }


class TheComparison(unittest.TestCase):
    def test_agreement_is_silence(self):
        self.assertEqual([], rg.disagreements(
            decision(True, True),
            {"verdict/code": "success", "verdict/readiness": "success"}))

    def test_a_green_check_over_a_blocked_code_decision_is_named(self):
        """#532 بالظبط: القرار محجوب والفحص أخضر.

        اللي اتغيّر هو أنهي طبقة الحجب بتتحسب. فحص أخضر فوق حكم كود محجوب
        لسه بيتقال بالاسم - وده اللي الحالة دي بتحميه. الحجب على الـreadiness
        لوحده ما بقاش خلاف، لأن القرار ما بقاش بيتقرر عليها.
        """
        found = rg.disagreements(
            decision(False, True),
            {"verdict/code": "success", "verdict/readiness": "success"})
        self.assertEqual(1, len(found))
        self.assertIn("published success", found[0])
        self.assertIn("verdict/code", found[0])
        self.assertIn("reject", rg.disagreements(
            decision(False, True, code_reason="reject from aasememam7800"),
            {"verdict/code": "success", "verdict/readiness": "success"})[0])
        # والاتجاه التاني: حجب على الطبقة اللي ما بتحكمش مش خلاف على القرار.
        self.assertEqual([], rg.disagreements(
            decision(True, False),
            {"verdict/code": "success", "verdict/readiness": "failure"}),
            "a readiness-only block was reported as a disagreement the merge does not have")

    def test_a_red_check_over_a_passing_decision_is_named(self):
        found = rg.disagreements(
            decision(True, True),
            {"verdict/code": "failure", "verdict/readiness": "success"})
        self.assertEqual(1, len(found))
        self.assertIn("published failure", found[0])

    def test_a_readiness_mirror_is_not_a_disagreement(self):
        """المرآة مش خلاف، والحجب على الطبقة اللي بتحكم لسه بيتقال.

        الحالتين في مكان واحد عشان الحالة دي تفشل لو حد رجّع الطبقتين
        للمقارنة: رفض على الـreadiness مع صف كود ناجح = مفيش خلاف، وحكم كود
        محجوب تحت صف منشور ناجح = خلاف بيتقال بالاسم.
        """
        # المنشور على المرآة «success» والقرار على طبقته «رفض»: مقارنة
        # الطبقتين هتقول خلاف، والمقارنة الصح ما بتقولش - القرار ما اتحسبش
        # على المرآة.
        self.assertEqual([], rg.disagreements(
            decision(True, False),
            {"verdict/code": "success", "verdict/readiness": "success"}),
            "a readiness reject was counted as a disagreement with the merge")
        named = rg.disagreements(
            decision(False, True),
            {"verdict/code": "success", "verdict/readiness": "success"})
        self.assertEqual(1, len(named))
        self.assertIn("verdict/code", named[0])

    def test_a_missing_context_is_not_agreement(self):
        """الفحص الغايب مش موافقة - على الطبقة اللي بتحكم.

        الحالة دي كانت بتقيس إن الـreadiness الغايبة مش موافقة. القرار ما بقاش
        بيتقرر عليها، فالسؤال بقى على الكود: صف كود غايب ورا قرار ناجح لسه
        بيتقال بالاسم.
        """
        found = rg.disagreements(
            decision(True, True), {"verdict/readiness": "success"})
        self.assertEqual(1, len(found))
        self.assertIn("no run of this context", found[0])
        self.assertIn("verdict/code", found[0])

    def test_a_skipped_context_does_not_satisfy_a_blocked_decision(self):
        found = rg.disagreements(
            decision(False, True),
            {"verdict/code": "skipped", "verdict/readiness": "success"})
        self.assertEqual(1, len(found))


class TheLastRunIsTheOneThatCounts(unittest.TestCase):
    class Api(object):
        repo = "aasememam7800/sardoon"

        def __init__(self, runs):
            self.runs = runs

        def get(self, path):
            return {"check_runs": self.runs}

    def test_the_last_run_of_the_context_wins(self):
        api = self.Api([{"name": "verdict/code", "conclusion": "failure"},
                        {"name": "verdict/code", "conclusion": "success"}])
        self.assertEqual("success",
                         rg.last_conclusion(api, "a" * 40, "verdict/code"))

    def test_a_context_the_head_does_not_carry_is_none(self):
        api = self.Api([{"name": "build", "conclusion": "success"}])
        self.assertIsNone(rg.last_conclusion(api, "a" * 40, "verdict/code"))


class AComparisonThatCannotBeMade(unittest.TestCase):
    def test_no_token_is_not_agreement(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "GH_TOKEN": ""}):
            self.assertEqual(2, rg.main(["--repo", "aasememam7800/sardoon",
                                         "--pr", "532"]))


if __name__ == "__main__":
    unittest.main()
