# -*- coding: utf-8 -*-
"""الألوان والخطوط والـQSS. نفس هوية SubFlow (الأخضر الداكن) بس بشكل أحدث."""
import re
import os
import sys
import tempfile
from string import Template

from PySide6 import QtGui, QtWidgets

LIGHT = dict(bg="#f5f3f1", card="#ffffff", border="#e3ded9", text="#201e1d", muted="#6b655f",
             accent="#1f7a64", accent_hover="#186553", accent_text="#ffffff",
             danger="#b32f2f", danger_hover="#962626", soft="#ece8e4", input_bg="#ffffff",
             selection="#cfe9e1", side="#ffffff",
             deep="#eeeae6", panel="#ffffff", row="#f7f5f3", row_hover="#efece8",
             border_soft="#e6e1dc", blue="#1f6feb", blue_hover="#1a5fd0",
             amber="#7a5210", green="#1f7a64", chip_text="#4a453f", disabled_text="#8b857e",
             reason="#a3261f",
             # الخلفيات اللي كانت مكتوبة بالهيكس في الستايل: في الفاتح لازم تبقى
             # فاتحة، وإلا النص الغامق بيقعد على خلفية غامقة (1.10:1).
             field_bg="#ffffff", field_border="#c9c2bb",
             player_bg="#efece8", badge_bg="#e9e4de", badge_hover="#ded7cf",
             badge_pressed="#d2c9c0", chip_on_bg="#e2f1ec", progress_track="#ece8e4",
             player_fg="#201e1d", badge_fg="#4a453f", chip_on_fg="#14614e", chip_on_border="#9cc9ba",
             strip_bg="#fdf4dc", strip_border="#e4d3a4",
             failed_bg="#fbecec", failed_border="#e6c2c2",
             # الصف المختار في قايمة السطور: كان لونه غامق مكتوب بالإيد
             # في الثيمين، فالسطر المختار في الفاتح كان نص غامق على
             # خلفية غامقة (1.04:1). الخلفية والحد بقوا توكنز، والقيم
             # الغامقة هي نفس القديمة بالحرف عشان رسم الثيم الغامق ما يتغيّرش.
             line_selected_bg="#e2ecfc", line_selected_border="#1f6feb",
             # الصف المختار في القايمة: القاعدة كانت بتغيّر لون الحد بس،
             # فالخلفية نفس خلفية كل صف تاني - يعني في الفاتح مفيش فرق
             # تشوفه غير خط رفيع. ده توكن خلفية اختيار القايمة، منفصل عن
             # بتاع قايمة السطور لأن السطحين مختلفين والقيمة الغامقة
             # محتاجة فرق أكبر عشان تبان.
             queue_selected_bg="#e2ecfc")
DARK = dict(bg="#151617", card="#1e2022", border="#2d3033", text="#eceae8", muted="#9b9792",
            accent="#35a085", accent_hover="#2b8970", accent_text="#0d1512",
            danger="#ef7070", danger_hover="#d95a5a", soft="#272a2d", input_bg="#181a1c",
            selection="#24483f", side="#1a1b1d",
            deep="#0d0f11", panel="#14171a", row="#191d21", row_hover="#1d2227",
            border_soft="#23282d", blue="#2f6fed", blue_hover="#3b7bf5",
            amber="#d9a13b", green="#35a085", chip_text="#8b9299", disabled_text="#6b7278",
            reason="#f2a29c",
            field_bg="#0f1418", field_border="#3d464f",
            player_bg="#0a0c0e", badge_bg="#1a2027", badge_hover="#232b34",
            badge_pressed="#2b3540", chip_on_bg="#16302a", progress_track="#101418",
            player_fg="#ffffff", badge_fg="#9fb3c8", chip_on_fg="#4ade9b", chip_on_border="#1e6b4c",
            strip_bg="#1a1508", strip_border="#3a2e12",
            failed_bg="#1c1315", failed_border="#3a1a1a",
            line_selected_bg="#131c26", line_selected_border="#2f6fed",
            queue_selected_bg="#1f2a36")

# ويندوز: Segoe UI فيه عربي. الباقي احتياطي لو الخط مش موجود.
# الخط بيتبعت مع البرنامج (fonts/) ومش معتمد على اللي على جهاز المستخدم: خط
# رفيع أو ناقص على ويندوز بيخلي العربي مش مقروء، والخط اللي بييجي متأخر أسوأ من
# اللي موجود. Noto Sans Arabic بيغطي العربي واللاتيني والأرقام، فالسطر المخلوط
# مايقلبش خط في نصه.
# الخط اللاتيني الأول، والعربي بيرجع لـNoto Sans Arabic. المنتج ما كانش
# بيشيل خط لاتيني، فالنص اللاتيني كان بيترسم بـNoto Sans Arabic بارتفاع
# سطر ٢٨ مقابل ١٥ لـLiberation - ضعف الارتفاع تقريبًا - وكل عيوب
# التخطيط اللي اتعقبت كانت نتيجة لكده.
FONT_FAMILIES = ["Liberation Sans", "Noto Sans Arabic", "Segoe UI",
                 "Noto Naskh Arabic UI", "Tahoma", "Arial"]
