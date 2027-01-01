# -*- coding: utf-8 -*-
"""Tests for the two checks that keep the rest of the chain honest.

`tools/ruleset_guard.py` reads the live ruleset and the commits that actually
landed on main; `tools/main_red.py` decides whether main is *known* red. Both
are pure enough to test without a network, which is the point: a guard whose
rules cannot be exercised is a guard nobody can trust.
"""
import io
import json
import os
import re
import sys
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import main_red  # noqa: E402
import ruleset_guard  # noqa: E402

GITHUB = "GitHub <noreply@github.com>"


def ruleset(**overrides):
    data = {
        "id": 29845570,
        "name": "main: pull request, required checks, up to date",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"],
                                    "exclude": []}},
        "bypass_actors": [],
        # A real ruleset always carries one, and the recorded bypass read is
        # compared against it as an instant.
        "updated_at": "2026-12-20T19:38:35Z",
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0}},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [
                    {"context": name}
                    for name in ruleset_guard.EXPECTED_CONTEXTS
                    # الرولسيت الحي هو اللي بيتقرا هنا، والاسم المستني لسه
                    # مش فيه. القايمة اللي بتحط كل المتوقع بتدّعي إن الرولسيت
                    # شاله، والحالة اللي بتقيس الوصول بتبنيه لوحدها.
                    if name not in ruleset_guard.AWAITING_THE_RULESET]}},
        ],
    }
    data.update(overrides)
    return data


def commit(subject="Merge pull request #173 from a/b", parents=2,
           email="noreply@github.com", sha="a" * 40):
    return {"sha": sha,
            "commit": {"message": subject + "\n\nbody",
                       "committer": {"email": email, "name": "x"}},
            "parents": [{"sha": "1" * 40} for _ in range(parents)]}


class RulesetTests(unittest.TestCase):
    def test_the_current_ruleset_passes(self):
        self.assertEqual([], ruleset_guard.evaluate_ruleset(ruleset()))

    def test_no_ruleset_at_all_is_a_failure(self):
        problems = ruleset_guard.evaluate_ruleset(None)
        self.assertEqual(1, len(problems))
        self.assertIn("no active ruleset", problems[0])

    def test_a_bypass_actor_is_a_failure(self):
        problems = ruleset_guard.evaluate_ruleset(
            ruleset(bypass_actors=[{"actor_id": 1, "actor_type": "User"}]))
        self.assertTrue(any("bypass list is not empty" in p for p in problems))

    def test_an_unreadable_bypass_list_is_a_failure_not_a_pass(self):
        broken = ruleset()
        del broken["bypass_actors"]
        problems = ruleset_guard.evaluate_ruleset(broken)
        self.assertTrue(any("could not be read" in p for p in problems))

    def test_losing_the_pull_request_rule_is_a_failure(self):
        broken = ruleset()
        broken["rules"] = [r for r in broken["rules"]
                           if r["type"] != "pull_request"]
        problems = ruleset_guard.evaluate_ruleset(broken)
        self.assertTrue(any("pull_request rule is gone" in p for p in problems))

    def test_a_dropped_required_context_is_a_failure(self):
        broken = ruleset()
        for rule in broken["rules"]:
            if rule["type"] == "required_status_checks":
                rule["parameters"]["required_status_checks"] = [
                    {"context": "static"}, {"context": "parity"}]
        problems = ruleset_guard.evaluate_ruleset(broken)
        joined = " ".join(problems)
        self.assertIn("required contexts missing", joined)
        self.assertIn("verdict/code", joined)

    def test_a_required_context_that_is_a_matrix_template_is_a_failure(self):
        """الـruleset بيطلب اسم قالب، والوظيفة بتتنشر باسم متوسّع (رُصد على #673)."""
        broken = ruleset()
        for rule in broken["rules"]:
            if rule["type"] == "required_status_checks":
                rule["parameters"]["required_status_checks"] = [
                    {"context": "build"},
                    {"context": "tests (shard ${{ matrix.shard }} of 4)"}]
        problems = ruleset_guard.evaluate_ruleset(broken, expected=["build",
            "tests (shard ${{ matrix.shard }} of 4)"])
        self.assertTrue(any("workflow template that never expanded" in p
                            for p in problems), problems)

    def test_turning_off_up_to_date_is_a_failure(self):
        broken = ruleset()
        for rule in broken["rules"]:
            if rule["type"] == "required_status_checks":
                rule["parameters"]["strict_required_status_checks_policy"] = False
        problems = ruleset_guard.evaluate_ruleset(broken)
        self.assertTrue(any("up to date" in p for p in problems))


