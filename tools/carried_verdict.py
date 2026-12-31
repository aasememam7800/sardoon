# -*- coding: utf-8 -*-
"""آخر حكم اتقال على الـhead، مش آخر صف في المصفوفة.

`verdict-on-merge` بينقل حكم الـhead اللي ادمج. الـAPI بيرجّع كل محاولات
الشيك على الـhead، وصف واحد لكل محاولة: فشل ثم نجاح في محاولة تانية، أو
العكس. اللي بيعدّي هو اللي خلص آخر مرة - مش اللي جه آخر في المصفوفة، لأن
ترتيب المصفوفة مش ترتيب الزمن. جملة «آخر واحد» غامضة، والغموض ده هو اللي
خلّى الشيك اللي موجود عشان يمنع حكم قديم يعدّي، يقرا صف قديم بنفسه.
"""
import argparse
import json
import sys


def latest(check_runs, name):
    """(conclusion, id, completed_at) لآخر محاولة خلصت للاسم ده."""
    # صف skipped مش حكم: البوابة القديمة بتسيب صفوف محجوزة على الـcommit اللي
    # على main (تشغيل تعليق، والجوبين بيتخطّوا)، فبقى على الـmerge commit صف
    # نجاح من الوركفلو الجديد وصف محجوز أحدث منه. «آخر صف» بياخد المحجوز،
    # والقراءة الصح بتاخد آخر حكم اتقال فعلًا.
    matching = [run for run in (check_runs or ())
                if run.get("name") == name and run.get("completed_at")
                and run.get("conclusion") not in ("skipped", None)]
    if not matching:
        return "none", None, None
    # completed_at بالترتيب الزمني؛ والـid بيكبر مع الوقت، فبيبقى الفاصل
    # لو محاولتين خلصوا في نفس الثانية.
    newest = max(matching, key=lambda run: (str(run.get("completed_at")), run.get("id") or 0))
    return newest.get("conclusion") or "none", newest.get("id"), newest.get("completed_at")


ARTIFACT = "verdict-decision-"


def run_of(check_runs, name):
    """رقم التشغيل اللي عمل الفحص ده، من `details_url` بتاعه.

    القائمة العامة للـartifacts فيها 19123 عنصر على الريبو ده، و`per_page=100`
    بيقرا الأحدث بس - فالـartifact بتاع دمج حقيقي بيتلاقى لأنه دقايق قديم، وده
    حظ مش تصميم. رقم التشغيل بيخلي السؤال محدد: artifacts بتاعة التشغيل اللي
    عمل الفحص، مش آخر مية في الريبو.
    """
    for run in (check_runs or ()):
        if run.get("name") != name:
            continue
        url = str(run.get("details_url") or "")
        marker = "/actions/runs/"
        if marker in url:
            tail = url.split(marker, 1)[1]
            digits = ""
            for char in tail:
                if char.isdigit():
                    digits += char
                else:
                    break
            if digits:
                return int(digits)
    return None


def artifact_for(artifacts, head):
    """الـartifact اللي البوابة رفعته على الـhead ده، أو None.

    الاسم بيبدأ بـ`verdict-decision-<head>-<run>-<attempt>`، فالمطابقة على
    البادئة مش على الاسم الكامل: رقم التشغيل والمحاولة بيتغيروا مع كل إعادة،
    واللي بيهم اللي بيقرا هو الـhead. الـexpired بيتشال: artifact منتهي مش
    دليل، والفرق بينه وبين «مفيش» لازم يبان في السطر اللي بيتطبع.
    """
    prefix = "%s%s-" % (ARTIFACT, head)
    matching = [item for item in (artifacts or ())
                if str(item.get("name") or "").startswith(prefix)
                and not item.get("expired")]
    if not matching:
        return None
    return max(matching, key=lambda item: (str(item.get("created_at") or ""),
                                           item.get("id") or 0))


