# -*- coding: utf-8 -*-
"""A release is not cut without an independent record, and going around is caught.

Aasem's policy of 28 December, in his shape: the condition is on publishing a
release, on the exact full SHA being published - not a flag on a pull request
and not a list of files that guesses what counts as a release.

The decision of 01:23 that put this requirement here instead of on the merge gate
was cancelled the same day: the gate asks it again, on the head being merged, and
this check stays on top rather than instead.

The rule is not written here a second time. The release check calls
`verdict_record.independence_problem`, which is the function the merge gate calls,
with the same context the gate built: the comments the pull request
carries, what each of them is, and the author of the change. A second, weaker
copy of the rule accepted a record that says "rests on review comment PENDING",
which is exactly the shape the check exists to refuse.

Three things are held here, and each one is the answer to "how do you know":

  * the publish job refuses when the SHA carries no independent record, and its
    message names the SHA and what is missing;
  * the same question asked of every published release catches one that was
    made around the workflow - from the interface, or by a tag;
  * both the publish job and the audit call the same tool, so they cannot drift
    into disagreeing about what counts.
"""
import io
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import release_independence as ri  # noqa: E402

SHA = "fefc4c263acf057c8496bde4db0d4919d4511343"
OTHER = "0123456789abcdef0123456789abcdef01234567"
AUTHOR = "aasememam7800"
SIGNATURE = u"\u2014 role: independent-reviewer-B, agent: agent-01REVIEW, written by his assistant"


def block(**fields):
    record = {"schema": "subflow.verdict/v1", "pr": 1, "layer": "code",
              "verdict": "approve", "issuer": "aasememam7800",
              "issued_at": "2026-12-28T00:00:00Z", "head_sha": SHA,
              "base_sha": OTHER, "scope": "s", "evidence": ["e"], "not_tested": ["n"]}
    record.update(fields)
    return record


def comment(number, record=None, login=AUTHOR, text=""):
    body = text or "The record.\n\n<!-- subflow-verdict v1\n%s\n-->\n" % ri.json.dumps(record or block())
    return {"id": number, "body": body, "user": {"login": login}}


def review(number, head=SHA, signature=SIGNATURE):
    """The review comment a record cites: a block on the head, and a signature."""
    return comment(number, block(head_sha=head, layer="code",
                                 dual_coverage={"same_person": False,
                                                "rests_on": "independent review comment PENDING",
                                                "reviewer": "reviewer-a",
                                                "head_sha": head}),
                   login="reviewer-a",
                   text="<!-- subflow-verdict v1\n%s\n-->\n\nThe independent review.\n\n%s"
                        % (ri.json.dumps(block(head_sha=head)), signature))


def declaring(number, rests_on, reviewer="reviewer-a", head=SHA):
    return comment(number, block(dual_coverage={"same_person": False,
                                                "rests_on": rests_on,
                                                "reviewer": reviewer,
                                                "head_sha": head}))


