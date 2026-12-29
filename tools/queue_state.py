# -*- coding: utf-8 -*-
"""حالة كل بند في QUEUE.md بتتقرا من الـpull request، مش بتتكتب بالإيد.

الملف بيقول إنه الحقيقة عن حالة كل بند. لما الحالة كانت بتتكتب بالإيد، بند
اتدمج وفضل مكتوب عليه OPEN، وبند تاني فضل QUEUED بعد ما اتحل - والملف كان
بيوعد بحاجة مش بيعملها. السكربت ده بيقفل الفرق: بياخد رقم الـPR من السطر،
بيسأل GitHub عنه، وبيكتب الكلمة.

**رقم البند هو اللي السطر بيعلنه، مش أول رقم فيه.** الإعلان حاجتين بس: الرقم
المكتوب جوه حالته (`**MERGED #498**`)، أو رقم مكتوب لوحده في آخر السطر
(`... #498`). أي رقم تاني في جملة مرجع لبند تاني - سطر بيقول إنه بيغيّر اللي
بند تاني بيعمله مش سطر بيقول إنه هو البند ده - فالحالة اللي بتتكتب عليه من
إعلانه، والمراجع بتتسيب في مكانها.

اللي بيعرفه: مفتوح، متدمج، مقفول. اللي مايعرفهوش: RED - سبب الفشل مش حالة
الـpull request، فالسطر الأحمر بيتكتب بالإيد مرة واحدة والسكربت بيسيبه.
"""
import io
import json
import os
import re
import sys
import urllib.request

ITEM = re.compile(r"^(?P<number>\d+)\. (?P<text>.*)$")
STATE = re.compile(r"\s*\*\*(?:QUEUED|OPEN PR #\d+|MERGED #\d+|CLOSED #\d+|RED \([^)]*\))\*\*\s*$")
# الرقم جوه الحالة: السطر اللي اتكتب بالإيد بيعلن رقمه كده.
STATE_NUMBER = re.compile(r"\*\*(?:OPEN PR|MERGED|CLOSED) #(\d+)\*\*\s*$")
# ورقم لوحده في آخر السطر: الشكل اللي السطر بيعلن بيه رقمه قبل ما الحالة تتكتب.
OWN_NUMBER = re.compile(r"(?:^|\s)#(\d+)\s*$")


def own_number(body):
    """رقم البند اللي السطر بيعلنه، أو None لو السطر مبيعلنش رقم.

    رقم في نص الجملة مرجع مش إعلان: `Waiting for #498 before landing #505`
    سطر مالوش رقم خاص، وحالته QUEUED لحد ما يعلن رقمه.
    """
    declared = STATE_NUMBER.search(body)
    if declared:
        return int(declared.group(1))
    match = OWN_NUMBER.search(STATE.sub("", body).rstrip())
    if match:
        return int(match.group(1))
    return None


def refresh(text, lookup):
    """يرجّع النص وفي كل سطر بند الحالة اللي GitHub بيقولها.

    lookup(number) بترجّع "OPEN PR #n" أو "MERGED #n" أو "CLOSED #n"، وترمي
    لو الرقم مش pull request. السطر اللي فيه RED بيتسيب زي ما هو.
    """
    out = []
    for line in text.split("\n"):
        match = ITEM.match(line)
        if not match:
            out.append(line)
            continue
        body = match.group("text")
        if "**RED (" in body:
            out.append(line)
            continue
        # الرقم بيتقري قبل ما الحالة تتشال: سطر مكتوب عليه حالة بالإيد بيحمل
        # الرقم جوه الحالة، ولو شيلناها الأول الرقم يضيع ويبقى QUEUED.
        number = own_number(body)
        body = STATE.sub("", body).rstrip()
        state = "QUEUED" if number is None else lookup(number)
        out.append("%s. %s **%s**" % (match.group("number"), body, state))
    return "\n".join(out)


def github(repo, number, token=None):
    """حالة الـpull request رقم number من GitHub."""
    request = urllib.request.Request(
        "https://api.github.com/repos/%s/issues/%d" % (repo, number),
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": "token %s" % token})
    with urllib.request.urlopen(request, timeout=30) as response:
        issue = json.load(response)
    if "pull_request" not in issue:
        raise SystemExit("#%d is an issue, not a pull request: the line needs the "
                         "number of the pull request that does the work" % number)
    if issue.get("state") == "open":
        return "OPEN PR #%d" % number
    # المقفول ممكن يكون متدمج؛ merged_at موجود على الـPR نفسه.
    request = urllib.request.Request(
        "https://api.github.com/repos/%s/pulls/%d" % (repo, number),
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": "token %s" % token})
    with urllib.request.urlopen(request, timeout=30) as response:
        pull = json.load(response)
    if pull.get("merged"):
        return "MERGED #%d" % number
    return "CLOSED #%d" % number


def main(argv):
    path = "QUEUE.md"
    write = "--write" in argv
    repo = os.environ.get("GITHUB_REPOSITORY", "aasememam7800/sardoon")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("no token: set GITHUB_TOKEN so the states come from GitHub")
    text = io.open(path, encoding="utf-8").read()
    known = {}

    def lookup(number):
        if number not in known:
            known[number] = github(repo, number, token)
        return known[number]

    refreshed = refresh(text, lookup)
    if refreshed == text:
        print("every line already says what GitHub says")
    elif write:
        io.open(path, "w", encoding="utf-8").write(refreshed)
        print("wrote %s" % path)
    else:
        sys.stdout.write(refreshed)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