def counted(decision, layer="code"):
    """الريكورد اللي القرار سمّاه: (comment_id, role) أو None.

    ده اللي بيتنقل، مش كلمة `pass`. الفرق هو الصف كله: `pass` بيقول إن حاجة
    حكمت، والـid بيقول أنهي ريكورد حكم - واللي بيقرا يقدر يروح يشوفه.
    """
    entry = (((decision or {}).get("layers") or {}).get(layer)) or {}
    selected = entry.get("selected") or {}
    comment_id = selected.get("comment_id")
    if not comment_id:
        return None
    return {"comment_id": comment_id, "role": selected.get("role") or None,
            "verdict": entry.get("verdict") or None}


def build_parser():
    """المحلّل في مكان واحد، عشان أي حد يقدر يمتحنه من غير ما يشغّل الأداة.

    الحالة اللي كانت ناقصة: الحالات كلها بتنادي الدوال، وما فيش حالة بتنادي
    سطر الأوامر. فعلم مطلوب زي `--name` كان ممكن يغيب من وركفلو وكل الحالات
    تعدّي - وده حصل على #877: تشغيلين على GitHub وقعوا على
    `error: the following arguments are required: --name`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="the check name to carry")
    parser.add_argument("--payload", help="a JSON file with check_runs; stdin by default")
    parser.add_argument("--artifacts", help="a JSON file listing the run's artifacts")
    parser.add_argument("--decision", help="the downloaded verdict-decision.json")
    parser.add_argument("--head", help="the head the carry is for")
    parser.add_argument("--print-run", action="store_true",
                        help="print the workflow run that produced the check run")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.print_run:
        # رقم التشغيل اللي عمل الفحص، عشان الوركفلو يجيب artifacts بتاعته هو.
        payload = None
        if args.payload:
            try:
                with open(args.payload, encoding="utf-8") as handle:
                    payload = json.load(handle)
            except (OSError, ValueError):
                payload = None
        run_id = run_of((payload or {}).get("check_runs") or (), args.name)
        if run_id is None:
            return 1
        print(run_id)
        return 0

    if args.artifacts or args.decision:
        # مسار النقل: الـid اللي القرار سمّاه، مش نتيجة.
        #
        # لو الـartifact مش موجود أو مش مقروء، مفيش حاجة تتنقل - ومش بنرجع
        # للنتيجة كخطة بديلة: السكوت عن الدليل مش دليل، واللي بيقرا السطر
        # لازم يعرف إن main واقف على حكم مش معروف موضوعه.
        artifacts = []
        if args.artifacts:
            try:
                with open(args.artifacts, encoding="utf-8") as handle:
                    artifacts = json.load(handle).get("artifacts") or []
            except (OSError, ValueError):
                print("nothing: the artifact list could not be read")
                return 1
        picked = artifact_for(artifacts, args.head or "")
        if picked is None:
            print("nothing: no verdict decision was kept for head %s, so what this "
                  "green rests on is unknown" % (args.head or "(none)"))
            return 1
        try:
            with open(args.decision, encoding="utf-8") as handle:
                decision = json.load(handle)
        except (OSError, ValueError):
            print("nothing: the decision for head %s could not be read, so what this "
                  "green rests on is unknown" % (args.head or "(none)"))
            return 1
        found = counted(decision)
        if found is None:
            print("nothing: the decision for head %s names no record, so this green "
                  "rests on nothing it can point at" % (args.head or "(none)"))
            return 1
        print("counted %s role %s on %s"
              % (found["comment_id"], found["role"] or "unknown", args.head or "unknown"))
        return 0
    if args.payload:
        with open(args.payload, encoding="utf-8") as handle:
            payload = json.load(handle)
    else:
        payload = json.load(sys.stdin)
    conclusion, identifier, completed = latest(payload.get("check_runs") or (), args.name)
    if identifier is None:
        print("none")
        return 0
    print("%s %s %s" % (conclusion, identifier, completed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
