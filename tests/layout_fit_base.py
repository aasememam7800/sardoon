# -*- coding: utf-8 -*-
"""حارس الهندسة: الشاشة الافتراضية 1060x760 بتشيل كل عنصر من غير تراكب ومن غير قص.

اختبارات السلوك بتتحقق إن كل زرار بيعمل اللي بيقول عليه، ومش بتشوف إذا كان نصه
بيتقصّ ولا بيغطي اللي جنبه. شريط التصدير طلع للإصدار ده وفيه ١٥ عنصر: تخطيطه
كان بيطلب 1367 بكسل والديفولت 1060، فزرار «ابدأ التصدير» كان بيترسم 73 من 166،
ومسار الخرج كان بيركب على العدّاد — ومحدش لاحظ، لأن كل الفحوص كانت سلوك.

اللي هنا بيقيس الهندسة نفسها: الشاشة لازم تقدر تكون 1060x760 فعلًا، مفيش عنصرين
ظاهرين بيغطي بعض، ومفيش عنصر نصه أوسع من المساحة اللي التخطيط إدّاها له.
"""
import os
import sys
import tempfile
import unittest

from subflow_qt import burnpanel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from qt_teardown import destroy  # noqa: E402

import tkstub  # noqa: E402

tkstub.install()

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    HAVE_QT = True
except Exception:                                     # pragma: no cover
    HAVE_QT = False

from test_qt import FakeEngine, make_srt  # noqa: E402

# مقاس التصميم هو الرقم اللي المتطلب بيسميه: docs/CONSTITUTION.md «شاشة تناسب
# 1060x760 من غير ما تخبي الاختيارات ولا النتيجة». الحارس بيقيس ده، مش مقاس
# أوسع بيخلّي المقارنة تعدّي.
DESIGN_WINDOW_W = 1060

# الفجوة المسجّلة: العربي على Windows بيطلب 1058 بكسل محتوى والمتاح عنده 1046
# (1060 ناقص 14 شريط)، متقاسة على head 0d59694b في run 52010689395 بتاريخ
# 2026-12-26T21:23:29Z. الفجوة مكتوبة هنا مرة واحدة بأرقامها وباللي بتقيسه،
# وبتقفل لما التخطيط يتحلّ - مش بإن الحارس يتوسّع. الحارس بيسأل السؤالين: هل
# الفجوة لسه بنفس الأرقام، وهل فيه فجوة تانية محدش كتبها.
KNOWN_GAPS = (
    {"lang": "ar", "axis": "width", "platform": "windows",
     "need": 1058, "available": 1046,
     "head": "0d59694b", "run": 52010689395,
     "measured": "2026-12-26T21:23:29Z",
     "where": "the queue's layout-guard row, the one about a guard that measures "
              "a size the requirement does not name"},
)


def running_platform():
    """المنصة اللي بنقيس عليها دلوقتي، بنفس الاسم اللي الفجوات بتتسجّل بيه."""
    import sys
    return "windows" if sys.platform.startswith("win") else sys.platform


def gap_for(lang, axis, platform=None):
    """الفجوة المسجّلة لغةً ومحورًا، أو None لو مفيش فجوة مسجّلة.

    الفجوة بتاعة منصة: العربي على Windows بيطلب 1058، وعلى لينكس 1028 فيدخل.
    فالحارس بيطبّق الفجوة على المنصة اللي اتقاست عليها بس، وعلى الباقي بيسأل
    السؤال الصريح: يدخل ولا لأ.
    """
    if platform is None:
        platform = running_platform()
    for gap in KNOWN_GAPS:
        if gap["lang"] == lang and gap["axis"] == axis and gap["platform"] == platform:
            return gap
    return None


