#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The verdict record: one strict, machine-readable shape for a review verdict.

Today a verdict is prose in a pull-request comment. Nothing reads it, so a
missing verdict blocks nothing and a verdict that names the wrong pull request
or a head that has since moved reads exactly like a good one. This module is
the strict shape the comment must carry, and the checks that decide whether a
record actually governs the pull request it was posted on.

The block a reviewer writes in the comment body:

    <!-- subflow-verdict v1
    {
      "schema": "subflow.verdict/v1",
      "pr": 173,
      "layer": "code",
      "verdict": "approve",
      "issuer": "aasememam7800",
      "issued_at": "2026-12-19T21:21:36Z",
      "head_sha": "34c5d8807f5f05012d29bb523316c5e1b99f9f01",
      "base_sha": "7dd8fe87258b8b79c9e80b0875e59d739bb7fac6",
      "tested_merge_sha": "4f8f87a91b60e1d5394dcc12990f9789f89b9a33",
      "scope": "engine.py, filestate.py, subflow_qt/{preflight,queue,state,strings,window}.py",
      "evidence": ["7/7 checks on the head", "merge ref tree equals the head tree"],
      "not_tested": ["windowed Windows layer", "real-device capture"],
      "dual_coverage": {"same_person": true, "rests_on": "independent review comment 7874499946"},
      "since_release": "v4.1.0"
    }
    -->

