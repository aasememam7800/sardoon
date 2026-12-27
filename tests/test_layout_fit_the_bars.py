# -*- coding: utf-8 -*-
"""The Bars - part of the layout fit suite, split so no file outruns the per-file cap.

The helpers live in tests/layout_fit_base.py; this file only holds the tests.
"""
import unittest

from layout_fit_base import *  # noqa: F401,F403
from layout_fit_base import LayoutFitBase


class LayoutFitTest(LayoutFitBase, unittest.TestCase):
    def test_the_export_button_opens_the_dialog_instead_of_waiting_on_it(self):
        """زرار التصدير بيفتح النافذة ويرجع فوراً، والاختيار بيطلع بالإشارة.

        exec() مش بترجع من غير حد أو event loop بيحرّك النافذة، فأي حاجة
        بتوصل الزرار ده على runner من غير شاشة بتستنى للأبد: ده اللي وقّف
        shard 1. الاختبار ده بيفشل بالتعليق على الكود القديم (بيتقطع بـ
        timeout) وبينجح على open().
        """
        # الحالة الأولى: طابور فاضي. الزرار مقفول وبيقول ليه، والضغطة مش إجراء.
        empty = self.make("en")
        self.assertFalse(empty.workspace.export_bar.export_btn.isEnabled(),
                         "Export is offered with nothing in the queue")
        self.assertTrue(empty.workspace.export_bar.export_btn.toolTip().strip(),
                        "Export is unavailable with nothing to export and does not say why")
        # الحالة التانية: فيه ملف. الزرار شغال، وبيفتح النافذة ويرجع فورًا.
        window = self.make("en", queued=True)
        bar = window.workspace.export_bar
        self.assertTrue(bar.export_btn.isEnabled(),
                        "Export is unavailable with a file in the queue")
        asked = []
        bar.exportRequested.connect(asked.append)
        bar.export_btn.click()          # must return
        self.assertTrue(bar.options.isVisible(), "the dialog did not open")
        self.assertEqual(asked, [], "the export was emitted before the user chose")
        bar.options.accept()
        self.assertEqual(len(asked), 1, "accepting the dialog emitted nothing")
        self.assertEqual(asked[0], bar.chosen())
    def test_the_toolbar_takes_two_rows_and_the_list_keeps_its_height(self):
        """الشريط مابيزحفش على قايمة السطور: صفين بالكتير، والقايمة مش أقل من ٢٨٠.

        قبل التغيير ده كانت القايمة ٢٢٤ بكسل على ١٠٦٠ (و٢٠٥ والشريط مفتوح)
        والزرار ١٢ في أربع صفوف. الأرقام هنا أرضية، مش قياس بالضبط.
        """
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            panel = window.workspace.lines
            rows = sorted({widget.mapTo(panel, QtCore.QPoint(0, 0)).y()
                           for widget, _key in panel.tool_buttons.values()
                           if shown(widget)} | {panel.more_btn.mapTo(panel, QtCore.QPoint(0, 0)).y()})
            self.assertLessEqual(len(rows), 2,
                                 "%s: the toolbar takes %d rows" % (lang, len(rows)))
            self.assertGreaterEqual(panel.view.height(), 280,
                                    "%s: the line list is %d px tall" % (lang, panel.view.height()))
            window.workspace._toggle_burn_panel(True)
            for _ in range(3):
                self.app.processEvents()
            self.assertGreaterEqual(panel.view.height(), 260,
                                    "%s: the line list is %d px tall with the burn bar open"
                                    % (lang, panel.view.height()))
            window.workspace._toggle_burn_panel(False)
            self.app.processEvents()

    def test_the_burn_bar_is_one_height_in_both_languages(self):
        """شريط الحرق بنفس الارتفاع بالعربي والإنجليزي.

        قبل التغيير: كل عنصر في الكارت كان بيطول ٢ بكسل بالعربي (13->14 و14->15)،
        وتلات صفوف = ٦ بكسل - الكارت 136 بالعربي و130 بالإنجليزي لنفس المحتوى،
        فكل اللي تحت الشريط بيتزحزح لما الشخص بيغيّر اللغة.
        """
        heights = {}
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            window.workspace._toggle_burn_panel(True)
            for _ in range(4):
                self.app.processEvents()
            card = window.findChild(burnpanel.BurnSettings)
            self.assertIsNotNone(card, "%s: no burn card" % lang)
            heights[lang] = card.height()
        self.assertEqual(
            heights["en"], heights["ar"],
            "the burn bar is %d px in English and %d px in Arabic: a control that "
            "changes height with the language moves everything below it"
            % (heights["en"], heights["ar"]))

    def test_the_burn_bar_follows_the_scale_and_comes_back(self):
        """البار بيتبع مقاس الواجهة رايح وجاي، مش مرة واحدة.

        الستايل اللي بيوحّد الارتفاع بين اللغتين بيتكتب على كل عنصر مرة
        واحدة، فالعنصر بيفضل على مقاسه القديم لما المقاس يتغيّر: البار كان
        136 عند 100% و138 عند 140%، بدل ما يتبع المقاس. والرجوع مهم زي
        الرواح: تعديل متوصّل بمسار واحد بيتحرك أول مرة وبعدها يبقى بايت،
        وده بيبان في الرجوع مش في أول نقلة.
        """
        window = self.make("en", queued=True)
        window.workspace._toggle_burn_panel(True)
        for _ in range(5):
            self.app.processEvents()
        card = window.findChild(burnpanel.BurnSettings)
        self.assertIsNotNone(card, "no burn card")
        at_100 = (card.height(), card.burn_btn.font().pixelSize())

        window.set_font_scale(140)
        for _ in range(6):
            self.app.processEvents()
        at_140 = (card.height(), card.burn_btn.font().pixelSize())

        window.set_font_scale(100)
        for _ in range(6):
            self.app.processEvents()
        back = (card.height(), card.burn_btn.font().pixelSize())

        self.assertGreater(
            at_140[0], at_100[0],
            "the burn card is %d px at 140%% and %d px at 100%%: the scale does "
            "not reach it" % (at_140[0], at_100[0]))
        self.assertGreater(
            at_140[1], at_100[1],
            "the burn button's font is %d px at 140%% and %d px at 100%%"
            % (at_140[1], at_100[1]))
        self.assertEqual(
            back, at_100,
            "after 100%% -> 140%% -> 100%% the card is %r instead of %r: the "
            "height follows the first change and then goes stale" % (back, at_100))

    def test_the_burn_bar_is_one_height_in_both_languages_at_140_percent(self):
        """نفس الارتفاع في اللغتين عند 140% كمان، مش عند 100% بس.

        الاسم `one_height_in_both_languages` بيوعد بحاجة واحدة، والحارس كان
        بيقيسها عند المقاس اللي التست بيبني عليه بس. عند 140% الإنجليزي كان
        165 والعربي 177: الخطوة كانت بتتحسب على المقاس المطبّق بدل الأساس،
        فالتقريب بيحصل مرتين والناتج بيفرق 12 بكسل.
        """
        heights = {}
        for lang in ("en", "ar"):
            window = self.make(lang, queued=True)
            window.workspace._toggle_burn_panel(True)
            window.set_font_scale(140)
            for _ in range(6):
                self.app.processEvents()
            card = window.findChild(burnpanel.BurnSettings)
            self.assertIsNotNone(card, "%s: no burn card" % lang)
            heights[lang] = card.height()
        self.assertEqual(
            heights["en"], heights["ar"],
            "at 140%% the burn bar is %d px in English and %d px in Arabic: "
            "the property holds at 100%% and not at the scale people run"
            % (heights["en"], heights["ar"]))