FONT_FILES = ("LiberationSans-Regular.ttf", "NotoSansArabic-Regular.ttf",
              "NotoSansArabic-Medium.ttf", "NotoSansArabic-Bold.ttf")
_LOADED_FONTS = []

# جدول الأدوار: المقاس والوزن لكل دور في الواجهة، باللاتيني والعربي. العربي
# بياخد درجة أكبر (15 مش 14) ووزن 500، لأن الخط العربي في نفس المقاس بيبان
# أصغر وأرفع من اللاتيني جنبه. الجدول هو المصدر: أي مقاس في QSS أو في كود
# بياخد قيمته من هنا، والحارس في tests/test_the_type_scale.py بيفشل لو حد كتب
# مقاس مش في الجدول.
ROLE_SCALE = {
    # role: (latin_px, latin_weight, arabic_px, arabic_weight)
    "brand":      (21, 700, 21, 700),
    "h1":         (20, 700, 20, 700),
    "h2":         (13, 600, 14, 600),
    "panel_title": (15, 700, 16, 700),
    "body":       (14, 400, 15, 500),
    "button":     (14, 600, 15, 600),
    "file_name":  (13, 600, 14, 600),
    "meta":       (13, 400, 14, 400),
    "caption":    (13, 400, 13, 400),
    "mono":       (13, 400, 14, 400),
}
ARABIC = "ar"


def role(role_name, weight=False):
    """(المقاس، الوزن) للدور ده في اللغة الحالية."""
    import i18n
    latin_px, latin_weight, arabic_px, arabic_weight = ROLE_SCALE[role_name]
    if i18n.language() == ARABIC:
        size, size_weight = arabic_px, arabic_weight
    else:
        size, size_weight = latin_px, latin_weight
    return (size, size_weight) if weight else size


def role_css(role_name):
    """`font-size` و`font-weight` للدور، جاهزين للـQSS أو لستايل ودجت."""
    size, weight = role(role_name, weight=True)
    return "font-size: %dpx; font-weight: %d;" % (size, weight)


def font_folder():
    """مجلد الخطوط: جوّه الحزمة لو البرنامج متجمّع، وجنب الكود في التشغيل العادي."""
    base = getattr(sys, "_MEIPASS", "")
    if base:
        return os.path.join(base, "fonts")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")


def load_fonts():
    """بيسجّل خط الواجهة مرة واحدة. بيرجّع أسماء العائلات اللي اتسجلت."""
    if _LOADED_FONTS:
        return list(_LOADED_FONTS)
    folder = font_folder()
    for name in FONT_FILES:
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            continue
        try:
            index = QtGui.QFontDatabase.addApplicationFont(path)
            families = QtGui.QFontDatabase.applicationFontFamilies(index) if index >= 0 else []
            for family in families:
                if family not in _LOADED_FONTS:
                    _LOADED_FONTS.append(family)
        except Exception:
            continue
    return list(_LOADED_FONTS)

