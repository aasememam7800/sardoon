# -*- coding: utf-8 -*-
"""قرار البوابة بيتقرا تاني وقت الدمج، ومفيش قرار بيتاخد على ذمة نفسه.

العيب: القرار بيتكتب في ملف، والملف مالوش تاريخ انتهاء. ريكورد بيتنشر بعد
القرار بيوصل لصفحة البول ريكوست وما بيوصلش للدمج، والبوابة ما بتعيدش تقرر
لوحدها - فدمج بيتعمل على قرار قديم، أو بيتقفل على ريكورد موجود. اتقاس على
`c9eae7c2` (ريكورد 8184073462 الساعة 11:32:51Z، والرفض الساعة 11:39:46Z) وعلى
#756 و#773.

البوابة الجديدة: `tools/merge.sh` هو مسار الدمج - بياخد رقم البول ريكوست
والقاعدة اللي متوقعة، بينادي `verdict_gate.recheck` على الهيد في اللحظة دي،
وبيدمج بس لو خرج صفر. والريكورد نفسه هو اللي بيحرّك القرار، مش ذاكرة حد.

والتفصيلة اللي خلّت التشخيص ياخد وقت: ريكورد ناقص وريكورد موجود بس مش موقّع
كانوا بيطلعوا نفس الجملة بالظبط، فالقارئ ما يعرفش يروح فين. الحالتين هنا
لازم يقولوا حاجتين مختلفين.
"""
import http.server
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)

import verdict_gate  # noqa: E402

HEAD = "a" * 40
BASE = "b" * 40


def _record(comment_id, created, *, reviewer=True, verdict="approve", head=HEAD, base=BASE):
    """بلوك حكم زي اللي بيتكتب في الكومنت."""
    lines = [
        "<!-- subflow-verdict v1",
        '{ "schema": "subflow.verdict/v1", "pr": 7, "layer": "code",',
        '  "verdict": "%s", "issuer": "aasememam7800",' % verdict,
        '  "issued_at": "2026-12-30T09:00:00Z",' if created is None else
        '  "issued_at": "%s",' % created,
        '  "head_sha": "%s", "base_sha": "%s",' % (head, base),
        '  "not_tested": ["nothing"],',
        '  "notes": "written by his assistant" }',
        "-->",
    ]
    if reviewer:
        lines.insert(2, '  "role": "reviewer", "agent": "agent-REVIEWER0001",')
        return ("\n".join(lines) + "\n\nThis is the review itself, on this head "
                "and this base.\n\n- Role: reviewer, agent: agent-REVIEWER0001, "
                "written by his assistant")
    return "\n".join(lines) + "\n\n- Aasem Emam, written by his assistant"


class _Api(object):
    """أقل واجهة اللي `recheck` بيقرا منها: البول ريكوست، والتعليقات، والـtip."""

    def head_committed_at(self, sha):
        # The head commit is older than every record these cases build, so the
        # issued-at binding is not the fact under test here - except in the one
        # case that moves it forward to watch the gate hand it over.
        return verdict_gate.aware(self._committed_at)

    repo = "aasememam7800/sardoon"

    def __init__(self, comments, head=HEAD, base=BASE,
                 committed_at="2020-01-01T00:00:00Z"):
        self._comments = comments
        self._head = head
        self._base = base
        self._committed_at = committed_at

    def pull(self, number):
        return {"number": number, "head": {"sha": self._head},
                "base": {"ref": "main"}}

    def issue_comments(self, number):
        return self._comments

    def get(self, path):
        if "/git/ref/heads/" in path:
            return {"object": {"sha": self._base}}
        raise AssertionError("unexpected read: %s" % path)


import contextlib


@contextlib.contextmanager
def _gate_inputs():
    """الفحوص المطلوبة والـtip: الستاب هنا عشان الحالة تبقى عن الريكوردات وحدها."""
    saved = (verdict_gate.head_checks, verdict_gate.required_contexts)
    verdict_gate.head_checks = lambda api, sha: ([], [], ["check-%d" % i for i in range(20)])
    verdict_gate.required_contexts = lambda base_sha=None, root=None: ({}, None)
    try:
        yield
    finally:
        verdict_gate.head_checks, verdict_gate.required_contexts = saved


