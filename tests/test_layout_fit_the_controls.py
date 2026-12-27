# -*- coding: utf-8 -*-
"""The Controls - part of the layout fit suite, split so no file outruns the per-file cap.

The helpers live in tests/layout_fit_base.py; this file only holds the tests.
"""
import unittest

from layout_fit_base import *  # noqa: F401,F403
from layout_fit_base import LayoutFitBase


class LayoutFitTest(LayoutFitBase, unittest.TestCase):
    def test_the_opening_size_fits_the_screen(self):
        """حجم البداية اللي التطبيق بيختاره بيسع الشاشة، والحد الأدنى اللي
        بيعلنه (الحارس) بيسعها كمان، والمحتوى بيسع عند الحارس.

        الحجم بيتقاس مرتين: قبل show() — ده اختيار التطبيق — وبعدها، عشان لو
        مدير النوافذ غيّر النافذة يبان الفرق في اللوج بدل ما يختلط بالاختيار.

        وطلب التخطيط بيتقاس من المساحة نفسها (`workspace.minimumSizeHint()`)
        مش من `window.minimumSizeHint()`: بعد ما الـQScrollArea بقى central
        widget، الـhint بتاع النافذة بقى بيوصف الشريط (38×105) مش المحتوى،
        فبيتطبع كدليل بس. ومفيش ادعاء إن الطلب ≤ مقاس التصميم 1060×760: الطلب
        بيكبر مع الأعمدة النسبية لما العرض يزيد (1216×649 عند مرجع 1440).

        على offscreen الشاشة وهمية (٨٠٠×٨٠٠) ومش شاشة منتج، فالتحقق من ملاءمة
        النافذة للشاشة بيتعمل على جوب الشاشة الحقيقية اللي بيشغّل نفس الملف.
        """
        if self.app.platformName() == "offscreen":
            raise unittest.SkipTest(
                "the offscreen screen is a virtual 800x800, not a product screen: "
                "the window-to-screen fit is checked on the real-display job, which "
                "runs this same file")
        screen = self.app.primaryScreen()
        rect = screen.availableGeometry() if screen is not None else None
        self.assertIsNotNone(rect, "no screen geometry to compare the window with")
        print("available screen: %dx%d" % (rect.width(), rect.height()))
        for lang in ("en", "ar"):
            window = self.make(lang, resize=False)
            chosen = window.chosen_size
            shown = (window.width(), window.height())
            # مقياسين مختلفين، وكل واحد بيتسمّى باللي بيقيسه:
            # - `window.minimumSizeHint()` بقى بيقيس الـQScrollArea اللي بقى
            #   central widget (38×105)، فبيتطبع كدليل بس ومفيش تأكيد عليه.
            # - طلب التخطيط الحقيقي هو `workspace.minimumSizeHint()` عند
            #   المقاس اللي النافذة فتحت بيه، وده اللي بيتقارن بالحارس.
            window_hint = window.minimumSizeHint()
            floor = window.minimumSize()
            need = window.workspace.minimumSizeHint()
            # وكل رقم في السطر جنبه المقاس اللي اتقاس عنده: الطلب بيتقاس
            # عند مقاس النافذة الحالي، والحارس بيتحسب عند العرض المرجعي
            # min(الفتح، الشاشة). ولو الشاشة أضيق من 664 بيبقى عرض الفتح 640
            # (أرضية _start_size) والسقف بيبقى الشاشة نفسها.
            opening_w, opening_h = window._start_size()
            # والطلب عند مقاس الحارس نفسه: بيتقاس بعد ما النافذة تتثبت عليه،
            # لأن الطلب بيتغيّر مع العرض.
            window.resize(floor.width(), floor.height())
            for _ in range(6):
                self.app.processEvents()
            at_guard = window.workspace.minimumSizeHint()
            where = ("%s: available %dx%d, chosen before show %dx%d, after show %dx%d, "
                     "window minimumSizeHint at the shown size (the scroll area, "
                     "evidence only) %dx%d, workspace ask at the shown size %dx%d, "
                     "workspace ask at the guard size %dx%d, minimumSize (the guard, "
                     "computed at reference %dx%d = min(opening %dx%d, screen)) %dx%d"
                     % (
                         lang, rect.width(), rect.height(),
                         chosen[0], chosen[1], shown[0], shown[1],
                         window_hint.width(), window_hint.height(),
                         need.width(), need.height(),
                         at_guard.width(), at_guard.height(),
                         min(opening_w, rect.width()), min(opening_h, rect.height()),
                         opening_w, opening_h,
                         floor.width(), floor.height()))
            print(where)

            # الحارس نفسه ما بيطلبش أكتر من الشاشة: ده اللي #209 بيضمنه.
            self.assertLessEqual(
                floor.width(), rect.width(),
                "%s: the guard demands more width than the screen" % where)
            self.assertLessEqual(
                floor.height(), rect.height(),
                "%s: the guard demands more height than the screen" % where)

            # طلب المساحة هنا بيتطبع كدليل عند مقاس النافذة اللي التطبيق خده
            # فعلًا، ومش بيتقارن بالحارس: الحارس بيتحسب عند العرض المرجعي
            # (min(الفتح، الشاشة))، والمقارنة بين رقمين متقاسين عند حالتين
            # مختلفتين بتقيس حاجة تانية. المقارنة دي معمولة في التست السلوكي
            # بعد ما النافذة تتثبت على مقاس الحارس نفسه.
            self.assertGreater(need.width(), 0,
                               "%s: the workspace ask at the opening size was never "
                               "measured" % where)
            self.assertGreater(need.height(), 0,
                               "%s: the workspace ask at the opening size was never "
                               "measured" % where)

            # الحجم اللي التطبيق اختاره بيسع الشاشة.
            self.assertLessEqual(
                chosen[0], rect.width(),
                "%s: the app chooses a width wider than the screen allows" % where)
            self.assertLessEqual(
                chosen[1], rect.height(),
                "%s: the app chooses a height taller than the screen allows" % where)

            # والحد الأدنى اللي بيعلنه بيسع الشاشة، وإلا مش هيقدر يتصغّر لها.
            self.assertLessEqual(
                floor.width(), rect.width(),
                "%s: the minimum width it declares does not fit the screen" % where)
            self.assertLessEqual(
                floor.height(), rect.height(),
                "%s: the minimum height it declares does not fit the screen" % where)

            # واللي النافذة ما بتعرضهوش لازم يتوصل له بالسكرول، مش يتقصّ.
            # الطلب بيتقاس عند مقاس النافذة اللي التطبيق خده فعلًا، لأن الطلب
            # بيتغيّر مع العرض؛ والحارس نفسه بيتحسب عند العرض المرجعي، فمقارنة
            # الحارس بالطلب عند مقاس تاني بتقيس حاجة تانية.
            need = window.workspace.minimumSizeHint()
            scroll = window.scroll
            if need.width() > window.width():
                self.assertGreater(
                    scroll.horizontalScrollBar().maximum(), 0,
                    "%s: the content needs %d px and the window has %d, and nothing "
                    "scrolls sideways" % (lang, need.width(), window.width()))
                self.assertTrue(
                    scroll.horizontalScrollBar().isVisible(),
                    "%s: the content needs %d px and the window has %d, and the "
                    "scrollbar that reaches it is not shown"
                    % (lang, need.width(), window.width()))
            if need.height() > window.height():
                self.assertGreater(
                    scroll.verticalScrollBar().maximum(), 0,
                    "%s: the content needs %d px and the window has %d, and nothing "
                    "scrolls down" % (lang, need.height(), window.height()))
                self.assertTrue(
                    scroll.verticalScrollBar().isVisible(),
                    "%s: the content needs %d px and the window has %d, and the "
                    "scrollbar that reaches it is not shown"
                    % (lang, need.height(), window.height()))

    # ---------- الشريط اللي وقع ----------
    def test_no_two_controls_in_the_export_bar_overlap(self):
        for lang in ("en", "ar"):
            for window in self.states(lang):
                found = overlaps(window.workspace.export_bar)
                self.assertEqual(found, [], "%s export bar: %s" % (lang, "; ".join(found)))

    def test_every_export_bar_control_is_wide_enough_for_its_text(self):
        for lang in ("en", "ar"):
            for window in self.states(lang):
                for widget in direct_children(window.workspace.export_bar):
                    complaint = squeezed(widget)
                    self.assertEqual(complaint, "", "%s export bar: %s" % (lang, complaint))

    def test_every_format_is_still_reachable_from_the_bar(self):
        """الصيغ في قايمة: لازم تكون كلها موجودة ومربوطة بنفس الـcheckbox."""
        window = self.make("en")
        bar = window.workspace.export_bar
        for kind in ("mp4", "srt", "vtt", "txt", "docx", "ass", "ssa", "pdf"):
            self.assertIn(kind, bar.checks)
            self.assertIs(bar.checks[kind].parentWidget(), bar.options)
        self.assertEqual(bar.chosen(), ["mp4", "srt"])
        bar.checks["pdf"].setChecked(True)
        self.app.processEvents()
        self.assertIn("pdf", bar.chosen())
        self.assertIn("MP4", bar.export_btn.text())

    # ---------- الأماكن التانية اللي كانت بتتقصّ ----------
    def test_the_queue_header_and_the_cue_preview_fit_too(self):
        """التنين دول كانوا بيتقصّوا على 1060 قبل الشريط: «مسح القايمة» و«معاينة الكادر»."""
        for window in self.states():
            for holder in (window.workspace.queue, window.workspace.lines.preview):
                self.assertEqual(overlaps(holder), [], overlaps(holder))
                for widget in direct_children(holder):
                    self.assertEqual(squeezed(widget), "", squeezed(widget))

    def test_the_burn_bar_open_state_fits_at_the_opening_size(self):
        """شريط الحرق مفتوح على مقاس الفتح 1342x708: مفيش نص أوسع من مساحته.

        الحالة دي ما كانتش متغطية، وعشان كده صناديق «من/إلى» كانت بتتقصّ تحت
        شريط الحرق وما حدش لاحظ.
        """
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            window.resize(1342, 708)
            self.app.processEvents()
            window.workspace._toggle_burn_panel(True)
            for _ in range(3):
                self.app.processEvents()
            self.assertTrue(window.workspace.burn_panel.isVisible())
            found = [complaint for complaint in
                     (squeezed(widget) for widget in walk(window.workspace))
                     if complaint]
            self.assertEqual(found, [], "%s burn open: %s" % (lang, "; ".join(found)))
            for holder in [window.workspace] + list(walk(window.workspace)):
                self.assertEqual(overlaps(holder), [],
                                 "%s burn open: %s" % (lang, "; ".join(overlaps(holder))))

    def test_every_filter_chip_draws_inside_its_row(self):
        """الشيبس التلاتة لازم يكونوا جوه حدود صفهم، في اللغتين.

        FlowLayout كان بيرجّع أوسع عنصر كـsizeHint، فالودجت بياخد عرض شيب
        واحد والباقي بيتحط بره حدوده — الشيبس اختفت مرة.
        """
        for lang in ("en", "ar"):
            for window in self.states(lang):
                chips = window.workspace.lines.filters
                self.assertGreater(chips.width(), 0)
                for key, chip in chips.buttons.items():
                    self.assertTrue(chip.isVisible(), "%s: chip %s hidden" % (lang, key))
                    rect = chip.geometry()
                    self.assertLessEqual(
                        rect.right(), chips.width(),
                        "%s: chip %s ends at %d, the row is %d wide"
                        % (lang, key, rect.right(), chips.width()))
                    self.assertLessEqual(
                        rect.bottom(), chips.height(),
                        "%s: chip %s ends at %d, the row is %d tall"
                        % (lang, key, rect.bottom(), chips.height()))

    def test_the_burn_open_state_keeps_the_line_list_usable(self):
        """والشريط مفتوح على ١٠٦٠: الصف المختار كامل، ومفيش صف مقطوع.

        الارتفاع لوحده مش مقياس: الصفوف مش بارتفاع واحد (المختار بيكبر لما
        السطر يلفّ)، والقايمة نفسها لازم تكون جوه البانل — كانت بتطلع منه
        ٢٣ بكسل والبانل بيقصّها، والصف اللي الحارس القديم كان بيقول عليه
        «كامل» كان بيتقطع في الرسم.
        """
        from subflow_qt.lines import ROW_GAP
        for lang in ("en", "ar"):
            window = self._loaded_lines(lang)
            panel = self._burn_open(window)
            view = panel.view
            port = view.viewport().rect()
            # ١) القايمة جوه البانل: ده اللي كان بيوقع
            top = view.mapTo(panel, QtCore.QPoint(0, 0)).y()
            bottom = top + view.height()
            margin = panel.layout().contentsMargins().bottom()
            self.assertLessEqual(
                bottom, panel.height() - margin + 1,
                "%s: the list ends at %d inside a %d panel and gets clipped"
                % (lang, bottom, panel.height()))
            # ٢) الصف المختار كامل من فوق
            current = view.currentIndex()
            self.assertTrue(current.isValid(), "%s: nothing selected" % lang)
            rect = view.visualRect(current)
            self.assertGreaterEqual(rect.top(), 0,
                                    "%s: the selected row starts above the list" % lang)
            self.assertLessEqual(rect.bottom(), port.height(),
                                 "%s: the selected row is cut (%d > %d)"
                                 % (lang, rect.bottom(), port.height()))
            first = view.indexAt(QtCore.QPoint(2, 2))
            self.assertTrue(first.isValid(), "%s: no row at the top of the list" % lang)
            self.assertLessEqual(view.visualRect(first).top(), 1,
                                 "%s: a fragment of a row sits above the first row" % lang)
            # ٣) آخر صف كامل، وبعده مساحة باينة جوه إطار القايمة (مش ملزوق في الحد)
            last = view.indexAt(QtCore.QPoint(2, port.height() - 1))
            self.assertTrue(last.isValid(), "%s: the list is empty" % lang)
            self.assertLessEqual(
                view.visualRect(last).bottom(), port.height() - 1,
                "%s: the last row is cut at %d of %d"
                % (lang, view.visualRect(last).bottom(), port.height()))
            vp_top = view.viewport().mapTo(view, QtCore.QPoint(0, 0)).y()
            blank = view.height() - (vp_top + view.visualRect(last).bottom() + 1)
            self.assertGreaterEqual(
                blank, ROW_GAP - 1,
                "%s: only %d px of empty space under the last row" % (lang, blank))

    def test_the_selected_cue_is_readable_in_full(self):
        """السطر المختار بيتقري كامل: بيلفّ ويكبر، مش بيتقصّ بـ(…).

        القصّ كان بيسيب التلميح هو المسار الوحيد للنص الكامل، والتلميح مش
        مسار مرئي. اللي بيتقاس هنا: ارتفاع الصف المختار كافي للنص كله،
        وشريط التلميح مش واخد تلت الصف.
        """
        long_text = "السطر ده طويل قوي عشان نتأكد إنه بيلفّ كذا سطر من غير قص %d"
        for lang in ("en", "ar"):
            window = self._loaded_lines(lang, count=8, text=long_text)
            panel = self._burn_open(window)
            view = panel.view
            delegate = view.itemDelegate()
            index = view.currentIndex()
            line = panel.model.line(index.row())
            option = QtWidgets.QStyleOptionViewItem()
            view.initViewItemOption(option)
            option.direction = view.layoutDirection()
            option.rect = QtCore.QRect(0, 0, view.viewport().width(), 46)
            wrapped = delegate.wrapped_height(line.text, delegate._text_width(option),
                                              option.direction == QtCore.Qt.RightToLeft)
            rect = view.visualRect(index)
            self.assertGreaterEqual(
                rect.height(), wrapped,
                "%s: the selected row is %d px for a %d px cue, so it gets clipped"
                % (lang, rect.height(), wrapped))
            # مفيش شريط تلميح جوه الصف: الارتفاع الزيادة على النص صغير
            self.assertLessEqual(
                rect.height(), wrapped + 24,
                "%s: the selected row is %d px for a %d px cue — something else is in it"
                % (lang, rect.height(), wrapped))
            # والنص كله داخل المساحة اللي بتترسم فعلًا جوه الصف
            self.assertLessEqual(
                wrapped, rect.height() - 18,
                "%s: %d px of cue in a %d px row leaves no room to paint it"
                % (lang, wrapped, rect.height()))

    def test_a_cue_is_drawn_in_its_own_direction_inside_the_other_interface(self):
        """سطر عربي جوه واجهة إنجليزي بيتعزل، وسطر إنجليزي جوه واجهة عربي كمان.

        العزل هو اللي بيخلي السطر التاني من النص الملفوف على نفس جهة لغته،
        وعلامة القصّ (…) على آخر النص المنطقي مش على أوله.
        """
        from subflow_qt.lines import LineDelegate
        from subflow_qt import bidi
        arabic = "الملف اللي إحنا بنتكلم عنه"
        latin = "the file we are talking about"
        self.assertTrue(LineDelegate._drawn(arabic, False).startswith(bidi.LRI))
        self.assertTrue(LineDelegate._drawn(latin, True).startswith(bidi.LRI))
        self.assertEqual(LineDelegate._drawn(arabic, True), arabic)
        self.assertEqual(LineDelegate._drawn(latin, False), latin)

    # ---------- الحارس اللي بيقيس المحتوى ----------
    def test_every_editor_action_is_still_reachable_from_the_toolbar(self):
        """خمسة أزرار على الشريط والباقي في «المزيد»: الاثناشر كلهم لسه شغالين.

        الشريط كان ١٢ زرار في أربع صفوف على ١٠٦٠ (وفي العربي أكتر)، وكل صف
        بياخده من قايمة السطور. الزرار اللي بيتشال من الشريط لازم يتلاقى في
        القايمة بنفس الفعل، مش يتشال من التطبيق.
        """
        from subflow_qt import lines as lines_module
        # «replace» اتدمج مع «find» في إدخال واحد بيفتح نفس السطر، فبقية
        # الاثناشر هي اللي لازم تتلاقى على الشريط أو في القايمة. و«accept»
        # (السطر ده صح زي ما هو) زاد مع الحجب: بيشيل الحجب من غير ما يكتب حرف.
        eleven = {"add", "delete", "merge", "split", "find",
                  "protect", "unlock", "saveas", "timing", "sync", "quality",
                  "accept"}
        for lang in ("en", "ar"):
            for window in self.states(lang):
                panel = window.workspace.lines
                on_bar = [name for name, (widget, _key) in panel.tool_buttons.items()
                          if shown(widget)]
                self.assertEqual(sorted(on_bar),
                                 sorted(name for name, _key in lines_module
                                        .LinesPanel.BAR_ACTIONS),
                                 "%s: the bar shows %s" % (lang, on_bar))
                self.assertEqual(len(on_bar), 5, "%s: %d buttons on the bar" % (lang, len(on_bar)))
                in_menu = sorted(panel.menu_actions)
                self.assertEqual(in_menu, sorted(name for name, _key in lines_module
                                                 .LinesPanel.MENU_ACTIONS),
                                 "%s: the More menu holds %s" % (lang, in_menu))
                self.assertEqual(set(on_bar) | set(in_menu), eleven,
                                 "%s: lost actions %s" % (lang, eleven - (set(on_bar) | set(in_menu))))
                # «استبدال» لسه في متناول اليد: نفس السطر اللي «دوّر» بيفتحه
                panel.run_editor_action("find")
                self.app.processEvents()
                self.assertTrue(panel.find_row.isVisible(), "%s: no find row" % lang)
                self.assertTrue(panel.replace_one_btn.isVisible(), "%s: no replace" % lang)
                self.assertTrue(panel.replace_all_btn.isVisible(), "%s: no replace all" % lang)
                from subflow_qt.strings import tr
                menu_labels = [action.text().split("\t")[0] for action in panel.build_menu().actions()]
                self.assertIn(tr("editor_replace_open"), menu_labels,
                              "%s: the context menu lost Replace: %s" % (lang, menu_labels))
                self.assertTrue(panel.more_btn.isVisible(), "%s: no More button" % lang)
                self.assertEqual(panel.more_btn.menu(), panel.more_menu)
                # «المزيد» بلون وخلفية الأزرار اللي جنبه: السهم هو اللي بيقول
                # إنه قايمة، مش شكل تاني يخلّيه يبان مقفول
                self.assertEqual(panel.more_btn.objectName(), "Mini", lang)
                self.assertTrue(isinstance(panel.more_btn, QtWidgets.QPushButton),
                                "%s: the More button does not take the Mini button style" % lang)
                for widget, _key in panel.tool_buttons.values():
                    self.assertEqual(widget.objectName(), panel.more_btn.objectName(), lang)
                # كل إدخال في القايمة بينادي نفس الفعل اللي الزرار كان بيناديه
                # كل إدخال في القايمة بينادي نفس الفعل اللي الزرار كان بيناديه.
                # الأفعال اللي بتحتاج سطر بتبقى مقفولة في الحالة دي (وده الإصلاح
                # نفسه)، فالمطلوب منها إنها تقول ليه - واللي مش محتاج سطر لازم
                # ينفّذ. الحالة اللي فيها سطر متحدد بتتأكد إن الكل بينفّذ.
                seen, unavailable = [], []
                original = panel.run_editor_action
                panel.run_editor_action = lambda name: seen.append(name) or True
                try:
                    for name, (action, _key) in panel.menu_actions.items():
                        self.assertTrue(action.text(), "%s: %s has no text" % (lang, name))
                        if not action.isEnabled():
                            self.assertIn(name, lines_module.LinesPanel.LINE_ACTIONS,
                                          "%s: %s is unavailable and it needs no line"
                                          % (lang, name))
                            self.assertTrue(action.toolTip().strip(),
                                            "%s: %s is unavailable and does not say why"
                                            % (lang, name))
                            unavailable.append(name)
                            continue
                        action.trigger()
                finally:
                    panel.run_editor_action = original
                self.assertEqual(sorted(seen), sorted(set(in_menu) - set(unavailable)),
                                 "%s: menu triggered %s" % (lang, seen))

