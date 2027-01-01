# -*- coding: utf-8 -*-
"""حراسة شكل البوابة: الشرطين، والـconcurrency، ومسار التعليق اللي ما بيفشلش.

التلاتة دول اتكسروا مرة واحدة على `main` بعد ما البوابة نفسها نزلت:

* الجوبين كانوا مربوطين بقيمة جوب تاني، فلما القيمة ما اتكتبتش بينفذوا على
  run التعليق ويتسجّل فشل على main.
* مسار التعليق كان بيخرج بـ1 لما ما يلاقيش run، وده كمان بيتسجّل على main.
* مسار التعليق ومسار البوابة كانوا في نفس الـconcurrency group، فالتعليق
  بيلغي الـrun اللي هو محتاجه.

الملف ده بيقرا الـworkflow كنص، زي `test_ci_scope.py`، عشان ما يحتاجش YAML
parser ولا شبكة.
"""
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(HERE, ".github", "workflows", "verdict-gate.yml")
REHEARSAL = os.path.join(HERE, ".github", "workflows",
                         "verdict-gate-rehearsal.yml")


def read(path=WORKFLOW):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def job_block(text, name):
    """البلوك بتاع جوب واحد، من `  <name>:` لحد أول مفتاح جوب تاني."""
    match = re.search(r"^  %s:\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)" % re.escape(name),
                      text, re.MULTILINE | re.DOTALL)
    assert match, "no job %r" % name
    return match.group(1)


def concurrency_block(text):
    return text.split("\nconcurrency:", 1)[1].split("\njobs:", 1)[0]


# `head=` في أول السطر، أو مكتوب في `GITHUB_OUTPUT` كـ`echo "head=..."`. و`suite_head=`
# مش واحد منهم: `assertIn("head=")` كان بيعدّي عليه.
WRITES_HEAD = re.compile(r'^\s*(?:echo\s+"?)?head=', re.MULTILINE)


def base_step(text):
    block = job_block(text, "verdict")
    start = block.index("- name: Resolve the base ref this gate must run from")
    rest = block[start:]
    end = rest.find("- name:", 10)
    return rest[:end if end != -1 else len(rest)]


def base_branches(step):
    """(اسم الفرع، جسمه) لكل فرع في الـcase بتاع خطوة الـbase.

    الجسم بيتعزل لحد الفاصل بتاعه: `;;` لكل فرع، و`esac` للأخير. من غير العزل ده
    الجزء المشترك بعد `esac` (وفيه `echo "head=$head"`) بيتحسب جزء من الفرع الأخير،
    فأي فرع أخير بيسيب `head` بيبان كأنه كاتبه - والفرع الأخير هنا هو
    `pull_request_target`، نفس المسار اللي ظهر فيه العيب الأصلي.
    """
    parts = re.split(r"\n\s{12}([a-z_]+|\*)\)\n", step)
    branches = {}
    for name, body in zip(parts[1::2], parts[2::2]):
        cut = re.split(r"\n\s{10,14}(?:;;|esac)\b", body, maxsplit=1)[0]
        branches[name] = cut
    return branches


class TheWaitsHeadIsResolvedWhereTheWaitRuns(unittest.TestCase):
    """الصف اللي كشفه المراجع: الهيد كان بيتكتب في فرع push بس.

    الخطوة اللي بتقرا الهيد بتتخطّى على push بنفس الشرط، فكل event تاني كان
    بياخد قيمة فاضية: "no head was resolved" وخروج في تلات ثواني، والوثيقة
    بتقول إن البوابة بتستنى. الشجرة اللي رجعت للـbase كانت تفضل خضرا، فالخرم ده
    محتاج كيس بيمسك الفرع اللي بيسيب الهيد مش مكتوب.
    """

    def test_every_branch_that_reaches_the_wait_writes_a_head(self):
        """الإعفاء لكل مسار، مش لكل فرع فيه تخطّي في أي مكان.

        `issue_comment` و`check_suite` فيهم `skip=true` و`exit 0` جوه `if`، وبعدهم
        بيكمّلوا ويوصلوا للانتظار. إعفاء الفرع كله لأنه فيه تخطّي كان بيسيب شيل
        `head` من أكتر مسارين استخدامًا أخضر. الفرع بيتعفي بس لما جسمه كله يخرج
        قبل آخر الخطوة - يعني آخر أمر فيه `exit 0`.
        """
        branches = base_branches(base_step(read()))
        self.assertTrue(branches, "the base step's branches could not be read")
        for name, body in branches.items():
            statements = [line.strip() for line in body.splitlines()
                          if line.strip() and line.strip() != ";;"]
            ends_by_leaving = bool(statements) and statements[-1] == "exit 0"
            # `assertIn("head=")` بيتقابل بـ`suite_head=`، فالحارس كان بيعدّي على
            # فرع شيلت منه الـassignment اللي الانتظار بيقراه. السطر نفسه هو
            # المطلوب: `head=` في أول السطر.
            writes_head = WRITES_HEAD.search(body) is not None
            if ends_by_leaving and not writes_head:
                continue          # المسار كله تخطّي: الانتظار ما بيوصلهوش
            self.assertTrue(writes_head,
                            "branch %r can reach the wait without writing a head, "
                            "so the wait resolves nothing and leaves in three "
                            "seconds saying so" % name)

    def test_a_branch_with_a_conditional_skip_still_has_to_write_a_head(self):
        """الفرع اللي بيتخطّى شرطيًا وبيكمّل مش معفي."""
        branches = base_branches(base_step(read()))
        for name in ("issue_comment", "check_suite"):
            body = branches.get(name)
            self.assertIsNotNone(body, "branch %r is gone from the base step" % name)
            self.assertIn("skip=true", body)
            self.assertTrue(WRITES_HEAD.search(body),
                            "branch %r can skip and then fall through to the wait "
                            "without a head" % name)

    def test_the_last_branch_is_measured_without_the_shared_part(self):
        """الفرع الأخير (`*`) جسمه بيقف عند `esac`، مش عند نهاية الخطوة."""
        branches = base_branches(base_step(read()))
        last = branches.get("*")
        self.assertIsNotNone(last, "the default branch is gone from the base step")
        self.assertNotIn("GITHUB_OUTPUT", last,
                         "the shared part after esac is counted as part of the last "
                         "branch, so a last branch that writes no head looks like it "
                         "does")
        self.assertTrue(WRITES_HEAD.search(last))

    def test_the_wait_reads_the_head_that_step_writes(self):
        text = job_block(read(), "verdict")
        start = text.index("- name: Wait for the head's checks to stop forming")
        rest = text[start:]
        end = rest.find("- name:", 10)
        step = rest[:end if end != -1 else len(rest)]
        self.assertIn("steps.base.outputs.head", step,
                      "the wait reads a head from somewhere other than the step "
                      "that resolves it")


