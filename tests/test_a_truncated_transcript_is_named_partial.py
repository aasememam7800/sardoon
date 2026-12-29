# -*- coding: utf-8 -*-
"""A transcript that stopped early does not take the final name.

F2: a run whose transcript stops well before the end of the file wrote
`name.srt` like a finished one, and the next run - which resumes from the
truncated cache - found the name taken and wrote `name_2.srt` with the same one
line. Two files, both looking finished, and neither is the file.

The fix is in the name and in the marker: a truncated run writes
`name.partial.srt` and `name.partial.txt`, so the final name is still free, and
the resume marker says its rows are truncated, so the next attempt knows it is
continuing a partial rather than reading a result.
"""
import io
import os
import sys
import threading
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

sys.path.insert(0, os.path.join(ROOT, "tools"))
import tkstub  # noqa: E402

tkstub.install()

import resume_marker  # noqa: E402
import video_clean as vc  # noqa: E402
from test_suspect_stops_the_chain import _ChainFixture, segment  # noqa: E402


class ATruncatedTranscriptIsNamedPartial(_ChainFixture, unittest.TestCase):
    """A twenty-second file whose transcript stops after the first second.

    The chain fixture carries the real process_one run; TestCase is named here
    because the static gate resolves inheritance inside the module it reads.
    """

    def setUp(self):
        super().setUp()
        module = sys.modules.get("faster_whisper")
        model = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                iter([segment(0, 1, "the only line")]),
                types.SimpleNamespace(duration=20, duration_after_vad=20,
                                      language="en", language_probability=0.9)))
        self._model = model
        if module is not None:
            module.WhisperModel = model

    def run_it(self):
        with self.assertRaises(RuntimeError):
            self.transcribe()

    def names(self):
        return sorted(path.name for path in self.out.iterdir())

    def _model_whose_tail_says(self, tail_text):
        """موديل بيرجّع سطر واحد في أول ٢ ثانية، وبعدين اللي يقوله الذيل.

        السؤال اللي القرار بيتوقف عليه هو «فيه كلام في الذيل؟»، وده بيتسأل
        للموديل نفسه على الذيل لوحده - فالموديل هو اللي بيتظاهر، مش الحكم.
        """
        calls = {"n": 0}

        def transcribe(path, **opts):
            calls["n"] += 1
            if calls["n"] == 1:
                return (iter([segment(0, 2, "the only line")]),
                        types.SimpleNamespace(duration=30, duration_after_vad=30,
                                              language="en", language_probability=0.9,
                                              all_language_probs=None))
            rows = [segment(2, 8, tail_text)] if tail_text else []
            return (iter(rows),
                    types.SimpleNamespace(duration=28, duration_after_vad=28,
                                          language="en", language_probability=0.9,
                                          all_language_probs=None))

        return lambda *args, **kwargs: types.SimpleNamespace(transcribe=transcribe)

    def _use(self, model):
        self._model = model
        module = sys.modules.get("faster_whisper")
        if module is not None:
            previous = getattr(module, "WhisperModel", None)
            self.addCleanup(setattr, module, "WhisperModel", previous)
            module.WhisperModel = model

    def test_a_tail_that_still_has_words_stops_the_file(self):
        """الكلام اللي في الذيل ما اتفرّغش: الملف بيقف، مش بيكمّل بنص كلامه."""
        self._use(self._model_whose_tail_says("words the decode never reached"))
        self.run_it()

    def _quiet_tail_file(self):
        """WAV فيه ثانيتين نغمة و٢٨ ثانية صمت رقمي، بيتولّد وقت التشغيل."""
        import wave, struct, math
        path = self.root / "quiet_tail.wav"
        rate = 8000
        frames = bytearray()
        for index in range(int(rate * 2.0)):
            frames += struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440.0 * index / rate)))
        frames += b"\x00\x00" * int(rate * 28.0)
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1); handle.setsampwidth(2); handle.setframerate(rate)
            handle.writeframes(bytes(frames))
        return str(path)

    def test_a_tail_with_no_words_continues_with_the_measured_warning(self):
        """الذيل ما فيهوش كلام: الملف بيكمّل، والرسالة بتقول اللي اتقاس.

        القطع (slice_audio) هو الخطوة الوحيدة اللي الـharness مش قادر يعملها،
        فبيديها الملف اللي اتولّد؛ اللي بعده - تفريغ الذيل، الحكم، الرسالة -
        كود البرنامج نفسه.
        """
        quiet = self._quiet_tail_file()
        self._use(self._model_whose_tail_says(""))
        with mock.patch.object(vc, "_slice_for_tail",
                               return_value=(os.path.dirname(quiet), quiet), create=True):
            self.transcribe()
        self.assertIn("input.srt", self.names())

    def _model_with_a_measured_tail(self, words, activity):
        """موديل: سطر واحد في أول ٢ ثانية، والذيل بيرجّع كلام، والقياس رقم.

        التلات نداءات بتتفرّق بالشكل مش بالترتيب: القياس هو الوحيد اللي بيتسأل
        بـwithout_timestamps، وتفريغ الذيل بيمشي على المقطع اللي رجّعه القص،
        وأي مسار تاني هو التفريغ الأساسي. `activity` = None معناها إن الموديل
        فشل في القياس نفسه.
        """
        quiet = os.path.realpath(self._quiet_tail_file())

        def transcribe(path, **opts):
            if opts.get("without_timestamps"):
                if activity is None:
                    raise TypeError("the model could not measure the tail")
                rows = [segment(0, float(activity), "tail")] if activity else []
                return (iter(rows),
                        types.SimpleNamespace(duration=28, duration_after_vad=28,
                                              language="en", language_probability=0.9))
            if os.path.realpath(str(path)) == quiet:
                rows = [segment(2, 8, words)] if words else []
                return (iter(rows),
                        types.SimpleNamespace(duration=28, duration_after_vad=28,
                                              language="en", language_probability=0.9))
            return (iter([segment(0, 2, "the only line")]),
                    types.SimpleNamespace(duration=30, duration_after_vad=30,
                                          language="en", language_probability=0.9,
                                          all_language_probs=None))

        return lambda *args, **kwargs: types.SimpleNamespace(transcribe=transcribe)

    def _run_a_tail_that_says(self, words, activity):
        """الملف الحقيقي على ذيل فيه كلام، بقياس محدد: (اللي اتقال، رفض؟)."""
        quiet = self._quiet_tail_file()
        self._use(self._model_with_a_measured_tail(words, activity))
        said = []
        job = {"cancel": threading.Event(), "proc": None}
        raised = None
        with mock.patch.object(vc, "_slice_for_tail",
                               return_value=(os.path.dirname(quiet), quiet), create=True):
            try:
                vc.process_one(str(self.video), self.settings, job,
                               said.append, lambda *args, **kwargs: None)
            except RuntimeError as error:
                raised = str(error)
        return said, raised

    def test_a_tail_with_no_words_is_not_decoded_twice(self):
        """الذيل اللي مطلعش كلام ما بيتقاسش: القرار اتاخد، والنداء التاني تكلفة.

        القياس نداء تاني على نفس المقطع، فالذيل الصامت - وهو الحالة الشائعة -
        كان هيدفع تمن تفريغه مرتين من غير سؤال مستحق: مفيش كلام يعني الملف
        بيكمّل، والرقم ما بيفرّقش في القرار. الحالة دي بتقيس عدد النداءات على
        المقطع، والرقم اللي بيرجع معاها.
        """
        quiet = self._quiet_tail_file()
        asked = []

        class Counting(object):
            def transcribe(self, path, **opts):
                asked.append("measure" if opts.get("without_timestamps") else "read")
                return iter([]), types.SimpleNamespace()

        words, checked, activity = vc._tail_words_left(Counting(), quiet, 2.0, 30.0)
        self.assertEqual(asked, ["read"],
                         "a silent tail was decoded more than once: %r" % (asked,))
        self.assertEqual(words, "")
        self.assertTrue(checked, "the check reported it did not run")
        self.assertIsNone(activity,
                          "a tail with no words reported a measurement: %r" % (activity,))

    def test_words_in_the_tail_below_the_speech_floor_do_not_stop_the_file(self):
        """كلام الموديل على ذيل أقصر من أرضية الكلام مش دليل: الملف بيكمّل.

        الموديل بيكتب جملة واثقة على ذيل صامت، فالكلام لوحده ما بيمنعش الملف.
        القرار: الكلام دليل على كلام اتساب لما الكلام المقاس في الذيل يوصل
        الأرضية. تحت الأرضية، الملف بيكمّل بالتحذير المقاس - مش بالرفض.
        """
        said, raised = self._run_a_tail_that_says("words the decode never reached", 0.8)
        self.assertIsNone(raised, "the file stopped below the speech floor: %r" % (raised,))
        self.assertIn("input.srt", self.names(), "the file did not finish")
        self.assertTrue(any(vc.COMPLETENESS_TAIL_ACTIVITY in str(item) for item in said),
                        "the measured warning was not said: %r" % (said,))

    def test_words_in_the_tail_at_exactly_the_floor_stop_the_file(self):
        """الحد بالظبط: قياس يساوي أرضية الكلام بيتحسب كلام.

        القرار في الكود القديم نفسه: `spoken >= min_speech` هو اللي بيعدّ
        الكلام كلامًا، فالقيمة اللي بتساوي الأرضية مش تحتها. الحالة دي بتثبّت
        اتجاه الحد عشان ما يتقلبش في صمت.
        """
        said, raised = self._run_a_tail_that_says(
            "words the decode never reached", vc.qc.MIN_GAP_SPEECH_SECONDS)
        self.assertIsNotNone(raised, "words at the floor did not stop the file")
        self.assertIn("words after the last line", raised,
                      "the refusal does not say words were found: %r" % (raised,))
        self.assertNotIn("could not be checked for words", raised,
                         "the refusal says the tail was not checked when it was: %r" % (raised,))

    def test_words_in_the_tail_above_the_floor_stop_the_file(self):
        """فوق الأرضية: الكلام والقياس مع بعض، فالملف بيقف بالرفض المقاس."""
        said, raised = self._run_a_tail_that_says(
            "words the decode never reached", vc.qc.MIN_GAP_SPEECH_SECONDS + 1.2)
        self.assertIsNotNone(raised, "words above the floor did not stop the file")
        self.assertIn("words after the last line", raised,
                      "the refusal does not say words were found: %r" % (raised,))

    def test_a_tail_whose_activity_could_not_be_measured_keeps_the_unchecked_sentence(self):
        """القياس اللي ما اشتغلش مش صفر: الذيل بيرجع لمسار «ما اتفحصش».

        لو الموديل فشل في القياس والكود اعتبره صفر، كان الذيل هيتحوّل لصمت
        مزعوم؛ ولو اعتبره فوق الأرضية، كان هيتحوّل لدليل مش مقاس. الاتنين
        ادّعاء. الجملة اللي بيقراها الشخص لازم تقول إن الفحص ما اشتغلش.
        """
        said, raised = self._run_a_tail_that_says("words the decode never reached", None)
        self.assertIsNotNone(raised, "an unmeasured tail did not stop the file")
        self.assertIn("could not be checked for words", raised,
                      "the refusal does not say the tail could not be checked: %r" % (raised,))
        self.assertNotIn("words after the last line", raised,
                         "the refusal claims words were found from an unmeasured tail: %r"
                         % (raised,))

    def test_a_decode_that_stopped_over_a_quiet_stretch_still_stops_the_file(self):
        """التفريغ اللي وقف بدري فوق جزء صامت لسه مبتور: الصمت مش دليل إنه خلص.

        الموديل قال إن الصوت اللي اتداله ٣٠ ثانية، وآخر سطر عنده ٢ ثانية،
        والباقي صامت. الحكم القديم كان بينزّل «مبتور» لـ«مش متأكد» عشان الذيل
        صامت، فالملف كان بيكمّل بنص كلامه من غير ما حد يقول. اللي بيقيس هنا
        اللي الشخص بيشوفه: الملف بيقف ولا بيكمّل.
        """
        model = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                iter([segment(0, 2, "the only line")]),
                types.SimpleNamespace(duration=30, duration_after_vad=30,
                                      language="en", language_probability=0.9,
                                      all_language_probs=None)))
        self._model = model
        module = sys.modules.get("faster_whisper")
        if module is not None:
            module.WhisperModel = model
        self.run_it()

    def test_a_quiet_tail_does_not_let_the_file_through(self):
        """الذيل الصامت مش دليل إن التفريغ خلص: الملف بيقف لما الذيل فيه كلام.

        القياس الوحيد اللي كان بيحرّك الحكم هو صوت الذيل، وده اللي بيتظاهر هنا
        إنه صامت. اللي بيقرر بقى تفريغ الذيل نفسه، واللي بيشوفه الشخص إن الملف
        بيقف - مش إن حقل الحكم بقى كذا.
        """
        self._use(self._model_whose_tail_says("words the decode never reached"))
        with mock.patch.object(vc.qc, "model_speech_seconds", lambda *a, **k: 0.0):
            self.run_it()

    def test_the_completed_decode_says_what_was_measured(self):
        """الجملة اللي بيقراها الشخص على التفريغ اللي كمّل: اللي اتقاس، مش ادّعاء.

        مثال على اللي القايمة الممنوعة ما بتمسكهوش: جملة بتحافظ على العبارة
        المطلوبة، وبتتجنب الكلمات الممنوعة، وبرضه بتقول للشخص إن المفرّغ استسلم
        عند آخر سطر وماوصلش للباقي. اللي بيمسكها هو إن الجملة المسجّلة نفسها
        مفتاح في lang.json - إعادة الصياغة بتبان في جدول ترجمة بيتراجع.

        التفريغ وصل لآخر الصوت والذيل مافيهوش كلام، فالملف بيكمّل - والجملة
        الوحيدة اللي بيشوفها لازم تقول إن فيه صوت بعد آخر سطر ما اتفرّغش. الحالة
        بتحمر تلات طرق: لو الجملة اتشالت، لو ادّعت إن التفريغ وقف بدري، ولو
        سمّت اللي في الذيل كلامًا متأكدًا.
        """
        quiet = self._quiet_tail_file()
        self._use(self._model_whose_tail_says(""))
        said = []
        job = {"cancel": threading.Event(), "proc": None}
        with mock.patch.object(vc, "_slice_for_tail",
                               return_value=(os.path.dirname(quiet), quiet), create=True):
            vc.process_one(str(self.video), self.settings, job,
                           said.append, lambda *args, **kwargs: None)
        text = " ".join(str(item) for item in said)
        # الجملة المسجّلة هي الجملة كلها، مش عبارة جواها: القائمة الممنوعة
        # بتقفل بابها والمفردات الجاية هي اللي محدش كتبها. اتقاس ده: جملة
        # بتشيل العبارة المطلوبة، وبتتجنب الكلمتين الممنوعتين، وبرضه بتقول
        # للشخص إن المفرّغ استسلم عند آخر سطر وماوصلش للباقي - عدّت الحالة
        # القديمة. فالمقاس بقى إن نص الاكتمال هو الجملة المسجّلة ومافيش حاجة
        # بعدها.
        registered = vc.COMPLETENESS_TAIL_ACTIVITY
        self.assertEqual(text.count(registered), 1,
                         "the registered sentence is not in the message exactly once: %r"
                         % (text,))
        # الحماية الحقيقية هي الجدول: الجملة المسجّلة لازم تكون مفتاحًا في
        # lang.json بالعربي والإنجليزي، فأي إعادة صياغة بتبان في الترجمة
        # وبتتراجع من شخص - مش سطر في video_clean.py بيغيّر طرفي الحالة.
        import json as _json
        table_path = os.path.join(os.path.dirname(os.path.abspath(vc.__file__)), "lang.json")
        with open(table_path, encoding="utf-8") as handle:
            table = _json.load(handle)
        self.assertIn(registered, table["en"],
                      "the registered sentence is not a key in the English table")
        self.assertIn(registered, table["ar"],
                      "the registered sentence is not a key in the Arabic table")
        # وحاجز على المفردات: مش إثبات - الصياغة الجاية هتستخدم كلمة محدش
        # كتبها - لكنه بيحمّر كل نكسة اتكتبت لحد دلوقتي.
        for banned in ("gave up", "stopped", "never reached", "ended early",
                       "failed", "speech"):
            self.assertNotIn(banned, registered.lower(),
                             "the sentence uses a word that claims a cause: %r" % (banned,))
        carrier = [item for item in said if registered in str(item)]
        self.assertEqual(len(carrier), 1, "more than one message carries it: %r" % (said,))
        self.assertTrue(str(carrier[0]).rstrip().endswith(registered),
                        "the message carries the sentence and then says something else: %r"
                        % (carrier[0],))

    def test_the_tail_check_gets_the_clip_and_cleans_its_folder(self):
        """الفحص بياخد مسار الملف من القص، والمجلد بيرجع متمسوح بعد النداء.

        الفحص ما كانش بيشتغل خالص: القص بيرجّع (مجلد، ملف)، والزوج ده كان
        بيروح للموديل بدل المسار، فالموديل بيرمي TypeError والاستثناء بيتبلع
        وبيرجع None - والحكم بيفضل «مبتور» والملف بيقف. الحالة دي بتعدّي
        السيم نفسه: بتشغّل `qc.slice_audio` الحقيقي على wav صغير، وبتشوف اللي
        وصل للموديل فعلًا، وبتشوف المجلد بعد النداء.
        """
        import shutil
        if not shutil.which("ffmpeg") and not vc.tool_path("ffmpeg"):
            self.skipTest("ffmpeg is not on this machine, so there is no real slicer to run")
        wav = self._quiet_tail_file()
        seen = []

        existed = []

        class Recording(object):
            def transcribe(self, audio, **opts):
                seen.append(audio)
                existed.append(os.path.exists(audio))
                # أول حاجة faster-whisper بيعملها: بيفتح اللي اتداله.
                with open(audio, "rb") as handle:
                    handle.read(4)
                if opts.get("without_timestamps"):
                    return iter([segment(0, 4.5, "tail")]), types.SimpleNamespace()
                return iter([segment(0, 1.0, "words in the tail")]), types.SimpleNamespace()

        words, checked, activity = vc._tail_words_left(Recording(), wav, 2.0, 30.0)
        # النداء بقى مرتين على نفس المقطع: مرة بتقرا الكلام، ومرة بتقيس الكلام
        # بحكم الـVAD - الكلام لوحده مش دليل، والقياس هو اللي بيديله معنى.
        self.assertEqual(seen and len(seen), 2,
                         "the model was not asked to read and to measure: %r" % (seen,))
        self.assertEqual(seen[0], seen[1],
                         "the measurement ran on a different clip: %r" % (seen,))
        self.assertIsInstance(seen[0], str,
                              "what reached the model is not a path: %r" % (seen[0],))
        self.assertTrue(existed[0] and existed[1],
                        "the path handed to the model did not exist at the time: %r" % (seen,))
        self.assertTrue(checked, "the check reported it did not run")
        self.assertEqual(words, "words in the tail")
        self.assertEqual(activity, 4.5,
                         "the measurement did not read the tail's speech: %r" % (activity,))
        self.assertFalse(os.path.exists(os.path.dirname(seen[0])),
                         "the slice folder is still there: %r" % (os.path.dirname(seen[0]),))

    def test_a_tail_check_that_could_not_run_does_not_read_as_silence(self):
        """الفحص اللي ما اشتغلش مش دليل على صمت: الجملة بتقول إنه ما اشتغلش.

        الموديل بيرمي هنا، فالفحص ما اشتغلش والحكم بيفضل «مبتور» والملف بيقف -
        لكن الجملة اللي بيقراها الشخص لازم تقول إن الذيل ما اتفحصش، مش إن آخر
        ثانية ما طلعش فيها كلام.
        """
        said = []
        job = {"cancel": threading.Event(), "proc": None}
        # الحالة دي بتقيس اللي صاحب القرار بيعمله لما الفحص يقول إنه ما اشتغلش:
        # الجملة اللي بيقراها الشخص. النداء نفسه بيتقاس في الحالة اللي فوق،
        # والاتنين بيعملوا مع بعض السلسلة كاملة.
        with mock.patch.object(vc, "_tail_words_left",
                               lambda *a, **k: (None, False, None), create=True):
            with self.assertRaises(RuntimeError) as raised:
                vc.process_one(str(self.video), self.settings, job,
                               said.append, lambda *args, **kwargs: None)
        message = str(raised.exception)
        # العبارة اللي بتفرّق، مش البادئة اللي التلات جمل بيشتركو فيها: «The
        # transcript covers» موجودة في جملة «ما طلعش كلام» برضه، فحالة بتقيسها
        # كانت بتفضل خضرا والفرع بتاع «الفحص ما اشتغلش» متشال.
        self.assertIn("could not be checked for words", message,
                      "the refusal does not say the tail could not be checked: %r" % (message,))
        self.assertNotIn("produced no words", message,
                         "the refusal claims the tail produced no words: %r" % (message,))

    def test_a_model_that_raises_is_reported_as_not_run_and_leaves_no_folder(self):
        """الموديل اللي بيرمي: الفحص بيقول إنه ما اشتغلش، والمجلد بيرجع متمسوح.

        ده نفس النداء الحقيقي اللي كان بيتبلع فيه الخطأ ويرجع None من غير ما
        حد يعرف إن الفحص ما اشتغلش، فاللي بيتقاس هنا الاتنين: الحالة اللي
        رجعت، والمجلد اللي القص عمله.
        """
        import shutil
        if not shutil.which("ffmpeg") and not vc.tool_path("ffmpeg"):
            self.skipTest("ffmpeg is not on this machine, so there is no real slicer to run")
        wav = self._quiet_tail_file()
        seen = []

        class Failing(object):
            def transcribe(self, audio, **opts):
                seen.append(audio)
                raise TypeError("the model was handed something it cannot open")

        words, checked, activity = vc._tail_words_left(Failing(), wav, 2.0, 30.0)
        self.assertIsNone(words, "a failed check reported words: %r" % (words,))
        self.assertIsNone(activity, "a failed check reported an activity: %r" % (activity,))
        self.assertFalse(checked, "a failed check reported that it ran")
        self.assertEqual(len(seen), 1, "the model was not asked: %r" % (seen,))
        self.assertFalse(os.path.exists(os.path.dirname(seen[0])),
                         "the slice folder is still there after a raise: %r" % (os.path.dirname(seen[0]),))

    def test_a_tail_that_was_checked_and_had_words_does_not_claim_it_was_unchecked(self):
        """الذيل اللي اتفحص ولقى كلام: الرفض بيقول اللي اتقاس، مش إن الفحص ما اشتغلش.

        الاتجاه التاني للحماية: لو الكود بقى بيقول «ما اتفحصتش» على كل حكم
        مبتور - حتى اللي اتفحص ولقى كلام - الجملة بتبقى كذبة في الاتجاه
        المعاكس، والحالة دي بتمسكها.
        """
        quiet = self._quiet_tail_file()
        self._use(self._model_whose_tail_says("words the decode never reached"))
        said = []
        job = {"cancel": threading.Event(), "proc": None}
        # القطع بيتظاهر هنا بالزوج اللي بيرجّعه القص الحقيقي، فالسؤال اللي
        # بيتقاس هو جملة الرفض لما الفحص اشتغل ولقى كلام.
        with mock.patch.object(vc, "_slice_for_tail",
                               return_value=(os.path.dirname(quiet), quiet), create=True):
            with self.assertRaises(RuntimeError) as raised:
                vc.process_one(str(self.video), self.settings, job,
                               said.append, lambda *args, **kwargs: None)
        message = str(raised.exception)
        self.assertIn("words after the last line", message,
                      "the refusal does not say words were found in the tail: %r" % (message,))
        self.assertNotIn("produced no words", message,
                         "the refusal claims the tail produced no words when it produced some: %r" % (message,))
        self.assertNotIn("could not be checked for words", message,
                         "the refusal says the tail was not checked when it was: %r" % (message,))

    def test_the_refusal_tells_a_file_with_one_line_from_a_file_with_none(self):
        """ملف فيه سطر واحد وملف مافيهوش نص ما بيتقراوش بنفس الجملة.

        آخر سطر 0.4 ثانية كان بيتطبع «0 s» بالتقريب، فالجملة كانت بتقول إن
        التفريغ بيغطي صفر من ملف - نفس اللي بتقوله لملف ما اتدفرغش خالص. الحالة
        دي بتثبّت الرقم اللي بيفرّقهم.
        """
        quiet = self._quiet_tail_file()
        model = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                iter([segment(0, 0.4, "hello")]),
                types.SimpleNamespace(duration=10, duration_after_vad=10,
                                      language="en", language_probability=0.9,
                                      all_language_probs=None)))
        self._use(model)
        said = []
        job = {"cancel": threading.Event(), "proc": None}
        with mock.patch.object(vc, "_slice_for_tail",
                               return_value=(os.path.dirname(quiet), quiet), create=True):
            with mock.patch.object(vc, "_tail_words_left",
                                   lambda *a, **k: ("hello", True, 4.0), create=True):
                with self.assertRaises(RuntimeError) as raised:
                    vc.process_one(str(self.video), self.settings, job,
                                   said.append, lambda *args, **kwargs: None)
        message = str(raised.exception)
        self.assertIn("0.4 s", message,
                      "the refusal rounds the last line away: %r" % (message,))
        self.assertNotIn("covers 0 s", message,
                         "the refusal cannot tell one line from no text: %r" % (message,))

    def test_the_unchecked_sentence_is_registered_in_both_tables(self):
        """جملة «الفحص ما اشتغلش» مسجّلة في الجدول بالعربي والإنجليزي.

        الحماية نفسها اللي على جملة الاكتمال: الجملة مفتاح في lang.json، فحذف
        ترجمة بيريّن في الجدول اللي بيتراجع، مش في سطر في الكود بيغيّر طرفي
        الحالة.
        """
        import json as _json
        table_path = os.path.join(os.path.dirname(os.path.abspath(vc.__file__)), "lang.json")
        with open(table_path, encoding="utf-8") as handle:
            table = _json.load(handle)
        registered = vc.COMPLETENESS_TAIL_UNCHECKED
        self.assertIn(registered, table["en"],
                      "the unchecked sentence is not a key in the English table")
        self.assertIn(registered, table["ar"],
                      "the unchecked sentence is not a key in the Arabic table")

    def test_the_partial_does_not_take_the_final_name(self):
        self.run_it()
        names = self.names()
        self.assertIn("input.partial.srt", names)
        self.assertIn("input.partial.txt", names)
        self.assertNotIn("input.srt", names,
                         "a truncated transcript took the name of a finished file")

    def test_a_second_run_does_not_make_a_second_file(self):
        self.run_it()
        self.run_it()
        names = self.names()
        self.assertEqual([name for name in names if name.startswith("input_2")], [],
                         "the second run wrote a second file with the same line")
        self.assertIn("input.partial.srt", names)

    def test_the_truncated_transcript_is_not_kept_for_the_retry(self):
        # الكاش بجاوب قبل العلامة: من غير ما يتشال، المحاولة اللي بعده بتعيد
        # نفس السطر من transcript.json ومش بتشغّل الموديل خالص.
        self.run_it()
        cache = self.root / "work" / "transcript.json"
        self.assertFalse(cache.exists(),
                         "the truncated transcript is still there for the retry")
        marker = resume_marker.read(str(self.root / "work"), str(self.video))
        self.assertTrue(marker, "the run kept no marker, so a retry cannot continue")
        self.assertFalse(marker.get("complete"))

    def test_the_retry_runs_the_model_and_finishes_the_file(self):
        calls = []
        self.run_it()
        self.assertFalse((self.root / "work" / "transcript.json").exists())
        full = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                calls.append(path) or iter([segment(0, 19.9, "the whole file")]),
                types.SimpleNamespace(duration=20, duration_after_vad=20,
                                      language="en", language_probability=0.9)))
        sys.modules["faster_whisper"].WhisperModel = full
        srt, _txt, _extras, _rows = self.transcribe()
        self.assertTrue(calls, "the retry never called the model")
        self.assertEqual(os.path.basename(str(srt)), "input.srt")
        names = self.names()
        self.assertIn("input.srt", names)
        self.assertNotIn("input.partial.srt", names,
                         "the fragment is still beside the finished file")
        self.assertNotIn("input.partial.txt", names)

    def test_a_complete_transcript_still_takes_the_final_name(self):
        self.use_complete_transcript()
        srt, _txt, _extras, _rows = self.transcribe()
        self.assertEqual(os.path.basename(str(srt)), "input.srt")
        self.assertIn("input.srt", self.names())


    def test_a_file_with_no_measurable_duration_does_not_get_the_final_name(self):
        # «مش معروف» مش «كامل»: من غير مدة مقاسة مفيش حكم، ومفيش اسم نهائي
        model = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                iter([segment(0, 1, "the only line")]),
                types.SimpleNamespace(duration=0, duration_after_vad=0,
                                      language="en", language_probability=0.9)))
        sys.modules["faster_whisper"].WhisperModel = model
        with self.assertRaises(RuntimeError) as caught:
            self.transcribe()
        said = vc.t("Could not tell whether the transcript covers the whole file: the "
                    "media duration could not be measured. The partial subtitle was "
                    "saved; run the file again.")
        self.assertEqual(str(caught.exception), said,
                         "the run did not say why it could not judge the file")
        names = self.names()
        self.assertIn("input.partial.srt", names)
        self.assertNotIn("input.srt", names,
                         "a run that could not judge the file took the final name")


    def test_a_fallback_that_starts_over_does_not_duplicate_the_saved_rows(self):
        # القص فشل فالموديل فرّغ من الأول: السطور المحفوظة لو اتكتبت معاه
        # بيطلع سطر مكرر في أول الملف - وده ملف بيبان سليم ومحتواه غلط.
        from unittest import mock
        self.run_it()
        resume_marker.mark(str(self.root / "work"), str(self.video),
                           vc._checkpoint_identity(str(self.video), self.settings),
                           1, rows=[[0.0, 1.0, "the only line"]])
        calls = []
        full = lambda *args, **kwargs: types.SimpleNamespace(  # noqa: E731
            transcribe=lambda path, **opts: (
                calls.append(path) or iter([segment(0, 19.9, "the whole file")]),
                types.SimpleNamespace(duration=20, duration_after_vad=20,
                                      language="en", language_probability=0.9)))
        sys.modules["faster_whisper"].WhisperModel = full
        with mock.patch.object(vc.qc, "slice_audio", lambda *args, **kwargs: None):
            srt, _txt, _extras, _rows = self.transcribe()
        self.assertTrue(calls, "the fallback never called the model")
        with io.open(srt, encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("the only line", text,
                         "the saved row was written on top of the fresh transcript")
        self.assertIn("whole", text)


if __name__ == "__main__":
    unittest.main()

class TheNameFollowsTheDecision(unittest.TestCase):
    """اسم ملف التفريغ بيتقال من الحكم، والقرار بيسمّي الملفين بنفس الحكم."""

    def test_a_decision_that_lets_the_file_continue_keeps_the_plain_name(self):
        name = vc.transcribed_output_name("hello", "suspect")
        self.assertEqual("hello.srt", name,
                         "a file the decision let continue was named %r" % (name,))

    def test_a_stopped_file_is_named_partial(self):
        self.assertEqual("hello.partial.srt", vc.transcribed_output_name("hello", "truncated"))

    def test_an_unknown_verdict_is_not_called_complete(self):
        self.assertEqual("hello.partial.srt", vc.transcribed_output_name("hello", "unknown"))

    def test_both_names_come_from_the_one_decision(self):
        """قرار واحد بيسمّي التفريغ والترجمة، وما بيتقالش مرتين بقاعدتين."""
        import qc
        from unittest import mock

        # الحكم بالنسبة بيتقال مرة واحدة، وصوت الذيل ما بيحرّكهوش في أي اتجاه:
        # القرار اللي بيوقف الملف بقى في اللي نادى، بعد ما يفرّغ الذيل.
        cases = (([[0.1, 0.4]], 10.0, "truncated"),
                 ([[0.0, 14.0]], 20.0, "suspect"))
        for rows, duration, expected in cases:
            for tail_speech in (0.0, 9.0):
                with mock.patch.object(qc, "model_speech_seconds", lambda *a, **k: tail_speech):
                    decided = qc.transcription_completeness(rows, duration, audio="a.wav", model=object())
                self.assertEqual(expected, decided["verdict"])
            transcribed = vc.transcribed_output_name("hello", decided["verdict"])
            translated, verdict, _coverage = vc.translated_output(
                "hello", "ar", 0, rows, 10.0, recorded=decided)
            self.assertEqual(expected, verdict)
            self.assertEqual(transcribed.endswith(".partial.srt"),
                             translated.endswith(".partial.srt"),
                             "the two files disagree about one decision: %r and %r"
                             % (transcribed, translated))
            self.assertEqual(expected == "truncated", transcribed.endswith(".partial.srt"))

