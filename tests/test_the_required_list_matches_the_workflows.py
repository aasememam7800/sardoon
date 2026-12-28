# -*- coding: utf-8 -*-
"""قايمة السياقات المطلوبة في التوثيق مطابقة للوظايف اللي في الـworkflows.

السبب: `windows-qt-tests.yml` كان فيه تعليق بيقول «It is not a required
context» عن وظيفة `Qt tests on the real Windows display`، وهي واحدة من
العشرين سياق مطلوب على main. التعليق ده بيقول للي بيقرا إن نتيجة الشاشة
الحقيقية مش بتحكم الدمج، وهي بتحكم. و`OPERATING-NOTES` كان بيوصف نفس الوظيفة
على فرع قديم وإنها مش مطلوبة.

الحارس بيسأل سؤالين من الاتنين اللي ينفعوا من جوّه المستودع:

١. كل اسم سياق في قايمة التوثيق لازم يكون موجود كـ`name:` لوظيفة في workflow.
   يعني التوثيق ما يقدرش يسمّي سياق مفيش حاجة بتنتجه.
٢. أي ملف workflow فيه تعليق بيقول «not a required context» ووظيفة من وظايفه
   موجودة في القايمة = أحمر. التعليق اللي بيوصف الحماية غلط أخطر من سطر قديم.

اللي الحارس ما يقدرش يقوله: هل السياق **مطلوب فعلًا** في الـruleset. ده في
إعدادات المستودع، وقراءته محتاجة صلاحية إدارة، والقايمة في التوثيق مكتوب
جنبها التاريخ اللي اتقرأت فيه. الحارس بيمنع التناقض جوّه المستودع، مش بيصدّق
على الإعدادات.

الطفرة اللي بتحوّله أحمر: رجّع التعليق «It is not a required context» في
`windows-qt-tests.yml`.
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
NOTES = os.path.join(ROOT, "docs", "OPERATING-NOTES.md")


def required_contexts():
    """الأسماء اللي التوثيق بيقول إنها مطلوبة على main."""
    text = open(NOTES, encoding="utf-8").read()
    start = text.index("## Required contexts on main")
    end = text.index("\n## ", start + 1)
    section = text[start:end]
    head = section.split("contexts:", 1)[1].split("Read from", 1)[0]
    return set(re.findall(r"`([^`]+)`", head))


def job_names():
    """كل اسم وظيفة في كل الـworkflows، مع اسم الملف اللي فيه.

    الوظيفة اللي ملهاش `name:` صريح بتتعرض باسم مفتاحها، وده اللي GitHub
    بيعرضه فعلًا. والأسماء اللي فيها `${{ matrix... }}` بتتطبّع لـ`#`، عشان
    «tests (shard ${{ matrix.shard }} of 4)» تطابق «tests (shard 1 of 4)».
    """
    found = {}
    for name in sorted(os.listdir(WORKFLOWS)):
        if not name.endswith(".yml"):
            continue
        path = os.path.join(WORKFLOWS, name)
        lines = open(path, encoding="utf-8").read().splitlines()
        keys = [index for index, line in enumerate(lines)
                if re.match(r"^  [A-Za-z0-9_-]+:\s*$", line)]
        for position, index in enumerate(keys):
            key = lines[index].strip().rstrip(":").strip()
            stop = keys[position + 1] if position + 1 < len(keys) else len(lines)
            shown = key
            for follow in lines[index + 1:stop]:
                match = re.match(r"^    name:\s*(.+?)\s*$", follow)
                if match:
                    shown = match.group(1)
                    break
            found.setdefault(shown, set()).add(name)
    return found


def same_context(document_name, job_name):
    """المقارنة بعد تطبيع أرقام الشظايا ومتغيّرات المصفوفة."""
    def norm(text):
        text = re.sub(r"\$\{\{[^}]*\}\}", "#", text)
        return re.sub(r"\d+", "#", text)
    return norm(document_name) == norm(job_name)



def the_shard_job():
    """(اسم الوظيفة كقالب، قيم الـmatrix) من الـworkflow اللي بيشغّل الشاردات.

    الاسم اللي في الـworkflow هو قالب: `tests (shard ${{ matrix.shard }} of 4)`.
    اللي بيتنشر فعلًا هو الاسم بعد ما GitHub يوسّع الـmatrix، والفرق بين الاتنين
    هو صف 116: على head #673 السياق المطلوب كان القالب نفسه، فمفيش وظيفة
    اتنشرت بالاسم ده، ومفيش شارد اشتغل، والـhead اتقري كأنه أخضر.
    """
    path = os.path.join(WORKFLOWS, "build-windows.yml")
    lines = open(path, encoding="utf-8").read().splitlines()
    for index, line in enumerate(lines):
        found = re.match(r"^\s{4}name:\s*(.+?)\s*$", line)
        if not found or "${{" not in found.group(1):
            continue
        template = found.group(1)
        for later in lines[index + 1:]:
            values = re.match(r"^\s+shard:\s*\[(.+?)\]\s*$", later)
            if values:
                return template, [item.strip() for item in values.group(1).split(",")]
    return None, []



def baseline_contexts():
    """القايمة المطلوبة اللي البوابة بتقراها فعلًا، من نسخة الـruleset."""
    path = os.path.join(ROOT, ".github", "ruleset-baseline.json")
    return set(json.load(open(path, encoding="utf-8")).get("contexts") or [])


class TheDocumentedListIsTheOneTheGateReads(unittest.TestCase):
    """التوثيق والـbaseline مصدرين للقايمة المطلوبة، والحارس بيربط بينهم.

    `tools/verdict_gate.py` بيقرا `.github/ruleset-baseline.json`،
    و`docs/OPERATING-NOTES.md` بيكتب نفس القايمة للناس. اتنين من غير حارس
    معناه إن واحد يفضل صح والتاني يبقى غلط ومحدش يعرف - والتوثيق الغلط هو اللي
    بيقراه اللي بيصلّح.
    """

    def test_the_docs_list_the_baseline_contexts_exactly(self):
        documented = required_contexts()
        gated = baseline_contexts()
        self.assertEqual(
            sorted(gated), sorted(documented),
            "the documented required contexts and .github/ruleset-baseline.json "
            "disagree: the gate reads the baseline and a person reads the notes")


class TheShardNamesAreExpandedBeforeTheyAreRequired(unittest.TestCase):
    """صف 116: اسم قالب مش سياق، ومحدش بينتجه."""

    def test_the_workflow_expands_its_shard_names(self):
        template, values = the_shard_job()
        self.assertIsNotNone(template, "no job in build-windows.yml names itself "
                                       "from a matrix value any more")
        self.assertIn("${{ matrix.shard }}", template)
        self.assertEqual(["1", "2", "3", "4"], values,
                         "the shard matrix is not the four values the required "
                         "contexts name")

    def test_the_required_names_are_the_expanded_ones(self):
        template, values = the_shard_job()
        expanded = {template.replace("${{ matrix.shard }}", value)
                    for value in values}
        # من الـbaseline اللي البوابة بتقراه، مش من التوثيق: القايمة المطلوبة
        # مصدرها واحد، والتوثيق متطابق معاها بحارس تاني فوق.
        required = {name for name in baseline_contexts()
                    if name.startswith("tests (shard")}
        self.assertEqual(expanded, required,
                         "the required shard contexts are not the names the "
                         "workflow really produces")

    def test_the_template_itself_is_not_a_required_context(self):
        template, _values = the_shard_job()
        self.assertNotIn(template, baseline_contexts(),
                         "the unexpanded template is a required context: no job "
                         "can ever report it")


class TheRequiredListIsChecked(unittest.TestCase):

    def test_every_named_context_is_a_job_somewhere(self):
        jobs = job_names()
        missing = sorted(name for name in required_contexts()
                         if not any(same_context(name, job) for job in jobs))
        self.assertEqual(missing, [],
                         "the document names contexts no workflow produces: %r"
                         % (missing,))

    def test_no_workflow_calls_a_required_job_optional(self):
        """التعليق اللي بيقول «مش مطلوب» عن وظيفة مطلوبة هو العيب اللي اتصلح."""
        jobs = job_names()
        required = required_contexts()
        offenders = []
        for name in sorted(os.listdir(WORKFLOWS)):
            if not name.endswith(".yml"):
                continue
            text = open(os.path.join(WORKFLOWS, name), encoding="utf-8").read()
            # التعليق ممكن يكون مكسور على سطرين: «It is not a required» ثم
            # «context». فبنقرا التعليقات لوحدها ونوصلهم قبل البحث.
            comments = " ".join(line.strip().lstrip("#").strip()
                                for line in text.splitlines()
                                if line.strip().startswith("#"))
            if "not a required context" not in comments.lower():
                continue
            required_here = sorted(job for job, files in jobs.items()
                                   if name in files
                                   and any(same_context(wanted, job) for wanted in required))
            if required_here:
                offenders.append((name, required_here))
        self.assertEqual(offenders, [],
                         "a workflow says a job is not required while the document "
                         "lists it as required: %r" % (offenders,))


def triggers(path):
    """الـtriggers في بلوك `on:`، بأسمائها زي ما YAML بيقراها."""
    lines = open(path, encoding="utf-8").read().splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.match(r"^on:\s*$", line):
            start = index + 1
            break
    if start is None:
        return set()
    found = set()
    for line in lines[start:]:
        if line and not line.startswith(" "):
            break
        match = re.match(r"^\s{2}([A-Za-z0-9_-]+):", line)
        if match:
            found.add(match.group(1))
    return found


class TheQueueCanRunEveryRequiredCheck(unittest.TestCase):
    """كل سياق مطلوب لازم يكون فيه workflow بيانتجه على `merge_group`.

    السبب: الطابور بيبني دمج بنفسه وبيشغّل الفحوص المطلوبة على الكوميت ده
    قبل ما main يتحرك. السياق المطلوب اللي مفيش حاجة بتنتجه على `merge_group`
    بيسيب الطابور مستني فحص مش جاي - وده بيوقف الشغل بدل ما يسمح بأحمر يعدي.

    الشرط مش «كل ملف فيه الوظيفة»: `verdict-on-merge.yml` بينشر نفس الاسم
    بعد الدمج، وده مش مساره. الشرط إن فيه مسار واحد على الأقل بيانتجه على
    كوميت الطابور، لأن ده اللي الطابور بيستناه.
    """

    def test_every_required_context_is_produced_on_merge_group(self):
        jobs = job_names()
        required = required_contexts()
        missing = []
        for context in sorted(required):
            files = set()
            for job, where in jobs.items():
                if same_context(context, job):
                    files |= where
            if not files:
                continue          # covered by the first test in this file
            if not any("merge_group" in triggers(os.path.join(WORKFLOWS, name))
                       for name in files):
                missing.append((context, sorted(files)))
        self.assertEqual(
            missing, [],
            "no workflow produces these required contexts on a merge_group "
            "commit, so the merge queue would wait for them forever: %r"
            % (missing,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
