#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn the verdict comments on a pull request into two status checks.

`verdict_record.py` decides what a valid verdict is. This file is the part that
talks to GitHub: it reads the event that woke the workflow, fetches the
comments, runs the rules, and reports `verdict/code` and `verdict/readiness`
for the commit the pull request is on right now.

It does not post those two as check runs through the API any more. A check run
created that way was not counted by a required status check even when its name,
its app and its head all matched the ruleset, so the verdicts never blocked
anything. `--decision` writes the two results where the workflow's own jobs can
read them, and the workflow reports them as job checks named exactly
`verdict/code` and `verdict/readiness`. This file no longer publishes anything:
a comment on a pull request re-runs the pull_request_target run instead, so the
check that carries the verdict is always a job check.

Why two checks and not one: the two layers are separate questions, and the
failure that prompted this was one of them silently missing. Two names make
"code approved, readiness absent" visible in the checks list instead of buried
in prose.

Why the checks are posted on the head and not on the merge ref: a verdict
governs a head. When the head moves the checks are posted again against the new
head and the old verdict no longer binds, which is the behaviour rule 25 of the
constitution asks for and the behaviour the audit found missing.

Nothing here runs code from the pull request. The workflow checks out the base
branch, so a change cannot edit the gate that judges it.

Usage (the workflow passes the event through the environment):

    python tools/verdict_gate.py --event "$GITHUB_EVENT_PATH" \\
        --event-name "$GITHUB_EVENT_NAME" --repo "$GITHUB_REPOSITORY"

