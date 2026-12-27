# -*- coding: utf-8 -*-
"""حساب المراجعة المستقل لازم يقدر يوقّع، وحساب مجهول ما يقدرش.

الاتنين في اختبار واحد لأن الخطر الحقيقي هو واحد: توسيع القائمة. الأول بيقول
إن الحساب اللي اتّفق عليه بيقبل، والتاني بيقول إن أي حساب تاني لسه بيترفض -
فلو حد وسّع الشرط بدل ما يضيف اسم، التاني بيمسك.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import verdict_record as vr  # noqa: E402

HEAD = "34c5d8807f5f05012d29bb523316c5e1b99f9f01"
BASE = "7dd8fe87258b8b79c9e80b0875e59d739bb7fac6"
MERGE = "4f8f87a91b60e1d5394dcc12990f9789f89b9a33"


def record(issuer):
    return {
        "schema": vr.SCHEMA,
        "pr": 173,
        "layer": "code",
        "verdict": "approve",
        "issuer": issuer,
        "issued_at": "2026-12-19T21:21:36Z",
        "head_sha": HEAD,
        "base_sha": BASE,
        "tested_merge_sha": MERGE,
        "scope": "the reviewer account can sign a record",
        "evidence": ["the issuer list names it"],
        "not_tested": ["nothing"],
    }


def body(rec, signature):
    return ("**The code layer.**\n\n<!-- subflow-verdict v1\n%s\n-->\n\n%s\n"
            % (vr.json.dumps(rec, ensure_ascii=False), signature))


class ReviewBotIssuerTest(unittest.TestCase):
    def test_a_record_signed_by_the_review_bot_is_accepted(self):
        rec = record("subflow-review-bot")
        problem = vr.check_prose(body(rec, u"— Sardoon Review Bot, written by his assistant"), rec)
        self.assertIsNone(
            problem,
            "the review account cannot sign a record: %s - the trial cannot start until it can"
            % (problem,))

    def test_an_unknown_login_is_still_refused(self):
        rec = record("not-on-the-list")
        problem = vr.check_prose(body(rec, u"— Sardoon Review Bot, written by his assistant"), rec)
        self.assertIsNotNone(
            problem,
            "a login that is not on the list was accepted, so the list was widened rather than "
            "extended by one name")

    def test_the_review_bot_signature_must_name_the_bot(self):
        rec = record("subflow-review-bot")
        problem = vr.check_prose(body(rec, u"— Aasem Emam, written by his assistant"), rec)
        self.assertIsNotNone(
            problem,
            "a record claiming the review account but signed with another name was accepted")

    def test_the_gate_list_names_the_review_bot(self):
        path = os.path.join(HERE, ".github", "verdict-issuers.txt")
        text = open(path, encoding="utf-8").read()
        entries = [line.strip() for line in text.splitlines()
                   if line.strip() and not line.strip().startswith("#")]
        self.assertIn("subflow-review-bot", entries,
                      "the gate reads .github/verdict-issuers.txt from the base branch; a login "
                      "that is not there is refused before binding is evaluated")
        self.assertIn("aasememam7800", entries)


if __name__ == "__main__":
    unittest.main(verbosity=2)
