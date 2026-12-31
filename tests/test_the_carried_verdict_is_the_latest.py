# -*- coding: utf-8 -*-
"""الحكم اللي بيتنقل هو آخر حكم خلص، مش آخر صف في مصفوفة الـAPI.

`verdict-on-merge` بيقرا شيكات الـhead اللي ادمج. الـAPI بيرجّع محاولة لكل
صف، فصفين بنفس الاسم معناهم حكمين. اختيار «آخر صف» بيخلّي اللي يعدّي يتوقف
على ترتيب المصفوفة، والترتيب مش الزمن - والشيك اللي موجود عشان يمنع حكم
قديم يعدّي بيبقى هو اللي بيقرا القديم.
"""
import io
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import carried_verdict  # noqa: E402


def run(identifier, conclusion, completed):
    return {"id": identifier, "name": "verdict/code",
            "conclusion": conclusion, "completed_at": completed}


class TheLatestCompletedWins(unittest.TestCase):
    def test_a_failure_then_a_later_success_carries_the_success(self):
        payload = {"check_runs": [run(1, "failure", "2026-12-26T00:10:00Z"),
                                  run(2, "success", "2026-12-26T00:20:00Z")]}
        self.assertEqual(("success", 2, "2026-12-26T00:20:00Z"),
                         carried_verdict.latest(payload["check_runs"], "verdict/code"))

    def test_a_success_then_a_later_failure_carries_the_failure(self):
        payload = {"check_runs": [run(1, "success", "2026-12-26T00:10:00Z"),
                                  run(2, "failure", "2026-12-26T00:20:00Z")]}
        self.assertEqual(("failure", 2, "2026-12-26T00:20:00Z"),
                         carried_verdict.latest(payload["check_runs"], "verdict/code"))

    def test_the_order_in_the_array_does_not_decide(self):
        """نفس الحكمين بترتيب مقلوب: نفس الإجابة."""
        early = run(1, "failure", "2026-12-26T00:10:00Z")
        late = run(2, "success", "2026-12-26T00:20:00Z")
        self.assertEqual(carried_verdict.latest([early, late], "verdict/code"),
                         carried_verdict.latest([late, early], "verdict/code"))

    def test_a_row_that_never_completed_is_not_evidence(self):
        payload = {"check_runs": [run(1, "success", "2026-12-26T00:10:00Z"),
                                  {"id": 2, "name": "verdict/code", "conclusion": None,
                                   "completed_at": None}]}
        self.assertEqual(("success", 1, "2026-12-26T00:10:00Z"),
                         carried_verdict.latest(payload["check_runs"], "verdict/code"))

    def test_no_row_for_that_name_is_none(self):
        payload = {"check_runs": [run(1, "success", "2026-12-26T00:10:00Z")]}
        self.assertEqual(("none", None, None),
                         carried_verdict.latest(payload["check_runs"], "verdict/readiness"))

    def test_the_command_prints_the_id_it_read(self):
        payload = {"check_runs": [run(7, "failure", "2026-12-26T00:10:00Z"),
                                  run(9, "success", "2026-12-26T00:20:00Z")]}
        path = os.path.join(ROOT, "tests", "_carried_payload.json")
        with io.open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        try:
            import contextlib
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                carried_verdict.main(["--name", "verdict/code", "--payload", path])
            self.assertEqual("success 9 2026-12-26T00:20:00Z", out.getvalue().strip())
        finally:
            os.remove(path)