Exit codes: 0 when a decision was reached (whatever its conclusion), 1 when the
gate could not reach one at all — the workflow then reports both verdicts as
failed with that reason rather than leaving a required check missing.
"""
import argparse
import datetime
import json
import glob
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import verdict_record as vr  # noqa: E402

# العنوان ده بيتقري من البيئة لأن Actions بيحطّه، ولأن GitHub Enterprise
# بيعطيه عنوان تاني؛ والاختبار اللي بيشغّل البوابة من مجلد فيه ملفات
# الـsparse checkout بس بيلفّه على سيرفر محلي بدل الشبكة.
API = (os.environ.get("GITHUB_API_URL") or "https://api.github.com").rstrip("/")
CHECK_NAMES = {"code": "verdict/code", "readiness": "verdict/readiness"}

# الطبقتين لسه في المخطط: ريكورد بيعلن `layer: readiness` لسه ريكورد سليم،
# بيتقرا وبيتساب. اللي اتشال هو إن البوابة تطلبه أو تحكم بيه أو تنشر له صف.
# لو اتشال من LAYERS، كل ريكورد readiness قديم على head مفتوح كان هيبقى بلوك
# مش مقروء - يعني أحمر جديد على رأس مش بتاعنا، وده مش تنظيف.
PUBLISHED_LAYERS = ("code",)

# الفحص اللي بيقرا الريكوردات هو نفسه verdict/code وverdict/readiness، والحكم
# بيتحسب جوّه الجوب اللي اسمه verdict gate (hands the two layers over) - وفحص
# الجوب ده على الـhead لسه شغال وهو بيقرر. انتظار أي واحد منهم معناه انتظار
# الحكم نفسه: البوابة كانت هتفضل تنتظر نفسها للأبد. الأسماء التلاتة هنا، وهي
# نفس التلاتة اللي فرع check_suite في الـworkflow بيستثنيهم.
GATE_CONTEXTS = frozenset(CHECK_NAMES.values()) | {"verdict gate (hands the two layers over)"}

# ريكورد بتاريخ في المستقبل مش شهادة على وقت لسه ما جاش: الترتيب اللي بيحكم
# أنهي ريكورد بيكسب (الأحدث بيفوز) بيتقرر بالساعة، وريكورد مكتوب ساعتين قدام
# البوابة بيغلب كل ريكورد حقيقي وبيخلّي ترتيب الطبقتين مستحيل. التسامح ده عشان
# فرق ساعة صغير بين اللي بيكتب واللي بيقرا، وبعده الريكورد بيترفض باسمه.
FUTURE_TOLERANCE_SECONDS = 120
ISSUER_FILE = ".github/verdict-issuers.txt"
LAYER_TITLE = {"code": "Code verdict", "readiness": "Readiness verdict"}


class ApiError(RuntimeError):
    pass


class Api(object):
    def __init__(self, repo, token, base_url=None):
        self.repo = repo
        self.token = token
        # The host is addressable from the environment, and the production URL
        # is only the default. A case that cannot say where a call goes has to
        # rely on the operating system to stop it, which is not a property of
        # the case - the red on 30 December had a test reach the live merge
        # endpoint because a stubbed curl was the only thing in the way.
        self.base_url = base_url or os.environ.get("GITHUB_API_URL") or API
        self._commit_cache = {}
        self._committed_cache = {}

    def _request(self, method, path, payload=None):
        url = path if path.startswith("http") else self.base_url + path
        data = None
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer %s" % self.token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "subflow-verdict-gate",
        }
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers,
                                         method=method)
        # One retry on a 5xx: GitHub returns 500 from the check-runs endpoint
        # now and then, and a gate that gives up leaves a required check
        # missing, which reads to the pull request as a stuck merge.
        for attempt in (1, 2):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    body = response.read().decode("utf-8")
                break
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")[:400]
                if error.code >= 500 and attempt == 1:
                    time.sleep(2)
                    continue
                raise ApiError("%s %s -> HTTP %s: %s"
                               % (method, url, error.code, detail))
            except urllib.error.URLError as error:
                if attempt == 1:
                    time.sleep(2)
                    continue
                raise ApiError("%s %s -> %s" % (method, url, error))
        return json.loads(body) if body.strip() else None

    def get(self, path):
        return self._request("GET", path)

    def post(self, path, payload):
        return self._request("POST", path, payload)

    def pull(self, number):
        return self.get("/repos/%s/pulls/%d" % (self.repo, number))

    def issue_comments(self, number):
        comments = []
        page = 1
        while page <= 10:
            batch = self.get("/repos/%s/issues/%d/comments?per_page=100&page=%d"
                             % (self.repo, number, page))
            comments.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return comments

    def commit_parents(self, sha):
        if sha not in self._commit_cache:
            info = self.get("/repos/%s/commits/%s" % (self.repo, sha))
            self._commit_cache[sha] = [p["sha"] for p in info.get("parents", [])]
        return self._commit_cache[sha]

    def head_committed_at(self, sha):
        """When the head commit itself was made, or None when it cannot be read."""
        if sha not in self._committed_cache:
            info = self.get("/repos/%s/commits/%s" % (self.repo, sha))
            stamp = ((info.get("commit") or {}).get("committer") or {}).get("date")
            self._committed_cache[sha] = aware(stamp) if stamp else None
        return self._committed_cache[sha]

    def pulls_for_commit(self, sha):
        data = self.get("/repos/%s/commits/%s/pulls" % (self.repo, sha))
        return data or []

def read_issuers(path=ISSUER_FILE):
    if not os.path.exists(path):
        raise ApiError("%s is missing, so the gate cannot tell who may issue a "
                       "verdict" % path)
    issuers = set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.split("#", 1)[0].strip()
            if line:
                issuers.add(line)
    if not issuers:
        raise ApiError("%s lists no issuers" % path)
    return issuers


def aware(text):
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.datetime.fromisoformat(text)


LAYER_IN_BLOCK = re.compile(r'"layer"\s*:\s*"(code|readiness)"')

# The block's own terminator, in either form, and the fence that closes the
# code block it lives in. A block that cannot be parsed still has an end in the
# text, and the search for its layer has to stop there.
BLOCK_ENDS = ("-->", "--&gt;")
FENCE = "```"


def blocks(body):
    """Every verdict block in a comment, each with its own text and offset.

    `verdict_record.parse_body` walks the blocks and raises on the first one it
    cannot close, so the caller never learns which block failed. This walks the
    same boundaries and hands each block back on its own, so a failure is
    charged to the block that failed and to nothing else: not to the prose
    around it, and not to another block in the same comment.

    Each entry is {"start": offset, "stop": offset or None, "closed": bool,
    "text": the block's own text}. An unclosed block runs to the end of the
    comment, so its text is cut at the escaped terminator or the closing fence
    when either is there - the only text that can be attributed to it.
    """
    found = []
    index = 0
    while True:
        start = body.find(vr.BEGIN, index)
        if start < 0:
            break
        # The end of this block is the nearest terminator of either form. The
        # literal one closes the block; the escaped one is a block that never
        # closed, and it still marks where this block stops and the next text
        # begins - without that, a comment carrying an escaped terminator and a
        # later literal one would be read as a single block.
        ends = [(body.find(marker, start), marker) for marker in BLOCK_ENDS]
        ends = [(at, marker) for at, marker in ends if at >= 0]
        if not ends:
            tail = body[start:]
            cut = len(tail)
            fence = tail.find(FENCE, len(vr.BEGIN))
            if fence >= 0:
                cut = fence
            found.append({"start": start, "stop": None, "closed": False,
                          "text": tail[:cut]})
            break
        at, marker = min(ends)
        if marker == vr.END:
            found.append({"start": start, "stop": at, "closed": True,
                          "text": body[start:at + len(vr.END)]})
            index = at + len(vr.END)
        else:
            found.append({"start": start, "stop": None, "closed": False,
                          "text": body[start:at]})
            index = at + len(marker)
    return found


def layers_in_block(text):
    """Every layer one block names inside itself, in the order they appear.

    The argument is a single block's own text, never a whole comment: the
    answer has to come from the block that failed. A block that names one layer
    fails that layer. A block that names both - a field saying code and a
    sentence inside the same block about a second layer - fails both,
    because the block is unreadable and nothing inside it can be trusted to say
    which layer it was for. An empty list means it names none, which fails both
    for the same reason. Unreadable is not "no verdict".
    """
    seen = []
    for found in LAYER_IN_BLOCK.finditer(text):
        if found.group(1) not in seen:
            seen.append(found.group(1))
    return seen


# The head is read from the `head_sha` key, not from "any sha in the text".
# A verdict block carries a `head_sha` and a `base_sha`, and reading any sha
# made a real block look ambiguous: comment 8133030397 on #668 names
# `b7085f22...` as its head and `405e5b06...` as its base, and a first-match
# reader called that two heads while a key reader sees one.
HEAD_SHA_JSON = re.compile(r'"head_sha"\s*:\s*"([0-9a-f]{40})"')
HEAD_SHA_BARE = re.compile(r'\bhead_sha\s*:\s*([0-9a-f]{40})')


def _head_in(text):
    """The one head an unreadable block declares, or "" when that is ambiguous.

    Read from the `head_sha` key only. `base_sha` and any sha that is not a
    `head_sha` value are ignored - they say nothing about which head the block
    is about. Two different `head_sha` values, or none at all, mean the block is
    bound to no head, and a block bound to no head goes into the author check
    where our own malformed record still fails the layer: ambiguity fails
    closed.
    """
    text = text or ""
    found = set(HEAD_SHA_JSON.findall(text)) | set(HEAD_SHA_BARE.findall(text))
    return found.pop() if len(found) == 1 else ""


def _uncounted_note(comment, error):
    """The line a run reports for a block it could not count.

    One shape for every unreadable block: the comment id and why it could not
    be read. There is no second shape for a block that seems to be about some
    other head, because nothing inside a block the parser cannot read is read
    for anything, and a block that is about another head is excluded by binding
    only when it is readable.
    """
    return "comment %s: %s" % (comment.get("id"), error)


# ملفات بتتكتب لكل فرع وبتتحرك مع كل دمج: سطر `_unmeasured` واحد في
# test_timings.json كان بيدفع دورة ريكورد كاملة على كل دمج، والملف نفسه بيانات
# مولّدة بيتحقق منها فحص الـtimings بعد الدمج. الاستثناء ده بيشتغل بس لما
# التقاطع كله يكون من الملفات دي - أي ملف تاني اتحرك بيرجّع الرفض زي ما هو.
# كل عضو هنا لازم يكون فيه فحص بعد الدمج بيقراه فعلًا. test_removals.json
# اتشال: مفيش حاجة بتقراه بعد الدمج - هو قايمة استثناءات لحارس الجرد - فإعفاؤه
# كان بيسمح لمدخل إزالة (الملف اللي بيقرر إذا كان تست يجوز يختفي) يعدّي جوه
# رسالة بتقول إن فحص بيتحقق منه، والفحص ده مش بيبص له أصلًا.
BOOKKEEPING = ("tools/test_timings.json",)


class FilesThatMoved(object):
    """Are the files that moved between the record's base and the tip disjoint?

    The gate bound a record's base to the tip exactly, so every merge staled
    every approved head - including heads whose files nobody had touched. The
    rule set on 22 December accepts a moved base when the two file sets do not
    meet. This answers that question and nothing else: `git diff --name-only`
    between the base the record names and the tip now, against the pull
    request's own file list from the API, with every page read.

    It is the smaller claim, in both directions: the record no longer claims
    the composition was tested - it claims that the files it reviewed are not
    the ones that moved. What looks at the composition is the shard run on the
    merged head, and nothing else here does. Two files can interact without
    being the same file, a moved base can add a test this code now fails, and
    neither is visible from a file list.

    The record's base must also be an ancestor of the tip: a commit from
    another branch is not a base this pull request sat on, and disjointness
    between two unrelated commits proves nothing.
    """

    def __init__(self, api, number, root=None, git=None):
        self.api = api
        self.number = number
        self._root = root or os.getcwd()
        # The gate already has one place that starts git (LandsAsRead._run_git,
        # named in the child-process census). This borrows it rather than
        # adding a second, so the census keeps describing the tree.
        self._git = git or LandsAsRead(self._root)._run_git
        self._cache = {}
        self._files = None
        self._items = {}

    def _pull_files(self):
        if self._files is not None:
            return self._files
        found = set()
        self._items = {}
        page = 1
        while True:
            batch = self.api.get("/repos/%s/pulls/%d/files?per_page=100&page=%d"
                                 % (self.api.repo, self.number, page))
            if not batch:
                break
            for item in batch:
                name = item.get("filename") or ""
                if name:
                    found.add(name)
                    self._items[name] = item
            if len(batch) < 100:
                break
            page += 1
        self._files = {name for name in found if name}
        return self._files

    def _mode(self, path, tip):
        """The git mode of one path at a commit: 120000 is a symlink."""
        code, out, _err = self._git("ls-tree", tip, "--", path)
        if code != 0 or not (out or "").strip():
            return ""
        return out.strip().split()[0]

    def __call__(self, record_base, base_tip):
        key = (record_base, base_tip)
        if key not in self._cache:
            self._cache[key] = self._answer(record_base, base_tip)
        return self._cache[key]

    def _answer(self, record_base, base_tip):
        try:
            mine = self._pull_files()
        except (ApiError, KeyError, TypeError) as error:
            return False, ("this pull request's file list could not be read: %s"
                           % error)
        if not mine:
            return False, "this pull request lists no files, so nothing is shown to be disjoint"
        code, out, err = self._git("fetch", "--no-tags", "--quiet", "origin",
                                   record_base, base_tip)
        if code != 0:
            last = ((err or "").strip().splitlines() or ["no message"])[-1]
            return False, "the two commits could not be fetched (%s)" % last
        # The record's base has to be behind the tip. A commit from another
        # branch is not a base this pull request ever sat on, and a diff
        # between two unrelated commits can be disjoint while saying nothing
        # about what happened between them - so ancestry is refused on its own,
        # before disjointness is asked. Before this rule existed, `lands` was
        # what refused that shape; loosening `lands` would otherwise have
        # removed the refusal with it.
        code, _out, _err = self._git("merge-base", "--is-ancestor",
                                     record_base, base_tip)
        if code != 0:
            return False, ("%s is not an ancestor of the tip %s, so the record's "
                           "base is not a composition this pull request ever sat "
                           "on" % (record_base[:7], base_tip[:7]))
        code, out, err = self._git("diff", "--name-only", record_base, base_tip)
        if code != 0:
            last = ((err or "").strip().splitlines() or ["no message"])[-1]
            return False, ("the files that moved between %s and %s could not be "
                           "read (%s)" % (record_base[:7], base_tip[:7], last))
        moved = {line.strip() for line in (out or "").splitlines() if line.strip()}
        overlap = sorted(moved & mine)
        bookkeeping = [path for path in overlap if path in BOOKKEEPING]
        real = [path for path in overlap if path not in BOOKKEEPING]
        # الإعفاء لملف عادي بس، وملف جاي من إعادة تسمية مش إعفاء: الـAPI
        # بيقول اسم الوجهة بس، فملف كود اتعمل له rename على مسار bookkeeping
        # كان هيبان كأنه المسار ده لوحده.
        for path in list(bookkeeping):
            item = self._items.get(path) or {}
            if (item.get("status") == "renamed" or item.get("previous_filename")):
                return False, ("%s is in the overlap as the destination of a rename "
                               "from %s, so it is not the bookkeeping file the rule "
                               "knows" % (path, item.get("previous_filename") or "another path"))
            mode = self._mode(path, base_tip)
            if mode not in ("100644", "100755"):
                return False, ("%s is in the overlap and is not a regular file in the "
                               "tree (mode %s), so the bookkeeping exception does not "
                               "cover it" % (path, mode or "unknown"))
        if real:
            return False, ("the files that moved include %s, which this pull "
                           "request also changes" % ", ".join(real[:5]))
        if bookkeeping:
            return True, ("%d file(s) moved between %s and %s, none of them among "
                          "this pull request's %d; the overlap was %s, a bookkeeping "
                          "file that the post-merge timings check validates, and it "
                          "was stepped over on purpose"
                          % (len(moved), record_base[:7], base_tip[:7], len(mine),
                             ", ".join(bookkeeping)))
        return True, ("%d file(s) moved between %s and %s, none of them among "
                      "this pull request's %d" % (len(moved), record_base[:7],
                                                  base_tip[:7], len(mine)))


def head_checks(api, head_sha):
    """(لسه شغالة، خلصت بفشل) لفحوص الـhead، وأحدث تشغيل لكل اسم فحص.

    ليه ده في البوابة: على #582 الحكمين خلصوا أخضر وشارد واحد كان لسه شغال،
    وفشل بعدها بدقيقتين ونص. حكم اتقرر على مجموعة فحوص ناقصة مش دليل، وكل
    اللي اتبنى الليلة بيثق فيه.
    """
    runs = []
    page = 1
    while page <= 10:
        # بلا filter=latest: ده بيرجّع أحدث تشغيل جوه سويت واحدة، فالفحص اللي
        # بيعمله workflow تاني (زي «Timings table matches the run» من
        # build-windows) مش بيبان خالص، والحكم بيقول «الفحص مش موجود» وهو موجود.
        # الحكم على الـhead، مش على سويت واحدة. أحدث تشغيل لكل اسم بيتحسب تحت.
        batch = api.get("/repos/%s/commits/%s/check-runs"
                        "?per_page=100&page=%d"
                        % (api.repo, head_sha, page))
        chunk = (batch or {}).get("check_runs") or []
        runs.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    newest = {}
    for run in runs:
        name = run.get("name") or ""
        if not name or name in GATE_CONTEXTS:
            continue
        if name not in newest or (run.get("id") or 0) > (newest[name].get("id") or 0):
            newest[name] = run
    pending = sorted(name for name, run in newest.items()
                     if run.get("status") != "completed")
    # الملغى مش فاشل: ما اتقاسش. لو اتحسب فشل هنا، الحكم بيقول «فيه فحص فشل»
    # والسبب الحقيقي (رن اتلغي في الطابور) بيضيع - وده اللي خلّى #921 يقعد
    # blocked من غير جملة تقول ليه. الملغى بيتبلّغ في فرع not_run اللي تحت.
    failed = sorted(name for name, run in newest.items()
                    if run.get("status") == "completed"
                    and run.get("conclusion") not in ("success", "neutral", "skipped",
                                                      "cancelled", "canceled"))
    # اللي اتشاف من الأساس: صفر تشغيل مش «مفيش فشل»، ده «مفيش حد سأل».
    return pending, failed, newest


def _read_from_commit(base_sha, path):
    """ملف من الـcommit اللي الحكم متبني عليه، مش من الشغل المحلي."""
    try:
        # الـspawn الوحيد في الملف هو `LandsAsRead._run_git`، والقاعدة إن مفيش
        # spawn تاني بره المالك - فالقراية بتعدي من هناك، مش من subprocess هنا.
        code, out, _err = LandsAsRead(os.getcwd())._run_git(
            "show", "%s:%s" % (base_sha, path))
    except Exception:
        return None
    return out if code == 0 else None


def required_contexts(base_sha=None, root=None):
    """الفحوص اللي الـruleset بيطلبها على main، من الشجرة نفسها.

    `.github/ruleset-baseline.json` هو اللي اتقرا من صفحة إعدادات الـruleset،
    فالمجموعة المطلوبة معروفة للبوابة من غير أي قراءة زيادة على GitHub ومن غير
    توكن بقوة إضافية. فحوص البوابة نفسها مستبعدة: هي بتتحسب هنا، وطلبها في
    القايمة كان هيخلي البوابة تعتمد على نفسها.

    ملف مش مقروء معناها «مش عارفين المطلوب»، ودي بتترفض - مش بتعدّي بصمت.
    """
    text = None
    if root is not None:
        try:
            with open(root, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            text = None
    else:
        # الـworkflow بيعمل sparse checkout لملفات البوابة بس، ومش بيسحب
        # `.github/ruleset-baseline.json`. قرايته من الشغل المحلي بترجع None
        # في CI، والبوابة كانت بترفض كل head بسبب كده (رُصدت على #594).
        if base_sha:
            text = _read_from_commit(base_sha, ".github/ruleset-baseline.json")
        if text is None:
            try:
                with open(os.path.join(os.path.dirname(os.path.dirname(
                        os.path.abspath(__file__))), ".github",
                        "ruleset-baseline.json"), encoding="utf-8") as handle:
                    text = handle.read()
            except OSError:
                text = None
    if text is None:
        return None, None
    try:
        data = json.loads(text)
    except ValueError:
        return None, None
    names = [name for name in (data.get("contexts") or [])
             if name not in GATE_CONTEXTS]
    # تاريخ النسخة: الملف ده **نسخة** من الـruleset، مش اللي بيطبّقه -
    # `tools/ruleset_guard.py` هو اللي بيقارن الحي بالنسخة كل يوم. فالبوابة
    # بتقول القايمة اللي استخدمتها وقديمة قد إيه، عشان اللي بيقرا يشوف الفرق
    # بنفسه؛ ومفيش مؤقّت بيفشل بعد عدد أيام، لأن تاريخ قديم مش قايمة غلط.
    return names, str(data.get("updated_at") or "")


def unexpanded_contexts(names):
    """السياقات اللي اسمها لسه قالب matrix ما اتوسّعش.

    `tests (shard ${{ matrix.shard }} of 4)` هو اسم وظيفة قبل ما GitHub
    يوسّع الـmatrix. لو الـruleset طلب الاسم ده حرفيًا، فهو سياق محدش بينتجه:
    الشاردات بتتنشر بأسماء `tests (shard 1 of 4)`..`4 of 4`، فالاسم المطلوب
    مش موجود أبدًا، والـhead بيعدّي «مفيش فحص فاشل» وهو فيه صفر شارد اشتغل.
    ده اللي حصل على head #673.
    """
    return [name for name in (names or []) if "${{" in name]


def _validated_block(body):
    """The comment's first verdict record, validated, or None."""
    try:
        blocks = vr.parse_body(body)
    except Exception:
        return None
    for block in blocks:
        try:
            return vr.validate(block)
        except Exception:
            continue
    return None


def collect(api, number, head_sha, issuers, comments=None, lands=None,
            disjoint=None, required=None):
    """The validated, bound decision for one pull request."""
    pull = api.pull(number)
    # The tip of the base branch now, and only that. The sha frozen onto the
    # pull request when it was opened is not the base any more once main moves,
    # and a verdict is bound to one exact composition: this head on this base.
    # When the tip cannot be read the gate says so instead of falling back to a
    # stale sha, because a stale sha would make an old verdict look current.
    base_ref = (pull.get("base") or {}).get("ref") or "main"
    try:
        base_tip = api.get("/repos/%s/git/ref/heads/%s"
                           % (api.repo, base_ref))["object"]["sha"]
    except (ApiError, KeyError, TypeError) as error:
        raise ApiError("could not read the tip of %s, so no verdict can be "
                       "bound to a composition: %s" % (base_ref, error))
    if comments is None:
        comments = api.issue_comments(number)
    now = datetime.datetime.now(datetime.timezone.utc)
    candidates = []
    problems = []
    unreadable = []
    for comment in comments:
        body = comment.get("body") or ""
        if vr.BEGIN not in body:
            continue
        # Block by block, so a block that cannot be read is charged to itself.
        # A comment may carry one block per layer, and the first of them being
        # readable says nothing about the second.
        for block in blocks(body):
            text = block["text"]
            layers = layers_in_block(text)
            try:
                records = vr.parse_body(text)
            except vr.VerdictError as error:
                problems.append(_uncounted_note(comment, error))
                note = {"comment_id": comment.get("id"), "layers": layers,
                        "message": str(error), "offset": block["start"],
                        "author": (comment.get("user") or {}).get("login", ""),
                        "head_sha": _head_in(text)}
                unreadable.append(note)
                continue
            for raw in records:
                try:
                    validated = vr.validate(raw)
                except vr.VerdictError as error:
                    problems.append(_uncounted_note(comment, error))
                    note = {"comment_id": comment.get("id"), "layers": layers,
                            "message": str(error), "offset": block["start"],
                        "author": (comment.get("user") or {}).get("login", ""),
                        "head_sha": _head_in(text)}
                    unreadable.append(note)
                    continue
                ahead = (validated["_issued"] - now).total_seconds()
                if ahead > FUTURE_TOLERANCE_SECONDS:
                    # ريكورد بيشهد على وقت لسه ما جاش. الترتيب بيفوز فيه
                    # بالساعة، فريكورد من المستقبل بيغلب كل ريكورد حقيقي
                    # وبيخلّي «الأحدث» بلا معنى - وده اللي حصل على #583.
                    why_future = ("comment %s: issued_at %s is %d seconds "
                                  "ahead of the gate's own clock, so this "
                                  "record attests to a time that has not "
                                  "happened yet and cannot order the layers"
                                  % (comment.get("id"), validated["issued_at"],
                                     int(ahead)))
                    problems.append(why_future)
                    unreadable.append({"comment_id": comment.get("id"),
                                       "layers": [validated.get("layer")],
                                       "message": why_future,
                                       "offset": block["start"],
                                       "author": (comment.get("user") or {}).get("login", ""),
                                       "head_sha": _head_in(text)})
                    continue
                why = vr.check_prose(body, validated)
                if why:
                    # A record that does not say who says it is not a verdict
                    # the gate may count, however well-formed its block is.
                    problems.append("comment %s: %s"
                                    % (comment.get("id"), why))
                    unreadable.append({"comment_id": comment.get("id"),
                                       "layers": [validated.get("layer")],
                                       "message": why,
                                       "offset": block["start"],
                                       "author": (comment.get("user") or {}).get("login", ""),
                                       "head_sha": _head_in(text)})
                    continue
                # Only a record that passed both checks is a candidate. The
                # append used to sit outside this loop, so a failure fell
                # through to it with whatever `validated` held - an
                # UnboundLocalError when the failure was a parse error, and a
                # refused record offered as the chosen one otherwise.
                candidates.append({
                    "record": validated,
                    "comment_id": comment.get("id"),
                    "author": (comment.get("user") or {}).get("login", ""),
                    "comment_at": aware(comment.get("created_at")),
                    "head_committed_at": api.head_committed_at(head_sha),
                    "url": comment.get("html_url"),
                })
    ctx = {
        "pr": number,
        "head_sha": head_sha,
        "base_tip": base_tip,
        "lands": lands if lands is not None else LandsAsRead(os.getcwd()),
        "disjoint": (disjoint if disjoint is not None
                     else FilesThatMoved(api, number)),
        "merge_parents": _MergeParents(api, candidates),
        # The author of the branch under review, so a record that declares its
        # own author as the independent reviewer can be refused by name rather
        # than passing because the account it was posted from is shared.
        # The author of the branch under review, so a record that declares its
        # own author as the independent reviewer can be refused by name rather
        # than passing because the account it was posted from is shared.
        "author": ((pull.get("user") or {}).get("login") or "").strip(),
        # The comments this pull request actually carries: a declaration has to
        # cite one of them, so "trust me" is not a citation.
        "comment_ids": set(int(comment.get("id")) for comment in comments
                           if comment.get("id")),
        # What each of those comments actually is, so a citation can be checked
        # against a review rather than against a comment id that happens to
        # exist: a record (its validated block) or a comment with no block.
        "comments_by_id": dict(
            (int(comment["id"]),
             {"body": comment.get("body") or "",
              "author": (comment.get("user") or {}).get("login", "")})
            for comment in comments if comment.get("id")),
        "comment_at": aware(pull.get("created_at")),
        "head_committed_at": api.head_committed_at(head_sha),
        # وقت الدمج، لو الـPR مدموج: عشان ريكورد بيقول إنه اتكتب قبل الدمج
        # ووصل بعده (أو العكس) يتقال بالاسم، بالوقتين والدمج، في إشارة ليها مفتاحها.
        "merged_at": aware(pull.get("merged_at")),
        "issuers": issuers,
        "unreadable": unreadable,
    }
    result = vr.evaluate(candidates, ctx)
    # إشارات الوقت مش رفض، ومش بلوك مش مقروء: ليها مفتاحها وعنوانها في القرار،
    # وبتروح لشخص كتحذير باسمها. خلطها في `problems` كان بيخلي `unreadable`
    # تعني حاجتين - بلوك ما اتقراش، وريكورد وقتي شكله سليم.
    result.setdefault("timing_signals", [])
    # الحكم بيتقرر على فحوص الـhead نفسها، مش على الريكورد بس: الريكورد بيقول
    # «مين قال» و«على أنهي head»، والفحوص بتقول «الـhead ده عدّى ولا لسه».
    pending, failed, seen = head_checks(api, head_sha)
    result["pending_checks"] = pending
    result["failed_checks"] = failed
    # عدد التشغيلات اللي اتشافت على الـhead. من غير السطر ده، `write_decision`
    # بتقرا مفتاح مش موجود فبتكتب صفر دايمًا - والقرار يقول «شفت ٠ تشغيل» وهو
    # شايف واحد وعشرين. الرقم بيتحسب هنا من اللي اتقرا، مش من اللي بيدخل التست.
    result["checks_seen"] = len(seen)
    code = result["layers"].get("code") or {}
    # جملة الريكوردات، لو الطبقة كانت مرفوضة قبل ما نتكلم عن الفحوص.
    #
    # الفروع اللي تحت بتكتب `code["reason"]` بحقيقة من ناحية **الفحوص**، وبعدها
    # الضم تحت. من غير السطر ده، الضم كان بيفترض إن أي سبب مش ناجح هو سبب
    # ريكوردات، فكان بيلزق جملة «الريكوردات ما بتحكمش» على سبب فحوص - والمراجع
    # لقاها على head فيه فحص مطلوب ناقص: الجملة قالت «الريكوردات ما بتحكمش» وهو
    # ما كانش فيه حاجة غلط في الريكوردات. اللي بيتضم كسبب ريكوردات هو السطر ده
    # بس؛ أي سبب تاني بيتضم كسبب فحوص، وكل واحد بيتقال بنوعه.
    records_reason = None if code.get("passed") else code.get("reason")
    # والجملة اللي كانت بتقول إن الطبقة ناجحة، عشان ما تتضمّش كأنها سبب رفض:
    # الضم تحت بيلزق أي سبب تاني، وجملة النجاح كانت هتتحول لسبب فشل.
    passing_reason = code.get("reason") if code.get("passed") else None
    if required is not None:
        # A seam for the cases: the required set comes from the ruleset copy in
        # the tree, and a test cannot write that copy without becoming the
        # thing it is testing.
        expected, set_stamp = list(required), "the caller's own list"
    else:
        expected, set_stamp = required_contexts(base_sha=base_tip)
    result["required_set"] = {
        "source": ".github/ruleset-baseline.json",
        "updated_at": set_stamp,
        "count": len(expected or []),
        "note": "the baseline is a copy of the live ruleset; "
                "tools/ruleset_guard.py compares the two daily",
    }
    unexpanded = unexpanded_contexts(expected)
    if unexpanded:
        code["passed"] = False
        code["reason"] = (
            "the code verdict cannot pass when a required context is a workflow "
            "template that never expanded: %s. A context whose name is still "
            "${{ ... }} is a check nobody reports - the matrix produces "
            "names like \"tests (shard 1 of 4)\", so the required name "
            "matches nothing, no job runs under it, and a head can read as "
            "green with no test run at all."
            % ", ".join(unexpanded))
        result["passed"] = False
    elif code.get("passed") and expected is None:
        code["passed"] = False
        code["reason"] = ("the code verdict cannot pass when the required set "
                               "cannot be read: .github/ruleset-baseline.json "
                               "was not readable, so nothing can be said about "
                               "what this head was supposed to carry")
        result["passed"] = False
    elif code.get("passed"):
        # «مفيش فحص فاشل» مش نفس «الفحوص عدّت»: head من غير أي تشغيل، أو بتشغيل
        # واحد مش من المطلوب، كان بيعدّي الفحص ده بالصدفة.
        missing = [name for name in expected if name not in seen]
        # «موجود» مش «عدّى»: الفحص اللي اتخطّى (skipped) أو اتلغى (cancelled)
        # موجود في القايمة ومش ناجح.
        not_run = sorted((name, (seen[name] or {}).get("conclusion") or "no conclusion")
                         for name in expected
                         if name in seen
                         and (seen[name] or {}).get("status") == "completed"
                         and (seen[name] or {}).get("conclusion") not in ("success", "neutral"))
        if not_run:
            code["passed"] = False
            # الملغى والمتخطّى حاجتين مختلفتين، واللي بيقرا لازم يعرف هو في
            # أنهي واحدة: الملغى ما اتقاسش خالص (والدليل إن اللي بيوقفه هو
            # الطابور، مش الكود)، والمتخطّى اتشغّل وقرر ما يعملش. جملة واحدة
            # للاتنين بتخلي اللي بيقرا يروح يدوّر في التشغيلات عشان يعرف.
            cancelled = [pair for pair in not_run
                         if pair[1] in ("cancelled", "canceled")]
            other = [pair for pair in not_run if pair not in cancelled]
            parts = []
            if cancelled:
                parts.append(
                    "a required check was cancelled (%s). Cancelled is not a pass "
                    "and it is not a failure: nothing was measured, so nothing is "
                    "known about this head, and it stays blocked until the check "
                    "is re-run. Re-run the workflow rather than rebuilding the head."
                    % ", ".join("%s concluded %s" % pair for pair in cancelled))
            if other:
                parts.append(
                    "a required check did not pass (%s); a skipped check is present "
                    "on the head and is not a pass."
                    % ", ".join("%s concluded %s" % pair for pair in other))
            code["reason"] = (
                "the code verdict cannot pass when a required check did not run: "
                + " ".join(parts))
            result["passed"] = False
        elif missing:
            code["passed"] = False
            code["reason"] = (
                "the code verdict cannot pass when the required set is not on the "
                "head: %d of the %d required checks did not run here - %s. "
                "This head carried %d check run(s). The set is "
                ".github/ruleset-baseline.json, last updated %s; "
                "tools/ruleset_guard.py compares that copy with the live "
                "ruleset daily."
                % (len(missing), len(expected), ", ".join(missing), len(seen),
                   set_stamp or "at an unknown time"))
            result["passed"] = False
    # كل الأسباب اللي واقفة، مش أول واحد بس.
    #
    # قبل كده، الشرط كان `code.get("passed")` - يعني لو الطبقة كانت مرفوضة
    # أصلًا (مفيش ريكورد مراجع، مثلًا) والـshard لسه شغال، السبب كان بيقول
    # الرفض بس. اللي بيقرا كان لازم يصلّح الأول عشان يكتشف التاني، والاتنين
    # حقيقيين على نفس الـhead. الترتيب ثابت: الفحص اللي لسه شغال الأول لأنه
    # بيتحل لوحده، وبعده الرفض اللي محتاج واحد يعمل حاجة.
    why = []
    if pending:
        why.append("%d check(s) on this head have not concluded yet: %s"
                   % (len(pending), ", ".join(pending)))
    if failed:
        why.append("%d check(s) on this head concluded with a failure: %s"
                   % (len(failed), ", ".join(failed)))
    if why:
        check_reason = ("the code verdict cannot pass on an unfinished or "
                        "failing set of checks, checks first because they clear "
                        "on their own - " + "; ".join(why))
        # كل حقيقة بتتقال بنوعها، والترتيب مش ترتيب أهمية: الفحوص الأول لأنها
        # بتتحل لوحدها، والريكوردات بعدها لأنها محتاجة واحد يعمل حاجة.
        pieces = [check_reason]
        earlier = code.get("reason")
        if earlier and earlier != records_reason and earlier != passing_reason:
            # سبب فحوص تاني (مجموعة مطلوبة ناقصة، أو context ما اتوسّعش، أو
            # المجموعة ما اتقراتش): بيتقال كسبب فحوص، مش كسبب ريكوردات.
            pieces.append(earlier)
        if records_reason:
            pieces.append("and the records do not decide the code layer, which "
                          "needs a person: %s" % records_reason)
        # جملة واحدة، مش خيوط ملزوقة: كل حاجة بعد النقطة بتبدأ بحرف كبير، والقواعد
        # اللي بتعدي على السبب بتقرا نص واحد. الترتيب مش ترتيب أهمية - الفحوص
        # بتتحل لوحدها، والريكوردات محتاجة واحد يعمل حاجة.
        code["passed"] = False
        code["reason"] = ". ".join(piece[:1].upper() + piece[1:] for piece in pieces)
        result["passed"] = False
    result["problems"] = problems
    result["pr"] = number
    result["head_sha"] = head_sha
    # The tuple the decision was reached on. The head is the one the caller
    # asked about; the base is the tip read above, which is the one every
    # verdict had to name exactly to bind at all.
    result["base_sha"] = base_tip
    return result


class LandsAsRead(object):
    """Does this head still land on the current tip as the tree that was read?

    Two questions, both measured in git rather than inferred from the graph:
    is the tip an ancestor of the head, and does merging the tip into the head
    produce the head's own tree. The second is what makes the rule safe - a
    head can contain the tip and still have been changed after the review, and
    then the merge tree is not the head tree and the verdict is void.
    """

    def __init__(self, root, git=None):
        self._root = root
        self._git = git or self._run_git
        self._cache = {}

    def _run_git(self, *args, **kwargs):
        env = kwargs.get("env")
        try:
            proc = subprocess.run(("git",) + args, cwd=self._root, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            return 1, "", str(error)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))

    def __call__(self, head_sha, base_tip):
        key = (head_sha, base_tip)
        if key not in self._cache:
            self._cache[key] = self._answer(head_sha, base_tip)
        return self._cache[key]

    MIN_GIT = (2, 38)
    # The major and minor, anchored on the prefix git itself prints. The last
    # token is not the version on every git: Apple's ends in "(Apple Git-148)"
    # and some vendors append their own build, so reading the last token refused
    # supported builds for a reason that had nothing to do with the code being
    # judged. Anchored at the start, a suffix cannot reach the numbers, and a
    # line that is not git's version line still parses to nothing.
    VERSION = re.compile(r"^git version (\d+)\.(\d+)")

    def _git_version(self):
        """(version, the text git printed). The text is what a refusal names."""
        code, out, _err = self._git("--version")
        text = (out or "").strip()
        if code != 0 or not text:
            return None, text or "an unreadable git version"
        found = self.VERSION.match(text)
        if not found:
            return None, text
        return (int(found.group(1)), int(found.group(2))), text

    def _answer(self, head_sha, base_tip):
        code, _out, err = self._git("fetch", "--no-tags", "--quiet", "origin",
                                    base_tip, head_sha)
        if code != 0:
            last = ((err or "").strip().splitlines() or ["no message"])[-1]
            return False, "the two commits could not be fetched (%s)" % last
        # The measurement is `merge-tree --write-tree` or nothing. A fallback
        # would be a second implementation of the very thing this gate exists to
        # measure, and when the two disagree the gate would approve a tree it
        # did not compute with nothing in the output saying which one ran. A
        # refusal that names the missing capability is a fact; a quieter
        # approximation is a guess.
        version, version_text = self._git_version()
        if version is None or version < self.MIN_GIT:
            return False, ("this git cannot answer the question: the gate needs "
                           "`merge-tree --write-tree`, which git added in 2.38, and "
                           "this is %s" % version_text)
        code, out, err = self._git("merge-tree", "--write-tree", base_tip, head_sha)
        tree = (out or "").strip().splitlines()[:1]
        if code != 0 or not tree:
            last = ((err or "").strip().splitlines() or [""])[-1]
            return False, ("merging the current tip into the head does not land cleanly"
                           + (" (%s)" % last if last else ""))
        code, out, _err = self._git("rev-parse", head_sha + "^{tree}")
        head_tree = (out or "").strip()
        if code != 0 or not head_tree:
            return False, "the head tree could not be read"
        if tree[0] == head_tree:
            return True, ""
        # The rule has already decided: what would land is not what was read.
        # The ancestry question only explains why, in words a person can act on.
        code, _out, _err = self._git("merge-base", "--is-ancestor", base_tip, head_sha)
        if code != 0:
            return False, ("the head does not contain the current tip, so the merge "
                           "would land as a tree nobody read")
        return False, ("the merge tree %s is not the head tree %s"
                       % (tree[0][:7], head_tree[:7]))


