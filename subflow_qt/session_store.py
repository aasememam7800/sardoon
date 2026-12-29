# -*- coding: utf-8 -*-
"""جلسة الشاشة: الطابور والسطور بيفضلوا بعد ما المستخدم يقفل البرنامج.

ليه ملف لوحده: الحالة اللي بتتحفظ (مسارات، حالة كل ملف، سطور التفريغ الجاري)
مش هي القالب ولا الإعدادات، ومحدش بيقراها غير الشاشة نفسها.

ثلاث قواعد ملزمة، وكلها متغطية باختبارات:
- الكتابة ذرّية: ملف مؤقت + fsync + os.replace. انهيار في النص بيسيب الملف
  القديم زي ما هو، ما بيسيبش ملف مقطوع.
- الملف التالف/غير المقروء بيتحمّل كطابور فاضي، ويفضل على القرص للفحص. ما
  بيتمسحش وما بيتكتبش فوقه من غير ما المستخدم يشوف إنه كان تالف.
- الاسترجاع ما بيبدأش شغل: أي ملف كان شغال بيرجع «مستني» (WAITING)، وسطوره
  الحيّة بتترجع للعرض بس.
"""
import json
import os
import shutil
import tempfile

VERSION = 1

# نسخة الملف التالف بتتحفظ جنبه بهذا اللاحقة قبل ما أي حفظ جديد يكتب فوقه.
# نسخة واحدة: تلف تاني بيكتب فوقها، واللي بيتحفظ هو آخر ملف اتشاف تالف.
CORRUPT_SUFFIX = ".corrupt"

# السطر الحيّ بيتعرض بفك ثلاثي: `LineSet.show_live` (state.py:214) بيعمل
# `for start, end, text in ...`، فسطر بقيمتين بيرمي وقت بناء النافذة
LIVE_CUE_LENGTH = 3


def session_path(app_data):
    return os.path.join(str(app_data or ""), "session.json")


def save(path, data):
    """كتابة ذرّية: temp + fsync + replace. True لو اتكتبت."""
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
        handle, temp = tempfile.mkstemp(prefix="session-", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=1)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, path)
            return True
        except Exception:
            try:
                os.remove(temp)
            except OSError:
                pass
            raise
    except Exception:
        return False


def _keep_copy(path):
    """نسخة من الملف التالف جنبه، عشان أول حفظ جديد ما يكتبش فوق آخر دليل.

    النسخة بتتكتب ذرّية زي أي كتابة تانية في البرنامج - temp في نفس الفولدر ثم
    os.replace - فنسخة نصف مكتوبة ما تبقاش هي الدليل اللي بنحتفظ بيه.
    """
    copy = str(path) + CORRUPT_SUFFIX
    folder = os.path.dirname(os.path.abspath(copy))
    try:
        with open(path, "rb") as source:
            handle, temp = tempfile.mkstemp(prefix="session-copy-", suffix=".tmp", dir=folder)
            try:
                with os.fdopen(handle, "wb") as target:
                    shutil.copyfileobj(source, target)
                    target.flush()
                    os.fsync(target.fileno())
                os.replace(temp, copy)
                return copy
            except Exception:
                try:
                    os.remove(temp)
                except OSError:
                    pass
                raise
    except Exception:
        return ""


def _structure_problem(data):
    """إيه في الملف ده يمنع `restore` من قراءته؟ فاضي لو الملف سليم.

    الشرط هنا هو اللي `restore` بيعمله بالظبط، مش أكتر: `row.get` و`int(...)`
    و`list(cue)`، وعرض السطر الحيّ بفك ثلاثي في `LineSet.show_live`. أي شكل
    تاني كان بيرمي في نص الفتح - وده كان بيوقف البرنامج كله، مش الصف بس.
    """
    if not isinstance(data, dict):
        return "unreadable"
    try:
        version = int(data.get("version") or 0)
    except (TypeError, ValueError):
        return "unreadable"
    if version != VERSION:
        return "version"
    files = data.get("files")
    if not isinstance(files, list):
        return "unreadable"
    try:
        int(data.get("index") or 0)
    except (TypeError, ValueError):
        return "unreadable"
    for row in files:
        if not isinstance(row, dict):
            return "unreadable"
        # المسار ما بيتفحصش: `restore` بيعمله str() بنفسه، فمسار رقمي بيبقى
        # صف بيتقال إنه ناقص - وده سلوك كان شغال قبل التغيير ده
        try:
            int(row.get("rows") or 0)
        except (TypeError, ValueError):
            return "unreadable"
        live = row.get("live")
        if live is None:
            continue
        if not isinstance(live, list):
            return "unreadable"
        for cue in live:
            if not isinstance(cue, (list, tuple)) or len(cue) != LIVE_CUE_LENGTH:
                return "unreadable"
    return ""


