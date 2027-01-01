"""The pull request a merge commit belongs to, asked with patience.

The verdict gate's base job asks GitHub `commits/<sha>/pulls` to find the head a
merged push should carry a verdict for. That association is eventually
consistent: for a second or two after a merge the endpoint returns an empty
list for a commit that is already a merge. Read once, that empty list is
indistinguishable from "this push was not a merge", so the base job wrote empty
outputs, exited 0, and both layers published a failure naming no head - a merge
reding main, with a repair (`rerun-failed-jobs`) that re-runs the layers and
leaves the empty outputs in place.

So the question is asked more than once, and the answer "nothing" is not
treated as an answer unless the commit itself says it was not a merge. A
single-parent commit pushed to main is not a merge and there is nothing to
carry; a merge commit with no association after the retries is a real problem
and stops the job instead of publishing empties.
"""
import json
import os
import subprocess
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import childproc  # noqa: E402  the owner: the one place a child is created

DEFAULT_TRIES = 6
DEFAULT_PAUSE = 2.0


class LookupFailed(Exception):
    """The association could not be established, and that is not "no pull request"."""


def _gh(args, run=None):
    """gh، من خلال مالك الطفل - مش Popen هنا.

    الشجرة كلها بتولّد أطفالها من `childproc.spawn`، والسبب إن الطفل اللي
    بيتولد بره المالك بيبقى من غير هوية مجموعة، وقتل الشجرة مش بيلاقيه. أداة
    في `tools/` مش مستثناة من القاعدة دي.
    """
    command = ["gh"] + args
    if run is not None:
        return run(command)
    started = childproc.spawn(command, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
    out, err = started.communicate()
    return types.SimpleNamespace(stdout=out, stderr=err, returncode=started.returncode)


def parents(repo, sha, run=None):
    """How many parents this commit has; a merge has more than one."""
    done = _gh(["api", "repos/%s/commits/%s" % (repo, sha), "--jq", ".parents | length"], run)
    text = (getattr(done, "stdout", "") or "").strip()
    if not text.isdigit():
        raise LookupFailed("the commit's parents could not be read: %r" % (text or "no output"))
    return int(text)


def associated(repo, sha, run=None, pause=DEFAULT_PAUSE, tries=DEFAULT_TRIES,
               sleep=None):
    """(number, head sha) of the pull request this commit belongs to, or None.

    None means the commit is a single-parent push: there is no merge and
    nothing to carry. A merge commit with no association after the retries
    raises LookupFailed, because that answer is not the same as "no merge".
    """
    waiter = sleep or (lambda seconds: __import__("time").sleep(seconds))
    attempt = 0
    while True:
        done = _gh(["api", "repos/%s/commits/%s/pulls" % (repo, sha),
                    "--jq", '.[0] | "\\(.number) \\(.head.sha)"'], run)
        text = (getattr(done, "stdout", "") or "").strip()
        if text and text != "null null":
            number, _, head = text.partition(" ")
            if number.isdigit() and head:
                return int(number), head
        attempt += 1
        if attempt >= tries:
            break
        waiter(pause)
    count = parents(repo, sha, run)
    if count < 2:
        return None
    raise LookupFailed(
        "the commit at %s is a merge (%d parents) but no pull request is associated "
        "with it after %d tries over %s seconds. This is not 'nothing to judge': "
        "either the association has not caught up or it is missing. Re-run the base "
        "job, which asks again, rather than the layers, whose outputs are already empty."
        % (sha, count, tries, pause * (tries - 1)))


def main(argv, run=None):
    repo = __import__("os").environ.get("GITHUB_REPOSITORY", "")
    sha = argv[1] if len(argv) > 1 else ""
    if not repo or not sha:
        sys.stderr.write("usage: merge_association.py <sha> (with GITHUB_REPOSITORY set)\n")
        return 2
    try:
        found = associated(repo, sha, run)
    except LookupFailed as problem:
        sys.stderr.write("::error::%s\n" % problem)
        return 1
    if found is None:
        # ولا حاجة على stdout: الخطوة هي اللي بتكتب `skip=true` في المخرجات.
        # الإشعار على stderr، لأن stdout هنا بيتقرا كقيمة.
        sys.stderr.write("::notice::this push is a single-parent commit, so it is not "
                         "a merged pull request; nothing is claimed about it\n")
        return 0
    # رقم الهيد في سطر واحد: الخطوة بتقسّمه لـ`pr=` و`head=` بنفسها، فالسطر
    # اللي بيتكتب في $GITHUB_OUTPUT مكتوب في الـworkflow ومقروء هناك.
    print("%d %s" % (found[0], found[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