def _comment(comment_id, body, created="2026-12-30T09:00:00Z"):
    return {"id": comment_id, "body": body, "created_at": created,
            "user": {"login": "aasememam7800"}}


def test_a_head_with_no_record_comment_at_all_is_refused_by_its_own_sentence():
    api = _Api([_comment(1, "just a comment, no block")])
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, 7, {"aasememam7800"})
    assert not ok, reason
    assert "no record comment" in reason, reason


def test_a_record_that_declares_no_review_reads_differently():
    api = _Api([_comment(2, _record(2, "2026-12-30T09:00:00Z", reviewer=False))])
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, 7, {"aasememam7800"})
    assert not ok, reason
    assert "declares no independent review" in reason, reason
    assert "2" in reason, "the refusal does not name the comment it read: %s" % reason
    assert "no record comment" not in reason, (
        "a present but unsigned record reads like a missing one: %s" % reason)


def _real_record():
    """الريكورد الحقيقي 8216467113 زي ما الـAPI رجّعه، من غير أي تركيب من عندنا."""
    path = os.path.join(HERE, "tests", "fixtures", "record_8216467113.md")
    with open(path, encoding="utf-8") as handle:
        raw = handle.read()
    marker = "# --- body follows ---\n"
    assert marker in raw, "the fixture lost its header marker"
    header, body = raw.split(marker, 1)
    import verdict_record as vr
    records = vr.parse_body(body)
    assert len(records) == 1, "the fixture no longer holds one record block"
    return header, body, records[0]


def test_a_record_that_declares_a_review_passes_the_recheck():
    header, body, record = _real_record()
    comment_id = int(header.split("comment id: ")[1].splitlines()[0])
    captured = header.split("created at: ")[1].splitlines()[0].strip()
    head, base = record["head_sha"], record["base_sha"]
    api = _Api([_comment(comment_id, body, created=captured)], head=head, base=base)
    number = record["pr"]
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, number, {"aasememam7800"}, head_sha=head)
    assert ok, reason
    assert record["role"] == "reviewer", (
        "the fixture's record is no longer the reviewer's form: %r" % record["role"])


def test_the_gate_hands_the_head_commit_time_to_the_binding():
    """البوابة بتوصّل وقت الكوميت للفحص - وده ادعاء تاني غير إن الفحص بيرفض.

    `bind()` بيثبت إن ريكورد سبق الكوميت بيترفض. الملف ده بيثبت إن البوابة
    بتسلّم الوقت اللي بيخلي الرفض ممكن أصلًا: الريكورد الحقيقي زي ما الـAPI
    رجّعه، وفيك بيفتكر إن الكوميت اتعمل في 2030. من غير الحالة دي السطر اللي
    بيسلّم الوقت في `collect()` مالوش حالة، وشيله بيسيب المجموعة خضرا - اتقاس
    على 24 ملف بيفتحوا `verdict_record` أو `verdict_gate`: 463 pass بالسطر
    ومن غيره. القاعدة متثبتة، والتوصيل كان مش متثبت.
    """
    header, body, record = _real_record()
    comment_id = int(header.split("comment id: ")[1].splitlines()[0])
    captured = header.split("created at: ")[1].splitlines()[0].strip()
    head, base = record["head_sha"], record["base_sha"]
    api = _Api([_comment(comment_id, body, created=captured)], head=head, base=base,
               committed_at="2030-01-01T00:00:00Z")
    number = record["pr"]
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, number, {"aasememam7800"}, head_sha=head)
    assert not ok, "the gate passed a record that predates the commit it judges"
    assert "before the head commit" in reason, reason
    # الوقتين في الرفض، وإلا اللي بيقراه مش قادر يتأكد من واحد منهم.
    assert record["issued_at"] in reason, reason
    assert "2030-01-01T00:00:00Z" in reason, reason


