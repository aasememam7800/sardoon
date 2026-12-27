# -*- coding: utf-8 -*-
"""The failed file card holds its own buttons, in both languages and at every scale.

The office's report said the buttons on a failed file are squeezed outside the
card. That is a geometry claim, and a picture can show it but only a comparison
of rectangles can fail a build: every control the person is meant to press on
that card has to sit inside the card's own rectangle, in English and in Arabic,
at 100% and at 140% - the size at which the type grows and the side column does
not.

A control that is hidden is reported too: on a failed card the retry and the log
are the two things the person came to press, and a card that draws its buttons
off the edge or hides them has failed the same way.
"""
import unittest

from test_qt import HAVE_QT, WorkspaceFixture, make_video

if HAVE_QT:
    from test_qt import QtCore

# الأزرار اللي على كارت الملف الفاشل. الشارة علامة حالة مش زرار، فمش داخلة.
PRESSABLE = ("retry", "redo", "log_btn", "expand_btn")


def inside(child, parent):
    """(بداخل؟، المستطيل بالنسبة للأب) - مقارنة مستطيلات، مش صورة."""
    origin = child.mapTo(parent, QtCore.QPoint(0, 0))
    rectangle = QtCore.QRect(origin, child.size())
    return parent.rect().contains(rectangle), rectangle


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TheFailedCardKeepsItsButtonsInside(WorkspaceFixture, unittest.TestCase):
    def failed_card(self, lang, percent):
        engine, window = self.make(lang=lang)
        window.add_paths([make_video(None, "interview_take_03.mp4")])
        window.batch.set_state(0, "failed",
                               error="ffmpeg said the audio stream is missing")
        # المقاس بيتغيّر بعد ما النافذة اتبنت، فالتخطيط بيعيد نفسه من جديد -
        # ودي نفس الطريقة اللي الشخص بيغيّر بيها مقاس الواجهة.
        self.theme.apply(self.app, True, percent)
        for _ in range(5):
            self.app.processEvents()
        return window.workspace.queue.rows[0]

    def test_every_button_on_the_failed_card_sits_inside_it(self):
        outside = []
        for lang in ("en", "ar"):
            for percent in (100, 140):
                row = self.failed_card(lang, percent)
                for name in PRESSABLE:
                    control = getattr(row, name)
                    if not control.isVisible():
                        continue
                    fits, rectangle = inside(control, row)
                    if not fits:
                        outside.append("%s at %d%%: %s is %s, outside the card %s"
                                       % (lang, percent, name, rectangle,
                                          row.rect()))
                self.assertEqual(row.rect().width(), row.width())
        self.assertEqual(outside, [], "buttons drawn outside the failed card: %r"
                         % (outside,))

    def test_no_two_controls_on_the_card_are_drawn_on_top_of_each_other(self):
        """«مضغوطين» يعني فوق بعض، مش بس بره الحدود.

        عمود الأزرار على جنب، والكارت ارتفاعه ثابت - فلما الخط يكبر الأزرار
        بتكبر والارتفاع ما بيكبرش، فالتخطيط بيزقّهم في بعض. الزر اللي فوق زر
        تاني هو زرارين مش موجودين: الشخص بيضغط اللي شايفه وبيحصّل اللي تحته.
        """
        overlaps = []
        for lang in ("en", "ar"):
            for percent in (100, 140):
                row = self.failed_card(lang, percent)
                drawn = []
                for name in PRESSABLE + ("chip",):
                    control = getattr(row, name)
                    if not control.isVisible():
                        continue
                    _fits, rectangle = inside(control, row)
                    drawn.append((name, rectangle))
                for index, (first_name, first) in enumerate(drawn):
                    for second_name, second in drawn[index + 1:]:
                        shared = first.intersected(second)
                        if shared.width() > 0 and shared.height() > 0:
                            overlaps.append(
                                "%s at %d%%: %s %s and %s %s share %s"
                                % (lang, percent, first_name, first,
                                   second_name, second, shared))
        self.assertEqual(overlaps, [],
                         "controls drawn on top of each other on the failed "
                         "card: %r" % (overlaps,))

    def test_the_two_things_a_person_presses_on_a_failed_card_are_there(self):
        """«السجل» و«حاول تاني» - الاتنين ظاهرين، مش مخفيين ولا بره الكارت."""
        missing = []
        for lang in ("en", "ar"):
            for percent in (100, 140):
                row = self.failed_card(lang, percent)
                for name in ("retry", "log_btn"):
                    control = getattr(row, name)
                    if not control.isVisible():
                        missing.append("%s at %d%%: %s is not visible"
                                       % (lang, percent, name))
                        continue
                    fits, rectangle = inside(control, row)
                    if not fits:
                        missing.append("%s at %d%%: %s at %s, card is %s"
                                       % (lang, percent, name, rectangle,
                                          row.rect()))
        self.assertEqual(missing, [],
                         "a failed card without a reachable retry or log: %r"
                         % (missing,))


if __name__ == "__main__":
    unittest.main()
