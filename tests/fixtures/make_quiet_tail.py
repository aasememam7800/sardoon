# -*- coding: utf-8 -*-
"""بيولّد ملف الصوت اللي بيقيس حالة «التفريغ وقف فوق جزء صامت».

ثانيتين نغمة، وبعدهم ٢٨ ثانية صمت رقمي: الطرف اللي بيقرر الفرع ده هو الذيل،
والـVAD لازم يقدر يقيسه ويلاقيه صامت. الملف بيتولّد مش بيتحفظ كباينري أعمى،
عشان أي حد يقدر يعيد بناءه ويشوف إنه فعلًا صامت.

    python3 tests/fixtures/make_quiet_tail.py tests/fixtures/quiet_tail_30s.wav
"""
import math
import struct
import sys
import wave

RATE = 8000
TONE_SECONDS = 2.0
TOTAL_SECONDS = 30.0
TONE_HZ = 440.0
AMPLITUDE = 12000


def build(path):
    tone_frames = int(RATE * TONE_SECONDS)
    total_frames = int(RATE * TOTAL_SECONDS)
    frames = bytearray()
    for index in range(tone_frames):
        sample = int(AMPLITUDE * math.sin(2.0 * math.pi * TONE_HZ * index / RATE))
        frames += struct.pack("<h", sample)
    frames += b"\x00\x00" * (total_frames - tone_frames)
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(bytes(frames))
    return path


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else "quiet_tail_30s.wav"))