class HistoryTests(unittest.TestCase):
    def test_pull_request_merges_pass(self):
        self.assertEqual([], ruleset_guard.evaluate_history(
            [commit(), commit(sha="b" * 40)]))

    def test_a_locally_created_merge_is_caught_by_its_committer(self):
        problems = ruleset_guard.evaluate_history(
            [commit(email="aasememam7800@gmail.com")])
        self.assertEqual(1, len(problems))
        self.assertIn("made somewhere else and pushed", problems[0])

    def test_a_commit_that_is_not_a_pull_request_merge_is_caught(self):
        problems = ruleset_guard.evaluate_history(
            [commit(subject="fix: a thing nobody reviewed", parents=1)])
        self.assertEqual(1, len(problems))
        self.assertIn("did not arrive as a pull request merge", problems[0])

    def test_a_merge_that_does_not_name_a_pull_request_is_caught(self):
        problems = ruleset_guard.evaluate_history(
            [commit(subject="Merge branch 'main' into main")])
        self.assertEqual(1, len(problems))


class FingerprintTests(unittest.TestCase):
    def test_a_bypass_change_shows_up_even_when_the_list_is_unreadable(self):
        before = ruleset_guard.fingerprint(ruleset())
        after = ruleset_guard.fingerprint(ruleset(updated_at="2026-12-20T00:00:00Z"))
        problems = ruleset_guard.compare_to_baseline(after, before)
        self.assertTrue(any("was edited" in p for p in problems))

    def test_an_unchanged_ruleset_has_nothing_to_say(self):
        live = ruleset_guard.fingerprint(ruleset())
        self.assertEqual([], ruleset_guard.compare_to_baseline(live, live))

    def test_a_dropped_context_shows_up_in_the_diff(self):
        live = ruleset_guard.fingerprint(ruleset())
        broken = ruleset()
        for rule in broken["rules"]:
            if rule["type"] == "required_status_checks":
                rule["parameters"]["required_status_checks"] = [{"context": "static"}]
        problems = ruleset_guard.compare_to_baseline(
            ruleset_guard.fingerprint(broken), live)
        self.assertTrue(any("contexts changed" in p for p in problems))

    def test_an_unreadable_bypass_list_is_recorded_as_unreadable(self):
        data = ruleset()
        del data["bypass_actors"]
        self.assertEqual("unreadable",
                         ruleset_guard.fingerprint(data)["bypass"])


class FirstParentTests(unittest.TestCase):
    def test_the_walk_follows_the_first_parent_only(self):
        tip = {"sha": "c3", "parents": [{"sha": "c2"}, {"sha": "b9"}]}
        second = {"sha": "c2", "parents": [{"sha": "c1"}, {"sha": "b8"}]}
        first = {"sha": "c1", "parents": [{"sha": "c0"}]}
        root = {"sha": "c0", "parents": []}
        interior = {"sha": "b9", "parents": [{"sha": "b8"}]}
        line = ruleset_guard.first_parent([tip, second, first, root, interior], 10)
        self.assertEqual(["c3", "c2", "c1", "c0"], [c["sha"] for c in line])

    def test_the_walk_stops_at_the_requested_length(self):
        commits = [{"sha": "s%d" % i,
                    "parents": [{"sha": "s%d" % (i + 1)}] if i < 4 else []}
                   for i in range(5)]
        line = ruleset_guard.first_parent(commits, 2)
        self.assertEqual(["s0", "s1"], [c["sha"] for c in line])


