# -*- coding: utf-8 -*-
"""A release is not cut without an independent record on the SHA it is cut from.

Aasem's policy of 28 December, and the shape he asked for: the condition is not
a flag and not a list of files. It is asked at the moment it matters - when a
release is published - about the exact full SHA being published, not the head
before it and not a trial merge.

The decision of 01:23 on 28 December moved this requirement off the merge gate
and onto this path. **That move was cancelled on 28 December**: the gate demands
the record again, on the head being merged, and this path stays on top of it as
a second check rather than as a replacement for it.

Two ways in, because a check in one workflow can be walked around by publishing
a release from the GitHub interface or by pushing a tag that never runs the
workflow:

  * `--sha` is the publish job's own check: it refuses the job before anything
    is uploaded.
  * `--audit` walks every published release and asks the same question of the
    tag's commit, so a release that went around the workflow shows up as a
    failure instead of as a gap nobody looks at.

Both print a message that names the SHA and what is missing. "refused" alone
sends the next person to guess.

The audit knows what it cannot check. A release published before the record
requirement existed could not have carried a record, so it is listed by tag,
SHA and date on every run and does not fail the run - and the green line carries
both counts, because "every release carries a record" over a list that includes
one unchecked release is a false sentence. The cutoff is RECORD_REQUIRED_FROM,
and the comment next to it says what establishes it.

The audit also names a third thing as itself: a release cut from a commit that
no pull request carries. `pull_evidence` reads the comments of the pull requests
that contain the commit, so with no pull request there is no conversation to
read and the audit would otherwise report a missing record that was never
possible. Today that case fails, but it says which case it is.
"""
import collections
import datetime
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import verdict_record as vr  # noqa: E402

RECORD_MARKER = "<!-- subflow-verdict v1"

# أول لحظة كان ممكن فيها لإصدار إنه يحمل خطاب. الخطاب نفسه - الملف اللي بيكتبه
# والبوابة اللي بتقراه - دخلوا الشجرة في d2ecd47 يوم 2026-12-19 الساعة 23:49
# بتوقيت القاهرة (21:49Z). قبل اللحظة دي مفيش خطاب كان ممكن يتكتب أصلًا، فأي
# إصدار اتنشر قبلها ما بيتحاسبش على خطاب ناقص - بيتسمّى في المخرجات كل مرة،
# وما بيفشّلش. التاريخ ده مش مختار عشانه مريح: هو تاريخ الكوميت اللي جاب
# الملف. الإصدار الوحيد المنشور، v4.0.0، اتنشر 2026-12-18 21:05Z، أي قبل
# الملف بيوم وشوية - فبيتسمّى ومش بيتحاسب. وأي إصدار بعده بيتحاسب عادي.
RECORD_REQUIRED_FROM = "2026-12-19T21:49:00Z"

Audit = collections.namedtuple("Audit", "problems pre_record")


def _blocks(body):
    """Every verdict block in one comment body, as parsed objects."""
    found = []
    rest = body or ""
    while RECORD_MARKER in rest:
        start = rest.index(RECORD_MARKER) + len(RECORD_MARKER)
        if "-->" not in rest[start:]:
            break
        chunk = rest[start:rest.index("-->", start)]
        rest = rest[rest.index("-->", start) + 3:]
        try:
            found.append(json.loads(chunk.strip()))
        except ValueError:
            continue
    return found


def records(comments):
    """The verdict records in a list of comments, each carrying its comment."""
    out = []
    for comment in comments:
        for block in _blocks(comment.get("body", "")):
            out.append({"comment_id": comment.get("id"), "record": block,
                        "body": comment.get("body") or "",
                        "author": ((comment.get("user") or {}).get("login") or "")})
    return out


def _names_the_sha(record, sha):
    named = str(record.get("head_sha") or "").strip().lower()
    return bool(sha) and named == str(sha).strip().lower()


