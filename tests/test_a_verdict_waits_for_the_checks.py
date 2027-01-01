# -*- coding: utf-8 -*-
"""A verdict is not decided while the head's checks are still running.

The rule is about a set of checks that is not finished, not about any one
incident: a decision taken while the head's checks are still running is a
decision on evidence that does not exist yet, and a gate that can decide on an
incomplete set is worse than no gate, because everything else trusts it.

An earlier version of this paragraph told the story of #620 as the reason. That
story was withdrawn: the shard was not running when the verdict was signed - it
had concluded successfully a minute and forty-four seconds earlier - and the
failure afterwards was on the merge commit, not the head. The rules below do not
depend on that incident and are stated without it.

Two rules, and this file holds both:

- the decision waits: while any check on the head is still running, the
  readiness layer does not pass, and its reason names what it is waiting for;
- a success does not survive a later failure: once a check on the head has
  concluded with a failure, the readiness layer does not pass either, even
  though the records themselves are still valid.

What this does not prove: that the workflow re-decides when a check finishes
later. That is the trigger half, and it is checked in the workflow's own tests.
"""
import datetime
import io
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import verdict_gate  # noqa: E402

HEAD = "85e7603580d81593ffe3a1636d556b11d6ca0c1c"
BASE = "7d4093f49fc208da88b613893717e1896394c891"
TRIAL = "34b2ea27c1e0a039314e35aedce623d98f643ae3"


def record(layer, comment_id):
    payload = {
        "schema": "subflow.verdict/v1", "pr": 582, "layer": layer,
        "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
        "issued_at": "2026-12-26T16:40:00Z", "head_sha": HEAD,
        "base_sha": BASE, "tested_merge_sha": TRIAL,
        "scope": "the guards bundle", "evidence": ["129 tests pass"],
        "not_tested": ["Windows"],
        # A record rests on an independent review by declaring it, because every
        # record is posted from one shared account by his choice.
        "dual_coverage": {"same_person": False,
                          "rests_on": "independent review comment 99",
                          "reviewer": "reviewer-a", "head_sha": HEAD},
    }
    if layer == "readiness":
        payload["code_comment_id"] = 1
    body = ("<!-- subflow-verdict v1\n%s\n-->" % json.dumps(payload))
    return {"id": comment_id, "body": body + "\n\nThis record names the head it "
            "binds and the checks it was written on.\n\n\u2014 Aasem Emam, "
            "written by his assistant",
            "user": {"login": "aasememam7800"},
            "created_at": "2026-12-26T16:41:00Z",
            "html_url": "https://github.com/aasememam7800/sardoon/pull/582#c%d"
                        % comment_id}


def author_record(layer, comment_id):
    """نفس الريكورد، بس بالدور اللي بيتقال: كاتب. ده اللي على #871 و#872."""
    built = record(layer, comment_id)
    payload = json.loads(built["body"].split("subflow-verdict v1\n", 1)[1]
                         .split("\n-->", 1)[0])
    payload["role"] = "author"
    built["body"] = ("<!-- subflow-verdict v1\n%s\n-->\n\nA record from the "
                     "author of the change." % json.dumps(payload))
    return built


def review_comment(comment_id=99):
    """A code record that declares an independent reviewer, for citations."""
    payload = {
        "schema": "subflow.verdict/v1", "pr": 582, "layer": "code",
        "verdict": "approve", "role": "reviewer", "issuer": "aasememam7800",
        "issued_at": "2026-12-26T15:00:00Z", "head_sha": HEAD,
        "base_sha": BASE, "tested_merge_sha": TRIAL,
        "scope": "the independent review this record rests on",
        "evidence": ["read the change"], "not_tested": ["Windows"],
        # The review itself declares no review of its own: a review that cites
        # something is a link, not a standalone review, and the chain check
        # follows it. This fixture is the standalone one.
    }
    return {"id": comment_id,
            "body": "<!-- subflow-verdict v1\n%s\n-->\n\nThe independent review of "
                    "this head.\n\n— role: independent-reviewer-B, agent: "
                    "agent-01REVIEW, written by his assistant" % json.dumps(payload),
            # من حساب تاني: تعليق من صاحب الفرع مش مراجعة مستقلة، حتى لو جواه
            # ريكورد. ده اللي بيفرّق بين «اسم ظاهر» و«مراجعة موجودة».
            "user": {"login": "subflow-review-bot"},
            "created_at": "2026-12-26T16:41:00Z",
            "html_url": "https://github.com/aasememam7800/sardoon/pull/582#c%d"
                        % comment_id}


