# -*- coding: utf-8 -*-
"""الترقية بتتجرّب من الإصدار اللي نزل فعلًا، وبتشتغل على كل تغيير.

عيبين في ملف واحد:
1. `paths:` كانت بتخلي الوظيفة تغيب بالظبط عن التغييرات اللي بتكسر الترقية -
   نهج، مفتاح ريجستري، خطوة تلمس مجلد البيانات. وفحص بيغيب ما ينفعش يبقى
   مطلوب: مطلوب + غايب = كل دمج ما بيلمسش المسارات دي بيتقفل.
2. الـ"قبل" كان بيتبني من كوميت مثبت، واللي بيحدد الشكل هو **الإصدار المنشور**:
   البايتات اللي الشخص بينزّلها، متأكدين منها بالهاش اللي جيت هَب بيسجّله.

والأصل اللي كان بيتنزّل مابقاش موجود: صاحب المستودع مسح الإصدار `v4.0.0` في
1 يناير 2027. الشكل بقى إن الـ"قبل" هو نفس الشجرة مبنية من التاج، والتاج
ما بيتغيّرش. اللي لسه بيتأكد في الملف ده: التاج بالاسم، والبايتات اللي البناء
سجّل، والنسخة القديمة اللي بتتسطّب، وإن الملف بيقول للحاجة الوحيدة اللي
مابقاش ينفع يتأكد منها - إن البايتات هي نفس بايتات الأصل الممسوح، وده مستحيل
لأن Inno بتختم وقت الترجمة جوه الملف.
"""
import os
import re
import unittest
import brand

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "upgrade-over-old-install.yml")


def text():
    with open(WORKFLOW, encoding="utf-8") as handle:
        return handle.read()


def header():
    """الملف قبل `on:` - اللي بيقول للقاري إيه اللي الجوب بيعمله."""
    return text().split("\non:", 1)[0]


def steps():
    """(name, script) لكل خطوة في الملف، بالترتيب."""
    pattern = re.compile(r"^      - name: (?P<name>.+?)\n(?P<body>(?:        .*\n|\n)*)", re.M)
    found = []
    for match in pattern.finditer(text()):
        script = "\n".join(line for line in match.group("body").splitlines() if line.strip())
        found.append((match.group("name").strip(), script))
    return found


