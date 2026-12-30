# -*- coding: utf-8 -*-
"""البوابة لازم تحمّل الملفات اللي الموديولات بتاعتها بتستوردها.

العيب اللي الاختبار ده بيمسكه: `verdict-gate.yml` بيعمل checkout لخمس مسارات
بس، مش للريبو. لما `tools/verdict_record.py` بقى بيستورد `brand` (عشان اسم
المنتج ما يتكتبش كنص في أي موديول)، البوابة وقعت على `ModuleNotFoundError`
قبل ما تقرر أي حاجة - والطبقتين نشروا «مفيش قرار» كأنه فشل. الحارس هنا بيربط
الاستيرادات بالـcheckout: أي استيراد جديد مش في القايمة بيفشل هنا، مش في
الإنتاج.
"""
import ast
import os
import re
import shlex
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
MODULES = ("tools/verdict_gate.py", "tools/verdict_record.py")
GATE = "tools/verdict_gate.py"

# المفسّرات اللي بتخلي المسار اللي بعدها هو اللي بيتنفّذ. اللي مش مفسّر ولا
# أول كلمة في السطر مش تنفيذ - `echo "tools/verdict_gate.py"` بتحمل المسار
# كبيانات، مش بتشغّله.
INTERPRETERS = {"python", "python3", "py", "bash", "sh", "node", "pwsh", "powershell"}


def _run_scripts(text):
    """نصوص الـ`run:` في الـworkflow، من الـYAML نفسه مش من نص الملف.

    التعليقات وأسماء الوظايف والمسارات في الـtrigger مش أوامر: قراية الـYAML
    بتفصلهم لوحدهم، فذكر البوابة في تعليق ما بيبقاش تنفيذ ليها.
    """
    import yaml
    document = yaml.safe_load(text) or {}
    scripts = []
    for job in (document.get("jobs") or {}).values():
        for step in (job or {}).get("steps") or []:
            run = (step or {}).get("run")
            if isinstance(run, str):
                scripts.append(run)
    return scripts


def _invoked_paths(script):
    """المسارات اللي السطر بيعملها فعلًا: أول كلمة، أو أول كلمة بعد مفسّر."""
    found = []
    for line in script.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            tokens = shlex.split(line, posix=True)
        except ValueError:
            tokens = line.split()
        while tokens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0]):
            tokens = tokens[1:]
        if not tokens:
            continue
        head = os.path.basename(tokens[0]).lower()
        if head in INTERPRETERS:
            rest = [token for token in tokens[1:] if not token.startswith("-")]
            if rest:
                found.append(rest[0])
        else:
            found.append(tokens[0])
    return found


SHELL_SCRIPTS = (".sh", ".bash", ".bat", ".cmd")


def _script_runs_the_gate(text, root, seen):
    """سكربت شل بينده البوابة: بنقرا سطوره كأوامر، مش كـYAML."""
    for invoked in _invoked_paths(text):
        normal = invoked.replace("\\", "/")
        if normal.endswith(GATE):
            return True
        candidate = os.path.join(root, normal)
        if normal.endswith(SHELL_SCRIPTS) and candidate not in seen and os.path.isfile(candidate):
            seen.add(candidate)
            with open(candidate, encoding="utf-8", errors="replace") as handle:
                if _script_runs_the_gate(handle.read(), root, seen):
                    return True
    return False


def _text_runs_the_gate(text, root, seen):
    """الـworkflow بيشغّل البوابة لو نص `run:` بيعملها، مباشرة أو عبر سكربت."""
    for script in _run_scripts(text):
        if _script_runs_the_gate(script, root, seen):
            return True
    return False