class TheReadinessWaitsForTheHeadToStopForming(unittest.TestCase):
    """الـreadiness كانت بتقرر على مجموعة لسه بتتكتب.

    على #676 خلصت 02:16:44 بـ«Timings table matches the run مش موجود» لأن
    Timings لسه ما اشتغلش، وTimings خلص أخضر 02:23:35 ومحدش أعاد القرار.

    والقاعدة اللي الحالة الأولى كسرتها: تست بيقرا نص الخطوة ويتأكد إن فيه كلمة
    مش بيختبر سلوك. النسخة اللي كانت هنا كانت بتدور على "sleep" و"settled" في
    النص، وكانت هتفضل خضرا على خطوة ما بتفضاش أبدًا - لأن فحوص البوابة نفسها
    كانت في القايمة. الحالات دي بتغذّي مدخل حقيقي وتشوف المخرج.
    """

    def wait(self, runs, run_id=None):
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import gate_wait
        return gate_wait.pending_names({"check_runs": runs}, run_id=run_id)

    def test_the_gates_own_running_checks_do_not_hold_the_wait_open(self):
        """السطر اللي البوابة نفسها بتكتبه وهو شغال مش بيخلّي القايمة ممتلئة."""
        pending = self.wait([
            {"name": "verdict/code", "status": "in_progress"},
            {"name": "verdict/readiness", "status": "in_progress"},
            {"name": "verdict gate (hands the two layers over)", "status": "in_progress"},
            {"name": "build", "status": "completed", "conclusion": "success"},
        ])
        self.assertEqual([], pending,
                         "the gate's own running checks keep the wait open for "
                         "ever, so only the timeout branch ever runs")

    def test_a_running_test_check_holds_the_wait_and_is_named(self):
        pending = self.wait([
            {"name": "verdict/code", "status": "in_progress"},
            {"name": "tests (shard 2 of 4)", "status": "in_progress"},
            {"name": "Timings table matches the run", "status": "queued"},
            {"name": "static", "status": "completed", "conclusion": "success"},
        ])
        self.assertEqual(["tests (shard 2 of 4)", "Timings table matches the run"],
                         pending)

    def test_a_head_with_nothing_running_is_settled(self):
        self.assertEqual([], self.wait([
            {"name": "verdict/code", "status": "completed", "conclusion": "success"},
            {"name": "Timings table matches the run", "status": "completed",
             "conclusion": "success"},
        ]))

    def test_the_rehearsals_own_rows_do_not_hold_its_wait_open(self):
        """الـrehearsal بيكتب أسماء تانية، فكان بيوصل للمهلة كل مرة.

        `rehearsal/verdict/code` و`rehearsal/verdict/readiness` و`verdict` باسم
        الـjob id مش في GATE_CONTEXTS. الاستثناء بقى على الصف اللي جه من نفس
        الـrun اللي بيسأل، فأي نسخة من البوابة بتشتغل من غير ما حد يسجّل أسماءها.
        """
        runs = [
            {"name": "rehearsal/verdict/code", "status": "in_progress",
             "details_url": "https://github.com/o/r/actions/runs/999/job/1"},
            {"name": "rehearsal/verdict/readiness", "status": "in_progress",
             "details_url": "https://github.com/o/r/actions/runs/999/job/2"},
            {"name": "verdict", "status": "in_progress",
             "details_url": "https://github.com/o/r/actions/runs/999/job/3"},
            {"name": "static", "status": "completed", "conclusion": "success",
             "details_url": "https://github.com/o/r/actions/runs/555/job/4"},
        ]
        self.assertEqual([], self.wait(runs, run_id="999"),
                         "the rehearsal's own rows keep its wait open, so the one "
                         "place the wait can be tried always hits the timeout")

    def test_a_run_whose_number_starts_with_the_asking_runs_number_is_another_run(self):
        """`runs/9990` مش `runs/999`: البحث بالبادئة على رقم بيخفي شارد شغال.

        الـrun id نص، و`"/actions/runs/999" in ".../runs/9990/job/1"` بيبقى True،
        فالصف بيتستثنى والانتظار يقول settled والفحص لسه بيتشكل. الجزء اللي بعد
        `runs/` هو الرقم نفسه، مش بدايته.
        """
        runs = [{"name": "tests (shard 1 of 4)", "status": "in_progress",
                 "details_url": "https://github.com/o/r/actions/runs/9990/job/4"}]
        self.assertEqual(["tests (shard 1 of 4)"], self.wait(runs, run_id="999"),
                         "a check from run 9990 was treated as the asking run's own")

    def test_an_external_id_that_merely_contains_the_run_id_is_not_this_run(self):
        runs = [{"name": "tests (shard 2 of 4)", "status": "in_progress",
                 "external_id": "9990"}]
        self.assertEqual(["tests (shard 2 of 4)"], self.wait(runs, run_id="999"))

    def test_an_external_id_that_is_the_run_id_is_this_run(self):
        runs = [{"name": "verdict/code", "status": "in_progress",
                 "external_id": "999"}]
        self.assertEqual([], self.wait(runs, run_id="999"))

    def test_another_runs_check_with_a_similar_name_still_holds_the_wait(self):
        runs = [{"name": "tests (shard 1 of 4)", "status": "in_progress",
                 "details_url": "https://github.com/o/r/actions/runs/555/job/4"}]
        self.assertEqual(["tests (shard 1 of 4)"], self.wait(runs, run_id="999"))

    def test_the_step_runs_the_question_through_that_module(self):
        """الخطوة بتسأل الموديول، ومش بتعيد كتابة السؤال كـgrep في bash."""
        text = job_block(read(), "verdict")
        start = text.index("- name: Wait for the head's checks to stop forming")
        rest = text[start:]
        end = rest.find("- name:", 10)
        step = rest[:end if end != -1 else len(rest)]
        self.assertIn("tools/gate_wait.py", step)
        self.assertIn("--run", step,
                      "the step does not tell the module which run is asking, so "
                      "a copy of the gate with other names is never excluded")
        self.assertIn("deadline", step, "the wait has no deadline")
        self.assertIn("still forming after", step)

    def test_the_wait_has_the_same_condition_as_the_decision(self):
        text = job_block(read(), "verdict")
        wait = text[text.index("- name: Wait for the head's checks to stop forming"):]
        decide = text[text.index("- name: Decide the two verdicts"):]
        def condition(block):
            return re.search(r"^        if: (.+)$", block, re.MULTILINE).group(1).strip()
        self.assertEqual(condition(decide), condition(wait),
                         "the wait runs where the decision does not, so a push "
                         "on main waits twenty minutes and decides nothing")

    def test_the_gate_job_has_room_for_the_wait(self):
        text = job_block(read(), "verdict")
        limit = re.search(r"timeout-minutes: (\d+)", text)
        self.assertIsNotNone(limit)
        self.assertGreaterEqual(int(limit.group(1)), 20,
                                "the job's timeout is shorter than the wait it "
                                "performs, so the wait would be killed by it")


class AFinishedSuiteReDecides(unittest.TestCase):
    """فحص بيخلص بعد الحكم بيغيّر الحكم، والبوابة ما تردش على نفسها.

    على #582 الطبقتين خلصوا أخضر وشارد كان لسه شغال، وفشل بعدها بدقيقتين ونص:
    نجاح محدش رجع قراه. الـsuite اللي بيخلص بيعيد الحكم على الـPR بتاع الـhead
    ده، والـsuite اللي كل فحوصه من عند البوابة بيتخطى - وإلا البوابة هتعيد
    الحكم على نفسها للأبد.
    """

    def test_a_completed_suite_is_a_trigger(self):
        text = read()
        on = text.split("\non:", 1)[1].split("\npermissions:", 1)[0]
        self.assertIn("check_suite:", on, "a finished suite does not re-decide")
        self.assertIn("types: [completed]", on)

    def test_a_suite_of_only_the_gates_own_checks_is_skipped(self):
        text = read()
        self.assertIn("carries only the gate's own checks", text,
                      "nothing stops the gate from answering its own checks")
        self.assertIn("skip=true", text)

    def test_the_suite_names_the_pull_request_it_re_decides(self):
        text = read()
        self.assertIn("check_suite.head_sha", text)
        self.assertIn('select(.state == "open")', text,
                      "the suite is not resolved to an open pull request")
        self.assertIn("steps.base.outputs.pr", text,
                      "the decision is not asked about that pull request")


