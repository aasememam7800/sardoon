# -*- coding: utf-8 -*-
"""الـgate بيقول بالـid الريكورد اللي اتحكم بيه، مش بالوقت بس.

على #717 كان على الـhead ريكوردين من الكاتب: `8158902086` (17:41:38Z، اتجاوِز)
و`8158969112` (17:44:10Z، اللي حكم). الـgate طبع `approve verdict from
aasememam7800, declared at ..., published at ...` للاتنين بنفس الشكل، فسؤال
«أنهي واحد فيهم اللي اتحكم بيه» ما كانش ليه جواب من مخرَج الـgate: كان لازم
يترتّب `issued_at` في الكومنتات ويُستنتج. الاختيار اللي بيتعرف بالاستنتاج مش
قابل للتتبّع من الـgate نفسه.

فالمطلوب في #718: كل طبقة الـgate بتحكم عليها تطبع id الريكورد اللي اختارته،
في اللوج وفي ملف القرار، جنب الوقتين اللي بتطبعهما أصلًا. القاعدة ما اتغيرتش -
اللي اتغير إن الـgate بقى يقول اختياره.

Red before the change, on the four cases that read an id out of the output: the
reason carried the issuer and the two times and no id, and the decision file had
no `selected` entry at all. The fifth case - a layer with no record - is green
before and after by design: it asserts that no id is invented when there is
nothing selected, which is what keeps "names its selection" from turning into
"names something".

The last two cases are red against the first version of this change, and the red
is the defect itself: `records` did not exist, so the author record that the
reviewer filter dropped was named nowhere - not in the reason, not in `selected`,
not in the decision file. The change is additive, so the tree before it is the
mutation: nothing had to be removed by hand to make these red.
"""
import datetime
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import verdict_record as vr  # noqa: E402
import verdict_gate as vg  # noqa: E402

HEAD = "a" * 40
BASE = "b" * 40
EARLY = datetime.datetime(2026, 12, 28, 17, 41, 38, tzinfo=datetime.timezone.utc)
LATE = datetime.datetime(2026, 12, 28, 17, 44, 10, tzinfo=datetime.timezone.utc)

SUPERSEDED = 8158902086
LIVE = 8158969112


REVIEW = 9001          # the independent review comment the author records cite


def _body(role, verdict="approve", comment_id=LIVE):
    record = {"schema": "subflow.verdict/v1", "pr": 717, "layer": "code",
              "verdict": verdict, "issuer": "aasememam7800",
              "issued_at": "2026-12-28T17:44:00Z", "head_sha": HEAD,
              "base_sha": BASE, "scope": "the gate names the record it selected",
              "evidence": ["two author records on one head"],
              "not_tested": ["nothing else"]}
    if role:
        record["role"] = role
    if role != "reviewer":
        # Independence is a condition on the merge, so a fixture that is meant
        # to reach the reason has to carry one: the review it rests on is
        # comment 9001, which exists on the pull request in every case here.
        record["dual_coverage"] = {"same_person": False,
                                   "rests_on": "independent review comment %d" % REVIEW,
                                   "reviewer": "reviewer-a",
                                   "head_sha": HEAD}
    signature = ("Role: independent-reviewer-B, "
                 "Agent: agent-01M9Y2B9A8KW3XNGTSP1HYCFVC, written by his assistant\n"
                 if role == "reviewer" else
                 "- Aasem Emam, written by his assistant\n")
    return ("Record %s for head %s\n\n%s\n<!-- subflow-verdict v1\n%s\n-->\n"
            % (comment_id, HEAD, signature, json.dumps(record, indent=1)))


def _fixture(*specs):
    """(candidates, ctx) for (role, comment_id, when, verdict) specs."""
    candidates = []
    bodies = {REVIEW: {"body": _body("reviewer", "approve", REVIEW)}}
    for spec in specs:
        role, comment_id, when = spec[0], spec[1], spec[2]
        verdict = spec[3] if len(spec) > 3 else "approve"
        bodies[comment_id] = {"body": _body(role, verdict, comment_id)}
        candidates.append({"record": vr.validate(vr.parse_body(bodies[comment_id]["body"])[0]),
                           "comment_id": comment_id, "author": "aasememam7800",
                           "comment_at": when,
                           "url": "https://example.invalid/%d" % comment_id})
    ctx = {"pr": 717, "head_sha": HEAD, "base_tip": BASE,
           "issuers": {"aasememam7800"},
           "comments_by_id": bodies, "comment_ids": set(bodies),
           "lands": lambda head, tip: (True, "nothing moved"),
           "disjoint": None, "merge_parents": {}}
    return candidates, ctx