class _MergeParents(dict):
    """Lazily answers "what are this commit's parents" for tested_merge_sha.

    A dict subclass so the pure evaluator keeps its plain mapping contract,
    and a missing commit answers with None, which the evaluator refuses.
    """

    def __init__(self, api, candidates):
        dict.__init__(self)
        self._api = api
        self._shas = {c["record"].get("tested_merge_sha") for c in candidates
                      if c["record"].get("tested_merge_sha")}

    def get(self, sha, default=None):
        if sha not in self._shas:
            return default
        if sha not in self:
            try:
                dict.__setitem__(self, sha, self._api.commit_parents(sha))
            except ApiError:
                dict.__setitem__(self, sha, [])
        return dict.get(self, sha, default)


def merge_group_targets(api, event):
    """Every pull request the queue put into this merge commit.

    The queue builds one commit on top of the base; for a group of entries that
    commit is a chain of merges. Walking the first-parent chain and taking the
    second parent of each merge recovers the heads that are about to land, and
    each of them has to carry its own verdicts.
    """
    group = event.get("merge_group") or {}
    head = group.get("head_sha")
    base = group.get("base_sha")
    if not head or not base:
        raise ApiError("the merge_group event carries no head_sha/base_sha")
    targets = []
    current = head
    seen = set()
    while current and current != base and current not in seen:
        seen.add(current)
        parents = api.commit_parents(current)
        if len(parents) < 2:
            # Not a merge commit: nothing queued on top of the base can be
            # recovered from it, so say so instead of passing on an empty set.
            raise ApiError("commit %s has %d parent(s), so the queued pull "
                           "requests cannot be recovered from it"
                           % (current[:7], len(parents)))
        queued_head = parents[1]
        pulls = api.pulls_for_commit(queued_head)
        match = [p for p in pulls
                 if (p.get("head") or {}).get("sha") == queued_head]
        if not match:
            raise ApiError("head %s in the merge group resolves to no pull "
                           "request" % queued_head[:7])
        targets.append((match[0]["number"], queued_head))
        current = parents[0]
    if current != base:
        raise ApiError("the merge group's first-parent chain did not reach the "
                       "base %s" % base[:7])
    if not targets:
        raise ApiError("the merge group contains no pull request")
    return targets


