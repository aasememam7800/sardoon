# -*- coding: utf-8 -*-
"""حراسة تسليم الحكم: الملف اللي الجوبات بتقرا منه لازم يقول الحقيقة.

الحكمين بقوا job checks، والجوب اللي بيقرر بيسلّم نتيجته في ملف JSON. الملف ده
هو الحد الوحيد بين «الحكم اتحسب» و«الفحص اللي الناس بتشوفه». لو اتصاغ غلط —
طبقة مقلوبة، أو `passed` مأخوذة من الطبقة التانية، أو مفتاح ناقص — الفحص هيبقى
أخضر على حكم فاشل، وده أسوأ من فحص فاشل.
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import verdict_gate  # noqa: E402


def result(code_passed, readiness_passed):
    return {
        "head_sha": "3630aa55f46ca2ca811d187fe0067ad7511b80ce",
        "passed": bool(code_passed and readiness_passed),
        "layers": {
            "code": {"passed": code_passed, "reason": "code reason"},
            "readiness": {"passed": readiness_passed, "reason": "readiness reason"},
        },
    }


class DecisionFile(unittest.TestCase):
    def write(self, code_passed, readiness_passed):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "verdict-decision.json")
        verdict_gate.write_decision(path, 220, "3630aa55f46c", result(code_passed, readiness_passed))
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def test_only_the_code_layer_is_published(self):
        """صف واحد بيتنشر. ريكورد readiness لسه سليم، بس مش بياخد صف.

        قبل التغيير كان الملف بيقول نتيجة الطبقتين. بعد ما الـreadiness بقت
        مرآة بتحكي حكم الكود، نشر صف ليها في الملف كان بيبقى رأي تاني على نفس
        الحاجة - والملف ده هو اللي الـworkflow بيقرا منه.
        """
        decision = self.write(True, False)
        self.assertTrue(decision["layers"]["code"]["passed"])
        self.assertNotIn("readiness", decision["layers"],
                         "the decision file still publishes a readiness row")
        self.assertFalse(decision["passed"],
                         "the top line stopped carrying the blocked verdict")

    def test_the_decision_carries_the_checks_it_was_reached_on(self):
        """القرار بيقول على أنهي مجموعة فحوص اتقرر، مش «عدّى» وخلاص.

        في #620 الجاهزية طلعت خضرا وشارد مطلوب كان لسه شغال، وملف القرار ما
        كانش فيه أي حاجة تقول إيه اللي البوابة شافته - فمحدش قدر يعرف بعدها
        إن كانت شافت الشارد أصلًا ولا لأ. الدليل بيتكتب مع القرار.
        """
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "verdict-decision.json")
        built = result(True, True)
        built["checks_seen"] = 12
        built["pending_checks"] = ["tests (shard 1 of 4)"]
        built["failed_checks"] = []
        built["required_set"] = {"count": 20}
        verdict_gate.write_decision(path, 220, "3630aa55f46c", built)
        with open(path, encoding="utf-8") as handle:
            decision = json.load(handle)
        self.assertEqual(
            {"seen": 12, "pending": ["tests (shard 1 of 4)"], "failed": [],
             "required": 20},
            decision["checks"],
            "the decision file does not say which checks it was reached on")

    def test_the_check_names_are_the_ones_the_ruleset_requires(self):
        """الاسم في الملف هو اللي بيتحط في الـruleset، فلازم يكون بالحرف.

        والاسمين لسه في الـruleset: verdict/readiness بقى مرآة، لكن سياق مطلوب
        بيختفي بيقفل كل head - فالاسم بيفضل، والصف المنشور من البوابة واحد.
        """
        decision = self.write(True, True)
        self.assertEqual(decision["layers"]["code"]["check"], "verdict/code")
        self.assertEqual({"code": "verdict/code", "readiness": "verdict/readiness"},
                         verdict_gate.CHECK_NAMES)

    def test_the_head_is_carried_so_a_stale_decision_is_visible(self):
        decision = self.write(True, True)
        self.assertEqual(decision["head_sha"], "3630aa55f46c")
        self.assertEqual(decision["pull_request"], 220)

    def test_the_tuple_the_decision_was_reached_on_is_written(self):
        """الرأس والقاعدة اللي اتحكم عليهم لازم يبقوا في الملف، مش في اللوج بس."""
        res = result(True, True)
        res["base_sha"] = "7dd8fe87258b8b79c9e80b0875e59d739bb7fac6"
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "verdict-decision.json")
        verdict_gate.write_decision(path, 220, "3630aa55f46c", res)
        with open(path, encoding="utf-8") as handle:
            decision = json.load(handle)
        self.assertEqual("3630aa55f46c", decision["head_sha"])
        self.assertEqual("7dd8fe87258b8b79c9e80b0875e59d739bb7fac6",
                         decision["base_sha"])

    def test_the_reasons_survive_the_hand_off(self):
        decision = self.write(False, False)
        self.assertEqual(decision["layers"]["code"]["reason"], "code reason")
        self.assertNotIn("readiness", decision["layers"],
                         "a readiness reason was published with the decision")

    def test_an_unreadable_block_is_carried_even_when_both_layers_pass(self):
        """بلوك مااتقراش مش حكم، بس مش لا شيء: لازم يظهر في القرار اللي عدّى.

        الملاحظة كانت بتتحط في سبب طبقة فاشلة بس، فلو الحكم عدّى على سجلات
        تانية كان اللي كتب البلوك ومحاولته مااتقريتش ما ليهمش أثر في أي مكان
        حد بيقراه.
        """
        res = result(True, True)
        res["problems"] = [
            "comment 8083420915: a verdict block opens and never closes"]
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "verdict-decision.json")
        verdict_gate.write_decision(path, 524, "3630aa55f46c", res)
        with open(path, encoding="utf-8") as handle:
            decision = json.load(handle)
        self.assertTrue(decision["passed"],
                        "the test needs a decision that passed on other records")
        self.assertEqual(
            ["comment 8083420915: a verdict block opens and never closes"],
            decision["unreadable"])

    def test_no_unreadable_block_is_an_empty_list_not_a_missing_key(self):
        """المفتاح موجود دايمًا: القارئ ما يفرقش بين «مفيش» و«مكتوبش»."""
        decision = self.write(True, True)
        self.assertEqual([], decision["unreadable"])



    def test_the_decision_file_carries_the_citation_signal(self):
        """اللي القرار لاقاه عن حساب المراجعة لازم يوصل للملف اللي بيتقرا.

        الإشارة بتتحسب في `evaluate`، والملف ده هو اللي الـworkflow بيقرا منه
        واللي بيتقرا بعدين. لو المفتاح وقف عند القرار وماوصلش للملف، الحقيقة
        اللي اتقرأت من `comments_by_id` بتبقى محسوبة ومالهاش أثر في المكان
        الوحيد اللي حد بيشوفه.
        """
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "verdict-decision.json")
        signals = ["comment 900002: the review this record rests on was posted by "
                   "subflow-review-bot, and the record by aasememam7800 - two accounts"]
        payload = result(True, True)
        payload["citation_signals"] = signals
        verdict_gate.write_decision(path, 220, "3630aa55f46c", payload)
        with open(path, encoding="utf-8") as handle:
            decision = json.load(handle)
        self.assertEqual(signals, decision.get("citation_signals"),
                         "the decision file dropped the citation signal")

class TheRunSummaryNamesWhatWasNotCounted(unittest.TestCase):
    """الملاحظة بتتكتب في ملخص الرن، مش في سبب طبقة فاشلة بس.

    الاختبار بيشغّل البرنامج اللي الخطوة بتشغّله، على قرار عدّى: ملف JSON فيه
    `unreadable` وملف ملخص فاضي. اللي بيتأكد منه هو اللي حد بيقراه فعلًا - سطر
    تحذير على الرن، وسطر في الملخص - مش وجود الكلمة في الملف.
    """

    def program(self):
        path = os.path.join(ROOT, ".github", "workflows", "verdict-gate.yml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        chunks = [chunk for chunk in text.split("<<'PY'")
                  if 'decision.get("unreadable")' in chunk]
        self.assertEqual(1, len(chunks),
                         "no step of the gate runs a program that reads the "
                         "unreadable list")
        chunk = chunks[0].split("\n", 1)[1]
        stop = chunk.find("\n          PY")
        self.assertNotEqual(-1, stop, "the program has no terminator")
        return textwrap.dedent(chunk[:stop]) + "\n"

    def run_program(self, decision):
        program = self.program()
        folder = tempfile.mkdtemp()
        with open(os.path.join(folder, "verdict-decision.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(decision, handle)
        summary = os.path.join(folder, "summary.md")
        open(summary, "w").close()
        env = dict(os.environ, GITHUB_STEP_SUMMARY=summary)
        done = subprocess.run([sys.executable, "-c", program], cwd=folder,
                              env=env, capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)
        with open(summary, encoding="utf-8") as handle:
            return done.stdout, handle.read()

    def test_a_passing_decision_still_announces_the_block(self):
        out, summary = self.run_program({
            "pull_request": 524, "head_sha": "a" * 40, "base_sha": "b" * 40,
            "passed": True,
            "unreadable": ["comment 8083420915: a verdict block opens and "
                           "never closes"],
            "layers": {}})
        self.assertIn("::warning::", out,
                      "the block is not announced on the run")
        self.assertIn("8083420915", out)
        self.assertIn("Verdict blocks that were not counted", summary,
                      "the block never reaches the run summary")
        self.assertIn("8083420915", summary)
        # العنوان لوحده بيقول "مش محسوب" من غير ما يقول إيه اللي مش محسوب،
        # والجملة اللي تحته هي اللي بتفرّق بين بلوك مكسور وبلوك مرفوض.
        self.assertIn("unreadable, or readable but refused", summary,
                      "the summary does not say which kinds land here")
        self.assertIn("prose that does not say who wrote it", summary,
                      "the summary does not name the prose refusal")

    def test_a_clean_decision_says_nothing(self):
        out, summary = self.run_program({
            "pull_request": 1, "head_sha": "a" * 40, "base_sha": "b" * 40,
            "passed": True, "unreadable": [], "layers": {}})
        self.assertEqual("", out.strip())
        self.assertEqual("", summary)


HEAD = "34c5d8807f5f05012d29bb523316c5e1b99f9f01"
BASE = "7dd8fe87258b8b79c9e80b0875e59d739bb7fac6"
OTHER = "11684516eb1e28fd5b4bd7db620d66defad88f0e"


class FakeApi(object):
    """The three reads collect() makes, answered without a network."""

    def head_committed_at(self, sha):
        # The head commit is older than every record these cases build, so the
        # issued-at binding is not the fact under test here.
        return verdict_gate.aware("2020-01-01T00:00:00Z")

    repo = "aasememam7800/sardoon"

    def __init__(self, comments):
        # A review record the declarations can cite: an independent review is a
        # comment on the pull request that is itself a record declaring a
        # reviewer, not just any comment id that happens to exist.
        self._comments = list(comments) + [_review_record()]

    def pull(self, number):
        # The author, because the independence rule reads it: a record that
        # names the branch's own author is not an independent review.
        return {"number": number, "base": {"ref": "main", "sha": BASE},
                "user": {"login": "aasememam7800"},
                "created_at": "2026-12-19T21:00:00Z"}

    # الفحوص بتتقري من الـhead نفسه. من التغيير اللي شال طبقة الـreadiness،
    # حكم الكود هو اللي بيحكم على الفحوص كمان - فحالة بتسأل عن الريكورد لازم
    # تقف على أرضية فحوص خضرا، وإلا بترفض بسبب المجموعة الناقصة مش بسبب
    # الريكورد اللي بتسأل عنه. الحالات اللي بتسأل عن الفحوص نفسها عنده
    # FakeApi بتاعها في tests/test_a_verdict_waits_for_the_checks.py.
    checks = tuple({"name": name, "status": "completed", "conclusion": "success",
                    "id": index + 1}
                   for index, name in enumerate(verdict_gate.required_contexts()[0]))

    def get(self, path):
        if path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": BASE}}
        if "/check-runs" in path:
            return {"total_count": len(self.checks),
                    "check_runs": list(self.checks)}
        raise AssertionError("unexpected read: %s" % path)

    def issue_comments(self, number):
        return self._comments


def _review_record():
    """A review comment the declarations can cite: a record plus a reviewer's
    own signature, which is the form that carries a role and an agent identity
    and not the owner's name."""
    payload = {
        # A review of this head on another pull request, cited by the records
        # under test: it must carry a verdict on this head, and it must not
        # itself be a candidate for the pull request being decided.
        "schema": "subflow.verdict/v1", "pr": 999, "layer": "code",
        "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
        "issued_at": "2026-12-19T20:00:00Z", "head_sha": HEAD,
        "base_sha": BASE, "scope": "the independent review this record rests on",
        "evidence": ["read the change"], "not_tested": ["the windowed layer"],
        # A review stands on its own: it declares no review of its own. It used
        # to cite comment 7 here, which is the record under test - a review that
        # cites the thing it reviews is not a second pair of eyes, and the gate
        # now checks the citation in turn rather than one step deep.
    }
    return {"id": 99,
            "body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe independent review of "
                    "this head.\n\n— role: independent-reviewer-B, agent: "
                    "agent-01REVIEW, written by his assistant" % json.dumps(payload),
            "user": {"login": "subflow-review-bot"},
            "created_at": "2026-12-19T20:00:00Z",
            "html_url": "https://github.com/aasememam7800/sardoon/pull/173#c99"}


