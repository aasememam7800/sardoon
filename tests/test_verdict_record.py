# -*- coding: utf-8 -*-
"""Tests for the verdict record and the binding rules around it.

Every case here is one of the ways a verdict can look right and be wrong: the
record that names another pull request, the record whose head has moved, the
record that claims an issuer who did not post it, the record whose tested merge
does not contain its own head, and the pull request with no record at all.

The point of the module under test is that a missing verdict must fail and a
misdirected verdict must fail, so the tests that matter most are the failures.
"""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import verdict_record as vr  # noqa: E402

HEAD = "34c5d8807f5f05012d29bb523316c5e1b99f9f01"
BASE = "7dd8fe87258b8b79c9e80b0875e59d739bb7fac6"
MERGE = "4f8f87a91b60e1d5394dcc12990f9789f89b9a33"
OTHER = "11684516eb1e28fd5b4bd7db620d66defad88f0e"
NOW = datetime.datetime(2026, 12, 19, 21, 21, 36, tzinfo=datetime.timezone.utc)
# الكوميت اللي الريكورد بيحكم عليه اتعمل قبل ما الريكورد يتكتب، وهو الترتيب
# الطبيعي: الكود الأول وبعده الحكم.
COMMITTED_AT = datetime.datetime(2026, 12, 19, 20, 0, 0, tzinfo=datetime.timezone.utc)


def record(**overrides):
    base = {
        "schema": vr.SCHEMA,
        "pr": 173,
        "layer": "code",
        "verdict": "approve",
        # The role the record declares. Without it a fixture is an author
        # record by the old default, and the suite never built the case the
        # reader exists for: a reviewer record on the head.
        "role": "reviewer",
        "issuer": "aasememam7800",
        "issued_at": "2026-12-19T21:21:36Z",
        "head_sha": HEAD,
        "base_sha": BASE,
        "tested_merge_sha": MERGE,
        "scope": "engine.py, filestate.py",
        "evidence": ["7/7 checks on the head"],
        "not_tested": ["windowed Windows layer"],
        # A record rests on an independent review, declared rather than inferred
        # from the posting account: every record here comes from one shared
        # account by his choice, so the declaration is what carries independence.
        "dual_coverage": {"same_person": False,
                          "rests_on": "independent review comment 7874499946",
                          "reviewer": "reviewer-a",
                          "head_sha": HEAD},
    }
    base.update(overrides)
    # A readiness verdict names the code record it rests on (#536). The default
    # here is the code record most of these tests post first, so a fixture that
    # does not care about the reference still binds.
    if base.get("layer") == "readiness" and "code_comment_id" not in base:
        base["code_comment_id"] = 1
    return base


def body_for(rec):
    return ("**حكم الكود — #173**\n\n<!-- subflow-verdict v1\n%s\n-->\n"
            % vr.json.dumps(rec, ensure_ascii=False))


def candidate(rec, comment_id=1, author="aasememam7800", when=NOW):
    return {"record": vr.validate(rec), "comment_id": comment_id,
            "author": author, "comment_at": when,
            "url": "https://github.com/aasememam7800/sardoon/pull/173#c%d" % comment_id}


def ctx(**overrides):
    base = {
        "pr": 173,
        "head_sha": HEAD,
        "base_tip": BASE,
        "merge_parents": {MERGE: [BASE, HEAD]},
        "author": "aasememam7800",
        "comment_at": NOW,
        # الوقت اللي الكوميت نفسه اتعمل فيه. None يعني الفحص ما اشتغلش، زي
        # أي حالة قديمة كتبت الـctx من غير المفتاح ده.
        "head_committed_at": COMMITTED_AT,
        "issuers": {"aasememam7800"},
    }
    base.update(overrides)
    # A readiness verdict names the code record it rests on (#536). The default
    # here is the code record most of these tests post first, so a fixture that
    # does not care about the reference still binds.
    if base.get("layer") == "readiness" and "code_comment_id" not in base:
        base["code_comment_id"] = 1
    return base


class ParsingTests(unittest.TestCase):
    def test_one_block_is_found(self):
        found = vr.parse_body(body_for(record()))
        self.assertEqual(1, len(found))
        self.assertEqual(173, found[0]["pr"])

    def test_prose_around_the_block_is_ignored(self):
        body = "before\n" + body_for(record()) + "\nafter\n"
        self.assertEqual(1, len(vr.parse_body(body)))

    def test_two_blocks_in_one_comment_are_both_found(self):
        body = body_for(record()) + "\n" + body_for(record(layer="readiness"))
        found = vr.parse_body(body)
        self.assertEqual(2, len(found))
        self.assertEqual(["code", "readiness"], [r["layer"] for r in found])

    def test_a_comment_with_no_block_yields_nothing(self):
        self.assertEqual([], vr.parse_body("**حكم الكود** Approved: " + HEAD))

    def test_an_unclosed_block_is_an_error_not_a_skip(self):
        with self.assertRaises(vr.VerdictError):
            vr.parse_body("<!-- subflow-verdict v1\n{\"pr\": 173}\n")

    def test_a_block_that_is_not_json_is_an_error(self):
        with self.assertRaises(vr.VerdictError):
            vr.parse_body("<!-- subflow-verdict v1\nnot json\n-->")


class SignatureTests(unittest.TestCase):
    """Both signature forms are held to the same standard.

    A reviewer signs with a role and an agent identity instead of the owner's
    name, because a signature that has to spell the owner's name makes every
    reviewer's line look like the owner's. The role-and-agent form is not a
    weaker door: it has to say the record was written by an assistant, exactly
    as the owner-name form does.
    """

    def body(self, line):
        return ("**حكم الكود**\n\n<!-- subflow-verdict v1\n%s\n-->\n\n%s"
                % (vr.json.dumps(record()), line))

    def test_the_role_and_agent_form_passes(self):
        self.assertIsNone(vr.check_prose(
            self.body("\u2014 role: independent-reviewer-B, agent: agent-01ABC, "
                      "written by his assistant"), vr.validate(record())))

    def test_the_role_and_agent_form_must_say_an_assistant_wrote_it(self):
        why = vr.check_prose(
            self.body("\u2014 role: independent-reviewer-B, agent: agent-01ABC"),
            vr.validate(record()))
        self.assertTrue(why, "a signature with no phrase saying an assistant wrote "
                             "the record passed because it used the newer form")
        self.assertIn(vr.SIGNATURE_PHRASE, why)

    def test_the_role_and_agent_form_may_not_name_the_owner(self):
        why = vr.check_prose(
            self.body("\u2014 role: independent-reviewer-B, agent: agent-01ABC, "
                      "Aasem Emam, written by his assistant"), vr.validate(record()))
        self.assertTrue(why)
        self.assertIn("names the issuer", why)