class FakeApi(object):
    """A GitHub that answers from memory, so the walk can be exercised."""

    def head_committed_at(self, sha):
        # The head commit is older than every record these cases build, so the
        # issued-at binding is not the fact under test here.
        return verdict_gate.aware("2020-01-01T00:00:00Z")

    def __init__(self, pages, rulesets=()):
        self.pages = pages
        self._rulesets = list(rulesets)

    def commits(self, branch, count=100, page=1):
        if 1 <= page <= len(self.pages):
            return self.pages[page - 1]
        return []

    def pulls_for_commit(self, sha):
        """الحارس بقى بيسأل الـAPI إن الكوميت مربوط بـPR مدمج، فالفيك بيعرف يجاوب.

        الرقم اللي في العنوان هو اللي بيرجّعه، عشان الاختبارات دي بتقيس المشي
        على الخط، مش ربط الـPR نفسه.
        """
        for page in self.pages:
            for commit in page:
                if commit.get("sha") != sha:
                    continue
                match = re.search(r"#(\d+)", commit.get("commit", {}).get("message", ""))
                if match:
                    return [{"number": int(match.group(1)),
                             "merged_at": "2026-12-24T00:00:00Z"}]
        return []

    def rulesets(self):
        return [{"id": entry["id"], "target": "branch",
                 "enforcement": "active"} for entry in self._rulesets]

    def ruleset(self, number):
        for entry in self._rulesets:
            if entry["id"] == number:
                return entry
        return None


def merge_chain(length, start=0):
    """A first-parent chain, newest first, with an interior commit after each."""
    commits = []
    for index in range(length):
        sha = "c%d" % (start + index)
        parent = "c%d" % (start + index + 1)
        commits.append({"sha": sha,
                        "commit": {"message": "Merge pull request #%d from a/b"
                                               % (900 - index),
                                   "committer": {"email": "noreply@github.com"}},
                        "parents": [{"sha": parent}, {"sha": "b%d" % index}]})
        commits.append({"sha": "b%d" % index,
                        "commit": {"message": "interior",
                                   "committer": {"email": "a@b"}},
                        "parents": [{"sha": "c%d" % (start + index + 1)}]})
    return commits


class WalkTests(unittest.TestCase):
    def test_a_page_that_runs_out_reports_how_far_it_walked(self):
        api = FakeApi([merge_chain(5)])
        line, ran_out = ruleset_guard.walk_first_parent(api, "main", 20)
        self.assertEqual(5, len(line))
        self.assertTrue(ran_out)

    def test_a_second_page_is_fetched_rather_than_stopping_early(self):
        first = merge_chain(3, start=0)
        second = merge_chain(3, start=3)
        api = FakeApi([first, second])
        line, ran_out = ruleset_guard.walk_first_parent(api, "main", 6)
        self.assertEqual(6, len(line))
        self.assertFalse(ran_out)

    def test_the_report_says_how_many_were_walked_not_how_many_were_asked(self):
        import contextlib
        import io
        import tempfile
        import json as jsonlib
        api = FakeApi([merge_chain(5)], rulesets=[ruleset()])
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        shape = ruleset_guard.fingerprint(ruleset())
        # The baseline carries the documented bypass read as well: CI cannot
        # read that list, so the record stands in its place (see
        # tests/test_the_guard_checks_the_recorded_bypass_read.py).
        shape["bypass_read"] = {"value": "empty", "at": "2026-12-25T15:27:00Z",
                                "by": "the ruleset settings page"}
        jsonlib.dump(shape, handle)
        handle.close()
        original = ruleset_guard.Api
        ruleset_guard.Api = lambda *a, **k: api
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ruleset_guard.main(["--repo", "x", "--baseline", handle.name,
                                    "--history", "20"])
            text = out.getvalue()
        finally:
            ruleset_guard.Api = original
            os.unlink(handle.name)
        self.assertIn("5 first-parent commit(s)", text)
        self.assertNotIn("20 first-parent commit(s)", text)
        self.assertIn("no more", text)


