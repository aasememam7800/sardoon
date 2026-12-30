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
import shutil
import sys
import tempfile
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

# إصدار BtbN اللي اسمه latest: موجود، وبيتبدّل في مكانه، فبصمة ثابتة عليه بتموت.
ROLLING = ("https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/"
           "latest/ffmpeg-master-latest-win64-gpl.zip")

# الملفات اللي license_problems بيقراها، لحد ما يوصل لسطر المانيفست.
GATE_FILES = ("ffmpeg.json", "THIRD_PARTY_LICENSES.md", "subflow.spec", "Sardoon.spec",
              "build_exe.bat", os.path.join("licenses", "README.md"),
              os.path.join("licenses", "GPL-3.0.txt"), os.path.join("licenses", "LGPL-3.0.txt"),
              os.path.join("licenses", "Apache-2.0.txt"),
              os.path.join(".github", "workflows", "build-windows.yml"))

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

    def test_a_rolling_latest_tag_is_refused(self):
        problems = check_release.fallback_url_problems(ROLLING)
        self.assertTrue(problems,
                        "a rolling 'latest' asset is accepted, so the next bump can pin a url "
                        "whose bytes are replaced in place")
        self.assertIn("latest", problems[0])

    def test_the_gate_itself_refuses_a_pruned_url(self):
        """القاعدة موجودة مش كفاية: لازم البوابة تكون بتناديها.

        الحالة دي بتشيل السطر اللي بيوصل القاعدة بالبوابة، فلو النداء اتشال
        بترجع حمرا - عكس الحالة اللي بتسأل الدالة لوحدها وبتفضل خضرا.
        """
        root = tempfile.mkdtemp(prefix="fallback-gate-")
        self.addCleanup(shutil.rmtree, root, True)
        for relative in GATE_FILES:
            source = os.path.join(HERE, relative)
            target = os.path.join(root, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy(source, target)
        manifest_path = os.path.join(root, "ffmpeg.json")
        with io.open(manifest_path, encoding="utf-8") as handle:
            broken = json.load(handle)
        broken["fallback"]["url"] = PRUNED
        with io.open(manifest_path, "w", encoding="utf-8") as handle:
            json.dump(broken, handle)
        problems = check_release.license_problems(root)
        # الرسالة نفسها هي اللي بتتأكد، مش كلمة «autobuild»: مقارنة المانيفست
        # بالوركفلو بتحكي عن اختلاف الرابط وبتذكر الـURL، فحالة بتدور على الكلمة
        # دي بتعدّي حتى لو القاعدة نفسها مش متوصّلة بالبوابة.
        self.assertTrue(any("pruned autobuild tag" in problem for problem in problems),
                        "the gate does not report a pruned fallback url as pruned, so the "
                        "rule is available and not enforced: %r" % (problems,))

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