def test_a_newer_record_that_contradicts_the_decision_is_refused_and_named():
    api = _Api([_comment(4, _record(4, "2026-12-30T09:00:00Z", verdict="approve")),
                _comment(5, _record(5, "2026-12-30T09:30:00Z", verdict="reject"),
                         created="2026-12-30T09:30:00Z")])
    artifact = {"pull_request": 7, "head_sha": HEAD, "base_sha": BASE,
                "passed": True, "decided_by": ["code"]}
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, 7, {"aasememam7800"}, artifact=artifact)
    assert not ok, reason
    assert "5" in reason, "the refusal does not name the newer record: %s" % reason
    assert "2026-12-30T09:30:00Z" in reason, (
        "the refusal does not give the newer record's time: %s" % reason)
    # الجملة نفسها، مش الـid: جملة «مش موقّع» بتحمل الـid والوقت برضه، فحالة
    # بتقيس وجودهم بس بتعدّي من غير ما توصل لفرع التعارض أصلاً.
    assert "a newer record contradicts the decision" in reason, (
        "the refusal reads like the unsigned-record branch, so the case never "
        "reached the conflict branch: %s" % reason)
    assert "declares no independent review" not in reason, (
        "a signed rejection is being refused as unsigned: %s" % reason)


def test_the_recheck_does_not_trust_the_artifact_it_was_handed():
    api = _Api([_comment(6, "no block here at all")])
    artifact = {"pull_request": 7, "head_sha": HEAD, "base_sha": BASE,
                "passed": True, "decided_by": ["code"]}
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, 7, {"aasememam7800"}, artifact=artifact)
    assert not ok, "the artifact was believed over the records on the head"


class _StubApi(object):
    """مخدم محلي بيسجّل النداء ويرد باللي الحالة عايزاه.

    الحالة هي اللي بتقول النداء رايح فين، فمفيش سكربت curl بديل ومفيش اعتماد على
    إزاي نظام التشغيل بيحل الأسماء. الريد يوم 30 ديسمبر كان اختبار وصل لـendpoint
    الدمج الحقيقي: السكربت البديل كان الحاجة الوحيدة في السكة، وده مش خاصية في
    الحالة. هنا لو السكربت رجع للافتراضي، النداء بيروح لمضيف تاني وما بيوصلش
    للمخدم ده، والحالة بتفشل.
    """

    def __init__(self, status=200, body='{"merged": true, "sha": "cafe"}',
                 routes=None):
        self.status = status
        self.body = body
        self.routes = routes or {}
        self.requests = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_PUT(self):
                length = int(self.headers.get("Content-Length") or 0)
                outer.requests.append({"method": "PUT", "path": self.path,
                                       "body": self.rfile.read(length).decode("utf-8")})
                self._answer()

            def do_GET(self):
                outer.requests.append({"method": "GET", "path": self.path, "body": ""})
                self._answer()

            def _answer(self):
                body = outer.body
                # أطول تطابق بيفوز: مسار الدمج بادئ بنفس بادئة البول ريكوست،
                # فاختيار أول تطابق كان بيرد على الدمج بجسم البول ريكوست.
                for prefix in sorted(outer.routes, key=len, reverse=True):
                    if self.path.startswith(prefix):
                        body = outer.routes[prefix]
                        break
                payload = body.encode("utf-8")
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return "http://127.0.0.1:%d" % self.server.server_address[1]

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def _closed_port():
    """بورت اتفتح واتقفل: النداء عليه بيرجع connection refused."""
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def _run_merge(tmp, gate_exit, api_base, env_extra=None, stub_gate=True, base=BASE, pr="7"):
    """بيشغّل tools/merge.sh، وبيرجع نتيجة السكربت ونداءات البوابة.

    `stub_gate=False` بيسيب البوابة الحقيقية في مكانها: الحالات اللي بتعدّي على
    البوابة البديلة بتثبت الترتيب، وما بتقدرش تفشل في البرنامج اللي بتختبره -
    خطأ الوسيط عاش عشرة حالات كده. حالة واحدة لازم تعدّي على الـparser الحقيقي.
    """
    log = os.path.join(tmp, "calls.log")
    stub_python = os.path.join(tmp, "python3")
    with open(stub_python, "w") as handle:
        handle.write('#!/bin/sh\necho "python3 $*" >> "%s"\n'
                     'echo "head_sha=%s"\nexit %d\n' % (log, HEAD, gate_exit))
    os.chmod(stub_python, os.stat(stub_python).st_mode | stat.S_IEXEC)
    path = (tmp + os.pathsep + os.environ.get("PATH", "")) if stub_gate else os.environ.get("PATH", "")
    env = dict(os.environ, PATH=path,
               GITHUB_TOKEN="stub-token", GITHUB_REPOSITORY="stub/repo",
               MERGE_API_BASE=api_base, GITHUB_API_URL=api_base)
    env.update(env_extra or {})
    result = subprocess.run(["sh", os.path.join(HERE, "tools", "merge.sh"), pr, base],
                            capture_output=True, text=True, env=env)
    gate_calls = open(log).read() if os.path.exists(log) else ""
    return result, gate_calls