class TheReportSaysWhatIsParked(unittest.TestCase):
    """التقرير الأخضر لازم يقول حاجتين: اللي مستني، واللي الرولسيت بيطلبه فعلًا.

    التخطي بيسكّت الاسم من «مفقود»، والسكوت من غير عدّ بيبقى نسيانًا. والجملة
    الناجحة كانت بتعدّ القايمة المتوقعة، فقالت «21 سياق» عن رولسيت فيه 20 -
    جملة غلط جوه تقرير أخضر، وده أسوأ من الأحمر لأن مفيش حاجة باينة غلط.
    الحالتين دول بيقيسوا الكلام نفسه، لأن الكلام هو اللي بيوصل للقارئ.
    """

    def run_guard(self, *extra):
        import contextlib
        import io
        import tempfile
        import json as jsonlib
        api = FakeApi([merge_chain(2)], rulesets=[ruleset()])
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        shape = ruleset_guard.fingerprint(ruleset())
        shape["bypass_read"] = {"value": "empty", "at": "2026-12-25T15:27:00Z",
                                "by": "the ruleset settings page"}
        jsonlib.dump(shape, handle)
        handle.close()
        original = ruleset_guard.Api
        ruleset_guard.Api = lambda *a, **k: api
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ruleset_guard.main(["--repo", "x", "--baseline", handle.name,
                                           "--history", "2"] + list(extra))
            text = out.getvalue()
        finally:
            ruleset_guard.Api = original
            os.unlink(handle.name)
        return code, text

    def test_a_parked_context_is_named_in_the_report(self):
        """الاسم المستني بيتقال، وإلا التخطي بيبقى نسيانًا بعد أسبوع."""
        code, text = self.run_guard()
        self.assertEqual(0, code, text)
        self.assertIn("decided and not yet in force: main is not known red "
                      "(awaiting the ruleset)", text,
                      "the parked context is not named anywhere in the report: %r"
                      % (text,))

    def test_the_success_line_counts_the_contexts_the_ruleset_requires(self):
        """الرقم اللي بيتقال هو اللي الرولسيت بيطلبه، مش طول القايمة المتوقعة."""
        code, text = self.run_guard()
        self.assertEqual(0, code, text)
        self.assertIn("20 contexts", text,
                      "the success line does not say how many contexts the ruleset "
                      "actually requires: %r" % (text,))
        self.assertNotIn("21 contexts", text,
                         "the success line counts the expected list, so it claims a "
                         "context the ruleset does not require: %r" % (text,))


class ManyRulesetsTests(unittest.TestCase):
    def test_a_second_active_ruleset_is_evaluated_too(self):
        first = ruleset()
        second = ruleset(id=29845999, name="a second gate")
        for rule in second["rules"]:
            if rule["type"] == "required_status_checks":
                rule["parameters"]["required_status_checks"] = [{"context": "static"}]
        problems = ruleset_guard.evaluate_rulesets([first, second])
        self.assertTrue(any("29845999" in problem for problem in problems),
                        problems)
        self.assertTrue(any("required contexts missing" in problem
                            for problem in problems), problems)

    def test_two_rulesets_that_disagree_are_named(self):
        first = ruleset()
        second = ruleset(id=29845999, name="a second gate")
        for rule in second["rules"]:
            if rule["type"] == "required_status_checks":
                rule["parameters"]["strict_required_status_checks_policy"] = False
        problems = ruleset_guard.evaluate_rulesets([first, second])
        self.assertTrue(any("more than one active ruleset" in problem
                            for problem in problems), problems)


class BaselineTests(unittest.TestCase):
    def test_a_baseline_missing_a_known_context_is_a_problem(self):
        import contextlib
        import io
        import tempfile
        import json as jsonlib
        api = FakeApi([merge_chain(2)], rulesets=[ruleset()])
        narrow = ruleset_guard.fingerprint(ruleset())
        narrow["contexts"] = [name for name in narrow["contexts"]
                              if name != "verdict/code"]
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        jsonlib.dump(narrow, handle)
        handle.close()
        original = ruleset_guard.Api
        ruleset_guard.Api = lambda *a, **k: api
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ruleset_guard.main(["--repo", "x", "--baseline", handle.name,
                                    "--json", "--history", "0"])
            report = jsonlib.loads(out.getvalue())
        finally:
            ruleset_guard.Api = original
            os.unlink(handle.name)
        self.assertFalse(report["ok"])
        self.assertTrue(any("does not list contexts the code requires" in problem
                            for problem in report["problems"]), report["problems"])
        self.assertEqual(list(ruleset_guard.EXPECTED_CONTEXTS), report["required"])