def gap_problem(gap, need, available):
    """None لو الفجوة لسه بتوصف الواقع، وإلا الجملة اللي بتقول إيه اللي اتغيّر.

    الفجوة المسجّلة مش تصريح دائم: لو التخطيط بقى محتاج أكتر، أو المتاح زاد،
    الأرقام المكتوبة بقت كلام عن ماضي. والرسالة بتقول الرقمين عشان اللي بيقرا
    يعرف يصلّح مين.
    """
    if need != gap["need"]:
        return ("the recorded gap for %s %s says the layout needs %d px, and it now "
                "needs %d: the number in the record is out of date, so the gap is "
                "not the one written down (%s)"
                % (gap["lang"], gap["axis"], gap["need"], need, gap["where"]))
    if available != gap["available"]:
        return ("the recorded gap for %s %s says %d px are available, and %d are "
                "now: the record describes a window size that no longer exists (%s)"
                % (gap["lang"], gap["axis"], gap["available"], available,
                   gap["where"]))
    return None
WINDOW_W = DESIGN_WINDOW_W
WINDOW_H = 760
# أصغر من كده تراكب مش تراكب: الحدود والظلال بتلمس بعضها
TOUCH = 2
# فرق بكسلات في قياس العرض: القياس بيتاخد والارتفاع مختلف شوية، والنص الملفوف
# بيرجّع عرض مختلف ببكسلات مع الارتفاع. العيب اللي الاختبار ده بيمسكه ٣٠-١٣٠.
PIXELS = 4
# أطول طول مسموح لشريط التصدير السفلي: الشريط بيدخل في حارس النافذة،
# فلو كبر الحارس بيكبر معاه. المقيس 54 عند 1366 و64 عند أضيق عرض.
BAR_HEIGHT_CEILING = 80
# أقصى فرق مسموح بين قاع لوحة السطور وحرف الـviewport بعد التمرير لآخره.
# المقيس في سبع حالات (en/ar × 100/125/140 عند العرض المرجعي، و1010×477،
# و1000×560): 13 بكسل في كلها. السقف 20 بيسيب سبعة بكسل هامش، وأي
# تقصير في مدى السكرول بيطلع أكبر من كده.
REACH_SLACK = 20
# تراكب مقصود: الشارة بتترسم فوق سطح الفيديو عن قصد، وده تصميم مش عيب
OVERLAYS = {"PlayerBadge"}


def text_of(widget):
    for name in ("text", "currentText"):
        value = getattr(widget, name, None)
        if callable(value):
            try:
                value = value()
            except Exception:
                continue
            if isinstance(value, str) and value.strip():
                return value
    return ""


def shown(widget):
    return (widget.isVisible() and not widget.isHidden()
            and widget.width() > 0 and widget.height() > 0)


def direct_children(parent):
    return [child for child in parent.findChildren(
        QtWidgets.QWidget, options=QtCore.Qt.FindDirectChildrenOnly) if shown(child)]


def rect_in(widget, parent):
    return QtCore.QRect(widget.mapTo(parent, QtCore.QPoint(0, 0)), widget.size())


def overlaps(parent):
    """كل زوج من الإخوة الظاهرين بيتغطى أكتر من لمسة حدود."""
    found = []
    kids = direct_children(parent)
    for i in range(len(kids)):
        for j in range(i + 1, len(kids)):
            first, second = kids[i], kids[j]
            if first.objectName() in OVERLAYS or second.objectName() in OVERLAYS:
                continue
            shared = rect_in(first, parent).intersected(rect_in(second, parent))
            if shared.width() > TOUCH and shared.height() > TOUCH:
                found.append("%s %r over %s %r by %dx%d" % (
                    first.metaObject().className(), text_of(first)[:24],
                    second.metaObject().className(), text_of(second)[:24],
                    shared.width(), shared.height()))
    return found


