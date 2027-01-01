#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""مشغّل اختبارات stdlib صادق لSubFlow — بلا اعتماد جديد (لا pytest).

المشكلة: `python -m unittest discover` يجمع TestCase فقط ويفوّت دوال
`test_*` العادية على مستوى الوحدة بصمت، فالأخضر لا يثبت أنها اشتغلت.

شرط القبول (Instinct، 2026-12-17) مطبَّق حرفيًا:
- أي ملف يفشل استيراده فشل صريح، لا تخطٍّ، وباقي الملفات تكمل.
- قائمة التخطي بأسماء صريحة كاملة فقط — لا wildcard ولا أنماط.
- ما ليس في القائمة ينفَّذ أو يفشل صراحة؛ لا منطقة وسطى.
- المخرجات تطبع دائمًا عدد الملفات المكتشفة والمنفَّذة (وعدد
  الاختبارات المكتشفة والمنفَّذة) فأي فرق يظهر في السطر الأخير.

آلية العمل:
1. اكتشاف نصي (AST) قبل أي import: كل دالة `test_*` عادية على مستوى
   الوحدة وكل طريقة `test_*` داخل class في كل `tests/**/test_*.py`.
   تعريف `test_*` متداخل/مشروط، أو مكرر، أو طريقة async داخل
   TestCase (unittest لا ينتظرها فتنجح كذبًا) = مشكلة صريحة.
   ملف `tests/**/*_test.py` لا يُجمع = مشكلة صريحة لا صمت.
2. TestCase عبر unittest، والدوال العادية مباشرة، مع shim صغير
   لfixture ‏`monkeypatch` (setattr/delattr/setenv/delenv + undo) و
   `tmp_path`. أي fixture أخرى = فشل صريح لا تخطٍّ صامت.
3. حارس تنفيذ: المكتشف = المنفَّذ بالضبط (ناجح/فاشل/خطأ/متخطَّى
   معلن/expected-failure) — مفوّت أو مكرر أو غريب يفشل الكل.
   فشل أو خطأ أي TestCase مشكلة صريحة في رمز الخروج، لا طباعة فقط.
4. حارس الجرد: كل اختبار موجود في الـbase commit لازم يكون موجود في
   الشجرة بنفس الاسم وفي نفس الملف. المرجع بيتقري من git وقت التشغيل
   (`--base`)، مش ملف متعهّد به، فالـPR ما بيحملش جرد يخصه. أي اختبار
   بيتشال لازم يتكتب في `tools/test_removals.json` بسببه، وإلا يفشل.
5. تخطٍّ صريح فقط: كل skip فعلي يجب أن يكون اسمه الكامل في
   EXPLICIT_SKIPS بسبب مكتوب. مدخل لم يتخطَّ في هذه البيئة تحذير
   ظاهر لا فشل: الاختبار اشتغل فعلًا (Qt/ffmpeg حاضر في CI وغائب
   محليًا والعكس)، فلا شيء مخفي — لكن التحذير يبقى في المخرجات
   حتى يُراجَع المدخل.

الاستخدام:
    python tools/run_tests.py                 # تشغيل + حراس
    python tools/run_tests.py --check-baseline --base origin/main  # الجرد وحده، بلا تنفيذ
    python tools/run_tests.py tests/test_tm.py  # ملفات محددة (الحراس على المحدد فقط)