class TheGuardIsRun(unittest.TestCase):
    """الجارد لازم حاجة تشغّله، ومش فحص مطلوب بالغلط.

    `tools/main_red.py` كان موجود وما فيش وركفلو بيشغّله، و`status` كانت بترجّع
    صفر في كل الحالات - فمرتين: الجارد مش موجود، والجارد موجود ومش قادر يفشل.
    """

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_a_workflow_runs_the_guard_on_main(self):
        path = os.path.join(self.ROOT, ".github", "workflows", "main-is-red.yml")
        self.assertTrue(os.path.exists(path), "no workflow runs tools/main_red.py")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("tools/main_red.py status", text,
                      "the workflow does not run the guard's status command")
        self.assertIn("branches: [main]", text,
                      "the workflow does not run on pushes to main")

    def test_plan_still_exits_zero_because_it_prints_a_plan(self):
        """`plan` بتطبع خطة، مش حكم - فكود خروجها صفر مش دليل على main سليمة.

        من غير الحالة دي، حد يخلّي `plan` ترجّع ١ عشان «تكون متسقة» بيعدّي كل
        الحالات، والفرق بين الحكم والخطة بيضيع.
        """
        class Api(object):
            def __init__(self):
                pass

            def tip(self, branch):
                return "a" * 40

            def check_runs(self, sha):
                return []

            def commit(self, sha):
                return {"parents": [{"sha": "b" * 40}, {"sha": "c" * 40}],
                        "commit": {"message": "Merge pull request #1 from x"}}

        original = main_red.Api
        try:
            main_red.Api = lambda repo, token: Api()
            with open(os.devnull, "w") as sink:
                out, sys.stdout = sys.stdout, sink
                try:
                    code = main_red.main(["plan"])
                finally:
                    sys.stdout = out
        finally:
            main_red.Api = original
        self.assertEqual(0, code, "plan exited non-zero, so it is being read as a verdict")

    def ruleset_carrying_the_parked_context(self):
        """نفس الرولسيت الحي، بعد ما المالك ضاف الاسم اللي كان مستني."""
        data = ruleset()
        for rule in data["rules"]:
            if rule.get("type") == "required_status_checks":
                for name in ruleset_guard.AWAITING_THE_RULESET:
                    rule["parameters"]["required_status_checks"].append(
                        {"context": name})
        return data

    def test_a_context_awaiting_the_ruleset_is_not_called_missing(self):
        """الحارس بيقري الرولسيت الحي، فالتخطي لازم يبقى فيه كمان مش في البيسلاين بس.

        الحالة دي هي اللي اتكشفت بالتشغيل: التخطي كان في فحص البيسلاين، والحكم
        الأحمر طلع من مكان تاني - نفس السؤال على الرولسيت نفسه. الحارس اللي
        بيقول «مفقود» على اسم قرر صاحبه إنه مطلوب ولسه ما وصلش، بيمنع الدفع
        قبل ما المالك يدوس، وده اللي بيوقّف الطابور على حاجة مش في إيد الكود.
        """
        problems = ruleset_guard.evaluate_ruleset(ruleset())
        self.assertFalse([line for line in problems if "required contexts missing" in line],
                         "a context that is decided and not yet in the ruleset is "
                         "reported as missing: %r" % (problems,))
        self.assertEqual(
            ["main is not known red"],
            ruleset_guard.parked_contexts(
                ruleset_guard.EXPECTED_CONTEXTS,
                ruleset_guard.contexts_of([ruleset()])),
            "the parked context is dropped instead of counted")

    def test_the_skip_stops_the_moment_the_ruleset_carries_the_context(self):
        """التخطي اللي بيفضل بعد ما الاسم يوصل بيبقى ثقب دائم.

        من غير الحالة دي، الاسم يدخل الرولسيت والقايمة تفضل تقول «مستني»،
        والبيسلاين يتخطى للأبد - تخطي بقى عادة.
        """
        problems = ruleset_guard.evaluate_ruleset(self.ruleset_carrying_the_parked_context())
        stale = [line for line in problems if "parking is stale" in line]
        self.assertEqual(1, len(stale),
                         "a parked context that arrived is not reported: %r" % (problems,))
        self.assertIn("main is not known red", stale[0])

    def test_a_parked_context_the_baseline_records_is_still_counted(self):
        """اسم مستني والرولسيت ما شالهوش، والبيسلاين بيقوله: الفرق بيتقال.

        الحالة دي بتقيس الطرف التاني من التخطي: البيسلاين بيسجّل الرولسيت، فلو
        سجّل اسمًا الرولسيت مش شايله، الاتنين مختلفين - والتخطي مش بيغطي الفرق
        ده، لأنه عن الغياب مش عن التناقض.
        """
        live = ruleset_guard.fingerprint(ruleset())
        baseline = dict(live)
        baseline["contexts"] = sorted(list(live["contexts"]) + ["main is not known red"])
        problems = ruleset_guard.compare_to_baseline(live, baseline)
        self.assertTrue([line for line in problems if "main is not known red" in line],
                        "a baseline naming a context the live ruleset does not carry "
                        "went unreported: %r" % (problems,))

    def test_the_guard_is_a_context_the_guard_knows_and_the_baseline_does_not(self):
        """الاسم اتعرف قبل ما الرولسيت يشيله، والبيسلاين ما بيدّعيش حاجة لسه مش حاصلة.

        القرار إن `main_red` يبقى مطلوب اتاخد، والرولسيت الحي لسه 20 سياق.
        البيسلاين بيسجّل اللي الرولسيت بيفرضه فعلًا، فاسمعه هنا قبل ما يتحقق
        بيدّعي حاجة مش موجودة - وده نفس العيب اللي اليوم كله عنه. فالاسم بيدخل
        `EXPECTED_CONTEXTS` و`AWAITING_THE_RULESET`، والبيسلاين بيفضل 20 لحد ما
        المالك يضيفه. الحالة دي بتثبت التلاتة مع بعض، لأن أي واحدة لوحدها
        ممكن تبقى خضرا وهي بتقول حاجة تانية.
        """
        self.assertIn("main is not known red", ruleset_guard.EXPECTED_CONTEXTS,
                      "the guard does not know the context the owner made required")
        self.assertIn("main is not known red", ruleset_guard.AWAITING_THE_RULESET,
                      "the context is expected but not declared as awaiting the ruleset")
        with open(os.path.join(HERE, ".github", "ruleset-baseline.json"),
                  encoding="utf-8") as handle:
            baseline = json.load(handle)
        self.assertNotIn("main is not known red", set(baseline.get("contexts") or []),
                         "the baseline names a context the live ruleset does not carry")


