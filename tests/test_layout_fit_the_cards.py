# -*- coding: utf-8 -*-
"""The Cards - part of the layout fit suite, split so no file outruns the per-file cap.

The helpers live in tests/layout_fit_base.py; this file only holds the tests.
"""
import unittest

from layout_fit_base import *  # noqa: F401,F403
from layout_fit_base import LayoutFitBase


class LayoutFitTest(LayoutFitBase, unittest.TestCase):
    def test_the_progress_line_sits_inside_the_file_it_belongs_to(self):
        """سطر التقدّم جوه كارت الملف الشغّال، تحت اسمه — مش فوق الكروت.

        فوق الكروت كان بيتقري على إنه بتاع ملخص الدفعة، وده بيغلط لما الطابور
        فيه أكتر من ملف: السطر بيبقى عن ملف واحد والكروت تحته كلها.
        """
        from subflow_qt import pipeline_view
        from subflow_qt.state import MODE_TRANSCRIBE
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            # السطر بيدور على شريط جوه كارت، والكارت مش موجود لو الطابور
            # مطبق - فبيفتحه زي ما الشخص بيفتحه، وبيسيب مقاس النافذة زي ما
            # هو (المقاس مش هو اللي بيتقاس هنا).
            # أضيق نافذة الطابور فيها مفتوح = العتبة. أقل من كده الطابور
            # بيتطبق، ومفيش كارت يشيل السطر أصلًا.
            window.resize(window.workspace.both_open_need(), 713)
            for _ in range(4):
                self.app.processEvents()
            self.assertFalse(window.workspace.queue.collapsed(),
                             "%s: the queue is folded at its own threshold" % lang)
            strip = window.workspace.pipeline_strip
            self.assertFalse(strip.isVisible(), "%s: shown with no snapshot" % lang)
            # تاني ملف هو الشغّال، وفيه ملف قبله وفيه ملف بعده
            folder = tempfile.mkdtemp()
            extra = []
            for name in ("second.mp4", "third.mp4"):
                path = os.path.join(folder, name)
                with open(path, "wb") as handle:
                    handle.write(b"v" * 1024)
                extra.append(path)
            window.add_paths(extra)
            self.app.processEvents()
            entry = window.batch.files[1]
            entry.plan({}, MODE_TRANSCRIBE)
            entry.stage_message(("Transcribing", ()))
            window.show_file(1)              # الملف النشط هو التاني
            window.workspace.refresh_pipeline(entry)
            for _ in range(3):
                self.app.processEvents()
            rows = window.workspace.queue.rows
            self.assertEqual(len(rows), 3)
            self.assertIs(rows[1].stage_line, strip,
                          "%s: the progress line is not in the running file's card" % lang)
            self.assertIsNone(rows[0].stage_line, "%s: the first card holds the line" % lang)
            self.assertIsNone(rows[2].stage_line, "%s: the last card holds the line" % lang)
            self.assertTrue(strip.isVisible(), "%s: hidden with a running file" % lang)
            snapshot = entry.pipeline.snapshot()
            current, index = pipeline_view.current_stage(snapshot)
            text = strip.line.text()
            self.assertIn(current["title"], text)
            present = [stage["title"] for stage in snapshot if stage["title"] in text]
            self.assertEqual(len(set(present)), 1, "%s: the line shows %s" % (lang, present))
            self.assertIn("%d" % (index + 1), text)
            self.assertIn(str(len(snapshot)), text)
            # والكارت بيطول قد السطر، مش بياكله
            self.assertGreater(rows[1].height(), rows[0].height(),
                               "%s: the running card did not grow for the line" % lang)
            # ٢٨٠ كان رقم مقيس على عمود بعرض تاني، مش ضمانة: اللي بيتأكد
            # عليه إن العمود مش تحت حده هو اللوحة نفسها - ٥٦٤ بكسل مقابل
            # حد أدنى ٣٣٣ بالعربي، و٥٧٧ مقابل ٢٧٥ بالإنجليزي - مش طول القايمة
            # جواه، اللي بيتغيّر مع ارتفاع سطح الفيديو.
            self.assertGreaterEqual(
                window.workspace.lines.height(),
                window.workspace.lines.minimumSizeHint().height(),
                "%s: the lines panel is %d px and its own minimum is %d"
                % (lang, window.workspace.lines.height(),
                   window.workspace.lines.minimumSizeHint().height()))
            # ولما السطر يسيب الكارت، الكارت بيرجع لطوله في نفس اللحظة مش مع
            # أول تحديث بعده: كان بيفضل بطول السطر (٢٢ بكسل) لحد refresh.
            grown, line_height = rows[1].height(), strip.height()
            self.assertIs(rows[1].release_stage_line(), strip)
            self.app.processEvents()
            self.assertEqual(rows[1].height(), grown - line_height - 2,
                             "%s: the card stayed %d px after the line left it"
                             % (lang, rows[1].height()))

    def test_the_queue_badge_stays_inside_the_card_at_its_narrowest(self):
        """الشارة جوه الكارت في أضيق عرض بياخده العمود، في اللغتين.

        عمود الطابور مثبّت على ٣١٢ بكسل (workspace.resizeEvent)، فالكارت ٢٩٦
        على أي نافذة من ١٠٦٠ لغاية أقل مقاس مسموح. الشارة مش بتتقصّ والاسم
        هو اللي بيتقصّ لو المساحة ضاقت.
        """
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            # أضيق نافذة الطابور فيها **مفتوح** هي العتبة نفسها، مش رقم
            # مكتوب: 1056 بقت تحت العتبة (العمود بقى طلبه هو ٣٩٥)، فالطابور
            # بيتطبق والسطر بيدور على شارة في قايمة مخفية.
            need = window.workspace.both_open_need()
            window.resize(need, 713)
            for _ in range(4):
                self.app.processEvents()
            self.assertFalse(window.workspace.queue.collapsed(),
                             "%s: the queue is folded at its own threshold" % lang)
            row = window.workspace.queue.rows[0]
            chip = row.chip
            self.assertTrue(chip.isVisible(), "%s: no badge" % lang)
            self.assertLessEqual(chip.geometry().right(), row.width() - 2,
                                 "%s: the badge ends at %d, the card is %d wide"
                                 % (lang, chip.geometry().right(), row.width()))
            self.assertFalse(chip.geometry().intersects(row.name.geometry()),
                             "%s: the badge sits on the name" % lang)
            self.assertGreaterEqual(chip.width(), chip.minimumSizeHint().width(),
                                    "%s: the badge is narrower than its own text" % lang)

    def test_the_queue_name_and_its_metadata_start_on_the_same_edge(self):
        """اسم الملف وسطر البيانات بيبدأوا من نفس جهة السطر، في اللغتين.

        Qt بتقلب محاذاة السطر العربي لوحدها: اسم لاتيني معزول والسطر العربي
        جنبه كانوا بيقعدوا على جنبين مختلفين على نفس المحاذاة. المقارنة هنا
        بين الليبلين نفسيهما مش مع رقم ثابت، عشان ما يقلبوش تاني في صمت.
        """
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            window.resize(1056, 713)
            for _ in range(3):
                self.app.processEvents()
            row = window.workspace.queue.rows[0]
            name = text_box(row.name)
            meta = text_box(row.meta)
            self.assertIsNotNone(name[0], "%s: the name drew nothing" % lang)
            self.assertIsNotNone(meta[0], "%s: the metadata drew nothing" % lang)
            same_left = abs(name[0] - meta[0]) <= 4
            same_right = abs(name[1] - meta[1]) <= 4
            self.assertTrue(
                same_left or same_right,
                "%s: the name runs %d-%d and the metadata %d-%d in a %d px label"
                % (lang, name[0], name[1], meta[0], meta[1], name[2]))

    def test_the_cue_preview_header_shows_the_next_step_without_cutting_it(self):
        """رأس معاينة الكادر: خطوة قصيرة ظاهرة، والشرح كامل في التلميح.

        الرأس بيعرض الحالة في ١١٧ بكسل في الإنجليزي (عرض أضيق نافذة مسموحة)،
        فالشرح الكامل اللي كان فيه بيتقصّ. كل حالة قصيرة لازم تدخل في العرض
        ده في اللغتين — أطولها مش أقصاها — والخطوة نفسها تبان من غير hover.
        """
        from subflow_qt.strings import tr
        keys = ("cue_preview_state_pick", "cue_preview_state_idle",
                "cue_preview_state_rendering", "cue_preview_state_cleared",
                "cue_preview_state_ok", "cue_preview_state_cancelled",
                "cue_preview_state_no_cue", "cue_preview_state_failed")
        for lang in ("en", "ar"):
            window = self.make(lang, queued=False)
            window.resize(1056, 713)                 # أضيق عرض مسموح
            for _ in range(3):
                self.app.processEvents()
            preview = window.workspace.lines.preview
            summary = preview.summary
            # من غير فيديو: الخطوة اللي بعدها زرار، والشرح في تلميحه
            self.assertTrue(preview.pick_btn.isVisible(),
                            "%s: the pick step is not a button" % lang)
            self.assertEqual(preview.pick_btn.text(), tr("cue_preview_state_pick"),
                             "%s: the picker says %r" % (lang, preview.pick_btn.text()))
            self.assertEqual(preview.pick_btn.toolTip(), tr("cue_preview_idle"),
                             "%s: the instruction is not in the tooltip" % lang)
            # وبعد اختيار فيديو: الخطوة اللي بعدها بقت «اضغط اعرض»
            preview.set_video(os.path.join(tempfile.mkdtemp(), "clip.mp4"))
            for _ in range(2):
                self.app.processEvents()
            self.assertEqual(summary.fullText(), tr("cue_preview_state_idle"),
                             "%s: with a video the header says %r" % (lang, summary.fullText()))
            metrics = summary.fontMetrics()
            for key in keys:
                needed = metrics.horizontalAdvance(tr(key))
                self.assertLessEqual(
                    needed, summary.width(),
                    "%s: %s needs %d px, the header gives %d"
                    % (lang, key, needed, summary.width()))

    def test_the_preview_header_row_follows_the_language_direction(self):
        """سطر الرأس بيتقلب مع اللغة، والسهم معاه.

        السطر كان مبني بترتيب ثابت (إنجليزي) في اللغتين: زرار الفتح على
        الشمال في العربي برضه. الفحص هنا بيقيس الترتيب النسبي في اللغتين —
        زرار الفتح في الطرف اللي بيبدأ منه السطر، الحالة جنبه، والفعل في
        الطرف التاني — والسهم على الجانب اللي بيبدأ منه نص الفتح وبيشاور
        جوّه البانل.
        """
        for lang in ("en", "ar"):
            window = self.make(lang, queued=False)
            window.resize(1056, 713)
            for _ in range(3):
                self.app.processEvents()
            preview = window.workspace.lines.preview
            header, summary, action = preview.header_btn, preview.summary, preview.pick_btn
            self.assertTrue(header.isVisible() and summary.isVisible() and action.isVisible())
            if lang == "ar":
                order = [action.x(), summary.x(), header.x()]
                self.assertEqual(order, sorted(order),
                                 "%s: the row is still laid out left to right: %s"
                                 % (lang, order))
            else:
                order = [header.x(), summary.x(), action.x()]
                self.assertEqual(order, sorted(order),
                                 "%s: the row is not laid out left to right: %s"
                                 % (lang, order))
            inside, outside, rect = chevron_ink(header)
            self.assertGreater(sum(inside), 0, "%s: no chevron was drawn" % lang)
            drawn = [x for x, count in enumerate(outside) if count]
            self.assertTrue(drawn, "%s: the expander text did not draw" % lang)
            text_center = (drawn[0] + drawn[-1]) / 2.0
            chevron_center = (rect.left() + rect.right()) / 2.0
            if lang == "ar":
                self.assertGreater(chevron_center, text_center,
                                   "%s: the chevron is not on the trailing side of the text" % lang)
            else:
                self.assertLess(chevron_center, text_center,
                                "%s: the chevron is not on the leading side of the text" % lang)
            # أوسع عمود في السهم هو قاعدته: الراس ناحية البانل
            base = inside.index(max(inside))
            middle = (len(inside) - 1) / 2.0
            if lang == "ar":
                self.assertGreater(base, middle,
                                   "%s: the chevron points away from the panel" % lang)
            else:
                self.assertLess(base, middle,
                                "%s: the chevron points away from the panel" % lang)
            # مفتوح: السهم لتحت والبانل ظاهر
            preview.set_open(True)
            for _ in range(3):
                self.app.processEvents()
            self.assertTrue(preview.body.isVisible(), "%s: the panel did not open" % lang)
            inside, outside, rect = chevron_ink(header)
            self.assertGreater(sum(inside), 0, "%s: the open chevron is missing" % lang)

    def test_the_pick_state_offers_a_button_not_a_line_of_text(self):
        """«اختار فيديو» زرار حقيقي، زي «جرّب تاني» وفي نفس المكان.

        الطرفين كانوا مختلفين: الفشل جنبه زرار، واللي مفيهوش فيديو جنبه سطر
        ثابت بيقول للمستخدم يعمل إيه. دلوقتي الاتنين فعل: نفس نوع الكنترول،
        نفس الارتفاع، ونفس السطر — والزرار بيفتح اختيار الفيديو.
        """
        from subflow_qt.strings import tr
        for lang in ("en", "ar"):
            window = self.make(lang, queued=False)
            window.resize(1056, 713)
            for _ in range(3):
                self.app.processEvents()
            preview = window.workspace.lines.preview
            pick, retry = preview.pick_btn, preview.retry_btn
            self.assertEqual(preview.video, "", "%s: a video exists without one" % lang)
            self.assertTrue(pick.isVisible(), "%s: no picker with no video" % lang)
            self.assertFalse(retry.isVisible(), "%s: Retry shows with no failure" % lang)
            self.assertTrue(isinstance(pick, QtWidgets.QPushButton),
                            "%s: the picker is not a button" % lang)
            self.assertEqual(pick.text(), tr("cue_preview_state_pick"), lang)
            # مش سطر ثابت: الرأس مبقاش يكرر اللي الزرار بيقوله
            self.assertEqual(preview.summary.fullText(), "",
                             "%s: the header still prints the pick line" % lang)
            # نفس شكل «جرّب تاني»: نفس الكلاس ونفس الارتفاع
            self.assertEqual(pick.metaObject().className(),
                             retry.metaObject().className(),
                             "%s: the picker is a different kind of control than Retry" % lang)
            self.assertEqual(pick.sizeHint().height(), retry.sizeHint().height(),
                             "%s: the picker is %d px tall, Retry is %d"
                             % (lang, pick.sizeHint().height(), retry.sizeHint().height()))
            # الزرار موصّل باختيار الفيديو بتاع البرنامج: الضغط بيفتحه.
            # (الحوار نفسه بيتقفل هنا بدل ما يفتح مودال جوه الاختبار.)
            opened = []
            original = QtWidgets.QFileDialog.getOpenFileNames
            QtWidgets.QFileDialog.getOpenFileNames = staticmethod(
                lambda *args, **kwargs: (opened.append(1), ([], ""))[1])
            try:
                pick.click()
            finally:
                QtWidgets.QFileDialog.getOpenFileNames = original
            self.assertEqual(opened, [1],
                             "%s: the picker does not open the video chooser" % lang)
            # وبعد ما يبقى فيه فيديو: الزرار يمشي والحالة تفضل سطر
            preview.set_video(os.path.join(tempfile.mkdtemp(), "clip.mp4"))
            for _ in range(3):
                self.app.processEvents()
            self.assertFalse(pick.isVisible(), "%s: the picker stayed after a video" % lang)
            self.assertEqual(preview.summary.fullText(), tr("cue_preview_state_idle"),
                             "%s: with a video the header says %r"
                             % (lang, preview.summary.fullText()))

    def test_a_failed_cue_preview_shows_a_state_and_a_retry_button(self):
        """الفشل حالة بلون، وجنبه زرار «جرّب تاني» حقيقي — مش كلام.

        نص الحالة لوحده كان بيخلّي الفشل شبه «اختار فيديو»، والاتنين نص عادي:
        واحد حالة وواحد خطوة. الزرار هنا لازم يبان زرار (QPushButton)، ويشتغل،
        ويختفي في الحالات اللي مش فشل.
        """
        from subflow_qt.strings import tr
        for lang in ("en", "ar"):
            window = self.make(lang, queued=False)
            window.resize(1056, 713)
            for _ in range(3):
                self.app.processEvents()
            preview = window.workspace.lines.preview
            self.assertFalse(preview.retry_btn.isVisible(),
                             "%s: Retry is showing before any failure" % lang)
            preview.clear("cue_preview_failed", ("ffmpeg said no",))
            for _ in range(3):
                self.app.processEvents()
            self.assertEqual(preview.summary.fullText(), tr("cue_preview_state_failed"),
                             "%s: the header says %r" % (lang, preview.summary.fullText()))
            retry = preview.retry_btn
            self.assertTrue(retry.isVisible(), "%s: no Retry beside the failure" % lang)
            self.assertTrue(isinstance(retry, QtWidgets.QPushButton),
                            "%s: Retry is not a button" % lang)
            self.assertTrue(retry.isEnabled(), "%s: Retry is disabled" % lang)
            self.assertEqual(retry.text(), tr("cue_preview_retry"), lang)
            asked = []
            original = preview.render
            preview.render = lambda: asked.append(1) or False
            try:
                retry.click()
            finally:
                preview.render = original
            self.assertEqual(asked, [1], "%s: Retry did not ask for a render" % lang)
            # الحالة والفشل ما بياخدوش نفس اللون
            from subflow_qt import theme
            colors = theme.palette(bool(theme.current_dark()))
            failed_color = preview.summary.palette().color(QtGui.QPalette.WindowText).name()
            preview.clear("")
            preview.set_video(os.path.join(tempfile.mkdtemp(), "clip.mp4"))
            for _ in range(3):
                self.app.processEvents()
            normal_color = preview.summary.palette().color(QtGui.QPalette.WindowText).name()
            self.assertNotEqual(failed_color.lower(), normal_color.lower(),
                                "%s: failure and normal states share a colour" % lang)
            self.assertEqual(failed_color.lower(), QtGui.QColor(colors["danger"]).name().lower())
            self.assertFalse(retry.isVisible(), "%s: Retry stayed after recovery" % lang)

    def test_the_undo_button_looks_disabled_when_there_is_nothing_to_undo(self):
        """«تراجع» مقفول فعلًا، وشكله بيقول كده كمان.

        كان مقفول (isEnabled False) وباين شغّال: نفس الحد ونص مقروء 5.2:1،
        فالسطر اللي جنبه بيقول «مفيش تعديل لسه» والزرار بيقول العكس. الفحص
        بيقيس اللي اترسم: المقفول من غير حد ونصه خفيف، والشغّال بحد ونص فاتح.
        """
        from subflow_qt import strings
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            for _ in range(3):
                self.app.processEvents()
            undo = window.workspace.lines.strip_undo
            self.assertFalse(undo.isEnabled(), "%s: Undo is enabled with no edits" % lang)
            self.assertEqual(window.workspace.lines.strip_text.text(),
                             strings.tr("no_edits"),
                             "%s: the strip should say there is nothing to undo" % lang)
            edge, mid, bright = undo_look(undo)
            self.assertEqual(edge, 0,
                             "%s: the disabled Undo still draws a button border" % lang)
            self.assertEqual(mid, 0,
                             "%s: the disabled Undo still paints its left edge" % lang)
            self.assertLessEqual(bright, 10,
                                 "%s: the disabled Undo draws %d bright pixels - it reads as live"
                                 % (lang, bright))

            window.lineset.load(make_srt(None, "undo.srt", lines=3))
            window.lineset.set_text(0, "edited for the undo test")
            window.workspace.lines.refresh()
            for _ in range(3):
                self.app.processEvents()
            self.assertTrue(undo.isEnabled(), "%s: Undo stayed disabled after an edit" % lang)
            edge, mid, bright = undo_look(undo)
            # الحد عند نص الحيطة اليسرى، مش عدد البكسلات: العدد بيتغيّر مع
            # طول الزرار (القوسين بياخدوا من كل ناحية)، والحقيقة المطلوبة إن
            # الحد مرسوم. الشغّال ٢٥٥، المقفول ٠.
            self.assertEqual(mid, 255,
                             "%s: the live Undo draws no border at its left edge" % lang)
            self.assertGreater(edge, 0,
                               "%s: the live Undo draws nothing on its left column" % lang)
            self.assertGreaterEqual(bright, 100,
                                    "%s: the live Undo draws only %d bright pixels" % (lang, bright))

    def test_the_edited_count_uses_the_right_number_form(self):
        """عدد السطور المعدّلة بيتقال بصيغته، مش بقالب جمع واحد.

        العربي أربع حالات — واحد «سطر واحد»، اتنين «سطرين»، ٣-١٠ «سطور»،
        ١١ وأكتر «سطر» — والإنجليزي حالتين. «عدّلت 1 سطور» كان بيظهر كل
        مرة المستخدم يعدّل سطر واحد، وده أكتر نص بيتقري في الشريط.
        """
        from subflow_qt import strings
        expected = {
            "en": {1: "Edited 1 line", 2: "Edited 2 lines",
                   3: "Edited 3 lines", 11: "Edited 11 lines"},
            "ar": {1: "عدّلت سطر واحد", 2: "عدّلت سطرين",
                   3: "عدّلت 3 سطور", 11: "عدّلت 11 سطر"},
        }
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            for _ in range(3):
                self.app.processEvents()
            window.lineset.load(make_srt(None, "counts.srt", lines=12))
            for count in (1, 2, 3, 11):
                for index in range(count):
                    window.lineset.set_text(index, "edited %d" % index)
                window.workspace.lines.refresh()
                for _ in range(3):
                    self.app.processEvents()
                self.assertEqual(window.lineset.edits, count,
                                 "%s: expected %d edits" % (lang, count))
                strip = window.workspace.lines.strip_text.text()
                wanted = expected[lang][count]
                self.assertTrue(strip.startswith(wanted),
                                "%s: %d edits read %r, wanted %r"
                                % (lang, count, strip, wanted))
                self.assertEqual(strings.edited_count(count), wanted,
                                 "%s: the formatter says %r for %d"
                                 % (lang, strings.edited_count(count), count))

    # ---------- الشاشة كلها ----------
    def test_no_two_visible_widgets_overlap_anywhere(self):
        for lang in ("en", "ar"):
            for window in self.states(lang):
                found = []
                for holder in [window.workspace] + list(walk(window.workspace)):
                    found.extend(overlaps(holder))
                self.assertEqual(found, [], "%s: %s" % (lang, "; ".join(found)))

    def test_no_visible_text_is_narrower_than_the_space_it_got(self):
        for lang in ("en", "ar"):
            for window in self.states(lang):
                found = [complaint for complaint in
                         (squeezed(widget) for widget in walk(window.workspace))
                         if complaint]
                # القياس اللي بيتطبع مع الفشل: عرض البانل، اللي هو طالبه، وعرض
                # الزرار وحدّه الأدنى من Qt. من غير التلاتة دول أي إصلاح تخمين.
                panel = window.workspace.queue
                button = panel.collapse_btn
                self.assertEqual(found, [],
                                 "%s: %s | window %d px, queue %d px, open_need %d, "
                                 "button %d px, button minimum %d, button sizeHint %d, "
                                 "queue collapsed %s"
                                 % (lang, "; ".join(found), window.width(), panel.width(),
                                    panel.open_need(), button.width(),
                                    button.minimumSizeHint().width(),
                                    button.sizeHint().width(), panel.collapsed()))


if __name__ == "__main__":
    unittest.main()