def summary_markdown(result, layer):
    entry = result["layers"][layer]
    lines = []
    if entry["chosen"]:
        chosen = entry["chosen"]
        lines.append("**%s** from `%s` at %s"
                     % (chosen["verdict"], chosen["issuer"], chosen["issued_at"]))
        lines.append("")
        lines.append("- head `%s` (the pull request's current head)"
                     % chosen["head_sha"])
        lines.append("- scope: %s" % chosen["scope"])
        lines.append("- evidence seen: %s" % "; ".join(chosen["evidence"]))
        lines.append("- not tested: %s"
                     % ("; ".join(chosen["not_tested"]) or "(nothing declared)"))
        if chosen["url"]:
            lines.append("- comment: %s" % chosen["url"])
        if chosen.get("attestation"):
            lines.append("- attestation: %s `%s` at %s"
                         % (chosen["attestation"].get("channel", "?"),
                            chosen["attestation"]["ref"],
                            chosen["attestation"]["at"]))
    else:
        lines.append("**No %s verdict binds PR #%s at head `%s`.**"
                     % (layer, result["pr"], result["head_sha"]))
        lines.append("")
        lines.append("Post a comment on this pull request carrying a "
                     "`subflow-verdict` block for this exact head. The shape "
                     "is in `docs/review-chain.md`.")
    if entry["refused"]:
        lines.append("")
        lines.append("Refused verdicts on this pull request:")
        for item in entry["refused"]:
            lines.append("- comment %s (%s): %s"
                         % (item["comment_id"], item["verdict"], item["reason"]))
    if result.get("problems"):
        lines.append("")
        lines.append("Unreadable verdict blocks:")
        for problem in result["problems"]:
            lines.append("- %s" % problem)
    return "\n".join(lines)