class FakeApi(object):
    """The reads collect() makes, plus the head's check runs."""

    def head_committed_at(self, sha):
        # The head commit is older than every record these cases build, so the
        # issued-at binding is not the fact under test here.
        return verdict_gate.aware("2020-01-01T00:00:00Z")

    repo = "aasememam7800/sardoon"

    def __init__(self, comments, checks):
        # A review record the declarations can cite: the cited comment has to be
        # a record declaring a reviewer, not just any comment on the pull request.
        self._comments = list(comments) + [review_comment(99)]
        self._checks = checks

    def pull(self, number):
        return {"number": number, "base": {"ref": "main", "sha": BASE},
                "created_at": "2026-12-26T16:00:00Z"}

    def get(self, path):
        if path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": BASE}}
        if "/check-runs" in path:
            return {"total_count": len(self._checks), "check_runs": self._checks}
        raise AssertionError("unexpected read: %s" % path)

    def issue_comments(self, number):
        return self._comments

    def commit_parents(self, sha):
        # الـtrial دمج الـhead في الـbase: أول أب هو الـbase والتاني هو الـhead،
        # والـhead نفسه بيتفرّع من الـbase. ده الشكل اللي `bind` بيتحقق منه.
        if sha == TRIAL:
            return [BASE, HEAD]
        return [BASE]


def check(name, status, conclusion=None, check_id=1):
    return {"id": check_id, "name": name, "status": status,
            "conclusion": conclusion, "app": {"slug": "github-actions"}}


def required_green():
    """المجموعة اللي الـruleset بيطلبها، كلها خضراء - أرضية كل حالة هنا."""
    return [check(name, "completed", "success")
            for name in verdict_gate.required_contexts()[0]]


def decide(checks, with_required=True):
    checks = list(checks)
    if with_required:
        # الفحص اللي الحالة بتتكلم عنه بيحل محل نظيره في المجموعة، مش بيتضاف
        # جنبه: الاتنين بنفس الاسم، والـnewest بيفضل الأعلى id.
        named = {c["name"] for c in checks}
        checks = [c for c in required_green() if c["name"] not in named] + checks
    api = FakeApi([record("code", 1), record("readiness", 2)], checks)
    return verdict_gate.collect(api, 582, HEAD, {"aasememam7800"},
                                lands=lambda head, tip: (True, ""))


def decide_with_an_author_record(checks):
    """نفس القرار، بس الريكورد الوحيد على الـhead من الكاتب."""
    checks = list(checks)
    named = {c["name"] for c in checks}
    checks = [c for c in required_green() if c["name"] not in named] + checks
    api = FakeApi([author_record("code", 1)], checks)
    return verdict_gate.collect(api, 582, HEAD, {"aasememam7800"},
                                lands=lambda head, tip: (True, ""))