class ASkippedRowIsNotAVerdict(unittest.TestCase):
    """صف محجوز على نفس الـcommit مش حكم - وهو اللي بيلخبط القراءة.

    البوابة القديمة بتسيب صفوف محجوزة على main: تشغيل تعليق بيخلّي الجوبين
    محجوزين، فبقى على الـmerge commit صف نجاح من الوركفلو الجديد وصف محجوز
    أحدث منه من القديم. اللي بياخد «آخر صف» بياخد المحجوز، واللي بياخد آخر
    حكم اتقال فعلًا بياخد النجاح.
    """

    def test_the_newer_skipped_row_does_not_beat_the_success(self):
        rows = [{"id": 1, "name": "verdict/code", "conclusion": "success",
                 "completed_at": "2026-12-26T01:18:24Z"},
                {"id": 2, "name": "verdict/code", "conclusion": "skipped",
                 "completed_at": "2026-12-26T01:19:59Z"}]
        self.assertEqual(("success", 1, "2026-12-26T01:18:24Z"),
                         carried_verdict.latest(rows, "verdict/code"))

    def test_a_skipped_row_alone_is_no_evidence(self):
        rows = [{"id": 2, "name": "verdict/code", "conclusion": "skipped",
                 "completed_at": "2026-12-26T01:19:59Z"}]
        self.assertEqual(("none", None, None), carried_verdict.latest(rows, "verdict/code"))

    def test_the_latest_real_verdict_still_wins_among_its_own(self):
        rows = [{"id": 1, "name": "verdict/readiness", "conclusion": "failure",
                 "completed_at": "2026-12-26T01:10:00Z"},
                {"id": 2, "name": "verdict/readiness", "conclusion": "skipped",
                 "completed_at": "2026-12-26T01:15:00Z"},
                {"id": 3, "name": "verdict/readiness", "conclusion": "success",
                 "completed_at": "2026-12-26T01:20:00Z"}]
        self.assertEqual("success", carried_verdict.latest(rows, "verdict/readiness")[0])


class TheWorkflowAsksThatQuestion(unittest.TestCase):
    def test_the_workflow_uses_the_tool_rather_than_the_last_row(self):
        path = os.path.join(ROOT, ".github", "workflows", "verdict-on-merge.yml")
        text = io.open(path, encoding="utf-8").read()
        self.assertIn("tools/carried_verdict.py", text,
                      "the workflow must ask for the latest completed verdict")
        self.assertNotIn("| last", text,
                         "taking the last row of the API array is the defect")


if __name__ == "__main__":
    unittest.main()