class ShapeTests(unittest.TestCase):
    def test_a_complete_record_validates(self):
        rec = vr.validate(record())
        self.assertEqual("code", rec["layer"])

    def test_a_missing_required_field_is_refused(self):
        bad = record()
        del bad["head_sha"]
        with self.assertRaises(vr.VerdictError):
            vr.validate(bad)

    def test_an_unknown_field_is_refused(self):
        # `head` is what a typo looks like; ignoring it would drop the one
        # binding that keeps a verdict on the commit it was issued for.
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(head=HEAD))

    def test_a_wrong_schema_is_refused(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(schema="subflow.verdict/v2"))

    def test_pr_must_be_a_positive_integer(self):
        for value in (0, -1, "173", True):
            with self.assertRaises(vr.VerdictError):
                vr.validate(record(pr=value))

    def test_layer_must_be_known(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(layer="design"))

    def test_verdict_must_be_known(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(verdict="approved"))

    def test_issuer_must_be_a_login(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(issuer="Mohamed (assistant)"))

    def test_a_time_without_an_offset_is_refused(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(issued_at="2026-12-19T21:21:36"))

    def test_a_short_sha_is_refused(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(head_sha=HEAD[:7]))

    def test_scope_evidence_and_not_tested_are_required(self):
        for field in ("scope", "evidence"):
            bad = record()
            del bad[field]
            with self.assertRaises(vr.VerdictError):
                vr.validate(bad)
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(evidence=[]))
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(not_tested="none"))

    def test_not_tested_may_be_empty_but_must_be_a_list(self):
        self.assertEqual([], vr.validate(record(not_tested=[]))["not_tested"])

    def test_same_person_dual_coverage_must_cite_what_it_rests_on(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(dual_coverage={"same_person": True}))
        ok = vr.validate(record(dual_coverage={
            "same_person": True, "rests_on": "independent review 7874499946"}))
        self.assertTrue(ok["dual_coverage"]["same_person"])

    def test_attestation_must_name_a_message_and_a_time(self):
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(attestation={"channel": "whatsapp"}))
        ok = vr.validate(record(attestation={
            "channel": "whatsapp", "ref": "wamid.XYZ",
            "at": "2026-12-19T21:20:00Z"}))
        self.assertEqual("wamid.XYZ", ok["attestation"]["ref"])