class TheDecisionWaitsForTheChecks(unittest.TestCase):

    def test_a_running_shard_holds_the_code_verdict(self):
        result = decide([
            check("tests (shard 1 of 4)", "in_progress"),
            check("static", "completed", "success"),
        ])
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed while a check was still running")
        self.assertIn("tests (shard 1 of 4)", layer["reason"],
                      "the reason does not name the check it is waiting for")

    def test_a_running_shard_and_an_author_record_both_get_named(self):
        """حاجتين واقفين على نفس الـhead: الاتنين بيتقالوا، والترتيب ثابت.

        الـshard لسه شغال، والريكورد الوحيد من الكاتب - الحالتين حقيقيين في
        نفس اللحظة. لو السبب قال واحدة بس، اللي بيقرا بيصلّحها ويكتشف التانية
        بعدين: ينتظر الشارد فيلاقي الرفض، أو ينشر ريكورد ويلاقي الشارد لسه
        شغال. الحالة دي بتتأكد إن الاتنين مذكورين، مش أنهي واحد أغلب.
        """
        result = decide_with_an_author_record([
            check("tests (shard 1 of 4)", "in_progress"),
        ])
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"], layer)
        self.assertIn("tests (shard 1 of 4)", layer["reason"], layer["reason"])
        self.assertIn("no reviewer record at this head", layer["reason"],
                      layer["reason"])
        # والحالة الموجبة: الشرط بيظهر لما الريكوردات تكون هي المشكلة فعلًا. من
        # غير السطر ده، تعطيل الـcapture ما بيكسرش أي حالة - الفشل المغلق بيسيب
        # الجملة صح، فالشرط بيختفي من غير ما حد ياخد باله.
        self.assertIn("the records do not decide the code layer, which needs a person",
                      layer["reason"], layer["reason"])
        self.assertLess(layer["reason"].index("tests (shard 1 of 4)"),
                        layer["reason"].index("no reviewer record at this head"),
                        "the running check has to come first: it is the one that "
                        "resolves by itself")

    def test_a_missing_required_check_is_not_reported_as_a_records_problem(self):
        """فحص مطلوب ناقص وشارد لسه شغال: الاتنين فحوص، ومفيش كلمة عن الريكوردات.

        الحالة اللي المراجع لقاها: الطبقة كانت مرفوضة لسبب فحوص، والضم لزق عليها
        جملة «الريكوردات ما بتحكمش» - والريكوردات ما كانش فيها حاجة غلط. السبب
        الغلط بيبعت اللي بيقرا يدوّر في المكان الغلط.

        الفيكستشر هنا لازم يفرّق: كل فحص بـ`check_id` مختلف، لأن الفيكستشرات
        اللي بتشارك id واحد بتتجمّع في الـdedupe، فالحالة ما بتتحققش أصلًا.
        """
        expected = list(verdict_gate.required_contexts()[0])
        waiting, missing = expected[0], expected[1]
        checks = [check(name, "completed", "success", check_id=100 + i)
                  for i, name in enumerate(expected)
                  if name not in (waiting, missing)]
        checks.append(check(waiting, "in_progress", check_id=999))
        api = FakeApi([record("code", 1)], checks)
        result = verdict_gate.collect(api, 582, HEAD, {"aasememam7800"},
                                      lands=lambda head, tip: (True, ""))
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"], layer)
        self.assertIn(waiting, layer["reason"], layer["reason"])
        self.assertIn(missing, layer["reason"], layer["reason"])
        self.assertNotIn("the records do not decide the code layer", layer["reason"],
                         "a check-side refusal was reported as a records problem: %s"
                         % layer["reason"])

    def test_the_approval_sentence_is_not_joined_as_a_refusal(self):
        """جملة النجاح ما بتتحولش لسبب فشل.

        لما الريكوردات تكون ناجحة، `code["reason"]` في وقت الضم هي جملة
        الموافقة. الضم كان بيلزقها كأنها حقيقة من ناحية الفحوص، فالسطر يطلع
        `... tests (shard 1 of 4). Approve verdict from ...` - جملة غلط بشكل
        جديد، والمراجع كان هيلاقيها بعدين.
        """
        result = decide([check("tests (shard 1 of 4)", "in_progress")])
        reason = result["layers"]["code"]["reason"]
        self.assertIn("tests (shard 1 of 4)", reason, reason)
        self.assertNotIn("approve verdict from", reason.lower(), reason)

    def test_a_queued_check_holds_it_too(self):
        result = decide([check("build", "queued")])
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertIn("build", result["layers"]["code"]["reason"])

    def test_a_failed_check_holds_it_even_though_the_records_are_valid(self):
        result = decide([
            check("tests (shard 1 of 4)", "completed", "failure"),
            check("static", "completed", "success"),
        ])
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed on a head whose check had failed")
        self.assertIn("tests (shard 1 of 4)", layer["reason"])

    def test_every_check_concluded_and_green_lets_it_pass(self):
        result = decide([
            check("tests (shard 1 of 4)", "completed", "success"),
            check("static", "completed", "success"),
            # الفحص المطلوب لازم يكون success: الـskipped بقى مش عدّاد
            # (شوف test_a_skipped_required_check_is_not_a_pass).
            check("docs references resolve", "completed", "success"),
        ])
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))

    def test_the_job_that_decides_is_not_waited_for(self):
        # الحكم بيتحسب جوّه الجوب ده، وفحصه على الـhead لسه in_progress وهو
        # بيقرر. لو ما اتستثناش، الجاهزية ما تعدّيش أبدًا - وده كان عيب في أول
        # head: القايمة كانت فيها اسمين والجوب التالت ناقص.
        result = decide([
            check("verdict gate (hands the two layers over)", "in_progress"),
            check("static", "completed", "success"),
        ])
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))

    def test_the_gates_own_contexts_are_not_waited_for(self):
        # verdict/code وverdict/readiness هما الفحص اللي بيقرا الريكوردات،
        # فانتظارهم هنا يعني انتظار الحكم نفسه: لازم يتخطّوا.
        result = decide([
            check("verdict/code", "in_progress"),
            check("verdict/readiness", "in_progress"),
            check("static", "completed", "success"),
        ])
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))