رمز الخروج 0 فقط لو: صفر فشل/خطأ، صفر مفوّت، صفر تخطٍّ غير مفسر،
ومافيش اختبار موجود في الـbase وضاع من الشجرة. وسيط غير معروف =
خروج 2 بلا تشغيل.
"""
import ast
import asyncio
import collections
import importlib.util
import inspect
import io
import json
import os
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests"
# الاختبارات اللي اتشالت بقصد، بسبب مكتوب. الملف بيتلمس وقت الشيل بس،
# مش وقت الإضافة، فما بيسببش تعارض بين الـPRs اللي بتضيف اختبارات.
REMOVALS_PATH = Path(__file__).resolve().parent / "test_removals.json"

# تخطٍّ معلن فقط، بالاسم الكامل حصرًا:
#   "tests/test_x.py::test_name": "سبب"
#   "tests/test_x.py::ClassName.test_name": "سبب"
# لا "ClassName.*" ولا أي نمط: skipUnless على class كاملة تُسجَّل
# طريقةً طريقة. فارغة الآن عمدًا: أول تشغيل على رأس main الحالي
# يكشف أي skip فعلي في CI، فيُضاف اسمه هنا بسبب أو يُصلح الاختبار.
EXPLICIT_SKIPS = {
    # The offscreen platform is a virtual 800x800 screen with no window manager,
    # not a product screen: a window sized for a real screen has no reason to fit
    # that one. The real-display job runs this same file on a real screen, and
    # that is where the window-to-screen fit is checked.
    # A child killed by a signal before it writes a result: POSIX delivers
    # that as a negative code, and Windows has no signal death to observe
    # (os.kill there ends the process with the number as an exit code), so
    # there is nothing for this test to check on Windows.
    "tests/test_run_tests_guards.py::CompletionMarker."
    "test_a_signal_before_a_result_is_named":
        "POSIX signal deaths only; Windows has no signal exit to observe",
    # The tree kill on POSIX is a process group (killpg); Windows has no such
    # group, so the Windows stop goes through taskkill /T and is pinned by its
    # own test in the same file. There is nothing for this one to observe there.
    "tests/test_a_command_cannot_run_forever.py::ACommandCannotRunForever."
    "test_cancelling_takes_the_children_with_it":
        "POSIX process groups only; the Windows stop is pinned by its own test "
        "in the same file",
    # The POSIX sampler is proved by the two tests above it in the same file;
    # this one reads /proc, which Windows does not have. The Windows branch of
    # the sampler is proved by the same file on the Windows job instead.
    "tests/test_a_quiet_command_that_is_working_is_not_a_hang.py::"
    "AQuietCommandThatIsWorkingIsNotAHang.test_the_reading_moves_with_real_work":
        "POSIX /proc only; the Windows sampler is proved by this file on the "
        "Windows job",
    # The interpreter test hides python3 by building a PATH out of POSIX shell
    # wrappers that exec the real git, sh and dirname. On Windows the interpreter
    # is a python.exe found through PATHEXT and the wrappers are not how a
    # Windows PATH is searched, so the same construction would not hide it and
    # the case would pass for the wrong reason. The sentence it asserts - no
    # interpreter is not the same as the check refusing - is checked on POSIX,
    # and the refusal it sits beside is checked on both.
    "tests/test_the_push_entry_point_refuses_before_it_pushes.py::"
    "ThePushEntryPointRefusesBeforeItPushes."
    "test_a_machine_without_python3_says_that_and_not_that_the_check_refused":
        "builds a POSIX PATH of shell wrappers to hide the interpreter; Windows "
        "finds python.exe through PATHEXT, so the wrappers would not hide it",
    "tests/test_layout_fit_the_controls.py::LayoutFitTest.test_the_opening_size_fits_the_screen":
        "the offscreen screen is a virtual 800x800, not a product screen; the fit "
        "is checked on the real-display job, which runs the same file",
    # The Explorer registration writes HKCU on Windows and refuses everywhere
    # else. This test asserts the refusal, so on Windows there is nothing for it
    # to check; the Windows side is covered by the registration tests above it.
    "tests/test_explorer_menu.py::RegisterAndRemove."
    "test_off_windows_nothing_is_written_and_nothing_raises":
        "checks the non-Windows answer; on Windows the refusal cannot happen",
    # The reference-set tests compare run_main's build_srt against the app's own
    # byte for byte, so the test can only run where the app imports. The app
    # needs the Qt stack, so on a platform without it the comparison is not
    # available rather than not needed: the behaviour it protects is the copy
    # drifting from video_clean.build_srt, and that is checked on Windows CI,
    # which is where the copy is used.
    "tests/test_asr_eval_set.py::CopiedFunctionTests."
    "test_build_srt_matches_the_app":
        "compares the copied build_srt against video_clean's own; the app only "
        "imports where Qt is installed, so the behaviour it protects (the copy "
        "drifting from the original) is checked on Windows CI and cannot be "
        "checked where video_clean does not import",
    # The no-speech row test builds a real MainWindow, so it needs the Qt stack.
    # Where that stack is absent the window cannot be built at all: the row it
    # checks is the row the window builds, and the behaviour behind it (an empty
    # srt is no rows) is covered on every platform by test_no_speech_row.py.
    "tests/test_no_speech_window.py::NoSpeechRowBehaviour."
    "test_a_no_speech_file_says_so_on_its_row_and_the_count_does_not_error":
        "builds a real MainWindow; PySide6 is present on Windows CI and absent "
        "where the Qt stack is not installed, and the engine rule behind it is "
        "covered on every platform by test_no_speech_row.py",
    "tests/test_no_speech_window.py::NoSpeechRowBehaviour."
    "test_a_file_with_lines_still_says_done":
        "builds a real MainWindow; PySide6 is present on Windows CI and absent "
        "where the Qt stack is not installed, and it exists to stop the "
        "no-speech case matching any row",
    # The PDF text layer is checked by tests/test_pdf_actual_text.py on every
    # platform. This one entry cross-checks it against poppler's pdftotext,
    # which the Windows runner does not have; where poppler is installed the
    # test runs.
    "tests/test_pdf_actual_text.py::PopplerTests."
    "test_poppler_reads_the_authors_characters":
        "pdftotext (poppler) is not installed on the Windows runner",
    # The audio-format tests write their input with the encoder of the format
    # they test, and an ffmpeg build without that encoder cannot make the file.
    # That is an environment fact, so each test is named here one by one: a
    # format that quietly stopped running is the gap these tests exist to close,
    # so the skip must be visible in the log rather than implied by a wildcard.
    "tests/test_audio_input_formats.py::AudioInputFormats.test_mp3_goes_end_to_end":
        "needs an ffmpeg with the libmp3lame encoder; a build without it cannot "
        "write the mp3 the test feeds the pipeline",
    "tests/test_audio_input_formats.py::AudioInputFormats.test_m4a_goes_end_to_end":
        "needs an ffmpeg with the aac encoder; a build without it cannot write "
        "the m4a the test feeds the pipeline",
    "tests/test_audio_input_formats.py::AudioInputFormats.test_flac_goes_end_to_end":
        "needs an ffmpeg with the flac encoder; a build without it cannot write "
        "the flac the test feeds the pipeline",

    # The three crash-path tests run a reporting step's own bash with a fake gh
    # ahead of PATH. Where no bash can run a script - the Windows runner's first
    # `bash` on PATH is the WSL launcher, which exits 1 saying it has no
    # distribution - the state a crash leaves cannot be produced at all. Git
    # Bash is tried second and is what runs them on the Windows job; this entry
    # is for a machine that has neither, so the skip is declared rather than
    # silent. The gate these tests judge runs on ubuntu-latest.
    "tests/test_a_crashed_gate_publishes_no_verdict.py::ACrashedGateBlocksTheMerge."
    "test_a_gate_that_did_not_decide_fails_the_layer_and_blocks":
        "runs a reporting step's own bash with a fake gh ahead of PATH; on a "
        "machine where no bash can run a script the crash state cannot be "
        "produced. Git Bash is tried on Windows, and the gate itself runs on "
        "ubuntu-latest",
    "tests/test_a_crashed_gate_publishes_no_verdict.py::ACrashedGateBlocksTheMerge."
    "test_a_real_decision_is_mirrored_and_not_displaced":
        "runs a reporting step's own bash with a fake gh ahead of PATH; on a "
        "machine where no bash can run a script the crash state cannot be "
        "produced. Git Bash is tried on Windows, and the gate itself runs on "
        "ubuntu-latest",
    "tests/test_a_crashed_gate_publishes_no_verdict.py::ACrashedGateBlocksTheMerge."
    "test_a_refusal_standing_on_the_head_is_not_replaced":
        "runs a reporting step's own bash with a fake gh ahead of PATH; on a "
        "machine where no bash can run a script the crash state cannot be "
        "produced. Git Bash is tried on Windows, and the gate itself runs on "
        "ubuntu-latest",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_401_is_not_read_as_gone":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_404_is_read_as_gone_and_the_run_passes":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_branch_that_is_still_there_fails_the_step":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_broken_credential_on_the_branch_is_not_read_as_absent":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_missing_branch_is_read_as_nothing_to_delete":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_missing_tag_is_read_as_nothing_to_delete":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_rate_limited_read_is_not_read_as_gone":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_read_back_that_cannot_check_is_not_read_as_gone":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_refused_branch_delete_is_not_read_as_nothing_to_delete":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_refused_tag_delete_is_not_read_as_nothing_to_delete":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
    "tests/test_publish_steps.py::RehearsalWorkflowTest.test_a_release_that_is_still_there_fails_the_step":
        "runs the publish step's own bash script with fake gh and git ahead of "
        "PATH; Windows resolves its own git.exe first, so the shim cannot be "
        "put in force there. The same cases run in the "
        "\"the cleanup tests run on the shell the workflow uses\" job on "
        "ubuntu-latest, and the rule they exercise (which failures mean a "
        "target is gone) lives in tools/publish_rehearsal.py and is tested on "
        "every platform",
}


class MonkeyPatch:
    """أصغر shim متوافق مع استخدامات monkeypatch الحالية في الاختبارات."""

    def __init__(self):
        self._undo = []

    def setattr(self, obj, name, value):
        sentinel = object()
        old = getattr(obj, name, sentinel)
        self._undo.append((obj, name, old, sentinel))
        setattr(obj, name, value)

    def delattr(self, obj, name):
        old = getattr(obj, name)
        self._undo.append((obj, name, old, object()))
        delattr(obj, name)

    def setenv(self, name, value):
        self._undo.append((os.environ, name, os.environ.get(name), None))
        os.environ[name] = value

    def delenv(self, name):
        self._undo.append((os.environ, name, os.environ.get(name), None))
        os.environ.pop(name, None)

    def undo(self):
        for obj, name, old, sentinel in reversed(self._undo):
            if obj is os.environ:
                if old is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = old
            elif old is sentinel:
                try:
                    delattr(obj, name)
                except AttributeError:
                    pass
            else:
                setattr(obj, name, old)
        self._undo.clear()


def discover_ast(path):
    """(plain, methods, issues) من النص فقط، بلا تنفيذ أي كود."""
    return discover_source(path.read_text(encoding="utf-8"), str(path))


def discover_source(text, filename):
    """(plain, methods, issues) من نص الاختبار وحده، بلا تنفيذ أي كود."""
    tree = ast.parse(text, filename=filename)
    plain, methods, issues, allowed = [], [], [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name.startswith("test_"):
            plain.append(node.name)
            allowed.add(id(node))
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and item.name.startswith("test_"):
                    methods.append("%s.%s" % (node.name, item.name))
                    allowed.add(id(item))
                    if isinstance(item, ast.AsyncFunctionDef):
                        issues.append(
                            "%s.%s is an async method: unittest does not "
                            "await it, so it would pass without running"
                            % (node.name, item.name))
    for names in (plain, methods):
        for name, count in sorted(collections.Counter(names).items()):
            if count > 1:
                issues.append("%s defined %d times (later definition "
                              "shadows the earlier one)" % (name, count))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name.startswith("test_") and id(node) not in allowed:
            issues.append("%s (line %d) is nested or conditional: not a "
                          "module-level function or direct class method, "
                          "so it would never be collected"
                          % (node.name, node.lineno))
    return plain, methods, issues


class BaseUnavailable(Exception):
    """There is no commit to compare the tree against, so the check cannot run.

    A check that cannot be made is a problem, not a pass: a tree compared with
    itself matches by construction and would read as coverage.
    """


def _git(*args):
    return subprocess.run(["git"] + list(args), cwd=str(ROOT),
                          capture_output=True, check=False)


def _decoded(completed, what):
    """git's stdout as text, or a refusal that names which value could not be read.

    A value that is not UTF-8 is not a commit id this runner can name, and the
    comparison it feeds is a comparison about which base to compare against. So
    it refuses here, with the value named, rather than reaching a comparison as
    replacement text: a base we cannot decode is a base we cannot establish.
    """
    try:
        return completed.stdout.decode("utf-8").strip()
    except UnicodeDecodeError:
        raise BaseUnavailable(
            "the %s could not be decoded as UTF-8, so there is no base to "
            "compare against; the bytes git printed there do not name a commit "
            "this runner can read" % what)


# المعرّفات في git نوعين: sha1 (٤٠ حرف) وsha256 (٦٤). المستودع ده sha1،
# بس فحص بيرفض معرّف sha256 صحيح هو فحص غلط - فالاتنين مقبولين.
_SHA_SHAPE = re.compile(r"\A(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")


def _sha_or_refuse(value, what):
    """A commit id, or a refusal that names the value and what was expected.

    The value comes from a subprocess and goes on to be compared with another
    commit id and then passed to another subprocess. A value that is not forty
    or sixty-four hexadecimal characters is not a commit id, and it refuses
    here rather than reaching either.
    """
    if not _SHA_SHAPE.match(value or ""):
        raise BaseUnavailable(
            "the %s is not a forty or sixty-four character hexadecimal commit "
            "id (%r), so there is no base to compare against"
            % (what, (value or "")[:80]))
    return value




def is_test_file(rel):
    """True for the files the runner discovers: tests/**/test_*.py."""
    parts = rel.split("/")
    return (len(parts) >= 2 and parts[0] == "tests"
            and parts[-1].startswith("test_") and parts[-1].endswith(".py")
            and "__pycache__" not in parts)


def resolve_base(explicit=""):
    """The commit the tree is compared against.

    An explicit --base wins. In CI the base is the commit before the checkout:
    on a pull request and in the merge queue the checkout is the merge commit,
    whose first parent is the tree it was merged into, and on a push it is the
    main that was there before. Locally it is the fork point with origin/main,
    so a loss anywhere on the branch is caught rather than only the last commit's.

    A base that is this checkout is refused rather than used: a tree compared
    with itself can only match, and a check that cannot fail is worse than none.
    """
    if "\x00" in (explicit or ""):
        # قيمة فيها NUL مش revision: git ما يقبلهاش، وsubprocess بيرمي ValueError
        # على الوسيط نفسه. الدالة دي بتوعد بنوع رفض واحد، فبترفض هي قبل أي نداء.
        raise BaseUnavailable(
            "--base %r has a NUL byte, which no revision can contain; it is "
            "refused here rather than reaching git" % (explicit or "")[:80])
    head = _git("rev-parse", "--verify", "HEAD")
    if head.returncode != 0:
        raise BaseUnavailable(
            "this checkout has no git commit (git rev-parse HEAD: %s)"
            % head.stderr.decode("utf-8", "replace").strip())
    head_sha = _sha_or_refuse(_decoded(head, "head commit id"), "head commit id")

    def commit_of(rev):
        # `--end-of-options` بيخلّي git يقرا القيمة كـrev حتى لو بتبدأ بـ`-`،
        # فما فيش داعي لرفض اسم ref حقيقي زي `refs/heads/-dash`.
        wanted = _git("rev-parse", "--verify", "--end-of-options",
                      rev + "^{commit}")
        if wanted.returncode != 0:
            return None
        found = _sha_or_refuse(_decoded(wanted, "commit id for %r" % rev),
                               "commit id for %r" % rev)
        return found if found and found != head_sha else None

    if explicit:
        rev = commit_of(explicit)
        if rev is None:
            raise BaseUnavailable(
                "--base %s is not a commit in this checkout, or it is this "
                "checkout itself; a tree compared with itself can only match"
                % explicit)
        return rev
    # CI first: a run in Actions has the base commit in the object store and
    # that is the tree the merge was actually built on.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        rev = commit_of("HEAD^")
        if rev is not None:
            return rev
        raise BaseUnavailable(
            "this Actions checkout has no parent commit, so there is no base "
            "to compare against; check out with full history (fetch-depth: 0)"
            " and pass --base if the base is a different ref")
    fork = _git("merge-base", "HEAD", "origin/main")
    if fork.returncode == 0:
        rev = _sha_or_refuse(_decoded(fork, "merge-base commit id"),
                             "merge-base commit id")
        if rev and rev != head_sha:
            return rev
    rev = commit_of("HEAD^")
    if rev is not None:
        return rev
    raise BaseUnavailable(
        "no base commit: origin/main is absent or is this commit, and this "
        "checkout has no parent commit; pass --base <rev>")


def base_sources(rev):
    """{rel: text} for every test file in rev, read from the object store.

    One git process for the whole tree: the inventory is built from the base
    commit itself, so no file in the working tree stands in for it.
    """
    archive = _git("archive", "--format=tar", rev, "--", "tests")
    if archive.returncode != 0:
        message = archive.stderr.decode("utf-8", "replace").strip()
        if "did not match" in message:
            # جرد صفر اختبار بيخلّي كل شيل «مبرَّر» وكل فقد غير مرئي، فغياب
            # tests/ في الـbase خطأ صريح مش جرد فاضي.
            raise BaseUnavailable(
                "the base commit %s has no tests/ directory: an inventory of "
                "zero tests would justify every removal and hide every loss, "
                "so this is an error rather than an empty inventory" % rev[:12])
        raise BaseUnavailable("git archive %s failed: %s" % (rev, message))
    sources = {}
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        for member in tar.getmembers():
            if not member.isfile() or not is_test_file(member.name):
                continue
            handle = tar.extractfile(member)
            if handle is None:
                continue
            # الملف اللي مش UTF-8 في الـbase ما بيتقريش بـreplace: الجرد اللي
            # بيتقارن بيه الشجرة لازم يبقى جرد الملف اللي في الـbase فعلًا، وملف
            # اتغيّرت بايتاته بيبقى ملف تاني - فبيترفض بالاسم، زي ما الشجرة
            # بترفضه (وهي بتسجّله «ما اتنفذش» وبتفشل الرن).
            try:
                sources[member.name] = handle.read().decode("utf-8")
            except UnicodeDecodeError:
                raise BaseUnavailable(
                    "the test file %s in the base commit %s is not UTF-8, so the "
                    "inventory of it cannot be read; decoding it with replacement "
                    "would compare a different file" % (member.name, rev[:12]))
    if not sources:
        raise BaseUnavailable(
            "the base commit %s has tests/ but no test file in it: an empty "
            "inventory would justify every removal and hide every loss, so "
            "this is an error rather than an empty inventory" % rev[:12])
    return sources


def inventory_from_sources(sources):
    """{rel: set(test names)} from {rel: text}, AST only."""
    inventory = {}
    for rel, text in sources.items():
        plain, methods, _ = discover_source(text, rel)
        inventory[rel] = set(plain) | set(methods)
    return inventory


def name_counts(inventory):
    """{test name: count} over the whole tree, not per file.

    The inventory is of the tree, so a test moved from one file to another is
    the same test and a move is not a removal. A name alone is still not an
    identifier - two files can each define `test_x` - so the count is part of
    it: deleting one of a pair leaves the count one lower and is caught, and
    deleting both is caught as two.
    """
    counts = collections.Counter()
    for rel in inventory:
        for name in inventory[rel]:
            counts[name] += 1
    return counts


def lost_tests(tree_inventory, base_inventory, scope=None):
    """{name: {"count": n, "files": [...]}} in the base commit, missing from the tree.

    Compared as counts over the whole tree, so a move between files is not a
    loss and one of two same-named tests going missing is. `scope` limits the
    base side to those files, for a selected run that only judges what it ran.
    """
    base_counts = collections.Counter()
    files = {}
    for rel in sorted(base_inventory):
        if scope is not None and rel not in scope:
            continue
        for name in base_inventory[rel]:
            base_counts[name] += 1
            files.setdefault(name, []).append(rel)
    tree_counts = name_counts(tree_inventory)
    lost = {}
    for name in sorted(base_counts):
        missing = base_counts[name] - tree_counts.get(name, 0)
        if missing > 0:
            lost[name] = {"count": missing, "files": files[name]}
    return lost


def load_removals(path=None):
    """{key: reason} of tests removed on purpose.

    A key is `tests/test_x.py` for a whole file, or
    `tests/test_x.py::test_name` (and `::Class.test_name`) for one test.
    """
    path = REMOVALS_PATH if path is None else path
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        raise ValueError("%s is not valid JSON\n%s"
                         % (path, traceback.format_exc()))
    if not isinstance(data, dict):
        raise ValueError("%s is not a JSON object" % path)
    for key, reason in data.items():
        if not isinstance(key, str) or not isinstance(reason, str):
            raise ValueError("%s has a non-string key or reason: %r"
                             % (path, key))
    return data


def base_removals(rev):
    """{key: reason} as the base commit has it, so a new entry can be judged.

    An entry the base already carries is history: the test it names is gone from
    the base too, so nothing can match it there, and failing it would fail every
    later pull request. An entry added in this change is a claim that a removal
    is happening now, and a claim that names nothing is a record that cannot
    fail - so it is judged here, and it can.
    """
    if not rev:
        return {}
    rel = REMOVALS_PATH.relative_to(ROOT).as_posix()
    shown = _git("show", "%s:%s" % (rev, rel))
    if shown.returncode != 0:
        return {}
    try:
        data = json.loads(shown.stdout.decode("utf-8", "replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def loss_problems(lost, removals, base_inventory, tree_inventory, scope=None,
                  inherited=None):
    """(problems, warnings) for tests that went missing without a reason.

    A loss with no entry fails, and an entry whose test is back in the tree
    fails too, so the record cannot rot into a list of sentences nobody
    rereads. An entry is history: once a removal has landed, later commits no
    longer see it in the base, so an entry is not judged against the base.

    An entry the base does not have is new in this change, and a new entry that
    matches nothing anywhere fails: it names a removal that did not happen, and
    a record that can never match is a note pretending to be a check. An entry
    the base already carries keeps the warning, because a two-year-old removal
    looks exactly like a typo from here.
    """
    inherited = set(inherited or ())
    problems = []
    warnings = []
    covered = collections.Counter()
    for key in sorted(removals):
        reason = removals[key].strip()
        rel, name = key.split("::", 1) if "::" in key else (key, "")
        if not reason:
            problems.append("REMOVAL WITHOUT A REASON %s: %s names it and does "
                            "not say why" % (key, REMOVALS_PATH.name))
            continue
        if scope is not None and rel not in scope:
            continue          # a selected run only judges the files it ran
        if name:
            if name in tree_inventory.get(rel, set()):
                problems.append("STALE REMOVAL %s: the test is in the tree, so "
                                "the entry records a removal that did not "
                                "happen; delete the entry or remove the test"
                                % key)
                continue
            if rel not in base_inventory or name not in base_inventory[rel]:
                # مدخل مش مطابق ما بيعفيش حاجة: الرصيد بيتحسب من مطابقة حقيقية
                # في جرد الـbase، مش من وجود سطر في الملف.
                if key in inherited:
                    warnings.append("removal entry %s matches no test in the "
                                    "tree or in %s, so it covers nothing; it is "
                                    "either history or a typo"
                                    % (key, "the base commit"))
                else:
                    problems.append(
                        "REMOVAL NAMES NOTHING %s: the entry is new in this "
                        "change and names no test in the tree or in %s, so it "
                        "records a removal that did not happen and can never "
                        "fail; name the test it removed or delete the entry"
                        % (key, "the base commit"))
                continue
            covered[name] += 1
        else:
            if rel in tree_inventory:
                problems.append("STALE REMOVAL %s: the file is in the tree, so "
                                "the entry records a removal that did not "
                                "happen; delete the entry or remove the file"
                                % key)
                continue
            if rel not in base_inventory:
                if key in inherited:
                    warnings.append("removal entry %s matches no file in the tree "
                                    "or in the base commit; it is either history "
                                    "or a typo" % key)
                else:
                    problems.append(
                        "REMOVAL NAMES NOTHING %s: the entry is new in this "
                        "change and names no file in the tree or in the base "
                        "commit, so it records a removal that did not happen "
                        "and can never fail; name the file it removed or delete "
                        "the entry" % key)
            for missing in base_inventory.get(rel, set()):
                covered[missing] += 1
    for name in sorted(lost):
        remaining = lost[name]["count"] - covered[name]
        if remaining <= 0:
            continue
        problems.append(
            "LOST %s: %d of them in the base commit and not in the tree "
            "(the base has it in %s); put it back, or record the removal with "
            "its reason in %s"
            % (name, remaining, ", ".join(lost[name]["files"]),
               REMOVALS_PATH.name))
    return problems, warnings


def load_module(path):
    name = "subflow_test_" + "_".join(path.relative_to(ROOT).parts)[:-3] \
        if path.is_relative_to(ROOT) else "subflow_test_" + path.stem
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # خطأ هنا = فشل import صريح عند المستدعي
    return module


def progress_writer(progress):
    """Records the test that is running now, so a killed child still names it.

    A child killed at the deadline writes no result file, so the parent's only
    evidence about where it stopped is this sidecar. One line per start, opened
    and flushed per write: the kill does not wait for a buffer to drain.
    """
    if not progress:
        return lambda _tid: None

    def note(tid):
        try:
            with open(progress, "a", encoding="utf-8") as handle:
                handle.write(str(tid) + "\n")
                handle.flush()
        except OSError:
            pass
    return note


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.executed = []          # ids بترتيب التنفيذ
        self.skipped_ids = {}       # id -> سبب
        self.counts = {"pass": 0, "fail": 0, "error": 0, "skip": 0,
                       "expected_failure": 0, "unexpected_success": 0}
        self._subtest_failed = set()
        self.timings = {}           # id -> ثواني
        self._started = {}

    def startTest(self, test):
        self._started[test] = time.monotonic()
        super().startTest(test)

    def stopTest(self, test):
        super().stopTest(test)
        started = self._started.pop(test, None)
        if started is not None:
            self.timings[self._tid(test)] = time.monotonic() - started

    @staticmethod
    def _tid(test):
        parent = getattr(test, "test_case", None)  # _SubTest
        if parent is not None:
            return "%s.%s %s" % (type(parent).__name__,
                                 parent._testMethodName,
                                 test._subDescription())
        method = getattr(test, "_testMethodName", None)
        if method:
            return "%s.%s" % (type(test).__name__, method)
        return test.id()

    def _record(self, test, status):
        # _ErrorHolder (setUpClass/setUpModule): خطأ صريح، لكنه ليس
        # اختبارًا منفَّذًا — الطرق نفسها تظهر في حارس "مفوّت".
        if getattr(test, "_testMethodName", None) is None:
            self.counts[status] += 1
            return
        tid = self._tid(test)
        if tid in self._subtest_failed and status == "fail":
            return  # سُجّلت أصلًا عند فشل subTest
        self.executed.append(tid)
        self.counts[status] += 1

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            tid = self._tid(test)
            if tid not in self._subtest_failed:
                self._subtest_failed.add(tid)
                self.executed.append(tid)
                self.counts["fail"] += 1

    def addSuccess(self, test):
        self._record(test, "pass"); super().addSuccess(test)

    def addFailure(self, test, err):
        self._record(test, "fail"); super().addFailure(test, err)

    def addError(self, test, err):
        self._record(test, "error"); super().addError(test, err)

    def addSkip(self, test, reason):
        self._record(test, "skip")
        self.skipped_ids[self._tid(test)] = reason
        super().addSkip(test, reason)

    def addExpectedFailure(self, test, err):
        self._record(test, "expected_failure")
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self._record(test, "unexpected_success")
        super().addUnexpectedSuccess(test)


def run_plain(module, name):
    """يرجع (status, detail): pass|fail|error|skip."""
    fn = getattr(module, name, None)
    if fn is None or not callable(fn):
        return "error", "discovered by AST but missing after import"
    params = [p for p in inspect.signature(fn).parameters.values()
              if p.default is inspect.Parameter.empty
              and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    kwargs, patch, tmp = {}, None, None
    for p in params:
        if p.name == "monkeypatch":
            patch = MonkeyPatch(); kwargs[p.name] = patch
        elif p.name == "tmp_path":
            tmp = tempfile.TemporaryDirectory(); kwargs[p.name] = Path(tmp.name)
        else:
            return "error", "unsupported fixture %r (add shim or convert test)" % p.name
    try:
        result = fn(**kwargs)
        if inspect.iscoroutine(result):
            asyncio.run(result)
        return "pass", ""
    except unittest.SkipTest as exc:
        return "skip", str(exc)
    except AssertionError:
        return "fail", traceback.format_exc()
    except Exception:
        return "error", traceback.format_exc()
    finally:
        if patch:
            patch.undo()
        if tmp:
            tmp.cleanup()


def validate_explicit_skips():
    problems = []
    for test_id, reason in sorted(EXPLICIT_SKIPS.items()):
        if "*" in test_id or "?" in test_id:
            problems.append("EXPLICIT_SKIPS entry %r is a pattern; only "
                            "exact full test names are allowed" % test_id)
        elif "::" not in test_id or "test_" not in test_id.split("::", 1)[1]:
            problems.append("EXPLICIT_SKIPS entry %r is not a full "
                            "'tests/<file>::<test name>' id" % test_id)
        if not isinstance(reason, str) or not reason.strip():
            problems.append("EXPLICIT_SKIPS entry %r has no reason" % test_id)
    return problems


def build_suite(module, methods):
    """Suite من الطرق المعرفة بـdef في هذا الملف فقط.

    loadTestsFromModule يجمع أيضًا classes مستوردة وطرقًا موروثة
    وwrapper classes تلصق الدوال العادية كـstaticmethod (نمط
    ProjectStoreTests/ProjectControllerTests لخدمة unittest
    discover) — فيُشغَّل الاختبار مرتين ويظهر «منفَّذ غير مكتشف».
    هنا: class معرفة في الوحدة نفسها + طريقة معرفة بـdef فيها فقط؛
    الدوال العادية يشغلها run_plain مرة واحدة. أي class لا تصلح
    مشكلة صريحة، لا تخطٍّ صامت.
    """
    suite = unittest.TestSuite()
    problems = []
    by_class = {}
    for mid in methods:
        cls_name, _, method = mid.rpartition(".")
        by_class.setdefault(cls_name, []).append(method)
    for cls_name in sorted(by_class):
        cls = getattr(module, cls_name, None)
        if cls is None or not inspect.isclass(cls) \
                or not issubclass(cls, unittest.TestCase) \
                or cls.__module__ != module.__name__:
            problems.append(
                "%s is not a TestCase class defined in this module; "
                "its %d AST method(s) cannot run as TestCase tests"
                % (cls_name, len(by_class[cls_name])))
            continue
        for method in by_class[cls_name]:
            suite.addTest(cls(method))
    return suite, problems


REQUIRED_PYTHON = (3, 11)
# مهلة كل ملف على حدة: ملف بيعلّق ما يوقفش الشارد، يتقتل ويتسجل
# فشل صريح باسمه ووقته، والشغل يكمّل. 300 ثانية أكبر من أبطأ ملف في الشجرة.
DEFAULT_FILE_TIMEOUT = 300


def python_version_text(version_info=None):
    """The interpreter version as `3.11.8`, without trusting what it returns."""
    info = sys.version_info if version_info is None else version_info
    try:
        return "%d.%d.%d" % tuple(info[:3])
    except Exception:
        return "an unreadable version"


def python_version_problem(version_info=None):
    """None when this interpreter matches the Windows build, else the reason.

    The tests run on 3.11 in Windows CI, so a local run on another minor
    version can pass for reasons CI will never see, and a missing
    TestCase.enterContext on 3.10 shows up as a load error rather than as
    "the interpreter is wrong". Anything unreadable counts as a mismatch:
    a check that cannot be made must not let tests run on an unknown Python.
    """
    info = sys.version_info if version_info is None else version_info
    try:
        major, minor = tuple(info[:2])
    except Exception:
        return "the Python version could not be read"
    if (major, minor) != REQUIRED_PYTHON:
        return ("tests must run on Python %d.%d to match Windows CI, not %s"
                % (REQUIRED_PYTHON[0], REQUIRED_PYTHON[1],
                   python_version_text(info)))
    return None



def run_one(path, rel, progress=None):
    """Runs one test file here and returns everything the caller must know.

    This is the only place a file is executed. main() calls it directly for a
    normal run and, when a per-file deadline is set, calls it inside a child
    process (--exec-one) so a file that never returns can be killed without
    taking the rest of the shard down with it.
    """
    outcome = {"rel": rel, "problems": [], "totals": {}, "timings": {},
               "executed": [], "skipped": {}, "baseline": None,
               "parse_failed": False, "import_failed": False,
               "executed_file": False, "issues": 0,
               "discovered": 0, "plain": 0, "methods": 0}
    try:
        plain, methods, issues = discover_ast(path)
    except Exception:
        outcome["parse_failed"] = True
        outcome["problems"].append("%s: AST parse failed (file NOT executed)\n%s"
                                   % (rel, traceback.format_exc()))
        print("FILE NOT EXECUTED %s (parse failed)" % rel)
        return outcome
    outcome["baseline"] = {"plain": len(plain), "methods": len(methods)}
    outcome["discovered"] = len(plain) + len(methods)
    outcome["plain"] = len(plain)
    outcome["methods"] = len(methods)
    outcome["issues"] = len(issues)
    discovered = set(plain) | set(methods)
    for issue in issues:
        outcome["problems"].append("%s: %s" % (rel, issue))
    executed = []

    try:
        module = load_module(path)
    except Exception:
        outcome["import_failed"] = True
        outcome["problems"].append(
            "%s: IMPORT FAILED (explicit failure, not a skip); "
            "%d discovered test(s) NOT executed: %s\n%s"
            % (rel, len(discovered), sorted(discovered),
               traceback.format_exc()))
        outcome["totals"]["error"] = outcome["totals"].get("error", 0) + 1
        print("FILE NOT EXECUTED %s (import failed) "
              "tests discovered=%d executed=0" % (rel, len(discovered)))
        return outcome
    outcome["executed_file"] = True

    try:
        suite, suite_problems = build_suite(module, methods)
        for problem in suite_problems:
            outcome["problems"].append("%s: %s" % (rel, problem))
        note = progress_writer(progress)

        class ProgressResult(RecordingResult):
            def startTest(self, test):
                note(RecordingResult._tid(test))
                super().startTest(test)

        runner = unittest.TextTestRunner(verbosity=1,
                                         resultclass=ProgressResult)
        result = runner.run(suite)
    except Exception:
        outcome["problems"].append("%s: TestCase suite failed to run\n%s"
                                   % (rel, traceback.format_exc()))
        outcome["totals"]["error"] = outcome["totals"].get("error", 0) + 1
        result = None
    if result is not None:
        executed += result.executed
        for tid, seconds in result.timings.items():
            outcome["timings"][tid] = seconds
        for status, count in result.counts.items():
            outcome["totals"][status] = outcome["totals"].get(status, 0) + count
        for test, detail in result.failures:
            outcome["problems"].append("%s::%s FAIL\n%s"
                                       % (rel, RecordingResult._tid(test), detail))
        for test, detail in result.errors:
            outcome["problems"].append("%s::%s ERROR\n%s"
                                       % (rel, RecordingResult._tid(test), detail))
        for test in result.unexpectedSuccesses:
            outcome["problems"].append(
                "%s::%s UNEXPECTED SUCCESS (expectedFailure "
                "that now passes is a failure, not a pass)"
                % (rel, RecordingResult._tid(test)))
        for mid, reason in result.skipped_ids.items():
            outcome["skipped"][mid] = reason

    note = progress_writer(progress)
    for name in plain:
        note(name)
        plain_started = time.monotonic()
        status, detail = run_plain(module, name)
        outcome["timings"][name] = time.monotonic() - plain_started
        executed.append(name)
        outcome["totals"][status] = outcome["totals"].get(status, 0) + 1
        if status == "skip":
            outcome["skipped"][name] = detail
        elif status in ("fail", "error"):
            outcome["problems"].append("%s::%s %s\n%s"
                                       % (rel, name, status.upper(), detail))
        print("%s %s::%s" % (status.upper(), rel, name))

    outcome["executed"] = executed
    missing = discovered - set(executed)
    extra = set(executed) - discovered
    dupes = {x for x in executed if executed.count(x) > 1}
    if missing:
        outcome["problems"].append("%s: %d discovered but NOT executed: %s"
                                   % (rel, len(missing), sorted(missing)))
    if extra:
        outcome["problems"].append("%s: executed but not in AST (inherited, "
                                   "imported, or dynamic?): %s"
                                   % (rel, sorted(extra)))
    if dupes:
        outcome["problems"].append("%s: executed more than once: %s"
                                   % (rel, sorted(dupes)))
    print("%s: tests discovered=%d executed=%d (plain=%d methods=%d)"
          % (rel, len(plain) + len(methods), len(executed),
             len(plain), len(methods)))
    # ملف بيتفتح وما بيجمعش ولا حالة: الملف بيتعدّ executed، والجولة بتقول
    # «كل ملف اشتغل» وهي ما شغّلتش فيه حاجة. ده مش ملف ناجح، ده ملف فاضي -
    # والفرق بينهم هو اللي بيخلّي «أخضر» تعني حاجة.
    if not plain and not methods:
        outcome["problems"].append(
            "%s: collected no tests at all - the file was imported and counts as "
            "executed, so a green run says this file ran while it ran nothing"
            % rel)
    # ملف كل حالاته متخطّية بسبب مسجّل: مش رفض - `EXPLICIT_SKIPS` موجود عشان
    # التخطي يبقى قرارًا بسبب - لكنه ملف ما شغّلش حاجة، ولازم يتقال بالاسم
    # والسبب في الملخص، وإلا «كل ملف اشتغل» جملة صحيحة بتضلّل.
    counts = outcome.get("totals") or {}
    ran = (counts.get("pass") or 0) + (counts.get("fail") or 0) + \
          (counts.get("error") or 0) + (counts.get("expected_failure") or 0) + \
          (counts.get("unexpected_success") or 0)
    if (plain or methods) and not ran and counts.get("skip"):
        outcome["ran_nothing"] = sorted(set(outcome.get("skipped", {}).values()))
    return outcome


def kill_tree(process):
    """Kills the per-file child and anything it started (ffmpeg, Qt helpers).

    Killing only the direct child would leave a grandchild holding the pipe and
    the shard would still hang, so the whole process tree goes.
    """
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        else:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except Exception:
        try:
            process.kill()
        except Exception:
            pass


def run_one_in_child(rel, timeout):
    """Runs one file in its own process with a deadline; never raises on hang.

    Returns {"timed_out", "seconds", "stdout", "stdout_unread", "outcome",
    "exit"}. A file that hits the deadline is reported as timed_out so the caller
    can record it as an explicit timeout and keep going with the rest of the
    shard. stdout_unread is true when the pipe never closed inside the grace, so
    stdout holds nothing and its length says nothing about what was written.
    """
    handle, out_path = tempfile.mkstemp(prefix="one-file-", suffix=".json")
    os.close(handle)
    handle, progress_path = tempfile.mkstemp(prefix="one-file-progress-", suffix=".txt")
    os.close(handle)
    command = [sys.executable, "-X", "faulthandler", "-u",
               str(Path(__file__).resolve()), "--exec-one", rel,
               "--out", out_path, "--progress", progress_path]
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONFAULTHANDLER="1")
    started = time.monotonic()
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="backslashreplace", env=env,
        start_new_session=(os.name != "nt"),
        creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP
                       if os.name == "nt" else 0))
    timed_out = False
    output_unread = False
    try:
        output, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(process)
        try:
            output, _ = process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            # شيء بدأه الطفل فضل ماسك الأنبوب بعد ما مات، فمش عارفين هو كتب
            # إيه ولا قد إيه. بنقول كده بالكلام بدل ما نطبع صفر كأنه قياس.
            output = ""
            output_unread = True
    seconds = time.monotonic() - started
    outcome = None
    if not timed_out:
        try:
            outcome = json.loads(Path(out_path).read_text(encoding="utf-8"))
        except Exception:
            outcome = None
    try:
        os.unlink(out_path)
    except OSError:
        pass
    where = ""
    try:
        lines = [line.strip() for line in
                 Path(progress_path).read_text(encoding="utf-8",
                                               errors="replace").splitlines()
                 if line.strip()]
        where = lines[-1] if lines else ""
    except OSError:
        where = ""
    try:
        os.unlink(progress_path)
    except OSError:
        pass
    return {"timed_out": timed_out, "seconds": seconds,
            "stdout": output or "", "stdout_unread": output_unread,
            "outcome": outcome, "exit": process.returncode, "progress": where}


# أكواد استثناءات ويندوز اللي بتوصل ككود خروج للعملية. الرقم لوحده مش
# بيقول إن العملية انهارت؛ الاسم هو اللي بيقول.
WINDOWS_EXCEPTION_CODES = {
    0xC0000005: "access violation",
    0xC000001D: "illegal instruction",
    0xC00000FD: "stack overflow",
    0xC000013A: "control-C / interrupted",
    0xC0000409: "fail fast (stack buffer overrun or a corrupted state)",
    0x80000003: "breakpoint",
}


def exit_explanation(code, windows=None):
    """الشكل اللي الكود بيوصل بيه، لما يكون موت عملية مش خروج عادي.

    POSIX بيوصّل قتل الإشارة سالب (-11 يعني SIGSEGV)، وويندوز بيوصّل كود
    استثناء زي 0xC0000005. الاتنين مش زي «الملف خرج بـ3»: القارئ بيحاول
    يفرّق انهيار من فشل، والرقم لوحده ما بيساعدهش. بترجع "" للكود العادي،
    فالرسالة بتفضل زي ما هي.
    """
    try:
        code = int(code)
    except (TypeError, ValueError):
        return ""
    if windows is None:
        windows = os.name == "nt"
    if code < 0:
        number = -code
        try:
            name = signal.Signals(number).name
        except Exception:
            name = "signal %d" % number
        return " (killed by signal %d, %s)" % (number, name)
    unsigned = code & 0xFFFFFFFF
    if windows and unsigned >= 0x80000000:
        name = WINDOWS_EXCEPTION_CODES.get(unsigned)
        if name:
            return " (0x%08X, a Windows exception code: %s)" % (unsigned, name)
        # رقم كبير لوحده مش دليل على انهيار: ممكن يكون كود خروج عادي كبير.
        # بنقول إننا مش عارفين الكود بدل ما نسميه استثناء.
        return (" (0x%08X, not a known exception code; the number alone does not "
                "say whether the process crashed or exited with this code)"
                % unsigned)
    return ""


FAILURE_LINE = re.compile(r"^(?P<rel>\S+?)::(?P<test>\S+) "
                           r"(?P<status>FAIL|ERROR|UNEXPECTED SUCCESS)\b")


def failing_lines(rel, outcome, child_exit):
    """سطر لكل تست مش ناجح: اسمه، ووقته، وكود خروج العملية اللي شغّلته.

    التست نفسه مالوش كود خروج - اللي ليه كود خروج هو عملية الملف. فالسطر
    بيقول الاتنين: التست اللي فشل، والكود اللي الملف مشي بيه، عشان اللي بيقرا
    السجل يعرف يوصل من السطر لعملية بعينها بدل ما يدوّر في بلوك طويل.
    """
    lines = []
    for problem in outcome.get("problems") or []:
        head = str(problem).split("\n", 1)[0]
        match = FAILURE_LINE.match(head)
        if not match:
            continue
        seconds = (outcome.get("timings") or {}).get(match.group("test"))
        spent = ("%.2fs" % seconds) if isinstance(seconds, (int, float)) \
            else "an unmeasured time"
        lines.append("%s %s::%s %s exit=%s"
                     % (match.group("status"), rel, match.group("test"),
                        spent, child_exit))
    return lines


def output_tail(text, max_lines=20, max_chars=2000):
    """آخر أسطر الطفل، عشان سبب الانهيار يفضل مع الخبر بدل ما يضيع.

    عملية بتموت في Qt teardown أو في إنهاء المفسّر بتطبع سببها في آخر سطر
    وبتخرج بكود غير صفر. من غير الأسطر دي الفشل بيقول «خرج بـ9» وبس، واللي
    بيقرا اللوج ما يعرفش ليه.
    """
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return "\n".join(lines[-max_lines:])[-max_chars:]


def main(argv):
    # Windows CI: stdout بترميز charmap ينهار عند طباعة مشكلة فيها
    # عربي (UnicodeEncodeError) فيخفي بقية المشاكل. UTF-8 صريح.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except Exception:
            pass
    # Validate the same Python minor version as the Windows build. Fails
    # closed: a version that cannot be read is a refusal, not a pass.
    try:
        problem = python_version_problem()
    except Exception:
        problem = "the Python version could not be read"
    if problem:
        try:
            # اسم المنتج بيتقرا من مكانه بعد ما الجذر يبقى على المسار: الملف ده
            # بيتشغّل من tools/، و brand.py في الجذر.
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            import brand
            print("%s %s (%s). No tests were run."
                  % (brand.PRODUCT_NAME, problem, sys.executable),
                  file=sys.stderr)
        except Exception:
            pass
        return 2
    # --marker ياخد مسار، فالمسار نفسه ما يتحسبش خيار مجهول
    # --marker ياخد مسار، والمسار ما يتحسبش خيار مجهول
    file_timeout = DEFAULT_FILE_TIMEOUT
    if "--file-timeout" in argv:
        index = argv.index("--file-timeout")
        if index + 1 >= len(argv):
            print("--file-timeout needs a number of seconds")
            return 2
        try:
            file_timeout = int(argv[index + 1])
        except ValueError:
            print("--file-timeout needs a number of seconds, not %r"
                  % argv[index + 1])
            return 2
        if file_timeout < 1:
            print("--file-timeout must be at least 1 second")
            return 2
        argv = argv[:index] + argv[index + 2:]
    exec_progress = ""
    if "--progress" in argv:
        index = argv.index("--progress")
        if index + 1 >= len(argv):
            print("--progress needs a path")
            return 2
        exec_progress = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    exec_one = ""
    if "--exec-one" in argv:
        index = argv.index("--exec-one")
        if index + 1 >= len(argv):
            print("--exec-one needs a test file")
            return 2
        exec_one = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    exec_out = ""
    if "--out" in argv:
        index = argv.index("--out")
        if index + 1 >= len(argv):
            print("--out needs a path")
            return 2
        exec_out = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    marker_path = ""
    if "--marker" in argv:
        index = argv.index("--marker")
        if index + 1 >= len(argv):
            print("--marker needs a path")
            return 2
        marker_path = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    unknown = [a for a in argv if a.startswith("--")
               and a not in ("--base", "--timings", "--check-baseline",
                             "--file-budgets", "--report")]
    if unknown:
        print("unknown option(s): %s" % ", ".join(unknown))
        print("usage: python tools/run_tests.py [--check-baseline] "
              "[--base rev] [--timings out.json] [--marker out.json] "
              "[--file-timeout SECONDS] "
              "[test files...]")
        return 2
    check_baseline = "--check-baseline" in argv
    base_option = ""
    if "--base" in argv:
        index = argv.index("--base")
        if index + 1 >= len(argv):
            print("--base needs a commit")
            return 2
        base_option = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    budgets_path = ""
    if "--file-budgets" in argv:
        index = argv.index("--file-budgets")
        if index + 1 >= len(argv):
            print("--file-budgets needs a path")
            return 2
        budgets_path = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    report_path = ""
    if "--report" in argv:
        index = argv.index("--report")
        if index + 1 >= len(argv):
            print("--report needs a path")
            return 2
        report_path = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    timings_path = ""
    if "--timings" in argv:
        index = argv.index("--timings")
        if index + 1 >= len(argv):
            print("--timings needs a path")
            return 2
        timings_path = argv[index + 1]
        argv = argv[:index] + argv[index + 2:]
    # ميزانية الملف: رقم من قياس، مش من «اللي يخلّي CI يعدّي». السقف العام
    # بيفضل زي ما هو، والملف اللي بياخد أكتر منه بياخد رقمه من هنا مع سببه.
    file_budgets = {}
    if budgets_path:
        try:
            with open(budgets_path, encoding="utf-8") as handle:
                raw_budgets = json.load(handle)
        except (OSError, ValueError) as error:
            print("could not read the per-file budgets: %s" % error)
            return 2
        for name, entry in raw_budgets.items():
            if name.startswith("_"):
                continue
            seconds = entry.get("seconds") if isinstance(entry, dict) else entry
            try:
                file_budgets[name] = int(seconds)
            except (TypeError, ValueError):
                print("budget for %s is not a number of seconds: %r"
                      % (name, seconds))
                return 2
    selected = [a for a in argv if not a.startswith("--")]
    if selected:
        files = [Path(a) if os.path.isabs(a) else ROOT / a for a in selected]
    else:
        files = sorted(p for p in TESTS_DIR.rglob("test_*.py")
                       if "__pycache__" not in p.parts)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if str(TESTS_DIR) not in sys.path:
        sys.path.insert(0, str(TESTS_DIR))

    # وضع الطفل: ملف واحد في عملية واحدة، والنتيجة في ملف JSON للأب.
    # الأب هو اللي بيحدد المهلة ويقتل، فمفيش حاجة هنا بتستنى للأبد.
    if exec_one:
        if not exec_out:
            print("--exec-one needs --out")
            return 2
        one_path = Path(exec_one) if os.path.isabs(exec_one) else ROOT / exec_one
        one_rel = (one_path.relative_to(ROOT).as_posix()
                   if one_path.is_relative_to(ROOT) else str(one_path))
        outcome = run_one(one_path, one_rel, progress=exec_progress)
        try:
            Path(exec_out).write_text(json.dumps(outcome), encoding="utf-8")
        except OSError as error:
            print("could not write the per-file result: %s" % error)
            return 2
        return 0

    problems = validate_explicit_skips()
    inventory = {}
    base_rev = ""
    base_error = ""
    try:
        base_rev = resolve_base(base_option)
    except BaseUnavailable as error:
        base_error = str(error)
    base_inventory = {}
    inherited_removals = set()
    if base_rev:
        try:
            base_inventory = inventory_from_sources(base_sources(base_rev))
            inherited_removals = set(base_removals(base_rev))
        except BaseUnavailable as error:
            base_error = str(error)
    totals = {"pass": 0, "fail": 0, "error": 0, "skip": 0,
              "expected_failure": 0, "unexpected_success": 0, "timeout": 0}
    actually_skipped = {}
    ran_nothing = {}           # rel -> أسباب التخطي المسجّلة، لملف ما شغّلش حاجة
    files_discovered = len(files)
    files_executed = 0
    files_import_failed = 0
    files_parse_failed = 0
    tests_discovered = 0
    tests_executed = 0
    discovery_complete = True
    test_timings = {}          # "file::Test.method" -> ثواني
    file_seconds = {}          # file -> مجموع ثواني الاختبارات فيه

    if not files:
        problems.append("no test files discovered under %s" % TESTS_DIR)
        discovery_complete = False
    # حارس *_test.py المنسي: في كل الأوضاع، بما فيها التشغيل المختار. التشغيل
    # المختار كان بيتخطّاه، فالشظية ما كانتش هتشوف ملف اتحاد في اسمه.
    if TESTS_DIR.is_dir():
        for stray in sorted(TESTS_DIR.rglob("*_test.py")):
            if "__pycache__" not in stray.parts:
                problems.append("%s matches *_test.py but is never "
                                "collected; rename it to test_*.py or "
                                "extend the runner explicitly"
                                % stray.relative_to(ROOT).as_posix())

    if check_baseline:
        # مقارنة الشجرة كلها بالـbase commit من الـAST فقط: بلا استيراد ولا
        # تنفيذ. دي اللي بتشتغل في وظيفة static، واللي بتضمن إن الشظايا — اللي
        # بتقارن ملفاتها المختارة بس — ما بتخفيش ملف اختفى أو طريقة اتشالت من
        # ملف لسه موجود. المرجع هو الـcommit نفسه، فمافيش ملف جرد في الـPR.
        found = {}
        for path in files:
            rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) \
                else str(path)
            try:
                plain, methods, issues = discover_ast(path)
            except Exception:
                problems.append("%s: could not be parsed\n%s"
                                % (rel, traceback.format_exc()))
                continue
            for issue in issues:
                problems.append("%s: %s" % (rel, issue))
            found[rel] = set(plain) | set(methods)
        if base_error:
            problems.append("inventory check could not run: %s" % base_error)
        else:
            try:
                removals = load_removals()
            except ValueError as error:
                problems.append(str(error))
                removals = {}
            lost = lost_tests(found, base_inventory)
            found_problems, warnings = loss_problems(lost, removals,
                                                      base_inventory, found,
                                                      inherited=inherited_removals)
            problems.extend(found_problems)
            for warning in warnings:
                print("WARNING %s" % warning)
        print("inventory check (AST only, no test executed): %d file(s), "
              "%d test(s) in the tree, %d file(s), %d test(s) in %s"
              % (len(found), sum(len(names) for names in found.values()),
                 len(base_inventory),
                 sum(len(names) for names in base_inventory.values()),
                 base_rev[:12] if base_rev else "the base (none)"))
        if problems:
            print("\n=== %d PROBLEM(S) ===" % len(problems))
            for problem in problems:
                print("-", problem)
            return 1
        print("OK: every test in the base commit is still in the tree.")
        return 0

    # كل ملف اتحط في الخطة، وكل ملف خلّص. الاتنين بيتقارنوا في الآخر: ملف دخل
    # القايمة وما خرجش منها معناه إن الجولة دي ما غطّتش الشغل اللي قالته،
    # والجولة اللي بتعدّي وهي ناقصة أسوأ من اللي بترجع حمراء.
    intended = []
    finished = set()
    timeouts = {}
    not_evaluated = []

    def write_artifacts():
        """التقرير والتوقيتات بيتكتبوا قبل أي خروج، مش في آخر اللفة بس.

        العيب: الملف اللي العملية بتاعته مشيت من غير نتيجة بيرجع 1 من نص اللفة،
        والكتابة كانت بعد المكان ده - فالخطوة اللي بتحفظ الملفات كانت بتلاقي
        الرف فاضي في الحالة اللي الملفات دي اتعملت عشانها بالظبط. الملفين
        بيتكتبوا دلوقتي من نفس الوظيفة، فاللي بيقرر إن الجولة خلصت مش بيقرر
        إن الملفات تتكتب.
        """
        if timings_path:
            # أرقام حقيقية بدل التخمين: كل اختبار بوقته، وكل ملف بمجموعه.
            # دي اللي بتغذي تقسيم الشظايا وأي تحقيق في بطء خطوة الاختبارات.
            try:
                with open(timings_path, "w", encoding="utf-8") as handle:
                    json.dump({"files": dict(sorted(file_seconds.items())),
                               "tests": dict(sorted(test_timings.items())),
                               # حقل مستقل: «مهلة» مش نوع فشل تاني، ومكانها
                               # في البيانات غير مكان الفشل العادي.
                               "timeouts": dict(sorted(timeouts.items()))},
                              handle, indent=1, sort_keys=False)
                print("timings written: %s" % timings_path)
            except OSError as error:
                problems.append("could not write timings: %s" % error)
        if report_path:
            # التقرير المكني: الـworkflow بيقراه عشان يقول «not evaluated» على
            # اللوحة بدل ما يسيبه يتقري كفشل أسيرشنات.
            try:
                with open(report_path, "w", encoding="utf-8") as handle:
                    json.dump({"ceiling": file_timeout,
                               "not_evaluated": not_evaluated,
                               "timeouts": dict(sorted(timeouts.items())),
                               "totals": dict(totals)}, handle, indent=1)
                print("report written: %s" % report_path)
            except OSError as error:
                problems.append("could not write the report: %s" % error)
    for path in files:
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) \
            else str(path)
        intended.append(rel)
        # اسم الملف قبل تشغيله، ومفروش فورًا: لو العملية ماتت في نص الملف،
        # آخر سطر في السجل بيقول أنهي ملف، بدل ما السجل يبقى بلوكات OK وخلاص
        print("RUN %s" % rel, flush=True)
        # 1) الجرد من الـAST في العملية الأب: بلا استيراد ولا تنفيذ. ده اللي
        #    بيغذي حارس الضياع (inventory) في نفس التشغيل، مش في وظيفة منفصلة،
        #    عشان الشظية ما تقدرش تخفي ملف اختفى.
        try:
            plain, methods, issues = discover_ast(path)
        except Exception:
            files_parse_failed += 1
            discovery_complete = False
            problems.append("%s: AST parse failed (file NOT executed)\n%s"
                            % (rel, traceback.format_exc()))
            print("FILE NOT EXECUTED %s (parse failed)" % rel)
            continue
        inventory[rel] = set(plain) | set(methods)
        # مشاكل الاستكشاف بتتبلّغ مرة واحدة، من العملية اللي بتنفّذ الملف
        # (run_one) — الأب بيقرا الـAST للجرد بس، فما بيكرّرش نفس السطر.
        if issues:
            discovery_complete = False

        # 2) التنفيذ في عملية لوحده، بمهلة لكل ملف: ملف بيتعلّق بيتقتل لوحده
        #    والشارد بيكمّل، ومافيش حالة بيئة بتتسرّب من ملف لملف.
        # الميزانية الخاصة بالملف لو مسجّلة، وإلا السقف العام زي ما هو.
        budget = file_budgets.get(rel, file_timeout)
        child = run_one_in_child(rel, budget)
        if child["stdout"]:
            print(child["stdout"], end="", flush=True)
        if child["timed_out"]:
            # تعليق = فشل صريح باسم الملف ووقته، مش skip، والشارد بيكمّل.
            # الحقل "timeout" منفصل عن "tests" في ملف التوقيتات عشان فرق
            # «فشل» و«مهلة» يبان في اللوج وفي البيانات.
            totals["timeout"] = totals.get("timeout", 0) + 1
            timeouts[rel] = round(child["seconds"], 1)
            # الملف ده ما اتقيّمش: مفيش أسيرشن فيه اتشغّل، فالصف الأحمر
            # اللي جاي منه هو «الشغل ما خلصش»، مش «التطبيق فشل».
            not_evaluated.append({"file": rel,
                                  "seconds": round(child["seconds"], 1),
                                  "budget": budget})
            print("NOT EVALUATED %s: killed at the %ds per-file budget "
                  "after %.1fs; nothing in this file was evaluated, so "
                  "this is not an assertion failure"
                  % (rel, budget, child["seconds"]), flush=True)
            file_seconds[rel] = round(child["seconds"], 1)
            # الملف اتكشفت اختباراته (الأب عنده الجرد) وما اتنفذتش، فبتتحسب
            # في «discovered» زي أي ملف تاني: الصفر كان بيوهم إن الملف فاضي.
            tests_discovered += len(plain) + len(methods)
            # السطر ده بيقول اللي الكود يقدر يثبته وبس: عدد الاختبارات من
            # جرد الأب، وإن الحارس ما اشتغلش، وحجم اللي الطفل كتبه. مش بيقول
            # كام واحد خلص ولا مين نجح: الطفل المقتول ما بيكتبش نتيجة،
            # وunittest بيطبع طرق الـTestCase نقط من غير أسماء.
            if child.get("stdout_unread"):
                written = ("The child's output could not be read after the "
                           "kill: something it started kept the pipe open past "
                           "the grace, so how much it had written is unknown")
            else:
                written = ("The child had written %d character(s) of output "
                           "when it was killed" % len(child["stdout"] or ""))
            if child.get("progress"):
                where = ("The child was in %s when it was killed"
                         % child["progress"])
            else:
                where = ("The child had written no test id, so it died before "
                         "the first test started")
            problems.append(
                "TIMEOUT %s: killed after %.1f second(s); the configured "
                "--file-timeout is %d. Recorded as an explicit timeout, not a "
                "skip. The parent's AST discovery found %d test(s) in this "
                "file; this line does not say how many of them ran, because a "
                "killed child writes no result and unittest prints TestCase "
                "methods as unnamed dots. The missing/extra/duplicate guard "
                "never ran for this file. %s. %s. The shard continued with "
                "the remaining files."
                % (rel, child["seconds"], file_timeout,
                   len(plain) + len(methods), written, where)
                + ("\nlast output from the child:\n%s" % output_tail(child["stdout"])
                   if output_tail(child["stdout"]) else ""))
            print("TIMEOUT %s after %.1fs (killed; the shard continues)"
                  % (rel, child["seconds"]), flush=True)
            finished.add(rel)
            continue
        outcome = child["outcome"]
        if outcome and outcome.get("ran_nothing"):
            ran_nothing[outcome.get("rel") or rel] = outcome["ran_nothing"]
        if outcome is None:
            # الملف مشي بكود 0 من جوّه العملية. ده بالظبط اللي كان بيحصل لما
            # اللفة نفسها كانت بتشتغل في عملية الأب: العملية مشيت والشغل ما
            # خلصش. بنعمل نفس الحاجة — وقفة هنا بلا علامة إتمام، فالشظية ما
            # تتقبلش، وكود الخروج هو كود العملية اللي مشيت (0)، مش نجاح.
            discovery_complete = False
            problems.append(
                "%s: the per-file runner exited %s%s without writing a result, "
                "so this file's tests are NOT accounted for; the run stops "
                "here as it did when the loop ran in this process"
                % (rel, child["exit"], exit_explanation(child["exit"]))
                + ("\nlast output from the child:\n%s" % output_tail(child["stdout"])
                   if output_tail(child["stdout"]) else ""))
            # الملفات بتتكتب قبل الخروج: ده بالظبط المسار اللي كان بيسيب الرف
            # فاضي، والخطوة اللي بتحفظ بتدور على ملفات مش موجودة.
            write_artifacts()
            print("\n=== %d PROBLEM(S) ===" % len(problems))
            for problem in problems:
                print("-", problem)
            # كود خروج العملية اللي مشيت (0 عادة) كان بيخلّي أي حد بيقرا
            # الكود لوحده يشوف نجاح. بنرجع 1: الجولة ما خلصتش، والعلامة
            # الغايبة هي نفسها اللي بتمنع الشظية من إنها تتقبل.
            return 1

        if child["exit"] != 0:
            # الملف كتب نتيجته وبعدين العملية مشيت بكود غير صفر. ملف النتيجة
            # بيوصف اللي خلص، مش إزاي العملية انتهت: اختبار بيعدّي وبعدين
            # بيموت في الإغلاق (Qt teardown، إنهاء المفسّر، خطأ فادح) بيسيب
            # pass في الملف، والمشغّل كان بيطبع TOTAL أخضر ويكتب العلامة،
            # فالشظية كانت بتقبل تشغيل فيه عملية ماتت. النتيجة بتتحسب زي ما
            # هي، والملف ما يعدّيش.
            tail = output_tail(child["stdout"])
            shape = exit_explanation(child["exit"])
            problems.append(
                "%s: the per-file runner wrote a result (pass=%d) and then "
                "exited %s%s. A file that passes and then dies during "
                "shutdown - Qt teardown, interpreter shutdown, a fatal error "
                "- leaves its passes in the result file, so the result says "
                "what had finished, not how the process ended. This file is "
                "not a pass, and the shard does not finish. A plain number "
                "here is the file's own exit code; a signal or an exception "
                "code means the process was killed, which is not a test "
                "failing.%s"
                % (rel, outcome["totals"].get("pass", 0), child["exit"], shape,
                   ("\nlast output from the child:\n%s" % tail) if tail
                   else "\nthe child wrote no output"))
            print("CHILD EXIT %s%s after writing a result for %s (not a pass)"
                  % (child["exit"], shape, rel), flush=True)

        # سطر لكل تست مش ناجح باسمه ووقته وكود خروج الملف: البلوكات الطويلة
        # تحت TOTAL ما بتقولش أي تست فشل ولا كم أخد، واللي بيقرا الشظية
        # الحمراء بيدوّر على السطر ده الأول.
        for line in failing_lines(rel, outcome, child["exit"]):
            print(line, flush=True)
        problems.extend(outcome["problems"])
        if outcome["parse_failed"]:
            files_parse_failed += 1
            discovery_complete = False
        if outcome["issues"]:
            discovery_complete = False
        if outcome["import_failed"]:
            files_import_failed += 1
        if outcome["executed_file"]:
            files_executed += 1
        tests_discovered += outcome.get("discovered", 0)
        tests_executed += len(outcome["executed"])
        for status, count in outcome["totals"].items():
            totals[status] = totals.get(status, 0) + count
        for tid, seconds in outcome["timings"].items():
            test_timings["%s::%s" % (rel, tid)] = seconds
            file_seconds[rel] = file_seconds.get(rel, 0.0) + seconds
        for mid, reason in outcome["skipped"].items():
            actually_skipped["%s::%s" % (rel, mid)] = reason
        finished.add(rel)

    # حارس التخطي الصريح: الاسم الكامل فقط، لا أنماط.
    for test_id, reason in sorted(actually_skipped.items()):
        if test_id not in EXPLICIT_SKIPS:
            problems.append("UNEXPLAINED SKIP %s (%s) — add its exact name "
                            "to EXPLICIT_SKIPS with a reason or fix the test"
                            % (test_id, reason))
    for test_id in sorted(EXPLICIT_SKIPS):
        if not selected and test_id not in actually_skipped:
            # تحذير ظاهر لا فشل: مدخل بيئي (Qt/ffmpeg غائب محليًا وحاضر
            # في CI) يظهر غير متخطٍّ في البيئة الأخرى، والاختبار اشتغل
            # فعلًا هناك فلا شيء مخفي — لكن يبقى مرئيًا للمراجعة.
            print("WARNING EXPLICIT_SKIPS entry %s did not skip here "
                  "(test ran; review whether the entry is still needed)"
                  % test_id)

    # حارس الجرد: نفس الحارس في التشغيل الكامل وفي التشغيل المختار، بس
    # مرجعه الـbase commit مش ملف متعهّد به. الشظية بتقارن الملفات اللي
    # شغلتها بس؛ اللي مش في نطاقها بيتغطى بـ--check-baseline في وظيفة
    # static على الشجرة كلها، واللي بيفشل لو مالوش base (مش بيعتبره نجاح).
    if base_error:
        print("NO BASE: the inventory check did not run in this process (%s). "
              "The static job runs it over the whole tree with "
              "--check-baseline, where a missing base is a failure. A green "
              "here is not inventory evidence: this process compared nothing, "
              "so nothing about the inventory is proved by it." % base_error)
    else:
        scope = set(inventory) if selected else None
        try:
            removals = load_removals()
        except ValueError as error:
            problems.append(str(error))
            removals = {}
        lost = lost_tests(inventory, base_inventory, scope)
        found_problems, warnings = loss_problems(lost, removals, base_inventory,
                                                 inventory, scope,
                                                 inherited=inherited_removals)
        problems.extend(found_problems)
        for warning in warnings:
            print("WARNING %s" % warning)

    unaccounted = [rel for rel in intended if rel not in finished]
    if unaccounted:
        problems.append(
            "scheduled but never finished, so this run did not cover what it "
            "said it would: %s" % ", ".join(unaccounted))
    print("FILES discovered=%d executed=%d import_failed=%d parse_failed=%d "
          "timed_out=%d" % (files_discovered, files_executed,
                            files_import_failed, files_parse_failed,
                            len(timeouts)))
    for rel, seconds in sorted(timeouts.items()):
        print("TIMEOUT FILE %s after %.1fs (killed; shard continued)"
              % (rel, seconds))
    print("TESTS discovered=%d executed=%d" % (tests_discovered, tests_executed))
    if ran_nothing:
        print("FILES ran_nothing=%d (sanctioned skips, named with their reason)"
              % len(ran_nothing))
        for rel in sorted(ran_nothing):
            reason = "; ".join(ran_nothing[rel]) or "no reason recorded"
            print("  RAN NOTHING %s - %s" % (rel, reason))
    write_artifacts()
    if timings_path:
        slowest = sorted(test_timings.items(), key=lambda item: -item[1])[:15]
        print("slowest tests:")
        for name, seconds in slowest:
            print("  %7.2fs %s" % (seconds, name))
        slow_files = sorted(file_seconds.items(), key=lambda item: -item[1])[:10]
        print("slowest files:")
        for name, seconds in slow_files:
            print("  %7.2fs %s" % (seconds, name))
    print("TOTAL pass=%(pass)d fail=%(fail)d error=%(error)d skip=%(skip)d "
          "expected_failure=%(expected_failure)d "
          "unexpected_success=%(unexpected_success)d timeout=%(timeout)d"
          % totals)
    if problems:
        print("\n=== %d PROBLEM(S) ===" % len(problems))
        for p in problems:
            print("-", p)
        return 1
    # آخر حاجة بيعملها الrunner: علامة إن الجولة دي وصلت لآخرها وعدّت. الملف
    # بيتكتب بعد كل الفحوصات، فغيابه معناه إن العملية ماتت في النص - وساعتها
    # كود خروج 0 ما ينفعش يعدّي، لأن الشغل اللي قال إنه عمله ما اتعملش.
    if marker_path:
        try:
            with open(marker_path, "w", encoding="utf-8") as out:
                json.dump({"scheduled": len(intended),
                           "finished": len(finished),
                           "files": intended}, out, ensure_ascii=False, indent=1)
        except Exception as error:
            print("could not write the completion marker: %s" % error)
            return 1
    # الجملة الأخيرة بتقول اللي اتعمل فعلًا: لما مفيش base، الجرد ما اتقارنش،
    # و«كل تست في الـbase لسه موجود» كانت بتتقال من غير ما حد يقارن حاجة -
    # نجاح بيكدب على القارئ أهم من فشل.
    if base_error:
        print("OK: every discovered file and test executed; no unexplained "
              "skip. The inventory was NOT compared in this process (%s), so "
              "nothing about the base commit's tests is proved here; the static "
              "job runs it over the whole tree with --check-baseline, where a "
              "missing base is a failure." % base_error)
        return 0
    if ran_nothing:
        print("OK: every discovered file and test executed; no unexplained "
              "skip; every test in the base commit is still in the tree. "
              "%d file(s) ran nothing, all sanctioned and named above."
              % len(ran_nothing))
    else:
        print("OK: every discovered file and test executed; no unexplained "
              "skip; every test in the base commit is still in the tree.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
