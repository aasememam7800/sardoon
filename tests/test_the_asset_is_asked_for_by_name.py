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

الحالتين هنا: التصنيف نفسه (كل حالة وردّها)، وإن أي workflow بينزّل نفس الملف
المثبّت لازم يسأل - مش أي workflow فيه الدالة المنسوخة. الفرق مش شكلي: حالة
بتحمّل بـcurl نفس الـURL ما كانش فيه `Get-Pinned` خالص، فحارس بيقرا اسم الدالة
كان بيسيبها تعدي وهي بتنزّل نفس البايتات.
"""
import json
import os
import re
import sys
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ffmpeg_asset as asset  # noqa: E402

WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
MANIFEST = os.path.join(ROOT, "ffmpeg.json")
URL = "https://example.invalid/ffmpeg-9.1-essentials_build.zip"


def pinned_urls():
    """الروابط المثبّتة زي ما المانيفست بيقولها - مش زي ما الـworkflow بيفتكرها."""
    with open(MANIFEST, encoding="utf-8") as handle:
        data = json.load(handle)
    urls = [str(data.get("url") or ""),
            str((data.get("fallback") or {}).get("url") or "")]
    return [url for url in urls if url]


DOWNLOAD_VERBS = ("Invoke-WebRequest", "curl ", "wget ")


EXECUTABLE = ("run", "env", "with")

BLOCK_COMMENT = re.compile(r"<#.*?#>", re.S)


def cut_comment(line, escapes=True):
    """السطر من غير تعليقه، والـ`#` اللي جوّه نص مش تعليق.

    القطع عند أول `#` بيقطع كمان اللي جوّه علامات تنصيص، فسطر فيه
    `Write-Host "step #2"; python tools/ffmpeg_asset.py --url ...` كان بيخسر
    النداء اللي بعده - فشل في الحارس، وهو أسوأ من الإنذار الكاذب اللي كنا
    بنصلحه. الاقتباس بيتتبَّع، والـ`` ` `` في PowerShell بيهرّب اللي بعده.
    """
    quote = ""
    index = 0
    while index < len(line):
        char = line[index]
        if quote:
            if escapes and char == "`":
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in ("'", '"'):
            quote = char
        elif char == "#":
            return line[:index]
        index += 1
    return line


def without_comments(script):
    """بلوك `run` من غير تعليقاته: `#` لآخر السطر، و`<# ... #>` بتاع PowerShell.

    الخطوات دي pwsh، والتعليق فيها بيتكتب بالشكلين. البحث في النص من غير
    تشيلهم بيخلّي سطر تعليق فوق تحميل يعدّي كأنه النداء نفسه - نفس الغلط اللي
    الحارس ده اتكتب عشانه، مرة جوّه البلوك بدل بره.
    """
    script = BLOCK_COMMENT.sub("", script)
    return "\n".join(cut_comment(line) for line in script.splitlines())


