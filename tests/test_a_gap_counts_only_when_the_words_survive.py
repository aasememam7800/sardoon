# -*- coding: utf-8 -*-
"""الفراغ بيتحسب كلام اتساب لما الكلمات تفضل كلام في تفريغ تاني.

العيب: الـVAD بيقول «فيه كلام» على جملة الموديل اخترعها فوق ضجة، فالحكم
بيوقف الملف ويقول «فيه كلام في الفراغ ما اتفرّغش» - وكلام الموديل مش كلام
الشخص. الإشارة اللي الموديل ما بيقدرش يزوّرها هي التكرار: الكلام الحقيقي
بيرجع بنفس الكلمات لما يتفك تاني بشرط مختلف، والمخترع بيرجع بكلام تاني.

الحالتين هنا لازم يكونوا مع بعض: فراغ فيه كلام حقيقي لازم يتحسب (القاعدة
بتشتغل)، وفراغ فيه ضجة لازم ما يتحسبش (القاعدة ما بتولّدش ثقوب). حالة
واحدة بس من الاتنين بتعدّي على قاعدة معطّلة.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import qc  # noqa: E402


class Segment(object):
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text


class Model(object):
    """موديل بيرجّع قايمة تفريغ لكل نداء، بالترتيب."""

    def __init__(self, rounds):
        self.rounds = list(rounds)
        self.calls = []

    def transcribe(self, clip, **kwargs):
        self.calls.append(dict(kwargs))
        segments = self.rounds.pop(0) if self.rounds else []
        return segments, type("Info", (), {"duration": 3.0})()


def speech(seconds=2.5, text="كلام حقيقي في الفراغ"):
    return [Segment(0.0, seconds, text)]


class AGapCountsOnlyWhenTheWordsSurvive(unittest.TestCase):
    def measure(self, model):
        made = qc.slice_audio
        qc.slice_audio = lambda path, start, end, ffmpeg=None: ("/tmp/gap-folder", "/tmp/gap.wav")
        self.addCleanup(setattr, qc, "slice_audio", made)
        removed = []
        real_remove = qc.remove_slice_folder
        qc.remove_slice_folder = lambda folder: removed.append(folder)
        self.addCleanup(setattr, qc, "remove_slice_folder", real_remove)
        try:
            return qc.model_speech_seconds(model, "/tmp/file.wav", 25.3, 28.6, ffmpeg="ffmpeg")
        finally:
            qc.slice_audio = made
            qc.remove_slice_folder = real_remove

    def test_a_gap_of_real_speech_still_counts(self):
        """الكلام اللي بيرجع بنفس الكلمات: الفراغ بيتحسب، والقاعدة بتشتغل."""
        model = Model([speech(), speech()])
        self.assertAlmostEqual(self.measure(model), 2.5, places=3)
        self.assertEqual(len(model.calls), 2,
                         "the gap was not decoded a second time: %r" % (model.calls,))

    def test_a_gap_of_noise_does_not_count(self):
        """الكلام اللي بيتغير في التفريغ التاني: ضجة، والفراغ ما بيتحسبش."""
        model = Model([speech(text="هناك خطأة خطأة"), speech(text="لا لا لا")])
        self.assertEqual(self.measure(model), 0.0)

    def test_the_second_decode_asks_a_different_condition(self):
        """التفريغ التاني لازم يكون بشرط مختلف، وإلا التكرار مش دليل."""
        model = Model([speech(), speech()])
        self.measure(model)
        first, second = model.calls[0], model.calls[1]
        self.assertNotEqual(first, second,
                            "the two decodes asked the same question, so agreement "
                            "proves nothing: %r" % (first,))

    def test_a_second_decode_that_fails_leaves_the_measurement_alone(self):
        """«ما اتقاسش» مش «مخترع»: فشل التفريغ التاني ما بيصفّرش الكلام."""
        class Broken(Model):
            def transcribe(self, clip, **kwargs):
                self.calls.append(dict(kwargs))
                if len(self.calls) > 1:
                    raise RuntimeError("the model died")
                return speech(), type("Info", (), {"duration": 3.0})()
        self.assertAlmostEqual(self.measure(Broken([None])), 2.5, places=3)


if __name__ == "__main__":
    unittest.main()