def workflows_that_run_the_gate(folder=None, root=None):
    """كل workflow بيشغّل البوابة فعلًا، مش كل واحد اسمه فيها.

    القايمة كانت بتتقري من `verdict-gate.yml` لوحده، وفي الشجرة نسخة تانية
    منها في `verdict-gate-rehearsal.yml`. الحارس على نسخة واحدة بيسيب التانية
    تنحرف وتبان خضراء، وده نفس العيب اللي بيحرسه - على مستوى فوقه.

    والكشف نفسه كان بيدوّر على المسار في نص الملف، فأي تعليق بيسمّي البوابة
    كان بيحسب الـworkflow واحد من اللي بيشغّلوها. اللي بيتقاس هنا التنفيذ:
    نص `run:` بيعمل المسار - مباشرة، أو عن طريق سكربت في الريبو بينده
    (مستوى واحد جوّه). ذِكر المسار كبيانات مش تنفيذ.
    """
    folder = folder or WORKFLOWS
    root = root or ROOT
    found = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(folder, name)
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        if _text_runs_the_gate(text, root, set()):
            found.append(path)
    assert found, "no workflow runs %s" % GATE
    return found


def sparse_paths(workflow=None):
    """مسارات الـsparse checkout، أو None لما الـworkflow بيعمل checkout كامل.

    None مش فشل: الشجرة الكاملة فيها كل الموديولات، فالسؤال «فيه موديول ناقص؟»
    بيجاوب نفسه. الحارس على الـcheckout الجزئي بس، وده اللي وقع أصلًا.

    والقراءة من الـYAML المشروح، مش من نص الملف: البلوك اللي بيتكتب بمسافة
    زيادة أو في خطوة أعمق هو نفس البلوك، وقراية نصية كانت بترجّع None له -
    يعني «checkout كامل، مفيش حاجة تتفحص» - وده أخضر كاذب، أسوأ من العيب
    اللي الحارس ده اتكتب عشانه.
    """
    import yaml
    workflow = workflow or workflows_that_run_the_gate()[0]
    with open(workflow, encoding="utf-8") as handle:
        text = handle.read()
    document = yaml.safe_load(text) or {}
    for job in (document.get("jobs") or {}).values():
        for step in (job or {}).get("steps") or []:
            block = ((step or {}).get("with") or {}).get("sparse-checkout")
            if isinstance(block, str):
                if "\n" in block:
                    return [line.strip() for line in block.splitlines() if line.strip()]
                return [item for item in block.split() if item]
    return None


def _module_files(dotted):
    """ملفات الموديول اللي الاسم المنقط ممكن يشاور عليها."""
    parts = [part for part in dotted.split(".") if part]
    if not parts:
        return []
    stem = "/".join(parts)
    return [stem + ".py", stem + "/__init__.py"]


def local_imports(relative):
    """الأسماء اللي بتتستورد من ملفات في الريبو، مش من المكتبة القياسية.

    الأشكال اللي بتتقرا كلها: `import brand`، و`import tools.verdict_record`،
    و`from tools import verdict_record`، و`from tools.verdict_record import
    parse_body`. الشكل القديم كان بياخد الجزء الأول من الاسم المنقط بس،
    فالتلاتة الأخيرة كانت بتتحوّل لـ«tools» - مجلد مش موديول - والنتيجة إن
    أي استيراد مؤهّل كان بيتشال من الحساب في صمت، والحارس بيفضل أخضر على
    checkout ناقص.
    """
    with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
        source = handle.read()
    tree = ast.parse(source)
    dotted = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                dotted.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            dotted.add(node.module)
            for alias in node.names:
                if alias.name != "*":
                    dotted.add("%s.%s" % (node.module, alias.name))
    local = set()
    for name in dotted:
        candidates = _module_files(name)
        if "." not in name:
            # الموديولات اللي جنب البوابة بتتستورد بالاسم المجرد لأن `tools/`
            # على المسار.
            candidates = ["tools/%s.py" % name] + candidates
        for candidate in candidates:
            if os.path.exists(os.path.join(ROOT, candidate)):
                local.add(candidate.replace(os.sep, "/"))
    return local


