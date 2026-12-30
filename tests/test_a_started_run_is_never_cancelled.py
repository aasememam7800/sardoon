# -*- coding: utf-8 -*-
"""الشيك المطلوب ما بيتلغيش: الرن اللي بدأ بيسيب شيكاته حمرا على الـhead.

الغلط: `build-windows.yml` و`capability-parity.yml` و`upgrade-over-old-install.yml`
كانوا بيلغوا رنهم الجاري لما يتدفع head جديد في نفس المجموعة. الرن الملغي بيسيب
الشيكات اللي كتبها، والشيكات دي بتفضل حمرا في رن أحدث ومفيش أخضر بعده بيمسحها -
فالدفعة التانية بتخلي الـhead مستحيل يعدي بدل ما تسرّعه.

السياسة، وهي أضيق من «كل الـworkflows»: **الشيك المطلوب ما بيتلغيش أبدًا**،
والـworkflow اللي مابيكتبش شيك مطلوب لسه مسموح له يلغي، لأن ده بيوفّر وقت
الـrunner ومابيكلّفش حد قياس. الحالتين هنا بتقروا `.github/ruleset-baseline.json`
مع ملفات الـworkflows، فـworkflow جديد بيكتب شيك مطلوب وياخد إلغاء بيتحمر من غير
ما حد يفتكر يضيفه لقايمة.
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
BASELINE = os.path.join(ROOT, ".github", "ruleset-baseline.json")

CANCEL = re.compile(r"^\s*cancel-in-progress\s*:\s*(?P<value>.+?)\s*$")
NAME = re.compile(r"^\s{2,}name\s*:\s*(?P<value>.+?)\s*$")
JOB_ID = re.compile(r"^  (?P<value>[A-Za-z0-9_-]+):\s*$")


def workflow_files():
    return sorted(name for name in os.listdir(WORKFLOWS) if name.endswith((".yml", ".yaml")))


def read(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as handle:
        return handle.read()


def cancel_values(text):
    out = []
    for line in text.splitlines():
        match = CANCEL.match(line)
        if match:
            out.append(match.group("value").strip().strip('"\''))
    return out


def check_names(text):
    """أسماء الشيكات اللي الـworkflow بيكتبها: اسم الوظيفة أو الـid بتاعها."""
    found = []
    for line in text.splitlines():
        match = NAME.match(line) or JOB_ID.match(line)
        if match:
            found.append(match.group("value").strip().strip('"\''))
    return found


def pattern_for(name):
    """النمط اللي بيطابق اسم شيك، و`${{ ... }}` بتتحول لـ`.+` (المصفوفة)."""
    parts = re.split(r"\$\{\{.*?\}\}", name)
    return re.compile("^" + ".+".join(re.escape(part) for part in parts) + "$")


class AStartedRunIsNeverCancelled(unittest.TestCase):
    def required_contexts(self):
        with open(BASELINE, encoding="utf-8") as handle:
            required = json.load(handle).get("contexts") or []
        self.assertTrue(required, "the ruleset baseline lists no required contexts")
        return required

    def test_a_new_workflow_that_publishes_a_required_context_and_cancels_is_caught(self):
        """العدد مش رقم ثابت: أي workflow بياخد إلغاء وبيعمل شيك مطلوب بيتحمر."""
        required = self.required_contexts()
        offenders = []
        for name in workflow_files():
            text = read(name)
            if all(value in ("false", "False") for value in cancel_values(text)):
                continue
            published = [item for item in check_names(text)
                         if any(pattern_for(item).match(context) for context in required)]
            if published:
                offenders.append("%s cancels and publishes %s" % (name, ", ".join(sorted(set(published)))))
        self.assertEqual([], offenders,
                         "these workflows cancel their own in-flight runs while publishing a "
                         "required context, so a push can leave a required check red on the head "
                         "with nothing to clear it:\n" + "\n".join(offenders))

    def test_every_required_context_comes_from_a_workflow_that_never_cancels(self):
        """والشيكات المطلوبة تحديدًا: كل واحد بيتكتب من workflow ما بيلغيش."""
        required = self.required_contexts()
        uncancelled = {name: read(name) for name in workflow_files()
                       if all(value in ("false", "False") for value in cancel_values(read(name)))}
        missing = [context for context in required
                   if not any(pattern_for(item).match(context)
                              for text in uncancelled.values() for item in check_names(text))]
        self.assertEqual([], missing,
                         "these required contexts are not published by any workflow that leaves a "
                         "started run alone, so a cancel can leave them red with nothing to clear "
                         "them:\n" + "\n".join(missing))


class TheAcousticMatrixStartsOnItsOwn(unittest.TestCase):
    """رأس بيلمس مسار الصوت لازم يشغّل المصفوفة، مش يستنى حد يفتكر.

    المصفوفة كانت بتشتغل بالجدولة وبالطلب اليدوي بس، فالرأس اللي بيغيّر
    `video_clean.py` أو حالة الديموكس كان بيوصل للدمج والمصفوفة ما اشتغلتش
    عليه ولا مرة - والحالة اللي اتكتبت عشان تقيس الحارس ما اتشغلتش. الـtrigger
    على `pull_request` بيسيب نتيجة على الرأس نفسه.

    الأرجل دي مش شيكات مطلوبة، والـruleset ما اتغيّرش، **بس الرجل الحمرا على
    رأس pull request بتفشّل `verdict/code`**: بوابة الحكم بتقرا كل فحص على
    الرأس ما عدا تشغيلاتها هي، وأي فحص خلص بغير success/neutral/skipped
    بيتحسب فشل - مطلوب أو لأ. ورجل اتخطّت ما بتمنعش حاجة، وبتسيب الرأس غير
    مقاس. يعني الفحص بيمنع عن قصد، واللي بيوقفه هو حساب البوابة مش قايمة
    الشيكات المطلوبة.
    """

    def test_nothing_in_the_matrix_excludes_a_pull_request(self):
        """الـtrigger لوحده مش كفاية: شرط على الوظيفة بيمنعها من غير ما حد يشوف.

        `if: github.event_name != 'pull_request'` على الوظيفة بيسيب نص الـtrigger
        زي ما هو وكل مسار زي ما هو، والمصفوفة ما بتشتغلش على أي رأس - والحالة
        اللي بتقرا النص فضلت خضرا وهي الشرط ده موجود. اللي بيتقاس هنا الحاجة
        اللي بتفرق: الوظيفة نفسها، وخطواتها، ما فيهاش شرط بيستثني الـpull_request.
        """
        import yaml
        with open(os.path.join(WORKFLOWS, "asr-no-speech.yml"), encoding="utf-8") as handle:
            document = yaml.safe_load(handle)
        triggers = document.get("on") or document.get(True) or {}
        self.assertIn("pull_request", triggers,
                      "the workflow has no pull_request trigger to gate")
        jobs = document.get("jobs") or {}
        self.assertTrue(jobs, "the workflow has no jobs")
        offenders = []
        for job_id, job in jobs.items():
            condition = str((job or {}).get("if") or "")
            if "event_name" in condition:
                offenders.append("%s: if: %s" % (job_id, condition.strip()))
            for index, step in enumerate((job or {}).get("steps") or []):
                condition = str((step or {}).get("if") or "")
                if "event_name" in condition:
                    offenders.append("%s step %d: if: %s" % (job_id, index + 1, condition.strip()))
        self.assertEqual([], offenders,
                         "these conditions can stop the acoustic matrix from running on a pull "
                         "request while the trigger still looks right:\n" + "\n".join(offenders))

    def test_a_head_that_touches_the_audio_path_starts_the_matrix(self):
        text = read("asr-no-speech.yml")
        self.assertIn("pull_request:", text,
                      "the acoustic matrix has no pull_request trigger, so a head that "
                      "changes the audio path can merge with it never having run")
        for path in ("tests/asr_no_speech_e2e.py", "tests/asr-eval/**", "video_clean.py",
                     "qc.py", "engine.py", "requirements*.txt",
                     ".github/workflows/asr-no-speech.yml"):
            self.assertIn("'%s'" % path, text,
                          "the acoustic matrix does not start when %s changes, which is "
                          "the file a change to that path would touch" % path)