def squeezed(widget):
    """عنصر ظاهر بيحمل نص، والتخطيط إدّاه أقل من اللي نصه محتاجه."""
    if not shown(widget):
        return ""
    policy = widget.sizePolicy().horizontalPolicy()
    if policy == QtWidgets.QSizePolicy.Ignored:
        return ""                       # بيتقصّ عن قصد، والنص الكامل في التلميح
    if isinstance(widget, QtWidgets.QLabel) and widget.wordWrap():
        return ""                       # بيلفّ سطور، فالعرض مش مقياس
    if not text_of(widget):
        return ""
    needed = widget.minimumSizeHint().width()
    if needed and widget.width() < needed:
        parent = widget.parent()
        keeper = getattr(widget, "_width_keeper", None)
        return ("%s %r is %d px wide, needs %d [name %r, parent %s, hint %d, "
                "minimumWidth %d, keeper %s]" % (
                    widget.metaObject().className(), text_of(widget)[:32], widget.width(),
                    needed, widget.objectName(),
                    parent.metaObject().className() if parent is not None else None,
                    widget.sizeHint().width(), widget.minimumWidth(),
                    "the same object" if keeper is not None
                    and keeper.control is widget else "not this object"))
    return ""


def text_box(widget):
    """حدود النص اللي اترسم جوه الليبل: (أول عمود، آخر عمود، عرض الليبل)."""
    image = widget.grab().toImage()
    left = right = None
    for x in range(image.width()):
        for y in range(image.height()):
            color = image.pixelColor(x, y)
            if color.alpha() > 0 and (color.red() + color.green() + color.blue()) > 90:
                left = x if left is None else left
                right = x
                break
    return left, right, image.width()


def chevron_ink(button):
    """بكسلات السهم المرسومة في زرار الفتح، عمود بعمود.

    الخلفية بتتاخد من أكتر لون موجود في الزرار، والحبر هو اللي مش خلفية،
    فالسهم والنص بيتقاسوا من اللي اترسم فعلًا مش من الإعدادات.
    """
    image = button.grab().toImage()
    seen = {}
    for x in range(image.width()):
        for y in range(image.height()):
            value = image.pixelColor(x, y).rgba()
            seen[value] = seen.get(value, 0) + 1
    background = QtGui.QColor.fromRgba(max(seen, key=seen.get))
    level = background.red() + background.green() + background.blue()
    rect = button.chevron_rect()

    def column(x, top, bottom):
        count = 0
        for y in range(top, bottom):
            color = image.pixelColor(x, y)
            if abs(color.red() + color.green() + color.blue() - level) > 90:
                count += 1
        return count

    inside = [column(x, rect.top(), rect.bottom() + 1)
              for x in range(rect.left(), rect.right() + 1)]
    # برّه السهم: النص بس. الإطار نفسه حبر برضه، فبنسيبه من الطرفين.
    frame = 6
    outside = [column(x, 0, image.height())
               for x in range(frame, image.width() - frame)
               if not (rect.left() <= x <= rect.right())]
    return inside, outside, rect