Everything in this file is pure: no network, no clock, no filesystem. The
caller supplies the pull request's current head, the base tip, the merge
commit's parents and the comment's own author and timestamp, and gets back a
decision per layer plus the reason for every record that was thrown away. That
split is deliberate: the gate's rules are the part that has to be provable, and
a rule that needs a network to test is a rule nobody tests.
"""

import json
import os
import re
import sys

# The product name is one constant (brand.PRODUCT_NAME) and no module writes it
# as text. This file sits in tools/, so the repository root has to be on the path
# for the constant to be importable when the gate runs the script directly.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import brand  # noqa: E402

SCHEMA = "subflow.verdict/v1"

# The two layers that review a change here. They are separate on purpose: a
# code verdict answers "is this right", a readiness verdict answers "is this
# ready to land", and one has been arriving without the other.
LAYERS = ("code", "readiness")
# الطبقات اللي الحكم بيتقرر عليها. الاتنين لسه مقروءين ولسه بيتنشروا، لكن
# الـreadiness مرآة لحكم الكود: بتتنشر منه، وما بتحكمش.
DECIDING_LAYERS = ("code",)

# Three outcomes at decision time, and the third is a state of its own rather
# than a spelling of one of the other two: no eligible reviewer record exists on
# this head. It is named for the fact, never for the absence - `skipped` and
# `pending` both invite a consumer to read absence as fine.
VERDICTS = ("approve", "reject")

# والثالثة مش في `VERDICTS` عن قصد. `VERDICTS` هي المجموعة اللي بلوك منشور
# بيتفحص عليها، و`no_reviewer_record` حالة قرار مش ادّعاء: لو دخلت المجموعة،
# أي حد يقدر ينشر بلوك بيقولها، والـgate كان هيحكم عليه بنفس جملة الرفض -
# يعني طريقة جديدة للكذب على البوابة. الحالة بتتعرض في نتيجة الطبقة بس.
NO_REVIEWER_RECORD = "no_reviewer_record"

BEGIN = "<!-- subflow-verdict"
END = "-->"

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")

# A record may not claim a time further in the future than this past the
# comment that carries it. GitHub stamps the comment; the record's own
# `issued_at` is only worth keeping if it agrees with the platform's clock.
FUTURE_SKEW_SECONDS = 300

# وفي الاتجاه التاني التسامح ثانية واحدة، والفرق مقصود: وقت الكومنت بيحطه
# GitHub بعد ما الريكورد كتب وقته، فمحتاج خمس دقايق؛ هنا الاتنين من نفس
# الساعة - وقت الكوميت ووقت الريكورد - فالثانية الواحدة كفاية لريكورد اتكتب
# في نفس ثانية الكوميت، ومش كفاية لريكورد يقول إنه اتكتب قبل ما الكود موجود.
PAST_SKEW_SECONDS = 1
# والريكورد اللي وقته مكتوب بالدقيقة (ثواني = 0) مش ممكن يتقارن بالثانية:
# كوميت الساعة 20:00:30 وريكورد مكتوب 20:00:00 مش ريكورد اتكتب قبل الكود،
# هو ريكورد وقته أقل دقة. التسامح بيتوسّع لدقيقة في الحالة دي بس، ومكتوب
# هنا عشان اللي بيقرا يعرف إنه مقصود ومش تسريب.
MINUTE_GRANULARITY_SECONDS = 60

REQUIRED = ("schema", "pr", "layer", "verdict", "issuer", "issued_at",
            "head_sha", "base_sha", "scope", "evidence", "not_tested")

OPTIONAL = ("tested_merge_sha", "dual_coverage", "attestation", "notes",
            "code_comment_id", "role", "withdraws", "since_release")

# Who wrote the record, in the record's own words. A record is used for one
# role and only that role: an author-side record is the change's own account of
# itself and is never evidence of independence, whatever its prose looks like;
# a reviewer record is the review. The distinction exists because the gate has
# one posting account and cannot tell the two apart by who published them - the
# #687 breach, where two of our own records in the reviewer's form satisfied a
# hold that asked for the external reviewer.
ROLES = ("author", "reviewer")


class VerdictError(ValueError):
    """A record that cannot be read as the shape it claims to be."""


def _is_sha(value):
    return isinstance(value, str) and bool(_HEX40.match(value))


def _nonempty_str(value):
    return isinstance(value, str) and value.strip() != ""


def _parse_time(value, field):
    """ISO-8601 with an explicit offset, returned as an aware datetime.

    A time without an offset is refused rather than assumed to be UTC: the
    record is evidence, and "when" that depends on a guess is not evidence.
    """
    import datetime
    if not _nonempty_str(value):
        raise VerdictError("%s must be an ISO-8601 timestamp" % field)
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.datetime.fromisoformat(text)
    except ValueError:
        raise VerdictError("%s is not an ISO-8601 timestamp: %r" % (field, value))
    if stamp.tzinfo is None:
        raise VerdictError("%s has no UTC offset, so the time it names is "
                           "not a fact: %r" % (field, value))
    return stamp


def parse_body(body):
    """Every verdict block in one comment body, in the order they appear.

    A block that opens and never closes is an error, not a silent skip: a
    verdict that is invisible to the gate is the failure this exists to stop.
    """
    if not isinstance(body, str):
        raise VerdictError("comment body is not text")
    found = []
    index = 0
    while True:
        start = body.find(BEGIN, index)
        if start < 0:
            break
        stop = body.find(END, start)
        if stop < 0:
            raise VerdictError("a verdict block opens and never closes")
        inner = body[start + len(BEGIN):stop].strip()
        if inner.startswith("v1"):
            inner = inner[2:].strip()
        try:
            record = json.loads(inner)
        except ValueError as error:
            raise VerdictError("the verdict block is not JSON: %s" % error)
        found.append(record)
        index = stop + len(END)
    return found


# Who may sign a record, and how. A record is written by an agent on the
# issuer's behalf, and the comment says so in its last line. The gate cannot read
# intent from a shared account, so it reads the one thing the comment does say:
# the signature, and it has to name the issuer the machine block names. A
# comment signed by someone else is a record about that person, not by the
# issuer, and it is refused with both names rather than quietly accepted.
SIGNATURE_PHRASE = "written by his assistant"
# The second entry is an independent reviewer: a bot account created on 27 December 2026, not
# a person, trialled before any rule depends on it. It is on the list so its records can bind;
# nothing requires a second issuer yet, and the independence predicate is unchanged.
ISSUER_NAMES = {"aasememam7800": ("Aasem Emam",),
                "subflow-review-bot": (brand.PRODUCT_NAME + " Review Bot",)}


def prose_of(body):
    """The comment with every verdict block taken out.

    The prose is what the record attests in words. It is not decoration: a block
    on its own is a shape without a claim, and the gate has to be able to tell
    the two apart.
    """
    parts = []
    index = 0
    while True:
        start = body.find(BEGIN, index)
        if start < 0:
            parts.append(body[index:])
            break
        parts.append(body[index:start])
        stop = body.find(END, start)
        if stop < 0:
            break
        index = stop + len(END)
    return "".join(parts)


def check_prose(body, record):
    """None when the comment says what it attests and who says so, else why not."""
    prose = prose_of(body)
    lines = [line.strip() for line in prose.splitlines() if line.strip()]
    if not lines:
        return ("the comment is only a verdict block: a record has to say in "
                "words what it attests, and a block alone says nothing")
    issuer = (record.get("issuer") or "").strip()
    names = ISSUER_NAMES.get(issuer)
    if not names:
        return ("no signature name is recorded for issuer %r, so the signature "
                "line cannot be checked against it" % issuer)
    last = lines[-1].lstrip("-\u2013\u2014*_ ").strip()
    # The reviewer's own signature carries a role and an agent identity and not
    # the owner's name: prose cannot carry identity, and a signature that must
    # spell the owner's name makes every reviewer's line look like the owner's.
    role_and_agent = (re.search(r"role:\s*\S", last, re.I)
                      and re.search(r"agent:\s*\S", last, re.I))
    if role_and_agent:
        if any(name.lower() in last.lower() for name in names):
            return ("the signature line names the issuer as well as a role and an "
                    "agent: a reviewer signs with the role and the agent, not with "
                    "the owner's name")
        # The same standard as the owner-name form: a signature says the record
        # was written by an assistant, whichever form it takes. Two forms held
        # to different standards is a door, not a format.
        if SIGNATURE_PHRASE not in last.lower():
            return ("the signature line %r does not say the record was %s"
                    % (last[:80], SIGNATURE_PHRASE))
        return None
    if not any(name.lower() in last.lower() for name in names):
        return ("the signature line names %r, which is not the issuer %r "
                "(expected one of: %s)" % (last[:80], issuer, ", ".join(names)))
    if SIGNATURE_PHRASE not in last.lower():
        return ("the signature line %r does not say the record was %s"
                % (last[:80], SIGNATURE_PHRASE))
    return None


def validate(record):
    """The record as a normalised dict, or VerdictError naming what is wrong.

    Strict on purpose. An unknown key is refused instead of ignored, because a
    typo in a field name (`head` for `head_sha`) would otherwise drop the one
    binding that matters and leave a record that looks complete.
    """
    if not isinstance(record, dict):
        raise VerdictError("a verdict record must be a JSON object")
    for key in REQUIRED:
        if key not in record:
            raise VerdictError("missing required field %r" % key)
    unknown = sorted(set(record) - set(REQUIRED) - set(OPTIONAL))
    if unknown:
        raise VerdictError("unknown field(s): %s" % ", ".join(unknown))

    if record["schema"] != SCHEMA:
        raise VerdictError("schema must be %r, got %r"
                           % (SCHEMA, record["schema"]))

    pr = record["pr"]
    if not isinstance(pr, int) or isinstance(pr, bool) or pr <= 0:
        raise VerdictError("pr must be a positive integer, got %r" % (pr,))

    if record["layer"] not in LAYERS:
        raise VerdictError("layer must be one of %s, got %r"
                           % (", ".join(LAYERS), record["layer"]))
    if record["verdict"] not in VERDICTS:
        raise VerdictError("verdict must be one of %s, got %r"
                           % (", ".join(VERDICTS), record["verdict"]))

    issuer = record["issuer"]
    if not _nonempty_str(issuer) or not _LOGIN.match(issuer.strip()):
        raise VerdictError("issuer must be a GitHub login, got %r" % (issuer,))

    issued = _parse_time(record["issued_at"], "issued_at")

    if not _is_sha(record["head_sha"]):
        raise VerdictError("head_sha must be a full 40-character commit sha, "
                           "got %r" % (record["head_sha"],))
    for field in ("base_sha", "tested_merge_sha"):
        if field in record and record[field] is not None:
            if not _is_sha(record[field]):
                raise VerdictError("%s must be a full 40-character commit sha, "
                                   "got %r" % (field, record[field]))

    if not _nonempty_str(record["scope"]):
        raise VerdictError("scope must name what the verdict covers")
    evidence = record["evidence"]
    if not isinstance(evidence, list) or not evidence:
        raise VerdictError("evidence must be a non-empty list of what was "
                           "seen firsthand")
    for item in evidence:
        if not _nonempty_str(item):
            raise VerdictError("every evidence entry must be a non-empty string")
    not_tested = record["not_tested"]
    if not isinstance(not_tested, list):
        raise VerdictError("not_tested must be a list, empty only if the "
                           "verdict claims nothing was left untested")
    for item in not_tested:
        if not _nonempty_str(item):
            raise VerdictError("every not_tested entry must be a non-empty string")

    role = record.get("role")
    if role is not None and role not in ROLES:
        raise VerdictError("role must be one of %s, got %r"
                           % (", ".join(ROLES), role))

    dual = record.get("dual_coverage")
    if dual is not None:
        if not isinstance(dual, dict):
            raise VerdictError("dual_coverage must be an object")
        unknown_dual = sorted(set(dual) - {"same_person", "rests_on", "reviewer",
                                           "head_sha", "agent"})
        if unknown_dual:
            raise VerdictError("dual_coverage has unknown field(s): %s"
                               % ", ".join(unknown_dual))
        if not isinstance(dual.get("same_person"), bool):
            raise VerdictError("dual_coverage.same_person must be true or false")
        if dual["same_person"] and not _nonempty_str(dual.get("rests_on")):
            raise VerdictError("dual_coverage.rests_on must cite the extra "
                               "review a same-person claim rests on")
        for field in ("reviewer", "head_sha", "agent"):
            if field in dual and not _nonempty_str(dual.get(field)):
                raise VerdictError("dual_coverage.%s must be a non-empty string"
                                   % field)

    attestation = record.get("attestation")
    if attestation is not None:
        if not isinstance(attestation, dict):
            raise VerdictError("attestation must be an object")
        unknown_att = sorted(set(attestation) - {"channel", "ref", "at"})
        if unknown_att:
            raise VerdictError("attestation has unknown field(s): %s"
                               % ", ".join(unknown_att))
        if not _nonempty_str(attestation.get("ref")):
            raise VerdictError("attestation.ref must name the trusted-channel "
                               "message the verdict came from")
        _parse_time(attestation.get("at"), "attestation.at")

    # A readiness verdict answers "is this ready to land", and until
    # 2026-12-26 it answered that without naming the code record it was
    # resting on. #532 merged on a readiness record that rested on "every
    # check passed", and the check it rested on was green over a rejection, so
    # nothing in the chain ever read a decision. The reference is required
    # from a readiness record now, and the gate fails readiness when the code
    # record it names is absent, is for another head, or is a reject.
    # سحب الرفض فعل معلن، مش جملة: حقل بيسمّي تعليق. اللي بيسمّي حاجة مش
    # تعليق على الـhead ده ما بيسحبش حاجة، والقيمة نفسها لازم تكون رقم تعليق.
    withdraws = record.get("withdraws")
    if withdraws is not None:
        if (not isinstance(withdraws, int) or isinstance(withdraws, bool)
                or withdraws <= 0):
            raise VerdictError("withdraws must be the comment id it withdraws, "
                               "a positive integer, not %r" % (withdraws,))
    code_comment_id = record.get("code_comment_id")
    if record["layer"] == "readiness":
        if code_comment_id is None:
            raise VerdictError("a readiness record must name the code record it "
                               "rests on in code_comment_id")
        if (not isinstance(code_comment_id, int)
                or isinstance(code_comment_id, bool) or code_comment_id <= 0):
            raise VerdictError("code_comment_id must be the positive integer id "
                               "of the code comment it rests on, got %r"
                               % (code_comment_id,))
    elif code_comment_id is not None:
        raise VerdictError("code_comment_id belongs to a readiness record, not "
                           "to a code record")

    normalised = dict(record)
    normalised["issuer"] = issuer.strip()
    normalised["issued_at"] = record["issued_at"].strip()
    normalised["_issued"] = issued
    return normalised


def _reject(reason):
    return {"ok": False, "reason": reason}


def bind(record, ctx):
    """Does this record govern the pull request being merged, right now?

    ctx keys:
      pr            the pull request the comment was posted on
      head_sha      the pull request's current head
      base_tip      the tip of the base branch right now, or None when it
                    could not be read; a record names the base it was issued
                    on, and an older base is accepted only when the head still
                    lands on the tip as the same tree
      lands         callable(head_sha, base_tip) -> (bool, reason): does the
                    head contain the tip and merge into its own tree
      merge_parents map tested_merge_sha -> list of parent shas (or absent)
      author        the login that posted the comment
      comment_at    aware datetime of the comment
      issuers       set of logins allowed to issue verdicts

    Every one of these is a way a verdict can be right in spirit and wrong in
    fact. The specific failure this was built for: a verdict for one pull
    request cited on another, and a verdict naming a head that had moved.
    """
    if record["pr"] != ctx["pr"]:
        return _reject("names PR #%s but was posted on PR #%s"
                       % (record["pr"], ctx["pr"]))
    if record["head_sha"] != ctx["head_sha"]:
        return _reject("names head %s, but the pull request head is %s"
                       % (record["head_sha"][:7], ctx["head_sha"][:7]))
    if record["issuer"].lower() != str(ctx["author"]).lower():
        return _reject("claims issuer %r but was posted by %r"
                       % (record["issuer"], ctx["author"]))
    if record["issuer"].lower() not in {i.lower() for i in ctx["issuers"]}:
        return _reject("issuer %r is not on the verdict issuer list"
                       % (record["issuer"],))
    issued = record["_issued"]
    # بلا وقت نشر من السيرفر مفيش «مستقبل» نقيسه: الريكورد بيتحط الأول في
    # الترتيب (نفس الأرضية في `_moment` وفي ترتيب الطبقتين)، ومش بيترفض عشان
    # فجوة في الـAPI.
    if ctx.get("comment_at") is not None and \
            (issued - ctx["comment_at"]).total_seconds() > FUTURE_SKEW_SECONDS:
        return _reject("issued_at %s is later than the comment that carries it"
                       % record["issued_at"])
    # الاتجاه التاني، وهو اللي كان مفتوح: ريكورد ميقدرش يقول إنه اتكتب قبل
    # الكوميت اللي بيحكم عليه. الوقتين بيتطبعوا في الرفض، لأن رفض بيسمّي
    # واحد منهم بس مش ممكن اللي بيقراه يتأكد منه.
    committed = ctx.get("head_committed_at")
    if committed is not None:
        slack = PAST_SKEW_SECONDS
        if issued.second == 0 and issued.microsecond == 0:
            slack = MINUTE_GRANULARITY_SECONDS
        if (issued - committed).total_seconds() < -slack:
            return _reject(
                "issued_at %s is before the head commit %s was made at %s: a "
                "record cannot judge code that did not exist when it was written"
                % (record["issued_at"], record["head_sha"][:7],
                   committed.strftime("%Y-%m-%dT%H:%M:%SZ")))
    # A verdict names one composition: this head on this base. The base moves
    # under it as the queue merges, so the question is not whether the base
    # still has the same sha but whether the composition still lands the way it
    # was read. The rule, set by the reviewer: the verdict holds when the head
    # contains the current tip and the merge tree equals the head tree, and any
    # content change voids it. Ancestry alone is not enough - a head can
    # contain the tip and still have been changed after the review - so the
    # equality is measured by `lands` rather than inferred from the graph.
    base_sha = record["base_sha"]
    base_tip = ctx.get("base_tip")
    if not base_tip:
        return _reject("the base tip could not be read, so the composition "
                       "this verdict names cannot be confirmed")
    if base_sha != base_tip:
        lands = ctx.get("lands")
        unchanged, why = (False, "no merge tree was supplied to show it still "
                                 "lands as read") if lands is None else lands(
            record["head_sha"], base_tip)
        if not unchanged:
            # The composition has moved on: the head no longer merges onto the
            # tip as the reviewer read it. A verdict is still about the files
            # this pull request changes, so it holds when nothing that moved
            # between the base it names and the tip is a file this pull request
            # touches. That is a weaker claim than "behaviourally independent",
            # and the difference is deliberate: disjoint files do not prove the
            # two changes cannot interact - a base change can add a test this
            # code now fails, or change a helper's meaning without touching the
            # file - so the shards on the merged head are what catches that, not
            # this record. What it does remove is the toll: every merge moved
            # main and staled every approved head, including heads whose files
            # nobody had touched.
            disjoint = ctx.get("disjoint")
            if disjoint is None:
                separate, why_disjoint = False, "no file list was supplied"
            else:
                try:
                    separate, why_disjoint = disjoint(base_sha, base_tip)
                except Exception as error:  # a question that cannot be asked is a refusal
                    separate, why_disjoint = False, ("the file lists could not "
                                                     "be read: %s" % error)
            if not separate:
                return _reject("names base %s, but the base tip is %s and the "
                               "merge does not land as read: %s; and the files "
                               "that moved are not disjoint from this pull "
                               "request's: %s"
                               % (base_sha[:7], base_tip[:7],
                                  why or "no reason given",
                                  why_disjoint or "no reason given"))
    tested = record.get("tested_merge_sha")
    if tested:
        # Not `ctx.get(...) or {}`: a lazy mapping is empty until its first
        # question, and `or` would replace it with a plain empty dict, so every
        # tested merge would read as "not a commit in this repository".
        parents_map = ctx.get("merge_parents")
        if parents_map is None:
            parents_map = {}
        parents = parents_map.get(tested)
        if parents is None:
            return _reject("names tested merge %s, which is not a commit in "
                           "this repository" % tested[:7])
        if record["head_sha"] not in parents:
            return _reject("names tested merge %s, which does not have the "
                           "head %s as a parent"
                           % (tested[:7], record["head_sha"][:7]))
        # A commit with the head as one parent is not necessarily the merge
        # that lands. A verdict names one composition - this base, then this
        # head, in that order, because that is the merge GitHub makes when it
        # merges the pull request - and a merge that arranges the same two
        # commits the other way round tests a tree nobody will ever ship. So
        # the tested merge has to be exactly base-then-head, and a commit that
        # is not a two-parent merge at all is refused for its own reason.
        if len(parents) != 2:
            return _reject("names tested merge %s, which has %d parent%s and is "
                           "not a merge of the base and the head"
                           % (tested[:7], len(parents),
                              "" if len(parents) == 1 else "s"))
        if parents != [record["base_sha"], record["head_sha"]]:
            if parents == [record["head_sha"], record["base_sha"]]:
                return _reject("names tested merge %s, whose parents are the "
                               "head then the base; the merge that lands is "
                               "base %s then head %s"
                               % (tested[:7], record["base_sha"][:7],
                                  record["head_sha"][:7]))
            return _reject("names tested merge %s, whose first parent is %s, "
                           "not the base %s it names"
                           % (tested[:7], parents[0][:7],
                              record["base_sha"][:7]))
    return {"ok": True, "reason": ""}


_FLOOR = None


def _floor():
    """The oldest moment, for a record the server gave no publication time.

    One floor for both orderings: a record with no publication time is the
    oldest, so it can never pass readiness ahead of its code record and can
    never be chosen as newest. An absent time is not a reason to refuse a
    record - it is a reason to place it first.
    """
    global _FLOOR
    if _FLOOR is None:
        import datetime
        _FLOOR = datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)
    return _FLOOR


def _moment(item):
    """When a record reached us, for ordering two records about one head.

    The server's publication time decides, never a value the record asserts
    about itself. A record that can choose its own timestamp can choose to be
    newest, which defeats the rule the ordering exists to protect: on #663 a
    record written two minutes ahead of its own publication outranked an
    independent record published after it, and the gate picked the author's.
    """
    record = item.get("record") or item
    floor = _floor()
    return (item.get("comment_at") or floor,
            item.get("comment_id") or 0,
            record.get("_issued") or floor)


def timing_signal(declared, published, merged_at):
    """A record whose two times straddle the merge, named with both of them.

    `issued_at` is what the record says about itself; the publication time is
    what the server says. One direction is measured on a real record: on #673,
    8135643557 says it was issued at 01:33:15Z and reached the pull request at
    01:33:20Z while the merge happened at 01:33:19Z - written before the merge
    and published after it, so it counted. The other real record, 8135445213,
    is published at 01:23:28Z with 01:23:40Z written inside it and both times
    sit before that merge at 01:33:19Z: it shows a declared time later than its
    own publication, not a straddle. The reverse straddle is a shape the case
    supplies by hand, and the case says so.
    """
    if not (declared and published and merged_at):
        return None
    before = lambda moment: moment < merged_at
    if before(declared) == before(published):
        return None
    return ("declared time %s and publication time %s fall on opposite sides of "
            "the merge at %s: the record says it was written %s the merge and it "
            "reached us %s it, so neither time can be read as the order on its "
            "own - read both before trusting this record"
            % (declared.strftime("%Y-%m-%dT%H:%M:%SZ"),
               published.strftime("%Y-%m-%dT%H:%M:%SZ"),
               merged_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
               "before" if before(declared) else "after",
               "before" if before(published) else "after"))


def _with_uncounted(text, entry):
    """A reason that keeps the records the layer could not use."""
    notes = entry.get("uncounted")
    return "%s; %s" % (text, notes) if notes else text


def _by_issuer(items, chosen):
    """(ours, strangers): only our own uncounted blocks may fail our layer.

    Measured on 28 December: a reviewer's block whose signature line the strict
    reader refuses failed the layer it named, so our own valid approve could
    not carry the pull request. Anyone with comment permission could stop any
    merge by posting a badly-formed block - a denial of service on the merge
    path, which is worse than the shape gap the strict reader was closing.

    A stranger's uncounted block is named and ignored; one of ours still fails
    the layer, because a malformed record of our own is a defect on our side
    and the layer has to fail closed on it. A block that names no author at all
    is treated as ours: an unknown identity is not a friendly one.
    """
    if chosen is None:
        return list(items), []
    identity = set()
    if chosen.get("author"):
        identity.add(str(chosen["author"]).strip().lower())
    record = chosen.get("record") or {}
    if record.get("issuer"):
        identity.add(str(record["issuer"]).strip().lower())
    ours, strangers = [], []
    head = str((chosen.get("record") or {}).get("head_sha") or "").strip().lower()
    for item in items:
        author = str(item.get("author") or "").strip().lower()
        named = str(item.get("head_sha") or "").strip().lower()
        # A verdict is about one head. An uncounted block fails this layer only
        # when it is about this head and it is ours; a block about a head that
        # no longer exists is named in the log and decides nothing, and one that
        # names no head cannot be bound to any head at all.
        if named and head and named != head:
            strangers.append(item)
        elif not author or author in identity:
            ours.append(item)
        else:
            strangers.append(item)
    return ours, strangers


def _standing_reject(valid, chosen):
    """الرفض اللي ما اتسحبش، أو None لو مفيش.

    الرفض بيقف على الـhead لحد ما ريكورد يجي بعده ويقول `withdraws: <id>`.
    الموافقة اللي ما بتسمّيش الرفض ما بتسحبوش: السكوت مش سحب.
    """
    for candidate in valid:
        if candidate is chosen:
            continue
        record = candidate.get("record") or {}
        if record.get("verdict") != "reject":
            continue
        if _moment(candidate) > _moment(chosen):
            continue
        cleared = False
        for later in valid:
            if later is candidate:
                continue
            if _moment(later) <= _moment(candidate):
                continue
            if (later.get("record") or {}).get("withdraws") == candidate.get("comment_id"):
                cleared = True
                break
        if not cleared:
            return candidate
    return None


def _note_uncounted(entry, layer, refused, chosen, ctx):
    """A record the gate could not use never helps the layer it names.

    Decided by the reviewer on 2026-12-26, after #532 merged with a rejection
    on its head and a green `verdict/code` check: a layer never falls back to
    an older record on the same head. An unreadable block fails the layer it
    names, and a refused record that names the head under judgement never
    helps.

    The rule is about the newest record, not about any record: a refusal older
    than the record that binds has been superseded and does not touch the
    layer. That matters in both directions and the ordinary case is the
    approve one - a pull request is approved, the base moves so the
    composition no longer lands, the reviewer re-approves on the new tip. The
    older refused approve must not hold the layer down, exactly as an older
    refused reject must not.
    """
    notes = []
    # Every unreadable block is charged to the layer it names, and to both
    # layers when it names none. Nothing inside an unreadable block is read
    # for a reason to charge it somewhere else.
    unreadable = [item for item in (ctx.get("unreadable") or [])
                  if not item.get("layers") or layer in item.get("layers")]
    if unreadable:
        ours, strangers = _by_issuer(unreadable, chosen)
        if ours:
            first = ours[0]
            entry["passed"] = False
            entry.setdefault("refused_by", "unreadable_record")
            notes.append("%d verdict block(s) on this pull request were not "
                         "counted, first: comment %s: %s"
                         % (len(ours), first.get("comment_id"),
                            first.get("message")))
        if strangers:
            # Named, not dropped: a block that was written and not counted is
            # part of the record of the run, even when it cannot decide it.
            first = strangers[0]
            notes.append("%d verdict block(s) were not counted and do not fail "
                         "this layer, first: comment %s by %s, about %s: %s"
                         % (len(strangers), first.get("comment_id"),
                            first.get("author") or "an unnamed account",
                            (first.get("head_sha") or "no head")[:8],
                            first.get("message")))
    here = [item for item in refused
            if item.get("head_sha") == ctx.get("head_sha")]
    # رفض من حساب تاني هو نفس الحجب اللي `_by_issuer` بيحمي منه البلوك اللي
    # ما اتقراش: أي حد يقدر يكتب كومنت يقدر يحط ريكورد سليم الشكل، والـ`bind`
    # بيرفضه بالاسم (بيقول `issuer: aasememam7800` وهو مكتوب من حساب تاني)،
    # ولو الرفض ده وقف الطبقة يبقى أي حساب يقدر يوقف كل دمج. نفس الدالة
    # بتفصل، مش نسخة تانية منها - عشان القاعدتين ما يختلفوش بعدين.
    here, strangers_here = _by_issuer(here, chosen)
    if strangers_here:
        first = strangers_here[0]
        notes.append("%d refused record(s) naming this head are not ours and do "
                     "not fail this layer, first: comment %s by %s, a %s "
                     "refused for: %s"
                     % (len(strangers_here), first.get("comment_id"),
                        first.get("author") or "an unnamed account",
                        first.get("verdict"), first.get("reason")))
    if here:
        newest = max(here, key=_moment)
        why = "comment %s: %s" % (newest.get("comment_id"),
                                  newest.get("reason"))
        # What a person reads on a green check comes from here, so the verdict
        # is named as a noun: "an approval", not "a approve".
        named = {"approve": "an approval", "reject": "a rejection"}[
            newest["verdict"]]
        same_second = (chosen is not None
                       and newest.get("comment_at")
                       and chosen.get("comment_at") == newest.get("comment_at"))
        if chosen is not None and (_moment(chosen) > _moment(newest)
                                   or (same_second
                                       and chosen["record"]["verdict"]
                                       == newest["verdict"])):
            # A readable record issued after this refusal supersedes it. The
            # refusal is still named, because it was written and not counted.
            if _moment(chosen) > _moment(newest):
                notes.append("%s naming this head could not be counted (%s) and "
                             "a later readable record supersedes it"
                             % (named, why))
            else:
                # Same publication second, same verdict: one answer, written
                # twice. The id only broke the tie.
                notes.append("%s naming this head could not be counted (%s) and "
                             "a readable record published in the same second "
                             "says the same thing" % (named, why))
        elif newest["verdict"] == "approve":
            entry["passed"] = False
            entry.setdefault("refused_by", "uncounted_approve")
            notes.append("the newest record naming this head is %s that could "
                         "not be counted (%s), so it cannot pass the layer"
                         % (named, why))
        else:
            entry["passed"] = False
            entry.setdefault("refused_by", "uncounted_reject")
            notes.append("the newest record naming this head is %s that could "
                         "not be counted (%s); a rejection blocks the layer "
                         "until a later readable record supersedes it"
                         % (named, why))
    if notes:
        entry["uncounted"] = "; ".join(notes)
        for text in notes:
            if entry.get("reason"):
                entry["reason"] = "%s; %s" % (entry["reason"], text)
            else:
                entry["reason"] = text


def reviewer_signature(body):
    """The reviewer's signature in this comment's prose, or why there is not one.

    A reviewer signs in the structured form - `role: independent-reviewer-B,
    agent: agent-...` - and says an assistant wrote the record. Prose that
    describes a role, and the owner's name alone, are not signatures: the
    change's own records carry both, so accepting them would let the author's
    own account of itself pass as an independent review.

    The signature is looked for in the whole prose rather than on the last line,
    because a genuine record closes with its verdict block and its signature
    sits above it. A line inside a quotation is not a signature: a quoted line
    is somebody else's words.
    """
    try:
        prose = prose_of(body)
    except Exception:
        prose = body or ""
    # Raw lines, so indentation survives: four spaces or a tab is a code block
    # in Markdown, and a signature inside one is somebody else's words.
    lines = [line.rstrip() for line in prose.splitlines() if line.strip()]
    if not lines:
        return "carries no text at all"
    fenced = False
    usable = []
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if stripped.startswith((">", "|")) or line.startswith(("    ", "\t")):
            continue
        usable.append(stripped)
    # The signature block, not one line: a reviewer signs with a role, an
    # identity and the phrase saying an assistant wrote it, and a person wraps
    # those over two or three lines. Measured on real records, requiring all
    # three on one line refused 109 of 113 published records - including every
    # genuine review - which blocks merges exactly as well as accepting fakes.
    # Inline code spans are somebody's words quoted, not a signature: strip
    # them before the block is built, so `role: ..., agent: ...` inside
    # backticks cannot count.
    block = " ".join(re.sub(r"`[^`\n]*`", " ", line) for line in usable[-6:]).lower()
    # The strict form only: a role and an agent identity, both named, plus the
    # phrase saying an assistant wrote it. This knowingly refuses every record
    # written before the rule existed - the prose form and "under the role
    # name ..." - because accepting prose means accepting the author's own
    # account of itself, which is the door this rule closes.
    if (re.search(r"role:\s*\S", block)
            and re.search(r"agent:\s*\S", block)
            and SIGNATURE_PHRASE in block):
        return None
    return ("carries no reviewer signature: a review signs with role: ... and "
            "agent: ..., and says an assistant wrote it. Prose that describes a "
            "role is not a signature, and the owner's name alone is not one")


def citation_problem(body, head):
    """Why this comment cannot be the independent review of this head, or None.

    What this reads is the prose: a reviewer's signature in the structured form
    and a verdict block naming this head. Who posted the comment is a different
    fact, and it is not a refusal here: the account is compared and named by
    `citation_signals`, because every record and every review in this
    repository is posted from one account by his choice, and refusing on the
    account would refuse the merges that hold today. A comparison that cannot
    tell a real review from a pasted one must not be written as a gate.
    """
    problem = reviewer_signature(body)
    if problem:
        return problem
    try:
        blocks = parse_body(body)
    except Exception as error:
        return "has a verdict block that cannot be read: %s" % error
    for record in blocks:
        if (record.get("head_sha") == head
                and record.get("verdict") in ("approve", "reject")):
            return None
    return ("carries no verdict on this head: a comment that reviewed nothing "
            "cannot be the independent review")


def citation_signals(chosen, ctx):
    """What the source says about who posted the review this record rests on.

    The gate has the posting account of every comment on the pull request -
    `comments_by_id` carries it beside the body - and it did not use it. The
    docstring of `independence_problem` said the gate had no source for who
    posted the cited comment, which was true when it was written and stopped
    being true when the author started being carried. This is the comparison
    that can be made without refusing a merge that holds today: every record
    and every review here is posted from one account by his choice, so the fact
    is worth saying and is not worth refusing on.

    A signal, not a refusal, and it names both accounts it compared: a sentence
    that names one of them proves nothing about the other.

    `chosen` arrives in two shapes: `evaluate` passes the record the layer
    chose, which carries `dual_coverage` itself, and a caller measuring this
    function alone passes `{"comment_id": ..., "record": record}`. Both are
    read here, because reading only the wrapper made the only real call site
    fall back to the record's own comment and name it as the review the record
    rests on.
    """
    record = chosen.get("record") or chosen
    dual = record.get("dual_coverage") or {}
    by_id = ctx.get("comments_by_id") or {}
    own = by_id.get(int(chosen.get("comment_id") or 0)) or {}
    poster = str(own.get("author") or "").strip()
    if not poster:
        return []
    rests = str(dual.get("rests_on") or "")
    cited = [int(digits) for digits in re.findall(r"\d+", rests)]
    if not cited:
        # The record is the review itself: the comment to compare is its own.
        cited = [int(chosen.get("comment_id") or 0)]
    signals = []
    for number in cited:
        entry = by_id.get(int(number)) or {}
        author = str(entry.get("author") or "").strip()
        if not author:
            continue
        if author.lower() == poster.lower():
            signals.append(
                "comment %s: the review this record rests on was posted by %s, "
                "the same account that posted the record %s - the source proves "
                "the account, not the person"
                % (number, author, chosen.get("comment_id")))
        else:
            signals.append(
                "comment %s: the review this record rests on was posted by %s, "
                "and the record by %s - two accounts, and the source still "
                "proves neither of them is a person who read the change"
                % (number, author, poster))
    return signals


def _words(text):
    """The lowercased alphanumeric tokens of a string."""
    return set(word for word in re.split(r"[^a-z0-9]+", (text or "").lower())
               if word)


def _author_names(ctx, record):
    """Every string this branch's author is known by, as tokens.

    The login, the display name the signature convention carries, and any name
    the caller supplies. Compared as tokens rather than as whole strings,
    because "aasememam7800 (independent reviewer B)" and "Aasem Emam" are the
    author too - the first is the login with a role appended, the second is the
    name every signature line in this repository carries.
    """
    names = [ctx.get("author") or "", ctx.get("author_name") or ""]
    names.extend(ctx.get("author_aliases") or [])
    issuer = (record.get("issuer") or "").strip()
    names.extend(ISSUER_NAMES.get(issuer, []) if issuer else [])
    tokens = set()
    for name in names:
        tokens |= _words(name)
    return tokens


def independence_problem(record, ctx):
    """Why this record's independent review does not cover this head, or None.

    Independence is judged by what the record declares and by who posted the
    comment it cites - not by which account posted the record itself: every
    record here is posted from one shared account by his choice, so an issuer
    comparison on the record would refuse every merge for a reason that is a
    decision rather than a defect.

    What this can do is catch accidents and mislabelled records. It cannot
    prove independence: every record is posted under one account, so a
    declaration is still a claim. Proving it needs records posted under a
    separate identity, which is the carrier's recorded option in QUEUE.md item
    19: recorded on 26 December and not adopted, because there is one account.

    Nine questions, each with its own named answer:
      1. does the record declare the reviewer role, or does it declare itself
         author side?
      2. does it say what review it rests on, naming a comment in `rests_on`
         and a reviewer in `reviewer` - or is the record itself the review?
      3. does the comment it cites exist on this pull request?
      4. does it cite itself?
      5. does the comment it cites carry a reviewer's signature and a verdict
         on this head?
      6. does the review it cites rest on a review of its own that holds up?
      7. does the review name this head, exactly?
      8. is the reviewer someone other than the author, by any of the names the
         author is known by - not only by exact equality?
      9. is the record itself the review, signed in the reviewer's form on this
         head - the case where there is nothing to cite because the review is
         the comment the record is in?

    Who posted the cited comment is compared too, and named, by
    `citation_signals`: `comments_by_id` carries the author of every comment on
    the pull request, so the gate can say whether the review and the record came
    from one account or two. It does not refuse on that comparison, because
    every record here is posted from one account by his choice and a refusal
    would refuse every merge that holds.

    What it still cannot check is who wrote a record, or which agent wrote this
    branch. `bind` refuses a record that claims an issuer it was not posted by,
    and `citation_signals` names the accounts behind the citation, but both are
    one account today, so no comparison here proves that a second person read
    the change. That half waits for records posted under a separate identity,
    and the place that says so is QUEUE.md item 19, which records the option and
    records that it was not adopted. Until that identity exists the rule cannot
    be enforced, and this function declares rather than enforces it.
    """
    # The record's own declaration decides what it can be used for. An
    # author-side record says what the change is; it is not a review of it, and
    # a gate that reads its prose for the reviewer's form is reading a shape
    # rather than a role - the door #687 came through, from the other side.
    declared = (record.get("role") or "").strip().lower()
    if declared == "author":
        return ("declares itself author side: this record is the change's own "
                "account of itself, so it cannot be the independent review of "
                "this head whatever its prose carries. The independence "
                "requirement needs a record that declares the reviewer role")

    dual = record.get("dual_coverage") or {}
    rests = (dual.get("rests_on") or "").strip()
    reviewer = (dual.get("reviewer") or "").strip()
    named = (dual.get("head_sha") or "").strip()
    head = (ctx.get("head_sha") or "").strip()
    if not rests or not reviewer:
        # The record may be the review itself. The independent reviewer posts a
        # code record on the head, signed in the structured form, and it cites
        # nothing because it is the review - demanding a second comment for that
        # adds paper, not evidence. Measured on 28 December: record 8135834467
        # on #673 was refused "no_independent_record" while being the review.
        own = ((ctx.get("comments_by_id") or {}).get(int(ctx.get("comment_id") or 0))
               or {})
        body = own.get("body") or ""
        if body and citation_problem(body, head) is None:
            return None
        return ("no independent record on this head: the record declares no "
                "independent review - dual_coverage has to cite it in rests_on "
                "and name who gave it in reviewer, or the record has to be the "
                "review itself, signed in the reviewer's form on this head, and "
                "this one says %r and %r" % (rests, reviewer))
    known = ctx.get("comment_ids")
    if known is not None:
        cited = set(int(digits) for digits in re.findall(r"\d+", rests))
        found = cited & set(known)
        if not found:
            return ("the independent review cites no comment on this pull request: "
                    "dual_coverage.rests_on says %r, and a declaration that names "
                    "nothing checkable is not evidence of a review" % rests)
        # موجود مش كفاية: التعليق لازم يكون مراجعة - توقيع مراجع بالشكل اللي
        # بيحمل الدور والوكيل، من غير علامة اقتباس، وريكورد على نفس الـhead -
        # ومش الريكورد ده نفسه، ومش من صاحب التغيير.
        by_id = ctx.get("comments_by_id")
        if by_id is not None:
            own = ctx.get("comment_id")
            for number in sorted(found):
                if own is not None and int(number) == int(own):
                    return ("the independent review cites itself: dual_coverage.rests_on "
                            "names comment %s, which is this record" % number)
                entry = by_id.get(int(number)) or {}
                body = entry.get("body") or ""
                problem = citation_problem(body, head)
                if problem:
                    return ("the independent review cites a comment that is not a "
                            "review: comment %s %s" % (number, problem))

    if not named:
        return ("the independent review is bound to no head: dual_coverage.head_sha "
                "is missing, so it cannot be shown to be about %s" % head)
    if named != head:
        return ("the independent review is bound to a different head: it names %s "
                "and this pull request is on %s, so the review read a change that "
                "is not the one being merged" % (named, head))
    author_tokens = _author_names(ctx, record)
    if author_tokens and (_words(reviewer) & author_tokens):
        return ("the independent review is the author's own: it names %r, and "
                "every name this branch's author is known by is in that string. A "
                "role beside the author's name is still the author." % reviewer)
    # The citation is checked in turn, not one step deep: a review that itself
    # rests on a review has to hold up too, or the chain ends at a placeholder
    # that names nothing. Measured on the real comments of #672, where a record
    # citing a review whose own declaration says "review comment PENDING" was
    # counted - the link existed and what it pointed at did not.
    depth = int(ctx.get("_depth") or 0)
    if depth < 2 and known is not None and by_id is not None:
        for number in sorted(cited):
            entry = by_id.get(int(number)) or {}
            try:
                inner = parse_body(entry.get("body") or "")
            except VerdictError:
                inner = []
            for raw in inner:
                dual = raw.get("dual_coverage") or {}
                if not (str(dual.get("rests_on") or "").strip()
                        or str(dual.get("reviewer") or "").strip()):
                    continue          # a standalone review: the chain ends here
                deeper = independence_problem(
                    raw, dict(ctx, _depth=depth + 1, comment_id=int(number)))
                if deeper:
                    return ("the review it cites (comment %s) does not stand on its "
                            "own: %s" % (number, deeper))
    return None


def evaluate(candidates, ctx):
    """One decision per layer.

    `candidates` are dicts: {"record": <validated record>, "comment_id": ...,
    "author": ..., "comment_at": <aware datetime>, "url": ...}. The newest
    valid record per layer wins, so a rejection can be superseded by a later
    approval and an approval can be withdrawn by a later rejection.
    """
    result = {"layers": {}, "same_person_dual": False,
              "independent_issuers": [], "records_seen": len(candidates)}
    chosen_issued = {}
    for layer in LAYERS:
        valid = []
        refused = []
        for cand in candidates:
            record = cand["record"]
            if record["layer"] != layer:
                continue
            local = dict(ctx)
            local["author"] = cand["author"]
            local["comment_at"] = cand["comment_at"]
            verdict = bind(record, local)
            if not verdict["ok"]:
                refused.append({"comment_id": cand.get("comment_id"),
                                "url": cand.get("url"),
                                # من نشر الريكورد اللي اترفض: الرفض بيتقاس
                                # على صاحبه زي البلوك اللي ما اتقراش، وإلا
                                # أي حساب يقدر يوقف الدمج بريكورد سليم الشكل.
                                "author": cand.get("author"),
                                "verdict": record["verdict"],
                                "reason": verdict["reason"],
                                "issued_at": record["issued_at"],
                                "head_sha": record["head_sha"],
                                "_issued": record["_issued"],
                                "comment_at": cand["comment_at"]})
                continue
            valid.append(cand)
        # الترتيب في مكان واحد: `_moment` تحت. النسخة المكرّرة هنا كانت
        # بتخلي تغيير واحدة يسيب التانية بتقول حاجة تانية.
        # The reviewer-side record decides the layer whenever one is present.
        # Newest-wins stays, but only between records of the same role: on
        # 28 December an author-side record of ours, posted 107 seconds after
        # the external reviewer's, displaced it as the deciding record and the
        # readiness that cited theirs was refused for citing a record that no
        # longer decided the head. The rule that reads right is the one that
        # matches the question: independence is answered by the reviewer's
        # record, so a record that is not the review cannot outrank it on time.
        # قبل ما فلتر المراجع يضيّق `valid`: ريكورد اتقرا واتفحص وبعدين اتشال
        # بالفلتر لسه اتقرا. من غير السطر ده الـid بتاعه ما بيظهرش في أي مخرج،
        # والفرق بين «مفيش ريكورد بالدور ده» و«ما اتبصّش عليه» بيضيع. الدور
        # اللي مفيش له ريكورد صالح بيتكتب `null`، مش بيتشال.
        newest_by_role = {"author": None, "reviewer": None}
        for cand in valid:
            cand_role = ("reviewer"
                         if str((cand.get("record") or {}).get("role") or "").lower()
                         == "reviewer" else "author")
            standing_best = newest_by_role[cand_role]
            if standing_best is None or _moment(cand) > _moment(standing_best):
                newest_by_role[cand_role] = cand
        records = {role: (cand.get("comment_id") if cand is not None else None)
                   for role, cand in newest_by_role.items()}
        reviewers = [cand for cand in valid
                     if str((cand.get("record") or {}).get("role") or "").lower()
                     == "reviewer"]
        if reviewers:
            valid = reviewers
        valid.sort(key=_moment)
        tied_ids = set()
        if valid:
            newest_at = valid[-1].get("comment_at")
            tied = [cand for cand in valid if cand.get("comment_at") == newest_at]
            if len(tied) > 1:
                if len({cand["record"]["verdict"] for cand in tied}) > 1:
                    result["layers"][layer] = {
                        "passed": False,
                        "verdict": NO_REVIEWER_RECORD,
                        "reason": ("two records on this head share a publication "
                                   "second and disagree: comments %s. An "
                                   "ambiguous state has no verdict, and picking "
                                   "one by id would be picking arbitrarily."
                                   % ", ".join(str(cand.get("comment_id"))
                                               for cand in tied)),
                        "chosen": None,
                        "refused": refused,
                        "records": records,
                    }
                    _note_uncounted(result["layers"][layer], layer, refused,
                                    None, ctx)
                    continue
                # They agree, so either answers: the id is a tie-break among
                # records that already say the same thing, and nothing else.
                tied_ids = {cand.get("comment_id") for cand in tied}
        if not valid:
            # الحالة التالتة بتحصل مرة واحدة في مكانين، فبتتقال بصيغة واحدة:
            # مفيش ريكورد مراجع على الـhead. قبل كده، الـhead الفاضي كان بيرجّع
            # `verdict: None` بجملة تانية، فاللي بيقرا كان بيشوف حالتين حيث
            # فيه حالة واحدة. (`refused` لسه بيتقال تحت، عشان السبب يفضل مقروء.)
            result["layers"][layer] = {
                "passed": False,
                "verdict": NO_REVIEWER_RECORD,
                "reason": ("no reviewer record at this head: no countable record was "
                           "found on it, so nothing declares the reviewer role and the "
                           "%s layer has no verdict" % layer)
                          if not refused else
                          ("no reviewer record at this head: %d record(s) on it were "
                           "read and refused, so nothing declares the reviewer role and "
                           "the %s layer has no verdict" % (len(refused), layer)),
                "chosen": None,
                "refused": refused,
                "records": records,
            }
            _note_uncounted(result["layers"][layer], layer, refused, None, ctx)
            continue
        chosen = valid[-1]
        record = chosen["record"]
        # The record that decides a layer has to declare the reviewer role. An
        # author-side record is the change's own account of itself, and until
        # 31 December it decided the code layer whenever the reviewer had not
        # spoken yet: #871 and #872 both merged with `verdict/code` naming the
        # author's block. `independence_problem` already refuses exactly this,
        # by name, before reading a word of prose; the merge path did not ask it.
        declared_role = str(record.get("role") or "").strip().lower()
        if declared_role != "reviewer":
            result["layers"][layer] = {
                "passed": False,
                "verdict": NO_REVIEWER_RECORD,
                "reason": ("no reviewer record at this head: the newest countable record "
                           "is comment %s, whose declared role is %r, and a record that "
                           "does not declare the reviewer role cannot decide the %s layer"
                           % (chosen.get("comment_id"), record.get("role") or None, layer)),
                "chosen": None,
                "refused": refused,
                "records": records,
            }
            _note_uncounted(result["layers"][layer], layer, refused, None, ctx)
            continue
        # الرفض اللي لسه واقف: ريكورد مقروء بيقول reject على نفس الـhead، وما
        # جهش بعده ريكورد بيسحبه بالاسم. الأحدث بيفوز على الأقدم، لكن الرفض
        # ما بيتلغيش بالسكوت - لازم حد يقول إنه اتسحب.
        standing = _standing_reject(valid, chosen)
        if standing is not None:
            result["layers"][layer] = {
                "passed": False,
                "verdict": "reject",
                "reason": ("a rejection on this head is not withdrawn: comment %s "
                           "%s, declared at %s, published at %s. A later approval "
                           "that does not name it does not clear it - a withdrawal "
                           "is a record carrying `withdraws: %s` on this head"
                           % (standing.get("comment_id"),
                              standing["record"]["issuer"],
                              standing["record"]["issued_at"],
                              (standing.get("comment_at").strftime("%Y-%m-%dT%H:%M:%SZ")
                               if standing.get("comment_at") else "an unknown time"),
                              standing.get("comment_id"))),
                "chosen": None,
                "refused": refused,
                "records": records,
                "standing_reject": standing.get("comment_id"),
            }
            continue
        chosen_issued[layer] = record["_issued"]
        # كل ريكورد بيتسجل بالوقتين: اللي بيقوله عن نفسه واللي السيرفر بيقوله.
        signal = timing_signal(record["_issued"], chosen.get("comment_at"),
                               ctx.get("merged_at"))
        if signal:
            result.setdefault("timing_signals", []).append(
                "comment %s: %s" % (chosen.get("comment_id"), signal))
        # الريكورد اللي اتحكم بيه بيتقال بالـid بتاعه، مش بالوقت بس: على #717
        # كان على الـhead ريكوردين من الكاتب، واحد اتجاوِز وواحد حاكم، والفرق
        # بينهم ما كانش مقروء من مخرَج الـgate - كان لازم يترتّب `issued_at`
        # ويُستنتج. سطر بالـid بيخلّي الاختيار مقروء من المخرَج نفسه.
        published_at = (chosen.get("comment_at").strftime("%Y-%m-%dT%H:%M:%SZ")
                        if chosen.get("comment_at") else "an unknown time")
        result["layers"][layer] = {
            "passed": record["verdict"] == "approve",
            # الطبقة بتقول حكمها في حقل، مش في جملة بس: قبل كده الحقل كان
            # موجود على الحالة التالتة لوحدها، فاللي بيقرا المهيكل كان بيشوف
            # `no_reviewer_record` وما يشوفش حاجة للـapprove ولا للـreject.
            "verdict": record["verdict"],
            "reason": ("%s verdict from %s, declared at %s, published at %s, comment %s"
                       % (record["verdict"], record["issuer"],
                          record["issued_at"], published_at,
                          chosen.get("comment_id")))
                      if record["verdict"] == "approve" else
                      ("reject from %s, declared at %s, published at %s, comment %s"
                       % (record["issuer"], record["issued_at"], published_at,
                          chosen.get("comment_id"))),
            # الشكل المهيكل لنفس الحقيقة: اللي بيقرا الملف بعدين ما يفكّش سطر
            # نص لكي يعرف أنهي كومنت اتحكم بيه، ولا يدوّر على الدور.
            "selected": {
                "comment_id": chosen.get("comment_id"),
                "role": record.get("role") or "author",
                "issuer": record["issuer"],
                "declared_at": record["issued_at"],
                "published_at": published_at,
            },
            "records": records,
            "tied_ids": sorted(tied_ids),
            "chosen": {
                "comment_id": chosen.get("comment_id"),
                "url": chosen.get("url"),
                "issuer": record["issuer"],
                "verdict": record["verdict"],
                "issued_at": record["issued_at"],
                "head_sha": record["head_sha"],
                "scope": record["scope"],
                "evidence": record["evidence"],
                "not_tested": record["not_tested"],
                "dual_coverage": record.get("dual_coverage"),
                "attestation": record.get("attestation"),
                "code_comment_id": record.get("code_comment_id"),
            },
            "refused": refused,
        }
        _note_uncounted(result["layers"][layer], layer, refused, chosen, ctx)

    # Independence is a condition on a merge, on the head being merged. Aasem's
    # policy of 28 December, which replaces the 01:23 decision: no merge on a
    # head without a review record on that same full SHA, and a head that moves
    # drops the record and waits for a new one. The release path keeps its own
    # check on top of this one (`tools/release_independence.py`), so a release
    # is refused for the same reason twice over rather than once.
    code_layer = result["layers"]["code"]
    if code_layer["passed"] and code_layer["chosen"]:
        problem = independence_problem(
            code_layer["chosen"],
            dict(ctx, comment_id=code_layer["chosen"].get("comment_id")))
        if problem:
            code_layer["passed"] = False
            code_layer["refused_by"] = "no_independent_record"
            code_layer["reason"] = _with_uncounted(problem, code_layer)
            result["passed"] = False
        else:
            for line in citation_signals(code_layer["chosen"], ctx):
                result.setdefault("citation_signals", []).append(line)

    # الـreadiness مش طبقة تانية بتقرر: الصف بتاعها في الـworkflow مرآة بتتنشر
    # من حكم الكود (`verdict-gate.yml`، والـ`DECIDING_LAYERS` هنا)، والملف
    # والقرار والفحص كلهم بيقروا طبقة الكود لوحدها. الأربع رفوض اللي كانوا هنا
    # (`no_code_verdict`، `code_after_readiness`، `code_record_absent`،
    # `code_record_not_the_one_that_binds`) كانوا بيتحسبوا وما بيوصلوش لقرار
    # ولا لملف ولا لصف - يعني كانوا بيبانوا كبوابة ومش بوابة، واللي بيقرا الكود
    # كان بيحسب إن الـreadiness لسه شرط دمج. الريكورد نفسه لسه مقروء ولسه بيتسجل
    # في `layers["readiness"]` بالحكم اللي بيقوله، والترتيب بين الطبقتين ما بقاش
    # سؤال: الطبقة اللي مش بتقرر ما ينفعش ترتّبها.

    # Independence is reported, never manufactured. Two layers signed by one
    # login are one reviewer wearing two hats until the record says otherwise,
    # and even then it is not counted twice.
    issuers = []
    for layer in LAYERS:
        chosen = result["layers"][layer]["chosen"]
        if chosen:
            issuers.append(chosen["issuer"].lower())
    result["independent_issuers"] = sorted(set(issuers))
    declared_same = any(
        ((result["layers"][layer]["chosen"] or {}).get("dual_coverage") or {})
        .get("same_person")
        for layer in LAYERS
    )
    result["same_person_dual"] = declared_same or len(set(issuers)) < 2
    result["independent_reviewers"] = 0 if not issuers else (
        1 if result["same_person_dual"] else len(set(issuers)))
    # الحكم الكلي بيوافق اللي شرط الدمج بيقراه. طبقة الـreadiness بقت مرآة
    # بتتنشر من حكم الكود، فلو الحكم الكلي فضل بيوزنها، الملف الداخلي بيقول
    # «محجوب» والصف اللي الدمج بيعمل عليه بيقول «عدّى» - قرار بيقول عكس نفسه.
    # الحكم بيتقرر على الطبقة اللي بتحكم، مش على كل طبقة موجودة.
    result["decided_by"] = list(DECIDING_LAYERS)
    result["passed"] = all(result["layers"][layer]["passed"]
                           for layer in DECIDING_LAYERS)
    return result
