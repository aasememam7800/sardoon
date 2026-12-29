# -*- coding: utf-8 -*-
"""ملف خلص من غير حرق أو من غير ترجمة مش «تم»: العدّاد ما بيقولش نجاح على شغل ناقص.

العيب: `successes += 1` في `subflow_qt/worker.py` كان بيعدّ كل ملف ما رماش
استثناء، فملف حالته `done_without_burn` - الحرق متوقف، أو الحرق وقع، أو المستند
اللي جنب الملف مش قابل للتطبيق - كان بيتعدّ نجاح عادي في ملخّص الدفعة. الصف
جنبه بيقول السبب، فاللي بيقرا بيلاقي سطر بيقول «من غير حرق» ورقم فوق القايمة
بيقول «تم».

الحل: الحالة بتتقري مرة واحدة عند العدّ، والناقص ليه عدّاده. والحالتين
(`DONE_WITHOUT_*`) ليهم الحالتين هنا، عشان العدّاد الجديد ما يتكتبش في مسار
واحد بس.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import filestate  # noqa: E402
from test_one_file_one_state import _OneFileFixture  # noqa: E402


class APartialFileIsNotACountedSuccess(_OneFileFixture, unittest.TestCase):
    def totals_for(self, state):
        _done, _failed, totals = self.run_worker(
            {"return_value": {"srt": str(self.out / "input.srt"), "state": state,
                              "notes": [], "errors": []}})
        self.assertEqual(len(totals), 1, "the batch never reported a total")
        return totals[0]

    def test_each_partial_state_is_counted_as_partial_and_not_as_a_success(self):
        for state in filestate.PARTIAL:
            with self.subTest(state=state):
                cancelled, failures, successes, partials = self.totals_for(state)
                self.assertFalse(cancelled)
                self.assertEqual(0, failures, "%s was counted as a failure" % state)
                self.assertEqual(0, successes,
                                 "%s was counted as a success, so the count above the list "
                                 "claims work the run did not do" % state)
                self.assertEqual(1, partials, "%s was not counted as partial" % state)

    def test_a_file_that_finished_everything_is_a_success(self):
        cancelled, failures, successes, partials = self.totals_for(filestate.DONE)
        self.assertEqual((failures, successes, partials), (0, 1, 0))

    def test_a_file_whose_chain_broke_mid_way_is_partial_not_a_success(self):
        """السلسلة وقعت في النص: التفريغ موجود، فالحالة ناقصة مش فاشلة.

        مش عدّاد تاني: العدّاد واحد، والاستثناء اللي بيتلقط جوه الحلقة بيحط
        الحالة بس، والعدّاد الوحيد هو اللي بيقراها.
        """
        done, _failed, totals = self.run_worker({"side_effect": RuntimeError("the chain broke")})
        self.assertEqual(len(totals), 1, "the batch never reported a total")
        cancelled, failures, successes, partials = totals[0]
        self.assertEqual((failures, successes, partials), (0, 0, 1),
                         "a file whose chain broke mid-way was counted as a success")
        self.assertEqual(len(done), 1, "the file that did produce a transcript was not reported")
        self.assertEqual(done[0][4]["state"], filestate.DONE_WITHOUT_TRANSLATION_AND_BURN)