_QSS = Template("""
* { color: $text; }
QMainWindow, QWidget#Root, QStackedWidget, QWidget#Page { background: $bg; }
QWidget#Sidebar { background: $side; border: none; }
QScrollArea#ScrollArea { border: none; border-bottom: 1px solid $border; background: $bg; }
QLabel#Brand { font-size: 21px; font-weight: 700; color: $accent; }
QLabel#Version, QLabel#Muted { color: $muted; }
QLabel#H1 { font-size: 20px; font-weight: 700; }
QLabel#H2 { font-size: 13px; font-weight: 600; color: $muted; }
QLabel#Status { font-size: 14px; }
QLabel#Status[tone="ok"] { color: $accent; font-weight: 600; }
QLabel#Status[tone="warn"] { color: $danger; }
QLabel#FramePreview { background: $bg; border: 1px solid $border; border-radius: 10px;
                      color: $muted; }
QFrame#Card { background: $card; border: 1px solid $border; border-radius: 14px; }

/* سحب على النافذة كلها: إطار خفيف حول المحتوى، من غير ما يتحرك أي حاجة */
QFrame#WindowDropFrame { background: transparent; border: 3px solid $accent; }
QPushButton#Nav { background: transparent; border: none; border-radius: 10px;
                  padding: 10px 14px; text-align: start; font-size: 14px; }
QPushButton#Nav:hover { background: $soft; }
QPushButton#Nav:pressed { background: $selection; }
QPushButton#Nav:checked { background: $selection; color: $text; font-weight: 600; }
QPushButton#Primary { background: $accent; color: $accent_text; border: none;
                      border-radius: 10px; padding: 10px 22px; font-size: 14px; font-weight: 600; }
QPushButton#Primary:hover { background: $accent_hover; }
QPushButton#Primary:pressed { background: $accent_hover; padding-top: 11px; padding-bottom: 9px; }
QPushButton#Primary:disabled { background: $soft; color: $muted; }
QPushButton#Danger { background: transparent; color: $danger; border: 1px solid $danger;
                     border-radius: 10px; padding: 9px 20px; font-size: 14px; }
QPushButton#Danger:hover { background: $danger; color: $accent_text; }
QPushButton#Danger:pressed { background: $danger; color: $deep; }
QPushButton#Danger:disabled { color: $muted; border-color: $border; }
QPushButton#Ghost { background: transparent; border: 1px solid $border; border-radius: 10px;
                    padding: 8px 16px; }
QPushButton#Ghost:hover { background: $soft; }
QPushButton#Ghost:pressed { background: $selection; padding-top: 9px; padding-bottom: 7px; }
QPushButton#Ghost:disabled { color: $muted; }
QComboBox { background: $input_bg; border: 1px solid $border; border-radius: 8px;
            padding: 6px 10px; min-height: 22px; }
QComboBox:disabled { color: $muted; }
QComboBox::drop-down { border: none; width: 30px; }
QComboBox::down-arrow { image: url("$arrow"); width: 12px; height: 12px; }
QSlider::groove:horizontal { height: 6px; background: $soft; border-radius: 3px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 3px; }
QSlider::handle:horizontal { background: $accent; width: 18px; height: 18px; margin: -6px 0;
                             border-radius: 9px; border: 2px solid $card; }
QSlider::handle:horizontal:disabled { background: $muted; }
QComboBox QAbstractItemView { background: $card; border: 1px solid $border;
                              selection-background-color: $selection; selection-color: $text; }
QFrame#Picker { background: $card; border: 2px dashed $border; border-radius: 12px; }
QFrame#Picker[hover="true"] { border-color: $accent; background: $soft; }
QFrame#Picker[filled="true"] { border: 1px solid $border; }
QLineEdit, QSpinBox { background: $input_bg; border: 1px solid $border; border-radius: 8px;
                      padding: 6px 10px; min-height: 22px; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: $accent; }
QPushButton#Nav[busy="true"] { color: $accent; font-weight: 600; }
QLabel#Ok { color: $accent; font-size: 14px; }
QLabel#Warn { color: $danger; font-size: 14px; }
QCheckBox { spacing: 8px; }
QCheckBox:disabled { color: $muted; }
QListWidget { background: $input_bg; border: 1px solid $border; border-radius: 10px; padding: 4px; }
QListWidget::item { padding: 6px 8px; border-radius: 6px; }
QListWidget::item:selected { background: $selection; color: $text; }
QProgressBar { background: $soft; border: none; border-radius: 6px; height: 12px;
               text-align: center; font-size: 1px; color: transparent; }
QProgressBar::chunk { background: $accent; border-radius: 6px; }
QPlainTextEdit { background: $input_bg; border: 1px solid $border; border-radius: 10px;
                 padding: 8px; font-family: Consolas, "DejaVu Sans Mono", "Noto Sans Arabic", monospace; font-size: 13px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: $card; color: $text; border: 1px solid $border; }
""")


_DARK = [True]



