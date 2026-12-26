# -*- coding: utf-8 -*-
"""الزرار المقفول لازم يبان مقفول.

الشيبس وزرار مسح الطابور اتقفلوا وهما فاضيين، والسبب في التلميح - لكن الشكل
ما اتغيّرش: نفس اللون ونفس الوزن. زرار مقفول بيبان شغال هو نفس العيب بصوت
أهدى، فالقياس هنا على البكسلات مش على الحالة.

القاعدة اللي بيتأكد منها: **اللون المقفول أخفض في الإضاءة النسبية من الشغال**،
في الثيمين - مش لون مختلف بنفس الإضاءة (ده ما ينفعش لقارئ ما بيفرّق الألوان،
وما بيبانش في صورة أبيض وأسود)، ومش أقوى منه (اللي حصل في الثيم الفاتح أول مرة).
"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from test_qt import HAVE_QT, WorkspaceFixture  # noqa: E402

if HAVE_QT:
    from PySide6 import QtGui

    def _luminance(colour):
        def channel(value):
            value = value / 255.0
            return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        return (0.2126 * channel(colour.red()) + 0.7152 * channel(colour.green())
                + 0.0722 * channel(colour.blue()))

    def _contrast(first, second):
        a, b = _luminance(first), _luminance(second)
        high, low = max(a, b), min(a, b)
        return (high + 0.05) / (low + 0.05)

    def _ink(widget):
        """(الخلفية، لون النص) من البكسلات: الخلفية هي الأكثر تكرارًا، والنص هو
        أول لون مختلف عنها بشكل واضح - مش أبعد بكسل، لأن أبعد بكسل في زرار
        بإطار هو الإطار نفسه."""
        parent = widget.parentWidget()
        image = parent.grab().toImage().copy(widget.geometry())
        counts = {}
        for y in range(image.height()):
            for x in range(image.width()):
                colour = image.pixelColor(x, y)
                key = (colour.red(), colour.green(), colour.blue())
                counts[key] = counts.get(key, 0) + 1
        ordered = sorted(counts.items(), key=lambda item: -item[1])
        surface = QtGui.QColor(*ordered[0][0])
        # النص هو أكتر لون متكرر بعيد عن الخلفية بفارق واضح. أول لون مختلف خالص
        # بيكون بكسل تنعيم على الحدود، وقياسه بيقول إن الحالتين زي بعض.
        for key, _count in ordered[1:]:
            colour = QtGui.QColor(*key)
            if _contrast(colour, surface) > 2.0:
                return surface, colour
        far = max((QtGui.QColor(*key) for key, _n in ordered[1:]),
                  key=lambda c: _contrast(c, surface))
        return surface, far


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ADisabledControlLooksDisabled(WorkspaceFixture, unittest.TestCase):

    def _states(self, dark, lang, pick):
        engine, window = self.make(lang=lang)
        self.theme.apply(self.app, dark, 100)
        self.app.processEvents()
        disabled = _ink(pick(window))
        folder, paths = self.files("a.mp4")
        window.add_paths(paths)
        self.app.processEvents()
        enabled = _ink(pick(window))
        return (disabled, enabled)

    def _assert_dimmer(self, label, dark, lang, pick):
        (d_surface, d_ink), (e_surface, e_ink) = self._states(dark, lang, pick)
        disabled_contrast = _contrast(d_ink, d_surface)
        enabled_contrast = _contrast(e_ink, e_surface)
        self.assertLess(
            disabled_contrast, enabled_contrast - 1.0,
            "%s in %s/%s: the disabled ink is not dimmer than the enabled ink "
            "(%.2f against %.2f) - a control that looks available and answers "
            "nothing is the defect, quieter"
            % (label, "dark" if dark else "light", lang,
               disabled_contrast, enabled_contrast))
        self.assertGreater(
            disabled_contrast, 1.6,
            "%s in %s/%s: the disabled ink is below the legibility floor (%.2f)"
            % (label, "dark" if dark else "light", lang, disabled_contrast))

    def test_clear_queue_is_dimmer_when_it_is_disabled(self):
        for dark in (True, False):
            for lang in ("en", "ar"):
                self._assert_dimmer("clear queue", dark, lang,
                                    lambda w: w.workspace.queue.clear_btn)

    def test_the_mode_chip_is_dimmer_when_it_is_disabled(self):
        for dark in (True, False):
            for lang in ("en", "ar"):
                self._assert_dimmer("the mode chip", dark, lang,
                                    lambda w: w.workspace.mode_chip)


if __name__ == "__main__":
    unittest.main()