class TheDeviceCheckIsInTheRequiredSet(unittest.TestCase):
    """فحص الجهاز الحقيقي بيوقف الدمج زي أي فحص مطلوب تاني.

    القرار اللي بيمنع إن حد يعدّل ده من غير ما ياخد باله: الڤيتو بتاع الفحص
    ده عايش في المجموعة المطلوبة، مش في طبقة تانية.
    """

    def test_a_device_check_that_did_not_run_refuses_the_code_layer(self):
        required = [name for name in verdict_gate.required_contexts()[0]
                    if name != "Qt tests on the real Windows display"]
        # with_required=False: الحالة دي بتدّي المجموعة بنفسها. الافتراضي
        # بيحلّ الفحوص الناقصة بفحوص خضرا، فكان هيضيف فحص الجهاز ويخلّي
        # الحالة تعدّي وهي بتقيس العكس.
        result = decide([check(name, "completed", "success") for name in required],
                        with_required=False)
        self.assertFalse(result["layers"]["code"]["passed"],
                         "a head that never ran the Windows-display check passed")
        self.assertIn("Qt tests on the real Windows display",
                      result["layers"]["code"]["reason"])


class TheDecisionAndTheRowAgree(unittest.TestCase):
    """الملف الداخلي والصف المنشور ما يقدروش يقولوا حاجتين."""

    def test_the_aggregate_follows_the_code_row_when_the_checks_are_green(self):
        result = decide([])
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))
        self.assertEqual(result["layers"]["code"]["passed"], result["passed"],
                         "the decision artifact says the opposite of the row the "
                         "merge condition reads")

    def test_the_aggregate_still_refuses_when_the_code_row_refuses(self):
        result = decide([check("build", "completed", "failure")])
        self.assertFalse(result["layers"]["code"]["passed"])
        self.assertFalse(result["passed"])