class TheTwoReportingJobs(unittest.TestCase):
    """شرطهم نوع الحدث، مش قيمة جوب تاني."""

    def test_they_are_gated_on_the_event(self):
        text = read()
        for job in ("verdict-code", "verdict-readiness"):
            block = job_block(text, job)
            line = re.search(r"^    if: (.+)$", block, re.MULTILINE)
            self.assertTrue(line, "%s has no condition" % job)
            self.assertEqual("always() && github.event_name != 'issue_comment'",
                             line.group(1).strip(),
                             "%s is gated on something other than the event and "
                             "the one result the deciding job always has" % job)

    def test_no_condition_reads_an_output_from_the_deciding_job(self):
        # القيمة اللي مش مكتوبة بتتقري كـ''، فمقارنة عليها بتنجح بالغلط. ده اللي
        # حصل لما الشرط قرا `needs.verdict.outputs.mode`: الجوب اللي بيفشل بدري
        # ما بيكتبش output، فالشرط كان بيقرا فراغ.
        #
        # `needs.verdict.result` مش output: GitHub بيكتبه لكل جوب مهما كان،
        # وقيمه محصورة (success/failure/cancelled/skipped). الشرط محتاجه عشان
        # يميّز الجوب اللي اتلغي قبل ما يحكم عن الجوب اللي حكم وفشل - والفرق ده
        # هو اللي بيمنع أحمر على head ما حدش حكم عليه.
        text = read()
        for job in ("verdict-code", "verdict-readiness"):
            block = job_block(text, job)
            line = re.search(r"^    if: (.+)$", block, re.MULTILINE).group(1)
            self.assertNotIn("needs.verdict.outputs", line,
                             "%s decides on an output the gate may never write" % job)

    def test_a_dispatch_still_reports_a_real_decision(self):
        """الـdispatch بياخد ref، فممكن يشتغل على رأس PR.

        و«skipped» بيتحسب مستوفي للمتطلب، فاستبعاد الجوبين منه كان هيخلي
        dispatch على فرع PR يعدّي المتطلب من غير أي حكم. عشان كده ما بيتستبعدش.
        """
        text = read()
        for job in ("verdict-code", "verdict-readiness"):
            block = job_block(text, job)
            line = re.search(r"^    if: (.+)$", block, re.MULTILINE).group(1)
            self.assertNotIn("workflow_dispatch", line,
                             "%s is skipped on a dispatch, and a skipped check "
                             "satisfies a required context" % job)

    def test_a_job_that_cannot_pass_still_fails(self):
        """مسار الـPR لازم يفضل بيفشل لما مفيش قرار — ده الإنفاذ نفسه."""
        text = read()
        for job in ("verdict-code", "verdict-readiness"):
            block = job_block(text, job)
            self.assertIn('if [ "${RESULT:-}" = "pass" ]', block)
            self.assertIn("exit 1", block,
                          "%s no longer fails on a missing decision" % job)


