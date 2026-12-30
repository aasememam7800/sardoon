# -*- coding: utf-8 -*-
"""المزيل بيتشغّل، مش بس قايمته بتتقرا.

صف 13: ثمانية عشر حالة بتقيس القايمة اللي المزيل بيكتبها، والريجستري اللي
بيمسحه، والـbatch اللي بينشئه - ومفيش واحدة فيهم بتشغّل `unins000.exe`. الحالة
اللي بتعدّي على قايمة صح ومزيل عمره ما اشتغّل بتقول إن التنزيل بيتشال وهو مش
بيتشال، وده الفرق اللي الصف كله عنه.

الحالة هنا بتقرا الـworkflow اللي بيشغّل التنزيل الحقيقي: خطوة بتشغّل المزيل
اللي المنتج حطّه على الجهاز، وبعدها بتقرا الجهاز - الفولدر، الاختصارات، مفتاح
إزالة التثبيت، ومجلد البيانات. وبتفشل لو الخطوة اتشالت: الاختبار بيقيس وجود
الفحص مش وجود ملف.
"""
import os
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "upgrade-over-old-install.yml")

# مفتاح إزالة التثبيت اللي المثبّت بيكتبه: الـAppId من installer_qt.iss.
UNINSTALL_KEY = "{9C1B4A2E-5D7F-4E3B-8A61-2F0C7D5B1E44}_is1"


def runs():
    """نصوص كل خطوة في الـworkflow، عشان الحالة تقرا اللي بيتنفّذ فعلًا."""
    with open(WORKFLOW, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    texts = []
    for job in (data.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            texts.append(step.get("run") or "")
    return texts


def uninstaller_step():
    """الخطوة اللي بتشغّل المزيل، أو None لو اتشالت.

    بالاسم مش بأول خطوة فيها `unins000.exe`: الـworkflow فيه خطوة تانية بتنادي
    المزيل - التنضيف اللي بيشيل نسخة قديمة قبل ما يبدأ - فاختيار «أول واحدة»
    كان بيقيس خطوة تانية ويقول إن الفحص موجود وهو مش موجود.
    """
    with open(WORKFLOW, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    for job in (data.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            if "uninstaller removes what it installed" in (step.get("name") or "").lower():
                return step.get("run") or ""
    return None


class TheUninstallerIsRunAndNotJustListed(unittest.TestCase):

    def test_the_workflow_runs_the_installed_uninstaller(self):
        text = uninstaller_step()
        self.assertIsNotNone(
            text,
            "no step in %s runs the installed unins000.exe: the eighteen cases "
            "assert the uninstaller's list, and nothing runs the uninstaller"
            % os.path.relpath(WORKFLOW, ROOT))

    def test_it_reads_the_machine_after_the_uninstall_rather_than_assuming(self):
        text = uninstaller_step() or ""
        for surface in ("Test-Path $root", "Sardoon 4.lnk", UNINSTALL_KEY):
            self.assertIn(
                surface, text,
                "the uninstaller step does not check %r after the uninstall, so a "
                "file left behind passes" % surface)

    def test_it_checks_the_persons_data_survives(self):
        text = uninstaller_step() or ""
        self.assertIn("settings.json", text,
                      "the step does not put a file in the data folder before the "
                      "uninstall, so an empty or missing folder passes the check")
        self.assertIn("removed the person's data", text,
                      "the step never asserts that the data folder survived")

    def test_it_uses_the_folder_the_install_is_actually_in(self):
        text = uninstaller_step() or ""
        self.assertIn(
            "$root = $env:INSTALLED_DIR", text,
            "the step does not take the install folder from INSTALLED_DIR: this "
            "job upgrades in place, so the product sits wherever the old install "
            "put it, and a hardcoded folder makes the step fail before it runs "
            "anything (it did, on 30 December)")

    def test_an_empty_recording_fails_the_step(self):
        text = uninstaller_step() or ""
        self.assertIn(
            "$present.Count -eq 0", text,
            "the step does not refuse an empty shortcut recording, so a machine "
            "that never had a shortcut passes that half of the check")
        self.assertIn(
            "the uninstall entry is not there before the uninstall", text,
            "the step does not require the uninstall entry to exist before the "
            "uninstall, so a machine that never had one passes that half too")

    def test_a_leftover_fails_the_job(self):
        text = uninstaller_step() or ""
        self.assertIn("exit 1", text,
                      "the uninstaller step cannot fail the job, so it reports a "
                      "pass whatever the machine looks like afterwards")

    def test_it_does_not_remove_what_it_then_asserts_is_gone(self):
        text = uninstaller_step() or ""
        self.assertNotIn(
            "Remove-Item", text,
            "the step deletes something it then asserts is gone, so a Setup that "
            "stopped removing it would still pass")


if __name__ == "__main__":
    unittest.main()
