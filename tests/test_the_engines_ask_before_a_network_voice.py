# -*- coding: utf-8 -*-
"""الصوت الأونلاين ما بيشتغلش غير بموافقة الشخص في اللحظة، والإلغاء بيمشي.

اللي بيتقاس هنا هو `engine_bridge` من غير نافذة ومن غير محرك متثبت: طبقة
مزيّفة بتسجّل اللي وصلها، فالاختبار بيعرف يقول إن الطلب اللي اتبعت فيه مزوّد
اسمه، وإن `online_consent` ما اتكتبش لما الشخص قال لأ، وإن الإلغاء هو نفس
الـevent اللي الشخص ضغط عليه، وإن كل كود خطأ من الطبقة ليه جملة في البرنامج.

الطبقة المزيّفة مش بديل عن محرك حقيقي: هي بتثبت إن الواجهة بتبعت اللي قالته
بالظبط. إن المحرك نفسه بيولّد صوت هو شغل `engine_link` واختباراته.
"""
import json
import os
import shutil
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys

sys.path.insert(0, ROOT)

import engine_bridge  # noqa: E402


class _Error(RuntimeError):
    def __init__(self, message, code="run_raised", **kwargs):
        self.code = code
        super().__init__(message)


class _Refused(_Error):
    def __init__(self, sentence, reasons=None):
        self.sentence = sentence
        self.reasons = list(reasons or [])
        super().__init__(sentence, code="no_engine")


class _Request(object):
    def __init__(self, operation, inputs, options=None, output_base=None, quantity=None,
                 engine=None, job_id=None):
        self.operation = operation
        self.inputs = dict(inputs)
        self.options = dict(options or {})
        self.output_base = output_base
        self.quantity = quantity


class _Output(object):
    def __init__(self, path):
        self.path = path


class _Outcome(object):
    def __init__(self, status="ok", files=(), verified=True, conforming=True,
                 sentence="Finished.", engine_id="tts"):
        self.status = status
        self.outputs = [_Output(path) for path in files]
        self.verified = verified
        self.conforming = conforming
        self.sentence = sentence
        self.engine_id = engine_id
        self.workspace = "/tmp/workspace"


class _Handle(object):
    def __init__(self, engine_id, directory):
        self.engine_id = engine_id
        self.directory = directory


class _Link(object):
    """طبقة مزيّفة: بتسجّل الطلبات وبترجّع نتيجة جاهزة."""

    def __init__(self, engine_dirs, state_root, brand):
        self.engine_dirs = list(engine_dirs)
        self.state_root = state_root
        self.brand = brand
        self.handles = []
        self.failures = []
        self.requests = []
        self.runs = []
        self.outcome = _Outcome(files=["/tmp/out.mp3"])
        self.refusal = None
        self.choices_rows = []
        self.failure_sentences_value = []

    def discover(self):
        return {handle.engine_id: handle for handle in self.handles}

    def failure_sentences(self):
        return list(self.failure_sentences_value)

    def route(self, request):
        self.requests.append(request)
        if self.refusal is not None:
            raise self.refusal
        return "plan"

    def run(self, plan, progress=None, cancel=None, timeout=None):
        self.runs.append({"plan": plan, "cancel": cancel})
        if progress is not None:
            progress(_Event(0.5, "synthesise"))
        return self.outcome

    def choices(self, operation, options=None, engine_id=None, live=None):
        return self.choices_rows

    def outcome_sentence(self, outcome):
        return outcome.sentence


class _Event(object):
    def __init__(self, fraction, stage):
        self.fraction = fraction
        self.stage = stage


class _Brand(object):
    def __init__(self, name):
        self.name = name


class _FakeLayer(object):
    brand = _Brand
    engine_link = _Link
    request = _Request
    route_refused = _Refused
    error = _Error
    quantity = None


def _manifest(directory, providers):
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump({"id": os.path.basename(directory), "providers": providers}, handle)