class MainRedWorkflowTests(unittest.TestCase):
    """الوظيفة اللي بتحمل الفحص المطلوب لازم تشتغل على الهيدات كمان."""

    def text(self):
        path = os.path.join(HERE, ".github", "workflows", "main-is-red.yml")
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_the_required_context_runs_on_pull_requests_and_merge_groups(self):
        body = self.text()
        on_block = body.split("\non:", 1)[1].split("\npermissions:", 1)[0]
        self.assertIn("pull_request:", on_block,
                      "the required context is absent from every pull request, and "
                      "required plus absent blocks every merge")
        self.assertIn("merge_group:", on_block,
                      "the required context is absent from the merge queue")
        self.assertIn("push:", on_block, "it no longer answers on main itself")

    def test_the_job_name_is_the_context_the_guard_knows(self):
        body = self.text()
        self.assertIn("name: main is not known red", body)
        self.assertIn("main is not known red", ruleset_guard.EXPECTED_CONTEXTS)

    def test_the_sentence_no_longer_says_the_row_blocks_nothing(self):
        """الجملة اللي كانت بتقول «مش مطلوب» بقت غلط، ولازم تتغير مش تتساب."""
        body = self.text()
        self.assertNotIn("not required, so it blocks nothing", body,
                         "the workflow still says it blocks nothing, and it does")