def missing_modules(workflow):
    """موديولات البوابة اللي الـcheckout الجزئي مش جايبها، أو None لو كامل.

    `None` معناها الـworkflow بيعمل checkout كامل: الشجرة كلها موجودة، فما
    ينفعش يكون فيه موديول ناقص. السؤال ده على الـcheckout الجزئي بس.
    """
    paths = sparse_paths(workflow)
    if paths is None:
        return None
    checked_out = set(paths)
    missing = []
    for module in MODULES:
        for imported in local_imports(module):
            if imported not in checked_out:
                missing.append("%s imports %s, which the sparse checkout does not fetch"
                               % (module, imported))
    if not missing:
        return []
    return ["%s checks out only %s, so a module the gate imports but does not fetch "
            "kills it before it can decide anything: %s"
            % (os.path.basename(workflow), sorted(checked_out), "; ".join(missing))]


def _workflow(folder, name, text):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


class LocalImportsTest(unittest.TestCase):
    """أشكال الاستيراد اللي بتتحسب: كل شكل ليه حالة، والمجموعة بتتقرا كلها."""

    def _imports_of(self, source):
        import tempfile
        handle, path = tempfile.mkstemp(suffix=".py")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(source)
        self.addCleanup(os.remove, path)
        return local_imports(path)

    def test_a_bare_import_resolves_to_the_tools_module(self):
        self.assertEqual({"tools/verdict_record.py"},
                         self._imports_of("import verdict_record as vr\n"))

    def test_a_dotted_import_resolves_to_the_module_file(self):
        self.assertEqual({"tools/verdict_record.py"},
                         self._imports_of("import tools.verdict_record\n"))

    def test_a_from_package_import_resolves_to_the_module_file(self):
        self.assertEqual({"tools/verdict_record.py"},
                         self._imports_of("from tools import verdict_record\n"))

    def test_a_from_module_import_resolves_to_the_module_file(self):
        self.assertEqual({"tools/verdict_record.py"},
                         self._imports_of("from tools.verdict_record import parse_body\n"))

    def test_a_standard_library_import_is_not_a_repo_file(self):
        self.assertEqual(set(), self._imports_of("import json\nimport os\n"))