def test_the_entry_point_merges_nothing_when_the_recheck_refuses():
    stub = _StubApi()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result, gate_calls = _run_merge(tmp, gate_exit=1, api_base=stub.url)
    finally:
        stub.stop()
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "python3" in gate_calls, "the recheck was never run: %r" % gate_calls
    assert stub.requests == [], "a merge was attempted after the recheck refused: %r" % stub.requests
    assert "refused" in output.lower(), "the refusal did not say it refused: %s" % output


def test_the_entry_point_merges_when_the_recheck_passes():
    stub = _StubApi()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result, _ = _run_merge(tmp, gate_exit=0, api_base=stub.url)
    finally:
        stub.stop()
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert len(stub.requests) == 1, "the merge was not called exactly once: %r" % stub.requests
    call = stub.requests[0]
    assert call["method"] == "PUT", call
    assert call["path"] == "/repos/stub/repo/pulls/7/merge", (
        "the merge did not go to the address the case set: %r" % call["path"])
    assert "merge_method" in call["body"], "the merge call does not say how to merge: %r" % call
    assert "commit_title" not in call["body"], (
        "the merge call sets a commit title, which renames the merge commit: %r" % call)


def test_the_entry_point_says_github_refused_when_the_merge_call_fails():
    stub = _StubApi(status=405, body='{"message": "Base branch was modified. Review and try the merge again."}')
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result, _ = _run_merge(tmp, gate_exit=0, api_base=stub.url)
    finally:
        stub.stop()
    output = result.stdout + result.stderr
    assert len(stub.requests) == 1, "the merge was never called: %r" % stub.requests
    assert result.returncode != 0, "the entry point exited zero on a merge GitHub refused: %s" % output
    assert "github refused the merge" in output.lower(), (
        "the failure does not say GitHub refused it: %s" % output)
    assert "did not say the pull request merged" not in output, (
        "a refused merge and an unconfirmed one read the same: %s" % output)


def test_the_entry_point_says_the_merge_is_unconfirmed_when_the_body_says_merged_false():
    stub = _StubApi(body='{"merged": false, "message": "not merged"}')
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result, _ = _run_merge(tmp, gate_exit=0, api_base=stub.url)
    finally:
        stub.stop()
    output = result.stdout + result.stderr
    assert len(stub.requests) == 1, "the merge was never called: %r" % stub.requests
    assert result.returncode != 0, "the entry point exited zero on a response that did not merge: %s" % output
    assert "did not say the pull request merged" in output.lower(), (
        "the failure does not say the merge is unconfirmed: %s" % output)
    assert "github refused the merge" not in output, (
        "an unconfirmed merge and a refused one read the same: %s" % output)