_QSS_WORKSPACE = Template("""
QMainWindow, QWidget#Root { background: $deep; }
QWidget#Header { background: $deep; border-bottom: 1px solid $border_soft; }
QPushButton#HeaderChip { background: $panel; border: 1px solid $border_soft; border-radius: 8px;
                         padding: 4px 10px; font-size: 13px; color: $text; text-align: center; }
QPushButton#HeaderChip:hover { background: $row_hover; }
QPushButton#HeaderChip:pressed { background: $selection; }
QPushButton#HeaderChip[mode="true"] { color: $green; }
QPushButton#HeaderChip:disabled { color: $disabled_text; border-color: $border_soft; background: $panel; }
QPushButton#HeaderChip[mode="true"]:disabled { color: $disabled_text; }
QWidget#QueuePanel, QWidget#LinesPanel, QWidget#MediaPanel { background: $panel;
    border: 1px solid $border_soft; border-radius: 12px; }
QLabel#PanelTitle { font-size: 15px; font-weight: 700; }
QLabel#PanelCount { color: $chip_text; font-size: 13px; }
QLabel#PanelFooter { color: $chip_text; font-size: 13px; }
QFrame#Summary { background: $row; border: 1px solid $border_soft; border-radius: 8px; }
QLabel#SummaryLine { font-size: 13px; }
QLabel#SummaryMode { color: $green; font-size: 13px; }
QScrollArea#QueueScroll, QWidget#QueueHolder { background: transparent; border: none; }
QFrame#QueueRow { background: $row; border: 1px solid transparent; border-radius: 10px; }
QFrame#QueueRow:hover { background: $row_hover; }
QFrame#QueueRow[state="failed"] { background: $failed_bg; border-color: $failed_border; }
QFrame#QueueRow[selected="true"] { background: $queue_selected_bg; border-color: $blue; }
QFrame#QueueRow[state="failed"][selected="true"] { background: $failed_bg; }
QLabel#QueueName { font-size: 13px; font-weight: 600; }
QLabel#QueueMeta { color: $chip_text; font-size: 13px; }
QLabel#QueueReason { color: $reason; font-size: 13px; }
QPushButton#Mini { background: transparent; border: 1px solid $border_soft; border-radius: 7px;
                   padding: 3px 9px; font-size: 13px; color: $text; }
QPushButton#Mini:hover { background: $row_hover; }
QPushButton#Mini:pressed { background: $selection; padding-top: 4px; padding-bottom: 2px; }
QPushButton#Mini:disabled { color: $disabled_text; border-color: $border_soft; }
QToolButton#Mini { background: transparent; border: 1px solid $border_soft; border-radius: 7px;
                   padding: 3px 9px; font-size: 13px; color: $text; }
QToolButton#Mini:hover { background: $row_hover; }
QToolButton#Mini:pressed { background: $selection; padding-top: 4px; padding-bottom: 2px; }
QToolButton#Mini:disabled { color: $disabled_text; border-color: $border_soft; }
QPushButton#Mini[role="undo"]:disabled { color: $chip_text; border-color: transparent; background: transparent; }
QProgressBar#RowProgress { background: $progress_track; border: 1px solid #2f363d; border-radius: 3px;
                           height: 6px; font-size: 1px; color: transparent; }
QProgressBar#RowProgress::chunk { background: $blue; border-radius: 2px; }
QListView#LinesView { background: transparent; border: none; outline: 0; }
QPushButton#FilterChip { background: transparent; border: 1px solid $border_soft; border-radius: 8px;
                         padding: 4px 10px; font-size: 13px; color: $chip_text; }
QPushButton#FilterChip:hover { background: $row_hover; }
QPushButton#FilterChip:pressed { background: $selection; }
QPushButton#FilterChip:checked { background: $row_hover; color: $text; border-color: $field_border; }
QFrame#UndoStrip { background: $row; border: 1px solid $border_soft; border-radius: 8px; }
QLabel#UndoText { color: $chip_text; font-size: 13px; }
QLineEdit#InlineEdit { background: $field_bg; border: 1px solid $blue; border-radius: 6px;
                       padding: 2px 8px; font-size: 14px; }
QPushButton#PrimaryBlue { background: $blue; color: #ffffff; border: none; border-radius: 10px;
                          padding: 9px 20px; font-size: 14px; font-weight: 600; }
QPushButton#PrimaryBlue:hover { background: $blue_hover; }
QPushButton#PrimaryBlue:pressed { background: $blue_hover; padding-top: 10px; padding-bottom: 8px; }
QPushButton#PrimaryBlue:disabled { background: $row; color: $chip_text; }
QFrame#Player { background: $player_bg; border: 1px solid $border_soft; border-radius: 10px; }
QLabel#PlayerBadge { background: $badge_bg; color: $badge_fg; border-radius: 6px;
                     padding: 2px 8px; font-size: 13px; }
QLabel#PlayerTime { font-size: 13px; color: $text; }
QPushButton#PlayButton { background: $badge_bg; border: none; border-radius: 15px; color: $player_fg;
                         font-size: 14px; }
QPushButton#PlayButton:hover { background: $badge_hover; }
QPushButton#PlayButton:pressed { background: $badge_pressed; }
QCheckBox#ExportCheck { font-size: 13px; spacing: 6px; }
QCheckBox#ExportCheck::indicator { width: 14px; height: 14px; border-radius: 4px;
                                   border: 1px solid $field_border; background: $field_bg; }
QCheckBox#ExportCheck::indicator:checked { background: $blue; border-color: $blue; }
QLabel#ExportCount { color: $amber; font-size: 13px; }
QLabel#ExportPath { color: $chip_text; font-size: 13px; }
QFrame#StatusStrip { background: $strip_bg; border: 1px solid $strip_border; border-radius: 8px; }
QLabel#StatusText { color: $amber; font-size: 13px; }
QFrame#DetailCard { background: $row; border: 1px solid $border_soft; border-radius: 10px; }
QLabel#DetailTitle { font-size: 14px; font-weight: 600; }
QLabel#DetailMeta { color: $chip_text; font-size: 13px; }
QLineEdit#TimeField { background: $field_bg; border: 1px solid $border_soft; border-radius: 6px;
                      padding: 3px 8px; font-size: 13px; }
QWidget#StageList, QWidget#PipelineStrip { background: transparent; }
QLabel#StageTitle { color: $chip_text; font-size: 13px; font-weight: 600; }
QLabel#StageLine { font-size: 13px; }
QLabel#OutputName { color: $chip_text; font-size: 13px; }
QFrame#TimeBox { background: $field_bg; border: 1px solid $border_soft; border-radius: 7px; }
QLabel#TimeCaption { color: $chip_text; font-size: 13px; }
QLineEdit#TimeField { background: transparent; border: none; padding: 0px 2px; }
QFrame#Preflight { background: $panel; border: 1px solid $border; border-radius: 14px; }
QTableWidget#PreflightTable { background: transparent; border: none; gridline-color: transparent;
                              font-size: 13px; }
QTableWidget#PreflightTable::item { padding: 3px 8px; border-bottom: 1px solid $border_soft; }
QHeaderView::section { background: transparent; color: $chip_text; border: none;
                       font-size: 13px; padding: 3px 8px; }
QPushButton#ModeChip { background: transparent; border: 1px solid $border_soft; border-radius: 8px;
                       padding: 5px 12px; font-size: 13px; color: $chip_text; }
QPushButton#ModeChip:checked { background: $chip_on_bg; color: $chip_on_fg; border-color: $chip_on_border; }
QPushButton#ModeChip:pressed { background: $selection; }
QLabel#Hint { color: $chip_text; font-size: 13px; }
QComboBox#Small { font-size: 13px; padding: 1px 6px; min-height: 0px; border-radius: 6px; }
QComboBox#Small::drop-down { width: 18px; }
QComboBox#Small::down-arrow { width: 9px; height: 9px; }
QLineEdit#Field { font-size: 13px; padding: 2px 8px; min-height: 0px; }
QFrame#BurnCard { background: $row; border: 1px solid $border_soft; border-radius: 10px; }
QLabel#BurnLabel { color: $chip_text; font-size: 13px; }
QPushButton#Toggle { background: transparent; border: 1px solid $border_soft; border-radius: 7px;
                     padding: 3px 8px; font-size: 13px; color: $chip_text; }
QPushButton#Toggle:checked { background: $chip_on_bg; color: $chip_on_fg; border-color: $chip_on_border; }
QPushButton#Toggle:pressed { background: $selection; }
""")

