# -*- coding: utf-8 -*-
"""Peak memory for one model over one clip, from the process that decoded.

`compare_models.py` measures on a Windows runner against private audio, which is
why the three-way table still reads "peak None MB": nobody can run it here. This
is the smallest honest measurement instead - one clip, three sequential decodes,
and the number that matters is the child process's own high-water mark
(`VmHWM`), not the parent's and not the machine's.

    py -3 tests/asr-eval/peak_memory.py --media clip.wav --models small medium large-v3

It prints one line per model - model, clip seconds, wall seconds, peak MB - and
exits non-zero if any peak is None, because a table of Nones is the thing this
exists to stop producing.

A model the machine cannot hold is a result too, and the row says so with None
in the peak column and the child's own last line kept beside it: a killed child
prints nothing, so there is no watermark to report, and the reason the decoder
gave is the only thing that turns a None into a fact a person can act on.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def peak_mb_from_status(text):
    """`VmHWM` من نص /proc/self/status، بالميجا، أو None لما ما يكونش فيه.

    الرقم ده هو أقصى ذاكرة وصلها العملية نفسها. غيابه None مش صفر: سطر مش
    موجود مش عملية استخدمت صفر ميجا.
    """
    for line in (text or "").splitlines():
        if line.startswith("VmHWM:"):
            try:
                return round(int(line.split()[1]) / 1024.0)
            except (IndexError, ValueError):
                return None
    return None


def peak_rss_mb():
    """أقصى ذاكرة للعملية دي، من /proc، أو None على نظام ما فيهوش /proc."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as handle:
            return peak_mb_from_status(handle.read())
    except OSError:
        return None


def table_line(row):
    """السطر اللي بيتطبع لكل موديل، بأربع خانات وبالترتيب اللي بيتقارن بيه."""
    peak = "None" if row.get("peak_mb") is None else str(row["peak_mb"])
    return "%s, %.1f, %.1f, %s" % (row["model"], float(row["clip_seconds"]),
                                   float(row["wall_seconds"]), peak)


def missing_peaks(rows):
    """الموديلات اللي ما اتقاسش لها رقم - القايمة اللي بتخلّي التشغيل يفشل."""
    return [row["model"] for row in rows if row.get("peak_mb") is None]


def exit_code(rows):
    """صفر لما كل موديل له رقم، وواحد لما فيه None - والجدول مش هيتكتب بNone."""
    return 1 if missing_peaks(rows) else 0


def decode_one(model_name, media):
    """تفريغ واحد في العملية دي، وبيرجّع سطره. بيتنادى من الأب كعملية لوحده."""
    from faster_whisper import WhisperModel
    started = time.time()
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(media, vad_filter=False)
    for _segment in segments:
        pass
    return {"model": model_name,
            "clip_seconds": round(float(getattr(info, "duration", 0.0) or 0.0), 1),
            "wall_seconds": round(time.time() - started, 1),
            "peak_mb": peak_rss_mb()}


def run_one_in_child(model_name, media):
    """التفريغ في عملية ابن، عشان VmHWM يكون بتاع اللي فرّغ مش بتاع الأب."""
    command = [sys.executable, os.path.abspath(__file__), "--decode-one", model_name,
               "--media", media]
    finished = subprocess.run(command, capture_output=True, text=True)
    for line in reversed((finished.stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    # العملية قتلت نفسها أو النواة قتلتها: مفيش سطر، ومفيش أثر للذروة - فالسطر
    # بيبقى None، والسبب اللي العملية قالته بيتحفظ جنبه. سبب مبلوع بيسيب
    # جدولًا كله Nones من غير جملة واحدة تقول ليه.
    reason = ""
    for line in reversed((finished.stderr or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
        if line and not reason:
            reason = line
    return {"model": model_name, "clip_seconds": 0.0, "wall_seconds": 0.0,
            "peak_mb": None, "returncode": finished.returncode, "reason": reason}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Peak memory per model over one clip")
    parser.add_argument("--media")
    parser.add_argument("--models", nargs="*", default=["small", "medium", "large-v3"])
    parser.add_argument("--decode-one")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    if args.decode_one:
        row = decode_one(args.decode_one, args.media)
        print(json.dumps(row))
        return 0

    if not args.media or not os.path.exists(args.media):
        print("no media to measure: pass --media with a clip that exists",
              file=sys.stderr)
        return 2
    rows = [run_one_in_child(name, args.media) for name in args.models]
    for row in rows:
        print(table_line(row))
    for row in rows:
        if row.get("peak_mb") is None and row.get("reason"):
            print("%s: %s" % (row["model"], row["reason"]), file=sys.stderr)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, indent=1)
            handle.write("\n")
    missing = missing_peaks(rows)
    if missing:
        print("no peak memory was measured for: %s - a table of Nones is what this "
              "exists to stop" % ", ".join(missing), file=sys.stderr)
    return exit_code(rows)


if __name__ == "__main__":
    sys.exit(main())
