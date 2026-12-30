# -*- coding: utf-8 -*-
"""الاحتياطي لازم يكون موجود في اليوم اللي الأساسي فيه واقع.

العيب: الأساسي (gyan.dev) ردّ 503 في 30 ديسمبر، والاحتياطي ردّ 404 - لأن
أرشيفات BtbN بتتشال لما يطلع أرشيف أحدث، فالرابط اللي كان مثبّت بالبصمة بيشاور
على بايتات مابقتش موجودة. الملف ده بيسأل السؤال اللي اليوم ده طرحه: هل رابط
الاحتياطي رابط حاجة بتفضل؟ وهل كل وركفلو بينزّل ffmpeg بيقول نفس الرابط
ونفس البصمة اللي المانيفست بيقولهم؟
"""
import io
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import check_release  # noqa: E402

MANIFEST = os.path.join(HERE, "ffmpeg.json")
WORKFLOWS = (
    ".github/workflows/build-windows.yml",
    ".github/workflows/preview-pane.yml",
    ".github/workflows/windows-qt-tests.yml",
)

# الرابط اللي كان في الشجرة وردّ 404 في 30 ديسمبر.
PRUNED = ("https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/"
          "autobuild-2026-12-16-13-58/ffmpeg-n9.1-53-gc00b149001-win64-gpl-9.1.zip")


def manifest():
    with io.open(MANIFEST, encoding="utf-8") as handle:
        return json.load(handle)


class TheFallbackExists(unittest.TestCase):
    def test_the_fallback_url_is_a_dated_release_asset(self):
        url = str((manifest().get("fallback") or {}).get("url", ""))
        self.assertTrue(url.startswith("https://"), "the fallback has no url: %r" % (url,))
        self.assertEqual([], check_release.fallback_url_problems(url),
                         "the fallback points at bytes that will not exist when it is "
                         "needed: %s" % url)

    def test_a_pruned_autobuild_url_is_refused(self):
        problems = check_release.fallback_url_problems(PRUNED)
        self.assertTrue(problems,
                        "the rule accepts the autobuild url that answered 404 on "
                        "30 December, so nothing would notice the next one")
        self.assertIn("autobuild", problems[0])

    def test_every_workflow_that_downloads_ffmpeg_pins_the_manifest_fallback(self):
        fallback = manifest().get("fallback") or {}
        url, sha = str(fallback.get("url", "")), str(fallback.get("sha256", ""))
        for relative in WORKFLOWS:
            path = os.path.join(HERE, relative)
            with io.open(path, encoding="utf-8") as handle:
                text = handle.read()
            if "FFMPEG_FALLBACK_URL" not in text:
                continue
            self.assertIn(url, text,
                          "%s downloads a different fallback than ffmpeg.json names" % relative)
            self.assertIn(sha, text,
                          "%s carries a different fallback hash than ffmpeg.json" % relative)
            self.assertIsNone(re.search(r"autobuild-", text),
                              "%s still points at a pruned autobuild asset" % relative)


if __name__ == "__main__":
    unittest.main()