class TheReleaseRefusesWithoutAnIndependentRecord(unittest.TestCase):
    def test_a_record_that_declares_no_review_is_refused_by_name(self):
        ok, message = ri.verdict(ri.records([comment(11)]), SHA)
        self.assertFalse(ok)
        self.assertIn(SHA, message, "the refusal does not name the SHA: %s" % message)
        self.assertIn("no independent record on this head", message)

    def test_a_citation_that_names_no_comment_is_refused(self):
        """The real shape: the reviewer's own record said "rests on review comment PENDING"."""
        ok, message = ri.verdict(
            ri.records([declaring(12, "independent review comment PENDING")]), SHA)
        self.assertFalse(ok, "a citation that names no comment passed: %s" % message)
        self.assertIn(SHA, message)

    def test_a_citation_to_a_comment_that_does_not_exist_is_refused(self):
        ok, message = ri.verdict(
            ri.records([declaring(13, "independent review comment 987654321")]), SHA)
        self.assertFalse(ok, "a citation to a comment that is not here passed: %s" % message)
        self.assertIn("cites no comment on this pull request", message)

    def test_a_review_bound_to_another_head_is_refused(self):
        """The rule the merge gate used to hold, asked where it lives now."""
        found = ri.records([declaring(14, "independent review comment 9"),
                            review(9, head=OTHER)])
        ok, message = ri.verdict(found, SHA)
        self.assertFalse(ok, "a review of another head passed: %s" % message)
        self.assertIn(SHA, message)

    def test_a_review_signed_by_the_author_is_refused(self):
        found = ri.records([declaring(15, "independent review comment 9"),
                            review(9, signature=u"\u2014 Aasem Emam, written by his assistant")])
        ok, message = ri.verdict(found, SHA)
        self.assertFalse(ok, "a review signed by the author's own name passed: %s" % message)

    def test_a_sha_with_no_record_at_all_is_refused_by_name(self):
        ok, message = ri.verdict(ri.records([]), SHA)
        self.assertFalse(ok)
        self.assertIn(SHA, message)
        self.assertIn("no verdict record at all", message)

    def test_a_record_on_another_sha_does_not_count(self):
        ok, message = ri.verdict(
            ri.records([declaring(16, "independent review comment 9", head=OTHER)]), SHA)
        self.assertFalse(ok)
        self.assertIn(SHA, message)

    def test_a_rejected_record_does_not_count(self):
        ok, message = ri.verdict(
            ri.records([comment(17, block(verdict="reject",
                                          dual_coverage={"same_person": False,
                                                         "rests_on": "independent review comment 9",
                                                         "reviewer": "reviewer-a",
                                                         "head_sha": SHA}))]), SHA)
        self.assertFalse(ok)
        self.assertIn("none of them approves it", message)

    def test_the_author_comes_from_the_pull_request(self):
        """The rule turns on the author, so the author has to reach it.

        Asked of the rule itself, on a record whose cited review is a real
        standalone review: then the only reason left to refuse it is the author,
        which is what this case measures.
        """
        found = ri.records([declaring(21, "independent review comment 9",
                                      reviewer="aasememam7800 (independent reviewer B)"),
                            review(9)])
        context = ri._context(found, SHA, AUTHOR)
        context["comment_id"] = 21
        problem = ri.vr.independence_problem(found[0]["record"], context)
        self.assertIsNotNone(problem, "a record naming the pull request's own author with a "
                                      "role beside the login passed: the author never "
                                      "reached the rule")
        self.assertIn("the author's own", problem)

    def test_the_comment_set_comes_from_the_pull_request(self):
        """A citation has to name a comment this pull request actually carries."""
        found = ri.records([declaring(22, "independent review comment 987654321")])
        ok, message = ri.verdict(found, SHA, AUTHOR)
        self.assertFalse(ok, "a record citing a comment that is not on the pull request passed: "
                             "the comment set never reached the rule")
        self.assertIn("cites no comment on this pull request", message)

    def test_an_independent_record_on_the_sha_passes_and_names_both(self):
        ok, message = ri.verdict(
            ri.records([declaring(18, "independent review comment 9"), review(9)]), SHA)
        self.assertTrue(ok, message)
        self.assertIn(SHA, message)
        self.assertIn("18", message)
        self.assertIn("reviewer-a", message)


class TheWholeSetIsJudgedAndNotOneRecordAtATime(unittest.TestCase):
    """Measured on the real comments of the head #672 merged.

    The group path accepted a record that cites a review on the same head while
    the cited comment's own declaration cites "review comment PENDING" - a link
    to nothing. One step of verification asked whether the link exists and never
    whether what it points at holds up. The real comments are in
    `tests/fixtures/pr672-comments.json`, ids and bodies as the API returned
    them.
    """

    def real(self):
        with io.open(os.path.join(ROOT, "tests", "fixtures", "pr672-comments.json"),
                     encoding="utf-8") as handle:
            return json.load(handle)

    def test_the_real_set_is_refused_and_the_chain_is_named(self):
        comments = self.real()
        head = "037ae6f0d3df5fa253c5123dbd138730012e2558"
        ok, message = ri.verdict(ri.records(comments), head, AUTHOR)
        self.assertFalse(ok, "the real set passed although its review cites a placeholder: %s" % message)
        self.assertIn(head, message)
        self.assertIn("does not stand on its own", message)
        self.assertIn("review comment PENDING", message)

    def test_the_same_record_alone_is_refused_for_its_own_reason(self):
        """Alone, its citation is not in the set at all - a different named reason."""
        comments = [c for c in self.real() if c["id"] == 8135063089]
        head = "037ae6f0d3df5fa253c5123dbd138730012e2558"
        ok, message = ri.verdict(ri.records(comments), head, AUTHOR)
        self.assertFalse(ok)
        self.assertIn("cites no comment on this pull request", message)


