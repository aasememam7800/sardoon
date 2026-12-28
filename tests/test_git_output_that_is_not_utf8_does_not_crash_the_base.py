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


def test_a_head_sha_with_a_stray_byte_is_not_a_crash():
    value, refusal = _outcome(_FakeGit([(_is_head, (0, BAD, b""))]))
    assert value is not None or refusal, (value, refusal)


def test_a_merge_base_with_a_stray_byte_is_not_a_crash():
    fake = _FakeGit([(_is_head, (0, GOOD, b"")),
                     (_is_merge_base, (0, BAD, b""))])
    value, refusal = _outcome(fake)
    assert value is not None or refusal, (value, refusal)


def test_a_commit_lookup_with_a_stray_byte_is_not_a_crash():
    fake = _FakeGit([(_is_head, (0, GOOD, b"")),
                     (_is_commit, (0, BAD, b""))])
    value, refusal = _outcome(fake)
    assert value is not None or refusal, (value, refusal)


def test_two_different_stray_bytes_do_not_decode_to_the_same_ref():
    """الفكّ لازم يكون بلا خسارة: بايتين مختلفين ما يبقوش نفس النص.

    `replace` بيحوّل كل بايت مش UTF-8 لنفس الحرف U+FFFD، فقيمتين مختلفتين
    بيبقوا متساويين - وده اللي يخلي مقارنة زي `found != head_sha` تقول
    «نفس الحاجة» عن حاجتين مختلفتين. `surrogateescape` بيرجّع البايت زي ما هو،
    فقيمتين مختلفتين بيفضلوا مختلفين، والقيمة نفسها لو رجعت لـgit بترجع لنفس
    البايتات.
    """
    first = b"\xff4f2c1a9\n"
    second = b"\xfe4f2c1a9\n"
    one = first.decode("utf-8", "surrogateescape").strip()
    two = second.decode("utf-8", "surrogateescape").strip()
    assert one != two, (one, two)
    assert one.encode("utf-8", "surrogateescape") == first.strip()
    assert two.encode("utf-8", "surrogateescape") == second.strip()
