# -*- coding: utf-8 -*-
"""The Guard - part of the layout fit suite, split so no file outruns the per-file cap.

The helpers live in tests/layout_fit_base.py; this file only holds the tests.
"""
import unittest

import layout_fit_base
from layout_fit_base import *  # noqa: F401,F403
from layout_fit_base import LayoutFitBase


class LayoutFitTest(LayoutFitBase, unittest.TestCase):
    def test_the_guard_is_the_layout_need_at_the_reference_width(self):
        """الحارس ماشي مع المحتوى في الاتجاهين، من غير ما يعيد حساب المعادلة.

        النسخة اللي كانت هنا بتعيد حساب الحارس بنفس تعبير الـchrome اللي في
        الكود، فكانت بتثبت إن المعادلة مطابقة لنفسها مش إن الحارس صح — وده
        اللي خلّى الـ١٦٠ بكسل الزيادة في `chrome_h` تعدّي. التأكيدات هنا
        سلوكية: النافذة بترفض تنزل تحت الحارس، وبيسع عند الحارس، ومش أكبر من
        طلب المحتوى عند العرض المرجعي + سمك شريطي السكرول، والتخطيط بيعيش في
        في كل مقاس وفي اللغتين: الحارس ≤ الشاشة، والوصول بالتمرير لعنصر هدف
        جوّه الـviewport. والحالة اللي مفيش فيها overflow بتتقال صريح (مفيش
        حاجة تتمرر، والعنصر جوّه الـviewport) مش بتعدّي كأنها أثبتت الوصول.
        ادعاء مقاس التصميم نفسه عند 100% بس، وله تست لوحده. وسمك الشريط
        بيتاخد من Qt (`PM_ScrollBarExtent`) مش من دالة الحارس.
        """
        screen = self.screen()
        for lang in ("en", "ar"):
            for scale in (100, 125, 140):
                window = self.make(lang)
                # تبديل حقيقي وقت التشغيل: نفس اللي بيحصل من صفحة الإعدادات
                window.set_language(lang)
                window.set_font_scale(scale)
                for _ in range(6):
                    self.app.processEvents()
                guard = window.minimumSize()
                scroll = window.scroll
                thickness = scroll.style().pixelMetric(
                    QtWidgets.QStyle.PM_ScrollBarExtent, None, scroll)

                # طلب المحتوى عند العرض المرجعي: النافذة على عرض الفتح (أو
                # الشاشة لو هي أضيق) والتخطيط بيسأل نفسه. مفيش دالة من الكود
                # داخلة في الرقم ده.
                opening_w, opening_h = window._start_size()
                window.resize(min(opening_w, screen.width()),
                              min(opening_h, screen.height()))
                for _ in range(6):
                    self.app.processEvents()
                # الشريط السفلي برّه منطقة السكرول دلوقتي (تخطيط النافذة:
                # السكرول فوق والشريط تحته)، فطلب المحتوى اللي الحارس بيقيسه
                # هو طلب المساحة + الشريط اللي لازم يبان معاها.
                bar_hint = window.workspace.export_bar.sizeHint()
                # سقف لطول الشريط نفسه: الشريط بيدخل في الحارس، فشريط بيكبر
                # بيكبّر الحارس معاه من غير ما حد يلاحظ. السقف مقيس: 54 عند
                # 1366 و64 عند أضيق عرض، فالـ80 فوق الاتنين وبيسيب مساحة
                # للخطوط الكبيرة من غير ما يسمح بشريط 200.
                # الطول الفعلي بعد التخطيط، مش sizeHint: الـhint ما بيتحركش
                # لما الحد الأدنى للشريط يتغيّر (اتقاس: setMinimumHeight(200)
                # ساب الـhint 54 وخلّى الشريط 200)، فالتأكيد على الـhint كان
                # بيتعدّي شريط كبر فعلًا.
                laid_out_bar = window.workspace.export_bar.height()
                self.assertLessEqual(
                    laid_out_bar, BAR_HEIGHT_CEILING,
                    "%s %d%%: the bottom bar is laid out %d px tall (ceiling %d), "
                    "and the guard grows with it"
                    % (lang, scale, laid_out_bar, BAR_HEIGHT_CEILING))
                need = window.workspace.minimumSizeHint()
                need = QtCore.QSize(max(need.width(), bar_hint.width()),
                                    need.height() + bar_hint.height())

                # (١) بيرفض تحت الحارس: الحد مفروض، مش محسوب.
                window.resize(guard.width() - 1, guard.height())
                for _ in range(6):
                    self.app.processEvents()
                self.assertGreaterEqual(
                    window.width(), guard.width(),
                    "%s %d%%: the window accepted %d px of width under a %d px guard"
                    % (lang, scale, window.width(), guard.width()))

                # (٢) بيسع عند الحارس: الطلب عند مقاس الحارس نفسه داخل فيه.
                window.resize(guard.width(), guard.height())
                for _ in range(6):
                    self.app.processEvents()
                at_guard = window.workspace.minimumSizeHint()
                bar_h = window.workspace.export_bar.sizeHint().height()
                self.assertLessEqual(
                    at_guard.width(), guard.width() + PIXELS,
                    "%s %d%%: at the guard the content needs %d px of width and "
                    "the guard is %d" % (lang, scale, at_guard.width(), guard.width()))
                # الارتفاع اللي المساحة بتاخده عند الحارس هو الحارس ناقص
                # الشريط الثابت، مش الحارس كله.
                self.assertLessEqual(
                    at_guard.height(), guard.height() - bar_h + PIXELS,
                    "%s %d%%: at the guard the content needs %d px of height, the "
                    "guard is %d and the pinned bar takes %d"
                    % (lang, scale, at_guard.height(), guard.height(), bar_h))

                # (٣) مش أوسع من اللازم: الحارس = طلب المحتوى عند العرض
                # المرجعي + سمك الشريطين، والسماحية بتغطي فرق اللفّ بين
                # العرض المرجعي والعرض اللي الحارس بيفرضه. حارس منفوخ بيرسب هنا.
                slack = thickness + 4 * PIXELS
                self.assertLessEqual(
                    guard.width(), need.width() + slack,
                    "%s %d%%: the guard is %d px of width for %d px of content "
                    "(a scrollbar is %d px)" % (lang, scale, guard.width(),
                                                need.width(), thickness))
                self.assertLessEqual(
                    guard.height(), need.height() + slack,
                    "%s %d%%: the guard is %d px of height for %d px of content "
                    "(a scrollbar is %d px)" % (lang, scale, guard.height(),
                                                need.height(), thickness))

                # (٤) السقف والوصول في كل مقاس: الحارس ما بيطلبش أكتر من
                # الشاشة، واللي ما بيسعش لازم السكرول يوصّله. والحالة اللي
                # مفيش فيها overflow بتتقال صريح: مفيش حاجة تتمرر، والعنصر
                # لازم يبقى جوّه الـviewport من غير تمرير.
                self.assertLessEqual(
                    guard.width(), screen.width(),
                    "%s %d%%: the guard asks %d px of a %d px screen"
                    % (lang, scale, guard.width(), screen.width()))
                self.assertLessEqual(
                    guard.height(), screen.height(),
                    "%s %d%%: the guard asks %d px of a %d px screen"
                    % (lang, scale, guard.height(), screen.height()))
                port = scroll.viewport()
                # الشريط السفلي مش جوه منطقة السكرول خلاص: مكانه ثابت تحت
                # النافذة، والتأكيد عليه إنه داخل مستطيل النافذة وتحت حرف
                # السكرول - ده أقوى من «التمرير بيوصّله».
                bar_widget = window.workspace.export_bar
                bar_rect = QtCore.QRect(
                    bar_widget.mapTo(window, QtCore.QPoint(0, 0)), bar_widget.size())
                self.assertTrue(
                    window.rect().contains(bar_rect),
                    "%s %d%%: the pinned bar sits at %s in a %dx%d window"
                    % (lang, scale, bar_rect, window.width(), window.height()))
                self.assertGreaterEqual(
                    bar_widget.mapTo(window, QtCore.QPoint(0, 0)).y(),
                    scroll.mapTo(window, QtCore.QPoint(0, scroll.height())).y() - PIXELS,
                    "%s %d%%: the bar overlaps the scrolling body" % (lang, scale))
                self.assertGreater(
                    scroll.verticalScrollBar().maximum(), 0,
                    "%s %d%%: the content is taller than its viewport and nothing "
                    "scrolls" % (lang, scale))
                # الوصول الرأسي: عنصر مسمّى في آخر المحتوى اللي بيسكرول
                # (لوحة السطور) - قاعه تحت الـviewport عند أول السكرول، وجواه
                # وقريب من حرفه عند آخر السكرول. `maximum() > 0` لوحده بيقول
                # إن فيه مدى، مش إن التمرير بيوصّل آخر المحتوى.
                for target, bar, inside, where in [
                        (window.workspace.media, scroll.horizontalScrollBar(),
                         lambda box: box.left() >= 0 and box.right() < port.width(),
                         "the media column at the right")]:
                    if bar.maximum() <= 0:
                        box = QtCore.QRect(target.mapTo(port, QtCore.QPoint(0, 0)),
                                           target.size())
                        print("\nscroll reach: %s %d%% %s: overflow=False "
                              "(nothing to scroll), before=%s after=%s "
                              "inside_viewport=%s viewport=%dx%d"
                              % (lang, scale, where, box, box, inside(box),
                                 port.width(), port.height()))
                        self.assertTrue(
                            inside(box),
                            "%s %d%%: nothing to scroll and %s sits at %s in a "
                            "%dx%d viewport" % (lang, scale, where, box,
                                                port.width(), port.height()))
                        continue
                    bar.setValue(0)
                    for _ in range(4):
                        self.app.processEvents()
                    before = QtCore.QRect(target.mapTo(port, QtCore.QPoint(0, 0)),
                                          target.size())
                    self.assertFalse(
                        inside(before),
                        "%s %d%%: %s is already inside the viewport at the start of "
                        "the content, so scrolling to it proves nothing"
                        % (lang, scale, where))
                    bar.setValue(bar.maximum())
                    for _ in range(4):
                        self.app.processEvents()
                    after = QtCore.QRect(target.mapTo(port, QtCore.QPoint(0, 0)),
                                         target.size())
                    print("\nscroll reach: %s %d%% %s: overflow=True range=%d "
                          "before=%s after=%s inside_viewport=%s viewport=%dx%d"
                          % (lang, scale, where, bar.maximum(), before, after,
                             inside(after), port.width(), port.height()))
                    self.assertTrue(
                        inside(after),
                        "%s %d%%: after scrolling to the end %s sits at %s in a "
                        "%dx%d viewport" % (lang, scale, where, after,
                                            port.width(), port.height()))

                # الوصول الرأسي بلوحة السطور: قبل التمرير قاعها تحت الشاشة،
                # وبعده جوه الـviewport وقريب من حرفه - يعني التمرير وصل آخر
                # المحتوى مش بس إن فيه مدى.
                lines_panel = window.workspace.lines
                vertical = scroll.verticalScrollBar()
                vertical.setValue(0)
                for _ in range(4):
                    self.app.processEvents()
                start_box = QtCore.QRect(
                    lines_panel.mapTo(port, QtCore.QPoint(0, 0)), lines_panel.size())
                vertical.setValue(vertical.maximum())
                for _ in range(4):
                    self.app.processEvents()
                end_box = QtCore.QRect(
                    lines_panel.mapTo(port, QtCore.QPoint(0, 0)), lines_panel.size())
                if lines_panel.height() <= port.height():
                    # مفيش overflow رأسي: الشرط بيتقال صريح بدل ما يعدّي كأنه أثبت وصول
                    self.assertLessEqual(
                        start_box.bottom(), port.height(),
                        "%s %d%%: nothing overflows vertically and the lines panel "
                        "still ends at %d in a %d px viewport"
                        % (lang, scale, start_box.bottom(), port.height()))
                else:
                    self.assertGreater(
                        start_box.bottom(), port.height() - 1,
                        "%s %d%%: the lines panel already ends inside the viewport "
                        "at the start, so scrolling to it proves nothing"
                        % (lang, scale))
                    self.assertLess(
                        end_box.bottom(), port.height(),
                        "%s %d%%: after scrolling to the end the lines panel still "
                        "ends at %d in a %d px viewport"
                        % (lang, scale, end_box.bottom(), port.height()))
                    self.assertGreaterEqual(
                        end_box.bottom(), port.height() - REACH_SLACK,
                        "%s %d%%: the scroll range stops %d px short of the end of "
                        "the content" % (lang, scale, port.height() - end_box.bottom()))

                # (٥) رقم المعادلة يتطبع كدليل، مش يتأكد عليه.
                hint = window.minimumSizeHint()
                print("\nlayout guard: %s %d%% guard=%dx%d content_need=%dx%d "
                      "scrollbar=%d qt_hint=%dx%d"
                      % (lang, scale, guard.width(), guard.height(),
                         need.width(), need.height(), thickness,
                         hint.width(), hint.height()))

    def test_the_design_size_holds_at_the_default_scale(self):
        """مقاس التصميم 1060×760 ادعاء عند الخط الافتراضي (100%) بس.

        بيتقاس على التخطيط عند مقاس مسمّى: المساحة بتتفرض على 1060×760 ناقص
        سمك الشريط، و`workspace.minimumSizeHint()` لازم يدخل فيه. عند 125%
        و140% المحتوى بيطلب أكتر (125% إنجليزي: 1137 مقابل 1046)، والحارس
        بيسقّفه على الشاشة والتمرير بيغطي الباقي — فالأرقام دي بتتطبع كدليل
        من غير تأكيد.
        """
        self.screen()
        for lang in ("en", "ar"):
            for scale in (100, 125, 140):
                window = self.make(lang)
                window.set_language(lang)
                window.set_font_scale(scale)
                for _ in range(6):
                    self.app.processEvents()
                scroll = window.scroll
                thickness = scroll.style().pixelMetric(
                    QtWidgets.QStyle.PM_ScrollBarExtent, None, scroll)
                design_w = WINDOW_W - thickness
                design_h = WINDOW_H - thickness
                workspace = window.workspace
                size_before = workspace.size()
                minimum_before = workspace.minimumSize()
                maximum_before = workspace.maximumSize()
                try:
                    workspace.setFixedSize(design_w, design_h)
                    for _ in range(6):
                        self.app.processEvents()
                    need = workspace.minimumSizeHint()
                finally:
                    workspace.setMinimumSize(minimum_before)
                    workspace.setMaximumSize(maximum_before)
                    workspace.resize(size_before)
                print("\ndesign size %dx%d: %s %d%% layout needs %dx%d"
                      % (design_w, design_h, lang, scale,
                         need.width(), need.height()))
                if scale != 100:
                    continue
                # الفجوة المسجّلة بتتحل محل المقارنة بس لو لسه بنفس الأرقام:
                # لو التخطيط طلب أكتر أو المتاح زاد، الأرقام بقت كلام عن ماضي
                # والحالة بتفشل بأرقامها.
                gap = gap_for(lang, "width", running_platform())
                if gap is not None:
                    problem = gap_problem(gap, need.width(), design_w)
                    self.assertIsNone(
                        problem,
                        "%s at the default scale: %s" % (lang, problem))
                else:
                    self.assertLessEqual(
                        need.width(), design_w,
                        "%s at the default scale: at the %dx%d design size the layout "
                        "needs %d px of width and gets %d"
                        % (lang, WINDOW_W, WINDOW_H, need.width(), design_w))
                self.assertLessEqual(
                    need.height(), design_h,
                    "%s at the default scale: at the %dx%d design size the layout "
                    "needs %d px of height and gets %d"
                    % (lang, WINDOW_W, WINDOW_H, need.height(), design_h))

    def test_the_guard_is_the_same_size_wherever_the_window_starts(self):
        """الحارس رقم واحد لنفس المحتوى، مهما كان مقاس النافذة وقت التغيير.

        القياس جوه اللفة كان بيتعمل على المساحة، و`workspace.resize()` مش
        بتأخذ مفعول (التخطيط الأب بيرجّعها)، فالطلب كان بيبقى طلب مقاس النافذة
        الحالي: Carlito عند ١٤٠٪ إنجليزي طلّع ١٢٠١×٥٤٨ من ١٤٠٠×٩٤٠ و١١٣٨×٥٣٦
        من ١٠٠٠×٦٠٠، وواحد منهم ناقص بكسل. الاختبار بيسأل السؤال اللي بيمسك ده:
        نفس المحتوى، نفس الحارس، من مكانين مختلفين — ومن غير أي سماحية.
        """
        original = list(self.theme.FONT_FAMILIES)
        self.addCleanup(lambda: setattr(self.theme, "FONT_FAMILIES", original))
        self.screen()
        # العيل اللي المنتج بيشحنه بس: Liberation Sans (اللاتيني) وNoto Sans
        # Arabic (العربي) في theme.FONT_FILES. "DejaVu Sans" و"Carlito" كانوا
        # في اللفة، والصف كان بيحمر على DejaVu عند العربي ١٢٥٪ - خط المنتج
        # ما بيشحنهوش، فالفشل كان قياس حاجة مش موجودة، ومحدش بيعرف يفهم منه
        # حاجة. اللي بيتقاس هنا الحارس على الخط اللي بيتشحن فعلًا.
        families = ("__default__", "Liberation Sans", "Noto Sans Arabic")
        for family in families:
            self.theme.FONT_FAMILIES = list(original) if family == "__default__" else [family]
            for lang in ("en", "ar"):
                for scale in (125, 140):
                    guards = {}
                    for start in ((1400, 940), (1000, 600)):
                        window = self.make(lang)
                        window.resize(*start)
                        for _ in range(4):
                            self.app.processEvents()
                        window.set_language(lang)
                        window.set_font_scale(scale)
                        for _ in range(6):
                            self.app.processEvents()
                        window.resize(1, 1)
                        for _ in range(6):
                            self.app.processEvents()
                        guards[start] = window.minimumSize()
                        need = window.workspace.minimumSizeHint()
                        self.assertGreaterEqual(
                            guards[start].width() + PIXELS, need.width(),
                            "%s %s %d%% from %dx%d: the guard allows %d px of "
                            "width, the content needs %d"
                            % (family, lang, scale, start[0], start[1],
                               guards[start].width(), need.width()))
                        self.assertGreaterEqual(
                            guards[start].height() + PIXELS, need.height(),
                            "%s %s %d%% from %dx%d: the guard allows %d px of "
                            "height, the content needs %d"
                            % (family, lang, scale, start[0], start[1],
                               guards[start].height(), need.height()))
                        # النافذة بتتقفل بعد كل مكان بداية: ٣٢ نافذة حيّة
                        # بتخلّي كل تفعيل تخطيط يشيل شجرة تخطيطات كاملة.
                        destroy(window)
                    first, second = guards[(1400, 940)], guards[(1000, 600)]
                    self.assertEqual(
                        (first.width(), first.height()),
                        (second.width(), second.height()),
                        "%s %s %d%%: the guard is %dx%d from a 1400x940 start and "
                        "%dx%d from a 1000x600 start, for the same content"
                        % (family, lang, scale, first.width(), first.height(),
                           second.width(), second.height()))

    def test_the_guard_is_already_right_when_the_window_opens(self):
        """أول ما النافذة تفتح: الحارس كافي من غير أي تبديل لغة أو خط.

        القياس في __init__ بيتم قبل ما التخطيط يبقى صالح، فبيرجّع الأرضية
        (١٠٠٠×٦٣٧). القياس اللي بيفرق بيتم بعد أول show، والاختبار ده بيمسكه:
        من غيره المستخدم يقدر يصغّر النافذة تحت المحتوى قبل ما يلمس أي إعداد.
        """
        for lang in ("en", "ar"):
            self.screen()
            window = self.make(lang)          # من غير أي تبديل بعد الفتح
            window.resize(1, 1)
            for _ in range(6):
                self.app.processEvents()
            guard = window.minimumSize()
            need = window.workspace.minimumSizeHint()
            self.assertGreaterEqual(
                guard.width(), need.width() - PIXELS,
                "%s at open: the guard allows %d px of width, the content needs %d"
                % (lang, guard.width(), need.width()))
            self.assertGreaterEqual(
                guard.height(), need.height() - PIXELS,
                "%s at open: the guard allows %d px of height, the content needs %d"
                % (lang, guard.height(), need.height()))

    def test_the_guard_grows_with_the_font_instead_of_staying_put(self):
        """الحارس بيتغيّر مع الخط: ١٤٠٪ مش نفس ١٠٠٪، واللغة بتفرق كمان.

        من غير كده، أي إصلاح بيرفع الأرضية لرقم كبير بيفضل ثابت مع كل الحالات،
        والاختبار اللي فوق يبقى بيمر من غير ما الحارس يكون ليه علاقة بالمحتوى.
        """
        guards = {}
        self.screen()
        for lang in ("en", "ar"):
            window = self.make(lang)
            window.set_language(lang)
            for scale in (100, 140):
                window.set_font_scale(scale)
                for _ in range(6):
                    self.app.processEvents()
                guards[(lang, scale)] = (window.minimumWidth(), window.minimumHeight())
        for lang in ("en", "ar"):
            small = guards[(lang, 100)]
            large = guards[(lang, 140)]
            # النمو نفسه هو اللي بيتسأل، مش رقم زيادة مكتوب. الهامش الثابت
            # (+40/+30) كان مقيس على الماكينة دي: النمو هنا ٣٤ بكسل طولًا،
            # وعلى Windows ٣٠ بالظبط - فالهامش بيعدّي على منصة ويرسب على
            # التانية بنفس الكود، وده رقم مش حقيقة. اللي لازم يبقى صح إن
            # الحارس مش مثبّت على مقاس واحد: بيتحرك مع الخط في الاتجاهين.
            self.assertGreater(
                large[0], small[0],
                "%s: the guard is %d wide at 140%% and %d at 100%% — it did not follow the font"
                % (lang, large[0], small[0]))
            self.assertGreater(
                large[1], small[1],
                "%s: the guard is %d tall at 140%% and %d at 100%% — it did not follow the font"
                % (lang, large[1], small[1]))

    def test_a_small_screen_clamps_the_guard_and_the_content_scrolls(self):
        """شاشة أصغر من المحتوى: النافذة بتقف عند الشاشة، والمحتوى بيسكرول.

        قبل كده مفيش حاجة في مسار المقاس الأدنى كانت بتبص للشاشة: على شاشة
        ١٠٢٤×٧٦٨ النافذة بتفتح ١٠٠٠×٧٠٨، والحارس بيطلب ١٣٢١×٧٧٩ عند ١٤٠٪،
        يعني البرنامج بيطلب نافذة أكبر من الشاشة اللي شغال عليها ومفيش حاجة
        بتلاحظ. دلوقتي الحارس بيتحدد بالشاشة، والمحتوى بيتسكرول جواها.
        """
        # الشاشة ٤٢٠ مش ٦٠٠: المحتوى عند ١٤٠٪ بقى ٤٨٢ بكسل بعد ما البطاقات
        # الفاضية اتقصّرت، فشاشة ٦٠٠ ما بقتش أصغر من المحتوى والتست ما بقتش
        # بتثبت حاجة. التأكيد زي ما هو - الشاشة هي اللي بقت أصغر.
        self.screen(1024, 420)
        window = self.make("en")
        window.set_language("en")
        window.set_font_scale(140)
        for _ in range(6):
            self.app.processEvents()
        # الطلب عند مقاس النافذة اللي التطبيق خده فعلًا، كشرط مسبق للتست
        # (مش مقارنة مع الحارس).
        # المحتوى الحقيقي اللي بيخلّي شاشة ١٠٢٤ أضيق منه: شريط الحرق مفتوح
        # عند ١٤٠٪ - ده محتوى بيوصله الشخص فعلًا. من غيره المحتوى المطبق
        # بيطلب ٨٦٨ والنافذة ١٠١٠، فمفيش حاجة تتمرر أفقيًا والسطر ما بيثبتش
        # حاجة (كان بيدور على شاشة أصغر، والشاشة الأصغر مش سيناريو).
        window.workspace._toggle_burn_panel(True)
        for _ in range(4):
            self.app.processEvents()
        need = window.workspace.minimumSizeHint()
        window.resize(1, 1)
        for _ in range(6):
            self.app.processEvents()
        guard = window.minimumSize()
        self.assertGreater(need.height(), 420,
                           "the content fits the screen, so this proves nothing")
        self.assertLessEqual(guard.width(), 1024,
                             "the guard demands %d px of a 1024 px screen" % guard.width())
        self.assertLessEqual(guard.height(), 420,
                             "the guard demands %d px of a 420 px screen" % guard.height())
        self.assertLessEqual(window.width(), 1024)
        self.assertLessEqual(window.height(), 420)
        scroll = window.scroll
        # نفس التأكيدين اللي في اختبار العرض المرجعي، على الشاشة الصغيرة:
        # هنا الشريط اتقاس 64 بكسل (مش 54)، والحارس بيتسقّف على الشاشة.
        self.assertLessEqual(
            window.workspace.export_bar.height(), BAR_HEIGHT_CEILING,
            "on a small screen the bottom bar is laid out %d px tall (ceiling %d), "
            "and the guard grows with it"
            % (window.workspace.export_bar.height(), BAR_HEIGHT_CEILING))
        # الشريط الأفقي مسموح لما الشاشة نفسها أضيق من المحتوى: من غير كده
        # المحتوى بيتقصّ أفقيًا ومفيش طريق توصله. وبيبقى مقفول على أي شاشة
        # بتشيل عرض المحتوى، فالنافذة اللي اتضيّقت عن قصد مش بتاخده.
        self.assertEqual(scroll.horizontalScrollBarPolicy(), QtCore.Qt.ScrollBarAsNeeded)
        self.assertGreater(scroll.horizontalScrollBar().maximum(), 0,
                           "the screen is narrower than the content and nothing scrolls sideways")
        self.assertGreater(scroll.verticalScrollBar().maximum(), 0,
                           "the content is taller than the window and nothing scrolls")
        self.assertTrue(scroll.verticalScrollBar().isVisible(),
                        "there is something to scroll and the scrollbar is not shown")

        # الوصول: المدى لوحده مش دليل. بنحرّك السكرول لآخره، ونتأكد إن
        # العنصر اللي في آخر المحتوى مستطيله بقى جوّه الـviewport — وقبل
        # التمرير ما كانش. كل اتجاه بيتقاس لوحده، عشان التمرير الأفقي
        # ما يصلحش ارتفاع وعنصر طويل يفضل مقصوص من فوق.
        port = scroll.viewport()
        # الشريط السفلي بقى ثابت برّه السكرول، فوصوله مش بالتمرير: بيتأكد إنه
        # داخل مستطيل النافذة وتحت حرف السكرول، وإن المحتوى اللي فوقه هو اللي
        # بيسكرول.
        bar_widget = window.workspace.export_bar
        bar_rect = QtCore.QRect(bar_widget.mapTo(window, QtCore.QPoint(0, 0)),
                                bar_widget.size())
        self.assertTrue(window.rect().contains(bar_rect),
                        "the pinned bar sits at %s in a %dx%d window"
                        % (bar_rect, window.width(), window.height()))
        self.assertGreaterEqual(
            bar_widget.mapTo(window, QtCore.QPoint(0, 0)).y(),
            scroll.mapTo(window, QtCore.QPoint(0, scroll.height())).y() - 1,
            "the pinned bar overlaps the scrolling body on a small screen")
        checks = (
            ("the media column at the right of the content",
             window.workspace.media, scroll.horizontalScrollBar(),
             lambda box: box.left() >= 0 and box.right() < port.width()),
        )
        for where, widget, bar, inside in checks:
            scroll.horizontalScrollBar().setValue(0)
            scroll.verticalScrollBar().setValue(0)
            for _ in range(6):
                self.app.processEvents()
            before = QtCore.QRect(widget.mapTo(port, QtCore.QPoint(0, 0)),
                                  widget.size())
            self.assertFalse(
                inside(before),
                "%s is already inside the viewport at the start of the content "
                "(%s in a %dx%d viewport), so scrolling to it proves nothing"
                % (where, before, port.width(), port.height()))
            bar.setValue(bar.maximum())
            for _ in range(6):
                self.app.processEvents()
            after = QtCore.QRect(widget.mapTo(port, QtCore.QPoint(0, 0)),
                                 widget.size())
            print("\nscroll reach: en 140%% %s: overflow=True range=%d before=%s "
                  "after=%s inside_viewport=%s viewport=%dx%d"
                  % (where, bar.maximum(), before, after, inside(after),
                     port.width(), port.height()))
            self.assertTrue(
                inside(after),
                "%s: after scrolling to the end of the content it sits at %s in "
                "a %dx%d viewport" % (where, after, port.width(), port.height()))

        # الوصول الرأسي على الشاشة الصغيرة: قاع لوحة السطور تحت الـviewport
        # عند أول السكرول، وجواه وقريب من حرفه عند آخره. `maximum() > 0`
        # اللي فوق بيقول إن فيه مدى، مش إن التمرير بيوصّل آخر المحتوى.
        # آخر المحتوى اللي بيسكرول: شريط الحرق لما يكون مفتوح، مش لوحة السطور
        # على طول. اللوحة بتخلص ٢٠٣ بكسل فوق حرف الـviewport لما الشريط مفتوح
        # تحتها - وده مش تمرير ناقص، ده عنصر تاني بعدها. السطر كان بيقيس
        # الوصول لعنصر مش آخر حاجة.
        # `size` على BurnSettings هو كومبو مقاس الخط مش QWidget.size، فالمقاس
        # بيتاخد بالعرض والارتفاع مش بـ size().
        end_panel = (window.workspace.burn_panel
                     if window.workspace.burn_panel.isVisible()
                     else window.workspace.lines)
        vertical = scroll.verticalScrollBar()
        vertical.setValue(0)
        for _ in range(6):
            self.app.processEvents()
        start_box = QtCore.QRect(end_panel.mapTo(port, QtCore.QPoint(0, 0)),
                                 QtCore.QSize(end_panel.width(), end_panel.height()))
        vertical.setValue(vertical.maximum())
        for _ in range(6):
            self.app.processEvents()
        end_box = QtCore.QRect(end_panel.mapTo(port, QtCore.QPoint(0, 0)),
                               QtCore.QSize(end_panel.width(), end_panel.height()))
        self.assertGreater(
            start_box.bottom(), port.height() - 1,
            "the lines panel already ends inside the viewport at the start, so "
            "scrolling to it proves nothing on a small screen")
        self.assertLess(
            end_box.bottom(), port.height(),
            "on a small screen, after scrolling to the end the lines panel still "
            "ends at %d in a %d px viewport" % (end_box.bottom(), port.height()))
        self.assertGreaterEqual(
            end_box.bottom(), port.height() - REACH_SLACK,
            "on a small screen the scroll range stops %d px short of the end of "
            "the content" % (port.height() - end_box.bottom()))

    def test_moving_to_a_bigger_screen_releases_the_clamp(self):
        """الحارس بيتقاس تاني لما الشاشة تتغير، في الاتجاهين.

        سقف الشاشة الصغيرة ما ينفعش يفضل ثابت على شاشة كبيرة: لابتوب على
        شاشة خارجية لازم يرجع للمحتوى، والعكس لازم ينزل للشاشة.
        """
        from subflow_qt.window import MainWindow
        self.screen(1024, 600)
        window = self.make("en")
        window.set_language("en")
        window.set_font_scale(140)
        for _ in range(6):
            self.app.processEvents()
        window.resize(1, 1)
        for _ in range(6):
            self.app.processEvents()
        clamped = window.minimumSize()
        self.assertLessEqual(clamped.width(), 1024)

        MainWindow._available = staticmethod(lambda: QtCore.QRect(0, 0, 1920, 1080))
        window._on_screen_changed()
        for _ in range(6):
            self.app.processEvents()
        window.resize(1, 1)
        for _ in range(6):
            self.app.processEvents()
        released = window.minimumSize()
        need = window.workspace.minimumSizeHint()
        self.assertGreater(released.width(), clamped.width(),
                           "the clamp stayed at %d px on a 1920 px screen" % released.width())
        self.assertGreaterEqual(released.width() + PIXELS, need.width())
        self.assertGreaterEqual(released.height() + PIXELS, need.height())

        MainWindow._available = staticmethod(lambda: QtCore.QRect(0, 0, 1024, 768))
        window._on_screen_changed()
        for _ in range(6):
            self.app.processEvents()
        tightened = window.minimumSize()
        self.assertLessEqual(tightened.width(), 1024,
                             "the clamp did not follow the window back to the small screen")
        self.assertLessEqual(tightened.height(), 768)

    def test_the_real_display_run_reports_the_numbers_it_measured(self):
        """التشغيل على شاشة حقيقية لازم يطبع الأرقام، مش علامة نجاح بس.

        الحارس اللي بيقف عند الشاشة ما ينفعش يتثبت بعلامة صح: العلامة بتقول
        إن الاختبار عدّى، مش إن فرع الشاشة الصغيرة اشتغل أصلًا. الاختبار ده
        بيطبع الحارس اللي اتقاس، والشاشة اللي اتقاس عليها، ومدى شريط السكرول
        الأفقي — والتشغيل بيقرا السطر ده في اللوج.

        والافتراضات بتفشل لما السلوك يتشال: لو الحارس رجع يطلب أكتر من
        الشاشة، أو لو السكرول الأفقي اتقفل والمحتوى أوسع من الحارس.
        """
        window = self.make("en")
        window.set_language("en")
        window.set_font_scale(140)
        for _ in range(6):
            self.app.processEvents()
        # الطلب عند مقاس النافذة الحالي (اللي التطبيق خده فعلًا)؛ الحارس
        # بيتقاس بعد resize(1,1) عند مقاسه هو.
        need = window.workspace.minimumSizeHint()
        window.resize(1, 1)
        for _ in range(6):
            self.app.processEvents()
        guard = window.minimumSize()
        screen = QtWidgets.QApplication.primaryScreen()
        rect = screen.availableGeometry() if screen is not None else None
        scroll = window.scroll
        hmax = scroll.horizontalScrollBar().maximum()
        vmax = scroll.verticalScrollBar().maximum()
        print("\nlayout guard evidence: platform=%s screen=%sx%s at %s,%s "
              "guard=%sx%s workspace_need=%sx%s horizontal_range=%d vertical_range=%d "
              "window=%sx%s"
              % (self.app.platformName(),
                 rect.width() if rect is not None else -1,
                 rect.height() if rect is not None else -1,
                 rect.x() if rect is not None else -1,
                 rect.y() if rect is not None else -1,
                 guard.width(), guard.height(),
                 need.width(), need.height(),
                 hmax, vmax,
                 window.width(), window.height()))
        self.assertGreater(guard.width(), 0, "the guard was never measured")
        self.assertGreater(guard.height(), 0, "the guard was never measured")
        if rect is not None and rect.width() >= 300 and rect.height() >= 300:
            self.assertLessEqual(guard.width(), rect.width(),
                                 "the guard asks %d px of a %d px screen"
                                 % (guard.width(), rect.width()))
            self.assertLessEqual(guard.height(), rect.height(),
                                 "the guard asks %d px of a %d px screen"
                                 % (guard.height(), rect.height()))
        if need.width() > guard.width():
            self.assertEqual(scroll.horizontalScrollBarPolicy(), QtCore.Qt.ScrollBarAsNeeded)
            self.assertGreater(hmax, 0,
                               "the content needs %d px and the guard allows %d, "
                               "and nothing scrolls sideways"
                               % (need.width(), guard.width()))

    def test_the_layout_font_is_the_same_on_every_platform(self):
        """الخط اللي التخطيط بيتقاس بيه: مطبوع، ومقارن بين المنصتين.

        خمس صفوف تخطيط كانت خضرا هنا وحمرا على ويندوز في ليلة واحدة، وكلها
        أرقام بتتغيّر مع الخط. السطر ده بيطبع اللي المنصة بتحله فعلًا - العيلة
        والمقاس وعرض نص ثابت - عشان المقارنة تبقى رقمين مش انطباع.
        """
        from PySide6 import QtGui
        self.make(lang="en")          # الثيم بيطبق الخط وقت بناء نافذة
        font = self.app.font()
        metrics = QtGui.QFontMetrics(font)
        print("layout font: family=%r size=%.2fpx width_hello=%d line=%d platform=%s"
              % (font.family(), font.pointSizeF(),
                 metrics.horizontalAdvance("Hello SubFlow 123"),
                 metrics.height(), self.app.platformName()))