def _context(found, sha, author=""):
    """The context `independence_problem` reads, built from the comments themselves.

    This is the gate's own shape: the comment ids that exist, what each of them
    is, and the author of the change. The release check does not get to answer
    the question with a weaker rule of its own - it calls the rule.
    """
    return {
        "head_sha": sha,
        "comment_ids": set(int(item["comment_id"]) for item in found
                           if item["comment_id"] is not None),
        "comments_by_id": dict((int(item["comment_id"]), {"body": item["body"],
                                                          "author": item["author"]})
                               for item in found if item["comment_id"] is not None),
        "author": author,
    }


def verdict(found, sha, author=""):
    """(ok, message). The message names the SHA and what is missing, always."""
    on_this_sha = [item for item in found if _names_the_sha(item["record"], sha)]
    approving = [item for item in on_this_sha
                 if str(item["record"].get("verdict") or "").lower() == "approve"]
    if not on_this_sha:
        return False, ("release independence: the SHA %s carries no verdict record at all. "
                       "A release is not cut from a commit nobody signed, and the record has "
                       "to name this exact SHA." % sha)
    if not approving:
        return False, ("release independence: the SHA %s carries %d record(s) and none of them "
                       "approves it. Publishing needs an approving record on this exact SHA."
                       % (sha, len(on_this_sha)))
    problems = []
    for item in approving:
        context = _context(found, sha, author)
        context["comment_id"] = item["comment_id"]
        problem = vr.independence_problem(item["record"], context)
        if not problem:
            review = item["record"].get("dual_coverage") or {}
            return True, ("release independence: the SHA %s carries an independent "
                          "record - comment %s approved it and rests on %s, given by %s"
                          % (sha, item["comment_id"], review.get("rests_on"),
                             review.get("reviewer")))
        problems.append("comment %s: %s" % (item["comment_id"], problem))
    return False, ("release independence: the SHA %s carries %d approving record(s) and none "
                   "declares an independent review - %s" % (sha, len(approving),
                                                            "; ".join(problems)))


NO_PULL_REQUEST = ("release independence: the SHA %s is not carried by any pull request, "
                   "so there is no conversation a record could have been posted to. That is a "
                   "release cut from a commit nobody opened for review - not the same thing as "
                   "a record that went missing, and it is named as what it is.")


LAST_RELEASE_UNDEFINED = (
    "release independence: the repository has no published release, so there is no last-release "
    "tag to derive and no range a record could name. Refusing rather than passing on a range that "
    "could not be derived - a check that goes quiet when its input is missing is the same weakness "
    "as one that never asked.")

LIMIT_NOTE = ("release independence: this proves a named record exists for the exact SHA and names "
              "the range that ends there. It cannot prove a person read it.")


def last_release(releases):
    """The newest published release by date, or None when there is none to derive.

    A release whose date cannot be read is not the newest: the check may not turn
    its own blindness into a pass.
    """
    dated = []
    for release in releases or []:
        when = _instant(release.get("published_at"))
        if when is not None:
            dated.append((when, release))
    if not dated:
        return None
    return max(dated, key=lambda pair: pair[0])[1]


def span_problem(record, candidate, releases, ancestor=None):
    """(ok, message). The record names the range it covers, and that range ends here.

    A record bound to a SHA and not to a span passes whether a person read one
    file or everything since the last release, so the check derives the last
    release itself and requires the record to name it - a range that is only
    declared, never compared, is the same weakness as a verdict that declares
    itself.

    `ancestor` is whether the last release is behind the candidate: True ahead,
    False not (a release cut from a hotfix branch that never reached the tag),
    None unreadable. None is a refusal, because a check that cannot tell must not
    pass.
    """
    candidate = str(candidate or "").strip().lower()
    latest = last_release(releases)
    if latest is None:
        return False, LAST_RELEASE_UNDEFINED
    tag = str(latest.get("tag") or "")
    named = str((record or {}).get("since_release") or "").strip()
    if not named:
        return False, ("release independence: the record on %s does not name the range it covers. "
                       "It has to name the last release it was reviewed against (%s): a record that "
                       "names no range passes whether a person read one file or everything since that "
                       "release." % (candidate, tag))
    if named != tag:
        return False, ("release independence: the record on %s names %s as the start of its range, "
                       "and the last release is %s. A range that does not end at the candidate is not "
                       "the range this check asked for." % (candidate, named, tag))
    if ancestor is False:
        return False, ("release independence: %s is the last release and %s is not ahead of it, so the "
                       "named range is not a span - a release cut from a branch that never reached %s "
                       "is the case this refuses." % (tag, candidate, tag))
    if ancestor is None:
        return False, ("release independence: whether %s is behind %s could not be read, so the range "
                       "the record names cannot be confirmed as a span. Refusing." % (tag, candidate))
    return True, ("release independence: the record on %s names %s as the start of the range it "
                  "reviewed, and %s is the last release." % (candidate, tag, tag))