def comment(body, comment_id=7):
    return {"id": comment_id, "body": body,
            "user": {"login": "aasememam7800"},
            "created_at": "2026-12-19T21:10:00Z",
            "html_url": "https://github.com/aasememam7800/sardoon/pull/173#c%d"
                        % comment_id}


class UnreadableBlocks(unittest.TestCase):
    """بلوك موجود ومش مقروء مش زي بلوك مش موجود: الفحص لازم يقول السبب."""

    def test_a_block_that_is_not_json_is_named_in_the_failure(self):
        api = FakeApi([comment("<!-- subflow-verdict v1\n{not json}\n-->")])
        result = verdict_gate.collect(api, 173, HEAD, {"aasememam7800"})
        reason = result["layers"]["code"]["reason"]
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("were not counted", reason)
        self.assertIn("not JSON", reason)

    def test_a_block_that_never_closes_is_named_in_the_failure(self):
        api = FakeApi([comment("<!-- subflow-verdict v1\n{}")])
        result = verdict_gate.collect(api, 173, HEAD, {"aasememam7800"})
        reason = result["layers"]["readiness"]["reason"]
        self.assertIn("never closes", reason)

    def test_a_broken_readiness_block_fails_readiness_and_leaves_code_alone(self):
        """#536: بلوك مش مقروء بيسقّط الطبقة اللي بيسميها، مش بيتخطاها."""
        rec = {
            "schema": "subflow.verdict/v1", "pr": 173, "layer": "code",
            "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
            "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
            "base_sha": BASE, "scope": "engine.py", "evidence": ["7/7 checks"],
            "not_tested": [],
            "dual_coverage": {"same_person": False,
                              "rests_on": "independent review comment 99",
                              "reviewer": "reviewer-a", "head_sha": HEAD},
        }
        code = signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(rec))
        broken = ('<!-- subflow-verdict v1\n{"layer": "readiness", "pr": 173}'
                  '\n-->')
        api = FakeApi([comment(code, 1), comment(broken, 2)])
        result = verdict_gate.collect(api, 173, HEAD, {"aasememam7800"},
                                      lands=lambda head, tip: (True, ""))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertIn("comment 2", result["layers"]["readiness"]["reason"])

    def test_a_broken_block_naming_no_layer_fails_both(self):
        rec = {
            "schema": "subflow.verdict/v1", "pr": 173, "layer": "code",
            "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
            "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
            "base_sha": BASE, "scope": "engine.py", "evidence": ["7/7 checks"],
            "not_tested": [],
            "dual_coverage": {"same_person": False,
                              "rests_on": "independent review comment 99",
                              "reviewer": "reviewer-a", "head_sha": HEAD},
        }
        ready = dict(rec, layer="readiness", code_comment_id=1)
        api = FakeApi([comment(signed("<!-- subflow-verdict v1\n%s\n-->"
                                     % json.dumps(rec)), 1),
                       comment(signed("<!-- subflow-verdict v1\n%s\n-->"
                                     % json.dumps(ready)), 2),
                       comment("<!-- subflow-verdict v1\n{not json}\n-->", 3)])
        result = verdict_gate.collect(api, 173, HEAD, {"aasememam7800"},
                                      lands=lambda head, tip: (True, ""))
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertIn("comment 3", result["layers"]["code"]["reason"])

    def test_a_verdict_issued_on_another_base_does_not_bind(self):
        rec = {
            "schema": "subflow.verdict/v1", "pr": 173, "layer": "code",
            "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
            "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
            "base_sha": "11684516eb1e28fd5b4bd7db620d66defad88f0e",
            "scope": "engine.py", "evidence": ["7/7 checks"],
            "not_tested": [],
        }
        api = FakeApi([comment("<!-- subflow-verdict v1\n%s\n-->\n\n"
                               "A record with prose, so it is refused for its "
                               "base and not for its shape.\n\n"
                               "\u2014 Aasem Emam, written by his assistant"
                               % json.dumps(rec))])
        # The merge question is answered by a stand-in: a test must not depend
        # on which commits happen to exist in the checkout it runs in.
        result = verdict_gate.collect(
            api, 173, HEAD, {"aasememam7800"},
            lands=lambda head, tip: (False, "the head does not contain the current tip"))
        entry = result["layers"]["code"]
        self.assertFalse(entry["passed"])
        # Two: this record, refused for its base, and the review comment the
        # fixture carries for another pull request, refused for its number.
        self.assertEqual(2, len(entry["refused"]))
        # An older base is only accepted when the head still lands on the tip
        # as the same tree; here nothing can be fetched, so it is refused
        # rather than assumed.
        self.assertIn("does not land as read", entry["refused"][0]["reason"])