def load(path):
    """(البيانات، سبب الفشل، مسار النسخة). البيانات None لو الملف مش موجود أو مش مفهوم.

    الملف يفضل مكانه، وبيتحفظ منه نسخة جنبه، قبل ما البرنامج يفتح فاضي: الفتح
    الفاضي مش معناه إن اللي كان في الملف اتشال.

    مسار النسخة بيرجع في الخانة التالتة (فاضي لو ما اتحفظتش)، عشان اللي بيقول
    للمستخدم "اتحفظت نسخة" يعرف إنها اتحفظت فعلًا - الكلام من اللي حصل، مش من
    نية الكود.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None, "missing", ""
    except Exception:
        return None, "unreadable", _keep_copy(path)
    problem = _structure_problem(data)
    if problem:
        return None, problem, _keep_copy(path)
    return data, "", ""


def snapshot(files, mode="", preset=None, index=0):
    """حالة الطابور للتحفظ: كل ملف بمساره وحالته، وسطوره الحيّة لو لسه بيتفرّغ."""
    rows = []
    for entry in list(files or []):
        path = str(getattr(entry, "path", "") or "")
        if not path:
            continue
        rows.append({
            "path": path,
            "state": str(getattr(entry, "state", "") or ""),
            "srt": str(getattr(entry, "srt", "") or ""),
            "txt": str(getattr(entry, "txt", "") or ""),
            "translated": str(getattr(entry, "translated", "") or ""),
            "burned": str(getattr(entry, "burned", "") or ""),
            "language": str(getattr(entry, "language", "") or ""),
            "rows": int(getattr(entry, "rows", 0) or 0),
            "phase": str(getattr(entry, "phase", "") or ""),
            "live": [list(cue) for cue in list(getattr(entry, "live", []) or [])],
        })
    return {"version": VERSION, "mode": str(mode or ""),
            "preset": dict(preset or {}), "index": int(index or 0), "files": rows}


# الحالة اللي ملف شغال بيرجع بيها: مفيش حاجة بتشتغل لوحدها بعد فتح البرنامج
RESTORED_STATE = "waiting"


def restore(data):
    """(الملفات، الفهرس، المسارات اللي مابقتش موجودة).

    الملف اللي مكانش شغال وقت القفل بيرجع بحالته. اللي كان شغال بيرجع
    «مستني»، وسطوره الحيّة تفضل معروضة للقراءة.
    """
    from .state import RUNNING, WAITING

    entries, missing = [], 0
    for row in list((data or {}).get("files") or []):
        path = str(row.get("path") or "")
        if not path:
            continue
        if not os.path.exists(path):
            # مش بنخترع ملف: بنقول للمستخدم إنه ناقص بدل ما الطابور يبان سليم
            missing += 1
            continue
        state = str(row.get("state") or "")
        if state == RUNNING:
            state = RESTORED_STATE
        entries.append({
            "path": path,
            "state": state or WAITING,
            "srt": str(row.get("srt") or ""),
            "txt": str(row.get("txt") or ""),
            "translated": str(row.get("translated") or ""),
            "burned": str(row.get("burned") or ""),
            "language": str(row.get("language") or ""),
            "rows": int(row.get("rows") or 0),
            "phase": str(row.get("phase") or ""),
            "live": [tuple(cue) for cue in list(row.get("live") or [])],
        })
    index = int((data or {}).get("index") or 0)
    return entries, index, missing
