# -*- coding: utf-8 -*-
"""الحزمة بتقول بتنزّل إيه وبأي شروط، في الواجهتين.

العيب: كلمة «رخصة» ما كانتش موجودة في `musicpack.py` ولا `strings.py` ولا
`lang.json`. الشخص بيدوس زرار بينزّل حزم وموديل من سيرفر شركة تانية، ومفيش سطر
واحد بيقول إيه اللي بينزل ولا مين اللي بيحدد شروطه.

اللي السطر بيقوله مقيس من المصدر: demucs رخصته MIT (README بتاع المستودع)،
وPyTorch رخصته BSD-3-Clause (ملف LICENSE)، والأوزان من سيرفر Meta - وشروطها
بتحددها Meta، مش إحنا.
"""
import io
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "subflow_qt"))


def strings_table():
    from strings import _TABLE
    return _TABLE


class ThePackSaysItsTerms(unittest.TestCase):
    def test_the_terms_line_exists_in_both_languages(self):
        table = strings_table()
        self.assertIn("music_terms", table,
                      "the interface offers a download that installs packages and a model from "
                      "someone else's server, and says nothing about what it is or whose terms "
                      "apply to it")
        arabic, english = table["music_terms"]
        for word in ("MIT", "BSD-3-Clause", "htdemucs", "Meta"):
            self.assertIn(word, english, "the terms line does not name %s" % word)
        self.assertTrue(any("\u0600" <= ch <= "\u06ff" for ch in arabic),
                        "the terms line is not translated")
        for word in ("MIT", "BSD-3-Clause", "Meta"):
            self.assertIn(word, arabic, "the Arabic terms line does not name %s" % word)

    def test_both_interfaces_show_it(self):
        qt = io.open(os.path.join(ROOT, "subflow_qt", "pages_music.py"), encoding="utf-8").read()
        self.assertIn('tr("music_terms")', qt, "the Qt page never shows the terms line")
        tk = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
        # التك واجهة تانية: مفاتيحها هي النص الإنجليزي نفسه، مش اسم مفتاح.
        self.assertIn("demucs (MIT)", tk, "the Tk window never shows the terms line")
        lang = json.load(io.open(os.path.join(ROOT, "lang.json"), encoding="utf-8"))
        for code in ("ar", "en"):
            hits = [key for key in lang[code] if "demucs (MIT)" in key]
            self.assertTrue(hits, "lang.json has no %s entry for the terms line" % code)


if __name__ == "__main__":
    unittest.main(verbosity=2)