class BindingTests(unittest.TestCase):
    def bind(self, rec, **overrides):
        return vr.bind(vr.validate(rec), ctx(**overrides))

    def test_a_record_that_governs_this_pr_passes(self):
        self.assertTrue(self.bind(record())["ok"])

    def test_a_verdict_cited_on_the_wrong_pr_is_refused(self):
        # The exact failure from the coordination record: a verdict written for
        # one pull request and cited on another.
        verdict = self.bind(record(pr=191))
        self.assertFalse(verdict["ok"])
        self.assertIn("names PR #191", verdict["reason"])

    def test_a_verdict_naming_a_moved_head_is_refused(self):
        verdict = self.bind(record(head_sha=OTHER))
        self.assertFalse(verdict["ok"])
        self.assertIn("pull request head is", verdict["reason"])

    def test_a_record_cannot_claim_an_issuer_who_did_not_post_it(self):
        verdict = self.bind(record(), author="someone-else")
        self.assertFalse(verdict["ok"])
        self.assertIn("claims issuer", verdict["reason"])

    def test_an_issuer_off_the_list_is_refused(self):
        verdict = self.bind(record(issuer="random-user"),
                            author="random-user")
        self.assertFalse(verdict["ok"])
        self.assertIn("not on the verdict issuer list", verdict["reason"])

    def test_a_record_issued_before_its_head_commit_existed_is_refused(self):
        """ريكورد ميقدرش يحكم على كود ما كانش موجود وقت ما اتكتب."""
        verdict = self.bind(record(issued_at="2026-12-19T19:59:30Z"),
                            head_committed_at=COMMITTED_AT)
        self.assertFalse(verdict["ok"])
        self.assertIn("before the head commit", verdict["reason"])
        # الوقتين لازم يكونوا في الرفض: رفض بيسمّي وقت واحد مش ممكن يتأكد منه
        # اللي بيقراه.
        self.assertIn("2026-12-19T19:59:30Z", verdict["reason"])
        self.assertIn(COMMITTED_AT.strftime("%Y-%m-%dT%H:%M:%SZ"), verdict["reason"])

    def test_one_second_before_the_commit_passes_and_two_are_refused(self):
        """التسامح ثانية واحدة، والحافتين هما اللي بيثبّتوا الرقم.

        لو التسامح اتضيّق لصفر، الريكورد اللي على الثانية بالظبط بيترفض؛ ولو
        اتوسّع، اللي على ثانيتين بيعدّي. من غير الحافتين الرقم ثابت في الكود
        ومحدش بيمسكه، وأول حد بيشيله مش هيلاقي حالة بتعض.
        """
        one = (COMMITTED_AT - datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        two = (COMMITTED_AT - datetime.timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertTrue(
            self.bind(record(issued_at=one), head_committed_at=COMMITTED_AT)["ok"],
            "a record one second before its commit was refused: the slack is narrower than "
            "the clock it exists for")
        verdict = self.bind(record(issued_at=two), head_committed_at=COMMITTED_AT)
        self.assertFalse(verdict["ok"], "a record two seconds before its commit passed")
        self.assertIn("before the head commit", verdict["reason"])

    def test_a_commit_time_that_cannot_be_read_does_not_refuse_a_record(self):
        """الغياب مش رفض: الفحص على ريكورد بيقول وقت، مش على إن وقت الكوميت موجود.

        الرفض هنا معناه إن أي تعطّل في قراءة الكوميت بيقفل كل دمج، وده أسوأ من
        فحص ما اشتغلش: اللي بيقفل الدنيا بسبب حاجة مش مقروءة بيعلّم الناس
        إنهم يعدّوا من الفحص. الاختيار مقصود - الفتح عند الغياب - والحالة دي
        هي اللي بتمنع إنه يتقلب في يوم من الأيام من غير ما حد ياخد باله.
        """
        verdict = self.bind(record(), head_committed_at=None)
        self.assertTrue(verdict["ok"], verdict.get("reason"))

    def test_a_record_issued_in_the_same_second_as_its_head_commit_is_not_refused(self):
        """نفس الثانية مش «قبل»: الساعتين ساعة واحدة، والتسامح ثانية واحدة."""
        verdict = self.bind(record(issued_at=COMMITTED_AT.strftime("%Y-%m-%dT%H:%M:%SZ")),
                            head_committed_at=COMMITTED_AT)
        self.assertTrue(verdict["ok"], verdict.get("reason"))

    def test_a_record_stamped_to_the_minute_is_not_refused_for_the_missing_seconds(self):
        """وقت أقل دقة مش وقت سابق: 20:00:00 قصاد كوميت 20:00:30."""
        later = COMMITTED_AT + datetime.timedelta(seconds=30)
        verdict = self.bind(record(issued_at="2026-12-19T20:00:00Z"),
                            head_committed_at=later)
        self.assertTrue(verdict["ok"], verdict.get("reason"))

    def test_a_time_ahead_of_the_comment_is_refused(self):
        verdict = self.bind(record(issued_at="2026-12-19T23:00:00Z"))
        self.assertFalse(verdict["ok"])
        self.assertIn("later than the comment", verdict["reason"])

    def test_an_older_base_is_refused_when_the_merge_is_not_the_tree_read(self):
        """قاعدة قديمة: الحكم بيفضل بس لو الشجرة اللي هتنزل هي اللي اتقريت."""
        verdict = self.bind(record(base_sha=OTHER),
                            lands=lambda head, tip: (False, "the merge tree a is not the head tree b"))
        self.assertFalse(verdict["ok"])
        self.assertIn("does not land as read", verdict["reason"])
        self.assertIn("is not the head tree", verdict["reason"])

    def test_an_older_base_is_accepted_when_the_merge_lands_as_read(self):
        """قاعدة قديمة والرأس بيحتويها ونفس الشجرة: الحكم لسه بيوصف اللي هينزل.

        الـtested merge هنا على القاعدة اللي الحكم بيسّمها (OTHER)، مش على
        الـtip الجديد: الحكم بيوصف تركيبة واحدة، والتركيبة دي اتبنت على قاعدة
        الحكم. الـ`lands` هو اللي بيقول إنها لسه بتنزل زي ما اتقريت.
        """
        verdict = self.bind(record(base_sha=OTHER),
                            merge_parents={MERGE: [OTHER, HEAD]},
                            lands=lambda head, tip: (True, ""))
        self.assertTrue(verdict["ok"], verdict["reason"])

    def test_an_older_base_with_no_merge_tree_evidence_is_refused(self):
        """من غير دليل على الشجرة، القاعدة القديمة مش بتتحول لافتراض."""
        verdict = self.bind(record(base_sha=OTHER))
        self.assertFalse(verdict["ok"])
        self.assertIn("no merge tree was supplied", verdict["reason"])

    def test_a_head_that_does_not_contain_the_tip_is_refused(self):
        verdict = self.bind(record(base_sha=OTHER),
                            lands=lambda head, tip: (False, "the head does not contain the current tip"))
        self.assertFalse(verdict["ok"])
        self.assertIn("does not contain the current tip", verdict["reason"])

    def test_a_record_with_no_base_sha_is_refused(self):
        """base_sha إلزامي: حكم بلا قاعدة مش بيقول على أي تركيبة اتحكم."""
        bare = record()
        del bare["base_sha"]
        with self.assertRaises(vr.VerdictError) as caught:
            vr.validate(bare)
        self.assertIn("base_sha", str(caught.exception))

    def test_a_base_that_is_the_tip_is_accepted(self):
        self.assertTrue(self.bind(record(base_sha=BASE), base_tip=BASE)["ok"])

    def test_a_base_tip_that_cannot_be_read_refuses_instead_of_guessing(self):
        verdict = self.bind(record(), base_tip=None)
        self.assertFalse(verdict["ok"])
        self.assertIn("could not be read", verdict["reason"])

    def test_a_tested_merge_that_does_not_contain_the_head_is_refused(self):
        verdict = self.bind(record(), merge_parents={MERGE: [BASE, OTHER]})
        self.assertFalse(verdict["ok"])
        self.assertIn("does not have the head", verdict["reason"])

    def test_a_tested_merge_that_is_not_a_commit_here_is_refused(self):
        verdict = self.bind(record(), merge_parents={})
        self.assertFalse(verdict["ok"])
        self.assertIn("not a commit in this repository", verdict["reason"])

    # The four cases below are one rule from four sides: the tested merge has
    # to be the merge that lands, which is base then head, in that order. A
    # commit carrying the head as a parent is not enough - the other way round
    # is a tree nobody merges, a different first parent is a different
    # composition, and a single-parent commit is not a merge at all.
    def test_a_tested_merge_that_is_the_head_then_the_base_is_refused(self):
        verdict = self.bind(record(), merge_parents={MERGE: [HEAD, BASE]})
        self.assertFalse(verdict["ok"])
        self.assertIn("the head then the base", verdict["reason"])

    def test_a_tested_merge_on_a_different_base_is_refused(self):
        verdict = self.bind(record(), merge_parents={MERGE: [OTHER, HEAD]})
        self.assertFalse(verdict["ok"])
        self.assertIn("not the base", verdict["reason"])
        self.assertIn(OTHER[:7], verdict["reason"])

    def test_a_tested_commit_that_is_not_a_merge_of_two_is_refused(self):
        # An octopus merge carries the head as a parent and is still not the
        # merge that lands. (A single-parent commit never reaches this rule: it
        # has no head among its parents and is refused one line earlier, as
        # test_a_tested_merge_that_does_not_contain_the_head_is_refused shows.)
        verdict = self.bind(record(), merge_parents={MERGE: [BASE, HEAD, OTHER]})
        self.assertFalse(verdict["ok"])
        self.assertIn("not a merge of the base and the head", verdict["reason"])
        self.assertIn("3 parents", verdict["reason"])

    def test_the_base_then_head_merge_is_accepted(self):
        verdict = self.bind(record(), merge_parents={MERGE: [BASE, HEAD]})
        self.assertTrue(verdict["ok"], verdict["reason"])

    def test_a_lazy_mapping_that_is_empty_until_asked_still_answers(self):
        # The gate fills its parent lookup on demand, so at the moment bind
        # reads it the mapping is still empty. An `or {}` on a falsy empty
        # mapping would throw that lookup away and refuse every record that
        # names a tested merge.
        class Lazy(dict):
            def __init__(self):
                dict.__init__(self)
                self.asked = 0

            def get(self, key, default=None):
                self.asked += 1
                return [BASE, HEAD]

        lazy = Lazy()
        self.assertFalse(bool(lazy))
        self.assertTrue(self.bind(record(), merge_parents=lazy)["ok"])
        self.assertEqual(1, lazy.asked)

    def test_omitting_the_tested_merge_leaves_only_head_and_base_binding(self):
        rec = record()
        del rec["tested_merge_sha"]
        self.assertTrue(self.bind(rec)["ok"])


def when(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=datetime.timezone.utc)


class TheTwoTimesOfARecord(unittest.TestCase):
    """Row 119: الوقت المُعلن ووقت النشر، والفرق بينهم في الاتجاهين.

    The declared time is what the record says about itself and the publication
    time is what the server says. On #673 one record says it was issued at
    01:33:15Z and reached the pull request at 01:33:20Z while the merge happened
    at 01:33:19Z - a real straddle. The other real record, 8135445213, is
    published at 01:23:28Z with 01:23:40Z inside it and both times sit before
    that merge, so it shows a declared time later than its publication and not a
    straddle. Neither time is evidence of order on its own.
    """

    def test_the_decision_names_both_times_not_only_the_declared_one(self):
        rec = record()
        comment = {"id": 11, "body": "x", "author": "aasememam7800",
                   "comment_at": when("2026-12-19T21:21:40Z"), "url": "u"}
        entry = {"record": vr.validate(dict(rec)), "comment_id": 11,
                 "author": "aasememam7800", "comment_at": comment["comment_at"],
                 "url": "u"}
        # The review the record rests on has to exist on the pull request, or the
        # gate refuses the record before it ever reaches the times.
        # A review that stands on its own: a record on this head, signed in the
        # reviewer's form, citing nothing because it is the review.
        review_record = {"schema": "subflow.verdict/v1", "pr": 173,
                         "layer": "code", "verdict": "approve",
                         "issuer": "aasememam7800",
                         "issued_at": "2026-12-19T21:00:00Z", "head_sha": HEAD,
                         "base_sha": BASE, "tested_merge_sha": MERGE,
                         "scope": "the review", "evidence": ["read it"],
                         "not_tested": ["the windowed layer"]}
        review = {"body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe independent "
                          "review of this head.\n\n\u2014 role: "
                          "independent-reviewer-B, agent: agent-01REVIEW, "
                          "written by his assistant" % vr.json.dumps(review_record),
                  "author": "subflow-review-bot"}
        ctx = {"pr": 173, "head_sha": HEAD, "base_tip": BASE,
               "author": "aasememam7800",
               "comment_ids": {11, 7874499946},
               "comments_by_id": {11: {"body": "x", "author": "aasememam7800"},
                                  7874499946: review},
               "lands": lambda h, t: (True, ""),
               "merge_parents": {MERGE: [BASE, HEAD]}, "merged_at": None,
               "issuers": {"aasememam7800"}}
        result = vr.evaluate([entry], ctx)
        reason = result["layers"]["code"]["reason"]
        self.assertIn("declared at", reason)
        self.assertIn("published at", reason)

    def decision(self, merged_at):
        rec = record()
        review_record = {"schema": "subflow.verdict/v1", "pr": 173,
                         "layer": "code", "verdict": "approve",
                         "issuer": "aasememam7800",
                         "issued_at": "2026-12-19T21:00:00Z", "head_sha": HEAD,
                         "base_sha": BASE, "tested_merge_sha": MERGE,
                         "scope": "the review", "evidence": ["read it"],
                         "not_tested": []}
        review = {"body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe review.\n\n"
                          "\u2014 role: independent-reviewer-B, agent: "
                          "agent-01REVIEW, written by his assistant"
                          % vr.json.dumps(review_record),
                  "author": "subflow-review-bot"}
        entry = {"record": vr.validate(dict(rec)), "comment_id": 11,
                 "author": "aasememam7800",
                 "comment_at": when("2026-12-19T21:21:40Z"), "url": "u"}
        ctx = {"pr": 173, "head_sha": HEAD, "base_tip": BASE,
               "author": "aasememam7800", "comment_ids": {11, 7874499946},
               "comments_by_id": {11: {"body": "x", "author": "aasememam7800"},
                                  7874499946: review},
               "lands": lambda h, t: (True, ""),
               "merge_parents": {MERGE: [BASE, HEAD]}, "merged_at": merged_at,
               "issuers": {"aasememam7800"}}
        return vr.evaluate([entry], ctx)

    def test_the_signal_travels_under_its_own_key_and_not_as_unreadable(self):
        """الإشارة مش بلوك مش مقروء: مفتاحها `timing_signals`، و`unreadable` تفضل معناها."""
        result = self.decision(when("2026-12-19T21:21:38Z"))
        self.assertTrue(result.get("timing_signals"),
                        "the straddle signal did not travel under its own key")
        self.assertEqual([], [p for p in (result.get("problems") or [])
                              if "opposite sides of the merge" in p],
                         "the timing signal was folded into the unreadable blocks")

    def test_the_decision_carries_the_signal_when_the_times_straddle_the_merge(self):
        """الريكورد اتدفع 21:21:40 ومكتوب جواه 21:21:36، والدمج بينهم."""
        result = self.decision(when("2026-12-19T21:21:38Z"))
        signals = result.get("timing_signals") or []
        self.assertTrue(signals, "a record whose declared and published times "
                                 "straddle the merge raised nothing")
        self.assertIn("2026-12-19T21:21:36Z", signals[0])
        self.assertIn("2026-12-19T21:21:40Z", signals[0])
        self.assertIn("2026-12-19T21:21:38Z", signals[0])

    def test_no_signal_when_both_times_are_on_one_side_of_the_merge(self):
        result = self.decision(when("2026-12-19T21:21:30Z"))
        self.assertEqual([], result.get("timing_signals") or [])

    def test_a_record_issued_before_the_merge_and_published_after_it_signals(self):
        """Record 8135643557 on #673: 01:33:15Z declared, 01:33:20Z published,
        01:33:19Z merge."""
        signal = vr.timing_signal(when("2026-12-28T01:33:15Z"),
                                  when("2026-12-28T01:33:20Z"),
                                  when("2026-12-28T01:33:19Z"))
        self.assertIsNotNone(signal, "a record that straddles the merge passed "
                                     "without naming both times")
        self.assertIn("2026-12-28T01:33:15Z", signal)
        self.assertIn("2026-12-28T01:33:20Z", signal)
        self.assertIn("2026-12-28T01:33:19Z", signal)

    def test_the_reverse_direction_signals_the_same_way(self):
        """The reverse shape, supplied by hand rather than measured.

        The real record 8135445213 is published at 01:23:28Z with 01:23:40Z
        written inside it, and #673 merged at 01:33:19Z - both of its times sit
        before the merge, so it is not a straddle at all. This case builds the
        reverse straddle (declared after the merge, published before it) because
        the rule has to hold in both directions, and it says that it is a shape,
        not a measurement.
        """
        signal = vr.timing_signal(when("2026-12-28T01:23:40Z"),
                                  when("2026-12-28T01:23:28Z"),
                                  when("2026-12-28T01:23:33Z"))
        self.assertIsNotNone(signal)
        self.assertIn("written after the merge", signal)

    def test_two_times_on_the_same_side_are_not_a_signal(self):
        self.assertIsNone(vr.timing_signal(when("2026-12-28T01:20:00Z"),
                                           when("2026-12-28T01:21:00Z"),
                                           when("2026-12-28T01:30:00Z")))
        self.assertIsNone(vr.timing_signal(when("2026-12-28T01:40:00Z"),
                                           when("2026-12-28T01:41:00Z"),
                                           when("2026-12-28T01:30:00Z")))

    def test_no_merge_time_means_no_signal(self):
        self.assertIsNone(vr.timing_signal(when("2026-12-28T01:33:15Z"),
                                           when("2026-12-28T01:33:20Z"), None))


class IndependenceTests(unittest.TestCase):
    """The record's own declaration is what carries independence.

    Every record here is posted from one shared account by his choice, so the
    posting account cannot answer this question. What can is what the record
    says it rests on, bound to the head it read, by someone who did not write
    the change - and each of the three ways that can fail has its own reason.
    """

    def refusal(self, candidates, context):
        """The release check's question, asked the way the merge gate used to.

        The rules did not change; the place that asks them did. `evaluate` is
        the merge gate and no longer applies independence, so these cases call
        `independence_problem` - the function the release check uses - through
        the same shape they were written against.
        """
        chosen = candidates[0]
        problem = vr.independence_problem(
            chosen["record"], dict(context, comment_id=chosen.get("comment_id")))
        return {"passed": problem is None,
                "layers": {"code": {"reason": problem or ""}}}

    def code_and_readiness(self, dual):
        return [candidate(record(dual_coverage=dual), 1),
                candidate(record(layer="readiness", dual_coverage=dual), 2)]

    def test_a_record_on_an_old_head_is_refused(self):
        """Aasem's policy of 28 December: the record is bound to the full SHA."""
        result = vr.evaluate(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 7874499946",
             "reviewer": "reviewer-a", "head_sha": OTHER}), ctx())
        self.assertFalse(result["passed"])
        self.assertEqual("no_independent_record",
                         result["layers"]["code"].get("refused_by"))

    def test_a_head_with_no_record_is_refused(self):
        result = vr.evaluate(self.code_and_readiness(None), ctx())
        self.assertFalse(result["passed"])
        self.assertEqual("no_independent_record",
                         result["layers"]["code"].get("refused_by"))

    def test_a_record_on_this_head_is_accepted(self):
        result = vr.evaluate(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 7874499946",
             "reviewer": "reviewer-a", "head_sha": HEAD}),
            ctx(comment_ids={7874499946}, comment_id=1,
                comments_by_id={7874499946: {
                    "body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe independent "
                            "review.\n\n\u2014 role: independent-reviewer-B, agent: "
                            "agent-01REVIEW, written by his assistant"
                            % vr.json.dumps(record(dual_coverage=None))}}))
        self.assertTrue(result["passed"], result["layers"]["code"].get("reason"))

    def review_record(self, signature=None, head=HEAD, layer="code"):
        """A record that IS the review: no citation, the reviewer's signature."""
        payload = record(layer=layer, dual_coverage=None)
        payload["head_sha"] = head
        body = ("<!-- subflow-verdict v1\n%s\n-->\n\nThe review.\n\n%s"
                % (vr.json.dumps(payload), signature or
                   u"\u2014 role: independent-reviewer-B, agent: agent-01REVIEW, "
                   u"written by his assistant"))
        return {"comment_id": 4242, "author": "aasememam7800", "body": body,
                "record": payload}

    def context_for(self, body, author="aasememam7800", head=HEAD):
        return {"head_sha": head, "author": author,
                "comment_ids": {4242}, "comment_id": 4242,
                "comments_by_id": {4242: {"body": body, "author": "aasememam7800"}}}

    def test_a_record_that_is_itself_the_review_is_accepted_without_a_citation(self):
        """Measured on 28 December: the reviewer's own record on #673 was refused
        while being the review, which forced a second comment for no evidence."""
        item = self.review_record()
        self.assertIsNone(
            vr.independence_problem(item["record"], self.context_for(item["body"])),
            "a record that is the review itself was refused for citing nothing")

    def test_the_same_record_signed_by_the_author_is_refused(self):
        item = self.review_record(signature=u"\u2014 Aasem Emam, written by his assistant")
        problem = vr.independence_problem(item["record"], self.context_for(item["body"]))
        self.assertIsNotNone(problem, "a record signed by the owner passed as the review")

    def test_a_record_that_is_a_review_of_another_head_is_refused(self):
        item = self.review_record(head=OTHER)
        problem = vr.independence_problem(item["record"], self.context_for(item["body"]))
        self.assertIsNotNone(problem, "a review of another head passed as the review of this one")

    def test_the_release_check_still_refuses_a_record_with_no_independent_review(self):
        problem = vr.independence_problem(record(dual_coverage=None), ctx())
        self.assertIsNotNone(problem, "the release check accepted a record with no review")
        self.assertIn("no independent record on this head", problem)

    def test_a_review_by_the_author_is_refused(self):
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 7874499946",
             "reviewer": "AasemEmam7800", "head_sha": HEAD}), ctx())
        self.assertFalse(result["passed"])
        self.assertIn("the author's own", result["layers"]["code"]["reason"])

    def test_a_role_beside_the_author_login_is_still_the_author(self):
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 7874499946",
             "reviewer": "aasememam7800 (independent reviewer B)", "head_sha": HEAD}),
            ctx())
        self.assertFalse(result["passed"])
        self.assertIn("the author's own", result["layers"]["code"]["reason"])

    def test_the_authors_display_name_is_still_the_author(self):
        # "Aasem Emam" is the exact string every signature line in the repo
        # carries, so naming him that way used to pass as an independent review.
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 7874499946",
             "reviewer": "Aasem Emam", "head_sha": HEAD}), ctx())
        self.assertFalse(result["passed"])
        self.assertIn("the author's own", result["layers"]["code"]["reason"])

    def test_a_declaration_that_cites_no_comment_is_refused(self):
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "trust me",
             "reviewer": "reviewer-b", "head_sha": HEAD}),
            ctx(comment_ids={7874499946}))
        self.assertFalse(result["passed"])
        self.assertIn("cites no comment on this pull request",
                      result["layers"]["code"]["reason"])

    def test_a_citation_pointing_at_itself_is_refused(self):
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 1",
             "reviewer": "reviewer-b", "head_sha": HEAD}),
            ctx(comment_ids={1}, comment_id=1,
                comments_by_id={1: {"body": "\u2014 role: independent-reviewer-B, "
                                            "agent: agent-01REVIEW, written by his assistant"}}))
        self.assertFalse(result["passed"])
        self.assertIn("cites itself", result["layers"]["code"]["reason"])

    def test_a_citation_pointing_at_a_comment_that_is_not_a_review_is_refused(self):
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 5",
             "reviewer": "reviewer-b", "head_sha": HEAD}),
            ctx(comment_ids={5}, comment_id=2,
                comments_by_id={5: {"body": "\u2014 Aasem Emam, written by his assistant"}}))
        self.assertFalse(result["passed"])
        self.assertIn("not a review", result["layers"]["code"]["reason"])

    def cited(self, body, author="reviewer-b"):
        return ctx(comment_ids={77}, comment_id=1,
                   comments_by_id={77: {"body": body, "author": author}})

    def review_body(self, signature=None, head=None, verdict="approve"):
        block = record(dual_coverage={"same_person": False,
                                      "rests_on": "independent review comment 7",
                                      "reviewer": "reviewer-a",
                                      "head_sha": HEAD})
        block["head_sha"] = head or HEAD
        block["verdict"] = verdict
        signature = signature or ("\u2014 role: independent-reviewer-B, agent: "
                                  "agent-01REVIEW, written by his assistant")
        return "<!-- subflow-verdict v1\n%s\n-->\n\nThe review.\n\n%s" % (
            vr.json.dumps(block), signature)

    def declare(self, context):
        return self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 77",
             "reviewer": "reviewer-b", "head_sha": HEAD}), context)

    def test_a_signature_inside_a_quotation_is_not_a_signature(self):
        result = self.declare(self.cited(
            "> \u2014 role: independent-reviewer-B, agent: agent-01REVIEW, "
            "written by his assistant"))
        self.assertFalse(result["passed"])
        self.assertIn("not a review", result["layers"]["code"]["reason"])

    def test_the_owner_name_alone_is_not_a_reviewers_signature(self):
        # كل الريكوردات بتتنشر من حساب واحد، فالاسم في آخر السطر مش دليل مراجعة:
        # المراجع بيسجّل بدور، مش باسم صاحب التغيير.
        result = self.declare(self.cited(self.review_body(
            signature="\u2014 Aasem Emam, written by his assistant")))
        self.assertFalse(result["passed"])
        self.assertIn("owner's name alone", result["layers"]["code"]["reason"])

    def test_a_citation_with_no_verdict_on_this_head_is_refused(self):
        result = self.declare(self.cited(self.review_body(head=OTHER)))
        self.assertFalse(result["passed"])
        self.assertIn("no verdict on this head", result["layers"]["code"]["reason"])

    def test_a_signature_in_a_code_block_or_an_indented_block_is_not_a_signature(self):
        signature = "\u2014 role: independent-reviewer-B, agent: agent-01REVIEW, written by his assistant"
        for label, quoted in (("fenced", "```\n%s\n```" % signature),
                              ("indented", "    " + signature),
                              ("blockquote", "> " + signature)):
            result = self.declare(self.cited(self.review_body(signature=quoted)))
            self.assertFalse(result["passed"],
                             "a signature inside a %s passed as the reviewer's" % label)
            self.assertIn("not a review", result["layers"]["code"]["reason"])

    def test_the_reviewer_signature_must_say_an_assistant_wrote_it(self):
        result = self.declare(self.cited(self.review_body(
            signature="\u2014 role: independent-reviewer-B, agent: agent-01REVIEW")))
        self.assertFalse(result["passed"])
        self.assertIn("assistant", result["layers"]["code"]["reason"])

    def test_a_declared_review_on_this_head_passes(self):
        result = self.refusal(self.code_and_readiness(
            {"same_person": False, "rests_on": "independent review comment 7874499946",
             "reviewer": "reviewer-a", "head_sha": HEAD}),
            ctx(comment_ids={7874499946}, comment_id=1,
                comments_by_id={7874499946: {
                    "body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe independent "
                            "review.\n\n\u2014 role: independent-reviewer-B, agent: "
                            "agent-01REVIEW, written by his assistant"
                            % vr.json.dumps(record(dual_coverage=None))}}))
        self.assertTrue(result["passed"], result["layers"]["code"].get("reason"))


