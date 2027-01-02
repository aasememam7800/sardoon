"""تمريرة جودة القراءة على الترجمة.

بتشتغل بعد التفريغ وبعد الترجمة، ورا مفتاح تشغيل (settings["reading_pass"]).
الافتراضي إنها مقفولة، والسلوك القديم هو اللي بيحصل.

اللي بتعمله:
  - كارت أطول من ٧ ثواني بيتقسّم على كروت، لو النص يقبل التقسيم.
  - كارت أطول من سطرين بيتقسّم عند الترقيم الأول، وإلا عند أقرب مسافة.
  - سرعة قراءة عالية بتتعالج بتمديد وقت الكارت في الفراغ اللي بعده.
  - مفيش تراكب في التوقيتات (subtitles.fix_timings).
  - تقرير CSV لكل كارت: المدة، الحروف، سرعة القراءة، السطور، اللي اتعمل.

الوحدة دي مش بتلمس أي ملف من برّه: بتاخد سطور وبترجّع سطور.
"""

import csv
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading

from atomic_write import atomic_write

import subtitles


def find_tool(name):
    """مسار أداة (ffmpeg/ffprobe) زي ما في video_clean، من غير استيراد الواجهة."""
    try:
        import video_clean
        return video_clean.tool_path(name)
    except Exception:
        return None


def log_exception(note):
    try:
        import video_clean
        video_clean.log_exception(note)
    except Exception:
        pass


# التلاتة اللي التخطيط بيفرضها (عدد السطور، عرض السطر، سرعة القراءة) مالهاش
# قيمة افتراضية هنا: بتتيجي من subtitles.CaptionLayout عشان التقرير ده والفحص
# والتنسيق ما يبقاش عندهم رقمين لنفس الحاجة.
DEFAULTS = {
    "max_seconds": 7.0,
    "max_lines": None,     # من CaptionLayout
    "min_seconds": None,   # من subtitles.limits_for
    "max_chars": None,     # من CaptionLayout
    "cps": None,           # من CaptionLayout
}

# الترقيم اللي ينفع بعده قطع، والترقيم اللي مينفعش يبدأ بيه سطر
SPLIT_AFTER = "،؛:.!?؟…,、。，．！？"
NEVER_START = "،؛:.!?؟…,、。，．！？)]}»”\"'"

GAP = 0.04          # أقل فراغ بين كارتين
MIN_CARD = 0.2      # أقل مدة كارت مقبولة


# ---------- الموديل حسب اللغة ----------

# اللغات اللي الـsmall فيها أضعف من إنها تطلّع ترجمة مفهومة، فبنرشّح medium.
MODEL_FOR_LANGUAGE = {"ar": "medium", "he": "medium", "fa": "medium", "ur": "medium",
                      "hi": "medium", "ja": "medium", "ko": "medium", "zh": "medium",
                      "th": "medium", "vi": "medium"}


def model_for_language(language, current="small", cached=None):
    """الموديل المناسب للغة — من غير ما نغيّر اختيار المستخدم الصريح.

    بيرجّع current زي ما هو لو اللغة مش معروفة، أو لو المستخدم مختار موديل غير
    small (اختياره يحترم). الترقية بتحصل بس لو الموديل الأنسب موجود على الجهاز
    (cached)، عشان مفيش تنزيل مفاجئ ولا بطء مفاجئ.
    """
    code = str(language or "").strip().lower()
    if not code or code == "auto":
        return current
    if str(current) != "small":
        return current
    wanted = MODEL_FOR_LANGUAGE.get(code)
    if not wanted:
        return current
    if cached is not None and not cached(wanted):
        return current
    return wanted


def limits(family, overrides=None):
    """حدود القراءة للعائلة اللغوية، مع إمكانية تغييرها من الإعدادات."""
    info = subtitles.limits_for(family)
    layout = subtitles.layout_for(family)
    out = {
        "max_seconds": float(DEFAULTS["max_seconds"]),
        "max_lines": int(layout.max_lines),
        "min_seconds": float(info.get("min_seconds") or 0.8),
        "max_chars": int(layout.max_chars),
        "cps": float(layout.cps),
    }
    for key, value in (overrides or {}).items():
        if key in out and value not in (None, ""):
            try:
                out[key] = type(out[key])(value)
            except (TypeError, ValueError):
                pass
    out["max_seconds"] = max(1.0, out["max_seconds"])
    out["max_lines"] = max(1, out["max_lines"])
    out["max_chars"] = max(8, out["max_chars"])
    out["cps"] = max(5.0, out["cps"])
    out["min_seconds"] = max(0.3, out["min_seconds"])
    return out


def _cut_point(text, limit):
    """مكان القطع: بعد ترقيم لو فيه، وإلا عند مسافة، وإلا عند الحد.

    الحد بيتقاس باللي بيتقري، والمكان اللي بنقصّ عنده خام. التحويل بينهم من
    `subtitles.raw_index_for_readable`، وإلا القطع بيعدّ الحروف ويقصّ الخام
    فبيقطع بلوك ASS نصّه في سطر ونصّه في التاني.
    """
    end = subtitles.raw_index_for_readable(text, limit)
    # الترقيم والمسافة بيتدوّروا في الأماكن اللي القارئ شايفها بس: الفاصلة اللي
    # جوه `{\pos(10,20)}` مش مكان ينفع القطع عنده.
    for position in reversed(subtitles.readable_positions(text[:end])):
        if position == 0:
            continue
        if text[position] in SPLIT_AFTER:
            return position + 1
    for position in reversed(subtitles.readable_positions(text[:end])):
        if position > 0 and text[position] == " ":
            return position
    return end


def _split_text(text, limit):
    """بيقسم نص لأجزاء كل واحد ≤ limit حرف، وبيفضّل الترقيم."""
    value = subtitles.clean_text(text)
    limit = max(8, int(limit))
    pieces = []
    while subtitles.text_length(value) > limit:
        cut = _cut_point(value, limit)
        piece = value[:cut].strip()
        value = value[cut:].strip()
        if not piece:
            break
        # مينفعش الجزء يبدأ بترقيم
        while value and value[0] in NEVER_START:
            piece += value[0]
            value = value[1:].strip()
        pieces.append(piece)
    if value:
        pieces.append(value)
    return pieces or ([subtitles.clean_text(text)] if subtitles.clean_text(text) else [])