def palette(dark):
    return DARK if dark else LIGHT


def current_dark():
    """آخر ثيم اتطبّق. الرسم اليدوي (المدف والموجة) بيقرا منه بدل ما يخمّن."""
    return bool(_DARK[0])


def _chevron(dark):
    """سهم القوائم: ملف SVG صغير بلون الثيم (QSS مش بيقبل SVG inline).

    بيرجع "" لو مجلد المؤقت مقفول أو مش موجود: من غير كده أي مشكلة في %TEMP%
    كانت بتوقع `apply` وتمنع التطبيق من الفتح. الستايل بيشيل الخاصية وقتها.
    """
    color = palette(dark)["muted"]
    try:
        folder = os.path.join(tempfile.gettempdir(), "subflow_qt_assets")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "chevron_%s.svg" % ("dark" if dark else "light"))
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" '
               'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>'
               % color)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(svg)
        return path.replace("\\", "/")
    except Exception:
        return ""


_SIZE_RE = None


def scale_css(text, font_scale=100):
    """بيضرب كل المقاسات المكتوبة بالبكسل في الستايل بنسبة المستخدم.

    من غير كده حجم الخط في الإعدادات بيأثر على الخط الأساسي بس، والعناوين
    والأزرار والقايمة الجانبية تفضل بنفس الحجم لأنها متعرّفة بـpx في الـQSS.
    """
    global _SIZE_RE
    import re
    if _SIZE_RE is None:
        # (?<![\w-]) عشان ما نصطادش border-width وmax-width وline-height
        _SIZE_RE = re.compile(r"(?<![\w-])(-?font-size|-?min-height|-?min-width|width|height|"
                              r"border-radius):\s*(-?[\d.]+)px")
    try:
        # 200% مسموح: ده تفضيل المستخدم لحجم الخط، مش تكبير الشاشة (اللي Qt بيتولاه).
        factor = max(0.8, min(2.0, float(font_scale) / 100.0))
    except (TypeError, ValueError):
        factor = 1.0

    def one(match):
        prop, number = match.group(1), float(match.group(2))
        if number == 0:
            return match.group(0)
        # int(x + 0.5) مش round(): بايثون بتقرّب 12.5 لـ12، والفرق بيكسر التناسب مع الخط
        return "%s: %dpx" % (prop, max(1, int(number * factor + 0.5)))

    # padding/margin ممكن يكونوا "10px 14px" — بنعالج كل رقم لوحده
    def shorthand(match):
        prop, values = match.group(1), match.group(2)
        parts = []
        for token in values.split():
            if token.endswith("px"):
                try:
                    parts.append("%dpx" % max(1, int(float(token[:-2]) * factor + 0.5)))
                    continue
                except ValueError:
                    pass
            parts.append(token)
        # الفاصلة المنقوطة جزء من الـmatch، فلازم ترجع في الناتج: من غيرها
        # الخاصية اللي بعدها بتتلزق فيها والـQSS كله ما يبقاش صالح، وQt بيرمي
        # «Could not parse application stylesheet» والتطبيق كله بيبقى من غير ستايل
        return "%s: %s;" % (prop, " ".join(parts))

    # (?<![\w-]) زي الـregex التاني: عشان ما نصطادش scroll-padding ولا -qt-padding
    text = re.sub(r"(?<![\w-])(padding|margin):\s*([^;]+);", shorthand, text)
    return _SIZE_RE.sub(one, text)


# العربي بياخد درجة أكبر من اللاتيني في نفس الدور: الخط العربي في نفس المقاس
# بيبان أصغر وأرفع. الدرجة دي هي فرق الدور في ROLE_SCALE (body 14/15،
# meta 13/14، panel_title 15/16)، وبتتطبّق على الـQSS مرة واحدة هنا بدل ما
# تتكتب ٤٩ مرة في القالب.
def _arabic_steps():
    """درجة العربي في المقاس والوزن، مشتقة من جدول الأدوار نفسه.

    الجدول بيقول لكل دور: (لاتيني مقاس، لاتيني وزن، عربي مقاس، عربي وزن).
    اللي بيتغيّر في العربي هو اللي بيتحط هنا - فالخطوة والجدول ما يقدروش
    يختلفوا، وأي دور جديد بيتحسب لوحده. كانت الخطوة مكتوبة بإيد للمقاس بس،
    والوزن العربي (500 للجسم) ما كانش بيوصل للشيت خالص: الاتنين كانوا
    {600, 700} في اللغتين، فالعربي كان بيتعرض بوزن اللاتيني.
    """
    sizes, weights = {}, {}
    for latin_px, latin_weight, arabic_px, arabic_weight in ROLE_SCALE.values():
        if arabic_px != latin_px:
            sizes[latin_px] = arabic_px
        if arabic_weight != latin_weight:
            weights[(latin_px, latin_weight)] = arabic_weight
    return sizes, weights