class TheGateChecksTheChainToo(unittest.TestCase):
    """One rule, asked in both places: the merge gate and the release path.

    Main's decision on #674: the gate verifies the citation in turn, with the
    same check the release path uses - no second copy. The reference case is
    record `8135063089`, which rests on a review whose own declaration says
    "review comment PENDING": the link exists and what it points at does not.
    """

    def real(self):
        with io.open(os.path.join(ROOT, "tests", "fixtures", "pr672-comments.json"),
                     encoding="utf-8") as handle:
            return json.load(handle)

    def gate_context(self, comments, record_id):
        return {"head_sha": "037ae6f0d3df5fa253c5123dbd138730012e2558",
                "comment_ids": set(c["id"] for c in comments),
                "comments_by_id": dict((c["id"], {"body": c["body"],
                                                  "author": (c.get("user") or {}).get("login", "")})
                                       for c in comments),
                "comment_id": record_id,
                "author": AUTHOR}

    def test_the_gate_refuses_a_record_that_rests_on_a_placeholder(self):
        comments = self.real()
        target = [c for c in comments if c["id"] == 8135063089][0]
        record = json.loads(re.search(r"<!-- subflow-verdict v1\n(.*?)\n-->",
                                      target["body"], re.S).group(1))
        problem = ri.vr.independence_problem(record, self.gate_context(comments, 8135063089))
        self.assertIsNotNone(problem, "the gate accepted a record whose review cites a placeholder")
        self.assertIn("does not stand on its own", problem)
        self.assertIn("PENDING", problem)

    def test_the_gate_accepts_a_record_that_rests_on_a_real_review(self):
        """The same rule, the other way: a standalone review passes."""
        comments = self.real()
        context = self.gate_context(comments, 8135063089)
        standalone = json.loads(re.search(r"<!-- subflow-verdict v1\n(.*?)\n-->",
                                          comments[1]["body"], re.S).group(1))
        standalone.pop("dual_coverage", None)
        context["comments_by_id"][8135059379] = {
            "body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe review.\n\n%s"
                    % (ri.json.dumps(standalone), SIGNATURE),
            "author": "reviewer-a"}
        record = json.loads(re.search(r"<!-- subflow-verdict v1\n(.*?)\n-->",
                                      comments[2]["body"], re.S).group(1))
        self.assertIsNone(ri.vr.independence_problem(record, context),
                          "a record resting on a standalone review was refused")


class TheAuditCatchesAReleaseMadeAroundTheWorkflow(unittest.TestCase):
    def test_a_release_with_no_record_is_named_with_its_tag_and_sha(self):
        problems = ri.audit([{"tag": "v4.1.0", "sha": SHA}], lambda sha: [])
        self.assertEqual(1, len(problems))
        self.assertIn("v4.1.0", problems[0])
        self.assertIn(SHA, problems[0])

    def test_a_release_with_an_independent_record_is_clean(self):
        comments = [declaring(19, "independent review comment 9"), review(9)]
        self.assertEqual([], ri.audit([{"tag": "v4.1.0", "sha": SHA}], lambda sha: comments))

    def test_one_bad_release_among_good_ones_is_the_only_problem(self):
        good = [declaring(20, "independent review comment 9"), review(9)]
        problems = ri.audit([{"tag": "v4.0.0", "sha": SHA}, {"tag": "v4.1.0", "sha": OTHER}],
                            lambda sha: good if sha == SHA else [])
        self.assertEqual(1, len(problems))
        self.assertIn("v4.1.0", problems[0])
        self.assertNotIn("v4.0.0", problems[0])


