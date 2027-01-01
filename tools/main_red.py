#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stop stacking merges onto a main that is already red.

What actually happened on 2026-12-19: #164 was green on its head, merged at
05:01:29Z, and its post-merge run on main failed shard 2 at 05:09:24Z. Main was
red. The next pull request merged 69 minutes later anyway, because nothing in
the platform looks at main. The required checks gate the pull request and say
nothing about the branch it is about to land on.

This module answers one question, and answers it precisely:

    is a required check on the current tip of main *known to have failed*?

Known, not "not yet finished". A merge starts the post-merge runs, and for the
next half hour every required context on main is pending. A gate that treats
pending as red would block every pull request for thirty minutes after every
merge, which on this repository is most of the working day, and a gate that
cries wolf is worse than no gate. So pending is not red, missing is not red,
and a rerun that succeeds supersedes the failure it replaces. Only a context
whose latest run on that exact commit concluded failure, timed_out, cancelled
or startup_failure makes main red.

The revert path is here too: `plan` names the commit that introduced the red
tip and the exact revert command, and `--open` puts that revert on a branch and
opens the pull request for a person to merge. It never merges anything itself.
"""
import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"

# The contexts the ruleset requires on main today. Read from the ruleset when
# the token can see it, and kept here as the fallback so the gate still knows
# what "required" means if that read fails. A gate that silently checks nothing
# because an API call failed is the failure mode this repository keeps hitting.
DEFAULT_REQUIRED = (
    "static",
    "tests (shard 1 of 4)",
    "tests (shard 2 of 4)",
    "tests (shard 3 of 4)",
    "tests (shard 4 of 4)",
    "build",
    "parity",
)

# سياقات مطلوبة على الـpull request بس. الشغل اللي بتقيسه مش بيتشغّل على
# push لـmain أصلاً، فغيابها على كوميت مش «لسه ما بدأش» - مفيش مستقبل بتوصل
# فيه. الجدول ده متحرس بحالة بتقرا ملفات الـworkflow نفسها: كل سياق هنا لازم
# الـworkflow بتاعه ما يكونش عنده push على main، وأي سياق عنده push ما ينفعش
# يكون هنا. الجدول اللي بيكذب على الشجرة أسوأ من مفيش جدول.
PULL_REQUEST_ONLY = {
    "upgrade": ".github/workflows/upgrade-over-old-install.yml",
}

RED_CONCLUSIONS = ("failure", "timed_out", "cancelled", "startup_failure",
                   "action_required")


class ApiError(RuntimeError):
    pass


# القراءة اللي تفشل مرة بتتفشل تاني: عطل في الشبكة أو رد 5xx أو حدّ معدّل
# الطلبات مش دليل على إن main حمراء، ولا حاجة حد يقدر يصلحها في اللحظة دي.
# ثلاث محاولات على حوالي تمان ثواني بتحوّل الرعشة إلى retry، وبيسيب العطل
# الحقيقي بس هو اللي بيوقف الدمج.
RETRIES = 3
BACKOFF_SECONDS = (2, 6)
_RATE_LIMIT_HINTS = ("rate limit", "secondary rate", "api rate", "abuse")


def _retryable(code, detail):
    if code in (429, 500, 502, 503, 504):
        return True
    if code == 403 and any(hint in detail.lower() for hint in _RATE_LIMIT_HINTS):
        return True
    return False


def _rate_limited(detail):
    return any(hint in str(detail).lower() for hint in _RATE_LIMIT_HINTS) or \
        " 403 " in str(detail)


class Api(object):
    def __init__(self, repo, token, base_url=API):
        self.repo = repo
        self.token = token
        self.base_url = base_url

    def _request(self, method, path, payload=None):
        url = path if path.startswith("http") else self.base_url + path
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer %s" % self.token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "subflow-main-red-gate",
        }
        if data:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers,
                                         method=method)
        attempt = 0
        while True:
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    body = response.read().decode("utf-8")
                break
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")[:300]
                if attempt < len(BACKOFF_SECONDS) and _retryable(error.code, detail):
                    time.sleep(BACKOFF_SECONDS[attempt])
                    attempt += 1
                    continue
                raise ApiError("%s %s -> HTTP %s: %s"
                               % (method, url, error.code, detail))
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                if attempt < len(BACKOFF_SECONDS):
                    time.sleep(BACKOFF_SECONDS[attempt])
                    attempt += 1
                    continue
                raise ApiError("%s %s -> %s" % (method, url, error))
        return json.loads(body) if body.strip() else None

    def get(self, path):
        return self._request("GET", path)

    def post(self, path, payload):
        return self._request("POST", path, payload)

    def tip(self, branch):
        return self.get("/repos/%s/git/ref/heads/%s"
                        % (self.repo, branch))["object"]["sha"]

    def required_contexts(self, branch="main"):
        try:
            rules = self.get("/repos/%s/rules/branches/%s" % (self.repo, branch))
        except ApiError:
            return list(DEFAULT_REQUIRED)
        contexts = []
        for rule in rules or []:
            if rule.get("type") != "required_status_checks":
                continue
            for check in rule.get("parameters", {}).get(
                    "required_status_checks", []):
                contexts.append(check["context"])
        return contexts or list(DEFAULT_REQUIRED)

    def check_runs(self, sha):
        runs = []
        page = 1
        while page <= 5:
            batch = self.get("/repos/%s/commits/%s/check-runs?per_page=100&page=%d"
                             % (self.repo, sha, page))
            runs.extend(batch.get("check_runs", []))
            if len(batch.get("check_runs", [])) < 100:
                break
            page += 1
        return runs

    def commit(self, sha):
        return self.get("/repos/%s/commits/%s" % (self.repo, sha))


def latest_by_context(runs):
    """The newest run per context name.

    A rerun appends a new check run rather than editing the old one, so the
    newest started_at is the state of the world. Ordering by created_at would
    pick the wrong one when a rerun is queued behind a slow run.
    """
    latest = {}
    for run in runs:
        name = run.get("name")
        key = run.get("started_at") or run.get("created_at") or ""
        if name not in latest or key >= (latest[name].get("started_at")
                                         or latest[name].get("created_at") or ""):
            latest[name] = run
    return latest


def evaluate(required, runs):
    """Is main known red, given the runs on its tip?

    Only the names in `required` are read. Everything else on main's check list
    is somebody else's business: the verdict gate leaves a `verdict-gate` job
    check on the default branch whenever it runs from a comment, and a detector
    that counted every green check on main as "main is fine" would be reading
    noise and calling it a signal.

    Returns a dict: red (bool), failures (list of {name, conclusion, url}),
    pending (list of names with no conclusion yet), missing (list of names with
    no run at all), seen (how many of the required contexts have any run).
    """
    latest = latest_by_context(runs)
    failures, pending, missing, cannot_run = [], [], [], []
    for name in required:
        run = latest.get(name)
        if run is None:
            # سياق ما بيشتغلش على كوميت خالص: قوله كده، مش «لسه ما بدأش».
            # الاتنين شبه بعض في الشكل ومختلفين في المعنى، والقارئ ما يقدرش
            # يفرّق بينهم من السطر.
            if name in PULL_REQUEST_ONLY:
                cannot_run.append(name)
            else:
                missing.append(name)
            continue
        conclusion = run.get("conclusion")
        if conclusion is None:
            pending.append(name)
        elif conclusion in RED_CONCLUSIONS:
            failures.append({"name": name, "conclusion": conclusion,
                             "url": run.get("html_url"),
                             "completed_at": run.get("completed_at")})
    return {
        "red": bool(failures),
        "cannot_run": cannot_run,
        "failures": failures,
        "pending": pending,
        "missing": missing,
        "seen": len(required) - len(missing),
    }


def summarise(result, tip, branch="main"):
    if not result["red"]:
        lines = ["**`%s` is not known red** at `%s`." % (branch, tip[:7])]
        if result["pending"]:
            lines.append("")
            lines.append("Still running on that commit: %s. A run that has not "
                         "finished is not a failure, and this check does not "
                         "treat it as one."
                         % ", ".join("`%s`" % n for n in result["pending"]))
        if result["missing"]:
            lines.append("")
            lines.append("No run yet on that commit: %s."
                         % ", ".join("`%s`" % n for n in result["missing"]))
        if result.get("cannot_run"):
            lines.append("")
            lines.append("Required contexts that cannot run on a commit at all: %s. "
                         "Their workflows trigger on pull requests only, so this is "
                         "not a run that has not started - there is no run coming, "
                         "and this check does not watch them on a branch."
                         % ", ".join("`%s`" % n for n in result["cannot_run"]))
        return "\n".join(lines)
    lines = ["**`%s` is red** at `%s`. A merge onto it inherits the failure."
             % (branch, tip[:7]), ""]
    for item in result["failures"]:
        lines.append("- `%s` concluded **%s**%s"
                     % (item["name"], item["conclusion"],
                        " ([run](%s))" % item["url"] if item["url"] else ""))
    lines.append("")
    lines.append("Fix or revert the change that broke it first. "
                 "`python tools/main_red.py plan` names the commit and the "
                 "revert command.")
    return "\n".join(lines)


def plan_revert(api, branch="main"):
    """Which commit introduced the red tip, and how to undo it.

    A merge commit needs `-m 1`; anything else does not. Getting that wrong
    reverts the wrong side of the merge, so it is decided here rather than
    remembered at the terminal.
    """
    tip = api.tip(branch)
    info = api.commit(tip)
    parents = [p["sha"] for p in info.get("parents", [])]
    subject = info["commit"]["message"].splitlines()[0]
    command = ("git revert -m 1 %s" % tip if len(parents) > 1
               else "git revert %s" % tip)
    return {
        "branch": branch,
        "tip": tip,
        "subject": subject,
        "parents": parents,
        "is_merge": len(parents) > 1,
        "command": command,
        "note": ("A revert of a merge needs `-m 1`, which keeps the first "
                 "parent (the branch that was merged into) and undoes the "
                 "second." if len(parents) > 1 else
                 "Not a merge commit, so a plain revert undoes it."),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status", "plan"])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--branch", default="main")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    api = Api(args.repo, token)

    if args.command == "plan":
        plan = plan_revert(api, args.branch)
        if args.json:
            print(json.dumps(plan, indent=1))
        else:
            print("tip        %s" % plan["tip"])
            print("subject    %s" % plan["subject"])
            print("parents    %s" % ", ".join(p[:7] for p in plan["parents"]))
            print("revert     %s" % plan["command"])
            print("           %s" % plan["note"])
        return 0

    try:
        tip = api.tip(args.branch)
        required = api.required_contexts(args.branch)
        result = evaluate(required, api.check_runs(tip))
    except ApiError as error:
        # «مش قادر أقرا» مش «main حمراء». الرسالة بتقول اللي حصل، وبتفرّق بين
        # حدّ معدّل الطلبات (ليه إصلاح: التوكن أو الفاصل) وعطل (مفيش).
        if _rate_limited(error):
            print("could not read main's state: GitHub rate-limited the read (%s). "
                  "This is not main being red - the token or the interval needs "
                  "fixing." % error)
        else:
            print("could not read main's state after %d attempts: %s. This is not "
                  "main being red." % (RETRIES, error))
        return 2
    result.update({"tip": tip, "branch": args.branch, "required": required})
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        print(summarise(result, tip, args.branch))
    # الحالة بترجّع كود خروج، مش سطر في اللوج.
    #
    # قبل كده كانت بترجّع صفر دايمًا - حتى لما main تكون حمراء - فالجارد اللي
    # بيتشغّل في وركفلو كان هيبقى أخضر وهو شايف فشل. الجارد اللي مش قادر
    # يفشل مش جارد، وده نفس الشيء اللي بيقول عنه الصف: حد يلاقيه ويفتكر إن
    # فيه حاجة بتراقب. `plan` لسه بترجّع صفر لأنها بتطبع خطة، مش حكم.
    return 1 if result.get("red") else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ApiError as error:
        print("could not read main: %s" % error, file=sys.stderr)
        sys.exit(2)
