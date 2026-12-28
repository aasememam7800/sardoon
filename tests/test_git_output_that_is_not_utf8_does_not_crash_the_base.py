# -*- coding: utf-8 -*-
"""مخرَج git اللي مش UTF-8 ما بيوقّعش حلّ الأساس.

`tools/run_tests.py` بيفكّ مخرَج git في تلات مواضع ب`.decode()` صارم، وفي نفس
الملف أربع مواضع بتفكّ بـ`utf-8, replace`. الفرق مش شكلي: اسم فرع أو مسار
فيه بايت مش UTF-8 بيخلّي `.decode()` يرمي `UnicodeDecodeError`، فالحرّاس
بيقعوا بtraceback بدل ما يقولوا إن الأساس مش مقروء - نفس الفئة اللي في
الليلة دي: حاجة بتقول نتيجة غير اللي حصلت.

الحالات هنا بتضرب التلاتة: قراءة الـhead، وقراءة الـmerge-base، وقراءة
الـcommit. كل واحدة بتتأكد إن اللي بيطلع إما نص أو رفض مسمّى، مش استثناء فكّ.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import run_tests  # noqa: E402

BAD = b"\xff\xfe4f2c1a9\n"
GOOD = b"4f2c1a9d2b3c4d5e6f708192a3b4c5d6e7f80912\n"


class _FakeGit(object):
    """Stand-in for run_tests._git, answering per call with bytes, not text."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        for matcher, (code, out, err) in self.answers:
            if matcher(args):
                return subprocess.CompletedProcess(args, code, out, err)
        return subprocess.CompletedProcess(args, 1, b"", b"no such thing")

    def __enter__(self):
        self.real = run_tests._git
        run_tests._git = self
        self.had_env = os.environ.pop("GITHUB_ACTIONS", None)
        return self

    def __exit__(self, *exc):
        run_tests._git = self.real
        if self.had_env is not None:
            os.environ["GITHUB_ACTIONS"] = self.had_env
        return False


def _is_head(args):
    return args[:3] == ("rev-parse", "--verify", "HEAD")


def _is_merge_base(args):
    return args[:1] == ("merge-base",)


def _is_commit(args):
    return args[:1] == ("rev-parse",) and len(args) > 2 and args[2].endswith("^{commit}")


def _outcome(fake):
    """(value, refusal) - the call must end in one of the two, never in a crash."""
    with fake:
        try:
            return run_tests.resolve_base(""), None
        except run_tests.BaseUnavailable as refused:
            return None, str(refused)


def test_a_head_sha_with_a_stray_byte_is_refused_not_crashed():
    value, refusal = _outcome(_FakeGit([(_is_head, (0, BAD, b""))]))
    assert value is None, (value, refusal)
    assert refusal and "head commit id" in refusal, refusal
    # الرفض لازم يقول إن السبب فكّ، مش شكل: لو الموقع اتغيّر لـreplace أو ignore
    # القيمة بتفكّ وبتوصل لفحص الشكل، والرسالة بتتغيّر - والحالة دي بتمسك ده.
    assert "could not be decoded as UTF-8" in refusal, refusal


def test_a_merge_base_with_a_stray_byte_is_refused_not_crashed():
    fake = _FakeGit([(_is_head, (0, GOOD, b"")),
                     (_is_merge_base, (0, BAD, b""))])
    value, refusal = _outcome(fake)
    assert value is None, (value, refusal)
    assert refusal and "merge-base commit id" in refusal, refusal
    assert "could not be decoded as UTF-8" in refusal, refusal


def test_a_commit_lookup_with_a_stray_byte_is_refused_not_crashed():
    fake = _FakeGit([(_is_head, (0, GOOD, b"")),
                     (_is_commit, (0, BAD, b""))])
    value, refusal = _outcome(fake)
    assert value is None, (value, refusal)
    assert refusal and "commit id for" in refusal, refusal
    assert "could not be decoded as UTF-8" in refusal, refusal