_ARABIC_STEP, _ARABIC_WEIGHT = _arabic_steps()

# كل قاعدة بتكتب مقاس خط، والدور اللي بتمثّله. المقاس في الـQSS ما بقاش رقم
# حر: الشيت بيقراه من ROLE_SCALE بالدور ده، فلو الجدول اتغيّر الشيت بيتغيّر
# معاه - وده اللي الحارس بيقيسه. الاختيار هنا **بالحكم على اللي القاعدة
# بتنسّقه**، مش بالرقم اللي كانت شايلاه: مقاس 13 فيه خمس أدوار (h2،
# file_name، meta، caption، mono) والفرق بينهم مش باين في الشيت النهاردة
# لأن الخمسة ليهم نفس القيمة - فأي غلط في السطر ده مش بيبان في الفرق،
# وبيبان أول ما دور منهم يتغيّر لوحده.
ROLE_OF = {
    "QCheckBox#ExportCheck": "meta",
    "QComboBox#Small": "meta",
    "QHeaderView::section": "meta",
    "QLabel#Brand": "brand",
    "QLabel#BurnLabel": "meta",
    "QLabel#DetailMeta": "meta",
    "QLabel#DetailTitle": "button",
    "QLabel#ExportCount": "meta",
    "QLabel#ExportPath": "meta",
    "QLabel#H1": "h1",
    "QLabel#H2": "h2",
    "QLabel#Hint": "meta",
    "QLabel#Ok": "body",
    "QLabel#OutputName": "meta",
    "QLabel#PanelCount": "meta",
    "QLabel#PanelFooter": "meta",
    "QLabel#PanelTitle": "panel_title",
    "QLabel#PlayerBadge": "meta",
    "QLabel#PlayerTime": "meta",
    "QLabel#QueueMeta": "meta",
    "QLabel#QueueName": "file_name",
    "QLabel#QueueReason": "meta",
    "QLabel#StageLine": "meta",
    "QLabel#StageTitle": "file_name",
    "QLabel#Status": "body",
    "QLabel#StatusText": "meta",
    "QLabel#SummaryLine": "meta",
    "QLabel#SummaryMode": "meta",
    "QLabel#TimeCaption": "meta",
    "QLabel#UndoText": "meta",
    "QLabel#Warn": "body",
    "QLineEdit#Field": "meta",
    "QLineEdit#InlineEdit": "body",
    "QLineEdit#TimeField": "meta",
    "QPlainTextEdit": "mono",
    "QPushButton#Danger": "button",
    "QPushButton#FilterChip": "meta",
    "QPushButton#HeaderChip": "meta",
    "QPushButton#Mini": "meta",
    "QPushButton#ModeChip": "meta",
    "QPushButton#Nav": "button",
    "QPushButton#PlayButton": "button",
    "QPushButton#Primary": "button",
    "QPushButton#PrimaryBlue": "button",
    "QPushButton#Toggle": "meta",
    "QTableWidget#PreflightTable": "meta",
    "QToolButton#Mini": "meta",
}

# المقاس اللي الواجهة اتبنت عليه آخر مرة: الأهداف المثبّتة على العناصر
# بتتحسب لكل مقاس لوحده، فمش بتتجمّد على أول واحد.
_LAST_SCALE = 100
# كل حاجة بتحسب مقاسها من المقاس الحالي بتتسجّل هنا. `apply()` بيناديها بعد
# ما يحط الشيت - والمقاس بيتغيّر من أكتر من مدخل (الإعدادات، الوضع الليلي،
# وأي مدخل جديد)، فالمكان الواحد اللي لازم يتنادى هو ده، مش كل مدخل لوحده.
_SCALE_WATCHERS = []


def on_scale_changed(callback):
    """يسجّل دالة بتتحسب تاني كل ما المقاس يتغيّر."""
    if callback not in _SCALE_WATCHERS:
        _SCALE_WATCHERS.append(callback)


def _notify_scale_changed():
    for callback in list(_SCALE_WATCHERS):
        try:
            callback()
        except RuntimeError:
            # الودجت اتمسح والسجل لسه شايله: نشيله بدل ما نقع كل مرة.
            if callback in _SCALE_WATCHERS:
                _SCALE_WATCHERS.remove(callback)