def _instant(text):
    """An ISO timestamp as an aware UTC datetime, or None when it cannot be read."""
    raw = str(text or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        moment = datetime.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(datetime.timezone.utc)


def pre_record(release):
    """True only when the release is provably older than the record requirement.

    A release whose date cannot be read is checked, not excused: the audit may
    not turn its own blindness into a pass.
    """
    published = _instant(release.get("published_at"))
    cutoff = _instant(RECORD_REQUIRED_FROM)
    return published is not None and cutoff is not None and published < cutoff


def partition(releases, evidence_for, author_for=None):
    """What fails, and what is older than the requirement.

    `evidence_for(sha)` returns {"comments": [...], "author": str, "pulls": int}.
    The audit is deliberately the same question as the publish check: if the two
    ever disagreed, the one that runs less often would be the one that is wrong.
    """
    problems = []
    listed = []
    for release in releases:
        sha = release.get("sha") or ""
        tag = release.get("tag") or ""
        if pre_record(release):
            listed.append({"tag": tag, "sha": sha,
                           "published_at": release.get("published_at") or ""})
            continue
        evidence = evidence_for(sha) or {}
        author = (evidence.get("author") or (author_for(sha) if author_for else "") or "")
        if evidence.get("pulls") == 0:
            problems.append("release %s (%s): %s" % (tag, sha, NO_PULL_REQUEST % sha))
            continue
        ok, message = verdict(records(evidence.get("comments") or []), sha, author)
        if not ok:
            problems.append("release %s (%s): %s" % (tag, sha, message))
    return Audit(problems, listed)


def summary(total, result):
    """The line a green run prints. It carries both counts on purpose.

    A reader who sees "every release carries a record" while one release was
    listed as unchecked has been told something false, so the checked count and
    the not-checked count always travel together.
    """
    return ("release independence: %d published release(s) checked and carrying an independent "
            "record; %d listed as pre-record and not checked."
            % (total - len(result.pre_record), len(result.pre_record)))


def audit(releases, comments_for, author_for=None):
    """Every published release that went out without an independent record."""
    return partition(releases, lambda sha: {"comments": comments_for(sha)},
                     author_for).problems


# --------------------------------------------------------------------- live

def _api(path):
    done = subprocess.run(["gh", "api", path], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=60)
    if done.returncode != 0:
        raise SystemExit("could not read %s: %s" % (path, done.stderr.strip()[-400:]))
    return json.loads(done.stdout or "{}")


def comments_on(repo, sha):
    """Every comment on the pull requests that carry this commit."""
    return pull_evidence(repo, sha)["comments"]


def pull_evidence(repo, sha):
    """The comments on the commit's pull requests, and the author of the change.

    The author is the pull request's, not the comment's: every comment here is
    posted from one shared account, so a record that names its own author as the
    reviewer can only be refused if the author of the branch is passed in
    separately.
    """
    pulls = _api("repos/%s/commits/%s/pulls" % (repo, sha))
    out = []
    author = ""
    for pull in pulls or []:
        number = pull.get("number")
        if number is None:
            continue
        if not author:
            author = ((pull.get("user") or {}).get("login") or "")
        out.extend(_api("repos/%s/issues/%d/comments?per_page=100" % (repo, number)) or [])
    return {"comments": out, "author": author, "pulls": len(pulls or [])}


def published_releases(repo):
    out = []
    for release in _api("repos/%s/releases?per_page=100" % repo) or []:
        tag = release.get("tag_name") or ""
        target = ((release.get("target_commitish") or "").strip())
        sha = ""
        if tag:
            try:
                sha = (_api("repos/%s/commits/%s" % (repo, tag)) or {}).get("sha") or ""
            except SystemExit:
                sha = ""
        out.append({"tag": tag, "sha": sha or target,
                    "published_at": release.get("published_at") or ""})
    return out


def the_record_on(found, sha):
    """The approving record that names this SHA, or None."""
    for item in found:
        record = item["record"]
        if _names_the_sha(record, sha) and str(record.get("verdict") or "").lower() == "approve":
            return record
    return None


def tag_is_ancestor(repo, tag_sha, candidate):
    """Is the release's commit behind the candidate? None when it cannot be read.

    The read is wrapped like the one in `published_releases`: `_api` raises
    SystemExit on a failed call, and a check that promised a sentence for an
    unreadable ancestry has to reach that sentence instead of dying on the call.
    """
    if not tag_sha or not candidate:
        return None
    try:
        data = _api("repos/%s/compare/%s...%s" % (repo, tag_sha, candidate)) or {}
    except (SystemExit, Exception):     # النداء فشل: الحالة دي ليها سطرها
        return None
    status = str(data.get("status") or "")
    if status in ("ahead", "identical"):
        return True
    if status in ("behind", "diverged"):
        return False
    return None


def check_sha(repo, sha, comments, author, releases=None, ancestor_for=None):
    """(exit code, lines). The publish job's whole question, in one place.

    `releases` and `ancestor_for` are injected so the rule can be tested without
    a network: the shape of the answer is what has to be provable, and a rule
    that needs a live repository to test is a rule nobody tests.
    """
    found = records(comments)
    ok, message = verdict(found, sha, author)
    lines = [message]
    if not ok:
        return 1, lines
    record = the_record_on(found, sha) or {}
    known = published_releases(repo) if releases is None else releases
    latest = last_release(known)
    if latest is None:
        lines.append(LAST_RELEASE_UNDEFINED)
        return 1, lines
    ancestor = (ancestor_for(latest) if ancestor_for is not None
                else tag_is_ancestor(repo, latest.get("sha") or "", sha))
    ok, span_message = span_problem(record, sha, known, ancestor=ancestor)
    lines.append(span_message)
    if not ok:
        return 1, lines
    lines.append(LIMIT_NOTE)
    return 0, lines


def main(argv):
    repo = ""
    sha = ""
    comments_file = ""
    author_override = ""
    do_audit = "--audit" in argv
    for index, item in enumerate(argv):
        if item == "--repo" and index + 1 < len(argv):
            repo = argv[index + 1]
        if item == "--sha" and index + 1 < len(argv):
            sha = argv[index + 1]
        if item == "--comments-file" and index + 1 < len(argv):
            comments_file = argv[index + 1]
        if item == "--author" and index + 1 < len(argv):
            author_override = argv[index + 1]
    if not repo:
        print("release independence: no --repo given, so nothing could be checked.")
        return 2
    if do_audit:
        releases = published_releases(repo)
        result = partition(releases, lambda target: pull_evidence(repo, target))
        for item in result.pre_record:
            print("release independence: %s (%s) was published %s, before %s - listed as "
                  "pre-record and not checked." % (item["tag"], item["sha"],
                                                   item["published_at"] or "an unreadable time",
                                                   RECORD_REQUIRED_FROM))
        if result.problems:
            for problem in result.problems:
                print(problem)
            return 1
        print(summary(len(releases), result))
        return 0
    if not sha:
        print("release independence: no --sha given, so nothing could be checked.")
        return 2
    if comments_file:
        # The same question on a saved dump of a pull request's comments: the
        # decision path is the one above, only the reading is from a file. Used
        # to prove the check on the real comments of a real head.
        with open(comments_file, encoding="utf-8") as handle:
            comments = json.load(handle)
        author = author_override
    else:
        evidence = pull_evidence(repo, sha)
        comments, author = evidence["comments"], evidence["author"]
    code, lines = check_sha(repo, sha, comments, author)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
