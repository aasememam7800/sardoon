# -*- coding: utf-8 -*-
"""الخلاصة بتعرض أحدث نسخة، مش أحدث إصدار اتنشر.

`/releases/latest` في GitHub بيرد بأحدث إصدار *اتعمل*، مش بأعلى رقم نسخة. يعني
هوتفيكس لخط قديم اتنشر بعد ما نسخة أحدث طلعت هو اللي كل مستخدم بيتعرض له:
اللي على 4.0.0 بياخد هوتفيكس 4.0.1 وعمره ما يشوف 4.1.0، واللي على 4.1.0
بيتقاله مفيش تحديث - إجابة صح لسبب غلط، وده اللي بيخلي العيب ما يبانش كشكوى.

الحالات هنا بتمسك الاختيار نفسه: إصدارين في رد واحد، والهوتفيكس معمول بعد
النسخة الأحدث، وكل فحص لكل إصدار موجود النهارده لسه بيشتغل على اللي الاختيار
بيسلّمه - عشان الاختيار ما يبقاش بابًا يعدّي منه إصدار من غير فحص.
"""
import hashlib
import json
import unittest

import subflow_update as su

INSTALLER = b"MZ fake installer data for testing only"
EARLIER = "2026-12-20T10:00:00Z"
LATER = "2026-12-27T10:00:00Z"


def release(version, created_at, **changes):
    """إصدار زي ما الـAPI بيرجّعه، بالتواريخ عشان الترتيب يبان في الحالة."""
    tag = "v" + version
    name = su.ASSET_NAME % version
    data = {
        "tag_name": tag,
        "created_at": created_at,
        "draft": False,
        "prerelease": False,
        "assets": [{
            "name": name,
            "state": "uploaded",
            "size": len(INSTALLER),
            "browser_download_url": "https://github.com/%s/releases/download/%s/%s"
                                    % (su.GH_REPO, tag, name),
            "digest": "sha256:" + hashlib.sha256(INSTALLER).hexdigest(),
        }],
    }
    data.update(changes)
    return data


def feed(*releases):
    return json.dumps(list(releases))


class TheFeedOffersTheNewestVersion(unittest.TestCase):
    def test_a_hotfix_published_later_is_not_what_everyone_is_offered(self):
        raw = feed(release("4.1.0", EARLIER), release("4.0.1", LATER))
        chosen = su.pick_release(raw, "4.0.0")
        self.assertNotEqual(chosen, "", "the feed offered nothing while 4.1.0 was in it")
        self.assertEqual(su.parse_release(chosen, "4.0.0").version, "4.1.0",
                         "the later-created hotfix was offered in place of the newer version")

    def test_a_user_already_on_the_newer_version_is_not_offered_the_hotfix(self):
        raw = feed(release("4.1.0", EARLIER), release("4.0.1", LATER))
        self.assertEqual(su.pick_release(raw, "4.1.0"), "",
                         "a user ahead of the hotfix was offered it as an update")

    def test_a_higher_draft_or_prerelease_is_skipped(self):
        for flag in ("draft", "prerelease"):
            with self.subTest(flag=flag):
                raw = feed(release("4.1.0", EARLIER),
                           release("4.2.0", LATER, **{flag: True}))
                self.assertEqual(su.parse_release(su.pick_release(raw, "4.0.0"), "4.0.0").version,
                                 "4.1.0", "a %s was offered as an update" % flag)

    def test_an_empty_feed_offers_nothing(self):
        self.assertEqual(su.pick_release("[]", "4.0.0"), "")

    def test_a_feed_of_older_releases_offers_nothing(self):
        raw = feed(release("4.0.1", LATER), release("3.9.9", EARLIER))
        self.assertEqual(su.pick_release(raw, "4.1.0"), "")

    def test_every_per_release_check_still_runs_on_the_chosen_release(self):
        chosen = su.pick_release(feed(release("4.1.0", EARLIER), release("4.0.1", LATER)), "4.0.0")
        update = su.parse_release(chosen, "4.0.0")
        self.assertEqual(update.name, "Sardoon_Setup_v4.1.0.exe")
        self.assertEqual(update.size, len(INSTALLER))
        self.assertEqual(update.sha256, hashlib.sha256(INSTALLER).hexdigest())

    def test_a_chosen_release_whose_installer_is_not_the_one_it_names_is_refused(self):
        # 4.1.0's tag, but the installer attached to it is 4.0.0's. The selection
        # must hand it over and the per-release check must refuse it - a selection
        # that quietly dropped it would answer "no update" about a broken release.
        broken = release("4.1.0", EARLIER)
        broken["assets"][0]["name"] = su.ASSET_NAME % "4.0.0"
        chosen = su.pick_release(feed(broken, release("4.0.1", LATER)), "4.0.0")
        self.assertNotEqual(chosen, "", "the selection dropped the release before it was checked")
        with self.assertRaises(su.UpdateError):
            su.parse_release(chosen, "4.0.0")

    def test_a_feed_that_is_not_a_list_is_refused(self):
        for bad in ("{}", "not json", '"v4.1.0"', "null"):
            with self.subTest(bad=bad), self.assertRaises(su.UpdateError):
                su.pick_release(bad, "4.0.0")

    def test_a_feed_larger_than_the_list_limit_is_refused(self):
        self.assertGreater(su.FEED_LIST_LIMIT, su.FEED_LIMIT,
                           "a list of releases does not fit in the single-release limit")
        with self.assertRaises(su.UpdateError):
            su.pick_release("[" + " " * su.FEED_LIST_LIMIT + "]", "4.0.0")

    def test_the_feed_is_the_list_endpoint_and_not_the_latest_one(self):
        self.assertNotIn("/releases/latest", su.FEED_URL,
                         "the feed is the endpoint that answers by created date, not by version")
        self.assertIn("/releases?", su.FEED_URL)
        self.assertIn("per_page=", su.FEED_URL)


if __name__ == "__main__":
    unittest.main()