def test_two_different_stray_bytes_each_refuse_and_name_which_value_failed():
    """بايتين مختلفين مش UTF-8: كل واحد يترفض، والرفض يقول أنهي قيمة.

    `replace` كان بيحوّل الاتنين لنفس النص، فالقيمتين بيبقوا متساويين
    والمقارنة تقول «نفس الحاجة» عن حاجتين مختلفتين. `surrogateescape` كان
    بيخلّيهم مختلفين، بس قيمة مش نص ما لهاش لازمة في مسار بيقارن ويحلّ أساس.
    الصح: الفكّ الصارم، ولما يفشل رفض مسمّى يقول أنهي قيمة ما اتقرتش.
    """
    for bad in (b"\xff4f2c1a9\n", b"\xfe4f2c1a9\n"):
        value, refusal = _outcome(_FakeGit([(_is_head, (0, bad, b""))]))
        assert value is None, (value, refusal)
        assert refusal and "head commit id" in refusal, refusal
        assert "could not be decoded as UTF-8" in refusal, refusal


def test_the_merge_base_and_the_commit_lookup_name_themselves_when_they_fail():
    head_ok = (_is_head, (0, GOOD, b""))
    for answers, named in (((head_ok, (_is_merge_base, (0, BAD, b""))), "merge-base commit id"),
                           ((head_ok, (_is_commit, (0, BAD, b""))), "commit id for")):
        value, refusal = _outcome(_FakeGit(list(answers)))
        assert value is None, (value, refusal)
        assert refusal and named in refusal, refusal
        assert "could not be decoded as UTF-8" in refusal, refusal


def test_a_commit_id_that_is_not_forty_hex_refuses_before_comparison():
    """قيمة بتفكّ تمامًا بس مش commit id: تترفض قبل المقارنة.

    git بيرجّع ٤٠ حرف hex على التلاتة، وده العقد. الحالة دي بتختبر اللي يحصل لو
    العقد اتكسر: `4f2c1a9` بتفكّ UTF-8 عادي، فالفكّ لوحده ما بيمسكش حاجة - والشكل
    هو اللي بيمسك.
    """
    fake = _FakeGit([(_is_head, (0, b"4f2c1a9\n", b""))])
    with fake:
        try:
            run_tests.resolve_base("")
        except run_tests.BaseUnavailable as refused:
            assert "forty-character hexadecimal" in str(refused), str(refused)
        else:
            raise AssertionError("a seven-character value was accepted as a commit id")


def test_a_base_that_begins_with_dashes_never_reaches_git():
    """`--base` اللي بيبدأ بـ`-` هو option لـgit، مش rev: ما يوصلش كـargument."""
    fake = _FakeGit([(_is_head, (0, GOOD, b""))])
    bad = "--upload-pack=touch /tmp/pwned"
    with fake:
        try:
            run_tests.resolve_base(bad)
        except run_tests.BaseUnavailable as refused:
            assert "not a well-formed revision" in str(refused), str(refused)
        else:
            raise AssertionError("a value beginning with dashes was accepted")
    reached = [call for call in fake.calls if any(bad in str(arg) for arg in call)]
    assert not reached, reached


def test_a_test_file_in_the_base_that_is_not_utf8_refuses_by_name():
    """ملف اختبار مش UTF-8 في الـbase: رفض بالاسم، مش فكّ بتبديل.

    الشجرة بترفض الملف ده (بتسجّله «ما اتنفذش» وبتفشل الرن)، والـbase كان
    بيفكّه بـ`replace` - يعني جرد لملف اتغيّرت بايتاته، مقارنة بملف تاني.
    """
    import io
    import tarfile

    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as tar:
        data = b"def test_x():\n    pass\n\xff\xfe\n"
        info = tarfile.TarInfo("tests/test_bad_bytes.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    archive = payload.getvalue()

    real = run_tests._git

    def fake(*args):
        if args[:1] == ("archive",):
            return subprocess.CompletedProcess(args, 0, archive, b"")
        return subprocess.CompletedProcess(args, 1, b"", b"no such thing")

    run_tests._git = fake
    try:
        try:
            run_tests.base_sources("a" * 40)
        except run_tests.BaseUnavailable as refused:
            message = str(refused)
            assert "tests/test_bad_bytes.py" in message, message
            assert "is not UTF-8" in message, message
        else:
            raise AssertionError("a non-UTF-8 test file was accepted into the inventory")
    finally:
        run_tests._git = real
