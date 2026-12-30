#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ask whether the pinned FFmpeg bytes still exist, and say which case it is.

The manifest, the workflows and the hash can all describe an artifact
correctly while the artifact is gone: on 30 December the primary answered 503
and the fallback answered 404, because that builder prunes its autobuild tags
when a newer one lands. Every check that day was green, and the first thing to
find out was a build, at the moment someone was trying to ship.

A hash proves what the bytes are, never that they are there. This asks the one
question the hash cannot, at the moment a job that needs the bytes is already
downloading them - the shape chosen on 30 December, because a fetch behind a
job that already pays for the download costs a run that was going to fetch
anyway, and a scheduled red that nobody is pointed at is how a gate gets muted.

It does not refuse the build by itself. A dead primary with a live fallback is
not a failure, and the step that calls this keeps its own fallback order; what
changes is that the failure says which case it is - the bytes were deleted,
the host was down, or nothing answered at all - instead of "download failed".
"""
import sys
import urllib.error
import urllib.request

PRESENT = "present"
GONE = "gone"
UNAVAILABLE = "unavailable"
UNREACHABLE = "unreachable"

# 404 and 410 are the answer for bytes that were deleted or a path that no
# longer resolves. Everything else that is not 200 is a host that did not
# answer for the artifact - a different case, and a different sentence.
GONE_STATUSES = (404, 410)


def classify(status):
    """The case a status code names. None means nothing answered at all."""
    if status is None:
        return UNREACHABLE
    if status == 200:
        return PRESENT
    if status in GONE_STATUSES:
        return GONE
    return UNAVAILABLE


def sentence(url, case, status=None):
    """One line, in the words the person reading the failed build needs."""
    if case == PRESENT:
        return "ffmpeg asset: %s is present" % url
    if case == GONE:
        return ("ffmpeg asset: %s is gone - the bytes no longer exist at this URL (%s). "
                "The pinned hash still describes them, and nothing that reads the manifest "
                "can tell: update the URL and its hash together, and keep ffmpeg.json in "
                "step." % (url, status))
    if case == UNAVAILABLE:
        return ("ffmpeg asset: %s did not answer for the artifact (%s) - the host is down or "
                "refusing, which is not the same as bytes that were deleted. The fallback is "
                "the source to use." % (url, status))
    return ("ffmpeg asset: %s could not be reached at all - no status came back. That is a "
            "network or host failure here, not evidence about the artifact." % url)


def probe(url, opener=None):
    """(case, status) for one URL. Never raises: a failed probe is a case."""
    request = urllib.request.Request(str(url or ""), method="HEAD")
    try:
        with (opener or urllib.request.urlopen)(request, timeout=60) as response:
            return classify(getattr(response, "status", None) or response.getcode()), \
                (getattr(response, "status", None) or response.getcode())
    except urllib.error.HTTPError as error:
        return classify(error.code), error.code
    except Exception:
        return UNREACHABLE, None


def main(argv):
    url = ""
    report_only = "--report-only" in argv
    for index, item in enumerate(argv):
        if item == "--url" and index + 1 < len(argv):
            url = argv[index + 1]
    if not url:
        print("ffmpeg asset: no --url given, so nothing could be asked.")
        return 2
    case, status = probe(url)
    print(sentence(url, case, status))
    if report_only:
        # اللي بينادي من خطوة: السطر هو المطلوب، والخروج بكود غير صفري بيخلّي
        # الخطوة نفسها تفشل. GitHub بيحوّل آخر $LASTEXITCODE لنتيجة الخطوة،
        # فالنداء من غير العلم ده كان بيحوّل 503 من المضيف لفشل في الخطوة اللي
        # نجحت - حصل فعلًا في شظية 1 على #837.
        return 0
    if case == PRESENT:
        return 0
    if case == GONE:
        return 3
    return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