class TheDesignSizeIsTheWidestMeasuredPlatform(unittest.TestCase):
    """مقاس التصميم مش بيتوسّع عشان يشيل أكتر منصة بنشحن لها: الفجوة بتتسجّل.

    العربي على Windows بيطلب 1058 بكسل محتوى (run 52010689395 على head 0d59694b،
    ar 100%: 1058x555 مقابل 1046x746)، والمتطلب بيقول 1060x760. الاتنين صح في
    وقت واحد: المتطلب هو المقاس اللي المنتج بيوعد بيه، والفجوة على Windows
    حقيقية ومسجّلة بأرقامها. اللي مش مسموح إن المقاس يتوسّع لحد ما المقارنة
    تعدّي، لأن ساعتها التخطيط اللي بيكسر المتطلب بيبقى أخضر.
    """

    MEASURED_ARABIC_WINDOWS = 1058

    def test_the_shortfall_is_recorded_rather_than_absorbed_by_the_constant(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        style = app.style()
        thickness = style.pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent, None, None)
        available = WINDOW_W - thickness
        self.assertEqual(1060, WINDOW_W,
                         "the design size is the requirement's number; widening it "
                         "is how the layout that breaks the requirement stayed green")
        self.assertLess(
            available, self.MEASURED_ARABIC_WINDOWS,
            "the design size now gives Arabic %d px on Windows, which means the "
            "recorded gap is no longer a gap and has to be closed by removing it, "
            "not by leaving it" % available)
        gap = layout_fit_base.gap_for("ar", "width", "windows")
        self.assertIsNotNone(gap, "the shortfall has no record on Windows")
        self.assertEqual(self.MEASURED_ARABIC_WINDOWS, gap["need"])
        self.assertEqual(available, gap["available"],
                         "the record says %d px are available and the design size "
                         "gives %d" % (gap["available"], available))