def independence_line(result):
    if not result["independent_issuers"]:
        return ("Independence: no verdict to attribute yet, so this is zero "
                "reviewers rather than one or two.")
    if result["same_person_dual"]:
        return ("Independence: **same-person dual coverage**. The layers above "
                "come from %s, which is one reviewer, not two."
                % (", ".join("`%s`" % i for i in result["independent_issuers"])
                   or "no login"))
    return ("Independence: %d distinct issuer(s): %s."
            % (result["independent_reviewers"],
               ", ".join("`%s`" % i for i in result["independent_issuers"])))


def decision_still_stands(decision, current_tip):
    """هل القرار اللي اتكتب لسه بيوصف الدمج اللي حصل؟

    Eligibility is prospective: the gate decides on the tip at the moment it
    decides, because that is the composition the merge will produce. History
    is fixed: once the decision is written, a later move of the base is not a
    retroactive failure of the merge it permitted - every merge moves the tip,
    so a rule that re-bound old decisions to the current tip would report
    every valid merge as invalid an hour later.

    So the audit question is not "does the record's base equal main now", it is
    "was the merge that landed the one this decision was about". The answer is
    read against the base the decision recorded, never against whatever main is
    at the moment somebody asks.
    """
    decision = decision or {}
    recorded = decision.get("base_sha")
    if not recorded:
        return (False, "the decision records no base, so the merge cannot be "
                       "shown to be the one it judged")
    if not decision.get("head_sha"):
        return (False, "the decision records no head, so it is bound to nothing")
    if recorded == current_tip:
        return (True, "the base the decision recorded is still the tip")
    return (True, "the base moved from %s to %s after the decision: the decision "
                  "stands on the base it recorded, and a later move of the base "
                  "is not a retroactive failure"
            % (recorded[:7], (current_tip or "")[:7]))


