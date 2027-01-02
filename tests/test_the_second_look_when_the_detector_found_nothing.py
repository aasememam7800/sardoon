# -*- coding: utf-8 -*-
"""مراجعة تانية لما الكاشف ما لقاش حاجة، والتراك فيه صوت.

العيب اللي الحالة دي بتحرسه اتقاس على ملف حقيقي: التفريغ الافتراضي رجّع
**صفر سطر وصفر حرف في 3.1 ثانية**، ونفس الملف بنفس الموديل وفلتر الصوت مقفول
رجّع **12 سطر و129 حرف في 13.0 ثانية**، عربي بثقة 0.949. يعني الكاشف ما لقاش
حاجة على ملف فيه كلام، والبرنامج قال للشخص إن الملف مالوش كلام.

المراجعة التانية بتشتغل مرة واحدة، وبشرطين مع بعض: الكاشف ما لقاش ولا سطر،
والتراك فيه طاقة. الشرط التاني مش مصنّف كلام/موسيقى - ده ممنوع بقصد: الضجة
بمبيد 0.2 بتقرا -28.2 dBFS، فوق أرضية الصمت، فالمراجعة بتشتغل عليها كمان،
واللي بيرجعه بيتعلَّم **غير مؤكد** بدل ما يتوثق.

الحالات بتشتغل على كاشف مزيّف، زي ما اتقرر: القرار كان إن الميكانيزم يتحرس في
الـCI بكاشف مزيّف، والملف الحقيقي يتقاس بالإيد ويتسمّى في `not_tested`.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import video_clean as vc  # noqa: E402


class Segment(object):
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text
        self.words = []
        self.no_speech_prob = 0.1
        self.avg_logprob = -0.2


class Info(object):
    def __init__(self, language="ar", duration=51.04):
        self.language = language
        self.language_probability = 0.949
        self.duration = duration
        self.duration_after_vad = 0


class StubModel(object):
    """كاشف بيرجّع اللي الحالة بتحدده، وبيسجّل كل نداء اتعمل عليه.

    النداء الأول في الميكانيزم ده هو المراجعة التانية: التفريغ الأول مش بيتعمل
    هنا، هو المولّد اللي بيتعمله peek. فالكاشف المزيّف بيعدّ النداءات اللي
    وصلته، وأول واحد بيرجّع اللي الحالة سمّته.
    """

    def __init__(self, second_pass):
        self.second_pass = list(second_pass)
        self.calls = []

    def transcribe(self, track, **kwargs):
        self.calls.append(dict(kwargs, track=track))
        return iter(self.second_pass), Info()


def second_look(model, found=(), has_energy=True):
    return vc.retry_when_the_detector_found_nothing(
        model, "track.wav", {"vad_filter": True, "language": None},
        iter(list(found)), has_energy)


class TheSecondLookTest(unittest.TestCase):

    def test_a_detector_that_found_nothing_on_a_track_with_audio_is_looked_at_again(self):
        model = StubModel([Segment(0.0, 2.0, "كلام عربي")])
        segments, info, second_pass = second_look(model)
        rows = list(segments)
        self.assertTrue(second_pass, "the second pass did not happen")
        self.assertEqual(1, len(rows), rows)
        self.assertEqual("كلام عربي", rows[0].text)
        self.assertEqual(1, len(model.calls), model.calls)
        self.assertFalse(model.calls[0].get("vad_filter"),
                         "the second pass ran with the voice filter still on: %s"
                         % model.calls[0])

    def test_the_second_look_happens_once_and_only_once(self):
        """المراجعة التانية ما بترجّعش مراجعة تالتة.

        لو الميكانيزم اتحط في حلقة، ملف الضجة كان هيفضل يتفرّغ لحد ما الموديل
        يطلع سطر، وده بالظبط اللي بيخلّي الملفات البطيئة تخلص بكلام مخترع.
        """
        model = StubModel([])
        second_look(model)
        self.assertEqual(1, len(model.calls),
                         "the detector was called %d times for one second look"
                         % len(model.calls))

    def test_a_detector_that_found_segments_is_never_looked_at_again(self):
        found = [Segment(0.0, 1.0, "first"), Segment(1.0, 2.0, "second")]
        model = StubModel([Segment(0.0, 9.0, "invented")])
        segments, info, second_pass = second_look(model, found=found)
        rows = list(segments)
        self.assertFalse(second_pass, "the second pass fired on a file with segments")
        self.assertEqual(0, len(model.calls))
        self.assertEqual(["first", "second"], [r.text for r in rows],
                         "the peek dropped or replaced the segments the detector found")

    def test_a_list_of_segments_is_not_duplicated_by_the_peek(self):
        """البيك بيرجّع السطر مكانه، ولو اللي وصّل قايمة مش مولّد.

        `next(iter(segments))` بيبني مكرر جديد كل مرة، فالسطر اللي اتقرا عشان
        نعرف كان بيرجع مرتين على قايمة. الإنتاج بيمرّر مولّد فالعيب مستتر،
        والحالة دي بتقيس الغياب مش القايمة بالظبط: أي إترابل بيوصل لازم يطلّع
        كل سطر مرة واحدة، فمولّد أو تايل أو قايمة كلهم بيتحرزوا بنفس السطر.
        """
        found = [Segment(0.0, 1.0, "first"), Segment(1.0, 2.0, "second")]
        model = StubModel([Segment(0.0, 9.0, "invented")])
        segments, info, second_pass = vc.retry_when_the_detector_found_nothing(
            model, "track.wav", {"vad_filter": True}, found, True)
        rows = list(segments)
        self.assertFalse(second_pass, "a file with segments got a second look")
        self.assertEqual(len(found), len(rows),
                         "the peek duplicated or dropped a segment: %r"
                         % [row.text for row in rows])
        self.assertEqual(sorted(row.text for row in found),
                         sorted(row.text for row in rows),
                         "the peek changed which segments came through: %r"
                         % [row.text for row in rows])

    def test_silence_is_not_looked_at_again(self):
        """تراك صامت مالهوش كلام يطلع، والمراجعة عليه بتخترع سطور.

        ده الشرط اللي بيمنع الموديل من إنه يحط كلام في ملف ساكت: 89 حرف طلعوا
        من ملف ضجة والفلتر مقفول - فالحالة دي بتقيس إن الصمت ما بيوصلش للمراجعة
        التانية أصلًا.
        """
        model = StubModel([Segment(0.0, 1.0, "invented")])
        segments, info, second_pass = second_look(model, has_energy=False)
        self.assertEqual([], list(segments))
        self.assertFalse(second_pass, "a silent track got a second pass")
        self.assertEqual(0, len(model.calls),
                         "the detector was called again on a silent track")


class TheEnergyFloorTest(unittest.TestCase):
    """الأرضية رقم اتقاس، والحالة بتقيسه على الأرقام اللي اتقاست.

    الأرضية اللي فوق أعلى محتوى حقيقي بتخلي الكلام يبان صمت، واللي تحت الصمت
    الرقمي بتخلي الصمت يبان طاقة - والاتنين بيرجّعوا المراجعة التانية في مكان
    غلط. الأرقام هنا هي اللي `SILENT_TRACK_DBFS` مكتوب عليها.
    """

    def test_the_floor_sits_between_digital_silence_and_everything_with_audio(self):
        measured = {"digital silence": -91.0, "pink noise, amplitude 0.2": -28.2,
                    "e2e/arabic-sample.mp3 decoded to mono 16 kHz": -27.7,
                    "a 440 Hz tone": -21.1, "the real file that found this": -13.0}
        quietest = max(level for level in measured.values() if level < -60)
        self.assertLess(quietest, vc.SILENT_TRACK_DBFS,
                        "digital silence (%.1f dBFS) reads as energy" % quietest)
        loudest = min(level for name, level in measured.items()
                      if name != "digital silence")
        self.assertGreater(loudest, vc.SILENT_TRACK_DBFS,
                           "content at %.1f dBFS reads as silence, so speech "
                           "would never get its second look" % loudest)

    def test_an_unmeasurable_track_is_not_reported_as_loud(self):
        """الغياب مش صفر: صفر dBFS هو أعلى صوت، واللي ما اتقاسش مالوش قيمة."""
        self.assertIsNone(vc.audio_mean_level_dbfs("/nonexistent/track.wav"),
                          "a track that could not be measured came back as a number")


if __name__ == "__main__":
    unittest.main()