class TheAuditKnowsWhatItCouldNotCheck(unittest.TestCase):
    """A green audit that lists a release as unchecked must say so in the same line."""

    PRE = {"tag": "v4.0.0", "sha": SHA, "published_at": "2026-12-18T21:05:13Z"}
    POST = {"tag": "v4.1.0", "sha": OTHER, "published_at": "2026-12-28T09:00:00Z"}

    def evidence(self, comments, pulls=1):
        return lambda sha: {"comments": comments, "author": "author-a", "pulls": pulls}

    def test_a_release_after_the_cutoff_with_no_record_fails(self):
        result = ri.partition([self.POST], self.evidence([]))
        self.assertEqual(1, len(result.problems))
        self.assertIn("v4.1.0", result.problems[0])
        self.assertEqual([], result.pre_record)

    def test_a_release_before_the_cutoff_is_listed_by_tag_sha_and_date(self):
        result = ri.partition([self.PRE], self.evidence([]))
        self.assertEqual([], result.problems, "a release older than the requirement failed")
        self.assertEqual(1, len(result.pre_record))
        item = result.pre_record[0]
        self.assertEqual("v4.0.0", item["tag"])
        self.assertEqual(SHA, item["sha"])
        self.assertEqual("2026-12-18T21:05:13Z", item["published_at"])

    def test_the_success_line_carries_both_counts(self):
        line = ri.summary(2, ri.Audit([], [dict(self.PRE)]))
        self.assertIn("1 published release(s) checked", line)
        self.assertIn("1 listed as pre-record and not checked", line)

    def test_a_release_whose_date_cannot_be_read_is_checked_not_excused(self):
        result = ri.partition([{"tag": "v4.2.0", "sha": SHA, "published_at": ""}],
                              self.evidence([]))
        self.assertEqual(1, len(result.problems), "an unreadable date excused the release")
        self.assertEqual([], result.pre_record)

    def test_a_commit_with_no_pull_request_is_named_as_that(self):
        result = ri.partition([self.POST], self.evidence([], pulls=0))
        self.assertEqual(1, len(result.problems))
        self.assertIn("not carried by any pull request", result.problems[0])
        self.assertNotIn("no verdict record at all", result.problems[0])

    def test_the_cutoff_is_defended_next_to_the_number(self):
        with io.open(os.path.join(ROOT, "tools", "release_independence.py"),
                     encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("RECORD_REQUIRED_FROM", source)
        self.assertIn("d2ecd47", source, "the cutoff does not say what establishes it")


class TheRuleIsTheGateSRule(unittest.TestCase):
    """A second copy of a rule is a second rule, and the weaker one wins."""

    def test_the_release_check_calls_the_gates_own_function(self):
        with io.open(os.path.join(ROOT, "tools", "release_independence.py"),
                     encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("import verdict_record", source,
                      "the release check does not import the gate's own rule")
        self.assertIn("independence_problem", source,
                      "the release check does not call independence_problem")


class BothPlacesAskTheSameQuestion(unittest.TestCase):
    """A workflow that stops calling the tool is a workflow that stopped checking."""

    def read(self, rel):
        with io.open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
            return handle.read()

    def test_the_publish_job_runs_the_check_on_the_sha_it_publishes(self):
        workflow = self.read(".github/workflows/publish-installer.yml")
        self.assertIn("check-independence.sh", workflow,
                      "the publish job no longer checks independence")
        step = self.read("tools/publish_steps/check-independence.sh")
        self.assertIn("release_independence.py", step)
        self.assertIn("--sha", step)

    def test_the_audit_runs_the_same_tool_over_every_published_release(self):
        workflow = self.read(".github/workflows/release-independence-audit.yml")
        self.assertIn("release_independence.py", workflow)
        self.assertIn("--audit", workflow)


if __name__ == "__main__":
    unittest.main()