def one_height_in_both_languages(widgets):
    """عناصر الشريط بنفس الارتفاع في اللغتين: المقاس الأكبر (درجة العربي) للاتنين.

    كل عنصر في شريط الحرق وشريط المحرر كان بيطول ٢ بكسل بالعربي (13->14
    و14->15)، فتلات صفوف = ٦ بكسل: الشريط 136 بالعربي و130 بالإنجليزي لنفس
    المحتوى، وكل اللي تحته بيتزحزح لما الشخص بيغيّر اللغة.

    الحل مش إن العربي ينزل لمقاس اللاتيني - الدرجة العربية قرار تصميم واتقاس -
    الحل إن الإنجليزي ياخد نفس المقاس، فالارتفاع واحد ومش معتمد على اللغة.
    """
    import i18n
    arabic = i18n.language() == ARABIC
    for widget in widgets:
        # الهدف بيتحسب مرة لكل **مقاس**، مش مرة واحدة في العمر. المقاس في
        # اللغتين بييجي من مسارين: العربي من الشيت اللي apply بتستبدله،
        # والإنجليزي من ستايل على العنصر نفسه بيكتبه التعديل ده مرة واحدة.
        # فلما المقاس يتغيّر، العنصر بيفضل على مقاسه القديم (14 عند 140%
        # كمان) - البار 136 -> 138 بدل 130 -> 165. بنشيل الستايل ونعمل
        # unpolish/polish وupdateGeometry قبل ما نقرا الخط: الستايل ما
        # بيوصلش للعنصر غير بعد الـpolish.
        if widget.property("equalHeightScale") != _LAST_SCALE:
            widget.setStyleSheet("")
            style = widget.style()
            style.unpolish(widget)
            style.polish(widget)
            widget.updateGeometry()
            widget.setProperty("equalHeightScale", _LAST_SCALE)
            widget.setProperty("equalHeightPx", None)
            widget.setProperty("lineBoxPx", None)
        target = widget.property("equalHeightPx")
        applied = widget.property("lineBoxPx")
        box = applied
        if target is None or box is None:
            try:
                px = widget.font().pixelSize()
            except AttributeError:
                continue
            if px <= 0:
                continue
            # الخطوة بتتحسب على **المقاس الأساس** وبعدها تتطبّق عليها نسبة
            # المستخدم، مش على المقاس المطبّق. الفرق مش نظري: عند 140%
            # الإنجليزي 18 (من 13) والعربي 20 (من 14) لنفس الزرار، لأن
            # التقريب بيحصل مرتين - مرة في الشيت ومرة في الخطوة - فالناتج
            # 165 مقابل 177 في نفس المقاس. الحساب من الأساس بيدّي الاتنين
            # نفس الرقم على أي نسبة.
            base = int(round(px * 100.0 / max(1, _LAST_SCALE)))
            if target is None:
                target = base if arabic else stepped_px(base)
                target = int(round(target * _LAST_SCALE / 100.0))
                widget.setProperty("equalHeightPx", target)
            # صندوق السطر: من مقاس الخط ونسبة، مش من صعود الخط وهبوطه. صعود
            # Noto Sans Arabic وهبوطه بيدّوا ٣٠ بكسل عند ١٤ (اللاتيني ١٦)،
            # فالعنصر اللي نصه عربي بيطول معاهم لوحده: الكارت ١٣٠ بالعربي
            # و٩٣ بالإنجليزي لنفس المحتوى. الصندوق رقم واحد في اللغتين،
            # والارتفاع بيبقى واحد بالفعل مش بحساب كل خط لوحده.
            box = int(round(line_box(target) * _LAST_SCALE / 100.0))
            # المؤشّر (الـcheckbox) مش نص: صندوق أصغر منه بيقصّه، فبياخد
            # الأكبر. المقاس من الستايل نفسه، مش رقم مكتوب.
            indicator = widget.style().pixelMetric(
                QtWidgets.QStyle.PM_IndicatorHeight, None, widget)
            if isinstance(widget, QtWidgets.QCheckBox) and indicator > box:
                box = indicator
        try:
            current = widget.font().pixelSize()
        except AttributeError:
            continue
        if current != target or applied != box:
            widget.setStyleSheet(
                "font-size: %dpx; min-height: %dpx; max-height: %dpx;"
                % (target, box, box))
            widget.setProperty("lineBoxPx", box)


# نسبة صندوق السطر الواحد. العربي عند ١٤ بكسل: صندوق ١٨ بيقصّ عنوان الكارت
# من فوق (الحبر بيبدأ من أول صف)، و٢٢ بيدّي اللابل بكسل تحت، و٢٤ بيدّي
# الـcheckbox بكسل تحت. الرقم من القياس بالبكسل على نصوص الكارت، مش من صعود
# الخط: الصندوق الواحد اللي بيسيب بكسل في كل عنصر هو ٢٤ عند ١٤ بكسل.
LINE_BOX = 1.72


def line_box(px):
    """ارتفاع صندوق سطر واحد لمقاس خط معين - رقم واحد للغتين."""
    return max(1, int(round(px * LINE_BOX)))


# الهامش الرأسي جوه صف: ٤ فوق و٤ تحت النص.
ROW_PADDING = 4