class EvaluateTests(unittest.TestCase):
    def test_no_verdict_at_all_is_the_third_state_named_the_same_way(self):
        """الـhead الفاضي والحالة التالتة بيقولوا الحقيقة دي بنفس الصيغة.

        قبل كده، الـhead اللي مفيش عليه ريكورد كان بيرجّع `verdict: None` بجملة
        "no valid code verdict"، والـhead اللي عليه بلوك كاتب كان بيرجّع
        `no_reviewer_record` - حالتين في الكود لحقيقة واحدة. المراجع قراها على
        #873: "the third outcome is one state; the code has two renderings of it,
        and only one of them is named."
        """
        result = vr.evaluate([], ctx())
        self.assertFalse(result["passed"])
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertEqual("no_reviewer_record", result["layers"]["code"]["verdict"])
        self.assertIn("no reviewer record at this head",
                      result["layers"]["code"]["reason"])

    def test_a_code_verdict_does_not_need_a_readiness_record(self):
        """الحكم بيتقرر على طبقة الكود. الطبقة التانية لسه بتتحسب وبتتقرا.

        الحالة دي كانت بتقول العكس: عشرة من ستاشر دمج في 2026-12-19 عدّوا
        بالشكل ده وكان لازم يفشلوا، لأن الـreadiness كانت بتوقّع على نفس
        الأرقام. بعد ما بقت مرآة، الفشل ده بيمنع دمج من غير سبب - بس الطبقة
        لسه بتتحسب ولسه بتظهر، عشان الريكوردات القديمة تفضل مقروءة زي ما كانت.
        """
        result = vr.evaluate([candidate(record())], ctx())
        self.assertTrue(result["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertTrue(result["layers"]["code"]["passed"])
        self.assertIn("readiness", result["layers"],
                      "the readiness layer stopped being readable at all")
        self.assertFalse(result["layers"]["readiness"]["passed"],
                         "the readiness layer stopped reporting what it sees")
        self.assertEqual(["code"], result["decided_by"])

    def test_the_aggregate_agrees_with_the_published_code_row(self):
        """القرار الداخلي والصف اللي الدمج بيقراه لازم يقولوا نفس الحاجة.

        ريكورد مراجع سليم، مفيش ريكورد readiness مستقلة، والفحوص خضرا: الطبقة
        اللي بتتنشر بتقول pass، والحكم الكلي لازم يوافقها. الحالة دي هي اللي
        كانت هتمسك التناقض اللي اتقاس: الملف الداخلي قال blocked والصف المنشور
        قال pass.
        """
        result = vr.evaluate([candidate(record())], ctx())
        self.assertTrue(result["layers"]["code"]["passed"])
        self.assertTrue(result["passed"],
                        "the aggregate disagrees with the row the merge reads")
        self.assertEqual(result["layers"]["code"]["passed"], result["passed"])
        self.assertEqual(["code"], result["decided_by"])

    def test_both_layers_approving_passes(self):
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness"), 2)], ctx())
        self.assertTrue(result["passed"])

    def test_a_readiness_verdict_signed_before_the_code_verdict_does_not_pass(self):
        """#223 on 2026-12-20 merged exactly this way: readiness 58s ahead of code.

        الحكم الكلي بقى بيتبع طبقة الكود، فالترتيب ده ما بقاش بيفشّل الدمج.
        اللي بيفضل مطلوب إن الطبقة نفسها تفضل شايفة الترتيب وتقوله - الفحص
        اللي كان بيمسك #223 لازم يفضل موجود، بس على طبقته، مش على القرار.
        """
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(layer="readiness", code_comment_id=2,
                              issued_at="2026-12-19T21:21:36Z"), 1, when=NOW),
             candidate(record(issued_at="2026-12-19T21:31:36Z"), 2, when=later)],
            ctx())
        self.assertTrue(result["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertTrue(result["layers"]["code"]["passed"])
        self.assertFalse(result["layers"]["readiness"]["passed"],
                         "the readiness layer stopped reporting the order it saw")
        self.assertEqual("code_after_readiness",
                         result["layers"]["readiness"]["refused_by"])
        self.assertIn("later than the readiness verdict",
                      result["layers"]["readiness"]["reason"])

    def test_the_later_published_record_wins_over_a_claimed_later_time(self):
        """الترتيب: وقت نشر التعليق على السيرفر، وبعده رقم التعليق.

        ريكورد اتكتب 21:21 واتنشر 21:50، وريكورد اتكتب 21:26 واتنشر 21:32.
        الأحدث هو اللي اتنشر متأخر، مش اللي حطّ في نفسه وقت متأخر: الريكورد
        اللي بيختار وقته بنفسه يقدر يختار يبقى الأحدث، والقاعدة اللي بتحمي
        الاختيار بتتغلب بالحاجة اللي المفروض تحميها. على #663 ريكورد مكتوب
        فيه وقت متأخر دقيقتين عن نشره غلب ريكورد مستقل اتنشر بعده.
        """
        later = NOW + datetime.timedelta(minutes=5)
        much_later = NOW + datetime.timedelta(minutes=30)
        early_issue_late_comment = candidate(
            record(issued_at="2026-12-19T21:21:36Z"), 2, when=much_later)
        late_issue_early_comment = candidate(
            record(issued_at="2026-12-19T21:26:36Z"), 1, when=later)
        result = vr.evaluate([early_issue_late_comment, late_issue_early_comment],
                             ctx(comment_at=much_later))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        chosen = result["layers"]["code"]["chosen"]
        self.assertEqual(2, chosen["comment_id"],
                         "the record that claimed the later time won over the "
                         "one published later")
        self.assertEqual("2026-12-19T21:21:36Z", chosen["issued_at"])

    def test_code_then_readiness_in_that_order_passes(self):
        """The inverse, so the rule cannot be satisfied by refusing everything."""
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(issued_at="2026-12-19T21:21:36Z"), 1, when=NOW),
             candidate(record(layer="readiness",
                              issued_at="2026-12-19T21:31:36Z"), 2, when=later)],
            ctx())
        self.assertTrue(result["passed"])
        self.assertTrue(result["layers"]["readiness"]["passed"])

    def test_a_readiness_verdict_with_no_code_verdict_does_not_pass(self):
        result = vr.evaluate([candidate(record(layer="readiness"), 1)], ctx())
        self.assertFalse(result["passed"])
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertEqual("no_code_verdict",
                         result["layers"]["readiness"]["refused_by"])
        self.assertIn("sign code", result["layers"]["readiness"]["reason"])

    def test_a_readiness_reject_is_recorded_and_does_not_decide(self):
        """الاتنين مطلوبين: الرفض لسه متسجّل ومقروء، والقرار ما اتحركش.

        لو حد شال الريكورد بدل ما ينزّل درجته، السطر التاني بيمسك ده.
        """
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", verdict="reject"), 2)], ctx())
        self.assertTrue(result["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertIn("readiness", result["layers"],
                      "the readiness layer was removed instead of demoted")
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertIn("reject from", result["layers"]["readiness"]["reason"],
                      "the readiness reject stopped being reported")
        self.assertEqual(["code"], result["decided_by"])

    def test_a_later_approval_does_not_clear_an_earlier_reject(self):
        """السكوت مش سحب: موافقة أحدث ما بتلغيش رفض قبلها وهي ما سمّتهوش.

        الحالة دي كانت بتقول العكس. القرار اللي بيحكم: الرفض المفتوح بيقف لحد
        ما حد يسحبه بالاسم، مش لحد ما حد يوافق من بعده.
        """
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(verdict="reject"), 1),
             candidate(record(verdict="approve"), 2, when=later)], ctx())
        self.assertFalse(result["layers"]["code"]["passed"],
                         "a later approval cleared a rejection it never named")
        self.assertIn("comment 1", result["layers"]["code"]["reason"])
        self.assertIn("not withdrawn", result["layers"]["code"]["reason"])

    def test_an_approval_that_withdraws_the_reject_clears_it(self):
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(verdict="reject"), 1),
             candidate(record(verdict="approve", withdraws=1), 2, when=later)],
            ctx())
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertEqual(2, result["layers"]["code"]["chosen"]["comment_id"])

    def test_a_withdrawal_naming_another_head_clears_nothing_here(self):
        later = NOW + datetime.timedelta(minutes=10)
        elsewhere = candidate(record(verdict="reject"), 1)
        elsewhere["head_sha"] = "0" * 40
        result = vr.evaluate(
            [candidate(record(verdict="reject"), 2),
             candidate(record(verdict="approve", withdraws=1), 3, when=later),
             elsewhere], ctx())
        self.assertFalse(result["layers"]["code"]["passed"],
                         "a withdrawal naming a rejection on another head "
                         "cleared the rejection on this one")
        self.assertIn("comment 2", result["layers"]["code"]["reason"])

    def test_a_later_reject_withdraws_an_earlier_approval(self):
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(verdict="approve"), 1),
             candidate(record(verdict="reject"), 2, when=later)], ctx())
        self.assertFalse(result["layers"]["code"]["passed"])

    # ---- a record the gate could not use never helps the layer it names ----
    # Decided by the reviewer on 2026-12-26, after #532 merged with a rejection
    # on its head and a green verdict/code check.

    def test_a_readiness_record_must_name_the_code_record_it_rests_on(self):
        """The missing-field rule, not any error that happens to name the field.

        Both this rule and the wrong-type rule mention `code_comment_id`, so a
        test that looks for the field name alone goes green when this rule is
        deleted and the type check catches the None instead. The assertion is
        the sentence this rule owns, and it says the other rule did not fire.
        """
        rec = record(layer="readiness")
        del rec["code_comment_id"]
        with self.assertRaises(vr.VerdictError) as caught:
            vr.validate(rec)
        message = str(caught.exception)
        self.assertIn("must name the code record it rests on", message)
        self.assertNotIn("positive integer", message)

    def test_a_code_record_may_not_name_a_code_record(self):
        with self.assertRaises(vr.VerdictError) as caught:
            vr.validate(record(code_comment_id=4))
        self.assertIn("readiness record", str(caught.exception))

    def test_a_readiness_record_resting_on_a_record_that_does_not_decide_fails(self):
        """#532's shape: readiness rests on an approve the head no longer keeps."""
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", code_comment_id=1), 2,
                       when=later + datetime.timedelta(minutes=1)),
             candidate(record(), 3, when=later)], ctx())
        readiness = result["layers"]["readiness"]
        self.assertFalse(readiness["passed"])
        self.assertEqual("code_record_not_the_one_that_binds",
                         readiness["refused_by"])
        self.assertIn("code comment 1", readiness["reason"])

    def test_a_readiness_record_on_a_head_whose_code_record_is_a_reject_fails(self):
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", code_comment_id=1), 2,
                       when=NOW),
             candidate(record(verdict="reject"), 3, when=later)], ctx())
        readiness = result["layers"]["readiness"]
        self.assertFalse(readiness["passed"])
        self.assertEqual("no_code_verdict", readiness["refused_by"])

    def test_a_readiness_record_resting_on_a_missing_record_fails(self):
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", code_comment_id=99), 2)], ctx())
        readiness = result["layers"]["readiness"]
        self.assertFalse(readiness["passed"])
        self.assertEqual("code_record_absent", readiness["refused_by"])

    def test_an_unreadable_block_fails_the_layer_it_names(self):
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", code_comment_id=1), 2)],
            ctx(unreadable=[{"comment_id": 9, "layer": "code",
                             "message": "a verdict block opens and never closes"}]))
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("comment 9", result["layers"]["code"]["reason"])
        self.assertIn("never closes", result["layers"]["code"]["reason"])
        # Readiness cannot stand on a code layer that failed.
        self.assertFalse(result["layers"]["readiness"]["passed"])

    def test_an_unreadable_block_with_no_layer_fails_both(self):
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", code_comment_id=1), 2)],
            ctx(unreadable=[{"comment_id": 9, "layer": None,
                             "message": "the verdict block is not JSON"}]))
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertFalse(result["layers"]["readiness"]["passed"])

    def test_a_refused_approve_naming_this_head_cannot_pass(self):
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(base_sha=OTHER), 2, when=later)],
            ctx(lands=lambda head, tip: (False, "the merge does not land as read")))
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("cannot pass the layer",
                      result["layers"]["code"]["reason"])

    def test_a_refused_approve_older_than_the_binding_record_is_superseded(self):
        """The ordinary re-approval: approved, base moved, approved again."""
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(base_sha=OTHER), 1),
             candidate(record(), 2, when=later)],
            ctx(lands=lambda head, tip: (False, "the merge does not land as read")))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertEqual(2, result["layers"]["code"]["chosen"]["comment_id"])
        self.assertIn("supersedes it", result["layers"]["code"]["reason"])

    def test_a_refused_reject_newer_than_the_binding_record_blocks(self):
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(base_sha=OTHER, verdict="reject"), 2, when=later)],
            ctx(lands=lambda head, tip: (False, "the merge does not land as read")))
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertEqual("uncounted_reject",
                         result["layers"]["code"]["refused_by"])
        self.assertIn("comment 2", result["layers"]["code"]["reason"])

    def test_a_refused_reject_older_than_the_binding_record_is_superseded(self):
        later = NOW + datetime.timedelta(minutes=10)
        result = vr.evaluate(
            [candidate(record(base_sha=OTHER, verdict="reject"), 1),
             candidate(record(), 2, when=later)],
            ctx(lands=lambda head, tip: (False, "the merge does not land as read")))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertIn("supersedes it", result["layers"]["code"]["reason"])

    def test_a_misdirected_verdict_is_reported_as_refused(self):
        result = vr.evaluate([candidate(record(pr=191))], ctx())
        self.assertFalse(result["passed"])
        refused = result["layers"]["code"]["refused"]
        self.assertEqual(1, len(refused))
        self.assertIn("names PR #191", refused[0]["reason"])

    def test_two_layers_from_one_login_are_one_reviewer(self):
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness"), 2)], ctx())
        self.assertTrue(result["passed"])
        self.assertTrue(result["same_person_dual"])
        self.assertEqual(1, result["independent_reviewers"])

    def test_two_layers_from_two_logins_are_two_reviewers(self):
        result = vr.evaluate(
            [candidate(record(), 1),
             candidate(record(layer="readiness", issuer="second-reviewer"), 2,
                       author="second-reviewer")],
            ctx(issuers={"aasememam7800", "second-reviewer"}))
        self.assertFalse(result["same_person_dual"])
        self.assertEqual(2, result["independent_reviewers"])

    def test_declared_same_person_dual_coverage_is_never_two(self):
        result = vr.evaluate(
            [candidate(record(dual_coverage={
                "same_person": True,
                "rests_on": "independent review 7874499946"}), 1),
             candidate(record(layer="readiness", issuer="second-reviewer"), 2,
                       author="second-reviewer")],
            ctx(issuers={"aasememam7800", "second-reviewer"}))
        self.assertTrue(result["same_person_dual"])
        self.assertEqual(1, result["independent_reviewers"])