# The sentence a head with no record at all gets. One string, two call sites:
# the early return that saves the work, and the guard at the point of use that
# keeps a removed branch from turning into a traceback.
NO_RECORD_REASON = ("no record comment on this head: nobody has posted a verdict "
                    "block, so there is nothing for the merge to re-read")


def recheck(api, number, issuers, artifact=None, comments=None, head_sha=None):
    """Do the records on this head still support a merge, read at this moment?

    This is the merge-time question, and it is a different question from the one
    `decision_still_stands` answers. That one is an audit: it asks whether the
    merge that landed was the one the decision was about, and it is right that a
    later move of the base is not a retroactive failure. This one is prospective:
    the merge has not happened yet, so the only thing that matters is what the
    records say now.

    It re-collects the layers rather than reading the decision artifact, because
    the artifact is the thing with no expiry - a record posted after the decision
    was written never reaches it. The artifact, when it is handed in, is used for
    one thing only: naming the newer record that contradicts it.

    The two failures a person meets here read differently on purpose. A head with
    no record comment at all sends them to ask for a review; a record that is
    present and declares no independent review sends them to the record itself.
    Before this they were the same sentence.
    """
    pull = api.pull(number)
    head = head_sha or (pull.get("head") or {}).get("sha") or ""
    if not head:
        return (False, "the pull request names no head, so there is nothing to re-read")
    if comments is None:
        comments = api.issue_comments(number)
    record_comments = [c for c in comments
                       if vr.BEGIN in str(c.get("body") or "")]
    if not record_comments:
        return (False, NO_RECORD_REASON)
    result = collect(api, number, head, issuers, comments=comments)
    # The code layer is the merge gate, and readiness is not a second one: a head
    # with no readiness record publishes a readiness row that mirrors the code
    # layer - read off the annotations on 065884ac, where both rows name the same
    # comment. Asking readiness to pass on its own here would refuse a merge the
    # gate itself passed, which is a second rule invented at the door.
    code = (result.get("layers") or {}).get("code") or {}
    if result.get("passed") or code.get("passed"):
        return (True, "the records on this head pass now: %s"
                % (code.get("reason") or result.get("reason") or ""))
    # The empty list is answered with the same sentence the early return gives,
    # not with an IndexError: a branch whose only evidence is a crash is weakly
    # proved, and a person reading a red run needs a reason rather than a
    # traceback.
    if not record_comments:
        return (False, NO_RECORD_REASON)
    newest = sorted(record_comments, key=lambda c: str(c.get("created_at") or ""))[-1]
    reason = str(code.get("reason") or result.get("reason")
                 or "the records on this head do not pass")
    declares = False
    try:
        for record in vr.parse_body(str(newest.get("body") or "")):
            # الريكورد بيدّعي الدور في `role`، مش في مفتاح اسمه `reviewer`:
            # القارئ كان بيدوّر على المفتاح الغلط، فكل ريكورد مراجع حقيقي كان
            # بيتقرا "مش موقّع" وفرع التعارض ما كانش بيتوصل له أصلاً.
            if (str(record.get("role") or "").strip().lower() == "reviewer"
                    or record.get("reviewer") or record.get("dual_coverage")):
                declares = True
    except vr.VerdictError:
        declares = False
    if not declares:
        return (False, "a record is present but declares no independent review: comment "
                       "%s at %s - %s" % (newest.get("id"), newest.get("created_at"), reason))
    return (False, "a newer record contradicts the decision: comment %s at %s - %s"
            % (newest.get("id"), newest.get("created_at"), reason))


