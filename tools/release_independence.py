# -*- coding: utf-8 -*-
"""A release is not cut without an independent record on the SHA it is cut from.

Main's decision of 01:23 on 28 December, and the shape he asked for: the
condition is not a flag and not a list of files. It is asked at the moment it
matters - when a release is published - about the exact full SHA being
published, not the head before it and not a trial merge.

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
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import verdict_record as vr  # noqa: E402

RECORD_MARKER = "<!-- subflow-verdict v1"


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


def _cited_ids(record):
    dual = record.get("dual_coverage") or {}
    return set(int(digits) for digits in re.findall(r"\d+", str(dual.get("rests_on") or "")))


def _chain(found, item, sha, author, depth=0):
    """The record's own declaration, and then the review it cites, in turn.

    Row 118, measured on the real comments of the head #672 merged: the group
    path accepted a record that cites a review on the same head, while the
    cited comment's own declaration cites "review comment PENDING" - a link to
    nothing. One step of verification checked that the link exists and never
    that what it points at holds up.

    Two shapes are allowed, and only two: the cited comment is a standalone
    review that declares no review of its own (the chain ends there), or its
    own citation resolves in turn. A placeholder is neither.
    """
    context = _context(found, sha, author)
    context["comment_id"] = item["comment_id"]
    problem = vr.independence_problem(item["record"], context)
    if problem:
        return problem
    if depth >= 2:
        return None
    for cited in sorted(_cited_ids(item["record"])):
        for other in found:
            if other["comment_id"] != cited:
                continue
            if not (other["record"].get("dual_coverage") or {}):
                continue          # a standalone review: the chain ends here
            deeper = _chain(found, other, sha, author, depth + 1)
            if deeper:
                return ("the review it cites (comment %s) does not stand on its own: %s"
                        % (cited, deeper))
    return None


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
        problem = _chain(found, item, sha, author)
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


def audit(releases, comments_for, author_for=None):
    """Every published release that went out without an independent record.

    `releases` is a list of {"tag": str, "sha": str}; `comments_for(sha)` returns
    that commit's comments. The audit is deliberately the same question as the
    publish check: if the two ever disagreed, the one that runs less often would
    be the one that is wrong.
    """
    problems = []
    for release in releases:
        sha = release.get("sha") or ""
        tag = release.get("tag") or ""
        author = (author_for(sha) if author_for else "") or ""
        ok, message = verdict(records(comments_for(sha)), sha, author)
        if not ok:
            problems.append("release %s (%s): %s" % (tag, sha, message))
    return problems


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
    return {"comments": out, "author": author}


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
        out.append({"tag": tag, "sha": sha or target})
    return out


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
        problems = audit(published_releases(repo),
                         lambda target: comments_on(repo, target),
                         lambda target: pull_evidence(repo, target)["author"])
        if problems:
            for problem in problems:
                print(problem)
            return 1
        print("release independence: every published release carries an independent record.")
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
    ok, message = verdict(records(comments), sha, author)
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
