# -*- coding: utf-8 -*-
"""The release notes must tell a 4.0.0 install how it can reach the next release.

The in-app update check in 4.0.0 compares the repository address before it reads
the asset name, so once the repository is renamed that check can never offer a
newer release, and no shim in the tree reaches a copy that is already installed.
The one route left is a person downloading the new version by hand, which is why
the notes have to say so before any release is published after the rename.
"""
import io
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTES = os.path.join(ROOT, "docs", "release-notes.md")


def bullets():
    with io.open(NOTES, encoding="utf-8") as handle:
        return [line.strip() for line in handle.read().splitlines() if line.startswith("- ")]


class TheReleaseNotesTell400UsersHowToUpdate(unittest.TestCase):
    def test_a_bullet_names_4_0_0_and_says_to_download_by_hand(self):
        found = [b for b in bullets() if "4.0.0" in b and "by hand" in b]
        self.assertTrue(found, "no bullet tells a 4.0.0 install to download the new version by hand: %r" % bullets())

    def test_the_bullet_says_the_in_app_check_will_not_offer_it(self):
        found = [b for b in bullets() if "4.0.0" in b and "by hand" in b]
        self.assertTrue(found, "the 4.0.0 bullet is missing")
        self.assertTrue(any("update check" in b for b in found),
                        "the 4.0.0 bullet does not say the in-app update check will not offer the release: %r" % found)


if __name__ == "__main__":
    unittest.main()