def write_decision(path, number, head_sha, result):
    """Write the verdict where the workflow's job checks can read it.

    One row is published, from the layer that decides. The other layer stays in
    the schema and stays readable - old records carry two and were merged on two
    - but it is not what the decision is made of any more.

    The gate used to publish the verdicts as check runs created through the
    API. A check run made that way is not counted by a required status check
    even when the name, the app and the head all match, so the verdicts never
    blocked anything. The workflow now runs one job per verdict and the job's
    own check carries the decision; this file is the hand-off between the job
    that decides and the jobs that report.
    """
    decision = {
        "pull_request": number,
        "head_sha": head_sha,
        "base_sha": result.get("base_sha"),
        "passed": bool(result["passed"]),
        # الطبقة اللي القرار اتحسب عليها، مكتوبة في الملف نفسه: اللي بيقرا
        # الملف ما يقدرش يستنتجها من إن فيه صف واحد بس.
        "decided_by": list(result.get("decided_by") or vr.DECIDING_LAYERS),
        # A block that could not be read is not a verdict, and it is not
        # nothing either: somebody wrote it and it was not counted. It travels
        # with the decision whatever the decision was, so a run that passed on
        # other records still names the attempt. Before this the note existed
        # only inside the reason of a layer that had already failed, which is
        # exactly the case where nobody needs to be told.
        "unreadable": list(result.get("problems") or []),
        # إشارات الوقت: مفتاح وعنوان خاصين، لأنها مش "مش مقروء" ومش رفض.
        "timing_signals": list(result.get("timing_signals") or []),
        # من نشر المراجعة اللي الريكورد بيتّكي عليها: الحقيقة دي بقت مقروءة من
        # `comments_by_id`، ومكانها القرار عشان اللي بيقرا بعدين يشوفها بدل ما
        # يفترض إن الحساب اللي كتب الريكورد هو اللي راجع.
        "citation_signals": list(result.get("citation_signals") or []),
        # اللي القرار شافه على الـhead. من غير السطور دي القرار بيقول «عدّى»
        # وما يقولش على أنهي مجموعة فحوص، واللي بيقرا بعدين ما يقدرش يعرف
        # إن كان فيه شارد لسه شغال وقتها.
        "checks": {
            "seen": int(result.get("checks_seen") or 0),
            "pending": list(result.get("pending_checks") or []),
            "failed": list(result.get("failed_checks") or []),
            "required": int((result.get("required_set") or {}).get("count") or 0),
        },
        "layers": {},
    }
    for layer in PUBLISHED_LAYERS:
        entry = result["layers"][layer]
        decision["layers"][layer] = {
            "check": CHECK_NAMES[layer],
            "passed": bool(entry["passed"]),
            "reason": entry["reason"],
            # الريكورد اللي اتحكم بيه، بالـid: القرار بيقول «مين قال» من غير
            # ما حد يستنتج الاختيار من ترتيب `issued_at` في كومنتات الـPR.
            "selected": entry.get("selected"),
            # نفس الحقيقة بالدور: اللي فاز واللي اتقرا وقبل الفلتر اتشال.
            "records": entry.get("records"),
        }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(decision, handle, indent=1, ensure_ascii=False)
    print("  decision written: %s" % path)
    return decision


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", default="",
                        help="path to the event payload JSON")
    parser.add_argument("--event-name", default="",
                        help="GITHUB_EVENT_NAME")
    parser.add_argument("--recheck", type=int, default=0,
                        help="merge time: re-read the records on this pull "
                             "request now and exit 0 only if they pass")
    parser.add_argument("--base", default="",
                        help="the base the merge expects, for --recheck")
    parser.add_argument("--repo", default="",
                        help="owner/name; the recheck falls back to GITHUB_REPOSITORY")
    parser.add_argument("--dry-run", action="store_true",
                        help="decide and print, post nothing")
    parser.add_argument("--decision", default="",
                        help="write the decision as JSON to this path "
                             "(used by the workflow's job checks)")
    parser.add_argument("--issuers", default=ISSUER_FILE)
    parser.add_argument("--pr", type=int,
                        help="pull request to evaluate, for workflow_dispatch")
    args = parser.parse_args(argv)

    if args.recheck:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("recheck: there is no token in the environment, so the records "
                  "cannot be read and the merge cannot go", file=sys.stderr)
            return 1
        api = Api(args.repo or os.environ.get("GITHUB_REPOSITORY") or "", token)
        if not api.repo:
            print("recheck: no repository was named", file=sys.stderr)
            return 1
        if args.base:
            tip = api.get("/repos/%s/git/ref/heads/main" % api.repo)["object"]["sha"]
            if tip != args.base:
                print("recheck: main is %s, not the %s this merge expected - the "
                      "composition changed, so nothing is merged" % (tip, args.base),
                      file=sys.stderr)
                return 1
        # الـhead اللي اتفحص بيتطبع قبل السبب، عشان مسار الدمج يبعت الدمج على
        # نفس الـhead بدل ما يبعته من غير sha - والفرق بين الاتنين نافذة بين
        # الفحص والـPUT، والدمج بيتعمل على اللي موجود وقت الـPUT.
        checked = (api.pull(args.recheck).get("head") or {}).get("sha") or ""
        print("head_sha=%s" % checked)
        ok, reason = recheck(api, args.recheck, read_issuers(args.issuers),
                             head_sha=checked or None)
        print("recheck: %s" % reason, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1

    if not args.event or not args.event_name:
        print("verdict_gate: --event and --event-name are required unless --recheck "
              "is used", file=sys.stderr)
        return 2

    with open(args.event, encoding="utf-8") as handle:
        event = json.load(handle)

    if args.event_name == "issue_comment" and not event.get("issue", {}).get(
            "pull_request"):
        print("not a pull request comment; nothing to gate")
        return 0

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    api = Api(args.repo, token)
    issuers = read_issuers(args.issuers)
    details = "https://github.com/%s/blob/%s/docs/review-chain.md" % (
        args.repo, os.environ.get("GITHUB_BASE_REF") or "main")

    if args.event_name == "merge_group":
        targets = merge_group_targets(api, event)
    elif args.event_name == "issue_comment":
        number = event["issue"]["number"]
        targets = [(number, api.pull(number)["head"]["sha"])]
    elif args.event_name in ("pull_request_target", "pull_request"):
        pull = event["pull_request"]
        targets = [(pull["number"], pull["head"]["sha"])]
    elif args.event_name == "workflow_dispatch":
        number = args.pr or (event.get("inputs") or {}).get("pr")
        if not number:
            raise ApiError("workflow_dispatch needs --pr or an inputs.pr")
        number = int(number)
        targets = [(number, api.pull(number)["head"]["sha"])]
    else:
        raise ApiError("unsupported event %r" % args.event_name)

    for number, head_sha in targets:
        result = collect(api, number, head_sha, issuers)
        print("PR #%s head %s -> %s" % (number, head_sha,
                                        "PASS" if result["passed"] else "BLOCKED"))
        for layer in PUBLISHED_LAYERS:
            entry = result["layers"][layer]
            print("  %-18s %-8s %s" % (CHECK_NAMES[layer],
                                       "pass" if entry["passed"] else "fail",
                                       entry["reason"]))
            # الريكورد اللي اتقرا في الطبقة دي، بالدور: الفايز واحد، واللي
            # اتشال بالفلتر لسه اتقرا - والاتنين بيتقالوا بالـid.
            records = entry.get("records") or {}
            print("  %-18s %-8s records: author %s, reviewer %s"
                  % (CHECK_NAMES[layer], "",
                     records.get("author"), records.get("reviewer")))
        for problem in result.get("problems") or []:
            print("  unreadable verdict block, not counted: %s" % problem)
        for signal in result.get("timing_signals") or []:
            print("  timing signal, for a person: %s" % signal)
        for signal in result.get("citation_signals") or []:
            print("  citation signal, for a person: %s" % signal)
        print("  %s" % independence_line(result))
        if args.decision:
            write_decision(args.decision, number, head_sha, result)
        if args.dry_run:
            print(summary_markdown(result, "code"))
        else:
            print("  decision only: the workflow reports it as the job check "
                  "%s" % CHECK_NAMES["code"])
    # Exit 0 either way: the check runs carry the decision, and a blocked pull
    # request is a red check, not a crashed workflow. A crash here would leave
    # a required check missing, which is a different and worse failure.
    #
    # ومفيش عدّاد فشل هنا عن قصد: كان بيتحسب وما بيتقراش، ولو خرجته اتعلقت
    # بعدد الفشل كان حكم محجوب بقى workflow واقع — وده اللي السطور اللي فوق
    # بتقول إنه أسوأ.
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ApiError as error:
        print("verdict gate could not reach a decision: %s" % error,
              file=sys.stderr)
        sys.exit(1)
