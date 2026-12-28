# -*- coding: utf-8 -*-
"""تشغيل التعليق ما بيكتبش صف على الـhead.

الصف اللي بيتسجل من غير تشغيل هو `skipped`، وGitHub بيعدّه زي success، فتعليق
واحد على head مرفوض كان بيخلي الرفض ما يمنعش الدمج. الحل مش إن الصف يبقى صادق،
الحل إنه ما يتولدش: الـjobs اللي اسمها `verdict/code` و`verdict/readiness` ما
بقتش معرّفة في الملف اللي بيشتغل على التعليق، والملف ده بيعمل حاجة واحدة -
بيطلب إعادة تشغيل التشغيل اللي بيقرر.

الحالات دي بتقرا الملفين، فبتقول الحقيقة عن الشكل مش عن تشغيل حقيقي. الدليل
الحي هو head مرفوض بيتعلّق عليه وما بيتغيّرش حكمه، وده بيتقاس على GitHub مش هنا.
"""
import os
import unittest

import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(HERE, ".github", "workflows")
VERDICT = os.path.join(WORKFLOWS, "verdict-gate.yml")
COMMENT = os.path.join(WORKFLOWS, "verdict-gate-comment.yml")
ROWS = ("verdict/code", "verdict/readiness")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def triggers(document):
    return list((document.get(True) or document.get("on") or {}).keys())


def job_rows(document):
    """كل الأسماء اللي الـjobs بتنشرها كـcheck: الاسم الظاهر مش المفتاح."""
    found = set()
    for key, job in (document.get("jobs") or {}).items():
        found.add(key)
        name = (job or {}).get("name")
        if isinstance(name, str):
            found.add(name)
    return found


class ACommentRunWritesNoVerdictRow(unittest.TestCase):

    def test_the_comment_workflow_defines_no_verdict_row(self):
        """مفيش job اسمه verdict/code أو verdict/readiness في ملف التعليق."""
        rows = job_rows(load(COMMENT))
        for row in ROWS:
            self.assertNotIn(row, rows,
                             "the comment workflow defines %r, so a comment would "
                             "write a newer row for it" % row)

    def test_the_verdict_workflow_no_longer_runs_on_a_comment(self):
        """التعليق ما بقاش trigger للملف اللي فيه الصفوف."""
        self.assertNotIn("issue_comment", triggers(load(VERDICT)),
                         "the verdict workflow still starts on a comment, so its "
                         "reporting jobs record a skipped row on the head")

    def test_the_comment_workflow_asks_for_a_rerun_and_does_nothing_else(self):
        document = load(COMMENT)
        self.assertEqual(["issue_comment"], triggers(document),
                         "the comment workflow carries triggers that are not a comment")
        self.assertEqual(["request-rerun"], list(document["jobs"]),
                         "the comment workflow has more than the one job that asks "
                         "for a re-run")
        text = open(COMMENT, encoding="utf-8").read()
        self.assertIn('gh api -X POST "repos/$GITHUB_REPOSITORY/actions/runs/$run_id/rerun"',
                      text,
                      "the comment workflow does not post a re-run request; a "
                      "filename or a job name containing 'rerun' is not the call")
        self.assertIn("actions: write", text,
                      "the comment workflow cannot ask GitHub to re-run anything")

    def test_the_verdict_file_keeps_the_guard_against_a_comment_row(self):
        """الحارس القديم يفضل، حتى لو بقى ميت، عشان trigger جديد ما يرجّعش الصف."""
        text = open(VERDICT, encoding="utf-8").read()
        guards = text.count("always() && github.event_name != 'issue_comment'")
        self.assertEqual(3, guards,
                         "the three reporting jobs (code, readiness, crashed) no "
                         "longer carry the guard that keeps a comment from writing "
                         "a row")
        self.assertIn("github.event_name != 'issue_comment' || "
                      "github.event.issue.pull_request != null", text,
                      "the verdict job lost its own guard as well")


if __name__ == "__main__":
    unittest.main()