class TheCommentPath(unittest.TestCase):
    """مسار التعليق: بيوقف بتحذير في حالات مسمّاة، وبيفشل بصوت عالي في حالة واحدة."""

    def comment_block(self):
        text = read()
        start = text.index('if [ "$GITHUB_EVENT_NAME" = "issue_comment" ]; then')
        end = text.index("python3 tools/verdict_gate.py", start)
        return text[start:end]

    def warnings(self, block):
        return [l for l in block.splitlines() if "::warning::" in l]

    def test_each_giving_up_warning_says_no_verdict_was_evaluated(self):
        block = self.comment_block()
        giving_up = [l for l in self.warnings(block)
                     if "no verdict was evaluated" in l]
        self.assertEqual(5, len(giving_up),
                         "the named cases that stop are not the five expected")
        for line in giving_up:
            self.assertIn("nothing was published", line,
                          "a warning can be read as a published verdict: %s"
                          % line.strip()[:90])

    def test_the_one_broken_action_fails_and_says_what_it_did_not_send(self):
        block = self.comment_block()
        self.assertEqual(1, block.count("exit 1"),
                         "more than one comment-path branch still fails")
        failing = [l for l in block.splitlines() if "::error::" in l]
        self.assertEqual(1, len(failing))
        self.assertIn("no re-run was sent", failing[0])
        self.assertIn("nothing was published", failing[0])

    def test_the_run_search_is_filtered_by_head_at_the_source(self):
        block = self.comment_block()
        self.assertIn("head_sha=$head_sha", block,
                      "the run list is not filtered by head where it is read")
        self.assertIn("any(.pull_requests[]?; .number == $number)", block,
                      "two pull requests sharing a head are not told apart")

    def test_every_write_into_the_job_outputs_is_name_equals_value(self):
        """$GITHUB_OUTPUT بياخد name=value وخلاص، بأي شكل كتبته.

        سطر حر واحد بيسقّط الخطوة كلها ("Invalid format")، فالقرار ما بيوصلش
        للجوبين اللي بيعرضوه ويفضلوا queued. حصل على head حقيقي، والاختبار
        ده بيقرا كل شكل كتابة في الملف - مش البلوك اللي فشل بس.
        """
        text = read()
        block = job_block(text, "verdict")
        writes = output_writes(block)
        self.assertTrue(writes, "nothing writes into the job outputs any more")
        unknown = [(line, body) for line, kind, body in writes if kind == "unknown"]
        self.assertFalse(unknown,
                         "a write into $GITHUB_OUTPUT in a form this guard cannot check, "
                         "at line(s) %r - look at it by hand and teach the guard the form: %r"
                         % ([line for line, _body in unknown],
                            [body for _line, body in unknown]))
        for line, kind, body in writes:
            if kind == "python":
                written = run_heredoc(body, blocked_decision())
                for produced in written.splitlines():
                    self.assertRegex(produced, r"^[A-Za-z_][A-Za-z0-9_]*=",
                                     "line %d writes %r into the job outputs, which is not "
                                     "name=value" % (line, produced))
                self.assertIn("code=fail", written)
                # صف واحد بيتنشر. القرار في الـfixture لسه شايل طبقة readiness،
                # والخطوة بتتجاهلها - ده اللي الحالة دي بتقيسه.
                self.assertNotIn("readiness=", written,
                                 "the step still writes a readiness row")
            elif kind == "echo":
                value = body.split(">>", 1)[0]
                self.assertRegex(value.strip(), r"^(echo|printf)\b.*[A-Za-z_][A-Za-z0-9_]*=",
                                 "line %d writes %r into the job outputs, which is not "
                                 "name=value" % (line, body))
            elif kind == "tool":
                program = re.match(r"^(?:if\s+!?\s*)?python[0-9.]*\s+(\S+\.py)\b", body)
                self.assertTrue(program, "line %d names no program: %r" % (line, body))
                self.assertTrue(
                    os.path.exists(os.path.join(HERE, program.group(1))),
                    "line %d writes the job outputs from %s, which is not in the tree"
                    % (line, program.group(1)))
            elif kind == "shell-heredoc":
                for produced in body.splitlines():
                    if not produced.strip():
                        continue
                    self.assertRegex(produced.strip(), r"^[A-Za-z_][A-Za-z0-9_]*=",
                                     "line %d writes %r into the job outputs, which is not "
                                     "name=value" % (line, produced))

    def test_the_tool_form_is_taught_and_a_foreign_program_is_still_unknown(self):
        """الشكل الجديد مقبول للأداة، وأي برنامج تاني بنفس الشكل بيفضل مجهول.

        التوسيع اللي من غير حالة سلبية هو تخفيف: الحالة دي بتثبت إن نفس
        الشكل من برنامج مش في الشجرة لسه بيوقّف الحارس.
        """
        mine = ('if ! python3 tools/merge_association.py "$GITHUB_SHA" '
                '>> "$GITHUB_OUTPUT"; then')
        kinds = [kind for _line, kind, _body in output_writes(mine)]
        self.assertEqual(kinds, ["tool"], "the tool form was not recognised: %r" % kinds)
        foreign = ('if ! ./scripts/emit.sh "$GITHUB_SHA" '
                   '>> "$GITHUB_OUTPUT"; then')
        kinds = [kind for _line, kind, _body in output_writes(foreign)]
        self.assertEqual(kinds, ["unknown"],
                         "a program that is not a python tool in the tree was accepted: %r"
                         % kinds)

    def test_the_log_block_is_found_however_the_interpreter_is_spelled(self):
        """نفس المسطرة الواسعة للبلوكات اللي مش بتكتب في الملف كمان."""
        sample = ("      - name: log\n"
                  "        run: |\n"
                  "          python - <<'EOF'\n"
                  "          print(\"evaluated: PR #1 head a base b -> pass\")\n"
                  "          EOF\n")
        found = python_blocks(sample)
        self.assertEqual(1, len(found),
                         "a log block written with another interpreter or delimiter was "
                         "not found: %r" % (found,))

    def test_an_interpreter_named_python_or_another_delimiter_is_still_found(self):
        """المطابقة مش على «python3» ولا على «PY» بالظبط."""
        sample = (
            "      - name: write\n"
            "        run: |\n"
            "          python - >> \"$GITHUB_OUTPUT\" <<'EOF'\n"
            "          print(\"code=fail\")\n"
            "          print(\"readiness=fail\")\n"
            "          EOF\n")
        writes = output_writes(sample)
        self.assertEqual(1, len(writes), "a python block with another name or delimiter was missed: %r" % (writes,))
        line, kind, body = writes[0]
        self.assertEqual("python", kind)
        self.assertIn("print", body)

    def test_a_write_through_an_alias_fails_closed(self):
        """متغير بيتاخد من $GITHUB_OUTPUT: الحارس ما بيمشيش وراه، فبيقفل.

        التأكيد على سطر الكتابة نفسه مش على كلمة "unknown" في العيّنة:
        سطر التعيين لوحده بيرجّع unknown، فالتأكيد القديم كان بيعدي والحارس
        مش متبع الأسماء خالص.
        """
        sample = ('out="$GITHUB_OUTPUT"\n'
                  'echo "a=b" >> "$out"\n')
        writes = output_writes(sample)
        at_write = [(kind, body) for line, kind, body in writes if line == 2]
        self.assertEqual(1, len(at_write),
                         "the line that writes through the alias was not classified at all: %r"
                         % (writes,))
        self.assertEqual("unknown", at_write[0][0],
                         "the write through the alias was classified as %r, so the guard "
                         "believed it had checked it: %r"
                         % (at_write[0][0], writes))

    def test_an_alias_that_is_followed_still_classifies_the_write_line(self):
        """الاتجاه التاني: لما الحارس يتبع الاسم، سطر الكتابة نفسه يتصنّف.

        من غير الاتجاه ده، اختبار سالب لوحده ممكن يعدي بحاجة غلط.
        """
        sample = ('echo "a=b" >> "$GITHUB_OUTPUT"\n')
        writes = output_writes(sample)
        at_write = [(kind, body) for line, kind, body in writes if line == 1]
        self.assertEqual(1, len(at_write),
                         "the direct write line was not classified: %r" % (writes,))
        self.assertEqual("echo", at_write[0][0])

    def test_an_alias_declared_with_a_prefix_is_still_caught(self):
        """export / readonly / local / declare، والاسم بين علامات: كلهم بيترصدوا.

        الحارس ما بيحلّش الاسم لعنوان الملف: بيمشي وراه لحد ما يشوف الكتابة،
        وبعدين يقول «مش قادر أتحقق من السطر ده» فيقفل. الاسم القديم
        ("is_still_followed") كان بيوعد بحل الاسم، والاختبار بيثبت العكس.
        """
        for prefix in ("", "export ", "readonly ", "local ", "declare -x "):
            sample = ('%sout="$GITHUB_OUTPUT"\n'
                      'echo "a=b" >> "$out"\n' % prefix)
            writes = output_writes(sample)
            at_write = [(kind, body) for line, kind, body in writes if line == 2]
            self.assertEqual(1, len(at_write),
                             "an alias declared with %r was not followed: the write line "
                             "was never classified: %r" % (prefix or "no prefix", writes))
            self.assertEqual("unknown", at_write[0][0],
                             "with %r the write line came back as %r: %r"
                             % (prefix or "no prefix", at_write[0][0], writes))

    def test_an_echo_line_is_checked_rather_than_skipped(self):
        """مفيش سطر echo بيتخطى: النص الحر بيترصد زي أي حاجة تانية."""
        for sample in ('          echo "just some text" >> "$GITHUB_OUTPUT"\n',
                       '          echo "name this file" >> "$GITHUB_OUTPUT"\n'):
            writes = output_writes(sample)
            self.assertEqual(1, len(writes), "the echo line was skipped: %r" % (writes,))
            _line, kind, body = writes[0]
            self.assertEqual("echo", kind)
            self.assertNotRegex(body.split(">>", 1)[0].strip(),
                                r"^(echo|printf)\b.*[A-Za-z_][A-Za-z0-9_]*=",
                                "a free-text echo line was treated as name=value: %r" % (sample,))

    def test_the_extraction_survives_a_reindented_workflow(self):
        """الاستخراج بيعتمد على إزاحة البلوك نفسه، مش على عدد مسافات مفترض."""
        text = read()
        block = job_block(text, "verdict")
        reindented = "\n".join(("  " + line) if line.strip() else line
                               for line in block.splitlines())
        before = [body for _line, kind, body in output_writes(block) if kind == "python"]
        after = [body for _line, kind, body in output_writes(reindented) if kind == "python"]
        self.assertEqual(len(before), len(after),
                         "reindenting the workflow changed how many blocks are found")
        self.assertEqual(before, after,
                         "reindenting the workflow changed the extracted script")
        for body in after:
            written = run_heredoc(body, blocked_decision())
            self.assertIn("code=fail", written)

    def test_the_summary_line_reaches_the_log_without_touching_the_outputs(self):
        """سطر «evaluated: ...» بيتكتب على الشاشة، والقرار بيتكتب في الملف.

        ده تثبيت انحدار مش قانون عام: بيحمي مكان السطر اللي كان بيسقّط
        الخطوة، ومش بيدّعي إنه بيغطي كل شكل كتابة في الملف - دول في
        test_every_write_into_the_job_outputs_is_name_equals_value.
        """
        text = read()
        block = job_block(text, "verdict")
        self.assertIn('print("evaluated: PR #%s head %s base %s -> %s"', block)
        logged = [body for body in python_blocks(block) if "evaluated:" in body]
        self.assertEqual(1, len(logged),
                         "the log block was not found exactly once: %r" % (logged,))
        for body in logged:
            self.assertNotIn('>> "$GITHUB_OUTPUT"', body)
        # والسطر نفسه بيتطبع فعلًا لما البلوك يشتغل
        written = run_heredoc(logged[0], blocked_decision())
        self.assertIn("-> blocked", written)

    def test_the_run_writes_its_own_result_to_the_summary(self):
        """نتيجة الـwrapper مكتوبة للآلة، مش مستنتجة من جوب أخضر."""
        block = self.comment_block()
        self.assertIn("$GITHUB_STEP_SUMMARY", block)
        notes = [l for l in block.splitlines() if 'result_note "' in l]
        self.assertEqual(7, len(notes),
                         "a way out of the comment path writes no result note")
        self.assertTrue(any("no verdict evaluated" in l for l in notes))
        self.assertTrue(any("re-run requested for $run_id" in l for l in notes))

    def test_the_status_says_which_pair_the_re_run_was_sent_for(self):
        block = self.comment_block()
        self.assertIn("the re-run was sent for PR #$number at head $head_sha", block)
        self.assertIn("this run evaluated no verdict and published nothing", block)

    def test_it_reads_the_head_and_the_base_in_one_reading(self):
        block = self.comment_block()
        line = [l for l in block.splitlines() if ".head.sha" in l]
        self.assertEqual(1, len(line), "the head is read in more than one place")
        self.assertIn(".base.sha", line[0],
                      "the head and the base are not read together")

    def test_it_re_reads_the_pair_and_names_a_move(self):
        block = self.comment_block()
        self.assertIn('if after="$(read_state)"', block)
        self.assertIn("$after_base", block, "a move of the base is not named")
        self.assertIn("whether it still holds is unknown", block)