def undo_look(button):
    """شكل زرار «تراجع» اللي اترسم فعلًا، مش الستايل اللي مكتوب.

    edge: عدد البكسلات المرسومة في أول عمود (الحد من فوق لتحت).
    mid:  قناة الألفا عند نص العمود الأول - الحد موجود هناك ولا لأ.
    bright: عدد بكسلات النص الفاتحة (فوق 600 من 765).

    `edge` لوحده كان بيقيس **طول** الزرار مش الحد: الحد بيترسم مستقيم بين
    القوسين (border-radius: 7px)، فالعدد بيطلع طول الزرار ناقص القوسين -
    ١٦ عند زرار ٢٣ بكسل. الرقم اللي كان مكتوب هنا (٢٩) اتقاس على زرار أطول،
    والسطر فضل أحمر بعد ما الزرار قصّر: عيب في الرقم مش في الزرار. `mid`
    بيسأل السؤال اللي السطر بيقوله: الحد مرسوم على الحيطة اليسرى ولا لأ.
    """
    image = button.grab().toImage()
    edge = sum(1 for y in range(image.height())
               if image.pixelColor(0, y).alpha() > 0)
    mid = image.pixelColor(0, image.height() // 2).alpha()
    bright = 0
    for x in range(image.width()):
        for y in range(image.height()):
            color = image.pixelColor(x, y)
            if color.alpha() > 0 and color.red() + color.green() + color.blue() > 600:
                bright += 1
    return edge, mid, bright


def walk(widget):
    for child in direct_children(widget):
        yield child
        for deeper in walk(child):
            yield deeper


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")

class LayoutFitBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import i18n
        from subflow_qt import theme
        cls.i18n, cls.theme = i18n, theme
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        # الخط بييجي من المنتج: Liberation Sans أول عيلة في theme.FONT_FAMILIES،
        # وملفها في theme.FONT_FILES. الاختبارات ما بتثبّتش خط خاص بيها.
        i18n.load()

    def make(self, lang="en", queued=False, resize=True):
        from subflow_qt.window import MainWindow
        self.i18n.set_language(lang)
        engine = FakeEngine()
        values = engine.load_settings()
        values["ui_language"] = lang
        self.theme.apply(self.app, True, 100)
        window = MainWindow(engine, values)
        # الحجم اللي التطبيق اختاره بنفسه، قبل ما النافذة تظهر: بعد show()
        # ممكن مدير النوافذ يغيّره، والقراءة دي هي اختيار التطبيق.
        window.chosen_size = (window.width(), window.height())
        window.show()
        self.app.processEvents()
        if queued:
            folder = tempfile.mkdtemp()
            path = os.path.join(folder, "interview_take_03.mp4")
            with open(path, "wb") as handle:
                handle.write(b"v" * 2048)
            window.add_paths([path])
            self.app.processEvents()
        if resize:
            window.resize(WINDOW_W, WINDOW_H)
            self.app.processEvents()
        self.addCleanup(destroy, window)
        return window

    def screen(self, width=1920, height=1080):
        """الشاشة اللي الاختبار بيجري عليها، مسمّاة ومثبّتة.

        الحارس بيتحدد بالشاشة المتاحة، وشاشة الـoffscreen هنا ٨٠٠×٨٠٠: أي
        اختبار بيسأل عن المحتوى من غير ما يسمّي شاشة بيقيس سقف ٨٠٠ بكسل مش
        المحتوى. الاختبارات اللي بتسأل عن المحتوى بتقول شاشتها.
        """
        from subflow_qt.window import MainWindow
        rect = QtCore.QRect(0, 0, width, height)
        # الـstaticmethod نفسه، مش الدالة: إرجاع الدالة العادية بيخليها method
        # فتاخد self كأول وسيط وتفشل كل الاختبارات اللي بعدها.
        original = MainWindow.__dict__["_available"]
        MainWindow._available = staticmethod(lambda: QtCore.QRect(rect))
        self.addCleanup(setattr, MainWindow, "_available", original)
        return rect

    def states(self, lang="en"):
        return (self.make(lang, queued=False), self.make(lang, queued=True))

    # ---------- الشاشة نفسها ----------
    def _loaded_lines(self, lang, count=12, text="سطر طويل للاختبار رقم %d"):
        window = self.make(lang, queued=True)
        folder = tempfile.mkdtemp()
        srt = os.path.join(folder, "lines.srt")
        with open(srt, "w", encoding="utf-8") as handle:
            for number in range(1, count + 1):
                handle.write("%d\n00:00:%02d,000 --> 00:00:%02d,500\n%s\n\n"
                             % (number, number, number, text % number))
        window.workspace.lineset.load(srt)
        return window

    def _burn_open(self, window):
        window.workspace.lines.select_source(0)
        for _ in range(3):
            self.app.processEvents()
        window.workspace._toggle_burn_panel(True)
        for _ in range(6):
            self.app.processEvents()
        return window.workspace.lines