class MainRedReadTests(unittest.TestCase):
    """القراءة اللي بتفشل مش «main حمراء»، والفرق بينهم في الرسالة والكود."""

    def test_a_transient_failure_is_retried_before_it_is_reported(self):
        attempts = []

        class Response(object):
            def __init__(self, payload):
                self._payload = payload

            def read(self):
                return json.dumps(self._payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *unused):
                return False

        def fake_urlopen(request, timeout=None):
            attempts.append(1)
            if len(attempts) < 3:
                raise urllib.error.HTTPError(
                    request.full_url, 503, "Service Unavailable", {}, io.BytesIO(b"down"))
            return Response({"object": {"sha": "a" * 40}})

        original_open, original_sleep = urllib.request.urlopen, main_red.time.sleep
        urllib.request.urlopen = fake_urlopen
        main_red.time.sleep = lambda seconds: None
        try:
            api = main_red.Api("aasememam7800/sardoon", "t")
            self.assertEqual("a" * 40, api.tip("main"))
        finally:
            urllib.request.urlopen = original_open
            main_red.time.sleep = original_sleep
        self.assertEqual(3, len(attempts),
                         "a 503 was not retried: one blip blocks every merge")

    def test_a_read_that_cannot_be_made_says_so_and_does_not_claim_main_is_red(self):
        class Api(object):
            def tip(self, branch):
                raise main_red.ApiError("GET /repos/x -> HTTP 500: oops")

            def required_contexts(self, branch):
                return ["build"]

            def check_runs(self, sha):
                return []

        original = main_red.Api
        main_red.Api = lambda repo, token: Api()
        try:
            out = io.StringIO()
            stdout, sys.stdout = sys.stdout, out
            try:
                code = main_red.main(["status"])
            finally:
                sys.stdout = stdout
        finally:
            main_red.Api = original
        printed = out.getvalue()
        self.assertEqual(2, code, "a read that failed exited as a verdict")
        self.assertIn("could not read main's state", printed)
        self.assertNotIn("main is red", printed)

    def test_a_rate_limit_is_named_as_one(self):
        class Api(object):
            def tip(self, branch):
                raise main_red.ApiError(
                    "GET /repos/x -> HTTP 403: API rate limit exceeded for user")

            def required_contexts(self, branch):
                return ["build"]

            def check_runs(self, sha):
                return []

        original = main_red.Api
        main_red.Api = lambda repo, token: Api()
        try:
            out = io.StringIO()
            stdout, sys.stdout = sys.stdout, out
            try:
                code = main_red.main(["status"])
            finally:
                sys.stdout = stdout
        finally:
            main_red.Api = original
        self.assertEqual(2, code)
        self.assertIn("rate-limited", out.getvalue(),
                      "a rate limit reads like an outage, and only one of them has a fix")