def test_the_live_author_record_is_named_and_refused_not_the_superseded_one():
    """الأحدث من ريكوردات الكاتب هو اللي بيتقال، وما بيحكمش.

    الطبقة بترفض، والسبب بيسمّي الأحدث (LIVE) مش اللي اتسبق (SUPERSEDED) - لو
    سمّى القديم كان اللي بيقرا هيدوّر على بلوك مش هو اللي وقف الطبقة.
    """
    candidates, ctx = _fixture((None, SUPERSEDED, EARLY), (None, LIVE, LATE))
    result = vr.evaluate(candidates, ctx)
    layer = result["layers"]["code"]
    assert layer["passed"] is False, layer
    assert layer["verdict"] == "no_reviewer_record", layer
    assert "comment %d" % LIVE in layer["reason"], layer["reason"]
    assert str(SUPERSEDED) not in layer["reason"], layer["reason"]
    assert layer["chosen"] is None, layer
    assert layer["records"] == {"author": LIVE, "reviewer": None}, layer["records"]


def test_the_reviewer_record_is_named_when_it_is_the_one_that_decides():
    candidates, ctx = _fixture(("reviewer", REVIEW, EARLY), (None, 9002, LATE))
    result = vr.evaluate(candidates, ctx)
    layer = result["layers"]["code"]
    assert layer["passed"] is True, layer["reason"]
    assert layer["chosen"]["comment_id"] == REVIEW, layer
    assert "comment %d" % REVIEW in layer["reason"], layer["reason"]
    assert layer["selected"]["role"] == "reviewer", layer["selected"]
    assert "9002" not in layer["reason"], layer["reason"]


def test_a_rejection_names_the_comment_that_refused():
    candidates, ctx = _fixture(("reviewer", 9101, LATE, "reject"))
    result = vr.evaluate(candidates, ctx)
    layer = result["layers"]["code"]
    assert layer["passed"] is False, layer
    assert "comment 9101" in layer["reason"], layer["reason"]
    assert layer["selected"]["comment_id"] == 9101, layer["selected"]


def test_a_layer_with_no_record_names_none_and_invents_no_id():
    candidates, ctx = _fixture()
    result = vr.evaluate(candidates, ctx)
    layer = result["layers"]["code"]
    assert layer["chosen"] is None, layer
    assert layer.get("selected") is None, layer
    assert "comment" not in layer["reason"], layer["reason"]


def test_the_decision_file_carries_the_selected_record():
    candidates, ctx = _fixture(("reviewer", LIVE, LATE))
    result = vr.evaluate(candidates, ctx)
    result.setdefault("problems", [])
    path = os.path.join(tempfile.mkdtemp(), "decision.json")
    decision = vg.write_decision(path, 717, HEAD, result)
    stored = json.load(open(path, encoding="utf-8"))
    entry = stored["layers"]["code"]
    assert entry["selected"]["comment_id"] == LIVE, entry
    assert "comment %d" % LIVE in entry["reason"], entry["reason"]
    assert decision["layers"]["code"]["selected"]["comment_id"] == LIVE


def test_a_record_the_reviewer_filter_dropped_is_still_named():
    """الكاتب اللي اتقرا واتشال بالفلتر لسه بيتقال بالـid.

    الفلتر بيسيب ريكورد المراجع لوحده، فريكورد الكاتب ما بيبقاش الفايز - وكان
    برضه ما بيظهرش في أي مخرج، ولا في اللوج ولا في ملف القرار. الاتنين بيتقالوا:
    `selected` للفايز، و`records` للاتنين بالدور.
    """
    candidates, ctx = _fixture(("reviewer", REVIEW, EARLY), (None, 9002, LATE))
    result = vr.evaluate(candidates, ctx)
    layer = result["layers"]["code"]
    assert layer["selected"]["comment_id"] == REVIEW, layer["selected"]
    assert layer["records"] == {"author": 9002, "reviewer": REVIEW}, layer["records"]

    path = os.path.join(tempfile.mkdtemp(), "decision.json")
    decision = vg.write_decision(path, 717, HEAD, result)
    stored = json.load(open(path, encoding="utf-8"))
    assert stored["layers"]["code"]["records"] == {"author": 9002, "reviewer": REVIEW}
    assert decision["layers"]["code"]["records"]["author"] == 9002


def test_a_role_with_no_valid_record_is_null_not_missing():
    """«مفيش ريكورد بالدور ده» مكتوبة، مش سايبينها ناقصة.

    لو المفتاح اتشال، اللي بيقرا المخرج ما يقدرش يفرّق بين دور ما اتبصّش عليه
    ودور مفيش له ريكورد. الاتنين هنا مكتوبين، والتاني `null`.
    """
    candidates, ctx = _fixture((None, LIVE, LATE))
    result = vr.evaluate(candidates, ctx)
    layer = result["layers"]["code"]
    assert layer["records"] == {"author": LIVE, "reviewer": None}, layer["records"]
    assert "reviewer" in layer["records"], layer["records"]

    empty_candidates, empty_ctx = _fixture()
    empty = vr.evaluate(empty_candidates, empty_ctx)["layers"]["code"]
    assert empty["records"] == {"author": None, "reviewer": None}, empty["records"]