class TheGateCheckoutTest(unittest.TestCase):
    def test_every_module_the_gate_imports_is_in_every_checkout(self):
        """كل نسخة من البوابة بتشغّل، مش اللي في `verdict-gate.yml` بس."""
        failures = []
        for workflow in workflows_that_run_the_gate():
            found = missing_modules(workflow)
            if found:
                failures.extend(found)
        self.assertEqual(failures, [], "\n".join(failures))

    def test_the_gate_is_run_by_the_workflows_this_reads(self):
        """حارس على الحارس: لو الاسم اتغيّر، اللف بيسكت بدل ما يفحص."""
        names = [os.path.basename(path) for path in workflows_that_run_the_gate()]
        self.assertIn("verdict-gate.yml", names)

    def test_a_path_mentioned_but_not_run_does_not_make_a_gate_workflow(self):
        """ذكر المسار في تعليق أو كبيانات مش تنفيذ ليه.

        ده العيب اللي خلى رأس يبقى أحمر: تعليق في workflow بيسمّي البوابة كان
        بيحسبه واحد من اللي بيشغّلوها، والحارس بيطلب منه sparse-checkout ما
        عمره ما كان له. الحالة دي بتكتب workflow بيسمّي المسار في تعليق وفي
        `echo`، وما بيشغّلهوش، وبتشوف إنه مش من ضمن القايمة.
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        _workflow(folder, "mentions-only.yml", (
            "name: Mentions only\n"
            "on:\n"
            "  workflow_dispatch:\n"
            "# the comment cites tools/verdict_gate.py as the thing to read\n"
            "jobs:\n"
            "  say:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: |\n"
            "          echo \"tools/verdict_gate.py is where the gate lives\"\n"))
        _workflow(folder, "runs-it.yml", (
            "name: Runs it\n"
            "on:\n"
            "  workflow_dispatch:\n"
            "jobs:\n"
            "  gate:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: |\n"
            "          python tools/verdict_gate.py --json\n"))
        names = [os.path.basename(path)
                 for path in workflows_that_run_the_gate(folder=folder, root=folder)]
        self.assertEqual(["runs-it.yml"], names,
                         "a workflow that only names the gate was counted as one that runs it, "
                         "or one that runs it was missed: %r" % (names,))

    def test_a_script_the_workflow_runs_counts_as_running_the_gate(self):
        """النداء غير المباشر تنفيذ برضه: سكربت بينده البوابة والـworkflow بينده السكربت.

        الكشف على السطر بس بيسيب الحالة دي، والـworkflow بيفضل بره القايمة وهو
        بيشغّل البوابة فعلًا - نفس العيب اللي الحارس بيمنعه، بس على مستوى جوّه.
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        os.makedirs(os.path.join(folder, "tools"), exist_ok=True)
        with open(os.path.join(folder, "tools", "run_gate.sh"), "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\npython tools/verdict_gate.py --json\n")
        _workflow(folder, "indirect.yml", (
            "name: Indirect\n"
            "on:\n"
            "  workflow_dispatch:\n"
            "jobs:\n"
            "  gate:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: |\n"
            "          bash tools/run_gate.sh\n"))
        names = [os.path.basename(path)
                 for path in workflows_that_run_the_gate(folder=folder, root=folder)]
        self.assertEqual(["indirect.yml"], names,
                         "a workflow that runs the gate through a script was not counted: %r"
                         % (names,))

    def test_a_reindented_or_reflowed_checkout_block_reads_the_same(self):
        """نفس البلوك بعمق تاني أو في سطر واحد هو نفس البلوك.

        القراية النصية كانت بتطلب مسافة محددة قبل كل مسار، فبلوك صحيح بعمق
        تاني كان بيترجّع None - «checkout كامل» - والحارس بيعدّي، وده أخضر
        كاذب. الحالة دي بتكتب نفس مسارات البوابة بعمق أعمق مرة، وفي سطر واحد
        مرة، وبتقارن: الشكل بيتغير، والمسارات لأ.
        """
        real = os.path.join(WORKFLOWS, "verdict-gate.yml")
        expected = sparse_paths(real)
        self.assertTrue(expected, "the gate workflow's sparse block read as empty")
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        head = ("name: Shape\n"
                "on:\n"
                "  workflow_dispatch:\n"
                "jobs:\n"
                "  gate:\n"
                "    runs-on: ubuntu-latest\n"
                "    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "        with:\n")
        deeper = _workflow(folder, "deeper.yml", head + "          sparse-checkout: |\n"
                           + "".join("              %s\n" % item for item in expected))
        self.assertEqual(expected, sparse_paths(deeper),
                         "a sparse-checkout block written deeper was read as something else")
        reflowed = _workflow(folder, "reflowed.yml",
                             head + "          sparse-checkout: %s\n" % " ".join(expected))
        self.assertEqual(expected, sparse_paths(reflowed),
                         "a sparse-checkout block written on one line was read as something else")

    def test_a_full_checkout_cannot_be_missing_a_module(self):
        """الـcheckout الكامل ما ينفعش يكون ناقص موديول، فما بيفشلش.

        السؤال اللي الحارس بيسأله هو «فيه موديول البوابة بيستورده والـcheckout
        مش جايبو؟»، والشجرة الكاملة فيها كل حاجة. الحالة دي بتشغّل workflow
        بيشغّل البوابة بـcheckout عادي، وبتشوف إنه ما بيرجعش فشل.
        """
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        path = _workflow(folder, "full.yml", (
            "name: Full\n"
            "on:\n"
            "  workflow_dispatch:\n"
            "jobs:\n"
            "  gate:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - run: |\n"
            "          python tools/verdict_gate.py --json\n"))
        self.assertIsNone(missing_modules(path),
                          "a full checkout was read as a sparse one missing modules")


if __name__ == "__main__":
    unittest.main(verbosity=2)