class MainRedTests(unittest.TestCase):
    def runs(self, *entries):
        return [{"name": name, "conclusion": conclusion,
                 "started_at": "2026-12-19T05:0%d:00Z" % index,
                 "html_url": "https://example.invalid/%s" % name}
                for index, (name, conclusion) in enumerate(entries)]

    def test_the_command_fails_when_main_is_known_red(self):
        """الجارد بيقول الحقيقة بكود الخروج، مش بس في اللوج.

        قبل كده `status` كانت بترجّع صفر في كل الحالات، فوركفلو يشغّلها كان
        هيبقى أخضر على main حمراء - والجارد اللي مش قادر يفشل هو نفس الغياب.
        """
        class Api(object):
            def __init__(self, runs):
                self._runs = runs

            def tip(self, branch):
                return "a" * 40

            def required_contexts(self, branch):
                return ["build"]

            def check_runs(self, sha):
                return self._runs

        red = [{"name": "build", "conclusion": "failure",
                "started_at": "2026-12-19T05:01:00Z"}]
        green = [{"name": "build", "conclusion": "success",
                  "started_at": "2026-12-19T05:01:00Z"}]
        original = main_red.Api
        try:
            main_red.Api = lambda repo, token: Api(red)
            with open(os.devnull, "w") as sink:
                out, sys.stdout = sys.stdout, sink
                try:
                    code_red = main_red.main(["status"])
                finally:
                    sys.stdout = out
            main_red.Api = lambda repo, token: Api(green)
            with open(os.devnull, "w") as sink:
                out, sys.stdout = sys.stdout, sink
                try:
                    code_green = main_red.main(["status"])
                finally:
                    sys.stdout = out
        finally:
            main_red.Api = original
        self.assertEqual(1, code_red, "a red main exited zero, so nothing can fail on it")
        self.assertEqual(0, code_green, "a green main exited non-zero")

    def test_a_green_main_is_not_red(self):
        result = main_red.evaluate(
            ["static", "build"],
            self.runs(("static", "success"), ("build", "success")))
        self.assertFalse(result["red"])

    def test_a_pending_check_is_not_red(self):
        # Every merge leaves main pending for half an hour. Treating that as
        # red would block every pull request for most of the working day.
        result = main_red.evaluate(
            ["static", "build"],
            self.runs(("static", "success"), ("build", None)))
        self.assertFalse(result["red"])
        self.assertEqual(["build"], result["pending"])

    def test_a_missing_check_is_not_red_but_is_named(self):
        result = main_red.evaluate(["static", "build"],
                                   self.runs(("static", "success")))
        self.assertFalse(result["red"])
        self.assertEqual(["build"], result["missing"])

    def test_a_failed_check_makes_main_red(self):
        result = main_red.evaluate(
            ["static", "tests (shard 2 of 4)"],
            self.runs(("static", "success"),
                      ("tests (shard 2 of 4)", "failure")))
        self.assertTrue(result["red"])
        self.assertEqual("tests (shard 2 of 4)", result["failures"][0]["name"])

    def test_a_timeout_is_red_too(self):
        result = main_red.evaluate(["build"], self.runs(("build", "timed_out")))
        self.assertTrue(result["red"])

    def test_a_rerun_that_succeeds_supersedes_the_failure(self):
        runs = [{"name": "build", "conclusion": "failure",
                 "started_at": "2026-12-19T05:01:00Z"},
                {"name": "build", "conclusion": "success",
                 "started_at": "2026-12-19T05:30:00Z"}]
        self.assertFalse(main_red.evaluate(["build"], runs)["red"])

    def test_a_rerun_that_fails_after_a_success_is_red(self):
        runs = [{"name": "build", "conclusion": "success",
                 "started_at": "2026-12-19T05:01:00Z"},
                {"name": "build", "conclusion": "failure",
                 "started_at": "2026-12-19T05:30:00Z"}]
        self.assertTrue(main_red.evaluate(["build"], runs)["red"])

    def test_an_unrelated_check_on_main_changes_nothing(self):
        # The verdict gate leaves a `verdict-gate` job check on the default
        # branch every time it runs from a comment. It is not a required
        # context and must not be read as one, in either direction.
        runs = self.runs(("build", "success"), ("verdict-gate", "failure"),
                         ("verdict", "success"))
        result = main_red.evaluate(["build"], runs)
        self.assertFalse(result["red"])
        self.assertEqual([], result["failures"])

    def test_a_cancelled_shard_does_not_read_like_a_failed_one(self):
        # Both are red, because neither tested the commit, but the output has
        # to say which happened: one is the code, the other is nobody knowing.
        cancelled = main_red.summarise(
            main_red.evaluate(["build"], self.runs(("build", "cancelled"))),
            "a" * 40)
        failed = main_red.summarise(
            main_red.evaluate(["build"], self.runs(("build", "failure"))),
            "a" * 40)
        self.assertIn("cancelled", cancelled)
        self.assertNotIn("cancelled", failed)

    def test_the_summary_names_the_failure(self):
        result = main_red.evaluate(["build"], self.runs(("build", "failure")))
        text = main_red.summarise(result, "a" * 40)
        self.assertIn("is red", text)
        self.assertIn("build", text)

    def test_the_summary_says_pending_is_not_red(self):
        result = main_red.evaluate(["build"], self.runs(("build", None)))
        text = main_red.summarise(result, "a" * 40)
        self.assertIn("not known red", text)
        self.assertIn("has not", text)


if __name__ == "__main__":
    unittest.main()