class UpgradeUsesTheShippedRelease(unittest.TestCase):
    def test_the_job_runs_on_every_pull_request(self):
        body = text()
        on_block = body.split("on:", 1)[1].split("permissions:", 1)[0]
        self.assertIn("pull_request:", on_block)
        self.assertNotIn("paths:", on_block,
                         "the upgrade job is path-filtered again: it will be absent from "
                         "the changes that break an upgrade, and a check that can be absent "
                         "cannot be required")

    def test_the_before_install_is_the_published_release(self):
        """الـ"قبل" هو الإصدار المنشور، والتاج اللي اتبنى منه هو اللي بيتسحب بالاسم.

        الإصدار نفسه مابقاش موجود، فالشكل بقى: اخرج التاج `v4.0.0` بالاسم
        وابني منه. التاج ما بيتحركش، فهو نفس الكوميت اللي الأصل اتبنى منه -
        واللي بيتأكد هنا إن الخروج بالتاج بالاسم، مش بالـbase ومش بفرع بيتحرك.
        """
        by_name = dict(steps())
        checkout = by_name.get("Check out the old tag", "")
        self.assertIn("ref: v4.0.0", checkout,
                      "the before-install does not check the release tag out by name")
        self.assertNotIn("github.event.pull_request.base.sha", text(),
                         "the before-install is the pull request's base again: a base that "
                         "already carries the rename builds the after-state and every "
                         "assertion below compares it with itself")
        self.assertNotIn("git worktree add --detach base", text(),
                         "the old version is built from the base commit again")
        self.assertNotIn("releases/download", text(),
                         "the job downloads a release again: the owner deleted that release on "
                         "1 January 2027, and a job that fetches it back tests an artifact "
                         "nobody can obtain")

    def test_the_release_asset_is_checked_by_its_hash(self):
        """البايتات لسه بتتأكد، واللي بيتأكد هو اللي البناء سجّله بنفسه.

        الكاش هو اللي بيوصل للرن اللي بعده، فالثقة فيه هي اللي بتتحرس: البناء
        بيكتب هاش الملف اللي طلعه، والخطوة اللي بعدها بتقارن الملف بالهاش قبل
        ما حد يثبته - وبتشتغل في الحالتين، دفيء الكاش أو بارد. خطوة بتقارن
        بس لما الكاش يضرب مش بتأكد حاجة في الرن اللي بيبني.
        """
        by_name = dict(steps())
        build = by_name.get("Build the old installer from the tag", "")
        self.assertIn("BUILT-SHA256.txt", build,
                      "the old build no longer records the hash of what it produced")
        verify = by_name.get("The old installer is the build this job upgrades over", "")
        self.assertIn("BUILT-SHA256.txt", verify,
                      "nothing reads the hash the old build recorded")
        self.assertIn("Get-FileHash", verify)
        self.assertIn("$actual -ne $recorded", verify,
                      "the hash is read but nothing compares the installer against it")
        self.assertNotIn("steps.old-cache.outputs.cache-hit", verify,
                         "the hash is only checked on one of the two paths: a cache hit is "
                         "exactly the case where nothing was built here and the bytes came "
                         "from somewhere else")

    def test_the_cache_key_carries_the_lock_that_builds_what_it_caches(self):
        """مفتاح الكاش بيعتمد على القفل، مش على اسم.

        الكاش بيحفظ البناء القديم، والبناء القديم بيتثبت من قفل التاج. مفتاح
        ثابت زي `old-installer-v4.0.0-built-from-tag` بيحفظ أول إجابة للأبد:
        على `ad5bbdaf` كان البناء المحفوظ من رن اتعمل قبل ما القفل موجود، فخطوة
        التثبيت بالقفل كانت `skipped` في كل رن أخضر - يعني الأخضر ماكانش بيقول
        حاجة عن القفل. مفتاح فيه بصمة الملف بيخلّي أي تعديل في القفل يبقى miss
        والتثبيت بيتشغّل، بدل ما يتجاهله في السكوت.
        """
        by_name = dict(steps())
        cache = by_name.get("Restore the old installer if this tag has been built before", "")
        lock = "requirements-old-v4.0.0-win-py311.txt"
        self.assertIn("hashFiles('%s'" % lock, cache,
                      "the cache key does not depend on the lock it caches, so a lock edit is "
                      "never installed and the old answer is kept for ever")
        self.assertIn(".github/workflows/upgrade-over-old-install.yml", cache,
                      "the cache key does not depend on the recipe that builds what it caches, "
                      "so a change to the build is served the old installer")
        build = by_name.get("Build the old installer from the tag", "")
        self.assertIn(lock, build,
                      "the step the cache guards does not install from the lock the key hashes")
        self.assertNotIn("old-installer-v4.0.0-built-from-tag", text(),
                         "the flat key is back: it pins a build made before the lock existed")

    def test_the_before_asset_is_still_the_old_product(self):
        """اللي بيتنسخ وبيتقرا اسمه اسم المنتج القديم - في السطور اللي بتنفّذ، مش في تعبير نمطي.

        الاسم كان بيتأكد من نص الملف كله، وسطر واحد كفاية إنه يعدّي: التعبير
        `-notmatch 'SubFlow4_Setup_v4\.0\.0\.exe$'` بيحمل الاسم جوه نص، والتعبير
        نفسه مش هو الملف اللي بيتنسخ ولا اللي بيتقرا. جرّبها حد: بدّل اسم الملف
        في كل سطر بينفّذ وسيب التعبير، والملف كله كان بيفضل أخضر. اللي بيتأكد
        هنا السطور اللي بتنسخ الملف للكاش وبتاخد هاشه، لأن دول اللي لو اتسمّوا
        باسم تاني الجوب بيدوّر على ملف مش موجود.
        """
        by_name = dict(steps())
        build = by_name.get("Build the old installer from the tag", "")
        self.assertIn("Copy-Item 'dist\\SubFlow4_Setup_v4.0.0.exe' ..\\old-installer\\", build,
                      "the old build copies a file that is not the pre-rename product's "
                      "installer, so the job would upgrade the product with itself")
        self.assertIn("Get-FileHash '..\\old-installer\\SubFlow4_Setup_v4.0.0.exe'", build,
                      "the hash the job records is not the hash of the pre-rename product's "
                      "installer")
        verify = by_name.get("The old installer is the build this job upgrades over", "")
        self.assertIn("$asset = 'old-installer\\SubFlow4_Setup_v4.0.0.exe'", verify,
                      "the step that installs the old build names a different file than the "
                      "one the build produced")

    def test_the_installer_removes_the_previous_internals(self):
        """الترقية بتمسح مجلد البناء الداخلي القديم قبل ما تنسخ الجديد.

        اتشاف على ترقية حقيقية من v4.0.0: httpcore2 وhttpx2 فضلوا في _internal
        بعد الترقية بـdist-info بتاعتهم، والتطبيق بيستورد من مجلد نصه من نسختين.
        """
        iss = os.path.join(ROOT, "installer_qt.iss")
        with open(iss, encoding="utf-8") as handle:
            body = handle.read()
        # من أول السطر: تعليق بينادي على القسم مش هو القسم.
        header = re.search(r"^\[InstallDelete\]", body, re.M)
        self.assertIsNotNone(header, "no [InstallDelete] section")
        rest = body[header.end():]
        end = re.search(r"^\[", rest, re.M)
        section = rest[:end.start()] if end else rest
        self.assertIn('Type: filesandordirs; Name: "{app}\\_internal"', section,
                      "the installer no longer clears _internal before copying, so a "
                      "package the previous build shipped outlives the upgrade")

    def test_the_header_says_which_release_it_upgrades_from(self):
        """الملف بيقول من أنهي إصدار بيرقّي، وليه البايتات مابقاش ينفع تتقارن.

        القاري اللي بيشوف `v4.0.0` مكتوب في الملف من غير سبب هيفتكره تاريخ
        مختار. واللي بيسأل ليه مفيش مقارنة بالهاش القديم لازم يلاقي الجواب في
        الملف: Inno بتختم وقت الترجمة جوه المثبّت، فإعادة بناء نفس الشجرة
        بتطلع ملف تاني.
        """
        top = header()
        self.assertIn("the only shipped release", top,
                      "the file no longer says that v4.0.0 is the only shipped release, so "
                      "a reader would take the pin for a chosen history")
        self.assertIn("deleted on the owner's instruction", top,
                      "the file no longer says why the release is not the thing being "
                      "downloaded")
        self.assertIn("Inno stamps the compile", top,
                      "the file no longer states why the deleted asset's bytes cannot be "
                      "compared with a rebuild of the same tree")


if __name__ == "__main__":
    unittest.main()