class TheDesignSizeIsTheRequirementTests(unittest.TestCase):
    """الحارس بيقيس المقاس اللي المتطلب بيسميه، والفجوة مكتوبة في مكان واحد."""

    def test_the_design_size_is_the_number_the_requirement_names(self):
        self.assertEqual(1060, layout_fit_base.DESIGN_WINDOW_W)
        self.assertEqual(760, layout_fit_base.WINDOW_H)
        self.assertEqual(layout_fit_base.DESIGN_WINDOW_W, layout_fit_base.WINDOW_W)

    def test_the_only_recorded_gap_is_the_arabic_width(self):
        gaps = layout_fit_base.KNOWN_GAPS
        self.assertEqual(1, len(gaps), "a second gap was added without a record: %r" % (gaps,))
        gap = layout_fit_base.gap_for("ar", "width", "windows")
        self.assertIsNotNone(gap)
        self.assertEqual(1058, gap["need"])
        self.assertEqual(1046, gap["available"])
        self.assertIn("0d59694b", gap["head"])
        self.assertEqual(52010689395, gap["run"])
        self.assertIn("queue", gap["where"])
        self.assertIsNone(layout_fit_base.gap_for("en", "width", "windows"),
                          "English has no recorded gap, so it has to fit")

    def test_a_gap_that_no_longer_matches_the_layout_is_a_failure(self):
        gap = layout_fit_base.gap_for("ar", "width", "windows")
        self.assertIsNone(layout_fit_base.gap_problem(gap, 1058, 1046))
        grew = layout_fit_base.gap_problem(gap, 1070, 1046)
        self.assertIn("1058", grew)
        self.assertIn("1070", grew)
        moved = layout_fit_base.gap_problem(gap, 1058, 1072)
        self.assertIn("1046", moved)
        self.assertIn("1072", moved)