def step_block(text, name):
    """One step's YAML block, from `- name: <name>` to the next `- name:`."""
    start = text.index("- name: " + name)
    rest = text[start + len("- name: " + name):]
    match = re.search(r"\n      - name: ", rest)
    return text[start:start + len("- name: " + name) + (match.start() if match else len(rest))]


def step_script(text, name, number=259):
    """The step's `run: |` body, dedented, with the event expression filled in."""
    block = step_block(text, name)
    lines = block.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == "run: |":
            start = index + 1
            break
    assert start is not None, "no run: | in step %r" % name
    indent = len(lines[start]) - len(lines[start].lstrip())
    body = "\n".join(line[indent:] if line.strip() else "" for line in lines[start:])
    return body.replace("${{ github.event.issue.number }}", str(number))


class ResolverUnavailable(Exception):
    """The repo's bash resolver could not be imported. That is a broken test."""


def bash_that_works():
    """The bash this machine can actually run a script with, or "".

    The workflow's own shell on the Windows runner is Git Bash - the job log
    shows `C:\Program Files\Git\bin\bash.EXE` - but `bash` on that runner's
    PATH is the WSL launcher, which exits with "no installed distributions"
    before running anything. So a test that calls "bash" inherits the wrong one.

    This is the resolver tests/test_display_name.py already carries for the
    publish step, imported rather than copied: it tries PATH bash, then Git
    Bash at the two standard paths, and probes each with `echo ok` before
    trusting it. One resolver in this repo, not a second.
    """
    try:
        from test_display_name import publish_shell
    except Exception as error:
        # A resolver that cannot be imported is a broken test, not a machine
        # without bash. Returning "" here would turn it into a skip that says
        # "no usable bash", which is a lie about the cause and hides the break.
        raise ResolverUnavailable(
            "the bash resolver could not be imported from tests/test_display_name.py: "
            "%s: %s" % (type(error).__name__, error))
    return publish_shell()