class TheEnginesAskBeforeANetworkVoice(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="engines-test-")
        self.tts = os.path.join(self.root, "tts")
        _manifest(self.tts, [{"id": "edge-tts", "network": True}])
        self.link = _Link([self.tts], os.path.join(self.root, "state"), _Brand("Sardoon"))
        self.link.handles = [_Handle("tts", self.tts)]
        self.engines = engine_bridge.Engines(dirs=[self.tts], state=os.path.join(self.root, "state"),
                                             link=self.link, layer=_FakeLayer)
        self.subtitles = os.path.join(self.root, "one.srt")
        with open(self.subtitles, "w", encoding="utf-8") as handle:
            handle.write("1\n00:00:01,000 --> 00:00:02,000\nhello\n")
        self.out = os.path.join(self.root, "out")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # ---- الموافقة ----
    def test_a_no_leaves_the_subtitle_text_where_it_is(self):
        asked = []

        def consent(provider, language):
            asked.append((provider, language))
            return False

        with self.assertRaises(engine_bridge.ConsentRefused) as caught:
            self.engines.speak(self.subtitles, "ar", self.out, consent=consent)
        self.assertEqual(asked, [("edge-tts", "ar")])
        self.assertEqual(caught.exception.key, "tts_consent_refused")
        self.assertEqual(self.link.requests, [], "a request was routed after the person said no")
        self.assertEqual(self.link.runs, [], "an engine ran after the person said no")

    def test_a_yes_names_the_provider_and_carries_the_answer(self):
        self.engines.speak(self.subtitles, "ar", self.out,
                           consent=lambda provider, language: True)
        self.assertEqual(len(self.link.requests), 1)
        options = self.link.requests[0].options
        self.assertEqual(options.get("provider"), "edge-tts")
        self.assertIs(options.get("online_consent"), True)
        self.assertEqual(options.get("languages"), [{"tag": "ar"}])

    def test_the_question_is_asked_for_every_run_and_never_remembered(self):
        asked = []

        def consent(provider, language):
            asked.append(provider)
            return True

        self.engines.speak(self.subtitles, "ar", self.out, consent=consent)
        self.engines.speak(self.subtitles, "ar", self.out, consent=consent)
        self.assertEqual(asked, ["edge-tts", "edge-tts"])

    def test_no_consent_answer_means_no_online_run(self):
        with self.assertRaises(engine_bridge.ConsentRefused):
            self.engines.speak(self.subtitles, "ar", self.out)
        self.assertEqual(self.link.runs, [])

    def test_a_voice_with_no_declared_network_provider_needs_no_question(self):
        _manifest(self.tts, [])
        asked = []
        self.engines.speak(self.subtitles, "ar", self.out,
                           consent=lambda provider, language: asked.append(provider) or True)
        self.assertEqual(asked, [])
        self.assertNotIn("online_consent", self.link.requests[0].options)
        self.assertEqual(len(self.link.runs), 1)

    # ---- الإلغاء والتقدم ----
    def test_the_cancel_the_person_pressed_is_the_one_the_layer_gets(self):
        event = threading.Event()
        self.engines.speak(self.subtitles, "ar", self.out,
                           consent=lambda provider, language: True, cancel=event)
        self.assertIs(self.link.runs[0]["cancel"], event)

    def test_progress_arrives_as_a_percentage_and_a_stage(self):
        seen = []
        self.engines.speak(self.subtitles, "ar", self.out,
                           consent=lambda provider, language: True,
                           progress=lambda percent, stage: seen.append((percent, stage)))
        self.assertEqual(seen, [(50, "synthesise")])

    def test_a_cancelled_outcome_is_reported_as_cancelled(self):
        self.link.outcome = _Outcome(status="cancelled", files=[], verified=False, conforming=False)
        result = self.engines.speak(self.subtitles, "ar", self.out,
                                    consent=lambda provider, language: True)
        self.assertTrue(result.cancelled)
        self.assertEqual(result.key, "engines_cancelled")

    # ---- الأخطاء ----
    def test_a_refused_route_is_a_sentence_with_the_layers_reason_beside_it(self):
        self.link.refusal = _Refused("no engine declares the language 'ar'")
        with self.assertRaises(engine_bridge.EnginesProblem) as caught:
            self.engines.speak(self.subtitles, "ar", self.out,
                               consent=lambda provider, language: True)
        self.assertEqual(caught.exception.key, "engines_no_engine")
        self.assertIn("no engine declares", caught.exception.detail)

    def test_an_engine_that_cannot_load_is_named_not_crashed(self):
        self.link.handles = []
        self.link.failure_sentences_value = ["tts: manifest_missing at /x/tts"]
        ready, key, detail = self.engines.ready()
        self.assertFalse(ready)
        self.assertEqual(key, "engines_not_installed")
        self.assertIn("manifest_missing", detail)

    def test_a_missing_layer_is_a_sentence(self):
        engines = engine_bridge.Engines(dirs=[self.tts], state=self.root)
        engines._layer = None
        engines._link = None
        import builtins
        original = builtins.__import__

        def refuse(name, *args, **kwargs):
            if name.startswith("engine_link"):
                raise ImportError("no engine_link")
            return original(name, *args, **kwargs)

        builtins.__import__ = refuse
        try:
            ready, key, _detail = engines.ready()
        finally:
            builtins.__import__ = original
        self.assertFalse(ready)
        self.assertEqual(key, "engines_layer_missing")

    def test_no_engines_on_the_machine_is_named_with_the_folder(self):
        empty = os.path.join(self.root, "empty")
        os.makedirs(empty, exist_ok=True)
        engines = engine_bridge.Engines(dirs=[], state=self.root)
        engines._dirs = []
        engines._link = None
        engines._layer = _FakeLayer
        ready, key, detail = engines.ready()
        self.assertFalse(ready)
        self.assertEqual(key, "engines_not_installed")
        self.assertTrue(detail)

    # ---- الحماية: كل كود ليه جملة ----
    def test_every_problem_code_has_a_sentence_in_the_app(self):
        from subflow_qt import strings
        missing = sorted({key for key in engine_bridge.PROBLEM_KEYS.values()
                          if key not in strings._TABLE})
        self.assertEqual(missing, [], "problem keys with no sentence: %r" % (missing,))


if __name__ == "__main__":
    unittest.main()
