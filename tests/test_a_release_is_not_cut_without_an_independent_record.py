# -*- coding: utf-8 -*-
"""A release is not cut without an independent record, and going around is caught.

Main's decision of 01:23 on 28 December, in his shape: the condition is on
publishing a release, on the exact full SHA being published - not a flag on a
pull request and not a list of files that guesses what counts as a release.

Three things are held here, and each one is the answer to "how do you know":

  * the publish job refuses when the SHA carries no independent record, and its
    message names the SHA and what is missing;
  * the same question asked of every published release catches one that was
    made around the workflow - from the interface, or by a tag;
  * both the publish job and the audit call the same tool, so they cannot drift
    into disagreeing about what counts.
"""
import io
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys
sys.path.insert(0, os.path.join(ROOT, "tools"))

import release_independence as ri  # noqa: E402

SHA = "fefc4c263acf057c8496bde4db0d4919d4511343"
OTHER = "0123456789abcdef0123456789abcdef01234567"


def comment(number, **block):
    record = {"schema": "subflow.verdict/v1", "pr": 1, "layer": "code",
              "verdict": "approve", "issuer": "aasememam7800",
              "issued_at": "2026-12-28T00:00:00Z", "head_sha": SHA,
              "base_sha": OTHER, "scope": "s", "evidence": ["e"], "not_tested": ["n"]}
    record.update(block)
    return {"id": number,
            "body": "The record.\n\n<!-- subflow-verdict v1\n%s\n-->\n" % ri.json.dumps(record)}


class TheReleaseRefusesWithoutAnIndependentRecord(unittest.TestCase):
    def test_a_record_that_declares_no_review_is_refused_by_name(self):
        ok, message = ri.verdict(ri.records([comment(11)]), SHA)
        self.assertFalse(ok)
        self.assertIn(SHA, message, "the refusal does not name the SHA: %s" % message)
        self.assertIn("none declares an independent review", message)

    def test_a_sha_with_no_record_at_all_is_refused_by_name(self):
        ok, message = ri.verdict(ri.records([]), SHA)
        self.assertFalse(ok)
        self.assertIn(SHA, message)
        self.assertIn("no verdict record at all", message)

    def test_a_record_on_another_sha_does_not_count(self):
        ok, message = ri.verdict(
            ri.records([comment(12, head_sha=OTHER,
                                dual_coverage={"same_person": False,
                                               "rests_on": "independent review comment 5",
                                               "reviewer": "reviewer-a",
                                               "head_sha": OTHER})]), SHA)
        self.assertFalse(ok)
        self.assertIn(SHA, message)

    def test_a_rejected_record_does_not_count(self):
        ok, message = ri.verdict(
            ri.records([comment(13, verdict="reject",
                                dual_coverage={"same_person": False,
                                               "rests_on": "independent review comment 5",
                                               "reviewer": "reviewer-a",
                                               "head_sha": SHA})]), SHA)
        self.assertFalse(ok)
        self.assertIn("none of them approves it", message)

    def test_an_independent_record_on_the_sha_passes_and_names_both(self):
        ok, message = ri.verdict(
            ri.records([comment(14, dual_coverage={"same_person": False,
                                                   "rests_on": "independent review comment 9",
                                                   "reviewer": "reviewer-a",
                                                   "head_sha": SHA})]), SHA)
        self.assertTrue(ok, message)
        self.assertIn(SHA, message)
        self.assertIn("14", message)
        self.assertIn("reviewer-a", message)


class TheAuditCatchesAReleaseMadeAroundTheWorkflow(unittest.TestCase):
    def test_a_release_with_no_record_is_named_with_its_tag_and_sha(self):
        releases = [{"tag": "v4.1.0", "sha": SHA}]
        problems = ri.audit(releases, lambda sha: [])
        self.assertEqual(1, len(problems))
        self.assertIn("v4.1.0", problems[0])
        self.assertIn(SHA, problems[0])

    def test_a_release_with_an_independent_record_is_clean(self):
        releases = [{"tag": "v4.1.0", "sha": SHA}]
        comments = [comment(15, dual_coverage={"same_person": False,
                                               "rests_on": "independent review comment 9",
                                               "reviewer": "reviewer-a",
                                               "head_sha": SHA})]
        self.assertEqual([], ri.audit(releases, lambda sha: comments))

    def test_one_bad_release_among_good_ones_is_the_only_problem(self):
        good = [comment(16, dual_coverage={"same_person": False,
                                           "rests_on": "independent review comment 9",
                                           "reviewer": "reviewer-a",
                                           "head_sha": SHA})]
        releases = [{"tag": "v4.0.0", "sha": SHA}, {"tag": "v4.1.0", "sha": OTHER}]
        problems = ri.audit(releases, lambda sha: good if sha == SHA else [])
        self.assertEqual(1, len(problems))
        self.assertIn("v4.1.0", problems[0])
        self.assertNotIn("v4.0.0", problems[0])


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
