# -*- coding: utf-8 -*-
"""قايمة في `tools/test_timings.json` بتسمّي كل ملف مرة واحدة.

العيب: `_unmeasured` كانت 284 سطر و264 اسم - عشرين اسم مكتوبين مرتين. الشجرة
ما اتكسرتش لأن `tools/shard_plan.py` بيقارن مجموعات مش أطوال، وده بالظبط سبب
ما حدش شافها: العدّاد على الملف كان بيقول رقم، والرقم ما كانش بيقيس حاجة
واحدة. أي حد يعدّ الملف ويبني عليه - زي نقاش على عدد المدخلات - بيطلع برقم
مختلف، والاتنين صح.
"""
import json
import os
import sys
import unittest
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", "test_timings.json")


def repeated_names(document):
    """الأسماء اللي بتتكرر في أي قايمة في الملف، بالاسم وعدد مراته.

    القراءة واحدة ومكتوبة مرة: الحالة اللي بتقرا الملف الحقيقي والحالة اللي
    بتثبت إن القراءة شايفة تكرار لازم يعدّوا من نفس الدالة، وإلا بقوا فحصين
    ممكن يختلفوا - واللي الشجرة بتشغّله هو اللي بيتحمر، والتاني شهادة على
    نفسه بس.
    """
    repeats = {}
    for key, value in (document or {}).items():
        if not isinstance(value, list):
            continue
        counts = collections.Counter(value)
        doubled = {name: count for name, count in counts.items() if count > 1}
        if doubled:
            repeats[key] = doubled
    return repeats


class TheManifestCarriesEachNameOnce(unittest.TestCase):
    def document(self):
        with open(MANIFEST, encoding="utf-8") as handle:
            return json.load(handle)

    def test_no_list_in_the_manifest_repeats_a_name(self):
        repeats = repeated_names(self.document())
        self.assertFalse(repeats,
                         "a name appears more than once, so any count of this file "
                         "depends on whether you count rows or names: %r" % (repeats,))

    def test_the_reading_used_above_sees_a_duplicate(self):
        """الحارس على الحارس: نفس الدالة، على ملف فيه تكرار، لازم تشوفه.

        قبل كده الحالة دي كانت بتعيد العدّ بنفسها، فتعمية الدالة اللي فوق
        كانت بتسيب الشجرة خضرا - دليل على `Counter` مش على الحالة.
        """
        document = {"_unmeasured": ["tests/a.py", "tests/b.py", "tests/a.py"],
                    "_measured": ["tests/c.py"], "note": "not a list"}
        self.assertEqual(repeated_names(document), {"_unmeasured": {"tests/a.py": 2}},
                         "the reading the manifest case uses does not see a duplicate")


if __name__ == "__main__":
    unittest.main()