def row_height(font):
    """ارتفاع الصف اللي بيشيل النص: أطول خط مشحون، مش اللاتيني.

    صف واحد بيشيل عربي وإنجليزي، فطوله من أطول الخطين: Noto Sans Arabic
    عند ١٤ نقطة ٤٠ بكسل واللاتيني ٢١، والصف ٤٤ - والإنجليزي بياخد ٤٤ لنفس
    السبب. نفس قاعدة شريط الحرق: ارتفاع واحد للغتين، اللي بيحدده الأطول.
    الرقم مشتق من الخط نفسه، فلو الخط اتغيّر الرقم بيتغيّر معاه.
    """
    tallest = 0
    for family in FONT_FAMILIES:
        probe = QtGui.QFont(font)
        probe.setFamily(family)
        probe.setFamilies([family])
        tallest = max(tallest, QtGui.QFontMetrics(probe).height())
    return tallest + ROW_PADDING


def stepped_px(px):
    """المقاس بعد درجة العربي، بغض النظر عن اللغة الحالية.

    بيستخدمه أي عنصر لازم يبقى بنفس الارتفاع في اللغتين: ياخد المقاس الأكبر
    (درجة العربي) في الاتنين، فمافيش عنصر بيتغيّر حجمه لما الشخص بيغيّر اللغة.
    """
    return _ARABIC_STEP.get(px, px)


def arabic_step(text):
    """مقاسات الـQSS بدرجة العربي. بيحصل قبل `scale_css` عشان نسبة المستخدم تتحسب فوقه."""
    import i18n
    if i18n.language() != ARABIC:
        return text

    # الوزن كمان بقى من الجدول في bind_role_sizes: الدور بيقول
    # وزنه العربي، ومفيش خريطة بالمقاس بتخترع وزن لحد. الحارس
    # القديم كان بيدي meta و mono وزن الجسم (500) وهما بيقولوا 400.
    return text



def bind_role_sizes(text):
    """مقاسات الـQSS بتتقرا من ROLE_SCALE بالدور، مش من الرقم المكتوب.

    كل قاعدة ليها دور في `ROLE_OF`، والمقاس بييجي من الجدول للغة الحالية.
    الرقم اللي في القالب بقى وصف للدور مش مصدره: لو الجدول اتغيّر الشيت
    بيتغيّر معاه. القواعد اللي مش في الجدول (مقاس 1 المخفي) بتسيب رقمها.
    """
    def fix(match):
        head, body = match.group(1), match.group(2)
        selector = " ".join(head.split())
        role_name = ROLE_OF.get(selector)
        if role_name is None or not re.search(r"font-size:\s*\d+px", body):
            return match.group(0)
        size, weight = role(role_name, weight=True)
        body = re.sub(r"font-size:\s*\d+px", "font-size: %dpx" % size, body)
        # الوزن كمان من الدور: العربي للجسم 500 واللاتيني 400. القاعدة اللي
        # ما كتبتش وزن بتاخده لو الدور بيفرق، وإلا تفضل زي ما هي.
        if "font-weight" in body:
            body = re.sub(r"font-weight:\s*\d+", "font-weight: %d" % weight, body)
        elif weight != 400:
            # نفس المسافة اللي القاعدة كانت بتخلص بيها، عشان الشيت يطلع
            # مطابق حرفيًا للي كان قبل التغيير.
            gap = " " if body != body.rstrip() else ""
            body = body.rstrip() + " font-weight: %d;" % weight + gap
        return head + "{" + body + "}"

    return re.sub(r"([^{}]+)\{([^{}]*)\}", fix, text)


def stylesheet(dark, font_scale=100):
    values = dict(palette(dark))
    values["arrow"] = _chevron(dark)
    text = bind_role_sizes(_QSS.substitute(values) + _QSS_WORKSPACE.substitute(values))
    if not values["arrow"]:
        # مفيش ملف سهم: نشيل الخاصية بدل ما نبعت url("") والستايل يبقى غلط
        text = text.replace('image: url("");', "")
    return scale_css(arabic_step(text), font_scale)


def font_point_size(font_scale=100):
    """حجم الخط الأساسي بعد نسبة المستخدم (90–140%)، وبحد أدنى 8 نقط."""
    try:
        scale = float(font_scale)
    except (TypeError, ValueError):
        scale = 100.0
    scale = max(80.0, min(200.0, scale))
    return max(8, int(10 * scale / 100.0 + 0.5))


def apply(app, dark, font_scale=100):
    global _LAST_SCALE
    _LAST_SCALE = int(font_scale)
    _DARK[0] = bool(dark)
    app.setStyle("Fusion")
    load_fonts()
    font = QtGui.QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSize(font_point_size(font_scale))
    app.setFont(font)
    p = palette(dark)
    pal = QtGui.QPalette()
    for role, key in ((QtGui.QPalette.Window, "bg"), (QtGui.QPalette.Base, "input_bg"),
                      (QtGui.QPalette.Button, "card"), (QtGui.QPalette.Text, "text"),
                      (QtGui.QPalette.WindowText, "text"), (QtGui.QPalette.ButtonText, "text"),
                      (QtGui.QPalette.Highlight, "accent"), (QtGui.QPalette.HighlightedText, "accent_text")):
        pal.setColor(role, QtGui.QColor(p[key]))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(dark, font_scale))
    _notify_scale_changed()
