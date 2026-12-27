# -*- coding: utf-8 -*-
"""الصف المختار باين في القايمة، في الثيمين، بالبكسل مش بالنص.

الشكوى: في الثيم الفاتح مش باين أنهي سطر أنت شغال عليه. السبب في الستايل:
`QFrame#QueueRow` خلفيته `$row` وحدّه شفاف، وقاعدة `[selected="true"]` كانت
بتغيّر **لون الحد بس**. يعني الصف المختار وغيره ليهم نفس الخلفية بالحرف،
والفرق كله خط رفيع حوالين الصف.

الاختبار بيرسم الصفّين فعلاً - المختار واللي جنبه - وبيقرا لون الخلفية من
الصورة، وبيقارنه بالتوكن اللي الثيم بيدّيه للاختيار. فلو حد رجّع القاعدة
لحالة «حد بس»، الصف المختار بيرجع للون `$row` والاختبار بيقع.
"""
import unittest

from test_qt import HAVE_QT, WorkspaceFixture, make_video

if HAVE_QT:
    from test_qt import QtCore


def fill_of(row):
    """لون خلفية الصف، من الصورة اللي اترسمت فعلاً.

    بنقرا شريط أفقي تحت النص وفوق الحد: أغلب بكسلاته هي الخلفية، والنص
    والأزرار مش واصلينه.
    """
    image = row.grab().toImage()
    counts = {}
    top = int(image.height() * 0.72)
    bottom = image.height() - 6
    for y in range(max(top, 0), max(bottom, top + 1)):
        for x in range(12, max(image.width() - 12, 13)):
            colour = image.pixel(x, y) & 0xFFFFFF
            counts[colour] = counts.get(colour, 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda pair: pair[1])[0]


def as_int(hex_text):
    return int(hex_text.lstrip("#"), 16)


def distance(one, other):
    return (abs(((one >> 16) & 255) - ((other >> 16) & 255))
            + abs(((one >> 8) & 255) - ((other >> 8) & 255))
            + abs((one & 255) - (other & 255)))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheSelectedRowIsVisible(WorkspaceFixture, unittest.TestCase):
    def two_rows(self, dark):
        engine, window = self.make(lang="en")
        window.add_paths([make_video(None, "first_take.mp4"),
                          make_video(None, "second_take.mp4")])
        self.theme.apply(self.app, dark, 100)
        for _ in range(5):
            self.app.processEvents()
        queue = window.workspace.queue
        queue.select(0)
        for _ in range(5):
            self.app.processEvents()
        return queue, queue.rows[0], queue.rows[1]

    def test_the_selected_row_has_a_fill_of_its_own(self):
        """الخلفية بتفرّق، مش الحد لوحده - وده اللي الشخص بيشوفه من بعيد."""
        problems = []
        for dark in (False, True):
            _queue, selected, plain = self.two_rows(dark)
            palette = self.theme.palette(dark)
            card = as_int(palette["card"])
            got_selected, got_plain = fill_of(selected), fill_of(plain)
            name = "dark" if dark else "light"
            apart = distance(got_selected or 0, got_plain or 0)
            off_card = distance(got_selected or 0, card)
            if apart < 16 or off_card < 16:
                problems.append(
                    "%s: the selected row is filled %06x and the row beside it "
                    "%06x - %d apart, and %d from the card %06x. A selected row "
                    "the same colour as the others is a selection nobody can see"
                    % (name, got_selected or 0, got_plain or 0, apart, off_card, card))
        self.assertEqual(problems, [], "; ".join(problems))

    def test_a_failed_selected_row_still_looks_failed(self):
        """الاختيار ميمسحش إشارة الفشل: الصف الفاشل بيفضل أحمر لما يتختار."""
        problems = []
        for dark in (False, True):
            queue, selected, _plain = self.two_rows(dark)
            queue.batch.set_state(0, "failed", error="ffmpeg said no")
            for _ in range(5):
                self.app.processEvents()
            palette = self.theme.palette(dark)
            failed_want = as_int(palette["failed_bg"])
            got = fill_of(selected)
            if got != failed_want:
                problems.append("%s: a failed selected row is %06x, and $failed_bg is %06x"
                                % ("dark" if dark else "light", got or 0, failed_want))
        self.assertEqual(problems, [], "; ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
