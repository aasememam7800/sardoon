# -*- coding: utf-8 -*-
"""تنزيل موديل التفريغ بيقول اسم الملف وحجمه، والبايتات اللي معاه والباقي.

العيب المقاس على 4.1.0: أول تفريغ بينزّل 463.7MB في `.cache/huggingface` والشاشة
ما بتقولش لا اسم ولا حجم ولا نسبة. السبب إن faster-whisper 1.2.1 بينزّل بـ
`tqdm_class=disabled_tqdm` - التقدّم متقفّل جوه المكتبة نفسها - فمفيش callback
بيطلع منها. اللي بيزيد على القرص هو الحقيقة، والملف اللي لسه `.incomplete` هو
اللي بيتنزّل دلوقتي.

الاختبارات دي ما بتنزّلش حاجة: التنزيل نفسه وقراءة القرص بيتحلّوا بدوال.
"""
import io
import os
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import video_clean  # noqa: E402


MB = 1024 * 1024


class TheDownloadSaysWhatItIsFetching(unittest.TestCase):
    def fetch(self, chosen, sizes, progress, known=None, files=None, download=None):
        """بيشغّل fetch_model بقراءة قرص متحكَّم فيها وبدون شبكة."""
        said = []
        listing = files if files is not None else [("model.bin", sizes[0])]
        if known is not None:
            video_clean.MODEL_SIZES_MB[chosen] = known
        state = {"calls": 0}

        def downloaded_bytes(repo):
            index = min(state["calls"], len(progress) - 1)
            state["calls"] += 1
            return progress[index], "model.bin"

        def fake_download(repo):
            time.sleep(0.15)
            return "/cache/snapshots/abc123"

        original = (video_clean.model_files, video_clean.model_downloaded_bytes,
                    video_clean._download_snapshot)
        video_clean.model_files = lambda repo: list(listing)
        video_clean.model_downloaded_bytes = downloaded_bytes
        video_clean._download_snapshot = download or fake_download
        try:
            path = video_clean.fetch_model(
                chosen, lambda percent, note: said.append((percent, note)),
                poll=0.01)
        finally:
            (video_clean.model_files, video_clean.model_downloaded_bytes,
             video_clean._download_snapshot) = original
            if known is not None:
                video_clean.MODEL_SIZES_MB.pop(chosen, None)
        return path, said

    def test_the_note_names_the_repository_the_file_and_both_byte_counts(self):
        path, said = self.fetch("small", [100 * MB], [0, 50 * MB, 100 * MB])
        self.assertEqual("/cache/snapshots/abc123", path)
        text = " ".join(note for _percent, note in said)
        self.assertIn("Systran/faster-whisper-small", text)
        self.assertIn("model.bin", text)
        self.assertIn("100.0 MB", text, "the bytes it has")
        self.assertIn("of 100.0 MB", text, "the bytes it needs")

    def test_the_percentage_moves_with_the_bytes_and_ends_at_a_hundred(self):
        _path, said = self.fetch("small", [200 * MB], [0, 100 * MB, 200 * MB])
        percents = [percent for percent, _note in said]
        self.assertIn(50, percents)
        self.assertEqual(100, percents[-1])

    def test_the_total_is_the_hub_listing_not_the_known_size_table(self):
        files = [("model.bin", 150 * MB), ("config.json", 50 * MB)]
        _path, said = self.fetch("small", [100 * MB], [100 * MB], files=files)
        self.assertIn("of 200.0 MB", " ".join(note for _p, note in said))

    def test_without_a_listing_it_falls_back_to_the_known_size_for_the_quality(self):
        _path, said = self.fetch("small", [232 * MB], [232 * MB], files=[],
                                 known=464)
        self.assertIn("of 464.0 MB", " ".join(note for _p, note in said))

    def test_the_download_reports_a_hundred_once(self):
        """100% بيتقال مرة: التنزيل مش «الدفعة خلصت»، والتكرار بيخلط الاتنين.

        الحلقة بتبلّغ 100% لما البايتات توصل، وسطر الخلاصة كان بيقولها تاني -
        واللي بيقرا الشاشة بيشوف 100، 100، 3، 14، و«خلص» قبل ما التفريغ يبدأ.
        """
        _path, said = self.fetch("small", [100 * MB], [0, 50 * MB, 100 * MB])
        hundreds = [percent for percent, _note in said if percent == 100]
        self.assertEqual(1, len(hundreds), "the download reported 100%% %d times: %r"
                         % (len(hundreds), said))

    def test_a_failed_download_is_raised_and_not_swallowed(self):
        def broken(repo):
            time.sleep(0.05)
            raise OSError("no internet connection")

        with self.assertRaises(OSError):
            self.fetch("small", [10 * MB], [0], download=broken)