def _split_more(pieces, count, limit):
    """بيقسّم أكتر لحد ما نوصل لعدد الأجزاء المطلوب (أو مايبقاش فيه مكان للقطع)."""
    pieces = list(pieces)
    guard = 0
    while len(pieces) < count and guard < 20:
        guard += 1
        index = max(range(len(pieces)), key=lambda i: subtitles.text_length(pieces[i]))
        piece = pieces[index]
        if subtitles.text_length(piece) < 2:
            break
        half = max(1, subtitles.text_length(piece) // 2)
        parts = _split_text(piece, half)
        if len(parts) < 2:
            break
        pieces[index:index + 1] = parts
    # أي جزء لسه أطول من الحد بيتقسم تاني
    final = []
    for piece in pieces:
        final.extend(_split_text(piece, limit))
    return final


def _merge_to(pieces, count):
    """بيدمج الأجزاء المتجاورة لحد ما يوصل للعدد المطلوب (وقت مش كفاية للتقسيم)."""
    pieces = list(pieces)
    count = max(1, int(count))
    while len(pieces) > count and len(pieces) > 1:
        # بنلمّ أقصر جزء في اللي جنبه
        shortest = min(range(len(pieces)), key=lambda i: subtitles.text_length(pieces[i]))
        if shortest == 0:
            neighbour = 1
        elif shortest == len(pieces) - 1:
            neighbour = shortest - 1
        else:
            neighbour = shortest - 1 if (subtitles.text_length(pieces[shortest - 1])
                                          <= subtitles.text_length(pieces[shortest + 1])) else shortest + 1
        first, second = sorted((shortest, neighbour))
        joined = (pieces[first] + " " + pieces[second]).strip()
        pieces[first:second + 1] = [joined]
    return pieces


def _allocate(start, end, pieces, info):
    """بيوزّع الوقت على الأجزاء بنسبة الحروف، مع حد أدنى لكل كارت.

    الوقت **ما بيتمدّدش** بره نهاية الكارت الأصلي: التمديد كان بيخلي آخر جزء
    يخلص بعد بداية الكارت اللي بعده، وfix_timings يقصّره، فالكلام يختفي قبل ما
    يتقال. لو الوقت مش كفاية للحد الأدنى، بنوزّع اللي موجود بالتساوي.
    """
    count = max(1, len(pieces))
    minimum = info["min_seconds"]
    available = max(MIN_CARD, float(end) - float(start))
    # كارت واحد قصير: ينفع نمدّ وقته في الفراغ اللي بعده (de facto minimum duration).
    # لكن كارت اتقسّم: التمديد بيخلي آخر جزء يخلص بعد بداية اللي بعده، فيتقصّ
    # ويفضل جزء من الكلام مخفي — فبنقف عند الوقت الأصلي.
    duration = max(available, minimum) if count == 1 else available
    lengths = [max(1, subtitles.text_length(piece)) for piece in pieces]
    total = float(sum(lengths)) or 1.0
    spans = [duration * length / total for length in lengths]
    short = [i for i, span in enumerate(spans) if span < minimum]
    if short:
        others = [i for i in range(count) if i not in short]
        free = max(0.0, duration - minimum * len(short))
        other_total = float(sum(lengths[i] for i in others)) or 1.0
        for i in others:
            spans[i] = max(minimum, free * lengths[i] / other_total)
        for i in short:
            spans[i] = minimum
    spans = [max(MIN_CARD, min(info["max_seconds"], span)) for span in spans]
    total = sum(spans)
    if total > duration:
        # مفيش وقت يكفي الحد الأدنى: بنوزّع الوقت الحقيقي بالتساوي بدل ما نمدّد
        share = duration / float(count)
        spans = [max(MIN_CARD, min(info["max_seconds"], share)) for _ in spans]
    out = []
    cursor = float(start)
    for span in spans:
        out.append((cursor, cursor + span))
        cursor += span
    return out


def _plan(start, end, text, info):
    """بيرجّع ([(بداية, نهاية, نص)], [مشاكل]) لكارت واحد."""
    value = subtitles.clean_text(text)
    if not value:
        return [], ["empty"]
    problems = []
    duration = max(0.0, float(end) - float(start))
    limit = info["max_chars"] * info["max_lines"]
    length = subtitles.text_length(value)
    if duration > info["max_seconds"] + 0.001:
        problems.append("long")
    if duration < info["min_seconds"]:
        problems.append("short")
    if length / max(duration, 0.01) > info["cps"]:
        problems.append("fast")
    if length > limit:
        problems.append("too_long_text")

    pieces = _split_text(value, limit)
    want = int(math.ceil(duration / info["max_seconds"])) if duration > info["max_seconds"] else 1
    # أكتر من كده مفيش وقت يدّي كل جزء الحد الأدنى، فالتقسيم بيبقى ضرر مش فايدة
    room = max(1, int(duration / info["min_seconds"])) if duration >= info["min_seconds"] else 1
    want = max(1, min(want, room))
    if want > len(pieces):
        pieces = _split_more(pieces, want, limit)
    if len(pieces) > room:
        pieces = _merge_to(pieces, room)
    if length / max(duration, 0.01) > info["cps"] and duration >= info["min_seconds"] * 2:
        # سريع: التقسيم بيساعد بس لو فيه وقت كفاية لكل جزء
        pieces = _split_more(pieces, len(pieces) + 1, limit)

    spans = _allocate(start, end, pieces, info)
    out = []
    for (piece_start, piece_end), piece in zip(spans, pieces):
        out.append((piece_start, piece_end, piece))
    return out, problems


def _wrap(piece, family, info):
    wrapped = subtitles.wrap_forced(piece, family, info["max_chars"], info["max_lines"])
    return wrapped or piece


def fix(rows, family="arabic", overrides=None):
    """بيصلّح السطور ويرجّع (السطور الجديدة, التقرير).

    التقرير: قاموس لكل كارت نهائي فيه اللي كان واللي اتعمل.
    """
    info = limits(family, overrides)
    out = []
    report = []
    for index, row in enumerate(rows or []):
        start = max(0.0, float(row[0]))
        end = max(start + MIN_CARD, float(row[1]))
        original = str(row[2] or "")
        pieces, problems = _plan(start, end, original, info)
        if not pieces:
            report.append({"index": index, "start": round(start, 3), "end": round(end, 3),
                           "duration": round(end - start, 3), "chars": 0, "cps": 0.0,
                           "lines": 0, "action": "dropped", "problems": " ".join(problems)})
            continue
        action = "kept"
        if len(pieces) > 1:
            action = "split"
        elif problems:
            action = "kept" if "long" in problems else "fixed"
        for number, (piece_start, piece_end, piece_text) in enumerate(pieces):
            wrapped = _wrap(piece_text, family, info)
            length = subtitles.text_length(wrapped)
            duration = max(0.01, piece_end - piece_start)
            lines = wrapped.count("\n") + 1 if wrapped else 0
            row_action = action if number == 0 else "split"
            if lines > info["max_lines"]:
                problems_note = (problems + ["lines"])
            else:
                problems_note = problems
            report.append({
                "index": index,
                "start": round(piece_start, 3),
                "end": round(piece_end, 3),
                "duration": round(duration, 3),
                "chars": length,
                "cps": round(length / duration, 1),
                "lines": lines,
                "action": row_action,
                "problems": " ".join(sorted(set(problems_note))),
            })
            out.append([round(piece_start, 3), round(piece_end, 3), wrapped])
    out = subtitles.fix_timings(out)
    # التقرير لازم يوصف التوقيتات النهائية بعد منع التراكب، مش اللي قبلها
    final = iter(out)
    for row in report:
        if row.get("action") == "dropped":
            continue
        card = next(final, None)
        if card is None:
            break
        duration = max(0.01, float(card[1]) - float(card[0]))
        row["start"] = round(float(card[0]), 3)
        row["end"] = round(float(card[1]), 3)
        row["duration"] = round(duration, 3)
        row["cps"] = round(row["chars"] / duration, 1)
    return out, report


def check(rows, family="arabic", overrides=None):
    """التقرير بس، من غير ما يغيّر حاجة."""
    return fix(rows, family, overrides)[1]


def stats(report):
    """ملخّص سريع للتقرير: كام كارت، وكام واحد اتغيّر، وكام مشكلة."""
    counts = {"cards": len(report), "split": 0, "fixed": 0, "kept": 0, "dropped": 0,
              "fast": 0, "long": 0, "lines": 0, "too_long_text": 0}
    for row in report or []:
        action = row.get("action") or "kept"
        counts[action] = counts.get(action, 0) + 1
        for problem in str(row.get("problems") or "").split():
            counts[problem] = counts.get(problem, 0) + 1
    counts["changed"] = counts.get("split", 0) + counts.get("fixed", 0) + counts.get("dropped", 0)
    return counts


FIELDS = ["index", "start", "end", "duration", "chars", "cps", "lines", "action", "problems"]


def write_report(path, report):
    """تقرير CSV (UTF-8 مع BOM عشان Excel يفتح العربي صح)."""
    with atomic_write(path, encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(FIELDS)
        for row in report or []:
            writer.writerow([row.get(field, "") for field in FIELDS])
    return path


# ---------- ثقة التفريغ (إشارات faster-whisper الحقيقية) ----------
# لا نسبة مئوية مخترعة: avg_logprob رقم لوغاريتمي، و«يحتاج مراجعة» حكم
# بعتبات Whisper الافتراضية المعروفة، تُعايَر لاحقًا على مجموعة القياس الذهبية.

CONFIDENCE_THRESHOLDS = {
    "avg_logprob": -1.0,        # أقل من كده = ثقة ضعيفة
    "no_speech_prob": 0.6,      # أعلى من كده = غالبًا صمت/هلوسة
    "compression_ratio": 2.4,   # أعلى من كده = تكرار/حلقة
}


def _finite_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def confidence_signal(segment):
    """يستخرج إشارات الثقة من segment بتاع faster-whisper (أو dict).

    أي إشارة ناقصة أو غير رقمية بترجع None، مش صفر مخترع.
    """
    def get(name):
        if isinstance(segment, dict):
            return segment.get(name)
        return getattr(segment, name, None)
    return {
        "avg_logprob": _finite_float(get("avg_logprob")),
        "no_speech_prob": _finite_float(get("no_speech_prob")),
        "compression_ratio": _finite_float(get("compression_ratio")),
    }


def is_likely_non_speech(signal):
    """Use both Whisper signals; preserve uncertain or missing evidence.

    Whisper lets high no_speech_prob through when avg_logprob is above -1.
    Close part of that gap without treating poor decoding alone as silence.
    These are decoder-window signals, not independent per-word probabilities.
    """
    no_speech = _finite_float(signal.get("no_speech_prob"))
    logprob = _finite_float(signal.get("avg_logprob"))
    return (no_speech is not None and 0.60 < no_speech <= 1.0
            and logprob is not None and logprob <= -0.80)


def needs_original_voice_check(signal):
    """An ambiguous cue on processed audio needs independent voice activity."""
    no_speech = _finite_float(signal.get("no_speech_prob"))
    logprob = _finite_float(signal.get("avg_logprob"))
    return (no_speech is not None and no_speech <= 1.0
            and (no_speech >= 0.45 or
                 (no_speech >= 0.35 and logprob is not None and logprob <= -0.80)))


def needs_review(signal, thresholds=None):
    """True لو أي إشارة موجودة عدّت عتبتها. الغائب لا يُعلَّم."""
    limits = dict(CONFIDENCE_THRESHOLDS)
    limits.update(thresholds or {})
    signal = signal or {}
    avg = _finite_float(signal.get("avg_logprob"))
    if avg is not None and avg < limits["avg_logprob"]:
        return True
    no_speech = _finite_float(signal.get("no_speech_prob"))
    if no_speech is not None and no_speech > limits["no_speech_prob"]:
        return True
    compression = _finite_float(signal.get("compression_ratio"))
    if compression is not None and compression > limits["compression_ratio"]:
        return True
    return False


_NO_DEFAULT = object()


def align_signals(rows, kept_rows, signals, default=_NO_DEFAULT):
    """يحاذي الإشارات بعد حذف سطور (drop_repetitions) بمطابقة تسلسلية.

    kept_rows نسخ مرتبة من جزء من rows، فالمطابقة بالترتيب آمنة حتى مع
    سطور متطابقة متكررة. أي سطر محفوظ بلا مقابل ياخد إشارة فارغة - أو
    `default` لو اتحدد، وده اللي لغات السطور بتستخدمه.
    """
    signals = list(signals or [])
    out = []
    cursor = 0
    rows = list(rows or [])
    for kept in kept_rows or []:
        found = None
        while cursor < len(rows):
            row = rows[cursor]
            cursor += 1
            if (float(row[0]) == float(kept[0]) and float(row[1]) == float(kept[1])
                    and str(row[2]) == str(kept[2])):
                found = cursor - 1
                break
        if found is not None and found < len(signals):
            out.append(signals[found])
        else:
            out.append(confidence_signal(None) if default is _NO_DEFAULT else default)
    return out


def flat_confidence(entries, minimum=3):
    """هل الموديل كتب نفس الثقة على كل سطر؟

    ده توقيع الهلوسة مش توقيع الثقة: سبع جمل مختلفة بنفس `avg_logprob` ونفس
    `no_speech_prob` بالظبط مش سبع قياسات، ده تفريغ واحد اتكرر. الملف اللي
    فيه كده بيطلع لشخص سطورًا واثقة على ضجة، والسطور الغلط مش زي السطور
    الناقصة - الناقصة باينة، والغلط بيبان خلص.
    """
    measured = [entry for entry in entries or []
                if entry.get("measured")
                and entry.get("avg_logprob") is not None
                and entry.get("no_speech_prob") is not None]
    if len(measured) < minimum:
        return False
    pairs = {(entry["avg_logprob"], entry["no_speech_prob"]) for entry in measured}
    return len(pairs) == 1


def confidence_report(rows, signals, languages=None):
    """تقرير جانبي: كل سطر بإشاراته وحكم المراجعة، وملخص بلا نسب مخترعة.

    اللغة بتتكتب مع السطر لما تكون معروفة: الترجمة بعدين بتترجم كل سطر من
    لغته، والـSRT نفسه مش بيحمل لغة، فالمكان الطبيعي ليها هو التقرير اللي
    جنبه.
    """
    entries = []
    flagged = 0
    unmeasured = 0
    for index, row in enumerate(rows or []):
        signal = signals[index] if signals and index < len(signals) else None
        # الصف اللي إشاراته مش موجودة مش صف سليم: القياس ما حصلش. قبل كده كان
        # `None` هنا بيتحسب {} فيعدّي «مش محتاج مراجعة»، والتقرير كان بيقول
        # «كله تمام» عن سطور محدش قاسها - وكمان `signal.get` على None كان
        # بيرمي، فالاستثناء اللي حوالين التقرير كان بيمنع الملف كله.
        measured = isinstance(signal, dict)
        review = needs_review(signal) if measured else None
        flagged += 1 if review else 0
        unmeasured += 0 if measured else 1
        entries.append({
            "index": index,
            "start": round(float(row[0]), 3),
            "end": round(float(row[1]), 3),
            "measured": measured,
            "avg_logprob": signal.get("avg_logprob") if measured else None,
            "no_speech_prob": signal.get("no_speech_prob") if measured else None,
            "compression_ratio": signal.get("compression_ratio") if measured else None,
            "needs_review": review,
            "language": (languages[index] if languages and index < len(languages) else ""),
        })
    total = len(entries)
    return {
        "version": 1,
        "thresholds": dict(CONFIDENCE_THRESHOLDS),
        "total": total,
        "unmeasured": unmeasured,
        "needs_review": flagged,
        "needs_review_ratio": round(flagged / total, 4) if total else 0.0,
        # التوقيع بيتكتب في التقرير، ومش بيتحوّل لحكم على السطور: الحكم
        # على السطر عتبات Whisper، وده سؤال عن التفريغ كله - والاتنين
        # بيتقروا في مكان واحد.
        "flat_confidence": flat_confidence(entries),
        "segments": entries,
    }


def speech_seconds(path, start=0.0, end=None, noise="-30dB", min_silence=0.4, ffmpeg=None):
    """ثواني الكلام في نطاق زمني: بنقيس اللي مش صامت بـffmpeg silencedetect.

    ده كشف طاقة زي باقي الفحوص، مش VAD بموديل: الموسيقى والتصفيق بيتحسبوا
    صوت. عشان كده العتبة 3 ثواني كلام في الفراغ، والغرض إننا نمسك «سايب
    نص الملف من غير تفريغ» مش نرفض ذيل فيه موسيقى.
    """
    exe = ffmpeg or find_tool("ffmpeg")
    if not exe or not path:
        return None
    try:
        total = float(end) - float(start)
    except (TypeError, ValueError):
        return None
    if total <= 0:
        return 0.0
    command = [exe, "-hide_banner", "-nostats", "-ss", "%.3f" % float(start),
               "-t", "%.3f" % total, "-i", str(path),
               "-af", "silencedetect=noise=%s:d=%s" % (noise, min_silence),
               "-f", "null", "-"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        log_exception("measuring the speech in a gap failed")
        return None
    silent = 0.0
    open_at = None
    for line in (result.stderr or "").splitlines():
        if "silence_start:" in line:
            try:
                open_at = float(line.split("silence_start:")[1].strip().split()[0])
            except (IndexError, ValueError):
                open_at = None
        elif "silence_end:" in line:
            try:
                closed = float(line.split("silence_end:")[1].strip().split()[0])
            except (IndexError, ValueError):
                continue
            if open_at is not None:
                silent += max(0.0, closed - open_at)
                open_at = None
    if open_at is not None:
        silent += max(0.0, total - open_at)
    return max(0.0, total - silent)


class SliceOwnershipError(RuntimeError):
    """طلب مسح مجلد مش من صنع slice_audio. بنرفض بصوت عالي مش بنسكت.

    تمرير المجلد في tuple بيخلّي غلطة النداء واضحة للقارئ؛ السجل هنا بيرفضها
    فعليًا: أي مجلد مش مسجّل عند slice_audio بيترفض بخطأ، والملفات اللي جوّه
    بتفضل زي ما هي.
    """


_OWNED_SLICES = set()
_OWNED_LOCK = threading.Lock()


def _ownership_key(folder):
    """مفتاح المقارنة: المسار الحقيقي، عشان symlink أو مسار نسبي ما يخدعش."""
    return os.path.normcase(os.path.realpath(os.path.abspath(str(folder))))


def register_slice_folder(folder):
    """تسجيل مجلد كمملوك لـslice_audio. بترجّع المفتاح المسجّل."""
    key = _ownership_key(folder)
    with _OWNED_LOCK:
        _OWNED_SLICES.add(key)
    return key


def remove_slice_folder(folder):
    """مسح مجلد عمله slice_audio. أي مجلد تاني بيترفض بخطأ.

    الشرط هنا مش على النداء، على الدالة نفسها: حتى لو النداء غلط، المسح
    بيحصل بعد ما السجل يصرّح، مش قبل.
    """
    key = _ownership_key(folder)
    with _OWNED_LOCK:
        owned = key in _OWNED_SLICES
    if not owned:
        raise SliceOwnershipError(
            "refusing to remove %r: slice_audio did not create it" % (folder,))
    shutil.rmtree(folder, ignore_errors=True)
    with _OWNED_LOCK:
        _OWNED_SLICES.discard(key)


def slice_audio(path, start, end, ffmpeg=None):
    """قص مقطع من الملف لملف مؤقت، عشان نشغّل الموديل على الجزء بس.

    بيرجّع (المجلد اللي عمله، الملف جوّاه) - الملكية جزء من النتيجة، مش
    اتفاق: اللي بياخد النتيجة بيمسح المجلد اللي رجع، مش أبو الملف اللي
    شافه في المسار. النسخة القديمة كانت بتمسح `os.path.dirname(clip)`،
    فأي حد بيرجّع مسار تاني (stub في اختبار، أو نداء تاني بكرة) كان بيخلي
    الدالة تمسح مجلد مش بتاعها.
    """
    exe = ffmpeg or find_tool("ffmpeg")
    if not exe:
        return None
    folder = tempfile.mkdtemp(prefix="subflow-slice-")
    register_slice_folder(folder)
    clip = os.path.join(folder, "slice.wav")
    command = [exe, "-y", "-loglevel", "error", "-ss", "%.3f" % start,
               "-t", "%.3f" % max(0.0, end - start), "-i", path,
               "-vn", "-ac", "1", "-ar", "16000", clip]
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=120,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        remove_slice_folder(folder)
        return None
    if done.returncode != 0 or not os.path.exists(clip):
        remove_slice_folder(folder)
        return None
    return folder, clip


# أرضية الكلام اللي الحكم بيستخدمها في الفراغات. الرقم ده هو نفسه الافتراضي
# في `transcription_completeness`، وقياس الذيل بيستخدمه هو كمان: كلام الموديل
# على ذيل أقصر من الأرضية مش دليل على كلام اتساب.
MIN_GAP_SPEECH_SECONDS = 3.0


def speech_seconds_in_clip(model, clip):
    """ثواني الكلام في مقطع جاهز، بحكم الـVAD بتاع الموديل نفسه.

    None معناها «ما اتقاسش»: مفيش موديل، أو الموديل فشل، أو الناتج مش أرقام.
    الصفر حقيقي: المقطع اتقاس ومفيهوش كلام.
    """
    if model is None or not clip:
        return None
    try:
        segments, _info = model.transcribe(
            clip, vad_filter=True, without_timestamps=True,
            condition_on_previous_text=False)
    except Exception:
        return None
    total = 0.0
    for segment in segments or []:
        try:
            total += max(0.0, float(segment.end) - float(segment.start))
        except (AttributeError, TypeError, ValueError):
            # سطر من غير وقت: القياس ناقص، فمش بنقول رقم.
            return None
    return total


def spoken_words(segments):
    """كلمات التفريغ، بترتيبها، من غير علامات الترقيم."""
    words = []
    for segment in segments or []:
        text = (getattr(segment, "text", "") or "").strip()
        for word in text.split():
            cleaned = "".join(ch for ch in word if ch.isalnum())
            if cleaned:
                words.append(cleaned)
    return words


def words_survive_a_second_decode(model, clip, first=None):
    """هل نفس الكلام بيرجع لما المقطع يتفك تاني بشرط مختلف؟

    الموديل بيكتب جملة واثقة على ضجة، والـVAD بيوافق عليها، فالحكم بيقول
    «فيه كلام اتساب» على كلام ما اتسابش. الإشارة الوحيدة اللي الموديل ما
    بيقدرش يزوّرها هي التكرار: الكلام الحقيقي بيرجع بنفس الكلمات، والمخترع
    لأ - لأنه مش بيقرا حاجة، هو بيخمّن من سياق مختلف.

    القيمة None معناها «ما اتقاسش» (الموديل فشل)، والصفر يعني «الكلمات
    اتغيرت» - والاتنين مختلفين عن بعض في القرار اللي فوق.
    """
    if model is None or not clip:
        return None
    if first is None:
        first = spoken_words(model.transcribe(
            clip, vad_filter=True, without_timestamps=True,
            condition_on_previous_text=False)[0])
    try:
        second = spoken_words(model.transcribe(
            clip, vad_filter=True, without_timestamps=True,
            condition_on_previous_text=True, temperature=0.4)[0])
    except Exception:
        return None
    if not first and not second:
        return None
    return 1 if first == second else 0


def model_speech_seconds(model, path, start, end, ffmpeg=None):
    """ثواني الكلام في نطاق زمني بحكم VAD الموديل نفسه، مش بكشف طاقة.

    كشف الطاقة بيحسب الموسيقى والتصفيق كلام، عشان كده مش بنعتمد عليه في
    process_one: بنقص الجزء ونشغّل عليه نفس الموديل بـvad_filter=True.
    None معناها «مش عارف» (مفيش ffmpeg أو الموديل فشل)، مش صفر.
    """
    if model is None or not path:
        return None
    made = slice_audio(path, start, end, ffmpeg=ffmpeg)
    if not made:
        return None
    folder, clip = made
    try:
        segments, _info = model.transcribe(
            clip, vad_filter=True, without_timestamps=True,
            condition_on_previous_text=False)
        total = 0.0
        for segment in segments or []:
            try:
                total += max(0.0, float(segment.end) - float(segment.start))
            except (AttributeError, TypeError, ValueError):
                continue
        if total <= 0:
            return total
        # الكلام اللي الموديل اخترعه مش كلام اتساب. القرار بيتاخد على
        # التكرار: نفس الكلمات في تفريغ تاني = كلام حقيقي. و«ما اتقاسش»
        # بيسيب الحكم زي ما هو - الشك مش دليل على إن الكلام موجود.
        stable = words_survive_a_second_decode(
            model, clip, first=spoken_words(segments))
        if stable == 0:
            return 0.0
        return total
    except Exception:
        return None
    finally:
        # المجلد اللي slice_audio رجّعه، مش أبو clip - والسجل هو اللي بيقرر:
        # أي مسار مش من صنع slice_audio بيترفض بخطأ بدل ما يتمسح في صمت.
        remove_slice_folder(folder)


# السماحية بتاعة نهاية الكارت بعد آخر كلمة عايشة في `subtitles`، لأنها هي
# اللي بتصلّح النهاية هنا وهي اللي بتقيس في `qc` - رقم واحد، مش اتنين.
HOLD_ALLOWANCE = subtitles.HOLD_ALLOWANCE


def spans_its_text_cannot_fill(rows, family=None, word_spans=None):
    """الكروت اللي مداها أطول من اللي نصّها يقدر يملاه، بسقف كارت واحد.

    المدى الطويل اللي جوّه كلمة واحدة مش مدى كلام: محاذاة الموديل جوّه قطعة
    VAD فضلت مفتوحة بتدّي الكلمة بداية ونهاية مش مكان الكلام. السقف هو أطول
    مدة ممكنة لكارت، فاللي يعدّي اللي النص محتاجه + السقف مش كلام.

    الكارت المرفوض نهايته بيتصلّح في subtitles، وده الفحص اللي بيقول إن حد
    لسه بيصدّر المدى الخام - ترجمة من SRT قديم، أو سطر جوّه المحرر.
    """
    info = subtitles.limits_for(family) if family else {}
    cap = float(subtitles.MAX_CUE_SECONDS)
    floor = float(info.get("min_seconds") or 0.9)
    cps = float(info.get("cps") or 20.0)
    out = []
    for index, (start, end, text) in enumerate(rows):
        span = float(end) - float(start)
        needed = max(floor, subtitles.text_length(text) / cps)
        words = None
        if word_spans is not None and index < len(word_spans):
            words = list(word_spans[index] or [])
        if words:
            # أوقات الكلمات هي الدليل لما تكون موجودة: الكارت مش المفروض يفضل
            # على الشاشة بعد آخر كلمة فيه أكتر من السماحية.
            last_word_end = max(float(_end) for _start, _end in words)
            if span > (last_word_end - float(start)) + HOLD_ALLOWANCE + 1e-6:
                out.append({"index": index, "start": float(start), "end": float(end),
                            "seconds": round(span, 3),
                            "needed": round(max(0.0, last_word_end - float(start)), 3),
                            "text": text, "why": "words_end_early"})
            continue
        if span > needed + cap + 1e-6:
            out.append({"index": index, "start": float(start), "end": float(end),
                        "seconds": round(span, 3), "needed": round(needed, 3),
                        "text": text, "why": "past_the_cap"})
    return out


class UnfillableSpan(RuntimeError):
    """كارت مداه أطول من اللي نصّه يقدر يملاه، والملف على وشك يتكتب.

    التصدير والحفظ بيسألوا قبل ما يكتبوا حاجة: الملف اللي بيخرج من البرنامج
    بيدّعي مدى نصّه نفسه بيكذّبه، وده اللي الشخص بيسلّمه لحد تاني. الرسالة
    بتتبني في طبقة الواجهة، لأن الترجمة مش هنا.
    """

    def __init__(self, cue, start, seconds, needed, action="export"):
        self.cue = cue
        self.start = start
        self.seconds = seconds
        self.needed = needed
        self.action = action
        RuntimeError.__init__(self, "cue %d at %.2f s" % (cue, start))


def refuse_unfillable_spans(rows, family=None, action="export"):
    """بيرمي UnfillableSpan لأول كارت مداه أطول من اللي نصّه يقدر يملاه.

    الفحص نفسه هو `spans_its_text_cannot_fill`، وده النداء اللي بيحوّله من
    تقرير لبوابة: التصدير والحفظ بينادوه قبل ما يكتبوا بايت واحد.

    واللي ما بيقررهوش هنا: الفرع التاني للفحص - الكارت اللي مداه جوّه السقف
    وكلامه لسه ما بيملاهوش - محتاج أوقات الكلمات، والتصدير ما بيوصلهوش أوقات
    كلمات، فالفحص هنا بيقرر الفرع اللي يتقرر من غيرها بس.
    """
    offenders = spans_its_text_cannot_fill(rows, family)
    if not offenders:
        return
    first = offenders[0]
    raise UnfillableSpan(int(first["index"]) + 1, float(first["start"]),
                         float(first.get("seconds") or 0.0),
                         float(first.get("needed") or 0.0), action=action)


def _gaps(rows, total):
    """الفراغات: قبل أول سطر، وبين كل سطر واللي بعده، وبعد آخر سطر.

    الأول كان بيبدأ من أول سطر، فملف سطوره بتبدأ عند ٣٠ ثانية وكلامه قبلهم
    مكانش بيتقاس خالص: الحكم بيطلع «سليم» والتغطية بتتكلم عن الذيل بس.
    """
    spans = []
    ordered = sorted([[float(r[0]), float(r[1])] for r in rows])
    if ordered and ordered[0][0] > 0:
        spans.append((0.0, ordered[0][0]))
    for index in range(len(ordered) - 1):
        gap = ordered[index + 1][0] - ordered[index][1]
        if gap > 0:
            spans.append((ordered[index][1], ordered[index + 1][0]))
    tail = total - ordered[-1][1]
    if tail > 0:
        spans.append((ordered[-1][1], total))
    return spans


# ---------- تقسيم الصوت لـwindows للتفريغ بلغة كل نافذة ----------

SEAM_SILENCE = 0.30      # أقصر صمت يصلح نقطة قطع: أقل من كده القطع بيقطع كلمة
SEAM_OVERLAP = 1.0       # تراكب القطع الاضطراري، عشان كلمة على الحد تتسمع كاملة
WINDOW_SECONDS = 30.0    # أطول نافذة لما مفيش صمت يصلح للقطع


def plan_windows(duration, silences=(), window=WINDOW_SECONDS, overlap=SEAM_OVERLAP):
    """نوافذ تغطي [0, duration) لتفريغ كل واحدة بلغتها.

    القطع عند منتصف صمت طويل بما يكفي، لأن الكلمة اللي في النص بتتقسم لو القطع
    جه فوقها. لو مفيش صمت يصلح (موسيقى، كلام متواصل، أو مفيش VAD)، القطع كل
    `window` ثانية بتراكب `overlap` ثانية: الكلمة اللي على الحد تتسمع كاملة في
    واحدة من النافذتين، والنافذة التانية بتتكرر وتتشال بعدين.

    الناتج [(start, end), ...] بترتيب الزمن، ومجموعهم يغطي الملف من غير فجوة.
    """
    try:
        total = float(duration or 0)
    except (TypeError, ValueError):
        total = 0.0
    if total <= 0:
        return []
    try:
        window = max(1.0, float(window))
    except (TypeError, ValueError):
        window = WINDOW_SECONDS
    try:
        overlap = max(0.0, min(float(overlap), window / 2.0))
    except (TypeError, ValueError):
        overlap = SEAM_OVERLAP
    cuts = []
    for span in silences or ():
        try:
            start, end = float(span[0]), float(span[1])
        except (TypeError, ValueError, IndexError):
            continue
        if end - start >= SEAM_SILENCE:
            cuts.append((start + end) / 2.0)
    cuts = sorted(cut for cut in cuts if 0.0 < cut < total)

    # القطع في صمت قريب من بداية النافذة بيعمل نافذة قصيرة بلا فايدة،
    # فنافذة أقل من خُمس الطول مش بتتقبل
    shortest = max(1.0, window * 0.2)
    windows = []
    start = 0.0
    while start < total - 1e-6:
        limit = start + window
        silent_cut = None
        # صمت قريب بعد الحد مسموح: نافذة 32 ثانية في صمت أحسن من قطع في نص كلمة
        reach = limit + window * 0.25
        for cut in cuts:
            if cut < start + shortest - 1e-6:
                continue
            if cut <= reach:
                silent_cut = cut
            else:
                break
        if silent_cut is not None:
            # القطع في صمت: مفيش كلمة على الحد، فمفيش داعي لتراكب
            windows.append((start, silent_cut))
            start = silent_cut
        elif limit >= total - 1e-6:
            windows.append((start, total))
            break
        else:
            # قطع اضطراري جوه الكلام: تراكب عشان الكلمة تتسمع في نافذة كاملة
            windows.append((start, min(total, limit + overlap)))
            start = limit
    return [(round(a, 3), round(b, 3)) for a, b in windows]


def _words(text):
    return str(text or "").split()


def seam_overlap_words(previous_text, next_text, limit=12):
    """كام كلمة في أول النافذة الجديدة هي تكرار لآخر النافذة اللي قبلها.

    التراكب الاضطراري معناه إن آخر كلمة في نافذة هي أول كلمة في اللي بعدها،
    والنص بيتكرر. المقارنة على الكلمات نفسها، مش على `condition_on_previous_text`
    اللي بيسيب القرار للمولّد.
    """
    tail = _words(previous_text)
    head = _words(next_text)
    if not tail or not head:
        return 0
    most = min(len(tail), len(head), max(0, int(limit)))
    for count in range(most, 0, -1):
        if [word.casefold() for word in tail[-count:]] == [word.casefold() for word in head[:count]]:
            return count
    return 0


def drop_seam_repeat(previous_text, next_text, limit=12):
    """نص النافذة الجديدة من غير الكلمات المكررة في أولها."""
    count = seam_overlap_words(previous_text, next_text, limit)
    if not count:
        return str(next_text or "")
    return " ".join(_words(next_text)[count:])


def cue_languages(srt_path):
    """(بداية السطر, لغته) من التقرير اللي جنب الترجمة.

    البدء هو اللي بيربط السطر بلغته، مش الترتيب: الـSRT ممكن يتعدّل أو
    تترتب سطوره، وربط بالترتيب بيدّي السطر الغلط لغة تانية في صمت.
    قائمة فاضية معناها مفيش لغات مسجلة (ملف قديم أو تفريغ بلغة واحدة).
    """
    if not srt_path:
        return []
    path = os.path.splitext(str(srt_path))[0] + ".confidence.json"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    segments = (data or {}).get("segments")
    if not isinstance(segments, list):
        return []
    pairs = []
    for entry in segments:
        if not isinstance(entry, dict):
            continue
        language = str(entry.get("language") or "")
        try:
            start = round(float(entry.get("start")), 3)
        except (TypeError, ValueError):
            continue
        pairs.append((start, language))
    pairs.sort()
    return pairs if any(language for _start, language in pairs) else []


def languages_for_rows(rows, pairs, tolerance=0.05):
    """لغة كل سطر بمطابقة بدايته مع التقرير، مش بترتيبه.

    السطر اللي مفيش له زوج في التقرير بياخد "" - والمستدعي بيرجع لمصدر
    التشغيل، مش لتخمين.
    """
    pairs = sorted(pairs or ())
    languages = []
    for row in rows or []:
        try:
            start = round(float(row[0]), 3)
        except (TypeError, ValueError, IndexError):
            languages.append("")
            continue
        language = ""
        for pair_start, pair_language in pairs:
            if abs(pair_start - start) <= tolerance:
                language = pair_language
                break
        languages.append(language)
    return languages


def completeness_for(srt_path):
    """حكم اكتمال التفريغ اللي المحرك كتبه جنب الترجمة.

    process_one بيكتب تقرير ثقة فيه "completeness" (verdict/last_end/duration/
    tail_gap). هنا بنقراه بس، ومش بنلمس المحرك. مفيش تقرير أو تقرير تالف =
    قاموس فاضي: مفيش حكم، وده مش خطأ. الواجهتين بيقروا من المكان ده عشان
    الحكم يبقى واحد في الاتنين.
    """
    if not srt_path:
        return {}
    path = os.path.splitext(str(srt_path))[0] + ".confidence.json"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    verdict = (data or {}).get("completeness") or {}
    return dict(verdict) if isinstance(verdict, dict) else {}


def output_fallbacks_for(srt_path):
    """الخطوات اللي مخرجها الإضافي فشل، من نفس تقرير الثقة.

    الملف الأساسي ممكن يكون خلص، والنسخة النضيفة أو نسخة الصوت مش موجودة.
    اللي بيقرا التقرير لازم يشوف النقص ده، وإلا الحالة بتقول «تم» عن ملف
    ناقص حاجة الشخص طلبها.
    """
    if not srt_path:
        return []
    path = os.path.splitext(str(srt_path))[0] + ".confidence.json"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    items = (data or {}).get("output_fallbacks") or []
    if not isinstance(items, list):
        return []
    return [str(item.get("step") or "") for item in items if isinstance(item, dict)]


def transcription_completeness(rows, duration, audio="",
                               min_speech=MIN_GAP_SPEECH_SECONDS,
                               model=None):
    """هل التفريغ غطّى الملف، أم توقف المولّد مبكرًا دون خطأ؟

    مقارنة آخر cue بمدة الوسائط وحدها لا تكفي للحكم القاطع: ذيل صامت أو
    موسيقى أو credits شرعي. لذلك ثلاث درجات محافظة، وكلها نسب من المدة:
    - truncated: مدة >= 10ث، وتغطية آخر cue < 50%، وذيل أطول من
      max(5ث، 50% من المدة).
    - suspect: ذيل أطول من max(5ث، 15% من المدة): يُحذَّر ولا يُفشَل.
    - unknown: لا مدة معروفة أو لا سطور؛ لا حكم مخترع.

    **ونسبة الذيل وحدها مش كفاية (قرار 29 ديسمبر):** الذيل الطويل نسبةً مش
    معناه إن آخر الملف مش موجود. الفرق بين «طويل» و«مقطوع» هو الصوت اللي بعد
    آخر سطر: لو فيه كلام فوق نفس أرضية الـ3.0 ثانية اللي الفراغات الداخلية
    بتتقاس بيها، الملف مقطوع وبيتوقف؛ ولو صامت، بينبّه وبيكمّل. الفراغ اللي في
    النص والفراغ اللي قبل أول سطر **بينبّهوا وبيكمّلوا** دايمًا - ملف ناقصه
    سطرين مش زي ملف مقطوع من آخره.

    العتبات كانت أرقامًا مطلقة (120ث و60ث و45ث)، وعلى ملف 40 ثانية ما كانتش
    تتحقق أبدًا: كليب 39.5 ثانية اتفرّغ منه سطر واحد عند 2.19 ثانية وطلع
    «سليم». الأرضية 5 ثواني هي اللي بتمنع ذيل صامت أو موسيقى من الإنذار.
    """
    try:
        total = float(duration or 0)
    except (TypeError, ValueError):
        total = 0.0
    rows = list(rows or [])
    if not rows or total <= 0:
        return {"verdict": "unknown", "duration": round(total, 3),
                "first_start": None, "last_end": None,
                "tail_gap": None, "coverage": None}
    first_start = min(float(row[0]) for row in rows)
    last_end = max(float(row[1]) for row in rows)
    tail_gap = max(0.0, total - last_end)
    coverage = min(1.0, last_end / total) if total else 0.0
    if total >= 10.0 and coverage < 0.5 and tail_gap > max(5.0, 0.5 * total):
        verdict = "truncated"
    elif tail_gap > max(5.0, 0.15 * total):
        verdict = "suspect"
    else:
        verdict = "ok"
    # الذيل بيتقاس على الصوت اللي بعده، والفراغات الداخلية بتنبّه بس. الحكم
    # اللي طالع من النسبة محفوظ في `ratio_verdict` عشان يبان الفرق بين «الذيل
    # طويل» و«الذيل مقطوع» في التقرير، ولأن الحكم بالنسبة هو اللي بيفضل لما
    # مفيش صوت يتقاس (VAD مش موجود، أو الذيل أقصر من الأرضية).
    ratio_verdict = verdict
    tail = (last_end, total) if total > last_end else None
    gaps_with_speech = []
    # اللي الموديل قال عليه «فيه كلام» بس. الطاقة بتحسب الموسيقى والتصفيق
    # كلام، فمش بتعمل ثقب - بتفضل تحذير `speech_gap` زي ما كان.
    gaps_with_model_speech = []
    speech_in_gaps = 0.0
    tail_speech = None
    gap_seconds_examined = 0.0
    gap_seconds_not_examined = 0.0
    # الفراغات اللي كان ممكن يكون فيها كلام وما اتقاسوش: مش قصيرة، ولسه
    # مفيش قياس عليها. دول اللي الحكم بيتقفل عليهم.
    gaps_unmeasured = []
    # اللي أقصر من الأرضية ما بيتقاسش أبدًا - لا دلوقتي ولا في أي وقت تاني -
    # فالوقت اللي فيه بيتحسب «ما اتفحصش» حتى لو مفيش صوت هنا.
    for start, end in _gaps(rows, total):
        if end - start < min_speech:
            gap_seconds_not_examined += end - start
    if audio:
        # VAD الموديل لما يكون موجود: كشف الطاقة بيحسب الموسيقى والنغمة كلام،
        # فلو الموديل مش قادر يشتغل بنسيب حكم النسبة زي ما هو بدل ما نلفّق
        # إنذار من الطاقة.
        if model is not None:
            def measure(start, end):
                return model_speech_seconds(model, audio, start, end)
        else:
            def measure(start, end):
                return speech_seconds(audio, start, end)
        for start, end in _gaps(rows, total):
            # الفراغات الأقصر من min_speech مش بتتقاس: مش ممكن يكون فيها سطر
            # كامل، وقياس كل فراغ صغير في ملف طويل معناه فحص VAD لكل سطر.
            # الوقت اللي فيها اتعدّ فوق، في «ما اتفحصش».
            if end - start < min_speech:
                continue
            spoken = measure(start, end)
            if spoken is None:
                # سؤال اتسأل وما اتجاوبش: الوقت ده ما اتفحصش، ومش دليل على حاجة.
                gap_seconds_not_examined += end - start
                if tail is None or abs(start - tail[0]) > 1e-6 or abs(end - tail[1]) > 1e-6:
                    # الذيل مش ثقب: هو اللي الحكم النسبي بيتكلم عنه، والتفريغ
                    # المنفصل للذيل هو اللي بيحكم عليه. الثقب هو الفراغ اللي
                    # بين سطرين، أو اللي قبل أول سطر.
                    gaps_unmeasured.append((start, end))
                continue
            spoken = max(0.0, float(spoken))
            gap_seconds_examined += end - start
            speech_in_gaps += spoken
            if tail is not None and abs(start - tail[0]) < 1e-6 and abs(end - tail[1]) < 1e-6:
                tail_speech = spoken
            elif spoken >= min_speech:
                # القياس بالموديل بس هو اللي بيقول «فيه كلام هنا». طاقة الصوت
                # بتحسب الموسيقى والتصفيق كلام - والكود نفسه بيقول في التعليق
                # تحت إن الموديل اللي ما بيشتغلش بيسيب حكم النسبة زي ما هو
                # بدل ما يلفّق إنذار من الطاقة. الطريق ده بيفضل تحذير
                # `speech_gap` زي ما كان، ومش بيبقى ثقب بـ`checked`: التحذير
                # بيتسجل من الطريقين، والثقب المقاس بيتسجل من الموديل بس.
                #
                # فراغ في النص أو قبل أول سطر: بينبّه وبيكمّل. الاسم في
                # التقرير بيقول إنه مش الذيل، عشان اللي بيقرا يعرف إن الملف
                # ما اتوقفش بسببه.
                gaps_with_speech.append((start, end, spoken))
                if model is not None:
                    gaps_with_model_speech.append((start, end, spoken))
    else:
        # مفيش صوت يتقاس خالص: كل فراغ طويل بما يكفي إنه يشيل سطر هو فراغ ما
        # اتفحصش، ومش دليل على إنه فاضي.
        for start, end in _gaps(rows, total):
            if end - start < min_speech:
                continue
            if tail is not None and abs(start - tail[0]) < 1e-6 and abs(end - tail[1]) < 1e-6:
                # الذيل بيتحكم عليه بالنسبة وبتفريغ الذيل، مش بقاعدة الثقب.
                continue
            gaps_unmeasured.append((start, end))
    # الثقب غير الذيل: كلام اتقاس في فراغ داخلي معناه كلام مش موجود في الملف.
    # الحكم كان بيطلع «سليم» عليه لأن النسبة بتشوف آخر سطر بس، والملف الناقص
    # من نصه كان بيتسلّم كامل. والفراغ اللي ما اتقاسش بيتقفل عليه كمان: الغياب
    # مش دليل على إن مفيش كلام، والحكم على ملف ما اتفحصش مش «سليم».
    hole = None
    if gaps_with_model_speech:
        widest = max(gaps_with_model_speech, key=lambda span: span[2])
        hole = {"start": round(widest[0], 3), "end": round(widest[1], 3),
                "seconds": round(widest[2], 3), "checked": True}
    elif gaps_unmeasured:
        first = gaps_unmeasured[0]
        hole = {"start": round(first[0], 3), "end": round(first[1], 3),
                "seconds": round(first[1] - first[0], 3), "checked": False}
    if hole is not None and verdict != "truncated":
        verdict = "hole"
    # الحكم بالنسبة بيتقال هنا وخلاص: مفيش تنزيل ومفيش ترقية من صوت الذيل.
    # قياس الطاقة مش بيفرّق الكلام عن الضجة، وأي قرار بيتبني عليه بيبقى قرارًا
    # على قياس مش على السؤال. اللي بيفرّق هو تفريغ الذيل نفسه، وده بيحصل عند
    # اللي نادى - مرة واحدة، وبعد ما الحكم بالنسبة يقول «مبتور».
    # `tail_speech_seconds` بيفضل في النتيجة كبيان عن اللي اتقاس، مش كحكم.
    # تغطية الكلام: الكلام اللي السطور بتقول إنها غطّته، مقابل الكلام اللي
    # لقيناه في الفراغات. الرقم القديم كان آخر سطر على المدة، فملف نص كلامه
    # مش متفرّغ كان بيطلع 100%. مفيش قياس للملف كله هنا: مدة السطور هي الكلام
    # المفترض إنه اتغطى، والفراغات هي اللي اتقاس فيها الكلام فعلًا.
    covered_seconds = sum(max(0.0, float(row[1]) - float(row[0])) for row in rows)
    speech_coverage = None
    if covered_seconds > 0 and speech_in_gaps > 0:
        speech_coverage = max(0.0, min(1.0, covered_seconds / (covered_seconds + speech_in_gaps)))
    result = {"verdict": verdict, "duration": round(total, 3),
              "first_start": round(first_start, 3),
              "last_end": round(last_end, 3),
              "tail_gap": round(tail_gap, 3),
              "coverage": round(coverage, 4),
              # الحكم بالنسبة محفوظ جنب الحكم النهائي: الفرق بينهم هو اللي
              # بيقول إن الذيل اتقاس على الصوت مش على النسبة.
              "ratio_verdict": ratio_verdict,
              "gap_floor_seconds": round(float(min_speech), 3),
              "gap_seconds_examined": round(gap_seconds_examined, 3),
              "gap_seconds_not_examined": round(gap_seconds_not_examined, 3),
              "tail_speech_seconds": (None if tail_speech is None
                                      else round(tail_speech, 3))}
    if speech_coverage is not None:
        result["speech_coverage"] = round(speech_coverage, 4)
    if hole is not None:
        result["hole"] = hole
    if gaps_with_speech:
        loudest = max(gaps_with_speech, key=lambda span: span[2])
        result["speech_gap"] = {"start": round(loudest[0], 3), "end": round(loudest[1], 3),
                                "seconds": round(loudest[2], 3)}
        result["gaps_with_speech"] = [
            {"start": round(start, 3), "end": round(end, 3), "seconds": round(seconds, 3)}
            for start, end, seconds in gaps_with_speech]
    return result


# أقصى ذاكرة مقاسة لكل موديل، والرقم هو **أعلى** قياس على أي صندوق - مش
# قياس صندوق واحد. الملف `tools/model_peak_measurements.json` شايل كل قياس
# واسم الصندوق اللي جه منه، والحالة بتتأكد إن الجدول هنا = أعلى رقم هناك،
# فصندوق تالت يتضاف ما بيعديش من غير ما الرقم يتحرك.
MODEL_PEAK_MB = {
    "small": 798,
    "medium": 1950,
    "large-v3": 5713,
}


def _windows_available_mb(ctypes_module=None):
    """الذاكرة الفاضية على ويندوز من GlobalMemoryStatusEx، بالميجا أو None.

    `ullAvailPhys` هو اللي بيقابل `MemAvailable`: اللي ينفع يتحجز فعلًا. والدالة
    بترجع None لما النداء يفشل، مش صفرًا - الفشل مش جهاز ممتلئ.
    """
    try:
        import ctypes as real_ctypes
        ctypes_module = ctypes_module or real_ctypes

        class MEMORYSTATUSEX(ctypes_module.Structure):
            _fields_ = [("dwLength", ctypes_module.c_ulong),
                        ("dwMemoryLoad", ctypes_module.c_ulong),
                        ("ullTotalPhys", ctypes_module.c_ulonglong),
                        ("ullAvailPhys", ctypes_module.c_ulonglong),
                        ("ullTotalPageFile", ctypes_module.c_ulonglong),
                        ("ullAvailPageFile", ctypes_module.c_ulonglong),
                        ("ullTotalVirtual", ctypes_module.c_ulonglong),
                        ("ullAvailVirtual", ctypes_module.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes_module.c_ulonglong)]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes_module.sizeof(MEMORYSTATUSEX)
        if not ctypes_module.windll.kernel32.GlobalMemoryStatusEx(
                ctypes_module.byref(status)):
            return None
        return int(status.ullAvailPhys) // (1024 * 1024)
    except Exception:
        return None


def _linux_available_mb():
    """`MemAvailable` من /proc/meminfo، أو None لما ما تتقراش."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        return None
    return None


def available_memory_mb(platform=None, ctypes_module=None):
    """الذاكرة المتاحة على الجهاز دلوقتي، أو None لما ما تتقراش.

    على لينكس `MemAvailable` - اللي ينفع يتحجز من غير swap. على ويندوز
    `GlobalMemoryStatusEx`. والغياب مش صفر: جهاز ما بنعرفش عنه ما بيتوقفش،
    لأن الرفض على قراية مش موجودة بيرفض جهازًا يقدر يشغّل الموديل.
    """
    platform = os.name if platform is None else platform
    if platform == "nt":
        return _windows_available_mb(ctypes_module)
    return _linux_available_mb()


def memory_refusal(quality, available_mb=None):
    """موديل اختاره الشخص والجهاز ما يقدرش يشيله: القرار، أو None.

    الرفض بيحصل قبل أي تفريغ، لأن الفشل اللي بيتجنّبه هو الموت في نص الملف:
    موديل بيتقتل بعد دقيقة شغل بيسيب ملفًا ناقصًا، والرفض قبل البدء بيسيب
    الملف زي ما هو. والقياس اللي الجدول شايله من صندوق واحد - فالمقارنة
    بالرقم ده خط، مش حد هندسي.
    """
    need = MODEL_PEAK_MB.get(quality)
    if need is None:
        return None
    if available_mb is None:
        available_mb = available_memory_mb()
    if available_mb is None:
        return None
    if available_mb >= need:
        return None
    return {"model": quality, "needs_mb": need, "free_mb": available_mb}


def apply_confidence(project_segments, signals):
    """يملأ Segment.confidence في ProjectStore بـ avg_logprob الحقيقي بالترتيب."""
    applied = 0
    for index, segment in enumerate(project_segments or []):
        if not signals or index >= len(signals):
            break
        avg = _finite_float((signals[index] or {}).get("avg_logprob"))
        if avg is not None:
            segment.confidence = avg
            applied += 1
    return applied