class LandsAsReadTests(unittest.TestCase):
    """الشجرة اللي هتنزل لازم تكون الشجرة اللي اتقريت: ده شرط المراجع."""

    HEAD = "a" * 40
    TIP = "b" * 40

    def lands(self, answers):
        calls = []

        def fake_git(*args):
            calls.append(args)
            return answers[args[0]]

        return verdict_gate.LandsAsRead("/nowhere", git=fake_git), calls

    def test_an_ancestor_that_merges_into_its_own_tree_is_accepted(self):
        reader, _calls = self.lands({"fetch": (0, "", ""),
                                     "--version": (0, "git version 2.39.2\n", ""),
                                     "merge-base": (0, "", ""),
                                     "merge-tree": (0, "t" * 40 + "\n", ""),
                                     "rev-parse": (0, "t" * 40 + "\n", "")})
        self.assertEqual(reader(self.HEAD, self.TIP), (True, ""))

    def test_a_head_that_does_not_contain_the_tip_is_refused(self):
        """الشجرة اللي هتنزل مختلفة: الرأس مالوش علاقة بالقمة، والسبب بيتقال."""
        reader, _calls = self.lands({"fetch": (0, "", ""),
                                     "--version": (0, "git version 2.39.2\n", ""),
                                     "merge-tree": (0, "1" * 40 + "\n", ""),
                                     "rev-parse": (0, "2" * 40 + "\n", ""),
                                     "merge-base": (1, "", "")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("does not contain the current tip", why)

    def test_a_merge_that_conflicts_is_refused(self):
        reader, _calls = self.lands({"fetch": (0, "", ""),
                                     "--version": (0, "git version 2.39.2\n", ""),
                                     "merge-base": (0, "", ""),
                                     "merge-tree": (1, "", "CONFLICT")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("does not land cleanly", why)

    def test_a_merge_tree_that_differs_from_the_head_tree_is_refused(self):
        reader, _calls = self.lands({"fetch": (0, "", ""),
                                     "--version": (0, "git version 2.39.2\n", ""),
                                     "merge-base": (0, "", ""),
                                     "merge-tree": (0, "1" * 40 + "\n", ""),
                                     "rev-parse": (0, "2" * 40 + "\n", "")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("is not the head tree", why)

    def test_a_commit_that_cannot_be_fetched_is_refused_not_assumed(self):
        reader, _calls = self.lands({"fetch": (1, "", "fatal: could not fetch")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("could not be fetched", why)

    def test_the_answer_is_asked_once_per_pair(self):
        reader, calls = self.lands({"fetch": (0, "", ""),
                                    "--version": (0, "git version 2.39.2\n", ""),
                                    "merge-base": (0, "", ""),
                                    "merge-tree": (0, "t" * 40 + "\n", ""),
                                    "rev-parse": (0, "t" * 40 + "\n", "")})
        reader(self.HEAD, self.TIP)
        reader(self.HEAD, self.TIP)
        # fetch, the version question, merge-tree and rev-parse: one round of
        # questions per pair, and the second call is the cached answer.
        self.assertEqual(len(calls), 4, "the same pair was asked twice: %r" % (calls,))

    def test_an_old_git_is_refused_and_the_refusal_names_its_version(self):
        """مفيش بديل: القياس إما merge-tree أو رفض بيقول النسخة اللي لقاها."""
        reader, calls = self.lands({"fetch": (0, "", ""),
                                    "--version": (0, "git version 2.37.1\n", "")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("2.37.1", why)
        self.assertIn("2.38", why)
        self.assertEqual([call[0] for call in calls], ["fetch", "--version"],
                         "an old git still ran a merge instead of being refused: %r"
                         % (calls,))

    def test_a_vendor_suffixed_version_parses_and_the_merge_still_runs(self):
        """Apple git prints `git version 2.39.3 (Apple Git-148)`, and it works."""
        reader, calls = self.lands({"fetch": (0, "", ""),
                                    "--version": (0, "git version 2.39.3 (Apple Git-148)\n", ""),
                                    "merge-tree": (0, "t" * 40 + "\n", ""),
                                    "rev-parse": (0, "t" * 40 + "\n", "")})
        self.assertEqual(reader(self.HEAD, self.TIP), (True, ""))
        self.assertIn("merge-tree", [call[0] for call in calls],
                      "a supported suffixed git was refused instead of measured: %r"
                      % (calls,))

    def test_a_version_line_with_no_numbers_is_still_refused(self):
        """The negative control: the fix must not turn an unknown into a pass."""
        reader, calls = self.lands({"fetch": (0, "", ""),
                                    "--version": (0, "git version unknown\n", "")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("2.38", why)
        self.assertIn("git version unknown", why)
        self.assertEqual([call[0] for call in calls], ["fetch", "--version"],
                         "an unparseable version still ran a merge: %r" % (calls,))

    def test_an_unreadable_git_version_is_refused_and_quotes_what_it_got(self):
        reader, _calls = self.lands({"fetch": (0, "", ""),
                                     "--version": (1, "", "fatal: not a git")})
        ok, why = reader(self.HEAD, self.TIP)
        self.assertFalse(ok)
        self.assertIn("2.38", why)
        self.assertIn("unreadable git version", why)


def signed(body, name="Aasem Emam"):
    """A comment the way a real record arrives: prose, then the signature."""
    return (body + "\n\nThis is the record for this head, and this is why it "
            "says what it says.\n\n\u2014 %s, written by his assistant" % name)


class WhichLayerABrokenBlockBelongsTo(unittest.TestCase):
    """#536: طبقة البلوك المكسور بتتقرا من جوه البلوك نفسه، مش من غيره."""

    def test_an_example_after_the_block_does_not_decide_its_layer(self):
        body = ('<!-- subflow-verdict v1\n{"pr": 173, "verdict": "reject"}\n'
                '--&gt;\n```\n\nThe shape, for reference:\n\n```\n'
                '<!-- subflow-verdict v1\n{"layer": "readiness"}\n-->\n```\n')
        found = verdict_gate.blocks(body)
        self.assertEqual(2, len(found))
        self.assertEqual([], verdict_gate.layers_in_block(found[0]["text"]))
        self.assertEqual(["readiness"],
                         verdict_gate.layers_in_block(found[1]["text"]))

    def test_a_block_that_names_its_layer_keeps_it_against_later_prose(self):
        body = ('<!-- subflow-verdict v1\n{"layer": "code", "pr": 173}\n'
                '--&gt;\n```\n\nReadiness was checked separately, and the '
                'readiness record is the next comment.\n')
        found = verdict_gate.blocks(body)
        self.assertEqual(["code"],
                         verdict_gate.layers_in_block(found[0]["text"]))

    def test_a_readiness_block_is_read_as_readiness(self):
        body = ('<!-- subflow-verdict v1\n{"layer": "readiness", "pr": 173}\n'
                '--&gt;\n```\n')
        found = verdict_gate.blocks(body)
        self.assertEqual(["readiness"],
                         verdict_gate.layers_in_block(found[0]["text"]))

    def test_a_block_that_names_both_layers_is_charged_to_both(self):
        """The fail-safe: an unreadable block that names both fails both.

        A block copied from another layer and half edited is the shape: the
        field says one thing, the text inside says the other, and neither can
        be trusted because the block cannot be read.
        """
        body = ('<!-- subflow-verdict v1\n{"layer": "code", "pr": 173,\n'
                ' "layer": "readiness"\n--&gt;\n```\n')
        found = verdict_gate.blocks(body)
        self.assertEqual(["code", "readiness"],
                         verdict_gate.layers_in_block(found[0]["text"]))


def code_record(**overrides):
    rec = {
        "schema": "subflow.verdict/v1", "pr": 173, "layer": "code",
        "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
        "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
        "base_sha": BASE, "scope": "engine.py", "evidence": ["7/7 checks"],
        "not_tested": [],
        "dual_coverage": {"same_person": False,
                          "rests_on": "independent review comment 99",
                          "reviewer": "reviewer-a", "head_sha": HEAD},
    }
    rec.update(overrides)
    return rec


PROSE = ("This is the record for this head, and this is why it says what it "
         "says.\n\n\u2014 Aasem Emam, written by his assistant\n\n")


class OneCommentTwoBlocks(unittest.TestCase):
    """#536: تعليق فيه بلوكين - اللي مااتقريش بيتحسب على طبقه هو بس.

    الطبقة كانت بتتاخد من أول بلوك في التعليق، فبلوك readiness مكسور بعد بلوك
    code سليم كان بيتحسب على code والـreadiness بتعدي. دي نفس الفتحة اللي
    الباتش موجود عشانها، لسه مفتوحة.
    """

    def collect(self, comments):
        api = FakeApi(comments)
        return verdict_gate.collect(api, 173, HEAD, {"aasememam7800"},
                                    lands=lambda head, tip: (True, ""))

    def test_a_readable_code_block_then_an_unreadable_readiness_block(self):
        body = (PROSE
                + "<!-- subflow-verdict v1\n%s\n-->\n\n" % json.dumps(code_record())
                + "<!-- subflow-verdict v1\n{\"layer\": \"readiness\", "
                  "\"pr\": 173")
        result = self.collect([comment(body, 1)])
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertIn("never closes", result["layers"]["readiness"]["reason"])

    def test_an_unreadable_block_then_an_invalid_record_does_not_crash(self):
        """v3 raised UnboundLocalError here: a parse failure fell through to
        the append with whatever the previous record left in `validated`."""
        body = (PROSE
                + "<!-- subflow-verdict v1\n{\"layer\": \"code\", "
                  "\"pr\": 173\n--&gt;\n```\n\n"
                + "<!-- subflow-verdict v1\n{\"schema\": "
                  "\"subflow.verdict/v1\", \"pr\": 173, "
                  "\"layer\": \"code\"}\n-->\n")
        result = self.collect([comment(body, 1)])
        self.assertIsNone(result["layers"]["code"]["chosen"])
        self.assertFalse(result["layers"]["code"]["passed"])

    def test_an_unsigned_block_is_not_a_candidate(self):
        """A refused record is not a choice: `chosen` stays None."""
        body = ("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(code_record()))
        result = self.collect([comment(body, 1)])
        self.assertIsNone(result["layers"]["code"]["chosen"])
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("only a verdict block", " ".join(result["problems"]))

    def test_an_unreadable_code_block_takes_readiness_with_it(self):
        body = (PROSE
                + "<!-- subflow-verdict v1\n{\"layer\": \"code\", "
                  "\"pr\": 173")
        result = self.collect([comment(body, 1)])
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertFalse(result["layers"]["readiness"]["passed"])
        self.assertIn("never closes", result["layers"]["code"]["reason"])


class AUnexpandedRequiredContext(unittest.TestCase):
    """سياق مطلوب اسمه لسه قالب matrix ما اتوسّعش (رُصد على #673).

    On head #673 the required contexts came back literally as
    `tests (shard ${{ matrix.shard }} of 4)`: no shard job existed under that
    name, no shard ran, and the head could still be read as having its tests
    green. A required name that is still a template is a check nobody reports.
    """

    def records(self):
        code = {
            "schema": "subflow.verdict/v1", "pr": 173, "layer": "code",
            "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
            "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
            "base_sha": BASE, "scope": "engine.py", "evidence": ["7/7 checks"],
            "not_tested": [],
            "dual_coverage": {"same_person": False,
                              "rests_on": "independent review comment 99",
                              "reviewer": "reviewer-a", "head_sha": HEAD},
        }
        ready = dict(code)
        ready.update({"layer": "readiness", "code_comment_id": 1,
                      "issued_at": "2026-12-19T21:11:00Z"})
        return (signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(code)),
                signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(ready)))

    def decide(self, required, run=("build",)):
        code, ready = self.records()
        api = FakeApi([comment(code, 1), comment(ready, 2)])
        api.checks = tuple({"name": name, "status": "completed",
                            "conclusion": "success", "id": index}
                           for index, name in enumerate(run, 1))
        return verdict_gate.collect(
            api, 173, HEAD, {"aasememam7800"},
            lands=lambda head, tip: (True, ""), required=required)

    def test_a_required_context_that_is_still_a_template_fails_the_code_verdict(self):
        result = self.decide(["build",
                              "tests (shard ${{ matrix.shard }} of 4)"])
        self.assertFalse(result["layers"]["code"]["passed"],
                         "a required context that is still a matrix template "
                         "passed: no job can ever report it")
        self.assertIn("workflow template that never expanded",
                      result["layers"]["code"]["reason"])
        self.assertIn("tests (shard ${{ matrix.shard }} of 4)",
                      result["layers"]["code"]["reason"])

    def test_the_same_set_with_the_names_expanded_passes(self):
        result = self.decide(["build", "tests (shard 1 of 4)"],
                             run=("build", "tests (shard 1 of 4)"))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))


class AnUnreadableBlockCannotWaiveTheFailClosedRule(unittest.TestCase):
    """#536: مفيش نص جوه بلوك مكسور بيعدّيه.

    The gate used to read a head out of an unreadable block's own text and
    exclude the block when that head was not the one under judgement. The peer
    side proposed the exception, measured it, and withdrew it: a readable
    record naming another head is already kept out by binding, and reading a
    sha out of raw text is a guess in the one place whose job is not to guess.
    So the rule is one sentence - an unreadable block fails its layer - and
    these cases pin the text that used to buy a pass.
    """

    OTHER = "0123456789abcdef0123456789abcdef01234567"

    def collect(self, comments):
        api = FakeApi(comments)
        return verdict_gate.collect(api, 173, HEAD, {"aasememam7800"},
                                    lands=lambda head, tip: (True, ""))

    def broken(self, text=""):
        return ("<!-- subflow-verdict v1\n{\"layer\": \"code\", \"pr\": 173"
                + text + "\n--&gt;\n```\n")

    def valid_code(self):
        return signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(code_record()))

    def assert_no_text_buys_a_pass(self, text):
        result = self.collect([comment(self.valid_code(), 1),
                               comment(self.broken(text), 2)])
        reason = result["layers"]["code"]["reason"]
        self.assertFalse(result["layers"]["code"]["passed"], text)
        self.assertIn("were not counted", reason)
        self.assertNotIn(self.OTHER, reason)
        self.assertNotIn("does not govern", " ".join(result["problems"]))

    def assert_a_block_about_another_head_decides_nothing(self, text):
        """A verdict is about one head, so a block about another decides nothing.

        The rule used to be that an unreadable block always failed the layer it
        named. That let a stale block about a head that no longer exists hold a
        fresh head down - measured on 28 December, where a reviewer's block
        about an old head kept a pull request with a valid approve from merging.
        A block that names a different head is named in the log now and the
        readable record decides.
        """
        result = self.collect([comment(self.valid_code(), 1),
                               comment(self.broken(text), 2)])
        layer = result["layers"]["code"]
        self.assertTrue(layer["passed"],
                        "a block about another head decided this one: %s"
                        % layer.get("reason"))
        self.assertIn(self.OTHER[:8], str(layer.get("reason") or "") + " "
                      + str(layer.get("uncounted") or ""),
                      "the ignored block was dropped instead of named")

    def test_a_sha_outside_the_head_sha_key_is_not_read_as_the_head(self):
        """Only the `head_sha` key binds a block to a head.

        A bare sha, or a sentence about a head, says nothing the gate can bind:
        the block is treated as ours and fails closed, which is the safe side.
        """
        self.assert_no_text_buys_a_pass(
            "\n# the head under review was %s" % self.OTHER)

    def test_a_sentence_about_another_head_does_not_bind_the_block(self):
        self.assert_no_text_buys_a_pass(
            "\nthis block was written about head %s, not this one" % self.OTHER)

    def test_a_line_that_looks_like_a_head_field_decides_nothing(self):
        self.assert_a_block_about_another_head_decides_nothing(
            ', "head_sha": "%s"' % self.OTHER)

    def test_a_block_with_nothing_in_it_fails_the_same_way(self):
        self.assert_no_text_buys_a_pass("")

    def test_a_sha_outside_the_block_is_not_read_at_all(self):
        body = ("the head this was written for is %s\n" % self.OTHER) + self.broken("")
        result = self.collect([comment(self.valid_code(), 1), comment(body, 2)])
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("were not counted", result["layers"]["code"]["reason"])

    def test_a_block_naming_no_layer_fails_both(self):
        body = "<!-- subflow-verdict v1\n{\"pr\": 173\n--&gt;\n```\n"
        result = self.collect([comment(body, 2)])
        for layer in ("code", "readiness"):
            self.assertFalse(result["layers"][layer]["passed"], layer)
            self.assertIn("were not counted", result["layers"][layer]["reason"])

    def test_a_readable_record_for_another_head_is_kept_out_by_binding(self):
        """The one path that still keeps an old record out, and it is enough."""
        other = signed("<!-- subflow-verdict v1\n%s\n-->"
                       % json.dumps(code_record(head_sha=self.OTHER)))
        together = self.collect([comment(other, 1), comment(self.valid_code(), 2)])
        self.assertTrue(together["layers"]["code"]["passed"],
                        together["layers"]["code"].get("reason"))
        self.assertEqual(together["layers"]["code"]["chosen"]["comment_id"], 2)
        alone = self.collect([comment(other, 1)])
        self.assertFalse(alone["layers"]["code"]["passed"])
        self.assertNotIn("were not counted", alone["layers"]["code"]["reason"])


class ARecordHasToSayWhoSaysIt(unittest.TestCase):
    """The door: a comment on the pull request, read by collect(), decided by the gate.

    The hole this closes was not in the parser. A well-formed block posted by
    anyone from the shared account was counted as a verdict, which is how five
    records signed with a name that is not the issuer's came to sit on pull
    requests as if they were the issuer's. So these cases go through collect(),
    the way the gate reads comments, and they assert on the reason the gate
    gives rather than on an exception.
    """

    def record(self, layer="code"):
        return {
            "schema": "subflow.verdict/v1", "pr": 173, "layer": layer,
            "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
            "issued_at": "2026-12-19T21:09:00Z", "head_sha": HEAD,
            "base_sha": BASE, "scope": "engine.py", "evidence": ["7/7 checks"],
            "not_tested": [],
            # The comment this record is posted as is id 7 in this fixture, and
            # the declaration cites it: a citation has to name a comment the
            # pull request actually carries.
            "dual_coverage": {"same_person": False,
                              "rests_on": "independent review comment 99",
                              "reviewer": "reviewer-a", "head_sha": HEAD},
        }

    def decide(self, body):
        api = FakeApi([comment(body)])
        return verdict_gate.collect(
            api, 173, HEAD, {"aasememam7800"},
            lands=lambda head, tip: (True, ""))

    def block(self, layer="code"):
        return "<!-- subflow-verdict v1\n%s\n-->" % json.dumps(self.record(layer))

    def test_a_signature_naming_someone_else_is_refused_with_both_names(self):
        result = self.decide(signed(self.block(), name="Mohamed"))
        entry = result["layers"]["code"]
        self.assertFalse(entry["passed"])
        reason = " ".join(result["problems"])
        self.assertIn("Mohamed", reason)
        self.assertIn("aasememam7800", reason)

    def test_a_comment_that_is_only_a_block_is_refused(self):
        result = self.decide(self.block())
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("only a verdict block", " ".join(result["problems"]))

    def test_a_record_with_prose_and_the_right_signature_still_passes(self):
        result = self.decide(signed(self.block("code")))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertEqual([], result["problems"])

    def test_a_signature_without_the_phrase_is_refused(self):
        body = self.block() + "\n\n\u2014 Aasem Emam\n"
        result = self.decide(body)
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("written by his assistant", " ".join(result["problems"]))


    def test_the_author_comes_from_the_pull_request(self):
        """The author line is what this rule turns on, so it is measured here.

        If the gate ever passes an empty author again, this case passes the
        record it must refuse - which is how the line was empty for a night.
        """
        rec = self.record()
        rec["dual_coverage"]["reviewer"] = "aasememam7800 (independent reviewer B)"
        body = signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(rec))
        result = self.decide(body)
        self.assertFalse(result["layers"]["code"]["passed"],
                         "a record naming the pull request's own author with a role "
                         "beside the login passed: the author never reached the rule")
        self.assertIn("the author's own", result["layers"]["code"]["reason"])


    def test_the_comment_set_comes_from_the_pull_request(self):
        """A citation that names a comment this pull request does not carry fails.

        If the gate ever supplies an empty comment set again, this record passes
        - which is the same hole as an empty author.
        """
        rec = self.record()
        rec["dual_coverage"]["rests_on"] = "independent review comment 999999"
        body = signed("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(rec))
        result = self.decide(body)
        self.assertFalse(result["layers"]["code"]["passed"],
                         "a record citing a comment that is not on the pull request "
                         "passed: the comment set never reached the rule")
        self.assertIn("cites no comment on this pull request",
                      result["layers"]["code"]["reason"])

class TheExitCodeIsNotTheDecision(unittest.TestCase):
    """الحكم المحجوب بيطلع exit 0، لأن الـcheck هو اللي بيحمل الأحمر.

    العدد اللي كان بيتحسب في `main` ماكانش بيتقرا: الخروج لازم يفضل صفر في
    الحالتين، لأن جوب انهار بيسيب check مطلوب ناقص، وده فشل مختلف وأسوأ من
    check أحمر. الاختبار ده بيثبت العقد ده صريح بدل ما يسيب العدد الميت.
    """

    def test_a_blocked_pull_request_still_exits_zero(self):
        import contextlib
        import io
        from unittest import mock
        event = {"pull_request": {"number": 259, "head": {"sha": "a" * 40}}}
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        try:
            json.dump(event, handle)
            handle.close()
            blocked = result(False, False)
            blocked["independent_issuers"] = False
            with mock.patch.object(verdict_gate, "Api", lambda *a, **k: object()), \
                    mock.patch.object(verdict_gate, "collect",
                                      lambda *a, **k: blocked), \
                    mock.patch.object(verdict_gate, "read_issuers",
                                      lambda *a, **k: set()):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = verdict_gate.main(["--event", handle.name,
                                              "--event-name", "pull_request_target",
                                              "--repo", "owner/repo"])
        finally:
            os.unlink(handle.name)
        self.assertEqual(code, 0,
                         "a blocked decision turned into a crashed workflow")


class TheSeenCountIsReadNotHandedIn(unittest.TestCase):
    """الرقم اللي في القرار بييجي من الـhead، مش من التست اللي بيحطه بإيده.

    `write_decision` بتقرا `checks_seen`، ولو محدش بيحطها في النتيجة بتفضل صفر:
    القرار يقول «شفت ٠ تشغيل» وهو شايف واحد وعشرين، واللي بيقرا بعدين ما يقدرش
    يفرّق بين بوابة ما شافتش الفحوص وبوابة شافتها وعدّت. السطر ده بيسأل
    `collect()` نفسه، اللي بيقرا الفحوص من الـAPI، ويقارن بالعدد اللي الـhead
    بيرجّعه.
    """

    def test_the_decision_counts_the_check_runs_the_head_reports(self):
        api = FakeApi([])
        api.checks = (
            {"id": 1, "name": "tests (shard 1 of 4)", "status": "in_progress"},
            {"id": 2, "name": "build", "status": "completed",
             "conclusion": "success"},
            {"id": 3, "name": "upgrade", "status": "completed",
             "conclusion": "failure"},
        )
        built = verdict_gate.collect(api, 173, HEAD, {"aasememam7800"})
        self.assertEqual(
            3, built.get("checks_seen"),
            "collect() did not record how many check runs it saw on the head")
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "verdict-decision.json")
        verdict_gate.write_decision(path, 173, HEAD, built)
        with open(path, encoding="utf-8") as handle:
            decision = json.load(handle)
        self.assertEqual(
            3, decision["checks"]["seen"],
            "the decision says it saw %r check runs; the head reports 3"
            % (decision["checks"]["seen"],))
        self.assertEqual(["tests (shard 1 of 4)"], decision["checks"]["pending"])
        self.assertEqual(["upgrade"], decision["checks"]["failed"])


class TheGateReadsTheWholeHead(unittest.TestCase):
    """A context another workflow created is on the head, and must be seen.

    `filter=latest` returns the newest run inside one check suite, so a job
    that another workflow reports - `Timings table matches the run` from
    build-windows - was invisible to the gate, which then said a required
    check "did not run" while it was green on the head. The ruleset read the
    gate's answer and refused every merge.
    """

    def test_the_check_read_does_not_narrow_to_one_suite(self):
        seen = []

        class Recorder(object):
            repo = FakeApi.repo

            def get(self, path):
                seen.append(path)
                return {"check_runs": []}

        verdict_gate.head_checks(Recorder(), "a" * 40)
        self.assertTrue(seen)
        for path in seen:
            self.assertNotIn("filter=latest", path,
                             "the read is narrowed to one check suite: " + path)

    def test_the_newest_run_per_name_wins_across_suites(self):
        runs = [
            {"id": 10, "name": "Timings table matches the run",
             "status": "completed", "conclusion": "success"},
            {"id": 11, "name": "static", "status": "completed",
             "conclusion": "failure"},
            {"id": 12, "name": "static", "status": "completed",
             "conclusion": "success"},
        ]

        class Api(object):
            repo = FakeApi.repo

            def get(self, path):
                return {"check_runs": list(runs)}

        pending, failed, newest = verdict_gate.head_checks(Api(), "a" * 40)
        self.assertEqual(failed, [], "a superseded failure decided the head")
        self.assertIn("Timings table matches the run", newest)
        self.assertEqual(pending, [])


if __name__ == "__main__":
    unittest.main()
