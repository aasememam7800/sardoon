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
import os
import stat
import subprocess
import sys
import tempfile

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

    repo = "aasememam7800/sardoon"

    def __init__(self, comments, head=HEAD, base=BASE):
        self._comments = comments
        self._head = head
        self._base = base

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


def test_the_recheck_does_not_trust_the_artifact_it_was_handed():
    api = _Api([_comment(6, "no block here at all")])
    artifact = {"pull_request": 7, "head_sha": HEAD, "base_sha": BASE,
                "passed": True, "decided_by": ["code"]}
    with _gate_inputs():
        ok, reason = verdict_gate.recheck(api, 7, {"aasememam7800"}, artifact=artifact)
    assert not ok, "the artifact was believed over the records on the head"


def _run_merge(tmp, gate_exit, env_extra=None, curl_exit=0,
               curl_body='{"merged": true, "sha": "cafe"}'):
    """بيشغّل tools/merge.sh بسكربتات بديلة في PATH، وبيرجع اللي اتنادى.

    الرد والكود بيتحكموا من بره، لأن السكربت المفروض يحكم على الدمج من الاتنين:
    HTTP error ليه كود مش صفر، و200 بيقول `merged: false` دمج ما حصلش.
    """
    log = os.path.join(tmp, "calls.log")
    stub_python = os.path.join(tmp, "python3")
    stub_curl = os.path.join(tmp, "curl")
    for path, body in ((stub_python, "#!/bin/sh\nexit %d\n" % gate_exit),
                       (stub_curl, "#!/bin/sh\necho \"curl $*\" >> \"%s\"\nprintf '%%s' '%s'\nexit %d\n"
                        % (log, curl_body, curl_exit))):
        with open(path, "w") as handle:
            handle.write(body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    env = dict(os.environ, PATH=tmp + os.pathsep + os.environ.get("PATH", ""),
               GITHUB_TOKEN="stub", GITHUB_REPOSITORY="aasememam7800/sardoon")
    env.update(env_extra or {})
    result = subprocess.run(["sh", os.path.join(HERE, "tools", "merge.sh"), "7", BASE],
                            capture_output=True, text=True, env=env)
    calls = open(log).read() if os.path.exists(log) else ""
    return result, calls


def test_the_entry_point_merges_nothing_when_the_recheck_refuses():
    with tempfile.TemporaryDirectory() as tmp:
        result, calls = _run_merge(tmp, gate_exit=1)
    assert result.returncode != 0, result.stdout + result.stderr
    assert calls == "", "a merge was attempted after the recheck refused: %s" % calls
    assert "refused" in (result.stdout + result.stderr).lower(), (
        "the refusal did not say it refused: %s" % (result.stdout + result.stderr))


def test_the_entry_point_merges_when_the_recheck_passes():
    with tempfile.TemporaryDirectory() as tmp:
        result, calls = _run_merge(tmp, gate_exit=0)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "merge" in calls, "the merge was never called: %r" % calls
    assert "merge_method" in calls, "the merge call does not say how to merge: %r" % calls
    assert "commit_title" not in calls, (
        "the merge call sets a commit title, which renames the merge commit: %r" % calls)


def test_the_entry_point_says_github_refused_when_the_merge_call_fails():
    with tempfile.TemporaryDirectory() as tmp:
        result, calls = _run_merge(tmp, gate_exit=0, curl_exit=22,
                                   curl_body='{"message": "Base branch was modified. Review and try the merge again."}')
    output = result.stdout + result.stderr
    assert result.returncode != 0, (
        "the entry point exited zero on a merge GitHub refused: %s" % output)
    assert "merge" in calls, "the merge was never called: %r" % calls
    assert "github refused the merge" in output.lower(), (
        "the failure does not say GitHub refused it: %s" % output)
    assert "did not say the pull request merged" not in output, (
        "a refused merge and an unconfirmed one read the same: %s" % output)


def test_the_entry_point_says_the_merge_is_unconfirmed_when_the_body_says_merged_false():
    with tempfile.TemporaryDirectory() as tmp:
        result, calls = _run_merge(tmp, gate_exit=0,
                                   curl_body='{"merged": false, "message": "not merged"}')
    output = result.stdout + result.stderr
    assert result.returncode != 0, (
        "the entry point exited zero on a response that did not merge: %s" % output)
    assert "merge" in calls, "the merge was never called: %r" % calls
    assert "did not say the pull request merged" in output.lower(), (
        "the failure does not say the merge is unconfirmed: %s" % output)
    assert "github refused the merge" not in output, (
        "an unconfirmed merge and a refused one read the same: %s" % output)
