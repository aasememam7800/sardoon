#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""الـinterpreter متثبّت على patch واحد، وسنّه بيتقاس.

`python-version: '3.11'` مش تثبيت: setup-python بيجيب أحدث patch موجود، فالاختبارات
اللي بتقرر دمج النهاردة بتشتغل على patch، والشهر الجاي على واحد تاني. اتشاف ده
بالفعل: نفس الاختبار بيرفض حالتين على 3.11.10 وواحدة على 3.11.18.

الحارس هنا بيقول حاجتين:
- كل `python-version` في الـworkflows لازم يكون major.minor.patch، وكلهم متفقين.
- الـpatch المثبّت ما يبقاش ورا اللي python.org بتنشره بأكتر من عدد الإصدارات
  المسموح، لأن تثبيت بيتقادم بصمت هو نفس العيب بشكل تاني.

**واللي ما يتقريش ما بيتقالش عنه «تمام».** لو قايمة إصدارات python.org ما اتقرتش،
الأداة بترجع فشل وبقول «سنّ التثبيت مش معروف» - مش نجاح. تثبيت محدش عارف هو
ورا ولا لأ هو تثبيت متقادم في أحسن الأحوال.
"""
import argparse
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
PATTERN = re.compile(r"python-version:\s*['\"]?([^'\"\s#]+)['\"]?")
FULL = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
RELEASE = "https://www.python.org/downloads/release/python-%s/"


def pins(folder=None):
    """(اسم الملف، القيمة) لكل python-version في الـworkflows."""
    folder = Path(folder or WORKFLOWS)
    found = []
    for path in sorted(list(folder.glob("*.yml")) + list(folder.glob("*.yaml"))):
        text = path.read_text(encoding="utf-8")
        for match in PATTERN.finditer(text):
            found.append((path.name, match.group(1)))
    return found


def problems(entries):
    """اللي يخلي التثبيت مش تثبيت: شكل مش كامل، أو أكتر من إصدار."""
    found = []
    for name, value in entries:
        if not FULL.match(value):
            found.append("%s asks for %r, which is not a full major.minor.patch"
                         % (name, value))
    values = sorted({value for _name, value in entries if FULL.match(value)})
    if len(values) > 1:
        found.append("the workflows ask for more than one interpreter: %s"
                     % ", ".join(values))
    return found


def release_exists(version, fetch):
    """True/False لو python.org جاوبت، None لو السؤال نفسه ما اتقراش."""
    try:
        return bool(fetch(RELEASE % version.replace(".", "")))
    except Exception:
        return None


def newest_patch(version, fetch, ceiling=12):
    """أحدث patch لنفس الـminor عند python.org، أو (None، السبب)."""
    major, minor, patch = (int(part) for part in FULL.match(version).groups())
    newest = patch
    for step in range(1, ceiling + 1):
        candidate = "%d.%d.%d" % (major, minor, patch + step)
        exists = release_exists(candidate, fetch)
        if exists is None:
            return None, ("the release list could not be read while asking about %s"
                          % candidate)
        if not exists:
            break
        newest = patch + step
    return newest, ""


def http_ok(url):
    request = urllib.request.Request(url, method="GET",
                                     headers={"User-Agent": "subflow-pin-check"})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return answer.status == 200
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def check(fetch=None, max_behind=3, folder=None):
    """(رمز الخروج، السطور اللي تتطبع)."""
    entries = pins(folder)
    if not entries:
        return 1, ["no workflow asks for a Python version, so there is no pin to check"]
    found = problems(entries)
    if found:
        return 1, found
    value = entries[0][1]
    newest, why = newest_patch(value, fetch or http_ok)
    if newest is None:
        return 1, ["%s - the pin's age is unknown, and an unmeasured pin is not a "
                   "current one" % why]
    major, minor, patch = (int(part) for part in FULL.match(value).groups())
    latest = "%d.%d.%d" % (major, minor, newest)
    if newest - patch > max_behind:
        return 1, ["the workflows pin %s and python.org has %s: %d releases behind, "
                   "more than the %d allowed" % (value, latest, newest - patch, max_behind)]
    return 0, ["the workflows pin %s in %d place(s); python.org has %s"
               % (value, len(entries), latest)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    # مفيش وضع تاني: الأداة بتعمل حاجة واحدة، و`--check` كانت بتتقري وما بتتقراش،
    # وراية ميتة على حارس بتتقري كوضع مش موجود. الوضع الجديد يتضاف مع الكود
    # اللي بينفّذه، مش قبله.
    parser.add_argument("--max-behind", type=int, default=3,
                        help="how many patch releases behind python.org is allowed")
    args = parser.parse_args(argv)
    code, lines = check(max_behind=args.max_behind)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