def run_step(script, mode, number=259):
    """Run a step's shell with a fake `gh`, and report what it did.

    The fake is a POSIX sh script, not a Python one with a shebang: the step
    already runs under bash, so sh is the one interpreter that is certainly
    there, and on Windows a chmod does not make a Python file executable - the
    first version of this shim passed on Linux and could not be run on the
    Windows runner at all.
    """
    folder = tempfile.mkdtemp(prefix="gate-step-")
    calls = os.path.join(folder, "calls.txt")
    gh = os.path.join(folder, "gh")
    with io.open(gh, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(
            "#!/bin/sh\n"
            "echo \"$*\" >> \"%s\"\n"
            "case \"$*\" in\n"
            "  *'/issues/'*)\n"
            "    if [ \"$FAKE_MODE\" = \"issue\" ]; then echo none; else echo '{\"url\": \"x\"}'; fi\n"
            "    exit 0 ;;\n"
            "  *'/pulls/'*)\n"
            "    if [ \"$FAKE_MODE\" = \"issue\" ]; then echo 'gh: Not Found (HTTP 404)' >&2; exit 1; fi\n"
            "    echo main\n"
            "    exit 0 ;;\n"
            "esac\n"
            "exit 1\n" % calls)
    os.chmod(gh, 0o755)
    out = os.path.join(folder, "out.txt")
    env = dict(os.environ)
    env.update({"GITHUB_EVENT_NAME": "issue_comment", "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_OUTPUT": out, "FAKE_MODE": mode, "PATH": folder + os.pathsep + env["PATH"]})
    script_path = os.path.join(folder, "step.sh")
    with io.open(script_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script)
    shell = bash_that_works()
    if not shell:
        raise unittest.SkipTest(
            "no bash on this machine can run the step: on Windows `bash` on PATH is the "
            "WSL launcher, which exits with 'no installed distributions' before running "
            "anything, and no Git Bash was found at the standard paths")
    result = subprocess.run([shell, script_path], env=env, capture_output=True, text=True)
    written = ""
    if os.path.exists(out):
        with io.open(out, encoding="utf-8") as handle:
            written = handle.read()
    asked = []
    if os.path.exists(calls):
        with io.open(calls, encoding="utf-8") as handle:
            asked = handle.read().split()
    return result, written, asked


class ACommentOnAPlainIssue(unittest.TestCase):
    """The gate used to fail on main every time a comment landed on an issue.

    pulls/<n> is a 404 for an issue, the base ref came back empty and the first
    step exited 1 - a red on the default branch for a question nobody asked.
    """

    def test_a_comment_on_an_issue_ends_green_and_decides_nothing(self):
        text = read()
        script = step_script(text, "Resolve the base ref this gate must run from", number=259)
        result, written, asked = run_step(script, "issue", number=259)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip=true", written)
        self.assertIn("not a pull request", result.stdout)
        # And it never asked the question it cannot answer.
        self.assertFalse([path for path in asked if "/pulls/" in path], asked)
        self.assertNotIn("::error::", result.stdout + result.stderr)

    def test_a_comment_on_a_pull_request_still_resolves_its_base(self):
        text = read()
        script = step_script(text, "Resolve the base ref this gate must run from", number=150)
        result, written, asked = run_step(script, "pull", number=150)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ref=main", written)
        self.assertNotIn("skip=true", written)
        self.assertTrue([path for path in asked if "/pulls/150" in path], asked)

    def test_the_question_is_asked_before_the_pull_request_is_read(self):
        block = step_block(read(), "Resolve the base ref this gate must run from")
        asked = block.index(".pull_request")
        pulled = block.index("/pulls/")
        self.assertLess(asked, pulled,
                        "the step reads pulls/<n> before asking whether it is a pull request")

    def test_the_steps_after_it_are_gated_on_the_skip(self):
        text = read()
        for name in ("Check out the gate from that commit", "Decide the two verdicts"):
            block = step_block(text, name)
            self.assertIn("steps.base.outputs.skip != 'true'", block,
                          "%s runs even when the gate was asked about a plain issue" % name)

    def test_the_old_step_fails_on_the_same_bash(self):
        """التحكم السالب: على نفس الـbash، الخطوة القديمة لازم تفشل مش تتخطى.

        الاختبارات اللي فوق بتتخطى لو مفيش bash يشتغل. ده صح في ذاته، بس لو
        ده الطريق الوحيد، فإصلاح ممكن يبان شغال وهو بيتخطى. الاختبار ده بياخد
        شكل الخطوة القديمة - قراية pulls/<n> على طول - وبيشغّلها بنفس المساعد
        ونفس gh المزيف، وبيتأكد إنها بترجع 1. يعني لما الـbash موجود، الفرق
        بين القديم والجديد بيتقاس؛ ولما مش موجود، الاتنين بيتخطوا مع بعض
        والسبب مكتوب، فمفيش نجاح كاذب في الحالتين.
        """
        old_step = (
            "set -euo pipefail\n"
            'number=259\n'
            'ref="$(gh api "repos/$GITHUB_REPOSITORY/pulls/$number" --jq .base.ref)"\n'
            'if [ -z "$ref" ] || [ "$ref" = "null" ]; then\n'
            '  echo "::error::could not resolve the base ref for $GITHUB_EVENT_NAME"\n'
            "  exit 1\n"
            "fi\n"
            'echo "ref=$ref" >> "$GITHUB_OUTPUT"\n')
        result, written, asked = run_step(old_step + "", "issue", number=259)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        # The read fails under set -e, so the step dies before its own message:
        # what proves the old shape failed is the 404 and the non-zero exit.
        self.assertIn("Not Found", result.stderr)
        self.assertNotIn("ref=main", written)
        # ونفس السؤال اللي الخطوة الجديدة بتسأله قبل كده: هي issue ولا PR
        self.assertFalse([path for path in asked if "/issues/" in path], asked)

    def test_an_unreadable_issue_does_not_take_the_quiet_path(self):
        """A failed read is not the same answer as "not a pull request"."""
        block = step_block(read(), "Resolve the base ref this gate must run from")
        self.assertIn("unreadable", block)
        # the fall-through to the pull request read is what makes it loud
        self.assertLess(block.index("unreadable"), block.index("ref=\"$(gh api"))


class TheConcurrencyGroup(unittest.TestCase):
    """المسارين ما بيمسحوش بعض، وكل واحد بيخص PR واحد."""

    def test_a_dispatch_gets_its_own_group(self):
        # من غير run_id، كل dispatch بياخد group فاضي مشترك ويقطع التاني.
        block = concurrency_block(read())
        self.assertIn("github.run_id", block)

    def test_a_started_run_is_never_cancelled(self):
        """اللي حصل على #595 و#596: run اتلغى بعد ما بدأ، وساب أحمر على الـhead.

        الاتنين اتحكموا في نفس الثانية تقريبًا (19:08:58 اتلغى، 19:09:08 عدّى)،
        والـrun اللي اتلغى كان بيكتب verdict/code وverdict/readiness فاشلين قبل
        ما يتلغي. على #398 الأحمر ده مااتمسحش: suite أحدث أخضر ما قدرش يعدّي
        الفشل اللي suite ملغي كتبه، والدمج اترفض. الحل مش إننا نكتب أحمر بشكل
        أنضف - الحل إن run بدأ ما يتلغاش أصلًا. الـrun اللي لسه مستني بيتلغي
        بدل ما يبدأ، وده ما بيسجّلش فحص.
        """
        for path in (WORKFLOW, REHEARSAL):
            block = concurrency_block(read(path))
            line = re.search(r"^  cancel-in-progress: (.+)$", block, re.MULTILINE)
            self.assertTrue(line, "%s does not say whether to cancel" % path)
            self.assertEqual(line.group(1).strip(), "false",
                             "%s cancels a run that has already started, and the "
                             "cancelled run writes red checks a later green cannot "
                             "clear: %r" % (path, line.group(1).strip()))

    def test_every_trigger_has_its_own_group(self):
        """trigger في group حد تاني بيقطع الـrun اللي هو بيعيد الحكم عليه."""
        block = concurrency_block(read())
        group = re.search(r"^  group: (.+)$", block, re.MULTILINE).group(1)
        self.assertIn("github.event_name", group,
                      "the group does not separate the triggers, so one trigger "
                      "cancels another: %r" % group)
        self.assertIn("pull_request.head.sha", group,
                      "the group does not name the head, so a run for one head "
                      "waits behind a run for another: %r" % group)
        self.assertIn("issue.number", group,
                      "a comment run has no head in its payload and would share "
                      "one group with every other comment: %r" % group)

    def test_the_comment_path_never_lands_in_a_gate_run_s_group(self):
        """#398: run التعليق والـrun اللي هو بيعيده كانوا في group واحد."""
        block = concurrency_block(read())
        group = re.search(r"^  group: (.+)$", block, re.MULTILINE).group(1)
        self.assertNotIn("'comment' || 'gate'", group,
                         "the group is still built from the two hand-written "
                         "classes instead of the event that actually triggered "
                         "it: %r" % group)

    def test_the_rehearsal_trigger_uses_the_same_group(self):
        def group_line(text):
            return re.search(r"^  group: (.+)$", concurrency_block(text),
                             re.MULTILINE).group(1).strip()
        self.assertEqual(group_line(read()), group_line(read(REHEARSAL)))



def dedent(body):
    """الإزاحة المشتركة لأقل سطر، مش عدد مسافات مفترض.

    القص بـline[10:] كان بيخرب النص بهدوء لو الـworkflow اتعاد تنسيقه:
    الاختبار كان بيفشل لسبب غلط، أو أسوأ، بينفّذ نص تاني ويعدي.
    """
    lines = body.splitlines()
    widths = [len(line) - len(line.lstrip(" ")) for line in lines if line.strip()]
    cut = min(widths) if widths else 0
    return "\n".join(line[cut:] if line.strip() else "" for line in lines)


HEREDOC = re.compile(
    r"\b(python[0-9.]*|cat|tee)\b[^\n]*<<-?\s*'?([A-Za-z_][A-Za-z0-9_]*)'?[^\n]*\n"
    r"(.*?)\n\s*\2\n", re.DOTALL)


def heredoc_blocks(block, offset=0):
    """كل heredoc في بلوك، خام: (السطر، المفسّر، الأمر، المحتوى).

    ماسح واحد للقارئين: `python_blocks` و`output_writes` بياخدوا منه، فمفيش
    مسطرتين متوازيتين بيتفرّقوا مع الوقت.
    """
    for match in HEREDOC.finditer(block):
        command = match.group(0).split("\n", 1)[0]
        line = block[:match.start()].count("\n") + 1 + offset
        yield line, match.group(1), command, dedent(match.group(3))


def python_blocks(block):
    """كل بلوكات python في جوب (من غير اللي بيتوجّه للملفات)، بمحتواها.

    نفس مسطرة output_writes، ومن نفس الماسح: أي مفسّر اسمه python بأي إصدار،
    وأي فاصل heredoc.
    """
    return [body for _line, program, command, body in heredoc_blocks(block)
            if program.startswith("python") and "GITHUB_OUTPUT" not in command]


def output_writes(block, offset=0):
    """كل كتابة في $GITHUB_OUTPUT، بأي شكل، كقائمة (السطر، النوع، المحتوى).

    بيغطي: أي مفسّر اسمه python مع أي إصدار (python، python3، python3.11)،
    وأي فاصل heredoc، وheredoc بتاع cat أو tee، وأوامر echo وprintf.
    وبيقفل الباب على الطرق غير المباشرة: متغير بيتاخد من $GITHUB_OUTPUT، أو
    توجيه لمتغير مش $GITHUB_OUTPUT نفسه، بيرجعوا "unknown" عشان الاختبار
    يفشل ويقول السطر. اللي مش بيغطيه، ومذكور هنا بدل ما يعدي بصمت:

    * ``>`` الواحدة مش مميّزة عن ``>>``. الكتابة اللي بتقصّر الملف بتتسجّل
      كتابة عادية، فمش بنقول إنها بتمسح اللي قبلها. اللي بيمنعها فعلاً إن
      الشرط بيتقري من الملف بعد آخر خطوة بتكتب فيه، والخطوة اللي بتقصّر
      هتضيّع المفاتيح اللي قبلها فيبان الفشل في مكانه.
    * الملف بيتقري كنص، مش كـYAML. أي حاجة الـYAML بيحوّلها قبل ما توصل
      للشل مش بنا شايفينها: ``\n`` جوّه نص مفتاح، أو سكربت خارجي بياخد
      مسار الملف كوسيط، أو كتابة بتحصل من غير ما كلمة GITHUB_OUTPUT تبان
      في نص الـworkflow. عشان كده الحارس ما بيدّعيش إنه بيثبت عدم وجود
      كتابة تانية؛ بيثبت إن كل كتابة مكتوبة في الملف بشكل مباشر بتمشي على
      المسطرة دي.
    """
    writes = []
    seen = set()
    for line, program, command, body in heredoc_blocks(block, offset):
        if "GITHUB_OUTPUT" not in command:
            continue
        seen.add(line)
        kind = "python" if program.startswith("python") else "shell-heredoc"
        writes.append((line, kind, body))
    aliases = set()
    for number, line in enumerate(block.splitlines(), 1 + offset):
        if number in seen:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        assigned = re.match(r"^(?:(?:export|readonly|local|declare)(?:\s+-\w+)*\s+)?"
                            r"[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?=[\"']?\$\{?GITHUB_OUTPUT",
                            stripped)
        if assigned:
            aliases.add(assigned.group(1))
            writes.append((number, "unknown", stripped))
            continue
        target = re.search(r">>?\s*\"?\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?\"?", stripped)
        if target and target.group(1) != "GITHUB_OUTPUT":
            if target.group(1) in aliases or "GITHUB_OUTPUT" in stripped:
                writes.append((number, "unknown", stripped))
            continue
        if "GITHUB_OUTPUT" not in stripped:
            continue
        if "<<" in stripped:
            writes.append((number, "unknown", stripped))
            continue
        if re.match(r"^(echo|printf)\b", stripped):
            writes.append((number, "echo", stripped))
            continue
        # أداة من الشجرة بتكتب في الملف بتوجيه: الشكل ده مقبول لأن الأداة
        # نفسها هي اللي بتكتب المفاتيح، والحارس بيسأل سؤال تاني عليها - إن
        # السكربت موجود في الشجرة، وإن كل سطر بيكتبه على stdout هو name=value
        # (tests/test_a_merge_lookup_that_lags_is_retried.py). أي برنامج تاني
        # بنفس الشكل بيفضل "unknown": الشكل مش شهادة على البرنامج.
        tool_write = re.match(
            r"^(?:if\s+!?\s*)?python[0-9.]*\s+(\S+\.py)\b.*>>\s*\"?\$\{?GITHUB_OUTPUT\}?\"?",
            stripped)
        if tool_write:
            writes.append((number, "tool", stripped))
            continue
        if ">" in stripped:
            writes.append((number, "unknown", stripped))
    return writes


def blocked_decision():
    """قرار محجوب زي اللي على head من غير توقيعين."""
    return {"pull_request": 7,
            "head_sha": "a" * 40,
            "base_sha": "b" * 40,
            "passed": False,
            "layers": {"code": {"passed": False,
                                "reason": "no valid code verdict for head aaaaaaa\nsecond line"},
                       "readiness": {"passed": False,
                                     "reason": "no valid readiness verdict for head aaaaaaa"}}}


def run_heredoc(body, decision):
    """بينفذ بلوك python على قرار مكتوب في فولدر مؤقت، وبيرجّع اللي طبع."""
    import json
    import subprocess
    import sys
    import tempfile
    script = dedent(body)
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "verdict-decision.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(decision, handle)
        result = subprocess.run([sys.executable, "-c", script], cwd=folder,
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise AssertionError("the workflow block failed: %s" % result.stderr)
        return result.stdout


class OneScannerForBothReaders(unittest.TestCase):
    """القارئين بيقروا من ماسح واحد: مسطرتين متوازيتين بيتفرّقوا مع الوقت."""

    sample = ("      - name: write\n"
              "        run: |\n"
              "          python - >> \"$GITHUB_OUTPUT\" <<'EOF'\n"
              "          print(\"code=pass\")\n"
              "          EOF\n"
              "      - name: log\n"
              "        run: |\n"
              "          python - <<'EOF'\n"
              "          print(\"evaluated: PR #1\")\n"
              "          EOF\n")

    def test_both_readers_read_through_the_one_scanner(self):
        module = sys.modules[__name__]
        with mock.patch.object(module, "heredoc_blocks",
                               lambda *args, **kwargs: iter(())):
            self.assertEqual([], python_blocks(self.sample),
                             "python_blocks did not read through heredoc_blocks")
            built = [kind for _line, kind, _body in output_writes(self.sample)
                     if kind != "unknown"]
            self.assertEqual([], built,
                             "output_writes built a heredoc body without the scanner: %r"
                             % (built,))


class TheTwoReadersAgree(unittest.TestCase):
    """على البوابة الحقيقية: كل بلوك python بيتقرا مرة واحدة، من القارئ اللي بيملكه."""

    def test_every_python_block_in_the_gate_is_read_by_the_reader_that_owns_it(self):
        block = job_block(read(), "verdict")
        logged = python_blocks(block)
        written = [body for _line, kind, body in output_writes(block)
                   if kind == "python"]
        self.assertTrue(logged,
                        "the verdict job has no log block, so agreement proves nothing")
        self.assertTrue(written,
                        "the verdict job has no output block, so agreement proves nothing")
        for _line, program, command, body in heredoc_blocks(block):
            if not program.startswith("python"):
                continue
            if "GITHUB_OUTPUT" in command:
                self.assertIn(body, written,
                              "a python block writing the outputs was missed by output_writes")
                self.assertNotIn(body, logged,
                                 "a block writing the outputs was counted as a log block")
            else:
                self.assertIn(body, logged,
                              "a python log block was missed by python_blocks")


class TheRemovalRecord(unittest.TestCase):
    """سبب إعادة التسمية ما يدّعيش إن الفرع كسب اختبار كان على main."""

    def test_the_reason_does_not_claim_a_test_this_change_did_not_add(self):
        import json
        with open(os.path.join(HERE, "tools", "test_removals.json"),
                  encoding="utf-8") as handle:
            removals = json.load(handle)
        key = ("tests/test_verdict_gate_workflow.py::TheCommentPath."
               "test_an_alias_declared_with_a_prefix_is_still_followed")
        reason = removals[key]
        self.assertIn("test_an_alias_that_is_followed_still_classifies_the_write_line",
                      reason)
        self.assertIn("already on main", reason)
        self.assertNotIn("gained", reason,
                         "the record says this change gained a test that main already has")


class HowTheStepReadsADecision(unittest.TestCase):
    """الخطوة نفسها بتتشغّل، واللي بتكتبه بيتقارن حرفيًا.

    حذف بلوك الطباعة بيفشّل اختبار في الملف ده، لكن تغيير طريقة قراءته
    لمفتاح مش موجود ما بيفشّلش حاجة: الاختبارات كانت بتدور على وجود السطر،
    مش على اللي السطر بيقوله. الاختبارين دول بيشغّلوا خطوة القرار بمحرك
    وهمي بيكتب قرار معروف، مرة بقرار كامل ومرة بقرار ناقص المفاتيح،
    وبيتقارن اللي وصل لـ`GITHUB_OUTPUT` واللي اتطبع، حرف بحرف.
    """

    def decide_script(self):
        """الـ`run: |` بتاع خطوة القرار لحد آخر سطر فيها، من غير اللي بعدها.

        `step_script` بتاخد لحد أول `- name:` بعمق ٦، والخطوة دي آخر خطوة في
        جوبها، فأول `- name:` بعدها بتاع جوب تاني وبيتجاب معاها. الحد هنا
        هو المسافة البادئة: أول سطر أقل من مسافة جسم الـrun بيقفل الجسم.
        """
        block = step_block(read(), "Decide the two verdicts")
        lines = block.splitlines()
        start = None
        for index, line in enumerate(lines):
            if line.strip() == "run: |":
                start = index + 1
                break
        assert start is not None, "no run: | in the deciding step"
        indent = len(lines[start]) - len(lines[start].lstrip())
        body = []
        for line in lines[start:]:
            if line.strip() and (len(line) - len(line.lstrip())) < indent:
                break
            body.append(line[indent:] if line.strip() else "")
        return "\n".join(body).replace("${{ github.event.issue.number }}", "259")

    def run_decide(self, decision):
        import json
        script = self.decide_script()
        folder = tempfile.mkdtemp(prefix="gate-decide-")
        os.makedirs(os.path.join(folder, "tools"))
        with io.open(os.path.join(folder, "tools", "verdict_gate.py"),
                     "w", encoding="utf-8", newline="\n") as handle:
            handle.write(
                "import json, os\n"
                "with open(os.environ['FAKE_DECISION'], encoding='utf-8') as src:\n"
                "    decision = json.load(src)\n"
                "with open('verdict-decision.json', 'w', encoding='utf-8') as out:\n"
                "    json.dump(decision, out)\n")
        target = os.path.join(folder, "decision.json")
        with io.open(target, "w", encoding="utf-8") as handle:
            json.dump(decision, handle)
        event = os.path.join(folder, "event.json")
        with io.open(event, "w", encoding="utf-8") as handle:
            handle.write("{}")
        out = os.path.join(folder, "out.txt")
        summary = os.path.join(folder, "summary.txt")
        path = os.path.join(folder, "step.sh")
        with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(script)
        env = dict(os.environ)
        env.update({"GITHUB_EVENT_NAME": "pull_request_target",
                    "GITHUB_REPOSITORY": "owner/repo", "GITHUB_EVENT_PATH": event,
                    "GITHUB_OUTPUT": out, "GITHUB_STEP_SUMMARY": summary,
                    "FAKE_DECISION": target})
        shell = bash_that_works()
        if not shell:
            raise unittest.SkipTest(
                "no bash on this machine can run the step: on Windows `bash` on PATH "
                "is the WSL launcher, and no Git Bash was found at the standard paths")
        result = subprocess.run([shell, path], env=env, cwd=folder,
                                capture_output=True, text=True)
        written = ""
        if os.path.exists(out):
            with io.open(out, encoding="utf-8") as handle:
                written = handle.read()
        return result, written

    def test_a_complete_decision_writes_one_layer_and_one_readable_line(self):
        head, base = "a" * 40, "b" * 40
        result, written = self.run_decide({
            "pull_request": 259, "head_sha": head, "base_sha": base,
            "passed": False,
            "layers": {"code": {"passed": True,
                                "reason": "the code record is on the head"},
                       "readiness": {"passed": False,
                                     "reason": "no readiness record\nfor this head"}}})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            written,
            "code=pass\ncode_reason=the code record is on the head\n",
            "the step wrote something other than the code row and its reason; "
            "the readiness row in the decision is not the gate's to publish")
        self.assertIn("evaluated: PR #259 head %s base %s -> blocked" % (head, base),
                      result.stdout)

    def test_a_decision_missing_its_keys_says_so_instead_of_dying(self):
        """قرار من غير مفاتيح: السطر بيقول (none) و(unread)، والخطوة ما بتموتش."""
        result, written = self.run_decide({
            "passed": False,
            "layers": {"code": {"passed": False, "reason": "no code record"},
                       "readiness": {"passed": False, "reason": "no readiness record"}}})
        self.assertEqual(result.returncode, 0,
                         "a decision without its keys took the step down: "
                         + result.stdout + result.stderr)
        self.assertIn("evaluated: PR #(none) head (none) base (unread) -> blocked",
                      result.stdout,
                      "the log line does not say which fields it could not read")
        self.assertEqual(
            written,
            "code=fail\ncode_reason=no code record\n")


if __name__ == "__main__":
    unittest.main()


class TheDecidingJobIsNotCalledTheVerdict(unittest.TestCase):
    """الجوب اللي بيقرر مش بيتسمّى «الحكم» على main.

    على main الجوب ده بيبقى أخضر وتحته الطبقتين الاتنين skipped: ولاد الاتنين
    مقصورين على غير التعليقات عن قصد، والتعليق مايفشلش على main. من غير اسم
    صريح، الـcontext هو معرّف الجوب `verdict`، وده بيتقري كأن فيه حكم اتاخد
    على الكوميت اللي الإصدار هيتقطع منه.
    """

    def test_the_parent_context_does_not_read_as_a_verdict(self):
        block = job_block(read(), "verdict")
        name = re.search(r"^    name: (.+)$", block, re.MULTILINE)
        self.assertIsNotNone(
            name, "the deciding job has no name, so its context is the bare job id 'verdict'")
        value = name.group(1).strip().strip('"\'')
        self.assertNotEqual(value, "verdict", "the deciding job is called the verdict")
        self.assertIn("hands", value,
                      "the name does not say what the job does: %r" % value)

    def test_the_two_required_contexts_keep_the_names_the_ruleset_requires(self):
        text = read()
        for context in ("verdict/code", "verdict/readiness"):
            self.assertIn("name: %s" % context, text,
                          "%s is a required context and lost its name" % context)
        import json
        with open(os.path.join(HERE, ".github", "ruleset-baseline.json"),
                  encoding="utf-8") as handle:
            names = json.load(handle)["contexts"]
        self.assertIn("verdict/code", names)
        self.assertIn("verdict/readiness", names)
        self.assertNotIn("verdict", names,
                         "the ruleset requires the bare 'verdict' context")

class TheDecidingJob(unittest.TestCase):
    """الجوب اللي بيحكم ما بيشتغلش في حتة ما يقدرش يحكم فيها."""

    def test_it_does_not_run_on_a_comment_that_is_not_a_pull_request(self):
        block = job_block(read(), "verdict")
        line = re.search(r"^    if: (.+)$", block, re.MULTILINE)
        self.assertTrue(line, "the deciding job has no condition, so a comment on a "
                              "plain issue runs it and it goes green having judged nothing")
        condition = line.group(1).strip()
        self.assertIn("github.event.issue.pull_request", condition,
                      "the condition does not ask whether the issue is a pull request: %r"
                      % condition)
        self.assertIn("issue_comment", condition,
                      "the condition does not name the event it is protecting: %r" % condition)

    def test_a_cancelled_decision_writes_no_layer_failure(self):
        """جوب اتلغي قبل ما يحكم ما كتبش حكم - لا أحمر ولا أخضر.

        الشكل القديم كان بيسجّل `::error::verdict/code issued no verdict`، وده
        أحمر على الـhead. والأحمر اللي كتبه run ملغي ما بيتشالش بـsuite أخضر
        أحدث (حدود #398)، فالسطر ده كان بيقفل الدمج على head ما حدش حكم عليه
        أصلًا. اللي بيتكتب بدل الفشل هو ولا حاجة: الجوب ما بيشتغلش، والـrun
        اللي عدّى هو اللي بيحكم.
        """
        text = read()
        for job, layer in (("verdict-code", "code"), ("verdict-readiness", "readiness")):
            block = job_block(text, job)
            line = re.search(r"^    if: (.+)$", block, re.MULTILINE)
            self.assertTrue(line, "%s has no condition, so it runs on a cancelled "
                                  "decision and reports one" % job)
            condition = line.group(1).strip()
            # والشرط رجع لـ`always()` بعد ما اتثبت إنه كان بيخلي الوقعة
            # تعدّي: الجوب اللي شرطه false بيتسجل skipped، وskipped بيعدّي
            # الفحص المطلوب زي success. فالقرار الملغي والقرار الواقع الاتنين
            # بيسدّوا الدمج دلوقتي، والاختبار السلوكي في
            # tests/test_a_crashed_gate_publishes_no_verdict.py هو اللي
            # بيثبت الحالة، مش السطر ده.
            self.assertIn("always()", condition,
                          "%s does not run when the decision was cancelled or "
                          "crashed, so it publishes skipped and skipped passes "
                          "the required context: %r" % (job, condition))
            self.assertNotIn('= "cancelled"', block,
                             "%s still has a branch that turns a cancelled "
                             "decision into a check of its own" % job)
            self.assertNotIn("::error::verdict/%s issued no verdict" % layer, block,
                             "%s still writes a failure for a decision it never "
                             "made" % job)

class APassingContextSaysWhatItCounted(unittest.TestCase):
    """#536: فحص أخضر من غير سبب بيقدر يخبي بلوك مش مقروء.

    `verdict/code` أخضر على head فيه رفض في 2026-12-26 كان فحص من غير أي كلام:
    مافيش output title، ومافيش output summary، ومفيش annotation. الفحص المطلوب
    بيتقرا من الـconclusion، فالملاحظة دي هي المكان الوحيد اللي السبب بيوصل فيه
    للناس اللي بتقرا الفحص.
    """

    def test_each_context_states_the_reason_it_passed_on(self):
        text = read()
        for job, name in (("verdict-code", "verdict/code"),
                          ("verdict-readiness", "verdict/readiness")):
            block = job_block(text, job)
            self.assertIn("::notice title=%s counted::" % name, block,
                          "%s passes without saying what it counted" % job)
            notice = re.search(r'::notice title=%s counted::[^\n]*' % name, block)
            self.assertIn("REASON", notice.group(0),
                          "%s does not carry the gate's reason: %r"
                          % (job, notice.group(0)))