class TheRunFetchesBeforeItTranscribes(unittest.TestCase):
    def transcribe(self, cached, fetched="/cache/snapshots/abc/model.bin", hub=True):
        calls = {"fetch": [], "model": []}
        said = []

        class FakeWhisper(object):
            def __init__(self, source, **kwargs):
                calls["model"].append((source, kwargs))

        fake_module = type(sys)("faster_whisper")
        fake_module.WhisperModel = FakeWhisper
        original_module = sys.modules.get("faster_whisper")
        originals = (video_clean.model_cached, video_clean.fetch_model,
                     video_clean._hub_available)
        sys.modules["faster_whisper"] = fake_module
        video_clean._hub_available = lambda: hub
        video_clean.model_cached = lambda quality: cached
        def fake_fetch(chosen, emit=None):
            calls["fetch"].append(chosen)
            # التنزيل الحقيقي بيبلّغ بالسطر ده على نفس الـemit؛ لو الحالة دي
            # ما بتبلّغش، الفحص اللي بيقول إن السطر وصل للشاشة ما بيتقاسش.
            if emit is not None:
                emit(50, "Downloading the model: Systran/faster-whisper-small / "
                         "model.bin - 50.0 MB of 100.0 MB (50%)")
            calls.setdefault("emitted", []).append(emit)
            return fetched

        video_clean.fetch_model = fake_fetch
        try:
            video_clean._transcription_model(
                {"device": "cpu"}, "small", None, "Transcribing",
                lambda percent, note: said.append((percent, note)))
        finally:
            (video_clean.model_cached, video_clean.fetch_model,
             video_clean._hub_available) = originals
            if original_module is None:
                sys.modules.pop("faster_whisper", None)
            else:
                sys.modules["faster_whisper"] = original_module
        return calls, said

    def test_a_missing_model_is_fetched_first_and_the_local_path_is_handed_over(self):
        calls, _said = self.transcribe(cached=False)
        self.assertEqual(["small"], calls["fetch"])
        source, kwargs = calls["model"][0]
        self.assertEqual("/cache/snapshots/abc/model.bin", source)
        self.assertTrue(kwargs.get("local_files_only"),
                        "the library must not download it a second time")

    def test_without_the_hub_client_the_library_gets_the_name_as_before(self):
        """بيئة بتحلّ المكتبة بنفسها: التنزيل القديم بيفضل شغال، بس من غير أرقام."""
        calls, _said = self.transcribe(cached=False, hub=False)
        self.assertEqual([], calls["fetch"])
        source, kwargs = calls["model"][0]
        self.assertEqual("small", source)
        self.assertFalse(kwargs.get("local_files_only"))




    def test_the_note_reaches_the_run_status_callback(self):
        """السطر اللي بيتبني للشاشة لازم يوصلها: الحالة بتقرا اللي اتبعت.

        من غير الحالة دي، تمرير `None` بدل الـcallback ما بيحمّرش حاجة - يعني
        التنزيل يقدر يسكت والسويت تفضل خضرا، وهو نفس العيب اللي بيقول إن حاجة
        متوصّلة بالواجهة من غير ما حد يشوفها بتشتغل.
        """
        calls, said = self.transcribe(cached=False)
        self.assertEqual(["small"], calls["fetch"])
        self.assertTrue(calls.get("emitted"), "fetch_model was not given a callback at all")
        self.assertTrue(calls["emitted"][0] is not None,
                        "the run handed fetch_model no status callback")
        self.assertTrue(said, "the note never reached the run's callback")
        self.assertTrue(any("Systran/faster-whisper-small" in note for _percent, note in said),
                        "the note that arrived does not name the model: %r" % (said,))

    def test_a_model_given_as_a_local_folder_is_never_sent_to_the_hub(self):
        """الموديل ممكن ييجي مسار على القرص، زي ما الـe2e بيعمل.

        المسار فيه `/` زي اسم المستودع بالظبط، فالسكربت كان بيحاول ينزّله من
        الـhub و`snapshot_download` بيرفض: "Repo id must be in the form
        'repo_name' or 'namespace/repo_name'". الشغل كان بيقف عند أول تفريغ.
        """
        import tempfile
        folder = tempfile.mkdtemp(prefix="subflow-whisper-small")
        asked = []
        original = (video_clean.model_files, video_clean._download_snapshot)
        video_clean.model_files = lambda repo: asked.append(repo) or []
        video_clean._download_snapshot = lambda repo: asked.append(repo) or "/never"
        try:
            path = video_clean.fetch_model(folder, lambda percent, note: None)
        finally:
            (video_clean.model_files, video_clean._download_snapshot) = original
        self.assertEqual(folder, path, "the local folder is the model")
        self.assertEqual([], asked, "the hub must not be asked about a path")

    def test_the_run_hands_a_local_folder_straight_to_the_library(self):
        import tempfile
        folder = tempfile.mkdtemp(prefix="subflow-whisper-small")
        calls = {"fetch": []}
        said = []

        class FakeWhisper(object):
            def __init__(self, source, **kwargs):
                calls["model"] = (source, kwargs)

        fake_module = type(sys)("faster_whisper")
        fake_module.WhisperModel = FakeWhisper
        original_module = sys.modules.get("faster_whisper")
        originals = (video_clean.model_cached, video_clean.fetch_model,
                     video_clean._hub_available)
        sys.modules["faster_whisper"] = fake_module
        video_clean._hub_available = lambda: True
        video_clean.model_cached = lambda quality: False
        video_clean.fetch_model = lambda chosen, emit=None: calls["fetch"].append(chosen) or "unused"
        try:
            video_clean._transcription_model(
                {"device": "cpu"}, folder, None, "Transcribing",
                lambda percent, note: said.append((percent, note)))
        finally:
            (video_clean.model_cached, video_clean.fetch_model,
             video_clean._hub_available) = originals
            if original_module is None:
                sys.modules.pop("faster_whisper", None)
            else:
                sys.modules["faster_whisper"] = original_module
        self.assertEqual([], calls["fetch"], "a folder on disk is not a download")
        self.assertEqual(folder, calls["model"][0])

    def test_a_model_already_on_the_machine_is_not_fetched_again(self):
        calls, _said = self.transcribe(cached=True)
        self.assertEqual([], calls["fetch"])
        source, kwargs = calls["model"][0]
        self.assertEqual("small", source)
        self.assertFalse(kwargs.get("local_files_only"))


if __name__ == "__main__":
    unittest.main()
