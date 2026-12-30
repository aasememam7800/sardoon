# -*- coding: utf-8 -*-
import json
import os
import shutil
import tempfile
import unittest

import check_release

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class LicenseGateTests(unittest.TestCase):
    def test_repo_passes_license_gate(self):
        self.assertEqual(check_release.license_problems(ROOT), [])

    def test_ffmpeg_manifest_pinned(self):
        with open(os.path.join(ROOT, "ffmpeg.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["version"], "9.1")
        self.assertEqual(len(manifest["sha256"]), 64)
        self.assertIn("LICENSE", manifest["ship_files"])

    def test_the_manifest_and_the_workflow_pin_the_same_hashes(self):
        """هاش في المانيفست وهاش تاني في الـworkflow = بناء مش زي الورق."""
        with open(os.path.join(ROOT, "ffmpeg.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(len(manifest["fallback"]["sha256"]), 64)
        self.assertTrue(manifest["fallback"]["url"].startswith("https://"))
        self.assertNotEqual(manifest["fallback"]["sha256"], manifest["sha256"],
                            "the fallback is a different build, not the same bytes")
        self.assertEqual(check_release.license_problems(ROOT), [])

    def test_a_drifted_workflow_hash_fails_the_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("ffmpeg.json", "THIRD_PARTY_LICENSES.md", "subflow.spec",
                        "Sardoon.spec", "build_exe.bat",
                        os.path.join("licenses", "README.md"),
                        os.path.join("licenses", "GPL-3.0.txt"),
                        os.path.join("licenses", "LGPL-3.0.txt"),
                        os.path.join("licenses", "Apache-2.0.txt")):
                dst = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(os.path.join(ROOT, rel), dst)
            workflow_rel = os.path.join(".github", "workflows", "build-windows.yml")
            with open(os.path.join(ROOT, workflow_rel), encoding="utf-8") as fh:
                body = fh.read()
            # البصمة بتتقرا من المانيفست مش مكتوبة هنا: البصمة الثابتة في الحالة
            # بتخلي الحالة تنجح وهي مش بتغيّر حاجة لما المانيفست يتحدّث.
            with open(os.path.join(ROOT, "ffmpeg.json"), encoding="utf-8") as fh:
                pinned = json.load(fh)["fallback"]["sha256"]
            drifted = body.replace(pinned, "0" * 64)
            self.assertNotEqual(drifted, body,
                                "the workflow does not carry the manifest's fallback hash, "
                                "so this case could not tell a drift from an unchanged file")
            body = drifted
            dst = os.path.join(tmp, workflow_rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(body)
            problems = check_release.license_problems(tmp)
            self.assertTrue(any("FFMPEG_FALLBACK_SHA256 differs" in p for p in problems),
                            problems)

    def test_missing_license_text_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("ffmpeg.json", "THIRD_PARTY_LICENSES.md", "subflow.spec",
                        "Sardoon.spec", "build_exe.bat",
                        os.path.join(".github", "workflows", "build-windows.yml"),
                        os.path.join("licenses", "README.md"),
                        os.path.join("licenses", "LGPL-3.0.txt"),
                        os.path.join("licenses", "Apache-2.0.txt")):
                dst = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(os.path.join(ROOT, rel), dst)
            problems = check_release.license_problems(tmp)
            self.assertTrue(any("GPL-3.0" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