def executable_text(text):
    """اللي الـworkflow بينفّذه: بلوكات `run` وقيم `env`/`with`، مش نصه كله.

    البحث في النص كله كان بيخلّي ذكر الأداة في تعليق أو في اسم خطوة يعدّي
    كأنه تنفيذ، والصف بيدّعي إن الخطوة بتسأل. المطابقة هنا على المحتوى اللي
    بيتنفّذ، أو القيمة اللي بتتبعت له - مش على أي حاجة مكتوبة في الملف.
    """
    try:
        document = yaml.safe_load(text) or {}
    except Exception:
        # مش قادر يتقري: النص كله، والاختبار اللي بعده بيقول إن ده الاحتياط
        return text
    if not isinstance(document, (dict, list)):
        # مستند مفيهوش هيكل (سطر واحد مش YAML): مفيش بلوكات نفّذ نقراها
        return text
    found = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in EXECUTABLE:
                    if isinstance(value, str):
                        found.append(without_comments(value) if key == "run" else value)
                    elif isinstance(value, dict):
                        found.extend(str(item) for item in value.values())
                    elif isinstance(value, list):
                        found.extend(str(item) for item in value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(document)
    return "\n".join(found)


def downloads_the_artifact(text):
    """بينزّل الملف المثبّت؟ المانيفست هو الحكم، والدالة إشارة تانية مش الوحيدة.

    الشكل الخامس اللي عدّى: خطوة بتقرا `ffmpeg.json` وقت التشغيل وبتحمّل اللي
    فيه، فمافيهاش لا اسم الدالة ولا اسم المتغير ولا الـURL مكتوب. اللي بيفرّق
    إنها بتقرا المانيفست وبتنزّل - مش إزاي بتنزّل.
    """
    executable = executable_text(text)
    if "function Get-Pinned" in executable:
        return True
    if "FFMPEG_FALLBACK_URL" in executable or "FFMPEG_URL" in executable:
        return True
    if any(url in executable for url in pinned_urls()):
        return True
    return "ffmpeg.json" in executable and any(verb in executable for verb in DOWNLOAD_VERBS)


def asks(text):
    return "tools/ffmpeg_asset.py --url" in executable_text(text)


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


CURL_FIXTURE = """name: a workflow that downloads the same bytes another way
jobs:
  build:
    steps:
      - name: Fetch ffmpeg
        run: |
          curl -L "%s" -o ffmpeg.zip
""" % "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip"


class EveryDownloadStepAsks(unittest.TestCase):
    """أي workflow بينزّل نفس الملف المثبّت لازم يسأل، مش بس اللي فيه الدالة."""

    def test_every_workflow_that_downloads_asks_whether_the_bytes_exist(self):
        missing = []
        for name in sorted(os.listdir(WORKFLOWS)):
            if not name.endswith((".yml", ".yaml")):
                continue
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                text = handle.read()
            if not downloads_the_artifact(text):
                continue
            if not asks(text):
                missing.append(name)
        self.assertEqual([], missing,
                         "these workflows download the pinned artifact and never ask whether it "
                         "still exists, so a deleted URL reaches a build as 'download failed':\n"
                         + "\n".join(missing))

    def test_a_workflow_that_fetches_the_pinned_url_without_the_function_is_caught(self):
        """الحالة اللي عدّت: نفس الـURL بـcurl، ومفيش `Get-Pinned` خالص."""
        self.assertTrue(downloads_the_artifact(CURL_FIXTURE),
                        "a workflow fetching the pinned URL with curl was not recognised as a "
                        "download site, so the guard reads the function's name instead of the "
                        "artifact")
        self.assertFalse(asks(CURL_FIXTURE))

    def test_the_pinned_urls_come_from_the_manifest(self):
        urls = pinned_urls()
        self.assertEqual(2, len(urls), "the manifest does not name two pinned URLs")
        for url in urls:
            self.assertTrue(url.startswith("https://"), url)

    def test_a_mention_in_a_comment_or_a_step_name_does_not_count_as_asking(self):
        """الحالة اللي عدّت: الأداة مكتوبة، والخطوة مش بتناديها."""
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      # tools/ffmpeg_asset.py --url is the check we should call here\n"
                "      - name: tools/ffmpeg_asset.py --url\n"
                "        run: |\n"
                "          Invoke-WebRequest -Uri $env:FFMPEG_URL -OutFile ffmpeg.zip\n")
        self.assertTrue(downloads_the_artifact(text),
                        "a workflow downloading the pinned URL was not recognised")
        self.assertFalse(asks(text),
                         "a mention of the tool in a comment and a step name was counted as the "
                         "step asking, which is the claim the row makes and the text cannot hold")

    def test_a_comment_inside_a_run_block_is_not_the_step_asking(self):
        """التعليق جوّه البلوك: السطر بيسمّي الأداة، والخطوة بتحمّل بس."""
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - run: |\n"
                "          # tools/ffmpeg_asset.py --url $env:FFMPEG_URL should be called here\n"
                "          Invoke-WebRequest -Uri $env:FFMPEG_URL -OutFile ffmpeg.zip\n")
        self.assertTrue(downloads_the_artifact(text))
        self.assertFalse(asks(text),
                         "a comment line inside the run block was counted as the step calling the "
                         "tool, so the row's sentence is false inside the block it describes")

    def test_a_hash_inside_a_quoted_string_does_not_take_the_call_after_it(self):
        """اللي اتقاس: `#` جوّه نص، وبعده على نفس السطر نداء حقيقي."""
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - run: |\n"
                '          Write-Host "step #2 of the build"; python tools/ffmpeg_asset.py --url $env:FFMPEG_URL\n')
        self.assertTrue(asks(text),
                        "a # inside a quoted string cut the line before the call that followed it, "
                        "which is a false negative in the guard rather than a false positive")

    def test_a_hash_in_a_single_quoted_string_is_not_a_comment_either(self):
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - run: |\n"
                "          Write-Host 'see #3'; python tools/ffmpeg_asset.py --url $env:FFMPEG_URL\n")
        self.assertTrue(asks(text), "a # inside single quotes was read as a comment")

    def test_an_escaped_quote_does_not_end_the_string_and_lose_the_call(self):
        """اللي اتقاس: اقتباس مهرَّب قبل `#`، فالشرطة اللي بعده مش تعليق.

        والتأكيد التاني هو المهم: نفس السطر من غير قاعدة التهريب بيتقطع
        وبيضيّع النداء - يعني القاعدة دي هي اللي بتحرس، مش سطر في الكود.
        """
        line = ('Write-Host "say `" # x"; '
                "python tools/ffmpeg_asset.py --url $env:FFMPEG_URL")
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - run: |\n"
                "          " + line + "\n")
        self.assertTrue(asks(text),
                        "an escaped quote ended the string, the # after it was read as a comment, "
                        "and the call on the same line was lost")
        self.assertNotIn("ffmpeg_asset", cut_comment(line, escapes=False),
                         "the escape rule is not what keeps the call: the line truncates the same "
                         "way without it, so the rule is unheld")

    def test_a_powershell_block_comment_is_not_the_step_asking(self):
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - run: |\n"
                "          <#\n"
                "          tools/ffmpeg_asset.py --url $env:FFMPEG_URL\n"
                "          #>\n"
                "          Invoke-WebRequest -Uri $env:FFMPEG_URL -OutFile ffmpeg.zip\n")
        self.assertFalse(asks(text),
                         "a PowerShell block comment was counted as the step calling the tool")

    def test_a_call_after_a_comment_on_the_same_line_still_counts(self):
        text = ("jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - run: |\n"
                "          Invoke-WebRequest -Uri $env:FFMPEG_URL -OutFile ffmpeg.zip\n"
                "          python tools/ffmpeg_asset.py --url $env:FFMPEG_URL  # which case it is\n")
        self.assertTrue(asks(text),
                        "stripping the comment took the call that sits before it on the same line")

    def test_a_workflow_that_cannot_be_read_falls_back_to_its_whole_text(self):
        """الاحتياط: ملف مش YAML بيتقري كله، ومش بيتحوّل لصمت."""
        text = "this: is: not: yaml\n  tools/ffmpeg_asset.py --url $env:FFMPEG_URL\n"
        self.assertTrue(asks(text), "an unreadable workflow was treated as asking nothing")

    def test_the_real_files_ask_in_their_run_blocks(self):
        for name in ("build-windows.yml", "preview-pane.yml",
                     "windows-qt-tests.yml", "upgrade-over-old-install.yml"):
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertTrue(asks(text), "%s does not ask in its executable content" % name)

    def test_a_step_that_reads_the_manifest_at_runtime_is_a_download_site(self):
        """الشكل اللي عدّى فعلاً: المانيفست بيتقري وقت التشغيل، والتحميل جواه."""
        text = ("$manifest = Get-Content ffmpeg.json -Raw | ConvertFrom-Json\n"
                "Invoke-WebRequest -Uri $manifest.url -OutFile ffmpeg.zip\n")
        self.assertTrue(downloads_the_artifact(text),
                        "a step that reads the manifest at runtime and downloads what it names was "
                        "not recognised as a download site, which is the shape that got past the "
                        "function-name guard")
        self.assertFalse(asks(text))

    def test_reading_the_manifest_without_downloading_is_not_a_download_site(self):
        text = "$manifest = Get-Content ffmpeg.json -Raw | ConvertFrom-Json\nWrite-Host $manifest.version\n"
        self.assertFalse(downloads_the_artifact(text),
                         "a step that only reads the manifest was counted as a download site")

    def test_the_function_alone_is_still_a_signal(self):
        self.assertTrue(downloads_the_artifact("function Get-Pinned([string]$Url) { }"),
                        "a copy of the download step that carries no URL of its own stopped "
                        "counting as a download site")


