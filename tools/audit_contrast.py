# -*- coding: utf-8 -*-
"""Contrast audit of the interface stylesheet, in both themes.

The numbers come from the same stylesheet Qt is given (theme.stylesheet), with
the $tokens already resolved, so a colour here is the colour on screen. A rule
that sets a text colour but no background is measured against every surface it
can sit on, and the worst one is reported.

    python3 tools/audit_contrast.py [--all]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subflow_qt import theme  # noqa: E402

FLOOR = 4.5
# حالة التعطيل ليها أرضية تانية، مش استثناء من غير رقم. WCAG 2.1 مستوى AA
# (1.4.3 Contrast) بيستثني مكوّنات الواجهة غير النشطة من 4.5:1: الزرار المقفول
# مش نص بيقراه الشخص، ولو جبرناه على 4.5:1 بيبان شغال - وده أسوأ من الخفوت
# اللي بيقول «مش متاح». الأرضية هنا 3:1 عشان يفضل مقروء ومش شبح.
DISABLED_FLOOR = 3.0


def floor_for(selector):
    """أرضية التباين للقاعدة: 3:1 للـdisabled (WCAG 1.4.3)، و4.5:1 لغيره."""
    return DISABLED_FLOOR if ":disabled" in selector else FLOOR
SURFACES = ("bg", "card", "panel")
THEMES = (("dark", True), ("light", False))


def _channel(value):
    value = value / 255.0
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(hex_color):
    text = hex_color.lstrip("#")
    red, green, blue = (int(text[index:index + 2], 16) for index in (0, 2, 4))
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def contrast(first, second):
    a, b = luminance(first), luminance(second)
    if a < b:
        a, b = b, a
    return (a + 0.05) / (b + 0.05)


def rules(text):
    """(selector, {property: value}) for every block in the stylesheet."""
    out = []
    for block in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
        selector = " ".join(block.group(1).split())
        body = {}
        for piece in block.group(2).split(";"):
            if ":" not in piece:
                continue
            name, value = piece.split(":", 1)
            body[name.strip().lower()] = value.strip()
        if selector and body:
            out.append((selector, body))
    return out


def line_of(selector, source):
    head = selector.split()[0].split(":")[0].split("[")[0]
    for number, line in enumerate(source.splitlines(), 1):
        if head and head in line:
            return number
    return 0


# النص اللي بيقعد على خلفية أبوه، مش على خلفية الثيم. الحارس القديم كان
# بيحسب $amber على bg/card/panel ويسيبه يعدّي، وفي الحقيقة النص ده جوه
# QFrame#StatusStrip اللي ليه خلفيته الخاصة - واللي بيشوفه الشخص هو اللي
# بيتقاس. على #603 الحارس كان أعمى عن الحالة دي، والنص في الثيم الفاتح كان
# 1.10:1 وهو أخضر.
SURFACE_OF = {
    "QLabel#StatusText": "QFrame#StatusStrip",
    "QLabel#QueueName": 'QFrame#QueueRow[state="failed"]',
    "QLabel#QueueMeta": 'QFrame#QueueRow[state="failed"]',
    "QLabel#QueueReason": 'QFrame#QueueRow[state="failed"]',
}


def hardcoded_backgrounds(text):
    """قواعد بتكتب خلفيتها بالهيكس بدل ما تاخدها من اللوحة.

    الخلفية المكتوبة بالإيد مش بتتغير مع الثيم، والنص اللي فوقها بييجي من
    اللوحة - ففي الثيم الفاتح النص الغامق بيقعد على خلفية غامقة. ولو القاعدة
    ما كتبتش `color` (بتورّثه)، فحص التباين ما بيشوفهاش خالص: على main كانت
    `QLineEdit#TimeField` و`QFrame#TimeBox` بخلفية `#0f1418` ونص 1.12:1،
    والحارس بيقول صفر. القاعدة: الخلفيات من اللوحة، والحارس ده بيفرضها.
    """
    out = []
    for selector, body in rules(text):
        background = body.get("background", "")
        if background.startswith("#"):
            out.append("%s { background: %s }" % (selector, background))
    return out


def audit(dark):
    values = theme.palette(dark)
    text = theme.stylesheet(dark)
    source = open(theme.__file__, encoding="utf-8").read()
    found = []
    parsed = rules(text)
    # خلفية كل قاعدة، عشان الأبناء اللي في SURFACE_OF يتحسبوا عليها
    backgrounds = {}
    for selector, body in parsed:
        background = body.get("background", "")
        if background.startswith("#"):
            backgrounds[selector] = background
    for selector, body in parsed:
        color = body.get("color", "")
        if not color.startswith("#"):
            continue
        own = body.get("background", "")
        parent = SURFACE_OF.get(selector)
        if parent is not None:
            # الخلفية اللي بيشوفها الشخص: بتاعت الأب لو ليه خلفية، وإلا خلفية الثيم.
            above = backgrounds.get(parent, "")
            candidates = [above] if above.startswith("#") else [values[name] for name in SURFACES]
        elif own.startswith("#"):
            candidates = [own]
        else:
            candidates = [values[name] for name in SURFACES]
        worst = min(candidates, key=lambda surface: contrast(color, surface))
        found.append((contrast(color, worst), selector, color, worst,
                      line_of(selector, source)))
    return sorted(found)


def main():
    show_all = "--all" in sys.argv
    for name, dark in THEMES:
        rows = audit(dark)
        under = [row for row in rows if row[0] < floor_for(row[1])]
        print("== %s theme: %d text rules, %d under their floor (%.1f:1, disabled %.1f:1)"
              % (name, len(rows), len(under), FLOOR, DISABLED_FLOOR))
        print("  %-6s %-9s %-9s %-5s %s" % ("ratio", "colour", "on", "line", "selector"))
        for ratio, selector, color, surface, line in rows:
            if ratio >= floor_for(selector) and not show_all:
                continue
            print("  %-6.2f %-9s %-9s %-5d %s" % (ratio, color, surface, line, selector[:64]))


if __name__ == "__main__":
    main()