class TheRequiredSetHasToBeThere(unittest.TestCase):
    """«مفيش فحص فاشل» مش نفس «الفحوص عدّت».

    الحالة اللي جرت فعلًا: جاهزية عدّت على head وهو مش حامل إلا فحص واحد
    مش من المطلوب. صفر تشغيل كان بيعدّي برضه، لأن الفحص كان بيسأل «فيه فشل؟»
    ومش بيسأل «فيه المطلوب؟». المجموعة بتتقرا من الشجرة نفسها.
    """

    def test_one_unrelated_green_check_is_not_a_required_set(self):
        result = decide([check("something unrelated", "completed", "success")],
                        with_required=False)
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed on one green check that nothing requires")
        self.assertIn("build", layer["reason"],
                      "the refusal does not name a check it expected and did not find")
        self.assertIn("1 check run(s)", layer["reason"],
                      "the refusal does not say what the head actually carried")

    def test_a_head_with_no_checks_at_all_cannot_pass(self):
        result = decide([], with_required=False)
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed on a head nothing ran on")
        self.assertIn("required checks did not run here", layer["reason"])

    def test_the_required_set_is_read_from_the_base_commit(self):
        """المجموعة بتتقرا من الـcommit اللي الحكم متبني عليه، مش من الشغل المحلي.

        في CI البوابة بتشتغل من sparse checkout مفيهوش
        `.github/ruleset-baseline.json`، فقرايته من الملف كانت بترجع None
        والجاهزية كانت بترفض كل head (رُصدت على #594).
        """
        import json as _json
        sentinel = _json.dumps({"contexts": ["only this one"],
                                "updated_at": "2026-01-01T00:00:00Z"})
        original = verdict_gate._read_from_commit
        verdict_gate._read_from_commit = lambda sha, path: sentinel
        self.addCleanup(setattr, verdict_gate, "_read_from_commit", original)
        names, stamp = verdict_gate.required_contexts(base_sha="abc123")
        self.assertEqual(names, ["only this one"],
                         "the required set did not come from the base commit")
        self.assertEqual(stamp, "2026-01-01T00:00:00Z")

    def test_a_skipped_required_check_is_not_a_pass(self):
        """الفحص المطلوب اللي اتخطّى موجود في القايمة ومش ناجح.

        على #587 اترصدت صفوف `verdict/code` و`verdict/readiness` على الـmerge
        commit وهي `completed/skipped` - الحالة دي كانت بتعدّي، لأن الفحص كان
        بيسأل «فيه فشل؟» والـskipped مش فشل.
        """
        result = decide([check("build", "completed", "skipped")])
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed on a required check that was skipped")
        self.assertIn("build", layer["reason"])
        self.assertIn("skipped", layer["reason"])

    def test_a_cancelled_required_check_is_not_a_pass(self):
        """الملغى بيتسمّى ملغى، مش فشل ومش متخطّى.

        على #921 الفحص المطلوب `Main is red` خلص `cancelled` والهيد قعد
        `blocked` من غير صف حكم يقراه حد، والسبب ما كانش مكتوب في أي حتة -
        اللي بيلاقيه لازم يفتح خمس تشغيلات. الملغى مش قياس، فالجملة لازم تقول
        كده وتقول اللي بيعمله.
        """
        result = decide([check("build", "completed", "cancelled")])
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed on a required check that was cancelled")
        self.assertIn("build", layer["reason"])
        self.assertIn("cancelled", layer["reason"])
        self.assertNotIn("skipped", layer["reason"],
                         "a cancelled check was reported as a skipped one")

    def test_a_cancelled_and_a_skipped_check_are_named_separately(self):
        result = decide([check("build", "completed", "cancelled")])
        reason = result["layers"]["code"]["reason"]
        self.assertIn("build concluded cancelled", reason)
        self.assertNotIn("concluded with a failure", reason,
                         "a cancelled check was counted as a failure")
        self.assertEqual(result["required_set"]["count"], 18)

    def test_the_concurrency_group_carries_the_ref(self):
        """الاسم لوحده بيرجّع الإلغاء.

        المجموعة باسم الوركفلو بس بتخلي كل الـPRs في طابور واحد، وGitHub بيلغي
        الرن اللي مستني لما رن أحدث يدخلها - حتى مع cancel-in-progress: false.
        رجّع السطر للاسم القديم والسويت كلها بتفضل خضرا، فالحالة دي هي اللي
        بتمسك السطر نفسه.
        """
        text = io.open(os.path.join(ROOT, ".github", "workflows",
                                    "main-is-red.yml"), encoding="utf-8").read()
        group = [line for line in text.splitlines() if line.strip().startswith("group:")]
        self.assertEqual(len(group), 1, "the workflow has %d concurrency groups" % len(group))
        value = group[0].split("group:", 1)[1].strip()
        self.assertIn("github.ref", value,
                      "the concurrency group does not carry the ref, so one pull "
                      "request's run can cancel another's: %r" % value)
        self.assertNotEqual(value, "main-is-red")

    def test_the_full_required_set_green_still_passes(self):
        # الحارس ضد العيب التاني: قاعدة ترفض كل حاجة مش قاعدة.
        result = decide([])
        layer = result["layers"]["code"]
        self.assertTrue(layer["passed"], layer.get("reason"))
        self.assertEqual(result["required_set"]["count"], 18,
                         "the gate did not say which set it used")

    def test_an_unreadable_baseline_refuses_rather_than_passes(self):
        original = verdict_gate.required_contexts
        verdict_gate.required_contexts = lambda base_sha=None, root=None: (None, None)
        self.addCleanup(setattr, verdict_gate, "required_contexts", original)
        result = decide([], with_required=False)
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "the code verdict passed when the required set could not be read")
        self.assertIn("cannot be read", layer["reason"])