class TheCallCannotFailTheStep(unittest.TestCase):
    """النداء من خطوة: السطر هو المطلوب، وكود الخروج مش من حقّه يفشّل الخطوة."""

    def run_main(self, case_name, argv):
        saved = asset.probe
        asset.probe = lambda url, opener=None: (case_name, 503 if case_name != asset.PRESENT else 200)
        self.addCleanup(setattr, asset, "probe", saved)
        return asset.main(argv)

    def test_a_dead_url_exits_zero_when_the_caller_asked_for_the_report_only(self):
        code = self.run_main(asset.UNAVAILABLE, ["--url", URL, "--report-only"])
        self.assertEqual(0, code,
                         "a step that only wanted the sentence was failed by the exit code, which "
                         "is what happened on shard 1 of #837: GitHub turns the last native exit "
                         "code into the step's result")

    def test_the_exit_codes_are_still_there_for_a_caller_that_reads_them(self):
        self.assertEqual(3, self.run_main(asset.GONE, ["--url", URL]))
        self.assertEqual(4, self.run_main(asset.UNAVAILABLE, ["--url", URL]))
        self.assertEqual(0, self.run_main(asset.PRESENT, ["--url", URL]))

    def test_every_step_that_asks_asks_for_the_report_only(self):
        missing = []
        for name in sorted(os.listdir(WORKFLOWS)):
            if not name.endswith((".yml", ".yaml")):
                continue
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
                text = handle.read()
            for line in executable_text(text).splitlines():
                if "tools/ffmpeg_asset.py --url" in line and "--report-only" not in line:
                    missing.append("%s: %s" % (name, line.strip()[:80]))
        self.assertEqual([], missing,
                         "these calls can fail a step whose download succeeded, because GitHub "
                         "turns the last native exit code into the step's result:\n" + "\n".join(missing))


if __name__ == "__main__":
    unittest.main()