def test_the_entry_point_fails_rather_than_falling_back_to_the_real_host():
    port = _closed_port()
    with tempfile.TemporaryDirectory() as tmp:
        result, _ = _run_merge(tmp, gate_exit=0, api_base="http://127.0.0.1:%d" % port)
    output = result.stdout + result.stderr
    assert result.returncode != 0, (
        "the entry point reported a merge it could not have made: %s" % output)
    assert "(curl exit 7)" in output, (
        "the failure is not a refused connection, so the call did not stay at the "
        "address the case set: %s" % output)


def _gate_routes(record, head=HEAD, base=BASE, pr=7, created="2026-12-30T09:00:05Z"):
    """الردود اللي البوابة الحقيقية بتقراها، عشان الحالة تعدّي على الـparser الحقيقي."""
    import json as _json
    with open(os.path.join(HERE, ".github", "ruleset-baseline.json"), encoding="utf-8") as handle:
        contexts = _json.load(handle)["contexts"]
    runs = [{"name": name, "status": "completed", "conclusion": "success",
             "completed_at": "2026-12-30T09:05:00Z"}
            for name in contexts if name not in ("verdict/code", "verdict/readiness")]
    return {
        "/repos/stub/repo/pulls/%d" % pr: _json.dumps(
            {"number": pr, "head": {"sha": head}, "base": {"ref": "main"},
             "user": {"login": "aasememam7800"}}),
        "/repos/stub/repo/git/ref/heads/main": _json.dumps({"object": {"sha": base}}),
        "/repos/stub/repo/issues/%d/comments" % pr: _json.dumps(
            [{"id": 9, "body": record, "created_at": created,
              "user": {"login": "aasememam7800"}}]),
        "/repos/stub/repo/commits/": _json.dumps({"total_count": len(runs), "check_runs": runs}),
        "/repos/stub/repo/pulls/%d/merge" % pr: _json.dumps({"merged": True, "sha": head}),
    }


def test_the_real_gate_and_the_entry_point_agree_end_to_end():
    """حالة واحدة على البوابة الحقيقية: خطأ وسيط ما بيمسكوش غير الـparser نفسه.

    اللي بتثبته: الـparser الحقيقي اشتغل، وجوابه وصل لنداء الدمج. اللي مش
    بتثبته: إن البوابة حكمت - recheck بيرجّع pass من غير ما يحكم بيسيب
    الحالة دي خضرا. الحد مكتوب هنا مش في اسم الحالة.
    """
    header, body, record = _real_record()
    head, base = record["head_sha"], record["base_sha"]
    created = header.split("created at: ")[1].splitlines()[0].strip()
    stub = _StubApi(routes=_gate_routes(body, head=head, base=base,
                                        pr=record["pr"], created=created))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result, _ = _run_merge(tmp, gate_exit=0, api_base=stub.url,
                                   stub_gate=False, base=base, pr=str(record["pr"]))
    finally:
        stub.stop()
    output = result.stdout + result.stderr
    assert "required: --repo" not in output, (
        "the entry point does not pass the repository to the gate: %s" % output)
    assert result.returncode == 0, output
    merges = [r for r in stub.requests if r["path"].endswith("/merge")]
    assert len(merges) == 1, "the merge was not called once: %r" % stub.requests
    assert '"sha"' in merges[0]["body"], (
        "the merge call does not name the head the recheck checked: %r" % merges[0]["body"])
    assert head in merges[0]["body"], (
        "the merge call names a head other than the one checked: %r" % merges[0]["body"])


def test_a_block_that_declares_no_role_still_reads_as_no_independent_review():
    """الطرف التاني لإصلاح الدور: بلوك من غير دور ما يبقاش مراجع بالغلط."""
    anonymous = _record(11, "2026-12-30T09:00:00Z", reviewer=False)
    api = _Api([_comment(11, anonymous)])
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, 7, {"aasememam7800"})
    assert not ok, reason
    assert "declares no independent review" in reason, (
        "a block that declares no role at all is no longer refused as unsigned: %s" % reason)