class TheCarryCopiesARecordNotAConclusion(unittest.TestCase):
    """اللي بيتنقل هو الـid اللي القرار سمّاه، مش كلمة `pass`.

    `pass` بيقول إن حاجة حكمت. الـid بيقول أنهي ريكورد حكم، واللي بيقرا يقدر
    يروح يشوفه. والفرق مش شكلي: على #871 و#872 كان اللي بيتنقل حكم أخضر
    وموضوعه بلوك الكاتب.
    """

    HEAD = "b" * 40

    def artifacts(self, *names):
        return [{"id": index, "name": name, "expired": False,
                 "created_at": "2026-12-31T18:%02d:00Z" % index}
                for index, name in enumerate(names, start=1)]

    def test_the_artifact_named_for_this_head_is_the_one_picked(self):
        picked = carried_verdict.artifact_for(
            self.artifacts("verdict-decision-%s-1-1" % self.HEAD,
                           "verdict-decision-%s-1-1" % ("c" * 40)),
            self.HEAD)
        self.assertEqual("verdict-decision-%s-1-1" % self.HEAD, picked["name"])

    def test_an_expired_artifact_is_not_evidence(self):
        artifacts = [{"id": 1, "name": "verdict-decision-%s-9-1" % self.HEAD,
                      "expired": True, "created_at": "2026-12-31T18:00:00Z"}]
        self.assertIsNone(carried_verdict.artifact_for(artifacts, self.HEAD))

    def test_no_artifact_for_this_head_carries_nothing(self):
        artifacts = self.artifacts("verdict-decision-%s-1-1" % ("c" * 40))
        self.assertIsNone(carried_verdict.artifact_for(artifacts, self.HEAD))

    def test_the_selected_record_is_what_is_read(self):
        decision = {"layers": {"code": {"passed": True, "verdict": "approve",
                                        "selected": {"comment_id": 8262340968,
                                                     "role": "reviewer"}}}}
        self.assertEqual({"comment_id": 8262340968, "role": "reviewer",
                          "verdict": "approve"},
                         carried_verdict.counted(decision))

    def test_a_decision_that_names_no_record_carries_nothing(self):
        decision = {"layers": {"code": {"passed": False, "reason": "..."}}}
        self.assertIsNone(carried_verdict.counted(decision))

    def _run(self, argv):
        out, sys.stdout = sys.stdout, io.StringIO()
        try:
            code = carried_verdict.main(argv)
            return code, sys.stdout.getvalue()
        finally:
            sys.stdout = out

    def test_a_missing_artifact_exits_non_zero_and_says_so(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            artifacts = os.path.join(folder, "artifacts.json")
            with open(artifacts, "w", encoding="utf-8") as handle:
                json.dump({"artifacts": []}, handle)
            code, printed = self._run(["--name", "verdict/code",
                                       "--artifacts", artifacts,
                                       "--decision", artifacts,
                                       "--head", self.HEAD])
        self.assertEqual(1, code, printed)
        self.assertIn("nothing:", printed)
        self.assertNotIn("pass", printed)

    def test_the_counted_line_names_the_record_and_the_head(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            artifacts = os.path.join(folder, "artifacts.json")
            decision = os.path.join(folder, "verdict-decision.json")
            with open(artifacts, "w", encoding="utf-8") as handle:
                json.dump({"artifacts": [
                    {"id": 1, "expired": False,
                     "name": "verdict-decision-%s-5-1" % self.HEAD,
                     "created_at": "2026-12-31T18:00:00Z"}]}, handle)
            with open(decision, "w", encoding="utf-8") as handle:
                json.dump({"layers": {"code": {"selected": {
                    "comment_id": 8262340968, "role": "reviewer"}}}}, handle)
            code, printed = self._run(["--name", "verdict/code",
                                       "--artifacts", artifacts,
                                       "--decision", decision,
                                       "--head", self.HEAD])
        self.assertEqual(0, code, printed)
        self.assertEqual("counted 8262340968 role reviewer on %s\n" % self.HEAD, printed)


class TheArtifactIsPickedByHead(unittest.TestCase):
    """`pick_decision_artifact` بيختار بالـhead، والمنتهي مش دليل."""

    HEAD = "d" * 40

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import pick_decision_artifact
        self.picker = pick_decision_artifact

    def test_the_newest_for_this_head_wins(self):
        listing = [{"id": 1, "name": "verdict-decision-%s-1-1" % self.HEAD,
                    "created_at": "2026-12-31T18:00:00Z"},
                   {"id": 2, "name": "verdict-decision-%s-1-2" % self.HEAD,
                    "created_at": "2026-12-31T18:10:00Z"},
                   {"id": 3, "name": "verdict-decision-%s-1-1" % ("e" * 40),
                    "created_at": "2026-12-31T19:00:00Z"}]
        self.assertEqual(2, self.picker.pick(listing, self.HEAD)["id"])

    def test_another_heads_artifact_is_not_this_heads(self):
        listing = [{"id": 3, "name": "verdict-decision-%s-1-1" % ("e" * 40),
                    "created_at": "2026-12-31T19:00:00Z"}]
        self.assertIsNone(self.picker.pick(listing, self.HEAD))

    def test_an_expired_artifact_is_not_evidence(self):
        listing = [{"id": 4, "name": "verdict-decision-%s-1-1" % self.HEAD,
                    "expired": True, "created_at": "2026-12-31T19:00:00Z"}]
        self.assertIsNone(self.picker.pick(listing, self.HEAD))


class EveryWorkflowInvocationParses(unittest.TestCase):
    """كل نداء للأداة في أي وركفلو لازم يعدّي على المحلّل.

    على #877 نُشرت الأداة، وكل الحالات عدّت، وتشغيلين على GitHub وقعوا على
    `error: the following arguments are required: --name` - لأن الحالات كانت
    بتنادي الدوال وما بتناديش سطر الأوامر. الحالة دي بتقرا النداءات من ملفات
    الوركفلو نفسها، فوركفلو جديد بعلم غلط بيفشل هنا بدل ما يفشل على main.
    """

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    TOOL = "tools/carried_verdict.py"

    def invocations(self):
        """(ملف, سطر, argv) لكل نداء في .github/workflows."""
        import glob
        import shlex
        found = []
        for path in sorted(glob.glob(os.path.join(self.ROOT, ".github", "workflows", "*.yml"))):
            with open(path, encoding="utf-8") as handle:
                raw = handle.read().replace("\\\n", " ")
            for number, line in enumerate(raw.splitlines(), start=1):
                if self.TOOL not in line:
                    continue
                tail = line.split(self.TOOL, 1)[1]
                if not tail.strip():
                    # سطر في sparse-checkout: اسم الملف لوحده، مش نداء.
                    continue
                # اللي بعد الأداة في السطر: الأعلام، وبعدها ممكن قوس أو أنبوب.
                # متغيّر الشِل بيتحوّل لحرف واحد قبل التقطيع، لأن `"$HEAD"`
                # قوسين بيتقطّعوا عند أول قوس فالسطر يبان ناقص علم.
                tail = re.sub(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?", "x", tail)
                # إعادة التوجيه و`|| true` مش أعلام: بتتشال قبل التقطيع، وإلا
                # `2>/dev/null` بيتقطّع عند `>` ويسيب رقم كأنه positional.
                tail = re.sub(r"\d?>\s*\S+", " ", tail)
                tail = re.sub(r"\|\|.*$", " ", tail)
                for stop in (')"', "|", ">"):
                    if stop in tail:
                        tail = tail.split(stop, 1)[0]
                try:
                    argv = shlex.split(tail)
                except ValueError:
                    argv = tail.split()
                found.append((os.path.basename(path), number, argv))
        return found

    def test_the_invocations_were_found_at_all(self):
        found = self.invocations()
        self.assertTrue(found, "no carried_verdict.py invocation was found in any workflow")

    def test_every_invocation_parses(self):
        problems = []
        for name, number, argv in self.invocations():
            try:
                carried_verdict.build_parser().parse_args(argv)
            except SystemExit as error:
                problems.append("%s:%d %s -> %s" % (name, number, " ".join(argv), error))
        self.assertEqual([], problems, "a workflow invokes the tool in a way it refuses")

    def test_the_parser_refuses_an_invocation_with_no_name(self):
        """والحالة دي هي اللي كانت ناقصة: `--name` مطلوب فعلًا."""
        with self.assertRaises(SystemExit):
            carried_verdict.build_parser().parse_args(["--head", "a" * 40])


class TheArtifactIsLookedForInTheRightRun(unittest.TestCase):
    """الـartifact بيتلاقى من التشغيل اللي عمل الفحص، مش من آخر مية في الريبو.

    القائمة العامة فيها 19123 artifact على الريبو ده، فـ`per_page=100` بيقرا
    الأحدث بس. على دمج حقيقي الـartifact دقايق قديم فبيتلاقى - وده حظ. الحالة
    دي بتثبت إن الرقم بيتقري من `details_url`، وإن الفحص اللي مالوش رابط
    بيرجّع None بدل ما يخمّن.
    """

    def test_the_run_id_comes_from_the_check_runs_details_url(self):
        runs = [{"name": "verdict/code", "conclusion": "success",
                 "details_url": "https://github.com/o/r/actions/runs/53015067511/job/164162993900"}]
        self.assertEqual(53015067511, carried_verdict.run_of(runs, "verdict/code"))

    def test_a_check_run_with_no_url_is_not_guessed(self):
        runs = [{"name": "verdict/code", "conclusion": "success"}]
        self.assertIsNone(carried_verdict.run_of(runs, "verdict/code"))

    def test_another_names_run_is_not_returned(self):
        runs = [{"name": "verdict/readiness", "conclusion": "success",
                 "details_url": "https://github.com/o/r/actions/runs/1/job/2"}]
        self.assertIsNone(carried_verdict.run_of(runs, "verdict/code"))
