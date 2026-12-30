# -*- coding: utf-8 -*-
"""الخطاب بيسمّي المدى اللي راجعه، والمدى ده لازم ينتهي عند الـSHA اللي بيتنشر.

الخطاب مربوط بـSHA، مش بمدى: خطاب على `head_sha` بيمشي زي ما هو لو صاحبه
راجع ملف واحد أو كل اللي حصل من آخر إصدار. الحل مش إن الخطاب يعلن مدى - خطاب
بيعلن حاجة ومفيش حاجة بتقارنها هو نفس الضعف اللي الخطاب اللي بيعلن حكمه.

فالفحص بيشتق آخر إصدار بنفسه من `published_releases`، وبيطلب من الخطاب يسمّي
نفس الوسم في `since_release`، وبيقارن. والحقل اختياري على الخطاب وإجباري عند
الفحص، لأن ده المكان الوحيد اللي المدى فيه معناه.

والحالة اللي هي أصل الصف: مدى بيسمّي وسم صح ومش مدى. إصدار اتقطع من فرع hotfix
الوسم مش أصل له، فالوسم مش بداية المدى - والفحص بيرفض، ومش بيقارن نصوص بس.

اللي الفحص بيقوله عن نفسه، في مخرجاته مش في مستند: بيثبت إن خطاب مسمّى موجود
على نفس الـSHA وبيسمّي المدى اللي بينتهي هناك، ومابيثبتش إن بني آدم قراه.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import release_independence as ri  # noqa: E402

SHA = "fefc4c263acf057c8496bde4db0d4919d4511343"
OTHER = "0123456789abcdef0123456789abcdef01234567"
AUTHOR = "aasememam7800"
SIGNATURE = u"\u2014 role: independent-reviewer-B, agent: agent-01REVIEW, written by his assistant"
LATEST = {"tag": "v4.1.0", "sha": "a" * 40, "published_at": "2026-12-28T12:00:00Z"}
OLDER = {"tag": "v4.0.0", "sha": "b" * 40, "published_at": "2026-12-18T21:05:00Z"}


def block(**fields):
    record = {"schema": "subflow.verdict/v1", "pr": 1, "layer": "code",
              "verdict": "approve", "issuer": "aasememam7800",
              "issued_at": "2026-12-28T00:00:00Z", "head_sha": SHA,
              "base_sha": OTHER, "scope": "s", "evidence": ["e"], "not_tested": ["n"]}
    record.update(fields)
    return record


def review(number, head=SHA):
    """The independent review comment the record rests on."""
    return {"id": number, "user": {"login": "reviewer-a"},
            "body": ("<!-- subflow-verdict v1\n%s\n-->\n\nThe independent review.\n\n%s"
                     % (ri.json.dumps(block(head_sha=head)), SIGNATURE))}


def record_comment(number, record):
    return {"id": number, "user": {"login": AUTHOR},
            "body": "The record.\n\n<!-- subflow-verdict v1\n%s\n-->\n" % json.dumps(record)}


def declaring(**extra):
    fields = {"dual_coverage": {"same_person": False,
                                "rests_on": "independent review comment %s" % 2,
                                "reviewer": "reviewer-a", "head_sha": SHA}}
    fields.update(extra)
    return block(**fields)


def comments(**extra):
    return [record_comment(1, declaring(**extra)), review(2)]


class TheRecordNamesTheRangeItCovers(unittest.TestCase):
    def test_a_record_that_names_no_range_is_refused_and_says_what_to_name(self):
        ok, message = ri.span_problem(block(), SHA, [LATEST, OLDER], ancestor=True)

        self.assertFalse(ok, "a record that names no range passed")
        self.assertIn("v4.1.0", message,
                      "the refusal does not name the release the record had to name")

    def test_a_range_that_does_not_end_at_the_candidate_is_refused(self):
        """الحالة اللي الصف اتكتب عشانها: وسم مسمّى، ومش مدى."""
        ok, message = ri.span_problem(block(since_release="v4.0.0"), SHA, [LATEST, OLDER],
                                      ancestor=True)

        self.assertFalse(ok, "a record naming an older release as its range passed")
        self.assertIn("v4.0.0", message)
        self.assertIn("v4.1.0", message)

    def test_a_release_that_is_not_behind_the_candidate_is_refused(self):
        """وسم صح ومقارنة نصوص صح، ومش مدى: إصدار من فرع hotfix مالوش أصل هنا."""
        ok, message = ri.span_problem(block(since_release="v4.1.0"), SHA, [LATEST, OLDER],
                                      ancestor=False)

        self.assertFalse(ok, "a range that is not a span passed")
        self.assertIn("v4.1.0", message)

    def test_a_repository_with_no_published_release_is_refused_with_a_sentence(self):
        ok, message = ri.span_problem(block(since_release="v4.1.0"), SHA, [], ancestor=True)

        self.assertFalse(ok, "a repository with no release passed on a range it could not derive")
        self.assertIn("no published release", message)

    def test_an_ancestry_that_cannot_be_read_is_refused(self):
        ok, message = ri.span_problem(block(since_release="v4.1.0"), SHA, [LATEST],
                                      ancestor=None)

        self.assertFalse(ok, "a check that could not tell whether the range is a span passed")

    def test_the_record_that_names_the_derived_range_passes(self):
        ok, message = ri.span_problem(block(since_release="v4.1.0"), SHA, [LATEST, OLDER],
                                      ancestor=True)

        self.assertTrue(ok, message)
        self.assertIn("v4.1.0", message)


class TheAncestryReadMapsEveryAnswer(unittest.TestCase):
    """القراءة نفسها، مش الوصلة اللي بتتزرع: خريطة الحالات هي اللي بتتحرس."""

    def status(self, value):
        saved = ri._api
        ri._api = lambda path: {"status": value}
        self.addCleanup(setattr, ri, "_api", saved)
        return ri.tag_is_ancestor("repo", "a" * 40, SHA)

    def failure(self, error):
        saved = ri._api
        def boom(path):
            raise error
        ri._api = boom
        self.addCleanup(setattr, ri, "_api", saved)
        return ri.tag_is_ancestor("repo", "a" * 40, SHA)

    def test_a_release_ahead_or_identical_is_behind_the_candidate(self):
        self.assertIs(True, self.status("ahead"))
        self.assertIs(True, self.status("identical"))

    def test_a_release_behind_or_diverged_is_not_a_span(self):
        self.assertIs(False, self.status("behind"))
        self.assertIs(False, self.status("diverged"))

    def test_a_status_the_endpoint_did_not_name_is_unreadable(self):
        self.assertIsNone(self.status(""))
        self.assertIsNone(self.status("something else"))

    def test_a_failed_call_is_unreadable_rather_than_a_crash(self):
        self.assertIsNone(self.failure(SystemExit("could not read")),
                          "a failed compare crashed instead of reaching the refusal sentence")
        self.assertIsNone(self.failure(RuntimeError("gh went away")),
                          "a failed compare crashed instead of reaching the refusal sentence")

    def test_a_failed_call_reaches_the_sentence_the_row_promises(self):
        saved = ri._api
        def boom(path):
            raise SystemExit("could not read the compare")
        ri._api = boom
        self.addCleanup(setattr, ri, "_api", saved)

        code, lines = ri.check_sha("repo", SHA, comments(since_release="v4.1.0"), AUTHOR,
                                   releases=[LATEST, OLDER])

        self.assertEqual(1, code, "\n".join(lines))
        self.assertTrue(any("could not be read" in line for line in lines),
                        "the unreadable ancestry did not reach its sentence:\n" + "\n".join(lines))


class TheLastReleaseIsDerivedNotDeclared(unittest.TestCase):
    def test_the_newest_release_is_the_one_derived(self):
        self.assertEqual("v4.1.0", ri.last_release([OLDER, LATEST])["tag"])
        self.assertEqual("v4.1.0", ri.last_release([LATEST, OLDER])["tag"])

    def test_a_release_with_no_readable_date_is_not_the_newest(self):
        undated = {"tag": "v9.9.9", "sha": "c" * 40, "published_at": ""}
        self.assertEqual("v4.1.0", ri.last_release([undated, LATEST])["tag"])

    def test_no_releases_at_all_derives_nothing(self):
        self.assertIsNone(ri.last_release([]))


class TheCheckSaysWhatItCannotEstablish(unittest.TestCase):
    def test_a_pass_prints_the_limit_beside_the_refusals_it_explains(self):
        code, lines = ri.check_sha("repo", SHA, comments(since_release="v4.1.0"), AUTHOR,
                                   releases=[LATEST, OLDER], ancestor_for=lambda _r: True)

        self.assertEqual(0, code, "\n".join(lines))
        self.assertIn(ri.LIMIT_NOTE, lines,
                      "the check passed without saying what it cannot establish")
        self.assertIn("cannot prove a person read it", ri.LIMIT_NOTE)

    def test_the_refusal_for_a_range_that_is_not_a_span_reaches_the_output(self):
        code, lines = ri.check_sha("repo", SHA, comments(since_release="v4.0.0"), AUTHOR,
                                   releases=[LATEST, OLDER], ancestor_for=lambda _r: True)

        self.assertEqual(1, code, "\n".join(lines))
        self.assertTrue(any("does not end at the candidate" in line for line in lines),
                        "the refusal does not say the range does not end at the candidate")

    def test_a_record_with_no_range_fails_the_publish_check(self):
        code, lines = ri.check_sha("repo", SHA, comments(), AUTHOR,
                                   releases=[LATEST, OLDER], ancestor_for=lambda _r: True)

        self.assertEqual(1, code, "\n".join(lines))
        self.assertTrue(any("does not name the range" in line for line in lines), "\n".join(lines))

    def test_the_check_still_refuses_when_there_is_no_independent_record(self):
        code, lines = ri.check_sha("repo", SHA, [record_comment(1, block())], AUTHOR,
                                   releases=[LATEST, OLDER], ancestor_for=lambda _r: True)

        self.assertEqual(1, code, "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
