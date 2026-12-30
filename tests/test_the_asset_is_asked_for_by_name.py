# -*- coding: utf-8 -*-
"""البايتات المثبّتة: الهاش بيقول هي إيه، ومفيش حاجة بتقول إنها لسه موجودة.

في 30 ديسمبر المصدر الأساسي رد 503 والبديل رد 404 - صاحب البناء ده بيمسح
وسوم الـautobuild لما وسم أحدث ينزل - والمانيفست والـworkflows والهاش كانوا
كلهم لسه بيوصفوا الملف صح. أول حاجة اكتشفت كانت بناء، في اللحظة اللي حد بيحاول
ينشر فيها.

الشكل اللي اتقرر في نفس اليوم: السؤال بيتسأل في خطوة بتنزّل الملف أصلًا، لأن
الخطوة دي بتدفع تمن التنزيل في كل الأحوال، والفحص المجدول اللي بيحمر في تاب
محدش متوجّه له هو الطريقة اللي البوّابة بتتسكّت بيها. فالخطوة بتسأل، وبتسمّي
الحالة: البايتات اتمسحت، ولا المضيف واقع، ولا مفيش رد خالص - والتلاتة مختلفين،
والهاش بيعرف يفرّق بينهم ولا لأ.

الحالتين هنا: التصنيف نفسه (كل حالة وردّها)، وكل خطوة فيها `Get-Pinned` لازم
تكون بتسأل - فنسخة خامسة من الخطوة ما تدخلش من غير السؤال ده.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ffmpeg_asset as asset  # noqa: E402

WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
URL = "https://example.invalid/ffmpeg-9.1-essentials_build.zip"


def raises(error):
    def opener(request, timeout=None):
        raise error
    return opener


def answers(status):
    class Response(object):
        def __init__(self):
            self.status = status

        def getcode(self):
            return self.status

        def __enter__(self):
            return self

        def __exit__(self, *rest):
            return False
    return lambda request, timeout=None: Response()


class TheAnswerIsClassified(unittest.TestCase):
    def test_a_two_hundred_is_present(self):
        self.assertEqual(asset.PRESENT, asset.classify(200))

    def test_the_two_statuses_for_bytes_that_were_deleted_are_gone(self):
        self.assertEqual(asset.GONE, asset.classify(404))
        self.assertEqual(asset.GONE, asset.classify(410))

    def test_anything_else_the_host_answers_is_not_the_same_case(self):
        self.assertEqual(asset.UNAVAILABLE, asset.classify(503))
        self.assertEqual(asset.UNAVAILABLE, asset.classify(403))
        self.assertEqual(asset.UNAVAILABLE, asset.classify(302))

    def test_no_answer_at_all_is_its_own_case(self):
        self.assertEqual(asset.UNREACHABLE, asset.classify(None))


class TheProbeNeverRaises(unittest.TestCase):
    def test_a_missing_artifact_comes_back_as_gone(self):
        import urllib.error
        case, status = asset.probe(URL, opener=raises(urllib.error.HTTPError(URL, 404, "gone", {}, None)))
        self.assertEqual((asset.GONE, 404), (case, status))

    def test_a_down_host_comes_back_as_unavailable(self):
        import urllib.error
        case, status = asset.probe(URL, opener=raises(urllib.error.HTTPError(URL, 503, "down", {}, None)))
        self.assertEqual((asset.UNAVAILABLE, 503), (case, status))

    def test_a_network_failure_comes_back_as_unreachable(self):
        case, status = asset.probe(URL, opener=raises(OSError("no route")))
        self.assertEqual((asset.UNREACHABLE, None), (case, status))

    def test_a_live_artifact_comes_back_as_present(self):
        case, status = asset.probe(URL, opener=answers(200))
        self.assertEqual((asset.PRESENT, 200), (case, status))


class TheSentenceSaysWhichCaseItIs(unittest.TestCase):
    def test_gone_says_the_bytes_no_longer_exist_and_names_the_url(self):
        text = asset.sentence(URL, asset.GONE, 404)
        self.assertIn("no longer exist", text)
        self.assertIn(URL, text)

    def test_unavailable_does_not_claim_the_bytes_were_deleted(self):
        text = asset.sentence(URL, asset.UNAVAILABLE, 503)
        self.assertIn("not the same as bytes that were deleted", text)

    def test_unreachable_does_not_claim_anything_about_the_artifact(self):
        text = asset.sentence(URL, asset.UNREACHABLE, None)
        self.assertIn("not evidence about the artifact", text)


class EveryDownloadStepAsks(unittest.TestCase):
    """النسخة الخامسة من خطوة التنزيل ما تدخلش من غير السؤال."""

    def test_every_workflow_that_downloads_asks_whether_the_bytes_exist(self):
        missing = []
        for name in sorted(os.listdir(WORKFLOWS)):
            if not name.endswith((".yml", ".yaml")):
                continue
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                text = handle.read()
            if "function Get-Pinned" not in text:
                continue
            if "tools/ffmpeg_asset.py --url" not in text:
                missing.append(name)
        self.assertEqual([], missing,
                         "these workflows download the pinned artifact and never ask whether it "
                         "still exists, so a deleted URL reaches a build as 'download failed':\n"
                         + "\n".join(missing))


if __name__ == "__main__":
    unittest.main()
