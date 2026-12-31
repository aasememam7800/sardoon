# -*- coding: utf-8 -*-
"""المعاينة بتاخد كادرها من غير ما تسمّع الملف، وبتقول اسم الخط اللي بترسم بيه.

التستة سمعوا صوت الملف نفسه عند إضافة أول ملف وعند كل فتح للبرنامج: الكادر
بيتاخد بتشغيل/إيقاف، والتشغيل على جهاز فيه كارت صوت بسمّع. والسطر اللي تحت
المعاينة كان بيقول «تلقائي» - وهي سلسلة «اكتشف اللغة» - في مكان اسم الخط.
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6 import QtCore, QtWidgets  # noqa: E402

import i18n  # noqa: E402
from subflow_qt import burn_text, media  # noqa: E402
from subflow_qt.strings import tr  # noqa: E402


class _Audio(object):
    """مخرج صوت بيسجّل اللي بيحصله، وبيقوله وقت ما المشغّل بيبدأ."""

    def __init__(self, log):
        self.log = log
        self.muted = False

    def isMuted(self):
        return self.muted

    def setMuted(self, value):
        self.muted = bool(value)
        self.log.append(("muted", self.muted))


class _Sink(QtCore.QObject):
    """مجرى كادر الفيديو: الكادر بيوصل على إشارة، بعد ما النداء يرجع."""

    videoFrameChanged = QtCore.Signal(object)

    def release(self):
        self.videoFrameChanged.emit(object())


class _Item(object):
    def __init__(self, sink):
        self._sink = sink

    def videoSink(self):
        return self._sink


class _Player(object):
    def __init__(self, log, audio):
        self.log = log
        self.audio = audio

    def play(self):
        self.log.append(("play", self.audio.isMuted() if self.audio else None))

    def pause(self):
        self.log.append(("pause",))

    def setPosition(self, value):
        self.log.append(("position", int(value)))

    def playbackState(self):
        from PySide6 import QtMultimedia
        return QtMultimedia.QMediaPlayer.PlaybackState.StoppedState


class ThePosterIsSilent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def surface(self, with_sound=True):
        surface = media.VideoSurface()
        self.addCleanup(surface.deleteLater)
        log = []
        audio = _Audio(log) if with_sound else None
        sink = _Sink()
        surface.audio = audio
        surface.player = _Player(log, audio)
        surface.video_item = _Item(sink)
        surface.sink = sink
        return surface, log, audio

    def test_the_poster_is_taken_while_the_output_is_muted(self):
        surface, log, audio = self.surface()
        self.assertTrue(surface.show_poster())
        plays = [entry for entry in log if entry[0] == "play"]
        self.assertEqual(1, len(plays), "the poster did not start the player: %r" % (log,))
        self.assertTrue(plays[0][1],
                        "the player started with the audio open: %r" % (log,))
        # الكادر مش بيوصل جوّه النداء: القفل بيفضل لحد ما الباكند يبعته، وبعدها
        # بس بيترجع زي ما كان.
        self.assertTrue(audio.isMuted(), "the mute came off before any frame: %r" % (log,))
        surface.sink.release()
        self.assertFalse(audio.isMuted(), "the mute was never put back: %r" % (log,))

    def test_a_surface_with_no_sound_device_still_takes_its_poster(self):
        surface, log, _audio = self.surface(with_sound=False)
        self.assertTrue(surface.show_poster())
        self.assertIn(("play", None), log)

    def test_a_muted_preview_is_left_muted(self):
        surface, log, audio = self.surface()
        audio.setMuted(True)
        surface.show_poster()
        surface.sink.release()
        self.assertTrue(audio.isMuted(), "the poster unmuted an output the person had muted")


class TheCaptionNamesItsFace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def detail(self, style):
        detail = media.LineDetail()
        self.addCleanup(detail.deleteLater)
        detail.set_style(style)
        return detail

    def test_the_caption_names_the_face_the_preview_draws_in(self):
        i18n.set_language("en")
        detail = self.detail({"family": "", "font_size": 28, "outline": 2})
        caption = detail.style_line.text()
        self.assertNotIn(tr("lang_auto"), caption,
                         "the caption names the detect-language string where a face belongs: %r"
                         % (caption,))
        self.assertIn(burn_text.face_name({"family": ""}), caption)

    def test_the_caption_names_a_face_the_person_chose(self):
        i18n.set_language("en")
        detail = self.detail({"family": "Arial", "font_size": 28, "outline": 2})
        self.assertIn("Arial", detail.style_line.text())


if __name__ == "__main__":
    unittest.main()
