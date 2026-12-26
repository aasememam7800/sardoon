# -*- coding: utf-8 -*-
"""الفيديو بيتفتح في كارت المشغّل، والزرار بيبقى متاح بعده.

ده العيب اللي عدّى: سطرين بيفتحوا زرار التشغيل اتحطوا جوّه
`VideoSurface.attach_video`، والزرار بتاع `PlayerCard`. الـAttributeError
اتبلع في `except Exception` اللي حوالين بناء المشغّل، فـattach_video رجّع
False، وكل ملف بقى يفشل في الفتح من غير سبب ظاهر. اللي مسكه كان الـe2e على
ويندوز، لأن مفيش اختبار هنا بيدّي فيديو حقيقي للكارت.

الاختبار الأول بيربط فيديو حقيقي (ملف موجود) بكارت حقيقي، وبيسيب الديكودر
برّه: المشغّل مزيّف بيوصّل الإشارات وخلاص، فاللي بيتقاس هو الطريق - الفتح،
والسطح بياخد المشغّل، والزرار بيتفتح والتلميح بيتشال. التاني بيديكود فعلًا
لما يكون فيه بلجن multimedia، وده اللي بيحصل على ويندوز.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from qt_teardown import destroy  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except Exception:  # pragma: no cover
    HAVE_QT = False


class _Signal:
    """إشارة Qt بالحد الأدنى: بتسجّل اللي بيتوصل وبتناديه."""

    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in self.slots:
            slot(*args)


class _FakePlayer:
    """مشغّل مالوش ديكودر: بيسجّل اللي اتحط عليه وبس."""

    def __init__(self, parent=None):
        self.video_output = None
        self.source = None
        self.audio = None
        self.mediaStatusChanged = _Signal()
        self.playbackStateChanged = _Signal()
        self.errorOccurred = _Signal()
        self.played = False

    def setVideoOutput(self, output):
        self.video_output = output

    def setSource(self, url):
        self.source = url

    def setAudioOutput(self, output):
        self.audio = output

    def play(self):
        self.played = True
        return True


class _FakeVideoItem(QtWidgets.QGraphicsRectItem):
    """عنصر فيديو حقيقي بما يكفي: المشهد بيضيفه والسطح بيحطّ مقاسه."""

    def setSize(self, size):
        self._size = size


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ARealVideoOpensInThePlayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        import i18n
        i18n.load()

    def setUp(self):
        from subflow_qt import media
        self.media = media
        self.folder = tempfile.mkdtemp()
        self.video = os.path.join(self.folder, "clip.mp4")
        # الملف موجود: الرفض بيرجع من المسار، مش من الديكودر
        with open(self.video, "wb") as handle:
            handle.write(b"\x00" * 64)

    def _open_with_a_stub_decoder(self):
        self.card = self.media.PlayerCard()
        self.addCleanup(destroy, self.card)
        with mock.patch.object(self.media, "HAVE_MEDIA", True), \
             mock.patch.object(self.media, "_audio_devices", lambda: []), \
             mock.patch.object(self.media, "QtMultimedia",
                               mock.Mock(QMediaPlayer=_FakePlayer)), \
             mock.patch.object(self.media, "QtMultimediaWidgets",
                               mock.Mock(QGraphicsVideoItem=_FakeVideoItem)):
            return self.card.load_video(self.video)

    def test_a_video_opens_and_the_play_button_is_offered(self):
        self.assertTrue(self._open_with_a_stub_decoder(),
                        "the player card refused a video file that is there")
        self.assertIsNotNone(self.card.surface.player,
                             "the surface has no player after a video opened")
        self.assertTrue(self.card.play_btn.isEnabled(),
                        "a video is open and the play button is still unavailable")
        self.assertEqual(self.card.play_btn.toolTip().strip(), "",
                         "a video is open and the button still says why it cannot play")

    def test_pressing_play_with_a_video_open_asks_the_player_to_play(self):
        """الزرار متاح مش كفاية: لازم الضغطة توصل للمشغّل.

        الحارس القديم كان `getattr(self, "player", None)`، و`PlayerCard` مالوش
        `player` - المشغّل على `self.surface`. فالحارس ما اشتغلش أبدًا، والضغطة
        كانت بتعدي على الفرع الغلط. التست دي بتدوس وتشوف المشغّل اتنادى.
        """
        self.assertTrue(self._open_with_a_stub_decoder(),
                        "the player card refused a video file that is there")
        player = self.card.surface.player
        self.assertIsNotNone(player, "the surface has no player after a video opened")
        self.card.play_btn.click()
        self.app.processEvents()
        self.assertTrue(player.played,
                        "the play button was offered with a video open and did not "
                        "ask the player to play")

    def test_the_surface_never_touches_the_cards_play_button(self):
        """الزرار بتاع الكارت: السطح ما بيعرفوش، والخطأ اللي بيتكتب هناك بيتبلع."""
        import inspect
        source = inspect.getsource(self.media.VideoSurface.attach_video)
        self.assertNotIn("play_btn", source,
                         "attach_video reaches for the card's play button, and the "
                         "AttributeError it raises is swallowed by its own except, "
                         "so every file fails to open")

    def test_a_real_video_opens_with_the_real_decoder(self):
        if not self.media.HAVE_MEDIA:
            # من غير بلجن multimedia مفيش ديكودر في المكان ده؛ الطريق نفسه
            # اتأكد فوق، والديكود الحقيقي بيتأكد على ويندوز.
            return
        import shutil
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return
        real = os.path.join(self.folder, "real.mp4")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", "testsrc=size=64x64:rate=5:duration=1",
                        "-pix_fmt", "yuv420p", real],
                       check=True, timeout=60)
        card = self.media.PlayerCard()
        self.addCleanup(destroy, card)
        self.assertTrue(card.load_video(real),
                        "a real video did not open in the real player card")
        self.assertTrue(card.play_btn.isEnabled(),
                        "a real video is open and the play button is unavailable")