if __name__ == "__main__":
    unittest.main()


class TheOrderBetweenTheLayersIsThePublishingOrder(unittest.TestCase):
    """A readiness cannot be published before the code record it rests on.

    The reviewer's finding on #664: the order between the two layers still
    compared the time each record writes about itself, so a readiness that
    claimed a later time passed on a code record published after it. Here the
    code record claims an earlier time than the readiness and is published
    after it - the case the claimed-time rule let through.
    """

    def test_a_readiness_published_before_its_code_record_fails(self):
        code_later = NOW + datetime.timedelta(minutes=5)
        readiness_issued = (NOW - datetime.timedelta(minutes=1)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        code_issued = (NOW - datetime.timedelta(minutes=4)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        result = vr.evaluate(
            [candidate(record(layer="readiness", code_comment_id=1,
                              issued_at=readiness_issued), 2, when=NOW),
             candidate(record(issued_at=code_issued), 1, when=code_later)],
            ctx(comment_at=code_later))
        readiness = result["layers"]["readiness"]
        self.assertFalse(readiness["passed"])
        self.assertIn("later than the readiness", readiness["reason"])

    def test_a_record_with_no_publication_time_is_the_oldest_in_both_orderings(self):
        """The floor, not the claimed time, for a record the API gave no time.

        A missing created_at is an API gap, not a reason to refuse a record:
        it is placed first, so it cannot be chosen as newest and cannot pass
        readiness ahead of its code record. Both orderings use the same floor,
        so they agree by construction.
        """
        code_later = NOW + datetime.timedelta(minutes=5)
        # The readiness claims a time after the code record's publication, and
        # the API gave it no publication time of its own. Only the floor keeps
        # it from being ordered ahead of the code record.
        readiness_issued = (NOW + datetime.timedelta(minutes=10)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        code_issued = (NOW - datetime.timedelta(minutes=4)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        result = vr.evaluate(
            [candidate(record(layer="readiness", code_comment_id=1,
                              issued_at=readiness_issued), 2, when=None),
             candidate(record(issued_at=code_issued), 1, when=code_later)],
            ctx(comment_at=code_later))
        readiness = result["layers"]["readiness"]
        self.assertFalse(readiness["passed"],
                         "a record with no publication time passed readiness")
        self.assertIn("later than the readiness", readiness["reason"])

    def test_the_floor_orders_a_record_with_no_time_first(self):
        no_time = {"record": {"_issued": NOW}, "comment_id": 5, "comment_at": None}
        has_time = {"record": {"_issued": NOW}, "comment_id": 6, "comment_at": NOW}
        self.assertLess(vr._moment(no_time), vr._moment(has_time))


class TwoRecordsInTheSamePublicationSecond(unittest.TestCase):
    """The tie policy: an ambiguous state has no verdict.

    Two records on one head that share a publication second and disagree are
    refused with a reason naming them - picking one by id would be picking
    arbitrarily. When they agree they are one answer, and the id only breaks
    the tie.
    """

    def test_a_disagreeing_tie_is_refused_and_names_both(self):
        result = vr.evaluate(
            [candidate(record(), 1, when=NOW),
             candidate(record(verdict="reject"), 2, when=NOW)],
            ctx(comment_at=NOW))
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"])
        self.assertIn("share a publication second and disagree", layer["reason"])
        self.assertIn("1", layer["reason"])
        self.assertIn("2", layer["reason"])

    def test_an_agreeing_tie_passes(self):
        result = vr.evaluate(
            [candidate(record(), 1, when=NOW),
             candidate(record(), 2, when=NOW)],
            ctx(comment_at=NOW))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))


class TheAuthorIsNotTheReview(unittest.TestCase):
    """ريكورد المؤلف مش حكم. الحالة اللي ما كانش فيه حد يبنيها.

    لحد 31 ديسمبر مفيش ريكورد في الملف ده كان بيعلن دوره، فكل الحالات كانت
    ريكوردات مؤلف بالافتراضي القديم - والقارئ اللي بيفضّل ريكورد المراجع
    لما يلاقيه ما اتجربش ولا مرة على هيد فيه ريكورد مراجع. على #871 و#872
    الحكم اتاخد على بلوك المؤلف لأن المراجع ما كانش اتكلم لسه.
    """

    def test_an_author_record_alone_is_not_a_code_verdict(self):
        result = vr.evaluate([candidate(record(role="author"))], ctx())
        code = result["layers"]["code"]
        self.assertFalse(code["passed"], "an author's own block passed the code layer")
        self.assertEqual(code["verdict"], "no_reviewer_record",
                         "the third state is not named for the fact it is")
        self.assertIsNone(code["chosen"], "a record was chosen as the verdict")
        self.assertIn("no reviewer record at this head", code["reason"])
        self.assertIn("comment 1", code["reason"], "the refusal does not name the record")
        self.assertIn("'author'", code["reason"],
                      "the refusal does not name the role it refused")
        self.assertFalse(result["passed"])

    def test_a_record_with_no_role_at_all_is_refused_rather_than_assumed(self):
        rec = record()
        del rec["role"]
        code = vr.evaluate([candidate(rec)], ctx())["layers"]["code"]
        self.assertFalse(code["passed"],
                         "a record that declares no role was decided as a reviewer's")
        self.assertEqual(code["verdict"], "no_reviewer_record")
        self.assertIn("None", code["reason"])

    def test_a_reviewer_record_still_decides_the_layer(self):
        """الرفض ما بيبلعش الحالة اللي القارئ موجود عشانها."""
        code = vr.evaluate([candidate(record(role="reviewer"))], ctx())["layers"]["code"]
        self.assertTrue(code["passed"], code.get("reason"))
        self.assertNotEqual(code.get("verdict"), "no_reviewer_record")

    def test_a_reviewer_record_beside_an_author_block_still_decides(self):
        """بلوك المؤلف موجود - زي ما بيحصل دايمًا - والحكم للمراجع."""
        result = vr.evaluate([candidate(record(role="author"), comment_id=1),
                              candidate(record(role="reviewer"), comment_id=2)],
                             ctx())
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        chosen = result["layers"]["code"]["chosen"]
        chosen_id = chosen.get("comment_id") if isinstance(chosen, dict) else chosen
        self.assertEqual(chosen_id, 2, "the deciding record is not the reviewer's")


class TheThirdStateIsAnOutcomeNotAClaim(unittest.TestCase):
    """الحالة التالتة بتتعرض في نتيجة الطبقة، وما بتنشرش كبلوك.

    `VERDICTS` هي المجموعة اللي بلوك منشور بيتفحص عليها. لو الحالة التالتة
    دخلتها، أي حد يقدر ينشر بلوك بيقول `no_reviewer_record`، والـgate كان
    بيحكم عليه بنفس جملة الرفض - يعني طريقة جديدة للكذب على البوابة. المراجع
    سمّاها gap B على #873.
    """

    def test_a_posted_block_cannot_declare_the_third_state(self):
        self.assertNotIn("no_reviewer_record", vr.VERDICTS,
                         "the third state became something a person can post")
        with self.assertRaises(vr.VerdictError):
            vr.validate(record(verdict="no_reviewer_record"))

    def test_the_decision_still_reports_the_third_state(self):
        result = vr.evaluate([], ctx())
        self.assertEqual("no_reviewer_record", result["layers"]["code"]["verdict"])

    def test_every_branch_names_its_verdict(self):
        """الطبقة بتقول حكمها في حقل على كل مسار، مش على مسار واحد بس."""
        approved = vr.evaluate([candidate(record())], ctx())
        self.assertEqual("approve", approved["layers"]["code"]["verdict"])
        rejected = vr.evaluate([candidate(record(verdict="reject"))], ctx())
        self.assertEqual("reject", rejected["layers"]["code"]["verdict"])
        empty = vr.evaluate([], ctx())
        self.assertEqual("no_reviewer_record", empty["layers"]["code"]["verdict"])
