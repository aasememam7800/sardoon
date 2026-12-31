# -*- coding: utf-8 -*-
"""القفل اللي بيستر أول كادر بيفضل لحد ما الكادر يوصل، مش لحد ما النداء يرجع.

الكادر الأول مش بيوصل جوّه show_poster: الباكند بيبعته على إشارة بعد ما
setPosition ترجع. فالقفل اللي بيترفع في finally بيرفع قبل ما حاجة تسمع،
والصوت بيرجع يشتغل زي ما كان - ده اللي كان في #854، والمراجعة قاسته على
مشغّل حقيقي: الكادر وصل بعد الرجوع، والقفل كان اترفع قبله.

الملف ده بيقيس اللي الكود بيعمله على الكادر: الباكند المزيّف ما بيديش كادره
الأول غير لما التستة تطلقه، فالسؤال «الصوت مقفول ساعة الكادر؟» ليه إجابة.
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
from subflow_qt import media  # noqa: E402


class _Audio(object):
    """مخرج صوت بيسجّل كل قفل وفك، والوقت اللي حصل فيه."""

    def __init__(self, log, muted=False):
        self.log = log
        self.muted = bool(muted)

    def isMuted(self):
        return self.muted

    def setMuted(self, value):
        self.muted = bool(value)
        self.log.append(("muted", self.muted))


class _Sink(QtCore.QObject):
    """مجرى كادر الفيديو: الباكند بيبعت الكادر لما التستة تقرر."""

    videoFrameChanged = QtCore.Signal(object)

    def __init__(self, log):
        super().__init__()
        self.log = log
        self.delivered = 0

    def release(self):
        self.delivered += 1
        self.log.append(("frame", self.delivered))
        self.videoFrameChanged.emit(object())


class _Item(object):
    def __init__(self, sink):
        self._sink = sink

    def videoSink(self):
        return self._sink


class _Player(object):
    """مشغّل بيسجّل النداءات، وبيسيب النداء اللي بعده يلاقي حالة حقيقية.

    stubborn: الباكند اللي بيبدأ متأخر - pause() اللي جت قبل ما يبدأ بتضيع،
    والحالة بتفضل «شغال» لحد ما حد يوقفه تاني بعد ما بدأ.
    """

    def __init__(self, log, audio, stubborn=False):
        self.log = log
        self.audio = audio
        self.stubborn = stubborn
        self.playing = False
        self.lost = False

    def play(self):
        self.log.append(("play", self.audio.isMuted() if self.audio else None))
        self.playing = True

    def pause(self):
        self.log.append(("pause", self.audio.isMuted() if self.audio else None))
        if self.stubborn and not self.lost:
            # الباكند اللي لسه ما بدأش: الطلب بيضيع، والحالة بتفضل «شغال»
            self.lost = True
            return
        self.playing = False

    def setPosition(self, value):
        self.log.append(("position", int(value)))

    def playbackState(self):
        from PySide6 import QtMultimedia
        if self.playing:
            return QtMultimedia.QMediaPlayer.PlaybackState.PlayingState
        return QtMultimedia.QMediaPlayer.PlaybackState.PausedState


class TheMuteWaitsForTheFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.load()

    def surface(self, muted=False, stubborn=False):
        surface = media.VideoSurface()
        self.addCleanup(surface.deleteLater)
        log = []
        audio = _Audio(log, muted=muted)
        sink = _Sink(log)
        surface.audio = audio
        surface.player = _Player(log, audio, stubborn=stubborn)
        surface.video_item = _Item(sink)
        return surface, log, audio, sink

    def test_the_sound_is_still_off_when_the_first_frame_arrives(self):
        surface, log, audio, sink = self.surface()
        self.assertTrue(surface.show_poster())
        self.assertTrue(
            audio.isMuted(),
            "the mute was lifted before any frame arrived, so nothing is holding "
            "the sound off while the backend starts: %r" % (log,))
        self.assertEqual(0, sink.delivered)
        sink.release()
        self.assertFalse(
            audio.isMuted(),
            "the mute was never lifted after the frame, so the preview stays "
            "silent for good: %r" % (log,))
        self.assertEqual(["frame", "muted"], [entry[0] for entry in log[-2:]],
                         "the mute came off before the frame: %r" % (log,))

    def test_a_muted_preview_is_still_muted_after_the_frame(self):
        surface, log, audio, sink = self.surface(muted=True)
        self.assertTrue(surface.show_poster())
        sink.release()
        self.assertTrue(audio.isMuted(),
                        "the poster unmuted an output the person had muted: %r" % (log,))

    def test_a_player_that_kept_playing_is_stopped_when_the_frame_arrives(self):
        surface, log, audio, sink = self.surface(stubborn=True)
        self.assertTrue(surface.show_poster())
        self.assertTrue(surface.player.playing,
                        "the fake did not model a backend that starts after pause()")
        sink.release()
        self.assertFalse(
            surface.player.playing,
            "the player was still running after the frame, so the file plays on "
            "behind a poster that only looks stopped: %r" % (log,))
        self.assertEqual(0, surface.player.log[-1][1],
                         "the player was not put back on the first frame: %r" % (log,))

    def test_a_file_that_never_sends_a_frame_does_not_leave_the_sound_off(self):
        original = media.POSTER_MUTE_MS
        media.POSTER_MUTE_MS = 20
        self.addCleanup(setattr, media, "POSTER_MUTE_MS", original)
        surface, log, audio, _sink = self.surface()
        self.assertTrue(surface.show_poster())
        self.assertTrue(audio.isMuted())
        self.assertTrue(self._wait_for(lambda: not audio.isMuted()),
                        "no frame ever arrived and the mute stayed on, so the "
                        "preview is silent until the program closes: %r" % (log,))

    def test_a_play_inside_the_window_is_not_stopped_and_rewound(self):
        surface, log, audio, sink = self.surface()
        self.assertTrue(surface.show_poster())
        # الشخص داس تشغيل قبل ما الكادر يوصل: ده أمره هو، مش تشغيل البوستر
        self.assertTrue(surface.play())
        before = len(log)
        sink.release()
        after = log[before:]
        self.assertNotIn("pause", [entry[0] for entry in after],
                         "the poster paused a player the person had started: %r" % (log,))
        self.assertNotIn(("position", 0), after,
                         "the poster rewound a player the person had started: %r" % (log,))
        self.assertTrue(surface.player.playing,
                        "the person's playback was stopped by the poster: %r" % (log,))
        self.assertFalse(audio.isMuted(),
                         "the person pressed play and the output stayed muted: %r" % (log,))

    def test_the_next_file_opens_with_its_sound(self):
        """نفس السطح، ملف تاني: القفل المعلّق بتاع الأول ما بيوصلش للتاني."""
        original = media.POSTER_MUTE_MS
        media.POSTER_MUTE_MS = 20
        self.addCleanup(setattr, media, "POSTER_MUTE_MS", original)
        surface, log, first_audio, _sink = self.surface()
        self.assertTrue(surface.show_poster())
        self.assertTrue(first_audio.isMuted())
        surface.detach_video()
        self.assertFalse(first_audio.isMuted(),
                         "the pending poster mute survived the player it belonged "
                         "to, so the next file opens silent: %r" % (log,))
        # الملف التاني على نفس السطح: مشغّل ومخرج جداد، زي ما attach_video
        # بيعملهم. المؤقّت القديم لو لسه شغال هيلحق المخرج الجديد ده.
        second_log = []
        second_audio = _Audio(second_log)
        second_sink = _Sink(second_log)
        surface.audio = second_audio
        surface.player = _Player(second_log, second_audio)
        surface.video_item = _Item(second_sink)
        self.assertFalse(second_audio.isMuted())
        self._wait_for(lambda: False, timeout=0.2)
        self.assertEqual([], [entry for entry in second_log if entry[0] == "muted"],
                         "a stale poster mute from the first file reached the second "
                         "file's output: %r" % (second_log,))
        self.assertFalse(second_audio.isMuted())

    def _wait_for(self, condition, timeout=3.0):
        import time
        end = time.time() + timeout
        while time.time() < end:
            self.app.processEvents()
            if condition():
                return True
            time.sleep(0.01)
        return condition()


if __name__ == "__main__":
    unittest.main()