class TheGateCanReadWhatItOpens(unittest.TestCase):
    """كل ملف البوابة بتفتحه لازم يكون في sparse checkout بتاع الـworkflow.

    الاختبارات بتشتغل على checkout كامل، فما كانتش هتشوف النقص: #594 رجع
    أحمر لأن `.github/ruleset-baseline.json` مكانش في القايمة، والبوابة رفضت
    (بصح) لأنها ما قدرتش تقرا متطلباتها. القايمة في الـworkflow والقايمة في
    الكود بيفترقوا أول مرة يتغيّر واحد فيهم، فالتست دي هي اللي بتمسك.
    """

    GATE_READS = (
        ".github/ruleset-baseline.json",
        ".github/verdict-issuers.txt",
        "tools/verdict_gate.py",
        "tools/verdict_record.py",
        "tools/test_timings.json",
        "docs/review-chain.md",
    )
    WORKFLOWS = ("verdict-gate.yml", "verdict-gate-rehearsal.yml")

    def test_every_workflow_that_runs_the_gate_checks_out_every_file_it_opens(self):
        root = os.path.join(ROOT, ".github", "workflows")
        for name in self.WORKFLOWS:
            with open(os.path.join(root, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("sparse-checkout: |", text,
                          "%s has no sparse checkout to check" % name)
            block = text.split("sparse-checkout: |", 1)[1]
            block = block.split("sparse-checkout-cone-mode", 1)[0]
            for needed in self.GATE_READS:
                self.assertIn(needed, block,
                              "%s does not check out %s, and the gate opens it"
                              % (name, needed))

    def test_every_file_the_gate_opens_is_actually_in_the_tree(self):
        """القايمة في الـworkflow ما تكفيش: ملف متمسوح من الشجرة بيعدّي الحارس."""
        missing = [name for name in self.GATE_READS
                   if not os.path.exists(os.path.join(ROOT, name))]
        self.assertEqual(missing, [],
                         "the gate opens files that are not in the tree: %r"
                         % (missing,))

    def test_a_baseline_that_is_not_there_is_unreadable_and_not_empty(self):
        """الغياب لازم يبان كـ«مش عارف المتطلبات»، مش كـ«مفيش متطلبات»."""
        # المتطلبات بتتقرا من root (المسار) أو من الـcommit؛ غياب الملف لازم
        # يرجع (None, None) - «مش عارف»، مش قايمة فاضية معناها «مفيش متطلبات».
        missing, reason = verdict_gate.required_contexts(
            root=os.path.join(ROOT, "no-such-baseline.json"))
        self.assertIsNone(missing, "a file that is not there produced a set")
        self.assertIsNone(reason)

    def test_the_list_is_derived_from_the_gate_not_kept_by_hand(self):
        """القايمة اللي فوق مكتوبة بالإيد، والملف الجديد اللي البوابة تفتحه هرب.

        الفحص هنا بيلف على الاتجاه التاني: بيقرا ملفات البوابة نفسها وبيطلّع
        المسارات اللي بتفتحها، وبيفشل لو واحد منهم مش في القايمة أو مش في
        sparse checkout. من غير الاتجاه ده، أي تبعية جديدة تتضاف في البوابة بس
        بتعدّي كل التستات وتفشل في CI زي #594 بالظبط.
        """
        import re
        opened = set()
        for source in ("tools/verdict_gate.py", "tools/verdict_record.py"):
            path = os.path.join(ROOT, source)
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            for name in re.findall(r"['\"]([\w./-]+\.(?:json|txt|md))['\"]", text):
                if os.path.exists(os.path.join(ROOT, name)):
                    opened.add(name)
        self.assertTrue(opened, "no file paths found in the gate's own code")
        unknown = sorted(opened - set(self.GATE_READS))
        self.assertEqual(unknown, [],
                         "the gate opens files the checked list does not name: %r"
                         % (unknown,))
        root = os.path.join(ROOT, ".github", "workflows")
        for name in self.WORKFLOWS:
            with open(os.path.join(root, name), encoding="utf-8") as handle:
                text = handle.read()
            block = text.split("sparse-checkout: |", 1)[1]
            block = block.split("sparse-checkout-cone-mode", 1)[0]
            for needed in sorted(opened):
                self.assertIn(needed, block,
                              "%s does not check out %s, and the gate opens it"
                              % (name, needed))


class ARecordFromTheFutureCannotOrderTheLayers(unittest.TestCase):
    """ريكورد بتاريخ لسه ما جاش مش شهادة، والترتيب مايتقررش بساعة.

    على #583 ريكورد كود اتكتب بـissued_at قدام البوابة، فغلب كل ريكورد حقيقي
    وأخّر الجاهزية: «الأحدث بيفوز» بقى معناه «اللي ساعته أقدام».
    """

    def test_a_record_issued_ahead_of_the_gates_clock_is_refused(self):
        ahead = (datetime.datetime.now(datetime.timezone.utc)
                 + datetime.timedelta(minutes=10))
        body = record("code", 3)
        body["body"] = body["body"].replace("2026-12-26T16:40:00Z",
                                            ahead.strftime("%Y-%m-%dT%H:%M:%SZ"))
        api = FakeApi([body, record("readiness", 2)], [])
        result = verdict_gate.collect(api, 582, HEAD, {"aasememam7800"},
                                      lands=lambda head, tip: (True, ""))
        layer = result["layers"]["code"]
        self.assertFalse(layer["passed"],
                         "a record from the future was counted as a verdict")
        self.assertIn("ahead of the gate's own clock", layer["reason"])

    def test_a_record_a_little_behind_the_clock_is_still_counted(self):
        # فرق ساعة صغير بين اللي بيكتب واللي بيقرا مش غش.
        just = (datetime.datetime.now(datetime.timezone.utc)
                - datetime.timedelta(seconds=30))
        body = record("code", 3)
        body["body"] = body["body"].replace("2026-12-26T16:40:00Z",
                                            just.strftime("%Y-%m-%dT%H:%M:%SZ"))
        # التعليق نفسه بيسبق الريكورد، زي ما بيحصل فعلًا.
        body["created_at"] = (just - datetime.timedelta(seconds=30)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        # الفحوص المطلوبة خضرا: الموضوع هنا هو ترتيب الريكورد، مش الـCI. قبل
        # التغيير كان السؤال على طبقة الـreadiness؛ النهارده الحكم على الكود،
        # والفحوص لازم تكون خضرا عشان السؤال يفضل عن الساعة.
        api = FakeApi([body, record("readiness", 2)], required_green())
        result = verdict_gate.collect(api, 582, HEAD, {"aasememam7800"},
                                      lands=lambda head, tip: (True, ""))
        self.assertTrue(result["layers"]["code"]["passed"],
                        result["layers"]["code"].get("reason"))


if __name__ == "__main__":
    unittest.main()



class TheDecisionsAreNumberedOnce(unittest.TestCase):
    """أرقام القرارات متتابعة وبلا تكرار."""

    def test_the_numbers_are_contiguous_and_unique(self):
        import re
        path = os.path.join(ROOT, "DECISIONS.md")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        numbers = [int(value) for value in re.findall(r"^([0-9]+)\. ", text, re.M)]
        self.assertTrue(numbers, "no numbered decisions found")
        duplicates = sorted(n for n in set(numbers) if numbers.count(n) > 1)
        self.assertEqual(duplicates, [],
                         "two decisions share a number: %r" % (duplicates,))
        # التتابع مش الترتيب: ٢٩ و٣٠ قاعدين بعد ٣٥ من دمج أقدم، وده مش تكرار
        # ولا فجوة - الترتيب في الملف حاجة تانية، والفحص هنا على الأرقام.
        self.assertEqual(sorted(numbers), list(range(1, max(numbers) + 1)),
                         "the decisions are not numbered 1..%d: %r"
                         % (max(numbers), sorted(numbers)))
