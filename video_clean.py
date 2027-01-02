# -*- coding: utf-8 -*-
"""
تنضيف الفيديو
نافذة واحدة: بترمي فيها فيديو أو أكتر، وهي تفرّغ الكلام وتطلّع ملفات
الترجمة (.srt و .txt) في فولدر output جنب البرنامج.

بيتشتغل بـ Python 3.11 من خلال run.bat
"""

# ---------------------------------------------------------------- حارس الإقلاع
# بيشتغل قبل أي حاجة تانية: لو ملف من ملفات البرنامج ناقص، بنقول اسمه ومساره
# في رسالة واضحة وبنقف. مفيش إعادة تشغيل ذاتية ومفيش خروج صامت.
import brand
import runplan
import os as _os
import diag  # noqa: E402
import events  # noqa: E402
import sys as _sys
import traceback as _traceback


def _startup_error(message):
    r"""يكتب سبب الوقوف في مكان المستخدم يلاقيه، ويعرضه لو إحنا جوّه الحزمة.

    في نسخة الاختصار Sardoon.vbs هو اللي بيعرض الملف ده، فبنعرض الديالوج هنا
    بس لما sys.frozen (الحزمة اللي بتتشغّل من Mihbar.exe على طول) عشان ما يطلعش
    ديالوجين. المكان واحد للاتنين: %LOCALAPPDATA%\<product>\logs\startup-error.txt
    """
    folder = _os.path.join(_os.environ.get("LOCALAPPDATA") or _os.path.expanduser("~"),
                           brand.PRODUCT_NAME, "logs")
    try:
        if not _os.path.isdir(folder):
            _os.makedirs(folder)
        with open(_os.path.join(folder, "startup-error.txt"), "a", encoding="utf-8") as handle:
            handle.write(message + "\n")
    except Exception:
        diag.swallowed()
    shown = False
    if getattr(_sys, "frozen", False):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, brand.ui("{product}"), 0x10)
            shown = True
        except Exception:
            shown = False
    if not shown:
        try:
            print(message)
        except Exception:
            diag.swallowed()


_APP_FILES = ("ui.py", "i18n.py", "exports.py", "subtitles.py",
              "translate.py", "firstrun.py", "lang.json", "video_clean.py",
              "musicpack.py", "lastrun.py", "diag.py",
              # الموديولات دي بتستوردها الواجهة أو المحرك، ولو مش موجودة النسخة
              # المركّبة بتفشل في أول سطر من غير رسالة
              "qc.py", "report.py", "tm.py", "engine.py", "translation_qa.py",
              # قايمة كليك يمين في المستكشف: المحرك بيرد على طلبها
              "explorer_menu.py")
_APP_DIR = _os.path.dirname(_os.path.abspath(__file__))
# جوّه حزمة PyInstaller الموديولات جوّه الأرشيف مش ملفات جنب video_clean.py،
# فالفحص ده بيتعمل بس لما البرنامج بيشتغل من الكود المصدري.
_missing_files = [] if getattr(_sys, "frozen", False) else [
    name for name in _APP_FILES if not _os.path.exists(_os.path.join(_APP_DIR, name))]
if _missing_files:
    _startup_error(brand.ui("{product} is missing these files:\n\n  ")
                   + "\n  ".join(_missing_files)
                   + "\n\nFolder: " + _APP_DIR
                   + "\n\nRun the installer again.")
    raise SystemExit(1)

try:
    import i18n  # noqa: E402
    import exports  # noqa: E402
    import subtitles  # noqa: E402
    import qc  # noqa: E402
    import translate  # noqa: E402
    import ui  # noqa: E402
    import firstrun  # noqa: E402
    import musicpack  # noqa: E402
    import lastrun  # noqa: E402
    import explorer_menu  # noqa: E402
    from i18n import t, sep  # noqa: E402
except Exception:
    _startup_error(brand.ui("{product} could not load its own files.\n\n")
                   + _traceback.format_exc()
                   + "\nFolder: " + _APP_DIR)
    raise SystemExit(1)

from bisect import bisect_left
import importlib.util
import hashlib
import hmac
import itertools
import json
import math
import types
import secrets
import os
import resume_marker
import filestate
import queue

import atomic_write as _atomic
from atomic_write import atomic_write
import re
import shutil
import socket
import signal
import childproc
import subprocess
import contextlib
import tempfile
import sys
import threading
import time
import traceback
from datetime import datetime

from tkinter import filedialog, messagebox, simpledialog

tk = ui.tk
ttk = ui.ttk

try:
    from tkinterdnd2 import DND_FILES
    HAS_DND = True
except Exception:
    HAS_DND = False

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    # جوّه حزمة PyInstaller الملفات مش جنب الملف المصدر
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RES_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    RES_DIR = BASE_DIR
# مجلد البيانات بيحمل اسم المنتج، ومن مكانه الواحد في brand. مفيش ترحيل ومفيش
# حركة: الاسم اتغيّر قبل ما أي نسخة تتسطّب على جهاز حد، فمفيش مجلد قديم يتنقل.
APP_DATA = brand.data_dir()
OUT_DIR = os.path.join(APP_DATA, "output")
WORK_DIR = os.path.join(APP_DATA, "work")
LOGS_DIR = os.path.join(APP_DATA, "logs")
SETTINGS_PATH = os.path.join(APP_DATA, "settings.json")
MODELS_DIR = os.path.join(APP_DATA, "models")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
# مجموعة عمليات خاصة بالأمر: من غيرها القتل بيوصل للعملية اللي شغّلناها بس،
# والأبناء (demucs بيشغّل بايثون تاني، وffmpeg بيطلّع encoder في عملية تانية)
# بيفضلوا شغالين بعد ما الشغل يتلغى أو يعدّي وقته.
NEW_GROUP = 0x00000200 if os.name == "nt" else 0    # CREATE_NEW_PROCESS_GROUP
# المنصة في ثابت واحد عشان الاختبارات تقدر تشغّل مسار ويندوز من غير ويندوز
WINDOWS = os.name == "nt"
# أمر من غير أي ناتج للمدة دي اتعلّق: ffmpeg بيكتب سطر حالة كل نص ثانية،
# وdemucs بيكتب شريط تقدّم، فالسكوت الطويل مش شغل بطيء - ده عملية واقفة.
DEFAULT_IDLE_TIMEOUT = 900


def cpu_has_avx():
    """هل المعالج بيدعم AVX؟ للّوج بس - مش بنمنع البرنامج بناءً عليه.

    PF_AVX_INSTRUCTIONS_AVAILABLE = 39 و PF_AVX2 = 40 (18 كانت غلط).
    أي استثناء أو نتيجة مش مؤكدة بتتحسب "مدعوم"، عشان ما نطلعش تحذير كاذب.
    """
    try:
        if os.name == "nt":
            import ctypes
            kernel32 = ctypes.windll.kernel32
            for feature in (39, 40):
                try:
                    if kernel32.IsProcessorFeaturePresent(feature):
                        return True
                except Exception:
                    return True
            return False
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                if line.startswith("flags"):
                    return " avx " in (line + " ")
    except Exception:
        log("AVX check failed:\n" + traceback.format_exc())
    return True


def tool_path(name):
    """يدوّر على الأداة جوّه الحزمة الأول (tools/ffmpeg.exe) وبعدها في PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    for base in (os.path.join(BASE_DIR, "tools"), os.path.join(RES_DIR, "tools"),
                 RES_DIR, BASE_DIR):
        candidate = os.path.join(base, exe)
        if os.path.exists(candidate):
            return candidate
    return shutil.which(name)
APP_VERSION = "4.1.0"
# رقم المحرك (فوق-الصوت/الترجمة) بيتابع لوحده: 3.4.36 لسه هو، ومش جزء من
# ترقية نسخة البرنامج. أي مكان بيعرض «المحرك» لازم يقرا من هنا.
ENGINE_VERSION = "3.4.36"
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm")
# ملفات صوت لوحدها: التفريغ والترجمة بيشتغلوا عليها، والحرق بيتخطى
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma")
INPUT_EXTS = VIDEO_EXTS + AUDIO_EXTS


def is_audio(path):
    """المدخل صوت لوحده؟ (بيتحدد من الامتداد بس، ومفيش أي استدعاء لـffmpeg)"""
    return os.path.splitext(str(path or ""))[1].lower() in AUDIO_EXTS


_VIDEO_TRACK_CACHE = {}
_VIDEO_CODEC_CACHE = {}



def _as_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def probe_audio_offset(video):
    """إزاحة أول عينة صوت عن بداية الحاوية، بالثواني.

    بيرجع (offset, reason). offset موجب = الصوت بيبدأ بعد الصورة (حالة
    الفيديوهات المتحمّلة)، سالب = الصوت بيبدأ قبل الصورة.
    """
    probe = tool_path("ffprobe")
    if not probe:
        return 0.0, "no ffprobe"
    try:
        done = subprocess.run(
            [probe, "-v", "error", "-show_entries",
             "format=start_time:stream=codec_type,start_time",
             "-of", "json", video],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW, timeout=30)
        if done.returncode != 0:
            return 0.0, "probe failed"
        data = json.loads((done.stdout or b"").decode("utf-8", "replace") or "{}")
    except Exception:
        log("Could not read the audio start time:\n" + traceback.format_exc())
        return 0.0, "probe error"
    base = _as_float((data.get("format") or {}).get("start_time"), 0.0)
    audio = None
    for stream in data.get("streams") or []:
        if stream.get("codec_type") == "audio":
            audio = _as_float(stream.get("start_time"), None)
            break
    if audio is None:
        return 0.0, "no audio start time"
    offset = audio - base
    if abs(offset) < 0.05:
        return 0.0, "aligned"
    return offset, ("late" if offset > 0 else "early")

def video_track(path):
    """فيه مسار فيديو فعلي جوه الملف؟ True/False، أو None لو ffprobe مش قادر يقول.

    الامتداد مش دليل: ممكن ملف اسمه .wav وجوّاه فيديو، وصورة غلاف الألبوم
    بتظهر عند ffprobe كـstream نوعه video بـattached_pic=1، فلو حسبناها
    فيديو كان أي mp3 فيه cover art بيتعامل كفيديو ويتحرق له mp4 فاضي. عشان
    كده بنعدّه فيديو بس لو attached_pic=0.

    الإجابة اللي ffprobe ما يعرفهاش بترجع None، مش False: الملف ممكن يكون
    فيديو وffprobe مش موجود أو مش قادر يفتحه. `has_video_stream` تحت بتاخد
    القرار للمحرك، والواجهة بتقول «مش معروف» بدل ما تخمّن.
    """
    name = str(path or "")
    try:
        stat = os.stat(name)
        key = "%s|%d|%d" % (os.path.abspath(name), stat.st_size, int(stat.st_mtime))
    except Exception:
        key = os.path.abspath(name)
    if key in _VIDEO_TRACK_CACHE:
        return _VIDEO_TRACK_CACHE[key]
    result = None
    try:
        probe = tool_path("ffprobe")
        if probe:
            done = subprocess.run(
                [probe, "-v", "error",
                 "-show_entries", "stream=codec_type:stream_disposition=attached_pic",
                 "-of", "csv=p=0", name],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW, timeout=30)
            if done.returncode != 0:
                # ffprobe ما قدرش يفتح الملف: دي مش إجابة، فبنمشي على الامتداد
                result = None
            else:
                result = False
                for line in (done.stdout or b"").decode("utf-8", "replace").splitlines():
                    parts = [piece.strip().lower() for piece in line.split(",")]
                    if parts and parts[0] == "video":
                        attached = parts[-1] if len(parts) > 1 else "0"
                        if attached not in ("1", "true"):
                            result = True
    except Exception:
        log("Could not check the file for a video track:\n" + traceback.format_exc())
    _VIDEO_TRACK_CACHE[key] = result
    return result


def has_video_stream(path):
    """القرار النهائي للمحرك: مسار فيديو؟ ولو الإجابة مش معروفة بنمشي على الامتداد.

    الفرق بين الدالتين مقصود: المحرك لازم يقرر (ملف فيديو من غير حرق أسوأ من
    محاولة حرق فاشلة بتتقال)، والواجهة لازم تقول إنها مش عارفة بدل ما تعلن
    حاجة ما اتقاستش.
    """
    result = video_track(path)
    if result is None:
        return not is_audio(path)
    return result

QUALITIES = [("Fast (small model)", "small"),
             ("More accurate, slower (medium model)", "medium"),
             ("Best, very slow (large model)", "large")]
QUALITY_CODES = tuple(code for _, code in QUALITIES)
# اختيار الموديل حسب اللغة: المنطق في qc.model_for_language (قابل للاختبار)،
# وهنا بنمرّر له الفحص الحقيقي إن الموديل موجود على الجهاز.
MODEL_FOR_LANGUAGE = qc.MODEL_FOR_LANGUAGE


def model_for_language(language, current="small"):
    return qc.model_for_language(language, current, model_cached)
# طريقة الحساب: int8 هو الافتراضي (زي 3.4.34). اتقاس على صوت المستخدم إن float32
# مش بيحسّن أرقام التوقيت (86% مقابل 87%) وبيبقى أبطأ 3 مرات، فمش هو الحل.
TIMING_OPTIONS = [("Fast (default)", "fast"),
                  ("Heavy computation (3x slower, same timing)", "precise")]
# حجم التنزيل التقريبي لكل موديل بالميجا (من HuggingFace) للفحص قبل التشغيل
MODEL_SIZES_MB = {"small": 464, "medium": 1460, "large": 2948}
# faster-whisper بيحوّل "large" لـSystran/faster-whisper-large-v3، فاسم فولدر الكاش مختلف
MODEL_FOLDERS = {"small": "small", "medium": "medium", "large": "large-v3"}
# مكان التشغيل: auto = جرب الكارت الأول، cpu = المعالج، cuda = الكارت بس
DEVICES = [("Automatic (GPU if it works, otherwise CPU)", "auto"),
           ("CPU only", "cpu"),
           ("GPU (CUDA)", "cuda")]
LANGUAGES = [
    ("Automatic", "auto"),
    ("Arabic", "ar"),
    ("English", "en"),
    ("French", "fr"),
    ("German", "de"),
    ("Turkish", "tr"),
    ("Korean", "ko"),
    ("Japanese", "ja"),
]
TRANSLATE_LANGS = [("Arabic", "ar"), ("English", "en"),
                   ("Korean", "ko"), ("Japanese", "ja")]
ENGINE_PAIRS = [(translate.ENGINE_LABEL[name], name) for name in translate.ENGINES]
LANG_SCRIPT = {"ar": "arabic", "en": "latin", "fr": "latin", "de": "latin",
               "tr": "latin", "ko": "korean", "ja": "japanese"}

RUN_LOG = ""
LAST_COMMAND = ""
LAST_DETECTED = ""


class Cancelled(Exception):
    """اتلغى بأمر من المستخدم."""


def start_log():
    """يفتح ملف سجل جديد لكل تشغيل، وجلسة أحداث منظّمة جنبه."""
    global RUN_LOG
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        stamp = datetime.now().strftime("run-%Y%m%d-%H%M%S.txt")
        RUN_LOG = os.path.join(LOGS_DIR, stamp)
    except Exception:
        RUN_LOG = ""
    try:
        # مسار Tk بيدخل من هنا مباشرة، فبيوصل الـsink بنفسه بدل ما يستنى engine
        diag.set_sink(log)
    except Exception:
        diag.swallowed()
    try:
        events.start_session(LOGS_DIR, version=ENGINE_VERSION, source="video_clean")
    except Exception:
        diag.swallowed()
    log("App started")


def log(text):
    # نفس النداء بيكتب الاتنين: السجل النصّي اللي بيتقرا بالعين، والحدث
    # المنظّم اللي بيتقرا بالكود. مفيش مسار يكتب في واحد ومش التاني.
    written = False
    if RUN_LOG:
        try:
            with open(RUN_LOG, "a", encoding="utf-8") as handle:
                handle.write("[%s] %s\n" % (datetime.now().strftime("%H:%M:%S"), text))
            written = True
        except Exception:
            diag.swallowed()
    try:
        events.text_line(text, written=written)
    except Exception:
        diag.swallowed()

_UI_QUEUE = []
_UI_PUMP = {"on": False}


def hotkey_if_visible(widget, action):
    """الاختصار بيشتغل بس والتاب بتاعه هو الظاهر، مش من أي تاب تاني."""
    try:
        if not widget.winfo_viewable():
            return None
    except Exception:
        diag.swallowed()
    return action()


def ui_call(widget, fn):
    """يحط دالة في طابور بيتنفّذ على الخيط الرئيسي.

    الودجتس مش آمنة من خيوط تانية: أي .get() أو after() من خيط الشغل ممكن
    يرمي "main thread is not in main loop". الطابور بيتفضّى من مؤقّت واحد
    شغال على الخيط الرئيسي (start_ui_pump).
    """
    _UI_QUEUE.append(fn)


def start_ui_pump(widget):
    """يبدأ تفريغ الطابور من الخيط الرئيسي. بيتنادى مرة عند بناء التطبيق."""
    if _UI_PUMP["on"]:
        return

    def pump():
        while _UI_QUEUE:
            try:
                _UI_QUEUE.pop(0)()
            except Exception:
                log("UI callback failed:\n" + traceback.format_exc())
        try:
            widget.after(50, pump)
        except Exception:
            _UI_PUMP["on"] = False

    _UI_PUMP["on"] = True
    try:
        widget.after(50, pump)
    except Exception:
        _UI_PUMP["on"] = False


def msg(key, *args):
    """رسالة مؤجلة: بنحفظ المفتاح والمعاملات، والترجمة بتحصل وقت العرض."""
    return (key, args)


def render(value):
    """بيحوّل رسالة مؤجلة لنص باللغة الحالية."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], str):
        key, args = value
        text = t(key)
        if args:
            try:
                return text % args
            except Exception:
                return text
        return text
    if isinstance(value, str):
        return t(value) if i18n.is_key(value) else value
    return str(value or "")


class StatusLine:
    """سطر حالة بيعيد ترجمة نفسه لما لغة الواجهة تتغير."""

    def __init__(self, label):
        self.label = label
        self.state = None
        i18n.on_language_change(self.render)

    def set(self, text, color="#585254"):
        self.state = (text, color)
        self.render()

    def render(self):
        if not self.state:
            return
        text, color = self.state
        try:
            root = self.label.winfo_toplevel()
        except Exception:
            root = None
        try:
            self.label.configure(text=render(text), fg=theme_color(root, color))
        except Exception:
            diag.swallowed()


def make_field(parent, variable, **kwargs):
    """خانة كتابة حقيقية: خلفية خانة وإطار باين، مش خط 1px.

    قبل كده كانت tk.Entry عادية: خلفيتها البيضاء بتتحوّل للون الكارت في الوضع
    الغامق فتبان خط رفيع، ونصها بيفضل أسود على أسود.
    """
    colors = THEMES["dark" if _DARK_THEME[0] else "light"]
    options = dict(bg=colors["field"], fg=colors["fg"],
                   insertbackground=colors["fg"], relief="flat", bd=0,
                   highlightthickness=1, highlightbackground=colors["field_border"],
                   highlightcolor=colors["accent"], justify="right")
    options.update(kwargs)
    field = tk.Entry(parent, textvariable=variable, **options)
    field._bg_token = "field"
    field._fg_token = "fg"
    return field


def fill_choices(box, pairs, code):
    """يعيد بناء قايمة اختيار باللغة الحالية ويحدد الكود المطلوب."""
    try:
        box.configure(values=[t(key) for key, _ in pairs])
    except Exception:
        return
    for key, value in pairs:
        if value == code:
            box.set(t(key))
            return
    if pairs:
        box.set(t(pairs[0][0]))


def default_settings():
    """الإعدادات اللي البرنامج بيبدأ بيها على جهاز جديد، نسخة جديدة كل مرة.

    مصدر واحد للحقيقة: `load_settings` بيبني عليها فوق الملف المحفوظ،
    والفحص الشامل (e2e_smoke) بياخد منها الموديل والمحرك، فمستحيل الفحص
    يشغّل إعداد والمستخدم ياخد إعداد تاني.
    """
    return {"quality": "small", "device": "auto", "language": "auto", "demucs": False,
            "timing": "fast",
            "clean_video": False, "audio_only": False, "denoise": False,
            # اللغة الافتراضية إنجليزي، وأي لغة تانية اختيار من الإعدادات
            "ui_language": i18n.DEFAULT_UI_LANGUAGE, "position": "Bottom", "font_color": "White",
            "translate_engine": translate.DEFAULT_ENGINE, "auto_translate_to": "off",
            "open_output_after": False, "open_output_after_user": False,
            # مفاتيح تجريبية: الافتراضي مقفول، فالسلوك زي ما هو
            "reading_pass": False, "skip_silence": False, "model_by_language": False,
            # ربط ملف المشروع بـTk: تجريبي ومعطّل افتراضيًا، وSRT هو الرجوع
            "project_file_experimental": False}


def load_settings():
    defaults = default_settings()
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict):
            log("Settings: used defaults, %s does not hold an object" % SETTINGS_PATH)
            _LAST_LOAD[0] = ""
            _LAST_LOAD_ERROR[0] = "not an object"
            return defaults
    except Exception as error:
        # سطر واضح في اللوج: منين جت الإعدادات أو ليه رجعنا للافتراضي
        log("Settings: used defaults, could not read %s (%s)" % (SETTINGS_PATH, error))
        # العلامة بتتمسح: قراءة ناجحة قبل كده ما بتصلحش قراية فاشلة دلوقتي،
        # وإلا الحفظ بيكتب الافتراضيات فوق ملف المستخدم.
        _LAST_LOAD[0] = ""
        _LAST_LOAD_ERROR[0] = str(error)
        return defaults
    log("Settings: read from %s (raw language=%s, dark=%s, quality=%s, device=%s)"
        % (SETTINGS_PATH, saved.get("ui_language"), saved.get("dark"),
           saved.get("quality"), saved.get("device")))
    _LAST_LOAD[0] = SETTINGS_PATH
    _LAST_LOAD_ERROR[0] = ""
    if saved.get("quality") not in QUALITY_CODES:
        saved["quality"] = defaults["quality"]
    if saved.get("device") not in [code for _, code in DEVICES]:
        saved["device"] = defaults["device"]
    # إعدادات قديمة اتحفظت قبل ما «تلقائي» يبقى الافتراضي: بنسيب اختيار
    # المستخدم لو اختار بنفسه، والافتراضي الجديد بيطبّق على أي إعداد جديد
    if saved.get("language") not in [code for _, code in LANGUAGES]:
        saved["language"] = defaults["language"]
    _lang = str(saved.get("ui_language", i18n.DEFAULT_UI_LANGUAGE)).lower()
    if _lang.startswith("en"):
        saved["ui_language"] = "en"
    elif _lang.startswith("ar"):
        saved["ui_language"] = "ar"
    else:
        saved["ui_language"] = i18n.DEFAULT_UI_LANGUAGE
    saved["position"] = i18n.migrate_label(saved.get("position"), "Bottom")
    saved["font_color"] = i18n.migrate_label(saved.get("font_color") or saved.get("font_color_label"), "White")
    if saved["font_color"] not in [label for label, _ in COLORS]:
        saved["font_color"] = "White"
    saved.pop("font_color_label", None)
    log("Settings: using language=%s, dark=%s, quality=%s, device=%s"
        % (saved.get("ui_language"), bool(saved.get("dark")),
           saved.get("quality"), saved.get("device")))
    # an engine that is not allowed in this build (unofficial Google) falls back to offline
    if saved.get("translate_engine") not in translate.ENGINES:
        log("Settings: translation engine %r is not available in this build, using %s"
            % (saved.get("translate_engine"), translate.DEFAULT_ENGINE))
        saved["translate_engine"] = translate.DEFAULT_ENGINE
    translate.configure({"deepl": saved.get("deepl_key"), "google_cloud": saved.get("google_cloud_key")})
    saved["demucs"] = bool(saved.get("demucs", False))
    saved["clean_video"] = bool(saved.get("clean_video", False))
    saved["audio_only"] = bool(saved.get("audio_only", False))
    saved["denoise"] = bool(saved.get("denoise", False))
    # طريقة الحساب: int8 افتراضيًا زي 3.4.34. float32 مش أدق في التوقيت، وبيبقى أبطأ 3 مرات.
    saved["timing"] = "precise" if str(saved.get("timing", "fast")).lower() == "precise" else "fast"
    # مفتاح word_times مابقاش بيتكتب: التطبيق مابيقراهوش (مش بيسأل عن
    # word_timestamps)، فكتابته في كل ملف إعدادات كانت بتوعد بسلوك مش موجود.
    # القيمة القديمة اللي في ملف محفوظ بتفضل مكانها، ومحدش بيقراها.
    # فتح فولدر الناتج افتراضيًا مقفول، والقيمة القديمة اللي اتخزنت من
    # الإصدارات اللي كان فيها مفتوح مش بتتحسب اختيار منه.
    saved["open_output_after"] = (bool(saved.get("open_output_after"))
                                  and bool(saved.get("open_output_after_user")))
    return saved


def save_settings(settings):
    """بيكتب الإعدادات، ويرجّع False لو الكتابة اترفضت أو فشلت.

    الرفض لما الملف موجود وما اتقراش في التشغيل ده: اللي في الإيد في الحالة
    دي افتراضات، وكتابتها بتمسح إعدادات المستخدم. الحكم هنا مش عند اللي
    بينادي، لأن كتابة مباشرة من Tk كانت بتتخطى الحارس.

    الكتابة الناجحة بتحدّث علامة القراءة: الملف بقى فيه اللي في الإيد، فأي
    كتابة بعده آمنة. من غير السطر ده، أول ملف بيتعمل (هجرة، أو أول تغيير في
    بروفايل جديد) ما بيسجّلش علامة، والتغيير اللي بعده بيترفض ويعيش في الذاكرة بس.
    """
    settings.pop("_loaded_from", None)
    if not _OWNS_SETTINGS[0]:
        # نسخة تانية هي اللي شغالة، فما نكتبش فوق إعداداتها
        log(brand.ui("Settings: not saving, another {product} copy owns this session"))
        _refuse_save(brand.ui("another {product} copy owns this session"))
        return False
    if os.path.exists(SETTINGS_PATH) and str(_LAST_LOAD[0] or "") != str(SETTINGS_PATH):
        log("Settings: not saving, the file exists and was not read in this run (%s)"
            % (_LAST_LOAD_ERROR[0] or "no read"))
        _refuse_save(_LAST_LOAD_ERROR[0] or "the file was not read in this run")
        return False
    try:
        os.makedirs(APP_DATA, exist_ok=True)
        temp_path = SETTINGS_PATH + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(settings, handle, ensure_ascii=False, indent=2)
        os.replace(temp_path, SETTINGS_PATH)
    except Exception:
        log("Could not save the settings: " + traceback.format_exc())
        _refuse_save("the file could not be written")
        return False
    # الملف بقى مطابق لللي في الإيد، فالقراءة اللي بعد كده مش لازم تتكرر
    _LAST_LOAD[0] = SETTINGS_PATH
    _LAST_LOAD_ERROR[0] = ""
    return True


def _refuse_save(reason):
    """بيبلّغ المستخدم مرة واحدة إن الحفظ اترفض، لو حد سجّل دالة تبليغ."""
    hook = SAVE_REFUSED_HOOK[0]
    if hook is None:
        return
    try:
        hook(reason)
    except Exception:
        log("Could not show the save refusal: " + traceback.format_exc())


def is_missing_dll_error(error):
    """فشل تحميل DLL مش سببه المعالج: مكوّن ويندوز ناقص (VC++) أو ملف ناقص."""
    text = ((str(error) or "") + " " + repr(getattr(error, "args", ""))).lower()
    return ("dll load failed" in text
            or "specified module could not be found" in text
            or "specified procedure could not be found" in text)


def cuda_available():
    """هل فيه كارت NVIDIA يشتغل مع ctranslate2؟ أي فشل معناه لأ، ومش بيرمي حاجة."""
    try:
        import ctranslate2
        return int(ctranslate2.get_cuda_device_count()) > 0
    except Exception:
        log("CUDA check failed, staying on CPU:\n" + traceback.format_exc())
        return False


def model_cached(quality):
    """هل الموديل نزل خلاص على الجهاز؟ (كاش HuggingFace)"""
    try:
        base = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
        folder = MODEL_FOLDERS.get(str(quality), str(quality))
        root = os.path.join(base, "models--Systran--faster-whisper-" + folder)
        if not os.path.isdir(root):
            return False
        # الفولدر بيتعمل أول ما التنزيل يبدأ، فبنشوف الملف نفسه وخلاص نزّل
        snapshots = os.path.join(root, "snapshots")
        if not os.path.isdir(snapshots):
            return False
        for name in os.listdir(snapshots):
            if os.path.exists(os.path.join(snapshots, name, "model.bin")):
                return True
        return False
    except Exception:
        return False


MODEL_REPO_PREFIX = "Systran/faster-whisper-"
# نفس الملفات اللي faster-whisper بيطلبها. التنزيل بتاعنا لازم يوصّل نفس
# المجموعة، مش مجموعة قريبة منها، وإلا الموديل ينزل ناقص والمكتبة ترجع تنزّله.
MODEL_ALLOW_PATTERNS = ("config.json", "preprocessor_config.json", "model.bin",
                        "tokenizer.json", "vocabulary.*")


def is_local_model(chosen):
    """الموديل اللي جاي مسار على القرص، مش اسم ننزّله.

    المسار فيه `/` زي اسم المستودع بالظبط، فمن غير التمييز ده `snapshot_download`
    بياخد `/home/.../subflow-whisper-small` على إنه repo id ويرفضه، والشغل
    بيقف عند أول تفريغ. الاختبارات بتدي الموديل كده، وكذلك أي حد بيشير لمجلد.
    """
    try:
        return os.path.isdir(str(chosen)) or os.path.isfile(str(chosen))
    except Exception:
        return False


def model_repo(chosen):
    """اسم المستودع اللي الموديل بيتنزّل منه."""
    name = str(chosen)
    if "/" in name:
        return name
    return MODEL_REPO_PREFIX + MODEL_FOLDERS.get(name, name)


def model_files(repo):
    """(اسم، حجم) لكل ملف في المستودع، من غير تنزيل. [] لو مش عارف."""
    try:
        import fnmatch
        from huggingface_hub import HfApi
        info = HfApi().model_info(repo, files_metadata=True)
        out = []
        for sibling in (getattr(info, "siblings", None) or []):
            name = getattr(sibling, "rfilename", "") or ""
            if not any(fnmatch.fnmatch(name, pattern) for pattern in MODEL_ALLOW_PATTERNS):
                continue
            size = getattr(sibling, "size", None)
            if size:
                out.append((name, int(size)))
        return out
    except Exception:
        diag.swallowed()
        return []


def _hub_folder(repo):
    return os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub",
                        "models--" + str(repo).replace("/", "--"))


def model_downloaded_bytes(repo):
    """البايتات اللي على القرص للمستودع ده، والملف اللي بيتنزّل دلوقتي.

    faster-whisper بينزّل بـtqdm مقفول (`tqdm_class=disabled_tqdm`)، فمفيش
    callback بيطلع منه. اللي بيزيد على القرص هو الحقيقة، والملف اللي لسه
    `.incomplete` هو اللي بيتنزّل دلوقتي.
    """
    blobs = os.path.join(_hub_folder(repo), "blobs")
    total = 0
    current = ""
    largest = -1
    try:
        for name in os.listdir(blobs):
            path = os.path.join(blobs, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            total += size
            if name.endswith(".incomplete") and size > largest:
                largest = size
                current = name[:-len(".incomplete")]
    except OSError:
        return 0, ""
    return total, current


def _hub_available():
    """هل عميل الـhub موجود؟ من غيره التطبيق مش قادر ينزّل بنفسه.

    faster-whisper بيعتمد عليه، فالمكتبة موجودة مع التطبيق؛ الغياب هنا معناه
    بيئة اختبار بتحلّ المكتبة نفسها. في الحالة دي التنزيل بيرجع للي كان:
    المكتبة بتنزّل لوحدها، **ومافيش أرقام بتطلع** - التطبيق مش بيعمل التنزيل
    فمش عنده حاجة يقول عنها، ومفيش سطر بيوعد بأرقام مش موجودة.
    """
    try:
        import huggingface_hub  # noqa: F401
        return True
    except Exception:
        return False


def _download_snapshot(repo):
    """التنزيل نفسه، في دالة لوحدها عشان التست يقدر يحلّها."""
    from huggingface_hub import snapshot_download
    return snapshot_download(repo, allow_patterns=list(MODEL_ALLOW_PATTERNS))


def fetch_model(chosen, emit=None, cancel=None, poll=0.5):
    """ينزّل الموديل، وبيقول اسم الملف والحجم اللي معاه واللي باقي.

    بيرجّع المسار المحلي اللي المكتبة تفتحه من غير ما تنزّل حاجة تانية.
    """
    if is_local_model(chosen):
        # مسار على القرص هو الموديل: مفيش تنزيل ومفيش أرقام نقولها.
        return str(chosen)
    repo = model_repo(chosen)
    files = model_files(repo)
    known = MODEL_SIZES_MB.get(str(chosen))
    if files:
        total = sum(size for _name, size in files)
    elif known:
        total = int(known) * 1024 * 1024
    else:
        total = 0
    name = files[0][0] if len(files) == 1 else ""
    box = {}

    def work():
        try:
            box["path"] = _download_snapshot(repo)
        except Exception as error:  # بيترفع بره، مش بيتبلع
            box["error"] = error

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    last = None
    last_percent = None
    while thread.is_alive():
        thread.join(poll)
        have, current = model_downloaded_bytes(repo)
        note = _download_note(repo, current or name, have, total)
        if emit is not None and note != last:
            last = note
            last_percent = _download_percent(have, total)
            try:
                emit(last_percent, note)
            except Exception:
                diag.swallowed()
        if cancel is not None and cancel():
            break
    thread.join()
    if "error" in box:
        raise box["error"]
    path = box.get("path") or ""
    # سطر الخلاصة بيتقال مرة واحدة. الحلقة ممكن تكون قالت 100% خلاص لما
    # البايتات وصلت، والسطر التاني كان بيطلع 100 تاني - واللي بيقرا الشاشة
    # بيشوف 100، 100، 3، 14، و«الدفعة خلصت» قبل ما التفريغ يبدأ.
    final = _download_note(repo, "", total, total)
    if emit is not None and last_percent != 100:
        try:
            emit(100, final)
        except Exception:
            diag.swallowed()
    return path


def _download_percent(have, total):
    if not total:
        return 0
    return int(max(0, min(100, round(float(have) * 100.0 / float(total)))))


def _download_note(repo, name, have, total):
    """السطر اللي المستخدم بيقراه: المستودع، والملف، والبايتات."""
    def mb(count):
        return "%.1f MB" % (float(count) / (1024.0 * 1024.0))
    where = repo if not name else "%s / %s" % (repo, name)
    if not total:
        return t("Downloading the model: %s - %s so far") % (where, mb(have))
    return t("Downloading the model: %s - %s of %s (%d%%)") % (
        where, mb(have), mb(total), _download_percent(have, total))


def model_args(settings):
    """مفاتيح WhisperModel حسب المكان المختار. أي مشكلة بترجع للمعالج.

    على المعالج: int8 هو الافتراضي زي 3.4.34. اتقاس على صوت المستخدم (100 ثانية،
    موديل small، نفس المكتبة) إن float32 بيطلع نفس التوقيت الغلط: 86% مدد صحيحة
    مقابل 87% لـint8، وبيبقى أبطأ 3 مرات. فالمفتاح موجود للمقارنة بس مش هو الحل.
    الحل هو word_timestamps في transcribe().
    """
    settings = settings or {}
    preference = str(settings.get("device", "cpu"))
    precise = str(settings.get("timing", "fast")) == "precise"
    cpu_type = "float32" if precise else "int8"
    if preference == "cpu":
        return {"device": "cpu", "compute_type": cpu_type}
    if preference == "cuda":
        if cuda_available():
            return {"device": "cuda", "compute_type": "float16"}
        return {"device": "cpu", "compute_type": cpu_type}
    # auto: الكارت لو موجود، وإلا المعالج
    if cuda_available():
        return {"device": "cuda", "compute_type": "float16"}
    return {"device": "cpu", "compute_type": cpu_type}


def is_avx_error(error):
    """هل الخطأ سببه فعلاً إن المعالج مش بيدعم AVX؟

    "dll load failed" لوحده مش دليل: بيحصل كمان لما Microsoft Visual C++
    Redistributable ناقص أو الـctranslate2 مش مكتمل. بنقول للمستخدم إن
    معالجه مش بيدعم AVX بس لو cpu_has_avx() قالت كده.
    """
    text = ((str(error) or "") + " " + repr(getattr(error, "args", ""))).lower()
    # "dll load failed" مش موجود هنا بقصد: ده مكوّن ويندوز ناقص، مش المعالج
    markers = ("illegal instruction", "0xc000001d", "avx", "not implemented",
               "current processor", "does not support avx")
    if is_missing_dll_error(error):
        return False
    if not any(marker in text for marker in markers):
        return False
    try:
        return not cpu_has_avx()
    except Exception:
        return "avx" in text


def download_reason(error):
    """يحوّل خطأ التنزيل لسبب قصير مفهوم للمستخدم."""
    try:
        import socket
        import urllib.error
        if isinstance(error, urllib.error.HTTPError):
            return t("the server answered with an error")
        if isinstance(error, urllib.error.URLError):
            return t("no internet connection")
        if isinstance(error, socket.timeout):
            return t("the connection timed out")
    except Exception:
        diag.swallowed()
    text = (str(error) or "").lower()
    if "timed out" in text or "timeout" in text:
        return t("the connection timed out")
    if "getaddrinfo" in text or "name or service" in text or "temporary failure" in text:
        return t("no internet connection")
    if "no space" in text or "errno 28" in text:
        return t("the disk is full")
    # الحزمة اللي بصمتها مش مطابقة، أو أكبر من المثبت، أو مالهاش بصمة في
    # البناء ده: التلاتة معناها «اللي وصل مش الحزمة المنشورة»، والمستخدم
    # لازم يعرف ده بدل ما يشوف «unknown reason» على عيب في التنزيل.
    if "pinned fingerprint" in text:
        return t("the package does not match the published one, so it was deleted")
    if "larger than the pinned package" in text:
        return t("the package is larger than the published one, so it was not installed")
    if "no pinned size and fingerprint" in text:
        return t("this build has no published size and fingerprint for that package")
    if "cancelled" in text or "canceled" in text:
        return t("cancelled")
    return t("unknown reason")


def ffsubsync_available():
    """هل مزامنة الترجمة متاحة؟ (مش مثبتة في بناء الحزمة)"""
    try:
        return importlib.util.find_spec("ffsubsync") is not None
    except Exception:
        return False


def demucs_available():
    """هل فصل الموسيقى متاح؟ (أداة اختيارية بتتثبت في فولدر المستخدم)

    الاستيراد لوحده مش كفاية: لو الموديل ما نزلش، العلامة بتقول كده والخيار
    بيفضل مقفول بدل ما يبان شغال ويفشل في أول فيديو.
    """
    try:
        if os.path.isdir(EXTRA_DIR) and EXTRA_DIR not in sys.path:
            sys.path.append(EXTRA_DIR)
        if importlib.util.find_spec("demucs") is None:
            return False
        return musicpack.model_ready(APP_DATA)
    except Exception:
        return False


def check_environment():
    """فحص سريع لكل الأدوات. بيرجع قايمة الناقص."""
    missing = []
    if tool_path("ffmpeg") is None:
        missing.append(t("ffmpeg: install it and add its bin folder to PATH"))
    if importlib.util.find_spec("faster_whisper") is None:
        missing.append(t("faster-whisper: run py -3.11 -m pip install faster-whisper"))
    if not HAS_DND:
        missing.append(t("tkinterdnd2: run py -3.11 -m pip install tkinterdnd2 (drag and drop will be off, the button still works)"))
    return missing


def console_python():
    """بايثون من غير w: pip و demucs محتاجين stdio سليم.

    البرنامج بيتشغّل بـ pythonw.exe (مفيش كونسول)، ولو شغّلنا pip بالـexe ده
    ممكن يفضل ساكت أو يفشل من غير رسالة. فبنستخدم python.exe اللي جنبه.
    """
    exe = sys.executable or ""
    name = os.path.basename(exe).lower()
    if name.startswith("pythonw"):
        candidate = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(candidate):
            return candidate
    if not exe:
        return "python"
    return exe


def demucs_device(settings):
    """Demucs ياخد نفس اختيار التشغيل: كارت لو مختار ومتاح، ومعالج لو مختار،
    وتلقائي بيسيبه يختار بنفسه (torch بيستخدم الكارت لو شايفه)."""
    choice = str((settings or {}).get("device", "auto"))
    if choice == "cpu":
        return ["-d", "cpu"]
    if choice == "cuda":
        return ["-d", "cuda"] if cuda_available() else ["-d", "cpu"]
    return []


# Demucs 4.0.1 uses Python random.randint for its default time shift.
# Seed in the child, keeping the shift and making it repeatable on one stack.
DEMUCS_SHIFT_SEED = 0


def demucs_command(args):
    """Run Demucs in a separate process with a repeatable time shift."""
    if FROZEN:
        return [sys.executable, "--demucs"] + list(args)
    script = ("import random,runpy;random.seed(%d);"
              "runpy.run_module('demucs',run_name='__main__',alter_sys=True)"
              % DEMUCS_SHIFT_SEED)
    return [console_python(), "-c", script] + list(args)


def _run_demucs_cli(args):
    import random
    import runpy

    random.seed(DEMUCS_SHIFT_SEED)
    sys.argv = ["demucs"] + list(args)
    runpy.run_module("demucs", run_name="__main__", alter_sys=True)


def demucs_env():
    """بيحدد خيوط torch على أنوية حقيقية تقريبًا، وبيخلي الإضافات تسبق المدمج."""
    env = dict(os.environ)
    try:
        cores = max(1, min(6, (os.cpu_count() or 2) // 2))
    except Exception:
        cores = 4
    env["OMP_NUM_THREADS"] = str(cores)
    env["MKL_NUM_THREADS"] = str(cores)
    existing = env.get("PYTHONPATH", "")
    if EXTRA_DIR not in existing.split(os.pathsep):
        env["PYTHONPATH"] = EXTRA_DIR + (os.pathsep + existing if existing else "")
    return env


def _end_process(proc):
    """بيموّت الأمر وكل اللي طلّعه معاه، بالهوية اللي اتسجلت وقت الولادة.

    القتل هنا ما بيحلّش المجموعة: `childproc.kill_tree` بيستخدم الهوية اللي
    `childproc.spawn` سجّلها وقت ما الأب كان لسه حي. حلّها وقت القتل كان
    بيفشل لو الأب مات الأول (ffmpeg بيخرج ويسيب الـencoder)، والرمي المبلوع
    كان بيسيب الشجرة عايشة والشخص فاكر الشغل وقف.

    و`KillFailed` بيطلع من هنا، مش بيتبلع: النداء اللي فوق لازم يعرف إن القتل
    ما اتعملش بدل ما ياخد انطباع إنه نجح.
    """
    childproc.kill_tree(proc)


def _group_cpu_seconds(pid):
    """ثواني المعالج اللي صرفتها العملية دي واللي طلّعته، أو None لو مش مقدرين نقيس.

    على POSIX بنقرا /proc لمجموعة العمليات اللي الأمر اتشغّل فيها
    (start_new_session)، فالمجموع بيغطي الأب وأبنائه. على ويندوز مفيش /proc،
    فبنستخدم GetProcessTimes على مقبض العملية (ctypes من المكتبة القياسية،
    من غير أي اعتمادية) وبنضيف أبناءها المباشرين من Toolhelp snapshot.

    لو مقدرناش نقيس بنرجع None، والنداء بيفضل على السلوك القديم - الحكم على
    الناتج - بدل ما يخمّن إن العملية شغالة.
    """
    if WINDOWS:
        return _windows_cpu_seconds(pid)
    if not os.path.isdir("/proc"):
        return None
    try:
        pgid = os.getpgid(pid)
        ticks = float(os.sysconf("SC_CLK_TCK"))
    except Exception:
        return None
    total = 0.0
    try:
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                with open("/proc/%s/stat" % name, "r", encoding="utf-8",
                          errors="replace") as handle:
                    fields = handle.read().rsplit(")", 1)[1].split()
            except Exception:
                continue
            # بعد اسم العملية: state ppid pgrp ... utime stime
            if len(fields) < 15 or int(fields[2]) != pgid:
                continue
            total += (int(fields[11]) + int(fields[12])) / ticks
    except Exception:
        return None
    return total


def _windows_cpu_seconds(pid):
    """نفس القياس على ويندوز: العملية اللي شغّلناها + أبناؤها المباشرين.

    GetProcessTimes بيرجّع وقت النواة ووقت المستخدم بمضاعفات 100 نانوثانية.
    الأبناء المباشرين من Toolhelp snapshot: demucs بيشغّل بايثون تاني، فمن
    غيرهم القياس بيقول «واقفة» عن عملية شغالة.
    """
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except Exception:
        return None
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TH32CS_SNAPPROCESS = 0x00000002

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD),
                    ("dwHighDateTime", wintypes.DWORD)]

    class PROCESSENTRY32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]

    def cpu_of(handle):
        created, exited, kernel, user = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        if not kernel32.GetProcessTimes(handle, ctypes.byref(created),
                                        ctypes.byref(exited), ctypes.byref(kernel),
                                        ctypes.byref(user)):
            return 0.0
        def seconds(ft):
            return ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7
        return seconds(kernel) + seconds(user)

    total = 0.0
    try:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if handle:
            total += cpu_of(handle)
            kernel32.CloseHandle(handle)
    except Exception:
        return None
    try:
        snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snapshot and snapshot != -1:
            entry = PROCESSENTRY32()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
            more = kernel32.Process32First(snapshot, ctypes.byref(entry))
            while more:
                if int(entry.th32ParentProcessID) == int(pid):
                    child = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False,
                                                 int(entry.th32ProcessID))
                    if child:
                        total += cpu_of(child)
                        kernel32.CloseHandle(child)
                more = kernel32.Process32Next(snapshot, ctypes.byref(entry))
            kernel32.CloseHandle(snapshot)
    except Exception:
        return None
    return total


def _still_working(proc, sample_seconds=0.5):
    """الأمر بيسكت بس شغال؟ - الحكم على المعالج مش على الناتج.

    ffmpeg وdemucs بيكتبوا وهم شغالين، فالسكوت الطويل عادة يعني وقفة. بس مش
    دايماً: خطوة بتفك ضغط أو بتحسب في صمت، وقتلها بيضيّع شغل حقيقي. البوابة
    دي بتسأل السؤال الصح - «لسه بتاكل معالج؟» - ولو مقدرناش نقيس بترجع False،
    يعني السلوك القديم، مش تخمين.
    """
    first = _group_cpu_seconds(proc.pid)
    if first is None:
        return False
    time.sleep(sample_seconds)
    second = _group_cpu_seconds(proc.pid)
    if second is None:
        return False
    return second > first + 0.01


class StoppedWhileQuiet(RuntimeError):
    """أمر سكت لحد ما مهلته خلصت وهو مش بيعمل حاجة، فاتوقف.

    بيحمل الجملة اللي الشخص بيقراها (رسالة مؤجلة) وأسماء اللي كان اتحفظ، عشان
    اللي بيمسك الخطأ يقول الاتنين من غير ما يعيد القياس.
    """

    def __init__(self, note, kept):
        RuntimeError.__init__(self, render(note))
        self.note = note
        self.kept = kept


def kept_parts(folder):
    """أسماء اللي اتحفظ من الشغل في فولدر التشغيل لحد دلوقتي."""
    if not folder:
        return []
    out = []
    for name in SAVED_WORK_NAMES:
        try:
            if os.path.exists(os.path.join(folder, name)):
                out.append(name)
        except OSError:
            diag.swallowed()
    return out


def quiet_wait_words(seconds):
    """الانتظار بالكلام: عُشر تحت الثانية، وصحيح فوقها، ومفرد عند الواحدة.

    «0 ثانية» جملة مالهاش معنى، و«1 seconds» غلط، و`round` بتقرّب للزوجي فبتخلي
    2.5 تبقى 2 و3.7 تبقى 4 من غير قاعدة مكتوبة. القاعدة هنا: تحت الثانية
    بالعُشر، وفوقها التقريب لفوق عند النص (2.5 تبقى 3، و3.7 تبقى 4)، والواحدة
    مفرد. والجملة نفسها بتحط الكلام ده في مكانها، فالشخص بيقرا «0.5 seconds»
    أو «1 second» أو «3 seconds».
    """
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        value = 0.0
    if value < 1:
        return render(msg("%.1f seconds", value))
    whole = int(math.floor(value + 0.5))
    if whole == 1:
        return render(msg("1 second"))
    return render(msg("%d seconds", whole))


def stopped_note(seconds, command, kept):
    """جملة التوقف: إنه اتوقف، وبعدها إيه اللي فضل - أو إن مفيش حاجة فضلت."""
    wait = quiet_wait_words(seconds)
    if kept:
        return msg("The command stopped responding (no output for %s) and was "
                   "stopped: %s. What it had already finished is kept: %s",
                   wait, command, ", ".join(kept))
    return msg("The command stopped responding (no output for %s) and was "
               "stopped: %s. It had written nothing yet, so nothing was kept.",
               wait, command)


def _say(on_status, note):
    """الشاشة مش جزء من النتيجة: فشل التحديث ما يوقفش الشغل."""
    if on_status is None:
        return
    try:
        on_status(note)
    except Exception:
        diag.swallowed()


class FFmpegProgress:
    """تقدّم ffmpeg من -progress pipe:1: الثواني المنجزة والسرعة، من غير رقم مخترع.

    ffmpeg بيكتب بلوك من الأسطر - out_time_us، out_time، speed - وبيسده بسطر
    progress. البلوك هو اللي بيتقرا مش السطر: النسبة اللي بتتحسب من out_time
    لوحدها بتوصل قبل speed، فتقدير الوقت الباقي بيبقى قسمة على سرعة لسه ما
    اتقاستش. الشريط بيتحرك على بلوك مقفول، ومعه وقت وسرعة من نفس اللحظة.
    """

    def __init__(self, total_seconds=0.0):
        self.total = max(0.0, float(total_seconds or 0.0))
        self.done = 0.0
        self.speed = None

    def feed(self, line):
        """سطر من ffmpeg → True لما البلوك يقفل وفيه وقت مقروء."""
        text = str(line or "").strip()
        if not text or "=" not in text:
            return False
        key, _, value = text.partition("=")
        value = value.strip()
        if key in ("out_time_us", "out_time_ms"):
            try:
                self._advance(int(value or 0) / 1000000.0)
            except ValueError:
                return False
            return False
        if key == "out_time":
            seconds = parse_time(value)
            if seconds is not None:
                self._advance(seconds)
            return False
        if key == "speed":
            self.speed = parse_speed(value)
            return False
        return key == "progress" and self.done > 0.0

    def _advance(self, seconds):
        """الوقت بيتقدّم بس. سطر مقطوع (خط أنبوب اتقطع في نصه) بييجي رقم صغير
        شكله سليم - `out_time_us=2500` هو 0.0025 ثانية - والشريط كان بيرجع
        لورا لحد ما السطر الكامل يوصل. ffmpeg ما بيرجعش، فالقراءة كمان ما ترجعش.
        """
        self.done = max(self.done, max(0.0, float(seconds)))

    def share(self):
        """النسبة من طول الخطوة، أو None لو طولها مش معروف."""
        if self.total <= 0.0:
            return None
        return max(0.0, min(1.0, self.done / self.total))

    def remaining(self):
        """الثواني الباقية من السرعة المقاسة، أو None لو مفيش قياس."""
        if self.total <= 0.0 or not self.speed or self.speed <= 0.0:
            return None
        return max(0.0, (self.total - self.done) / self.speed)


def parse_speed(value):
    """speed=1.23x من ffmpeg → 1.23؛ N/A أو أي حاجة مش رقم → None."""
    text = str(value or "").strip().lower().rstrip("x").strip()
    try:
        speed = float(text)
    except ValueError:
        return None
    return speed if speed > 0.0 else None


def ffmpeg_progress_cmd(cmd):
    """نفس أمر ffmpeg ومعاه -progress pipe:1، فالتقدّم ييجي أرقام على الـstdout."""
    return [cmd[0], "-progress", "pipe:1", "-nostats"] + list(cmd[1:])


def run_cmd(cmd, job=None, cwd=None, on_line=None, tick=None, tick_every=1.0, timeout=None,
            env=None, idle_timeout=DEFAULT_IDLE_TIMEOUT, on_status=None):
    """يشغّل أمر من غير نافذة سوداء، وبيقبل الإلغاء.

    الغلاف ده بيضمن إن الـpipe بتتقفل في كل مسارات الخروج (عادي، إلغاء، مهلة، خطأ). قبل كده
    كانت بتتساب مفتوحة لحد الـGC: تسريب ملف مع كل أمر ffmpeg (ResourceWarning).

    timeout مدة كاملة، وidle_timeout مدة من غير ناتج. الاتنين موجودين لأن ffmpeg
    على فيلم طويل بياخد وقت طويل وهو شغال وسايب ناتج، والسكوت هو اللي بيفرّق
    بين «بطيء» و«واقف». الأوامر اللي بتسكّت الأداة (-loglevel error) لازم
    تعدّي idle_timeout أكبر، وإلا هتتقتل وهي شغالة.
    """
    holder = {}
    try:
        return _run_cmd(cmd, job, cwd, on_line, tick, tick_every, timeout, env, holder,
                        idle_timeout, on_status)
    finally:
        reader_thread, proc = holder.get("reader"), holder.get("proc")
        if reader_thread is not None:
            reader_thread.join(2)
        if proc is not None and proc.stdout is not None:
            try:
                proc.stdout.close()
            except Exception:
                diag.swallowed()


def _kill_or_say(proc):
    """بيقتل الشجرة، ولو القتل ما اتعملش بيقوله في السجل بدل ما يبلعه.

    الحالات اللي بتوصل هنا (مهلة، سكوت، إلغاء) هي نفسها اللي الشخص مستني
    فيها إن الشغل وقف؛ فشل القتل فيها هو الخبر، مش تفصيلة.
    """
    try:
        _end_process(proc)
    except Exception as error:
        log("Kill failed, the tree may still be running: %s" % error)
        raise


def _run_cmd(cmd, job, cwd, on_line, tick, tick_every, timeout, env, holder, idle_timeout,
             on_status=None):
    global LAST_COMMAND
    LAST_COMMAND = " ".join(cmd)
    log("Command: " + LAST_COMMAND)
    # الولادة بتمر بالمالك: العلامات اللي بتخلي الشجرة قابلة للقتل، والهوية
    # بتتسجّل هنا وقت ما الأب لسه حي - مش وقت القتل.
    proc = childproc.spawn(
        cmd,
        env=env,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    holder["proc"] = proc
    if job is not None:
        job["proc"] = proc

    chunks = []
    # آخر مرة الأمر كتب حاجة: الحكم بين «بطيء» و«واقف»
    alive = {"last": time.time()}

    def reader():
        try:
            for line in proc.stdout:
                chunks.append(line)
                alive["last"] = time.time()
                if on_line is not None:
                    try:
                        on_line(line)
                    except Exception:
                        diag.swallowed()
        except (ValueError, OSError):
            pass        # الـpipe اتقفلت من الغلاف بعد الإلغاء/المهلة

    reader_thread = threading.Thread(target=reader, daemon=True)
    holder["reader"] = reader_thread
    reader_thread.start()
    last_tick = time.time()
    started_at = time.time()
    while proc.poll() is None:
        now = time.time()
        if timeout and now - started_at > timeout:
            _kill_or_say(proc)
            log("Command timed out after %d seconds: %s" % (int(timeout), LAST_COMMAND))
            raise RuntimeError(t("The command took too long: ") + LAST_COMMAND)
        if idle_timeout and now - alive["last"] > idle_timeout:
            # السكوت مش دليل الوقفة لوحده: عملية بتاكل معالج لسه بتشتغل،
            # وقتلها هنا بيضيّع شغل حقيقي. البوابة بتقيس، والقياس هو اللي
            # بيمدّ المهلة - مش رقم أكبر مخمّن.
            if _still_working(proc):
                alive["last"] = time.time()
                note = msg("Still working, no output for %s: %s",
                           quiet_wait_words(idle_timeout), LAST_COMMAND)
                log(render(note))
                _say(on_status, note)
            else:
                _kill_or_say(proc)
                kept = kept_parts(cwd)
                note = stopped_note(idle_timeout, LAST_COMMAND, kept)
                log(render(note))
                _say(on_status, note)
                raise StoppedWhileQuiet(note, kept)
        if job is not None and job["cancel"].is_set():
            _kill_or_say(proc)
            raise Cancelled()
        if tick is not None and time.time() - last_tick >= tick_every:
            last_tick = time.time()
            try:
                tick()
            except Exception:
                diag.swallowed()
        time.sleep(0.2)

    proc.wait()
    reader_thread.join(5)       # نستنى القارئ يخلّص آخر الناتج قبل ما نجمّعه
    time.sleep(0.1)
    if job is not None:
        job["proc"] = None
    output = "".join(chunks)
    if job is not None and job["cancel"].is_set():
        raise Cancelled()
    if proc.returncode != 0:
        tail = output.strip().splitlines()[-5:]
        raise RuntimeError(" ".join(tail) or t("The command failed"))
    return output


def srt_time(seconds):
    if seconds < 0:
        seconds = 0
    total = int(round(seconds * 1000))
    hours, total = divmod(total, 3600000)
    minutes, total = divmod(total, 60000)
    secs, millis = divmod(total, 1000)
    return "%02d:%02d:%02d,%03d" % (hours, minutes, secs, millis)


# هل بنطلب من الموديل ساعة كلمات؟ القرار ده في مكان واحد، والاتنين اللي
# بيكتبوه في السجل بيقروه من هنا: سطر التشغيل وسطر البصمة. قبل كده سطر
# البصمة كان مكتوب فيه «off» بالحرف من قرار قديم، فكان بيقول عكس اللي التشغيل
# عمله في نفس الملف - وده اللي خلّى تشخيصين ياخدوا وقت في حاجة مش موجودة.
WORD_TIMESTAMPS = True


def fingerprint(rows, settings, duration=0):
    """بصمة التوقيت: سطر واحد بيخلّي أي تشغيلين قابلين للمقارنة.

    من غير أرقام التفريغ الخام، مفيش طريقة نعرف بيها إن المدد اتحولت لأرقام
    صحيحة، وده اللي ضيّع وقت في تشخيص عيب التوقيت.

    آخر كارت وطول الملف كمان في السطر: لو الـVAD مع word_timestamps نسي إزاحة
    القطعة، البدايات بترجع تقرب من الصفر والمدد تفضل شكلها معقول - المقارنة
    بين آخر كارت وطول الملف هي اللي بتكشف ده من غير ما نسمع الصوت.
    """
    try:
        total = len(rows)
        whole = 0
        zero_gap = 0
        longest = 0.0
        previous_end = None
        for start, end, _text in rows:
            # span مش duration: الاسم ده كان بيغطي على بارامتر duration،
            # فالسطر كان بيطبع طول آخر سطر بدل طول الملف.
            span = float(end) - float(start)
            if abs(span - round(span)) < 0.0005:
                whole += 1
            longest = max(longest, span)
            if previous_end is not None and abs(float(start) - previous_end) < 0.0005:
                zero_gap += 1
            previous_end = float(end)
        last_end = float(rows[-1][1]) if rows else 0.0
        log("Cue fingerprint: %d cues, %d whole-second durations, %d zero-gap transitions, "
            "longest %.2f s, last cue ends %.2f s, media duration %.2f s, "
            "compute_type=%s, word timestamps %s"
            % (total, whole, zero_gap, longest, last_end, float(duration or 0),
               model_args(settings).get("compute_type"),
               "on" if WORD_TIMESTAMPS else "off"))
    except Exception:
        log("Could not compute the cue fingerprint:\n" + traceback.format_exc())


def build_srt(rows):
    blocks = []
    index = 0
    for start, end, text in rows:
        line = " ".join(text.split())
        if not line:
            continue
        index += 1
        blocks.append(str(index))
        blocks.append("%s --> %s" % (srt_time(start), srt_time(end)))
        blocks.append(line)
        blocks.append("")
    return "\n".join(blocks)


def _transcription_model(settings, chosen, batch, note, working):
    """الموديل: مرة واحدة للدفعة، أو واحد للملف لما مفيش دفعة.

    تحميل الموديل أغلى من تفريغ ملف قصير، ودفعة من عشرة ملفات كانت بتحمّله عشر
    مرات. الدفعة بتملك الموديل، فتحريره بيحصل لما تقفل هي، مش لما حد يفتكر.
    """
    args = model_args(settings)
    if batch is not None:
        cached = batch.cached(chosen, args)
        if cached is not None:
            return cached
    from faster_whisper import WhisperModel
    # التنزيل بيحصل جوّه المكتبة من غير تقرير، فبنعمله هنا الأول لو الموديل
    # مش على الجهاز: الاسم والحجم والباقي بيتقالوا وهو بينزل، والمكتبة تفتح
    # الملف اللي نزل بدل ما تنزّل تاني في صمت.
    local = None
    if (not is_local_model(chosen) and not model_cached(chosen)
            and _hub_available()):
        local = fetch_model(chosen, working)
    with Ticker(working, 14, note):
        model = WhisperModel(local or chosen, local_files_only=bool(local), **args)
    if batch is not None:
        batch.remember(chosen, args, model)
    return model


def composed_output_names(name, include_partial=True):
    """كل أسماء التفريغ اللي `transcribed_output_name` ممكن يطلّعها للقاعدة دي.

    الأسماء بتتجمّع في مكان واحد (`transcribed_output_name`)، وكل قارئ بيبني
    اسم بإيده هو تعريف تاني ليه. الاتنين اللي كانوا كده هنا: `unique_base` كانت
    بتسأل عن `.srt` و`.txt` بس، فتشوف `clip.second-pass.srt` على إنها قاعدة
    حرة وتكتب فوقها؛ و`burn_flow` كانت بتخمّن `stem + ".srt"` فما كانتش
    بتلاقي `clip.second-pass.srt` وتطلب من الشخص يختار الترجمة بإيده - والملف
    موجود قدامه. الترتيب: العادي، بعدين المراجعة التانية، بعدين الجزء.
    """
    names = []
    for verdict in ("ok", "unknown"):
        if verdict != "ok" and not include_partial:
            # الجزء مش اسم محجوز: المحاولة الكاملة بتشيله، فاعتباره محجوز كان
            # بيخلي كل تشغيل تاني يكتب `clip_2` بدل ما يكمّل على نفس الاسم.
            continue
        for second in (False, True):
            srt = transcribed_output_name(name, verdict, second_pass=second)
            names.append(srt)
            names.append(os.path.splitext(srt)[0] + ".txt")
    return names


def unique_base(name):
    """اسم جديد من غير ما يمسح ملفات قديمة بنفس الاسم."""
    base = name
    counter = 2
    while any(os.path.exists(os.path.join(OUT_DIR, one))
              for one in composed_output_names(base, include_partial=False)):
        base = "%s_%d" % (name, counter)
        counter += 1
    return base


def subtitle_for_video(video):
    """ملف الترجمة الجاهز لنفس الفيديو، أو "" لو مفيش واحد في مجلد الإخراج.

    بيقرا الأسماء من `composed_output_names`، فملف زي `clip.second-pass.srt`
    بيتلاقى زي `clip.srt`: قبل كده كان التخمين `stem + ".srt"` بس، والبرنامج
    كان بيطلب من الشخص يختار الملف اللي هو شايفه في الفولدر.
    """
    stem = os.path.splitext(os.path.basename(video))[0]
    for name in composed_output_names(stem):
        if not name.endswith(".srt"):
            continue
        path = os.path.join(OUT_DIR, name)
        if os.path.exists(path):
            return path
    return ""


EXTRA_DIR = os.path.join(APP_DATA, "packages")
# حزمة فصل الموسيقى الاختيارية: نفس الفولدر للنسختين، والملفات في musicpack
DEMUCS_TEST_DIR = os.path.join(APP_DATA, "demucs-test")
PACKAGE_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._\-]*(\[[A-Za-z0-9,._\-]+\])?"
    r"([=<>!~]=?[A-Za-z0-9.*+!_\-]+(,[=<>!~]=?[A-Za-z0-9.*+!_\-]+)*)?$")


# حزم لو اتحدّثت لوحدها ممكن البرنامج يقف: "حدّث الكل" بيعدّي عليها
CORE_PACKAGES = {"ctranslate2", "faster-whisper", "av", "onnxruntime", "tokenizers", "numpy",
                 "torch", "torchaudio", "demucs", "pip", "setuptools", "wheel"}


def valid_package_names(text):
    """بيقسم اللي المستخدم كتبه لأسماء حزم. بيرفض أي حاجة شكلها خيار pip (بتبدأ بـ -)."""
    names = [part for part in re.split(r"[\s,;]+", str(text or "").strip()) if part]
    if not names or any(not PACKAGE_RE.match(name) for name in names):
        return []
    return names


def pip_command(args, install=False, download=False):
    """أمر pip. جوّه الحزمة مفيش بايثون: البرنامج نفسه بيشغّل pip بوضع --pip
    وبيحط الإضافات في فولدر المستخدم (حزم wheel بس).

    download=True للخطوة اللي بتنزّل الـwheels في فولدر مؤقت: مش بنضيف --path
    ولا --target، لأن الاتنين مش خيارات في `pip download`."""
    if FROZEN:
        command = [sys.executable, "--pip"] + list(args)
        if install:
            command += ["--target", EXTRA_DIR, "--only-binary=:all:"]
        elif not download:
            command += ["--path", EXTRA_DIR]
        return command + ["--disable-pip-version-check"]
    return [console_python(), "-m", "pip"] + list(args) + ["--disable-pip-version-check"]


EXTRA_LOCK = os.path.join(APP_DATA, "packages.lock.json")


class PackageLockError(Exception):
    """التركيب اتوقف لأن الملفات مش هي اللي المفروض تتركّب."""


def file_sha256(path):
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(block)
    return hasher.hexdigest()


def wheel_requirement(filename, digest):
    """`name==version --hash=sha256:...` من اسم الـwheel نفسه.

    اسم الـwheel بيبقى name-version-...whl، وفيه شرطة في الاسم بتتحول لـ_،
    فالاسم بيرجع للشكل اللي pip بيعرفه.
    """
    parts = filename[:-4].split("-")
    if len(parts) < 2:
        raise PackageLockError("unreadable wheel name: %s" % filename)
    return ("%s==%s --hash=sha256:%s" % (parts[0].replace("_", "-"), parts[1], digest),
            parts[0].replace("_", "-").lower(), parts[1])


def wheel_hashes(folder):
    """{wheel filename: sha256} لكل wheel نزل في الفولدر."""
    found = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".whl"):
            found[name] = file_sha256(os.path.join(folder, name))
    return found


def read_package_lock(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_package_lock(path, lock):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    # القفل بيتكتب ذريًا زي أي ملف تاني: قفل مقطوع بعد انقطاع كهربا معناه
    # بصمات ضايعة، والمرة الجاية بتقارن نفسها بحاجة نصّها مش موجود.
    with atomic_write(path, encoding="utf-8") as handle:
        json.dump(lock, handle, indent=1, sort_keys=True)


def install_locked(names, run=None, lock_path=None, log=None):
    """ينزّل الـwheels، يبصمهم، يركّب من البصمات، ويسجّل البصمات.

    القاعدة: كل حاجة بتتركّب من صفحة الحزم لازم تكون مقفولة بالنسخة وبالبصمة.
    خطوة التنزيل لوحدها مش كفاية - البصمة بتتحسب بعد التنزيل وبتتكتب في ملف
    قفل جنب البرنامج، فأي تركيب أو تحديث تاني لنفس الحزمة على الجهاز بيتقارن
    بالبصمة المسجلة، ولو الفهرس بقى بيقدّم ملف تاني بيرفض بصوت عالي.

    wheel بس: بناء من sdist على جهاز المستخدم أسوأ الحالتين، فلو مفيش wheel
    للجهاز ده بنقف ونقول، مش نكمّل بالطريقة التانية.
    """
    run = run or run_cmd
    names = [str(name) for name in (names or []) if str(name).strip()]
    if not names:
        raise PackageLockError("no package name was given")
    lock_path = lock_path or EXTRA_LOCK
    folder = tempfile.mkdtemp(prefix="subflow-packages-")
    try:
        # 1. التنزيل: الحزمة واعتمادياتها، كلها wheels.
        run(pip_command(["download", "--only-binary=:all:", "--timeout", "20",
                         "--retries", "1", "-d", folder] + names, download=True))
        hashes = wheel_hashes(folder)
        if not hashes:
            raise PackageLockError(
                "%s has no wheel for this machine, so nothing was installed."
                % ", ".join(names))
        # 2. البصمات: كل wheel نزل، مش بس اللي المستخدم كتبه.
        lock = read_package_lock(lock_path)
        lines = []
        recorded = {}
        for filename, digest in sorted(hashes.items()):
            requirement, package, version = wheel_requirement(filename, digest)
            earlier = lock.get(package)
            # قفل مكتوب بشكل قديم أو نص migration: التحقق مش ناقص، هو مستحيل.
            # بنقف ونقول أنهي حقل ناقص لأنهي حزمة، لأن السكوت هنا معناه تركيب
            # غير متحقق منه وهو شكله سليم - وده أسوأ من الفشل.
            if earlier is not None:
                # شكل قديم (بصمة لوحدها مش قاموس) بيتعامل كحقلين ناقصين،
                # مش كقفل سليم.
                entry = earlier if isinstance(earlier, dict) else {}
                missing = [field for field in ("version", "sha256")
                           if not str(entry.get(field) or "").strip()]
                if missing:
                    raise PackageLockError(
                        "the lock entry for %s has no %s, so it cannot be verified. "
                        "Nothing was installed. Delete %s and install again to write "
                        "a complete entry."
                        % (package, " or ".join(missing), lock_path))
            # نفس النسخة ببايتات مختلفة = حد بدّل الملف. نسخة جديدة ببايتات
            # مختلفة = تحديث، وده اللي المستخدم طلبه لما دوس «تحديث». المقارنة
            # بالنسخة الأول، لأن القفل اللي بيرفض أي بصمة جديدة بيقفل باب
            # التحديث من أول تركيب.
            if (earlier and str(earlier.get("version", "")) == version
                    and str(earlier.get("sha256", "")) != digest):
                raise PackageLockError(
                    "%s %s is a different file from the one this machine installed "
                    "before: the index now serves %s for the same version, and %s is "
                    "recorded. Nothing was installed."
                    % (package, version, digest[:12],
                       str(earlier.get("sha256", ""))[:12]))
            lines.append(requirement)
            recorded[package] = {"version": version, "sha256": digest,
                                 "wheel": filename}
        requirements = os.path.join(folder, "requirements.lock.txt")
        with atomic_write(requirements, encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        # 3. التركيب: من الفولدر اللي نزّلناه، بالبصمات، وبلا فهرس.
        run(pip_command(["install", "--no-index", "--find-links", folder,
                         "-r", requirements, "--require-hashes"], install=True))
        # 4. القفل بيفضل بعد التركيب: البصمات هي اللي بتتحقق في المرة الجاية.
        lock.update(recorded)
        write_package_lock(lock_path, lock)
        if log:
            log("Locked %d wheel(s) for %s" % (len(recorded), ", ".join(names)))
        return recorded
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def friendly_error(error):
    """رسالة مفهومة بدل كلام ffmpeg الخام. لو مش معروف بنرجّع الرسالة الأصلية."""
    if isinstance(error, qc.UnfillableSpan):
        # الجملة اللي Tk بيقولها للحالة دي نفسها، مش str(الخطأ) اللي بيطلع
        # «cue 1 at 0.00 s» بلا ساعة ولا تفسير.
        return unfillable_span_message(error)
    text = str(error)
    low = text.lower()
    if isinstance(error, ImportError) or "no module named" in low:
        # حزمة ناقصة: بنقول اسمها وإن صفحة الفحص بتثبتها، مش traceback إنجليزي
        missing = getattr(error, "name", "") or ""
        if not missing:
            found = re.search(r"no module named [\'\"]([^\'\"]+)", low)
            missing = found.group(1) if found else ""
        package = missing.split(".")[0] if missing else ""
        return t("A part of the program is missing (%s). The Check page installs it.") % (package or t("unknown"))
    if ("does not contain any stream" in low
            or "matches no streams" in low
            or "output file #0 does not contain" in low):
        return t("This file has no audio track, so there is nothing to transcribe")
    if "no such file or directory" in low:
        return t("The file was not found. It may have been moved or deleted")
    if ("moov atom not found" in low or "invalid data found when processing input" in low
            or "error opening input" in low):
        return t("This file is not a valid media file, or it is damaged")
    if "no space left on device" in low:
        return t("There is no free space left on the disk")
    return text


def fit_name(name, extra=24):
    """بيقصّر اسم الملف لو المسار الكامل هيعدّي حد ويندوز (260 حرف)."""
    room = 235 - len(OUT_DIR) - extra
    if room < 20:
        room = 20
    if len(name) > room:
        return name[:room].rstrip(" .")
    return name


# القاعدة في atomic_write، عشان التقرير اللي بره الواجهة يستخدم نفس الحاجة
unique_path = _atomic.unique_path


def human_seconds(seconds):
    seconds = int(max(0, seconds))
    minutes, secs = divmod(seconds, 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return msg("%d hours %d minutes", hours, minutes)
    if minutes:
        return msg("%d minutes %d seconds", minutes, secs)
    return msg("%d seconds", secs)


RUNS_DIR_NAME = "runs"
# اللي محاولة فاشلة بتسيبه عشان اللي بعدها تكمّل منه: الصوت المستخرج، الكاش،
# الصوت المنزوع الضوضاء، وفصل الموسيقى. الأسماء دي ثابتة عن قصد: المحاولة
# الجاية بتدور عليها في نفس المكان اللي كانت فيه قبل ما الفولدرات تتفرّق.
SAVED_WORK_NAMES = ("audio.wav", "cache.json", "speech_clean.wav", "sep", "transcript.json")
# فولدر تشغيل ما اتلمسش ٢٤ ساعة صاحبه مات من غير ما يقفل (Task Manager،
# كهربا). أطول تشغيل بيكتب في فولدره كل شوية، فالعمر ده مش ممكن يكون تشغيل حي.
STALE_RUN_SECONDS = 24 * 3600


def runs_root():
    """الفولدر اللي فيه فولدر شغل لكل تشغيل."""
    return os.path.join(WORK_DIR, RUNS_DIR_NAME)


def new_run_work():
    """فولدر شغل جديد للتشغيل ده، جوّه WORK_DIR ومش مشترك مع حد.

    قبل كده كل تشغيل كان بيكتب audio.wav وspeech_clean.wav وsep/ في نفس
    المكان. اللي كان بيمنع تشغيلين من إنهم يكتبوا على بعض هو فلاج في الواجهة
    (busy/locked) بتتذكره صفحتين، مش حاجة في الفولدر نفسه: أي مسار جديد يبدأ
    تشغيل من غير الفلاج كان بيدهس على الصوت اللي بيتفرّغ، ومسح شغل غيره في
    الآخر.
    """
    os.makedirs(runs_root(), exist_ok=True)
    return tempfile.mkdtemp(prefix="run-", dir=runs_root())


def _leftover_in_work(name):
    """اللي في WORK_DIR وبيتساب لما العملية تتقتل: فولدر حرق، أو شغل محفوظ."""
    return str(name).startswith("burn-") or name in SAVED_WORK_NAMES


def run_leftovers():
    """كل اللي القتل بيسيبه: فولدرات التشغيل، وفولدرات الحرق، والشغل المحفوظ.

    دالة واحدة للمسح وللقياس، عشان اللي بيتقال للمستخدم في صفحة التجهيز هو
    نفس اللي بيتشال فعلًا - قايمتين بيتفرّقوا مع الوقت يعني رقم بيكدب.
    """
    for folder, wanted in ((runs_root(), None), (WORK_DIR, _leftover_in_work),
                           (os.path.join(WORK_DIR, SAVED_DIR_NAME), None)):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if wanted is not None and not wanted(name):
                continue
            yield os.path.join(folder, name)


def sweep_stale_runs(now=None):
    """بيمسح مخلفات التشغيلات اللي ماتت من غير ما تقفل.

    التشغيل اللي بيقفل بيمسح فولدره بنفسه (نجح أو فشل)، فالفولدر اللي بيفضل
    معناه إن العملية اتقتلت من بره. من غير المسح ده كل قتل بيسيب نسخة صوت
    كاملة على القرص.

    والقتل بيسيب حاجتين تانيين في WORK_DIR: فولدر الحرق اللي فيه subs.srt،
    والشغل المحفوظ للاستكمال (الصوت والكاش والتفريغ). الاتنين كانوا بيفضلوا
    لحد أول تشغيل جديد - ولو المستخدم ما رجعش للملف ده، مفيش أول تشغيل جديد،
    فالصوت بيفضل على القرص بلا نهاية.
    """
    now = time.time() if now is None else now
    for path in run_leftovers():
        try:
            if now - os.path.getmtime(path) < STALE_RUN_SECONDS:
                continue
        except OSError:
            continue
        log("Removing what a killed run left behind: " + path)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            _remove_quietly(path)


def reserved_bytes():
    """قد إيه على القرص محجوز للاستكمال دلوقتي، بالبايت.

    الرقم ده هو اللي صفحة التجهيز بتقوله للمستخدم: الشغل اللي ممكن يتنضف لو
    خلّى البرنامج سايب ملف وراح، بدل ما يبقى على القرص من غير ما حد شايفه.
    """
    total = 0
    for path in run_leftovers():
        if os.path.isdir(path):
            for root, _dirs, files in os.walk(path):
                for name in files:
                    try:
                        total += os.path.getsize(os.path.join(root, name))
                    except OSError:
                        continue
        else:
            try:
                total += os.path.getsize(path)
            except OSError:
                continue
    return total


def ffsubsync_command(video, srt, target):
    """أمر المزامنة: جوّه الحزمة البرنامج بينده نفسه، وبرّه بينده موديول ffsubsync."""
    if FROZEN:
        return [sys.executable, "--ffsubsync", video, "-i", srt, "-o", target]
    return [console_python(), "-m", "ffsubsync.ffsubsync", video, "-i", srt, "-o", target]


def sync_subtitles(video, srt, job=None, on_status=None):
    """بيزامن ترجمة مع صوت الفيديو ويرجّع الملف الجديد اللي جنبها.

    من غير واجهة: نفس الأمر اللي زرار المحرر بينفّذه، عشان الخط التلقائي
    والزرار ما يختلفوش في الحاجة اللي بيتنادوا بيها.
    """
    target = str(srt) + ".synced.srt"
    job = job or {"cancel": threading.Event(), "proc": None}
    if on_status:
        on_status("Syncing the subtitles with the audio...")
    command = ffsubsync_command(video, srt, target)
    log("Syncing: " + " ".join(command))
    run_cmd(command, job)
    if not os.path.exists(target):
        raise RuntimeError("Sync failed: no output file")
    return target


def sync_for_burn(srt, video, settings, run=None, on_status=None):
    """القرار الواحد للمزامنة قبل الحرق، في الواجهتين.

    بيرجّع {"srt": الملف اللي الحرق يقراه، "synced": الملف المزامن أو ""،
    "missing": True لو الأداة مش موجودة، "reason": سبب الفشل أو ""}.

    القاعدة هنا مرة واحدة: المفتاح شغال افتراضيًا؛ الأداة الناقصة مش فشل
    ومش بتكلّف الحرق؛ الفشل بيتسجّل بسببه والحرق بيكمّل بالترجمة الأصلية؛
    والأصل ما بيتلمسش - المزامن بيتكتب جنبه.
    """
    result = {"srt": srt, "synced": "", "missing": False, "reason": ""}
    if not (settings or {}).get("sync_after", True):
        return result
    if not ffsubsync_available():
        result["missing"] = True
        result["reason"] = "ffsubsync is not installed"
        return result
    try:
        synced = (run or sync_subtitles)(video, srt, on_status=on_status)
    except Cancelled:
        raise
    except Exception as error:
        log("Syncing failed:\n" + traceback.format_exc())
        result["reason"] = str(error)[:300] or error.__class__.__name__
        return result
    result["srt"] = synced
    result["synced"] = synced
    return result


SAVED_DIR_NAME = "saved"


def saved_work_slot(video, settings):
    """الفولدر اللي محاولة سابقة سيبته لده الملف بعينه، بمفتاح من المصدر وإعداداته.

    قبل كده كان فيه مكان واحد في جذر WORK_DIR: أي تشغيل بياخد اللي فيه كأنه
    بتاعه، فأول ملف في الدفعة كان بيدّي صوته وكاشه للتاني، ومحاولة فاشلة كانت
    بتكتب خلطة في نفس المكان. المفتاح هو نفس هوية علامة التفريغ (المصدر
    والإعدادات اللي بتحدد اللي بيتستخرج)، فملف تاني - أو نفس الملف بإعدادات
    تانية - يبقى مكان تاني.
    """
    identity = _checkpoint_identity(video, settings)
    blob = json.dumps(identity, sort_keys=True, default=str, ensure_ascii=False)
    digest = hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]
    return os.path.join(WORK_DIR, SAVED_DIR_NAME, digest)


def saved_work_file(video, settings, name):
    """اسم واحد من اللي محاولة سابقة سيبته، في الفولدر اللي المحاولة الجاية بتدور فيه.

    النقل والاستخدام والاختبارات بيسألوا الدالة دي، عشان المسار ما يتكتبش في
    مكانين ويختلفوا بعد كده.
    """
    return os.path.join(saved_work_slot(video, settings), name)


def take_saved_work(work, video, settings):
    """بينقل اللي محاولة سابقة سيبته لده الملف لفولدر التشغيل ده.

    الحكم على إن اللي اتساب ينفع هو cache_reusable جوه التشغيل نفسه (بصمة
    الملف والإزاحة)؛ هنا بننقل بس، وبنقول في اللوج إيه اللي اتنقل.
    """
    moved = []
    for name in SAVED_WORK_NAMES:
        source = saved_work_file(video, settings, name)
        if not os.path.exists(source):
            continue
        try:
            shutil.move(source, os.path.join(work, name))
            moved.append(name)
        except Exception:
            diag.swallowed()
    if moved:
        log("Continuing from what an earlier attempt left: " + ", ".join(moved))
    return moved


def keep_work_for_retry(work, video, settings):
    """بيرجّع اللي ينفع نكمّل منه لمكان الملف ده، واللي المحاولة الجاية بتدور فيه."""
    slot = saved_work_slot(video, settings)
    try:
        os.makedirs(slot, exist_ok=True)
    except OSError:
        diag.swallowed()
    for name in SAVED_WORK_NAMES:
        source = os.path.join(work, name)
        if not os.path.exists(source):
            continue
        target = saved_work_file(video, settings, name)
        try:
            if os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)
            else:
                _remove_quietly(target)
            shutil.move(source, target)
        except Exception:
            diag.swallowed()


def translated_output(name, target, offenders, rows, duration, recorded=None):
    """اسم ملف الترجمة والحكم اللي اتقال عليه.

    الحكم والاسم في دالة واحدة عن قصد: لما الاتنين كانوا في مكانين، مسار
    الترجمة كان بيسأل الحكم ويرميه ويكتب الاسم من غيره - والاختبارات كانت
    هتفضل خضر لأنها بتشوف الاتنين لوحدهم.

    و`recorded` هو التقرير اللي التفريغ كتبه جنب الملف: هو الحكم اللي اتحسب
    على الصوت، والذيل فيه اتقاس بالكلام اللي بعده. من غيره الدالة بتحسب الحكم
    بالنسبة من الصفوف والمدة بس - والحكم بالنسبة بيسأل «الذيل طويل؟» مش «الذيل
    مقطوع؟»، فملف اتحكم عليه «مش مقطوع» كان بيتسمّى `.partial` من إعادة حساب
    بالنسبة. الاسم لازم يقول نفس اللي القرار قاله.
    """
    judged = dict(recorded) if recorded else qc.transcription_completeness(rows, duration or 0)
    verdict = str(judged.get("verdict") or "")
    return (translated_output_name(name, target, offenders, verdict=verdict), verdict,
            float(judged.get("coverage") or 0.0))


def transcribed_output_name(name, verdict, second_pass=False):
    """اسم ملف التفريغ: `.partial` لما الحكم يقول إن الملف ما اكتملش.

    الاسم هو اللي بيقراه الشخص في الفولدر، فالحكم لازم يوصله من غير إعادة
    حساب: نفس القاعدة اللي في اسم الترجمة، على نفس الحكم اللي القرار قاله.

    والمراجعة التانية علامة تانية في الاسم (`.second-pass`): سطر الحالة بيقول
    إن التفريغ ده جه من بصّة تانية، لكن سطر الحالة بيمرّ - والملف هو اللي
    بيفضل في الفولدر. من غير العلامة دي الشخص بيفتح ملف موسيقى ويلاقي فيه
    كلام مكتوب عادي، وما فيش حاجة تقول له إن الكلام ده جه من مراجعة مش متأكدة.
    العلامتين بيتجمعوا لو الاتنين اتحققوا.
    """
    partial = ".partial" if str(verdict or "") in ("truncated", "unknown", "hole") else ""
    unsure = ".second-pass" if second_pass else ""
    return "%s%s%s.srt" % (name, unsure, partial)


def translated_output_name(name, target, offenders=0, verdict=""):
    """اسم ملف الترجمة بيوصف الصفوف اللي جواه.

    الملف المترجم كان بياخد اسم التفريغ وبس، فملف فيه كارت مداه أطول من نصه
    كان بيبان ناتج نضيف. العلامة دي بتتقال في الاسم نفسه، زي `.partial` في
    التفريغ، عشان اللي بيقرا الفولدر يعرف من غير ما يفتح الملف.
    """
    # والحكم على التغطية بيدخل الاسم زي `.partial` في التفريغ: ملف الترجمة اللي
    # صفوفه وقفت بدري مش ناتج نضيف، والاسم هو اللي بيقراه الشخص في الفولدر.
    partial = ".partial" if str(verdict or "") in ("truncated", "unknown", "hole") else ""
    return "%s_%s%s%s.srt" % (name, target, ".flagged" if offenders else "", partial)


@contextlib.contextmanager
def burn_work_dir():
    """فولدر حرق خاص بمحاولة واحدة: subs.srt محدش تاني بيكتبه.

    التلاتة اللي بيحرقوا (burn_subs، تاب الحرق، المعاينة) كانوا بيمسحوا
    WORK_DIR/burn ويكتبوا subs.srt جوّاه. حرقين في نفس الوقت معناه إن واحد
    فيهم بيمسح ملف الترجمة بتاع التاني وهو بيترمّز: لو التاني لسه بيفتح الملف
    بياخد نص الأول ويحرقه في فيديو تاني، ولو الأول خلص بيطلع خطأ ffmpeg مش
    مفهوم. الفولدر هنا بيتعمل وبيتمسح لوحده.
    """
    os.makedirs(WORK_DIR, exist_ok=True)
    path = tempfile.mkdtemp(prefix="burn-", dir=WORK_DIR)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _remove_quietly(path):
    """بيشيل الملف ويقول إنه شاله فعلًا.

    النداء بيرجع True/False عشان اللي شال حاجة يقدر يقولها: محاولة كاملة
    بتمسح الجزء اللي سابته المبتورة، والمسح من غير كلمة كان بيخلّي جملة
    المحاولة الأولى («الملف الجزئي اتحفظ») تبقى غلط من غير ما حد يقول.
    """
    try:
        if path and os.path.exists(path):
            os.remove(path)
            return True
    except Exception:
        diag.swallowed()
    return False


# الحاويات اللي بنسيب فيها النسخة النضيفة، والكوديك اللي كل واحدة بتقبله
# للصوت اللي بيتكتب (الصوت المنزوع الضوضاء wav، فلازم يتكوّد).
CONTAINER_AUDIO = {
    ".mp4": ("aac", "192k"),
    ".m4v": ("aac", "192k"),
    ".mov": ("aac", "192k"),
    ".mkv": ("aac", "192k"),
    ".avi": ("libmp3lame", "192k"),
    ".webm": ("libopus", "160k"),
}
# كل حاوية والفيديو اللي بتقبله بالنسخ المباشر. اللي مش في القايمة ده بتروح
# mkv، لأن mkv هي الوحيدة اللي بتاخد أي كوديك بالنسخ.
CONTAINER_VIDEO = {
    ".mp4": ("h264", "hevc", "av1", "mpeg4", "vp9"),
    ".m4v": ("h264", "hevc"),
    ".mov": ("h264", "hevc", "mpeg4", "prores"),
    ".avi": ("mpeg4", "h264"),
    ".webm": ("vp8", "vp9", "av1"),
}
COPY_CONTAINERS = tuple(CONTAINER_AUDIO)


def video_codec(path):
    """كوديك الفيديو في الملف، أو None لو ffprobe مش موجود أو مش قادر يقول."""
    name = str(path or "")
    try:
        stat = os.stat(name)
        key = "%s|%d|%d" % (os.path.abspath(name), stat.st_size, int(stat.st_mtime))
    except Exception:
        key = os.path.abspath(name)
    if key in _VIDEO_CODEC_CACHE:
        return _VIDEO_CODEC_CACHE[key]
    codec = None
    try:
        probe = tool_path("ffprobe")
        if probe:
            done = subprocess.run(
                [probe, "-v", "error",
                 "-select_streams", "v:0",
                 "-show_entries", "stream=codec_name",
                 "-of", "csv=p=0", name],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW, timeout=30)
            if done.returncode == 0:
                text = (done.stdout or b"").decode("utf-8", "replace").strip()
                codec = text.splitlines()[0].strip().lower() if text else None
    except Exception:
        log("Could not read the video codec:\n" + traceback.format_exc())
    _VIDEO_CODEC_CACHE[key] = codec
    return codec


def clean_copy_plan(video):
    """امتداد النسخة النضيفة وكوديك صوتها: اللي الأمر يقدر يكتبه فعلًا.

    الاسم بيتاخد من حاوية المصدر بس لو الحاوية دي بتاخد كوديك الفيديو بالنسخ
    وبتاخد الصوت اللي بنكتبه. WebM مش بتاخد AAC (ffmpeg بيخرج 234)، وmov مش
    بتاخد VP9، فالاتنين بيروحوا mkv. الاختيار ده بيتقاس في تست بيشغّل ffmpeg
    على webm حقيقي، مش على اسم الدالة.
    """
    suffix = os.path.splitext(str(video or ""))[1].lower()
    codec = video_codec(video)
    allowed = CONTAINER_VIDEO.get(suffix)
    if allowed and (codec is None or codec in allowed):
        audio, rate = CONTAINER_AUDIO[suffix]
        return suffix, ["-c:a", audio, "-b:a", rate]
    return ".mkv", ["-c:a", "aac", "-b:a", "192k"]


def clean_copy_suffix(video):
    """امتداد النسخة النضيفة بس، من نفس القرار."""
    return clean_copy_plan(video)[0]


PART_TEMP_AGE = 3600


def sweep_stale_parts(folder=None, now=None, max_age=PART_TEMP_AGE):
    """بيشيل حجوزات `.part-` القديمة من فولدر المخرجات.

    الملف المؤقت هو حجز الاسم نفسه: قتل العملية بيسيبه، والحجز اللي بعده
    بيفشل فياخد `clip_clean_2` - وده اسم قايمة المخارج مش بتعرفه. فالتشغيل
    الجديد بينضّف اللي سابه قتل قديم، وبيسيب أي حجز أحدث من ساعة عشان ما
    يلمسش تشغيل شغال دلوقتي.
    """
    folder = folder or OUT_DIR
    now = time.time() if now is None else now
    removed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        if not str(name).startswith(".part-"):
            continue
        path = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(path) < max_age:
                continue
        except OSError:
            continue
        _remove_quietly(path)
        removed += 1
    return removed


def _build_clean_copy(ffmpeg, video, speech, name, job, on_status, extras, fallbacks):
    """النسخة النضيفة: اسم محجوز، كتابة على ملف مؤقت، والاسم النهائي بعد النجاح."""
    suffix, audio_args = clean_copy_plan(video)
    wanted = os.path.join(OUT_DIR, name + "_clean" + suffix)
    path, temp = claim_output(wanted)
    try:
        run_cmd([ffmpeg, "-y", "-i", video, "-i", speech,
                 "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy"]
                + audio_args + ["-shortest", temp], job)
        # الاسم النهائي بيتولد بعد نجاح الأمر بس: قتل العملية في النص بيسيب
        # الملف المؤقت، مش ملف ناقص لابس اسم ناتج جاهز.
        os.replace(temp, path)
        extras.append(path)
        return path
    except Cancelled:
        _remove_quietly(temp)
        raise
    except Exception:
        _output_failed(
            temp, fallbacks, filestate.NOTE_CLEAN,
            "Building the clean video failed:\n%s\nLast command: %s" % (
                traceback.format_exc(), LAST_COMMAND),
            on_status,
            "The clean-audio video could not be built, so this file has no clean copy")
        return ""
    except BaseException:
        # قتل أو قفل في نص الكتابة مش فشل خطوة: المؤقت بيتشال والاستثناء بيكمل
        # طريقه. من غير الفرع ده الملف المؤقت بيفضل لحد ما الحجز اللي بعده
        # ينضفه بعد ساعة، والاسم النهائي بياخد `_2` في الوقت ده.
        _remove_quietly(temp)
        raise


def _copy_audio_output(speech, name, on_status, extras, fallbacks):
    """نسخة الصوت المنفصلة، بنفس القاعدة: حجز، مؤقت، وبعدين الاسم النهائي."""
    wanted = os.path.join(OUT_DIR, name + "_audio.wav")
    path, temp = claim_output(wanted)
    try:
        shutil.copyfile(speech, temp)
        os.replace(temp, path)
        extras.append(path)
        return path
    except Cancelled:
        # الإلغاء مسار عادي مش فشل، وCancelled وارث من Exception
        _remove_quietly(temp)
        raise
    except Exception:
        _output_failed(
            temp, fallbacks, filestate.NOTE_AUDIO_COPY,
            "Copying the audio failed:\n%s" % traceback.format_exc(),
            on_status,
            "The audio copy could not be written, so this file has no separate audio")
        return ""
    except BaseException:
        _remove_quietly(temp)
        raise


def _output_failed(path, fallbacks, step, log_text, on_status, message):
    """المالك الوحيد لمخرج إضافي فشل: الملف يختفي والحالة تعرف.

    الملف الناقص بالاسم النهائي بيبان كأنه ناتج، واللي بيفتحه بيلاقي حاجة
    نص مكتوبة. فالفشل بيشيل الملف ويكتب الرمز اللي `filestate` بيقراه، عشان
    الحالة والملف يتغيّروا مع بعض مش واحد منهم بس.
    """
    _remove_quietly(path)
    fallbacks.append({"step": step, "reason": "failed"})
    if log_text:
        log(log_text)
    on_status(msg(message))


def unfillable_span_message(error, action=None):
    """الجملة اللي الشخص بيقراها لما الحفظ أو التصدير يرفض سطر مداه أطول من نصّه.

    جملتين، واحدة لكل فعل: اللي بيفشل في الحفظ ما يقولش «مش هنقدر نصدّر»،
    والاتنين بيقولوا رقم السطر ووقته عشان الشخص يلاقيه.
    """
    try:
        cue = int(getattr(error, "cue", 0) or 0)
        start = float(getattr(error, "start", 0.0) or 0.0)
    except Exception:
        cue, start = 0, 0.0
    verb = str(action or getattr(error, "action", "export") or "export").lower()
    if verb == "save":
        return t("Cannot save: line %d at %s claims a span its text cannot fill") % (
            cue, clock_text(start))
    return t("Cannot export: line %d at %s claims a span its text cannot fill") % (
        cue, clock_text(start))


def clock_text(seconds):
    """وقت زي الساعة 2:14، من غير كلام مترجم، عشان يتحرك أثناء الشغل."""
    seconds = int(max(0, seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%d:%02d" % (minutes, secs)


class Ticker:
    """بيبلّغ الواجهة كل ثانية أثناء خطوة طويلة.

    من غير كده الشريط بيقف مكانه والعمر بيعدّي، والمستخدم ما بيعرفش إذا كان
    البرنامج شغال ولا اتعلّق.
    """

    def __init__(self, emit, percent, note, every=1.0):
        self.emit = emit
        self.percent = percent
        self.note = note
        self.every = every
        self._stop = threading.Event()

    def _loop(self):
        while not self._stop.wait(self.every):
            try:
                self.emit(self.percent, self.note)
            except Exception:
                diag.swallowed()

    def __enter__(self):
        try:
            self.emit(self.percent, self.note)
        except Exception:
            diag.swallowed()
        threading.Thread(target=self._loop, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        return False


def cache_reusable(cache, signature, offset):
    """ينفع نكمل من wav اتحفظ في محاولة سابقة؟

    الإزاحة بتتحفظ جنب المفتاح مش جواه. لما كانت جوّه المفتاح، المقارنة كانت
    بترجع False كل مرة والكاش كان ميت: أي إلغاء أو قفل كان بيرجّع المستخدم
    يستخرج الصوت ويفصل الموسيقى من الأول.

    المفتاح = الملف نفسه (مسار + حجم + وقت تعديل). ولو الإزاحة المحفوظة مختلفة
    عن المقاسة دلوقتي، الـwav مش على نفس الخط الزمني، فمش بنعيد استخدامه.
    """
    stored = cache.get("signature") if isinstance(cache, dict) else None
    stored_offset = cache.get("audio_offset") if isinstance(cache, dict) else None
    try:
        same_offset = (stored_offset is not None
                       and abs(float(stored_offset) - float(offset)) < 0.001)
    except Exception:
        same_offset = False
    return bool(signature) and stored == signature and same_offset


TRANSCRIPT_SCHEMA = "subflow.transcript/v1"
# لو طريقة التفريغ نفسها اتغيّرت (نداء المولّد، الفلاتر، الترتيب)، النسخة دي
# بتتغيّر معاها فالكاش القديم ما بيتقراش. رقم في الكود، مش تاريخ.
TRANSCRIPT_VERSION = 1


def _file_stamp(path):
    """بصمة الملف اللي التفريغ اتغذّى عليه: حجمه ووقت تعديله."""
    try:
        return {"size": os.path.getsize(path), "mtime": int(os.path.getmtime(path))}
    except Exception:
        return None


def transcript_key(signature, offset, speech, settings):
    """مفتاح التفريغ: كل حاجة بتغيّر النص اللي بيطلع.

    المصدر (مسار/حجم/وقت) + إزاحته + الملف اللي المولّد سمعه فعلًا + الإعدادات
    اللي بتغيّر التفريغ نفسه. أي اختلاف = تفريغ تاني، ومفيش إعادة استخدام.
    """
    return {"schema": TRANSCRIPT_SCHEMA,
            "version": TRANSCRIPT_VERSION,
            "signature": signature,
            "audio_offset": round(float(offset or 0.0), 3),
            "speech": _file_stamp(speech),
            "language": str(settings.get("language") or ""),
            "quality": str(settings.get("quality") or settings.get("model") or ""),
            "device": str(settings.get("device") or ""),
            "denoise": bool(settings.get("denoise")),
            "demucs": bool(settings.get("demucs")),
            "skip_silence": bool(settings.get("skip_silence")),
            "model_by_language": bool(settings.get("model_by_language"))}


class CachedWord(object):
    """كلمة من محاولة سابقة بنفس الخصائص اللي المولّد بيرجّعها."""

    __slots__ = ("start", "end", "word")

    def __init__(self, start, end, word):
        self.start = start
        self.end = end
        self.word = word


class CachedSegment(object):
    """مقطع من محاولة سابقة: نفس الخصائص اللي التفريغ بيطلّعها، بلا موديل."""

    def __init__(self, record):
        self.start = float(record.get("start") or 0.0)
        self.end = float(record.get("end") or 0.0)
        self.text = str(record.get("text") or "")
        self.language = str(record.get("language") or "")
        self.avg_logprob = record.get("avg_logprob")
        self.no_speech_prob = record.get("no_speech_prob")
        self.compression_ratio = record.get("compression_ratio")
        self.words = [CachedWord(float(word[0]), float(word[1]), str(word[2]))
                      for word in record.get("words") or []]


def save_transcript(path, key, segments, mixed, window_langs, info, duration):
    """بيكتب التفريغ جنب الشغل، عشان محاولة بعد كده ما تعيدش فك الترميز."""
    payload = {"key": key,
               "mixed": bool(mixed),
               "window_langs": list(window_langs or []),
               "duration": float(duration or 0),
               "duration_after_vad": getattr(info, "duration_after_vad", None),
               "language": str(getattr(info, "language", "") or ""),
               "language_probability": getattr(info, "language_probability", None),
               "segments": [{"start": float(segment.start), "end": float(segment.end),
                             "text": str(segment.text),
                             "language": str(getattr(segment, "language", "") or ""),
                             "avg_logprob": getattr(segment, "avg_logprob", None),
                             "no_speech_prob": getattr(segment, "no_speech_prob", None),
                             "compression_ratio": getattr(segment, "compression_ratio", None),
                             "words": [[float(word.start), float(word.end), str(word.word)]
                                       for word in (getattr(segment, "words", None) or [])]}
                            for segment in segments]}
    try:
        with atomic_write(path, encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
    except Exception:
        # الكاش راحة مش نتيجة: فشل كتابته ما يوقفش الشغل
        diag.swallowed()


def load_transcript(path, key):
    """تفريغ محفوظ لو نفس الشغل بالظبط، وإلا None."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except Exception:
        return None
    if not isinstance(payload, dict) or payload.get("key") != key:
        return None
    if not isinstance(payload.get("segments"), list):
        return None
    return payload


MULTI_WINDOW_MIN = 45.0   # أقصر ملف يستاهل يتفرّغ بنوافذ بلغات مختلفة


class _ShiftedSegment(object):
    """مقطع من نافذة: وقته مطلق، وباقي خصائصه زي ما المولّد طلعها."""

    def __init__(self, segment, offset, language="", text=None):
        self._segment = segment
        self._offset = offset
        self.language = language
        self.text = text
        self._end = None

    def __getattr__(self, name):
        return getattr(self._segment, name)

    @property
    def start(self):
        return self._segment.start + self._offset

    @property
    def end(self):
        return self._end if self._end is not None else self._segment.end + self._offset

    def trim_to(self, boundary):
        """قص آخر السطر عند حد النافذة الجديدة: التراكب ما يبانش مرتين."""
        if boundary > self.start + 0.01:
            self._end = float(boundary)


CHECKPOINT_CUES = 20       # كل كام سطر بنحفظ نقطة استكمال
CHECKPOINT_OVERLAP = 0.5    # تراكب صغير عند نقطة الاستكمال، عشان كلمة على الحد


def _checkpoint_identity(video, settings):
    """هوية علامة التفريغ: المصدر وإعداداته، من غير اسم المخرج.

    التفريغ بيختار اسم مخرجه في كل محاولة (unique_base)، وعلامة مفتاحها اسم
    مخرج بتضيع بالظبط في الحالة اللي محتاجينها: محاولة وقفت في النص.
    """
    return resume_marker.fingerprint(video, None, settings)


def _saved_signals(video, settings):
    """إشارات الثقة المحفوظة مع السطور، لو المحاولة اللي قبلها كتبتها."""
    identity = _checkpoint_identity(video, settings)
    marker = resume_marker.read(WORK_DIR, video)
    if not marker or not resume_marker.matches(marker, identity):
        return []
    return resume_marker.signals(marker)


def _saved_rows(video, settings):
    """السطور اللي محفوظة من محاولة سابقة لنفس المصدر ونفس الإعدادات."""
    identity = _checkpoint_identity(video, settings)
    marker = resume_marker.read(WORK_DIR, video)
    if not marker:
        return []
    if not resume_marker.matches(marker, identity):
        # علامة لمصدر أو إعدادات تانية: مش بنكمّل عليها، وبنشيلها
        resume_marker.clear(WORK_DIR, video)
        return []
    return resume_marker.rows(marker)


def _save_checkpoint(video, settings, rows, complete=False, signals=None):
    return resume_marker.mark(WORK_DIR, video, _checkpoint_identity(video, settings),
                              len(rows), complete=complete, rows=rows,
                              signals=signals)


def completeness_rows(saved_rows, decoded_rows):
    """السطور اللي الحكم على اكتمال التفريغ بيتقال عليها: كل الملف.

    `decoded_rows` في محاولة مكمّلة هو الذيل بس: المولّد بيرجع من نقطة
    الاستكمال، فالصفوف اللي المحاولة اللي قبلها فرّغتها مش بتمر هنا. الحكم
    عليها لوحدها معناه إن الملف اتقاس على آخره - وفراغ في نصه، فيه كلام
    مسموع، ما حدش شافه. الحكم بيتقال على السطور المحفوظة والجديدة مع بعض.
    """
    return list(saved_rows or ()) + list(decoded_rows or ())


class _SavingSegments(object):
    """مولّد الموديل زي ما هو، ونقطة الاستكمال بتتكتب وهو بيتقرا.

    العيب اللي الكلاس ده موجود عشانه: `list(segments)` كان بيجمّع كل المولّد
    قبل حلقة الصفوف، فأي انهيار جوّه الموديل كان بيطلع من `list()` قبل ما
    أي سطر يتكتب - والحفظ الدوري اللي في الحلقة ما كانش بيوصل له أبدًا.

    الكلاس ده بيلف المولّد: كل مقطع بيعدّي زي ما هو (الحلقة هي اللي بتبني
    الصف، بمكان واحد)، والحلقة بتقول للسجل إن الصف ده اتقبل بـ`keep()`،
    فالحفظ بيحصل على الصفوف المقبولة فعلًا - مش على كل مقطع شافه الموديل.
    ولو المولّد وقع، بنحفظ آخر دفعة مكتملة **قبل** ما نرمي الاستثناء فوق،
    فالانهيار ما بيبلعش الشغل اللي خلص.
    """

    def __init__(self, segments, video, settings, saved_rows=(), saved_signals=()):
        self._segments = segments
        self._video = video
        self._settings = settings
        # السطور اللي خلصت في محاولة سابقة بتتبني هنا، مش في آخر الدالة: نقطة
        # الاستكمال بتتكتب من `self.rows`، فمحاولة مكمّلة بتبدأ فاضية كانت
        # بتكتب الـ20 سطر الجديدة فوق الـ500 اللي قبلها. انهيار تاني ساعتها
        # بيسجّل الذيل كأنه الشغل كله، والمحاولة اللي بعده بتكمّل من الذيل -
        # والمخرج النهائي بيطلع ذيل، وفحص الاكتمال بيقيس عليه.
        self.saved_rows = [tuple(row) for row in (saved_rows or ())]
        self.saved_signals = list(saved_signals or ())
        # الإشارات بتتحاذى مع السطور المحفوظة هنا، مرة واحدة، وبطول واحد: صف من
        # غير إشارة بياخد None (ومعناه «محدش قاسه»)، وإشارة زيادة ما بتتنقلش
        # لصف جديد. الحساب ده كان بعد الحلقة، والفرق بين العددين كان بيزحزح كل
        # إشارة سطر لتحت.
        aligned = self.saved_signals[:len(self.saved_rows)]
        self.signals = aligned + [None] * (len(self.saved_rows) - len(aligned))
        self.rows = list(self.saved_rows)
        self.segments = []
        self.saved_at = len(self.saved_rows)

    def __iter__(self):
        try:
            for segment in self._segments:
                # المولّد بيتقرا مرة واحدة: الصف بيتقبل في الحلقة زي ما هو،
                # والمقاطع بتتجمّع هنا عشان الكاش يتكتب بعد الحلقة على تفريغ
                # خلص، مش على تفريغ وقع في نصه.
                self.segments.append(segment)
                yield segment
        except BaseException:
            # الانهيار بيسيب اللي خلص: الحفظ قبل الرمي، مش بعده
            if len(self.rows) > self.saved_at:
                _save_checkpoint(self._video, self._settings, self.rows,
                                signals=self._signals_now())
                self.saved_at = len(self.rows)
            raise

    def _signals_now(self):
        """إشارات الصفوف اللي هتتكتب: واحدة لكل صف، بالترتيب اللي اتكتبوا بيه."""
        return list(self.signals)

    def keep(self, row, signal=None):
        """الحلقة بتقول إن الصف ده مقبول، ومعاه قياسه - الاتنين في خطوة واحدة.

        قبل كده الحلقة كانت بتقول `keep(row)` وبعدها تضيف الإشارة، فالحفظ اللي
        جوه `keep` بيكتب السطر الجديد من غير إشارته: النقطة بتطلع ٢٠ سطر و١٩
        إشارة، والمحاولة اللي بعدها بتحط القياس على السطر اللي بعده.
        """
        self.rows.append(row)
        self.signals.append(signal)
        if len(self.rows) % CHECKPOINT_CUES == 0:
            # النقطة بتتكتب والسطر اللي بعده لسه ما اتفرّغش، فمحاولة بتقع
            # بعد كده بترجع من هنا مش من الأول
            _save_checkpoint(self._video, self._settings, self.rows,
                                signals=self._signals_now())
            self.saved_at = len(self.rows)


def _clear_checkpoint(video):
    resume_marker.clear(WORK_DIR, video)


class _ShiftedSegment(object):
    """مقطع من نافذة: وقته مطلق، وباقي خصائصه زي ما المولّد طلعها."""

    def __init__(self, segment, offset, language="", text=None):
        self._segment = segment
        self._offset = offset
        self.language = language
        self.text = text
        self._end = None

    def __getattr__(self, name):
        return getattr(self._segment, name)

    @property
    def start(self):
        return self._segment.start + self._offset

    @property
    def end(self):
        return self._end if self._end is not None else self._segment.end + self._offset

    def trim_to(self, boundary):
        """قص آخر السطر عند حد النافذة الجديدة: التراكب ما يبانش مرتين."""
        if boundary > self.start + 0.01:
            self._end = float(boundary)


class _ResumedSegments(object):
    """مقاطع محاولة مكمّلة: أوقاتها مطلقة، ومجلد القص بيعيش لحد آخر مقطع.

    المولّد ما بيقبلش «ابدأ من ثانية»، فبنقص الصوت من آخر سطر محفوظ. القص
    بيسيب مجلد، والمجلد ما ينفعش يتشال قبل ما المقاطع تتقرا، فبيتشال في
    finally حول التكرار نفسه - سواء الشغل خلص أو وقع.
    """

    def __init__(self, folder, segments, offset, saved_rows, clip=None):
        self._folder = folder
        self._segments = segments
        # المسار بيفضل معروف لحد ما صاحب الكائن يخلص: المراجعة التانية على
        # محاولة مكمّلة بتفكّ ترميز الشريحة دي بالذات، فالمجلد ما ينفعش يتشال
        # بمجرد إن التكرار خلص.
        self.slice_path = clip or folder
        self._offset = offset
        self._last_end = float(saved_rows[-1][1]) if saved_rows else 0.0
        self._last_text = saved_rows[-1][2] if saved_rows else ""

    def release(self):
        """يشيل مجلد القص مرة واحدة، بعد آخر استعمال للمسار."""
        folder, self._folder = self._folder, None
        if folder:
            qc.remove_slice_folder(folder)

    def __iter__(self):
        first = True
        if True:
            for segment in self._segments:
                if segment.end + self._offset <= self._last_end + 1e-6:
                    continue          # السطر ده اتفرّغ في المحاولة اللي قبلها
                text = segment.text
                if first and self._last_text:
                    text = qc.drop_seam_repeat(self._last_text, text)
                if not str(text or "").strip():
                    continue
                first = False
                yield _ShiftedSegment(segment, self._offset,
                                      str(getattr(segment, "language", "") or ""), text)


def _resumed_transcribe(model, path, kwargs, saved_rows, duration, ffmpeg):
    """تفريغ من نقطة الاستكمال، أو من الأول لو مفيش نقطة أو القص فشل.

    بيرجّع (segments, info, resumed): resumed False معناها إن الموديل فرّغ
    الملف كله من أوله، فالسطور المحفوظة مالهاش لازمة - لو اتكتبت معاهم
    المخرج بيبدأ بجزء مكرر من النص.
    """
    start = float(saved_rows[-1][1]) - CHECKPOINT_OVERLAP if saved_rows else 0.0
    if start <= 0 or duration <= 0:
        return model.transcribe(path, **kwargs) + (False, None)
    sliced = qc.slice_audio(path, start, duration, ffmpeg=ffmpeg)
    if not sliced:
        log("Could not cut the audio at %.2f s to resume the transcription; "
            "starting it from the beginning" % start)
        return model.transcribe(path, **kwargs) + (False, None)
    folder, clip = sliced
    try:
        found, info = model.transcribe(clip, **kwargs)
    except Exception:
        qc.remove_slice_folder(folder)
        raise
    log("Resuming the transcription at %.2f s (%d line(s) are already done)"
        % (start, len(saved_rows)))
    tail = _ResumedSegments(folder, found, start, saved_rows, clip=clip)
    return tail, info, True, tail


def speech_silences(path):
    """فترات السكوت في ملف الصوت، من VAD الموديل نفسه مش من كشف طاقة.

    القطع في صمت ما بيقطعش كلمة. لو VAD مش متاح، القائمة فاضية والقطع بيبقى
    كل نافذة بتراكب.
    """
    try:
        from faster_whisper.audio import decode_audio
        from faster_whisper.vad import get_speech_timestamps
        intervals = get_speech_timestamps(decode_audio(path))
    except Exception:
        log("Window cut: no voice activity map, using the fixed cut:\n"
            + traceback.format_exc())
        return []
    spans = []
    previous_end = 0.0
    for interval in intervals:
        try:
            start = float(interval["start"]) / 16000.0
            end = float(interval["end"]) / 16000.0
        except (KeyError, TypeError, ValueError):
            continue
        if start > previous_end:
            spans.append((previous_end, start))
        previous_end = max(previous_end, end)
    return spans


def window_languages(model, path, windows, ffmpeg=None):
    """لغة كل نافذة بنداء خفيف: من غير تايم كودات وبأسرع شعاع.

    التكلفة: كل نافذة من نافذات الملف بتتفشّر مرة زيادة، حتى لو الملف طلع
    بلغة واحدة. يعني ملف ٦٠ ثانية في وضع auto بيدفع تفريغ كامل للنافذتين
    قبل ما يبدأ التفريغ الحقيقي. ده أرخص من تفريغ كل نافذة بلغتها، لكنه مش
    مجاني. التحسين المطروح بعدين: عيّنة قصيرة من كل نافذة لكشف اللغة بدل
    تفريغ النافذة كلها، لو اتقاس إنه أسرع.
    """
    languages = []
    for start, end in windows:
        sliced = qc.slice_audio(path, start, end, ffmpeg=ffmpeg)
        if not sliced:
            # نافذة مش اتقصت في الفحص معناها إننا مش عارفين لغتها، والملف
            # هيتفرّغ بلغة واحدة والنص التاني يطلع غلط من غير ما حد يقول.
            # الفحص هو الباب اللي بيقرر إذا كان الملف متعدد اللغات، فالفشل
            # فيه بيفشّل الملف بدل ما يخمّن
            raise RuntimeError(t("Could not cut the audio at %.0f s to check its language; "
                                 "the file was not transcribed.") % start)
        folder, clip = sliced
        try:
            _segments, info = model.transcribe(
                clip, beam_size=1, vad_filter=True, without_timestamps=True,
                condition_on_previous_text=False)
            languages.append(str(getattr(info, "language", "") or ""))
        except Exception:
            log("Window language probe failed at %.1f-%.1f s:\n%s"
                % (start, end, traceback.format_exc()))
            languages.append("")
        finally:
            qc.remove_slice_folder(folder)
    return languages


def windowed_transcribe(model, path, windows, kwargs, ffmpeg=None):
    """تفريغ كل نافذة بلغتها، والأوقات مطلقة، والتكرار على الحد بيتشال.

    بيرجّع (المقاطع, لغات النوافذ). المقطع بيحمل لغته، عشان الصف يعرف لغته
    بعد كده من غير ما يخمّنها من النص.
    """
    segments = []
    languages = []
    previous_text = ""
    for start, end in windows:
        sliced = qc.slice_audio(path, start, end, ffmpeg=ffmpeg)
        if not sliced:
            # نافذة مش اتقصت معناها كلام مش هيتفرّغ، والملف هيطلع ناقص
            # وكأنه سليم. الفشل بيقول سببه بدل ما يعدي في صمت
            raise RuntimeError(t("Could not cut the audio at %.0f s to transcribe it; "
                                 "the file was not transcribed.") % start)
        folder, clip = sliced
        try:
            part = {key: value for key, value in kwargs.items() if key != "language"}
            found, info = model.transcribe(clip, **part)
            language = str(getattr(info, "language", "") or "")
            languages.append(language)
            first = True
            for segment in found:
                text = segment.text
                if first and previous_text:
                    text = qc.drop_seam_repeat(previous_text, text)
                first = False
                shifted = _ShiftedSegment(segment, start, language, text)
                # حارس بالوقت: التراكب بيتفرّغ مرتين، والنص ممكن ما يتطابقش
                # (تهجئة مختلفة أو لغة مختلفة)، فالمقارنة بالنص لوحدها بتسيب
                # السطر مكرر في السكربتين. اللي بيحكم الوقت:
                # - سطر جوّه وقت اللي قبله بالكامل: بيتشال
                # - سطر بيبدأ جوه اللي قبله: اللي قبله بيتقص عند بدايته
                # - سطر بيبدأ جوه اللي قبله وبيكمّل بعده: اللي قبله بيتقص عند
                #   بدايته، وممكن السطرين يفضلوا بنفس النص، والحد ده معروف
                #   ومقبول لأن الوقت هو اللي بيحكم مش النص
                if segments:
                    last = segments[-1]
                    if shifted.start < last.end - 1e-6:
                        if shifted.end <= last.end + 1e-6:
                            continue
                        last.trim_to(shifted.start)
                segments.append(shifted)
            if segments:
                previous_text = segments[-1].text or previous_text
        finally:
            qc.remove_slice_folder(folder)
    return segments, languages


_FALLBACK_NAMES = {"demucs": "music separation", "denoise": "noise removal",
                   "clean_video": "clean video", "audio_copy": "audio copy"}


def _fallback_name(item):
    """اسم الخطوة بالكلام اللي بيتقال للشخص."""
    return _FALLBACK_NAMES.get(str(item.get("step")), str(item.get("step")))


def process_one(video, settings, job, on_status, on_progress, on_cue=None, batch=None):
    """Process one file. No speech is a normal result with empty subtitle paths.

    on_cue(start, end, text) بيتنادى لكل سطر مقبول وهو لسه بيتولّد، عشان
    الواجهة تعرض السطور وهي بتتكتب بدل ما تستنى الملف كله.

    كل تشغيل بيلاقي فولدر شغله، والفولدر بيتقفل في الآخر على أي طريق خروج:
    نجح → بيتمسح، فشل أو اتلغى → اللي ينفع نكمّل منه بيرجع للمسارات القديمة
    (SAVED_WORK_NAMES) عشان المحاولة الجاية تكمّل من غير ما تعيد استخراج ولا
    فصل، والفولدر بيتمسح برضه.
    """
    sweep_stale_runs()
    # حجز اسم سابه قتل قديم بيفضل واقف في وش الاسم النهائي
    sweep_stale_parts()
    work = new_run_work()
    take_saved_work(work, video, settings)
    try:
        return _process_one(video, settings, job, on_status, on_progress, on_cue, work,
                            batch=batch)
    except BaseException:
        keep_work_for_retry(work, video, settings)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


# موديل اختاره الشخص وجهاز ما يشيلهوش: الجملة بتقول الموديل والرقمين، لأن
# «الذاكرة مش كفاية» من غير رقمين مش معلومة تنفع حد. والصيغة منفصلة عن النص
# عشان المفتاح يفضل ثابت في lang.json مهما كانت الأرقام.
# الجملة واحدة للكل، والرقم هو أعلى قياس على أي صندوق - فـ«على الأقل» هي
# الكلمة الصح لكل موديل، لأن الرقم حد أدنى مش قياسًا نهائيًا لجهاز القارئ.
MODEL_TOO_LARGE = (
    "%s needs at least %d MB of memory - the highest any measurement has reached "
    "- and this machine has %d MB free. Choose a smaller model, or close what is "
    "using the memory and run it again.")

# جملة الاكتمال: المفتاح هو النص الإنجليزي اللي في lang.json، والصيغة
# الواحدة منفصلة لأن «آخر 1 ثانية» مش عربي ولا إنجليزي.
COMPLETENESS_TAIL_WORDS_LEFT = (
    "The transcript covers %.1f s of a %.1f s file, and there are words after the "
    "last line that were not transcribed. The partial subtitle was saved; check the "
    "file, and run it again if it should have more.")
# الثقب غير الذيل: كلام اتقاس في فراغ داخلي، أو فراغ طويل ما اتقاسش خالص.
# الملف موجود ومفيهوش الكلام اللي في النص، فالحكم مش «سليم» والملف بيتسمّى
# جزئي - والكلمتين مختلفتين حسب ما اتقاس ولا لأ، لأن «فيه كلام» و«ما اتقاسش»
# حاجتين مختلفتين، واللي بيقرا لازم يعرف هو في أنهي واحدة.
COMPLETENESS_HOLE_WITH_SPEECH = (
    "The transcript has a hole between %.1f s and %.1f s of a %.1f s file: there is "
    "speech there that was not transcribed. The partial subtitle was saved; run the "
    "file again to fill it.")
COMPLETENESS_HOLE_UNMEASURED = (
    "The transcript has a gap between %.1f s and %.1f s of a %.1f s file that could "
    "not be checked for speech, so the file cannot be called complete. The partial "
    "subtitle was saved; run the file again.")
# نقطة القطع اللي الذيل بيتقاس بيها: بتتظاهر في الاختبار عشان الخطوة دي
# لوحدها هي اللي الـharness مش قادر يعملها، والباقي كود البرنامج.
_slice_for_tail = qc.slice_audio


def _tail_words_left(model, audio, last_end, duration):
    """الكلام اللي في الذيل وما اتفرّغش: (نص، اتفحص؟، ثواني الكلام في الذيل).

    النص "" معناه إن الذيل اتفحص ومطلعش كلام، والتاني None معناه إن السؤال
    ما اتسألش. `checked` بتقول أي واحد فيهم حصل، لأن الاتنين كانوا بيرجعوا
    None وده اللي خلّى الفشل يبان زي الصمت: الموديل كان بياخد (مجلد، ملف) بدل
    مسار، بيرمي TypeError، والاستثناء بيتبلع فبيرجع None، والحكم بيفضل «مبتور»
    والملف بيقف من غير ما حد يعرف إن الفحص ما اشتغلش أصلًا.

    و`activity` هي اللي بتخلّي كلام الذيل دليلًا: الموديل بيكتب جملة واثقة على
    ذيل صامت، فالكلام لوحده مش دليل على إن فيه كلام اتساب. الرقم بيتقاس على
    نفس المقطع اللي اتدفرغ، بحكم الـVAD بتاع الموديل - مش بكشف طاقة، ومش
    إنزال للحكم بالصوت اللي اتشال.

    والقياس ده نداء تاني على نفس المقطع، فبيدفع تمن تفريغ الذيل مرتين - وده
    مقبول لأنه مش بيتشغّل غير لما يكون فيه كلام: ذيل ما طلعش فيه كلام بيرجع
    على طول، والقرار (الملف بيكمّل) ما بيعتمدش على رقم.

    القص بيرجّع (المجلد، الملف) والملكية معاه: المجلد بيتمسح هنا في finally على
    كل مسار، زي ما `qc.model_speech_seconds` بيعمل، والموديل بياخد مسار الملف
    نفسه - مش الزوج.
    """
    folder = None
    try:
        if model is None or not audio:
            return None, False, None
        if float(duration or 0.0) <= float(last_end or 0.0):
            return None, False, None
        ffmpeg = tool_path("ffmpeg")
        if not ffmpeg:
            return None, False, None
        made = _slice_for_tail(audio, float(last_end), float(duration), ffmpeg=ffmpeg)
        if not made:
            return None, False, None
        folder, clip = made
        segments, _info = model.transcribe(clip, vad_filter=False)
        text = " ".join(((getattr(segment, "text", "") or "").strip())
                        for segment in segments).strip()
        if not text:
            # مفيش كلام: القرار اتاخد خلاص (الملف بيكمّل بالتحذير المقاس)،
            # فالقياس مش بيتشغّل. الذيل الصامت هو الحالة الشائعة، ومضاعفة
            # تفريغه من غير سؤال مستحق هي التكلفة الوحيدة في الفحص ده.
            return text, True, None
        activity = qc.speech_seconds_in_clip(model, clip)
        if activity is None:
            # الكلام اتقرا، والقياس اللي بيديله معنى ما اتقاسش: الحكم مش
            # بيتاخد على كلام من غير قياس.
            return None, False, None
        return text, True, activity
    except Exception:
        diag.swallowed()
        return None, False, None
    finally:
        if folder:
            # المجلد اللي القص رجّعه، مش أبو الملف اللي شافه في المسار.
            try:
                qc.remove_slice_folder(folder)
            except Exception:
                diag.swallowed()


# الصوت اللي بعد آخر سطر وما اتفرّغش: خبر عن اللي اتقاس، من غير ادّعاء إنه
# كلام ومن غير ادّعاء إن التفريغ وقف. المفتاح هو نفس النص في lang.json.
COMPLETENESS_TAIL_ACTIVITY = (
    "There is audio after the last line that was not transcribed. Check it before "
    "translating or burning.")
COMPLETENESS_TAIL_UNCHECKED = (
    "The transcript covers %.1f s of a %.1f s file, and the last %.1f s could not "
    "be checked for words. The partial subtitle was saved; check the file, and run "
    "it again if it should have more.")



def _process_one(video, settings, job, on_status, on_progress, on_cue, work, batch=None):
    """البدن الحقيقي: كل مساراته في فولدر التشغيل اللي اتبعت له."""
    # اللغة اللي الترجمة والحرق بيقروا، وملف متعدد اللغات بيحسبها من نوافذه
    global LAST_DETECTED
    ffmpeg = tool_path("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(t("ffmpeg is not in PATH"))
    # الموديل اللي الجهاز ما يشيلهوش بيتقال قبل أول تفريغ: الموت في نص الملف
    # بيسيب ملفًا ناقصًا، والرفض هنا بيسيب الملف زي ما هو. وجهاز ما بنعرفش
    # ذاكرته ما بيتوقفش.
    too_large = qc.memory_refusal(settings.get("quality"))
    if too_large:
        raise RuntimeError(t(MODEL_TOO_LARGE) % (too_large["model"],
                                                 too_large["needs_mb"],
                                                 too_large["free_mb"]))

    name = fit_name(os.path.splitext(os.path.basename(video))[0])
    # القاعدة اللي المحاولة كانت هتكتب عليها قبل التفرّد: بقايا المحاولة
    # المبتورة بتتشال من عليها، وهي نفسها اللي بتخلي `unique_base` يختار
    # اسم تاني - فلو ما اتشالتش، المحاولة الجديدة بتكتب `clip_2` والملفين
    # القديمين بيفضلوا جنبه.
    wanted_name = name
    os.makedirs(OUT_DIR, exist_ok=True)
    name = unique_base(name)
    wav = os.path.join(work, "audio.wav")
    sep_dir = os.path.join(work, "sep")
    vocals = os.path.join(sep_dir, "htdemucs", "audio", "vocals.wav")
    cache_path = os.path.join(work, "cache.json")
    try:
        with open(cache_path, "r", encoding="utf-8") as handle:
            cache = json.load(handle)
    except Exception:
        cache = {}
    try:
        signature = {"video": os.path.abspath(video),
                     "size": os.path.getsize(video),
                     "mtime": int(os.path.getmtime(video))}
    except Exception:
        signature = {}
    # إزاحة الصوت: لو الصوت في الملف الأصلي بيبدأ بعد الصورة، الـwav بيبدأ من أول
    # عينة صوت، والحرق بيتم على خط زمن الحاوية، فالترجمة كلها بتطلع متقدمة بنفس
    # الإزاحة. بنقيسها ونسجّلها في كل تشغيل، حتى لو صفر، عشان الرقم يبقى معروف.
    offset, why = probe_audio_offset(video)
    log("Audio start offset: %.3f s (%s)" % (offset, why))
    reused = cache_reusable(cache, signature, offset)
    log("Saved stages from an earlier attempt: %s" % reused)

    started = time.time()
    total_seconds = duration_seconds(probe_video(video)[1]) or 0

    def report(percent, eta=None, note="", speed=None):
        """نسبة معروفة، ومعاها وقت متبقي وسرعة بس لو النسبة دي مقاسة فعلاً.

        الوقت بالثواني، مش جملة: اللي بيعرض هو اللي بيصيغه، والمكان اللي
        بيستقبل رقم بيقدر يعرضه، واللي بيستقبل جملة بيرميها.
        """
        on_progress(percent, eta, note, False, speed)

    def working(percent, note):
        """خطوة مش معروف طولها: الشريط بيلف وبنعدّ اللي عدّى، من غير رقم كدّاب."""
        on_progress(percent, None, note, True)

    def run_ffmpeg(cmd, low, high, note):
        """ffmpeg بخطوة معروفة الطول: بنقرا تقدّمه الحقيقي من -progress."""
        if not total_seconds:
            with Ticker(working, low, note):
                return run_cmd(cmd, job, on_status=on_status)
        tracker = FFmpegProgress(total_seconds)

        def on_line(text):
            if not tracker.feed(text):
                return
            share = tracker.share() or 0.0
            report(int(low + (high - low) * share), tracker.remaining(), note, tracker.speed)

        return run_cmd(ffmpeg_progress_cmd(cmd), job, on_line=on_line, on_status=on_status)

    if reused and os.path.exists(wav):
        on_status(msg("The extracted audio is from an earlier attempt, continuing from there"))
        report(10, None, msg("The extracted audio is from an earlier attempt, continuing from there"))
    else:
        on_status(msg("Extracting the audio"))
        audio_filters = []
        if offset > 0.05:
            audio_filters.append("adelay=%d:all=1" % int(round(offset * 1000.0)))
        elif offset < -0.05:
            audio_filters.append("atrim=start=%.3f,asetpts=PTS-STARTPTS" % (-offset))
        # نفس قاعدة الحرق، بنفس الدالة: ffmpeg لما يختار بنفسه بياخد أكتر
        # مسار فيه قنوات وأول واحد عند التعادل، والملف الواحد ما ينفعش
        # يتفرّغ من مسار ويتحرق على مسار تاني.
        extract = [ffmpeg, "-y", "-i", video, "-vn"]
        choice = chosen_audio_track(video)
        if choice is not None:
            place, tracks, why = choice
            track = tracks[place] or {}
            log("Extracting: audio track %d of %d (%s, %s channel(s)) - %s"
                % (place + 1, len(tracks), track.get("codec_name") or "?",
                   track.get("channels") or "?", why))
            extract += ["-map", "0:a:%d" % place]
        extract += ["-ac", "2", "-ar", "44100"]
        if audio_filters:
            extract += ["-af", ",".join(audio_filters)]
        extract.append(wav)
        run_ffmpeg(extract, 2, 10, msg("Extracting the audio"))
        cache = {"signature": signature, "audio_offset": round(offset, 3)}
        try:
            with open(cache_path, "w", encoding="utf-8") as handle:
                json.dump(cache, handle, ensure_ascii=False)
        except Exception:
            diag.swallowed()

    if is_audio(video) and has_video_stream(video):
        # اسمه صوت لكن جوّاه مسار فيديو: بنتعامل معاه كفيديو عادي
        log("This file has an audio extension but contains a video track - treating it as video")

    speech = wav
    # الصوت اللي الترجمة اتغذّت عليه فعلًا. الجملة الختامية بتتحسب من ده،
    # مش من قايمة الخطوات اللي فشلت: خطوة بتفشل وخطوة بعدها بتصلّح الصوت.
    speech_from = "original"
    # كل خطوة بتاكل من الصوت وبترجع للأصل بتتسجّل هنا. الحالة دي بتتكتب في
    # تقرير الثقة جنب الترجمة، مش في السجل بس: تشغيل على صوت ما اتنضّفش
    # لازم يبان في سجل الرن نفسه، مش في سطر حالة بيعدّي.
    # الرجوع للأصل بيفرق عن إن مخرج إضافي ما اتبناش:
    # - audio_fallbacks: الخطوة كانت هتغيّر الصوت اللي بيتفرّغ، فرجعنا للأصل.
    # - output_fallbacks: الصوت اللي بيتفرّغ ما اتغيّرش، بس مخرج إضافي ناقص.
    audio_fallbacks = []
    output_fallbacks = []
    # طلب المستخدم ما يتغيّرش: لو الأداة مش موجودة بنشرحها للرن ده بس،
    # وما نكتبش False في الإعدادات (كان بيتمسح اختياره مع أول حفظ)
    want_demucs = bool(settings.get("demucs"))
    if want_demucs and not demucs_available():
        log("Music separation is not installed - using the original audio")
        audio_fallbacks.append({"step": "demucs", "reason": "not_installed"})
        on_status(msg("Music separation is not installed, so this file is transcribed without it"))
        want_demucs = False
    if want_demucs:
        note = msg("Separating music from speech (the slowest step)")
        on_status(note)
        try:
            # العلم بيتكتب بعد نجاح الفصل بس: كاش قديم من غير العلم بيتعامل
            # كأن الفصل ما حصلش، فبينفصل تاني (تكلفة إعادة فصل، ومفيش كذب)
            if (reused and cache.get("demucs_done") and os.path.exists(vocals)
                    and cache.get("demucs_shift_seed") == DEMUCS_SHIFT_SEED):
                log("The separated audio is from an earlier attempt")
                speech = vocals
                speech_from = "demucs"
            else:
                # فولدر sep لو فاضل من تشغيل قديم: demucs ممكن يخرج بكود 0 من غير ما
                # يكتب vocals.wav، فبناخد ملف التشغيل القديم بالغلط وبنفرّغه
                shutil.rmtree(sep_dir, ignore_errors=True)
                with Ticker(working, 10, note):
                    run_cmd(demucs_command(["--two-stems=vocals"]
                                           + demucs_device(settings)
                                           + ["-o", sep_dir, wav]),
                            job, env=demucs_env(), on_status=on_status)
                if os.path.exists(vocals):
                    speech = vocals
                    speech_from = "demucs"
                    # الفصل خلص فعلًا: بنعلّم الكاش، وده اللي بيخلي المحاولة الجاية
                    # تعيد الاستخدام بأمان حتى لو العملية اتقتلت قبل كده
                    cache["demucs_done"] = True
                    cache["demucs_shift_seed"] = DEMUCS_SHIFT_SEED
                    try:
                        with open(cache_path, "w", encoding="utf-8") as handle:
                            json.dump(cache, handle, ensure_ascii=False)
                    except Exception:
                        diag.swallowed()
                else:
                    log("demucs did not produce the separated file, continuing with the original audio")
                    audio_fallbacks.append({"step": "demucs", "reason": "no_output"})
                    on_status(msg("Music separation did not finish, so this file is transcribed "
                                  "from the original audio"))
        except Cancelled:
            # cache.json بيتكتب قبل الفصل، فلو سبنا vocals ناقص المحاولة الجاية
            # هتاخده كأنه كامل (reused) وتفرّغ نص الصوت وتطلع ترجمة ناقصة شكلها سليمة
            shutil.rmtree(sep_dir, ignore_errors=True)
            raise
        except Exception:
            log("Music separation failed, continuing with the original audio:\n" + traceback.format_exc())
            audio_fallbacks.append({"step": "demucs", "reason": "failed"})
            # فشل مش بيتقال للمستخدم كان بيخلي الملف يخلص كأنه تمام: ترجمة من صوت
            # فيه الموسيقى، أو أسوأ، من غير ما حد يعرف إن الفصل ما اشتغلش
            on_status(msg("Music separation did not finish, so this file is transcribed "
                          "from the original audio"))

    if job["cancel"].is_set():
        raise Cancelled()

    before_denoise = speech
    if settings.get("denoise"):
        on_status(msg("Removing the background noise"))
        cleaned = os.path.join(work, "speech_clean.wav")
        try:
            # Keep the prepared audio's format for export. Faster-whisper
            # already downmixes and resamples the file when it reads it.
            run_ffmpeg([ffmpeg, "-y", "-i", speech, "-af",
                        "highpass=f=80,afftdn=nf=-25",
                        cleaned], 10, 14, msg("Removing the background noise"))
            if os.path.exists(cleaned) and os.path.getsize(cleaned) > 1000:
                speech = cleaned
                speech_from = "denoise"
                log("Background noise removal: on (highpass 80 Hz + afftdn)")
            else:
                log("Noise removal made no file, continuing with the original audio")
                audio_fallbacks.append({"step": "denoise", "reason": "no_output"})
                _remove_quietly(cleaned)
                on_status(msg("Background noise removal failed, so this file is transcribed "
                              "from the original audio"))
        except Cancelled:
            _remove_quietly(cleaned)
            raise
        except Exception:
            _remove_quietly(cleaned)
            log("Noise removal failed, continuing with the original audio:\n"
                + traceback.format_exc())
            audio_fallbacks.append({"step": "denoise", "reason": "failed"})
            on_status(msg("Background noise removal failed, so this file is transcribed "
                          "from the original audio"))

    extras = []
    if settings.get("clean_video") and not has_video_stream(video):
        # مفيش مسار فيديو نبنيه، فبنقولها في اللوج وبنكمل عادي
        log("Audio input - skipping the clean-audio video step")
    elif settings.get("clean_video"):
        on_status(msg("Building the clean-audio video"))
        report(20)
        _build_clean_copy(ffmpeg, video, speech, name, job, on_status,
                          extras, output_fallbacks)

    if settings.get("audio_only") and not has_video_stream(video):
        # المدخل صوت أصلاً، فنسخة تانية منزوعة الضوضاء منه بتبان أردأ من الأصل
        log("Audio input - skipping the separate audio copy")
    elif settings.get("audio_only"):
        _copy_audio_output(speech, name, on_status, extras, output_fallbacks)

    note = msg("Loading the transcription model (first time it downloads)")
    on_status(note)

    chosen = settings["quality"]
    if settings.get("model_by_language") and settings.get("language") not in (None, "", "auto"):
        chosen = model_for_language(settings["language"], chosen)
        if chosen != settings["quality"]:
            log("Language %s: using the %s model instead of %s"
                % (settings["language"], chosen, settings["quality"]))
    try:
        model = _transcription_model(settings, chosen, batch, note, working)
    except Exception as error:
        if is_avx_error(error):
            log("Model load failed with a CPU instruction error:\n" + traceback.format_exc())
            on_status(msg("This PC's processor does not support AVX, so automatic transcription "
                          "will not work on it. Burning subtitles, editing and translation still work."))
        elif is_missing_dll_error(error):
            log("Model load failed on a missing Windows component:\n" + traceback.format_exc())
            on_status(msg("Automatic transcription needs a Windows component that is missing "
                          "(Microsoft Visual C++ Redistributable). Install it and try again. "
                          "Burning subtitles, editing and translation still work."))
        raise
    kwargs = {"beam_size": 5, "vad_filter": True}
    if settings.get("skip_silence"):
        # الهلوسة على الصمت/الموسيقى: مفيش اعتماد على النص السابق، وVAD أصرم،
        # وعتبة «مفيش كلام» أعلى — وكل ده بعدين بيمر على فلتر التكرار
        kwargs["condition_on_previous_text"] = False
        kwargs["no_speech_threshold"] = 0.6
        kwargs["vad_parameters"] = {"threshold": 0.5, "min_silence_duration_ms": 500,
                                    "speech_pad_ms": 200}
    # word_timestamps: مش بنطلبه. القرار ده مبني على قياس، والقياس وحدوده هنا
    # عشان اللي جاي بمكنة أكبر يعرف إيه اللي يعيد فتحه:
    #
    # - اتقاس على small: تقسيم الكارت بيتحسب بنسبة الحروف (subtitles.py)،
    #   ومحاذاة الكلمات كانت أوسخ من نسبة الحروف عند 38 حد كارت: متوسط 759
    #   مللي مقابل 628، والمتوسط الوسيط 730 مقابل 619، ونسبة الحروف كسبت 29
    #   حد مقابل 9.
    # - والمسار اللي المحاذاة بتخدمه نادرًا ما بيشتغل: في أول ست مقاطع
    #   بالـsmall مافيش مقطع واحد عدّى حد 84 حرف للكارت، يعني التقسيم ما اشتغلش
    #   خالص. الكلفة بتتدفع في كل ملف، والفايدة بتظهر في ملفات قليلة.
    # - اللي ما اتقاسش: large-v3 ما اتحمّلش على أي من الجهازين (2 جيجا، مفيش
    #   swap)، فالموديل اللي محاذاته أضعف هو اللي اتقاس. ومحاولة تانية ما
    #   اتقاستش أصلًا: تفضيل فراغ صمت حقيقي قريب من التقدير بدل السنّ على أقرب
    #   بداية كلمة - دي اللي تستاهل تجربة لو رجع حد للسؤال بموديل بيدخل الذاكرة.
    #
    # يعني: المحاذاة مش فاشلة، هي غير مثبتة على الموديل اللي نقدر نشغّله،
    # وبتكلّف في كل ملف عشان مسار نادر. رجوعها سطر واحد لو الأرقام اتغيّرت.
    # word_timestamps: بنطلبه. القرار القديم (P1-10) كان بيقوله «مفيش حاجة
    # بتستهلكه»، وده اتغيّر: تقسيم الكارت الطويل بقى بياخد حدّه من ساعة
    # الكلمات. القياس على 100 ثانية كلام حقيقي: نسبة الحروف أوسخ حد 482 مللي،
    # العدّ بالكلمات 700، وساعة الكلمات 0 على 23 حد من 23. الملاحظة القديمة
    # اللي في السجل كانت بتقيس السنّ على أقرب بداية كلمة من غير ما تقصّ النص
    # عندها، وده اللي طلّع 759 مللي؛ الطريقة اللي هنا بتقصّ النص والساعة مع
    # بعض، فالتوقيت والنص بيتحركوا مع بعض.
    kwargs["word_timestamps"] = WORD_TIMESTAMPS
    if settings["language"] != "auto":
        kwargs["language"] = settings["language"]
    log("Transcription timing: compute_type=%s, word timestamps %s, vad=on"
        % (model_args(settings).get("compute_type"),
           "on" if WORD_TIMESTAMPS else "off"))

    transcript_path = os.path.join(work, "transcript.json")
    transcript_state = transcript_key(signature, offset, speech, settings)
    # المسار اللي التفريغ اتغذّى عليه: بيتحدد في الحالتين، لأن الفحص اللي بعد
    # التفريغ بيسأل هل الصوت ده هو الأصلي ولا نسخة معالجة.
    asr_track = speech
    cached_transcript = load_transcript(transcript_path, transcript_state)
    window_langs = []
    # التفريغ المتعاد من الكاش مالوش نقطة استكمال: هو خلص أصلًا.
    saved_rows = []
    # هل التفريغ اللي اتقرا جه من مراجعة تانية؟ العلم بيتقال للشخص في آخر
    # الملف، مش في اللوج بس: المراجعة التانية مش قراءة نضيفة، هي بصّة تانية.
    second_pass = False
    # الشريحة اللي محاولة مكمّلة سابتها، لو فيه واحدة. بتتعيّن هنا قبل أي فرع:
    # فرع الكاش بيروح للحلقة من غير ما يعدّي على تعيينها تحت، والـfinally
    # اللي بيشيل المجلد بيقراها في الحالتين - فمن غير السطر ده التفريغ من
    # الكاش بيرمي UnboundLocalError بعد ما الحلقة تخلص.
    resumed_slice = None
    if cached_transcript is not None:
        # المحاولة اللي فاتت فكّت الترميز خلاص: بنكمّل من التفريغ المحفوظ بدل ما
        # نعيد أغلى خطوة في الملف كله عشان خطوة بعدها فشلت.
        segments = [CachedSegment(record) for record in cached_transcript.get("segments") or []]
        mixed = bool(cached_transcript.get("mixed"))
        window_langs = list(cached_transcript.get("window_langs") or [])
        duration = total_seconds or float(cached_transcript.get("duration") or 0)
        info = types.SimpleNamespace(
            duration=duration,
            duration_after_vad=cached_transcript.get("duration_after_vad"),
            language=str(cached_transcript.get("language") or ""),
            language_probability=cached_transcript.get("language_probability") or 0)
        if mixed:
            best, best_count = "", 0
            for language in window_langs:
                if not language:
                    continue
                count = window_langs.count(language)
                if count > best_count:
                    best, best_count = language, count
            LAST_DETECTED = best
        else:
            LAST_DETECTED = str(cached_transcript.get("language") or "")
        log("Transcription reused from an earlier attempt: %d segment(s), %s"
            % (len(segments), LAST_DETECTED or "unknown language"))
        on_status(msg("The transcription is from an earlier attempt, continuing from there"))
    else:
        if settings.get("model_by_language") and settings.get("language") in (None, "", "auto"):
            # كشف اللغة بنداء خفيف (بدون تايم كودات) قبل ما نشغّل الموديل على الفيديو كله
            try:
                probe, probe_info = model.transcribe(speech, beam_size=1, vad_filter=True,
                                                     without_timestamps=True,
                                                     condition_on_previous_text=False)
                del probe
                probed = str(getattr(probe_info, "language", "") or "")
                wanted = model_for_language(probed, chosen)
                if probed and wanted != chosen:
                    log("Language %s: switching the model from %s to %s" % (probed, chosen, wanted))
                    chosen = wanted
                    model = _transcription_model(settings, chosen, batch, note, working)
            except Exception:
                log("Language probe failed, keeping the %s model:\n%s"
                    % (chosen, traceback.format_exc()))

        on_status(msg("Transcribing"))
        asr_track = speech
        # في محاولة مكمّلة، اللي اتفكّ ترميزه هو الذيل بس؛ بنمسك الشريحة عشان
        # المراجعة التانية تتقاس وتتطبّق عليها هي، مش على الملف كله.
        resumed_slice = None
        # نقطة استكمال لنفس المصدر ونفس الإعدادات: بنكمّل من آخر سطر محفوظ
        saved_rows = _saved_rows(video, settings)
        # ملف بيغيّر لغته ما ينفعش يتفرّغ بلغة واحدة: المولّد بيقرر لغة لكل نداء.
        # بنقيس لغة كل نافذة بنداء خفيف الأول؛ لو اللغات واحدة، التفريغ زي الأول
        # بالظبط، فالميزة ما بتكلّفش ملف عادي تفريغ إضافي.
        windows = []
        languages = []
        if settings["language"] == "auto" and total_seconds >= MULTI_WINDOW_MIN:
            windows = qc.plan_windows(total_seconds, speech_silences(asr_track))
            if len(windows) > 1:
                languages = window_languages(model, asr_track, windows, tool_path("ffmpeg"))
        mixed = len({language for language in languages if language}) > 1
        if mixed:
            log("The file changes language across %d window(s): %s"
                % (len(windows), ", ".join(language or "?" for language in languages)))
            if saved_rows:
                # النوافذ بتتفلتر بعدها بحارس الكلام، فنقطة محفوظة على حدودها
                # كانت هتخزّن سطور قبل الفلتر. الملف ده يبدأ من الأول.
                log("This file changes language across windows, so a saved checkpoint "
                    "does not apply; transcribing it from the beginning")
                _clear_checkpoint(video)
                saved_rows = []
            segments, window_langs = windowed_transcribe(
                model, asr_track, windows, kwargs, tool_path("ffmpeg"))
            info = None
            duration = total_seconds
            # اللغة الأغلب: اللي بتظهر في أكتر نوافذ، والأولى لو التعادل
            best, best_count = "", 0
            for language in window_langs:
                if not language:
                    continue
                count = window_langs.count(language)
                if count > best_count:
                    best, best_count = language, count
            LAST_DETECTED = best
            if LAST_DETECTED:
                log("Dominant language for translation and burn: %s" % LAST_DETECTED)
        else:
            segments, info, resumed, resumed_slice = _resumed_transcribe(
                model, asr_track, kwargs, saved_rows, total_seconds, tool_path("ffmpeg"))
            if saved_rows and not resumed:
                # الموديل فرّغ من الأول: السطور المحفوظة كانت هتتكتب فوق
                # التفريغ الجديد وتطلع سطر مكرر في أول الملف.
                saved_rows = []
            # المدة اللي الحكم بيتقاس عليها هي مدة الملف، وبتتقاس من الملف
            # نفسه: محاولة مكمّلة بتفكّ ترميز الذيل بس، فمدة اللي اتفرّغ
            # مش مدة الملف - وده اللي كان بيخلي الحكم «مش معروف» على كل
            # محاولة مكمّلة. الـprobe هو الأول، والموديل بديل لما الـprobe
            # ما يقدرش يقول.
            duration = total_seconds or getattr(info, "duration", 0) or 0
        # Denoise can erase weak speech before the VAD ever lets Whisper see it.
        # If VAD kept nothing, retry once on the same track before denoising.
        if (not mixed and speech != before_denoise
                and getattr(info, "duration_after_vad", None) == 0):
            if job["cancel"].is_set():
                raise Cancelled()
            log("Voice activity detection kept no audio after denoising; retrying without denoise")
            asr_track = before_denoise
            if saved_rows:
                log("The checkpoint does not apply to the retry without denoise; "
                    "transcribing from the beginning")
                saved_rows = []
            segments, info = model.transcribe(asr_track, **kwargs)
            duration = getattr(info, "duration", 0) or duration
        # كاشف ما لقاش ولا سطر على تراك فيه صوت قال حاجة عن فلتره، مش عن
        # الملف. اتقاس على الملف الحقيقي: المسار الافتراضي رجّع صفر سطر وصفر
        # حرف في 3.1 ثانية، ونفس الملف بنفس الموديل وفلتر الصوت مقفول رجّع
        # 12 سطر و129 حرف في 13.0 ثانية، عربي بثقة 0.949. المراجعة التانية
        # بتشتغل مرة واحدة، وبتتعلَّم غير مؤكدة عند الشخص.
        # الطاقة اللي بتقرر المراجعة التانية بتتقاس على اللي اتفكّ ترميزه فعلًا.
        # كانت بتتقاس على الملف كله، فشريحة ساكتة في ملف فيه صوت كانت بتاخد
        # مراجعة تانية على الملف كله - والملف كان بيتفكّ ترميزه مرتين.
        level_track = getattr(resumed_slice, "slice_path", None) or asr_track
        level = audio_mean_level_dbfs(level_track)
        if level is None:
            log("The level of the transcription track could not be measured, so an "
                "empty result from the detector is taken as it stands")
        segments, second_info, second_pass = retry_when_the_detector_found_nothing(
            model, level_track, kwargs, segments,
            has_energy=level is not None and level > SILENT_TRACK_DBFS)
        if second_pass:
            log("The detector found no speech on a track at %.1f dBFS, so the file "
                "was transcribed again with the voice filter off; the second pass is "
                "marked uncertain" % level)
            if second_info is not None:
                info = second_info
                duration = getattr(info, "duration", 0) or duration
        # المولّد بيتقرا في الحلقة سطر بسطر، مش `list()` قبله: الحفظ الدوري
        # بيلحق يشتغل قبل أي انهيار، والكاش بيتكتب بعد الحلقة - أي على تفريغ
        # خلص. القاعدة اللي كانت «الكاش الأول وبعدين النقطة» اتغيّرت لسبب:
        # الصفوف ما بتوجدش قبل ما المولّد يخلص، فحفظ النقطة كان مستحيل.
    log("Voice activity detection kept %s of %.3f s" % (
        getattr(info, "duration_after_vad", "unknown"), duration))
    if not mixed:
        LAST_DETECTED = str(getattr(info, "language", "") or "")
        probability = getattr(info, "language_probability", 0) or 0
        log("Detected language: %s (%d%%)" % (LAST_DETECTED, int(probability * 100)))

    raw_voice = None

    def missing_original_voice(segment, signal):
        """Ask the original track to corroborate ambiguous processed cues."""
        nonlocal raw_voice
        if asr_track == wav or not qc.needs_original_voice_check(signal):
            return False
        if raw_voice is None:
            # Reuse faster-whisper's Silero VAD, once and only if needed.
            # Its default regions already include 400 ms of boundary padding.
            from faster_whisper.audio import decode_audio
            from faster_whisper.vad import get_speech_timestamps
            try:
                intervals = get_speech_timestamps(decode_audio(wav))
                raw_voice = ([r["start"] / 16000 for r in intervals],
                             [r["end"] / 16000 for r in intervals])
            except Exception:
                # A missing corroboration check is not evidence of silence.
                log("No-speech guard could not check voice activity on the original track:\n"
                    + traceback.format_exc())
                raw_voice = False
        if raw_voice is False:
            return False
        starts, ends = raw_voice
        index = bisect_left(ends, segment.start)
        return index == len(starts) or starts[index] > segment.end

    # اللف بيتعمل هنا، على أي طريق وصّل لهنا: تفريغ جديد، ولا تفريغ متعاد
    # من الكاش. الحلقة بتقرا من اللف مش من المولّد، فالحفظ الدوري بيلحق
    # يشتغل قبل أي انهيار.
    saving = _SavingSegments(segments, video, settings,
                             saved_rows=saved_rows,
                             saved_signals=_saved_signals(video, settings))
    segments = saving
    rows = []
    word_clock = []
    decoded_rows = []
    # السطور بتتحفظ مع الإشارات اللي اتقاست معاها، وإلا المحاولة المكمّلة
    # بتفقد القياس وتقرير الثقة بيطلع عن سطور محدش قاسها. القايمة دي هي قايمة
    # السجل نفسه (`saving.signals`)، مش قايمة تانية بتتحاذى معاه بعدين.
    row_languages = []
    first_decoded = last_decoded = None
    dropped_no_speech = 0
    transcribe_started = time.time()
    try:
        for segment in segments:
            if job["cancel"].is_set():
                raise Cancelled()
            row = (segment.start, segment.end, segment.text)
            # كل صف المولّد فرّغه، قبل أي فلتر: ده مدى التفريغ اللي الحكم بيتقاس عليه
            decoded_rows.append(row)
            if first_decoded is None or row[0] < first_decoded[0]:
                first_decoded = row
            if last_decoded is None or row[1] > last_decoded[1]:
                last_decoded = row
            signal = qc.confidence_signal(segment)
            reason = None
            if qc.is_likely_non_speech(signal):
                reason = "Whisper no-speech and weak decoding"
            elif missing_original_voice(segment, signal):
                reason = "ambiguous processed cue without original-track voice activity"
            if reason:
                dropped_no_speech += 1
                log("No-speech guard: dropped %.2f-%.2f s (%s; no_speech_prob=%s, avg_logprob=%s)"
                    % (segment.start, segment.end, reason,
                       signal["no_speech_prob"], signal["avg_logprob"]))
            else:
                # الصف بيتقبل في مكان واحد: السجل هو اللي بيحفظ، والحلقة بتقرا منه
                saving.keep(row, signal)
                for word in (getattr(segment, "words", None) or []):
                    word_clock.append((word.start, word.end, word.word))
                # لغة السطر من المقطع نفسه: الترجمة بعدين بتترجم كل سطر من لغته
                row_languages.append(str(getattr(segment, "language", "") or ""))
                if on_cue is not None:
                    # العرض الحي مش جزء من النتيجة: فشله ما يوقفش التفريغ
                    try:
                        on_cue(row[0], row[1], row[2])
                    except Exception:
                        diag.swallowed()
            if duration:
                share = min(segment.end / duration, 1.0)
                elapsed = max(0.001, time.time() - transcribe_started)
                rate = segment.end / elapsed
                left = int(max(0, (duration - segment.end) / rate)) if rate > 0 else None
                report(14 + int(81 * share), left,
                       msg("Finished %d%% of the audio", int(share * 100)), rate)
    finally:
        if resumed_slice is not None:
            # المولّد بيتقرا هنا، ومولّد faster-whisper بيفكّ ترميز الملف أول
            # `next()` - مش عند النداء. فالشريحة لازم تعيش لحد ما التكرار
            # يخلص (أو يرمي)، وإلا المراجعة التانية بتقرا ملف اتشال.
            resumed_slice.release()

    rows = saving.rows
    # الإشارات هي قايمة السجل نفسها: سطر بسطر، من أول صف لآخره. مفيش لزق هنا،
    # ومفيش تزويد None في الأول - ده اللي كان بيحط قياس المحاولة السابقة على
    # السطور الجديدة.
    signals = saving.signals
    if saved_rows:
        # لغة السطر مش محفوظة في النقطة، فسطور المحاولة اللي قبلها بتاخد فاضي
        row_languages = [""] * len(saved_rows) + row_languages
    # التفريغ خلص (المولّد رجع لوحده): ده الوقت اللي يتكتب فيه الكاش. تفريغ
    # وقع بيرمي قبل السطر ده، فالكاش ما بيتكتبش لملف ما خلصش أبدًا.
    save_transcript(transcript_path, transcript_state, saving.segments, mixed,
                    window_langs, info, duration)

    if job["cancel"].is_set():
        raise Cancelled()

    # اكتمال التفريغ: مولّد segments ممكن ينتهي مبكرًا دون استثناء،
    # فمن غير المقارنة دي بيُكتب SRT مبتور ويُعامل كأنه كامل.
    # الحكم على كل صف المولّد فرّغه قبل الفلترة، مش على آخر سطر اتساب:
    # ذيل اتشال لأنه صامت مش دليل على قطع (main). وبنمرّر الملف والموديل
    # عشان الفراغ اللي فيه كلام مسموع (بـVAD الموديل، مش بكشف طاقة)
    # يقلب الحكم لـtruncated. لازم كل الصفوف مش أول وآخر واحد بس: الصفين
    # لوحدهم بيعملوا فراغ وهمي بينهم، والـVAD بيلاقي كلام فيه فيتحسب
    # الملف مبتور وهو مغطّى بالكامل.
    # الحكم بيتقال على الصوت اللي اتفرّغ فعلًا. بعد الretry اللي فوق الملف اللي
    # اتمفرغ هو before_denoise، وspeech هو الملف المنضّف اللي VAD مش لاقي فيه
    # كلام (ده سبب الـretry نفسه)، فالسؤال «فيه كلام في الفراغ ده؟» كان بيتسأل
    # على تراك فاضي بالبناء، والحكم بيطلع «سليم» على تفريغ مقطوع.
    # المحاولة المكمّلة بتفرّغ الذيل بس، فالحكم على `decoded_rows` لوحده
    # معناه إن نص الملف ما اتقاسش. السطور المحفوظة من المحاولة اللي قبلها
    # بتتحسب مع الجديدة، والحكم بيبقى على الملف.
    # الطول بيتقاس مرة واحدة، من التراك اللي التفريغ طالع منه فعلًا. ديموكس
    # بيرجّع تراك أطول من الملف (بيحشو لآخر مقطع كامل)، و`info.duration` بيقيس
    # التراك المحشو، فالحكم كان بيقارن امتدادات من تراك بطول امتدادات ملف تاني:
    # 28.0 من الـprobe مقابل 31.0 من التفريغ على نفس البايتات. الفرق ده لوحده
    # بيولّد فراغ في الحشو أو بيخفيه. الرقم اللي بيتقاس هنا هو رقم التراك اللي
    # الامتدادات طالعة منه، فالفراغ اللي بيفضل بعد كده فراغ في صوت حقيقي.
    decoded_seconds = duration_seconds(probe_video(asr_track)[1]) or 0
    completeness = qc.transcription_completeness(
        completeness_rows(saving.saved_rows, decoded_rows),
        decoded_seconds or duration or total_seconds, audio=asr_track, model=model)
    # الحكم قال «مبتور» بالنسبة. قبل ما نوقف الملف، بنسأل السؤال اللي القرار
    # بيتوقف عليه فعلًا: فيه كلام في الذيل ما اتفرّغش؟ بنفرّغ الذيل لوحده -
    # نفس الموديل على مدى أقصر، ثواني - لأن ده اللي بيفرّق الكلام عن الضجة.
    # لو طلع كلام، الكلام اتساب والملف بيقف. لو ما طلعش، المولّد ما كانش عنده
    # حاجة تانية يقولها والملف بيكمّل بتحذير. ولو التفريغ نفسه وقع، الملف بيقف:
    # الفشل ناحية إن الشخص يحتفظ بشغله الناقص، مش ناحية إننا نكمل في صمت.
    if completeness["verdict"] == "truncated":
        tail_words, tail_checked, tail_activity = _tail_words_left(
            model, asr_track,
            completeness.get("last_end") or 0.0,
            completeness.get("duration") or 0.0)
        completeness["tail_words"] = tail_words
        completeness["tail_checked"] = tail_checked
        completeness["tail_speech_seconds"] = tail_activity
        if tail_checked:
            # كلام في الذيل دليل على كلام اتساب لما يكون فيه كلام في الذيل
            # فعلًا: تحت أرضية الكلام اللي الحكم بيستخدمها أصلًا، الجملة اللي
            # الموديل كتبها مش دليل، والملف بيكمّل بالتحذير المقاس.
            if tail_words == "":
                completeness["verdict"] = "suspect"
                completeness["tail_activity"] = True
            elif tail_activity < qc.MIN_GAP_SPEECH_SECONDS:
                completeness["verdict"] = "suspect"
                completeness["tail_activity"] = True

    if second_pass:
        # اللي الشخص بيقراه: الملف اللي كان بيطلع «مالوش كلام» بقى فيه تفريغ،
        # والتفريغ ده جه من بصّة تانية - فبيتقال، بدل ما يبان قراءة عادية.
        completeness["second_pass"] = True
        on_status(msg("The first pass found no speech in a file that has audio, so "
                      "it was transcribed again without the voice filter; this "
                      "transcript is a second pass and is marked uncertain"))
    if settings.get("skip_silence"):
        kept_rows, dropped = subtitles.drop_repetitions(rows)
        signals = qc.align_signals(rows, kept_rows, signals)
        row_languages = qc.align_signals(rows, kept_rows, row_languages, default="")
        rows = kept_rows
        if dropped:
            log("Silence guard: dropped %d repeated or hallucinated line(s)" % dropped)

    if not rows:
        LAST_DETECTED = ""
        note = msg("No speech found in this file")
        log("No speech found in this file; no subtitles written")
        _clear_checkpoint(video)
        on_status(note)
        report(100, None, note)
        return "", "", extras, 0

    # الحكم وبعده الأرقام اللي بيقوم عليها: آخر سطر، والذيل، وقد إيه من الفراغات
    # اتفحص وقد إيه لأ. الملف اللي كلامه في فراغات أقصر من الأرضية مش «سليم»
    # لمجرد إن الحكم مش مقطوع - التقرير لازم يقول إن فيه وقت ما اتفحصش.
    log("Transcription completeness: %s (last cue %.2f s of %.2f s, tail %.2f s, "
        "gaps examined %.2f s of %.2f s)" % (completeness["verdict"],
                                             completeness["last_end"] or 0,
                                             completeness["duration"],
                                             completeness["tail_gap"] or 0,
                                             completeness.get("gap_seconds_examined") or 0.0,
                                             (completeness.get("gap_seconds_examined") or 0.0)
                                             + (completeness.get("gap_seconds_not_examined") or 0.0)))
    # فراغ في النص أو قبل أول سطر فيه كلام: بينبّه وبيكمّل، ومش بيمنع الترجمة
    # ولا الحرق. السطور نفسها في التقرير، والجملة دي بتقول للشخص اللي بيتفرج
    # إن الملف مش ناقص - بس فيه حتة ما اتفرغتش.
    gap_warnings = completeness.get("gaps_with_speech") or []
    if gap_warnings:
        log("Gaps with speech, not transcribed: %s" % ", ".join(
            "%.2f-%.2f s (%.2f s of speech)" % (item["start"], item["end"], item["seconds"])
            for item in gap_warnings))
        on_status(msg("Some speech between the lines was not transcribed; "
                      "the file continues"))

    fingerprint(rows, settings, duration)
    _save_checkpoint(video, settings, rows, signals=signals)

    on_status(msg("Saving the files"))
    report(96)
    # السقف بيطبق على الملف اللي بيطلع من التفريغ نفسه، مش على مسار الترجمة بس:
    # «فرّغ وبعدين احرق» هو المسار الأساسي، وreflow هي اللي بتقسّم عند حد كلمة.
    # تقرير الثقة بيتكتب على نفس الكروت الناتجة، وكل كارت بياخد إشارات الصف
    # اللي اتقسم منه، عشان شاشة الثقة تفضل متطابقة مع الـSRT.
    detected = settings.get("language") or ""
    if str(detected).lower() in ("", "auto"):
        detected = LAST_DETECTED
    family = subtitles.family_for(detected)
    fixed = subtitles.fix_timings(rows)
    # النهايات بتتقرا هنا مرة واحدة وبتفضل: الكارت اللي مداه أطول من كلامه
    # (محاذاة كلمة جوّه قطعة VAD مفتوحة) بيتصلّح في subtitles، والرفض بيتكتب
    # في السجل وفي تقرير الثقة بدل ما يعدّي ساكت.
    word_spans = subtitles.word_spans_for(fixed, word_clock)
    timing_refused = []
    fixed_rows, fixed_sources = subtitles.reflow_with_source(
        fixed, family, words=[[start for start, _end in row] for row in word_spans],
        word_spans=word_spans, notes=timing_refused)
    for note in timing_refused:
        log("Timing refused: cue at %.2f s claimed %.2f s, ended at %.2f s (%s)"
            % (note["start"], note["claimed_end"], note["used_end"], note["reason"]))
    unfillable = qc.spans_its_text_cannot_fill(fixed_rows, family, word_spans=word_spans)
    for item in unfillable:
        log("Cue %d claims %.2f s for text that needs %.2f s (%s)"
            % (item["index"] + 1, item["seconds"], item["needed"], item.get("why", "")))
    # تفريغ وقف بدري ما بياخدش الاسم النهائي: اللي اتكتب جزء، والاسم لازم
    # يقول كده. من غير العلامة دي، المحاولة اللي بعدها بتلاقي الاسم محجوز
    # فتكتب `name_2` بسطر واحد زي الأول، والملف يبان ناتج جاهز.
    # «مش معروف» مش «كامل»: الحكم اللي ما اتقررش ما بيديش الاسم النهائي.
    srt_name = transcribed_output_name(name, completeness["verdict"],
                                        second_pass=bool(completeness.get("second_pass")))
    srt_path = os.path.join(OUT_DIR, srt_name)
    txt_path = os.path.join(OUT_DIR, os.path.splitext(srt_name)[0] + ".txt")
    with atomic_write(srt_path, encoding="utf-8") as handle:
        handle.write(build_srt(fixed_rows))
    # النص بيطلع من نفس الكاتب اللي التصدير بيكتب بيه: تعريف واحد للنص، فملف
    # التفريغ وملف التصدير بنفس البايتات، ومفيش ملف تاني بنفس الكلام بحروف
    # مختلفة. الصفوف هي اللي في الترجمة نفسها، مش صفوف الموديل الخام.
    exports.write_txt(txt_path, fixed_rows)
    # إشارات الثقة الحقيقية جنب الترجمة، بلا نسبة مخترعة؛ فشلها لا يوقع الشغل
    try:
        row_signals = [signals[index] if 0 <= index < len(signals) else qc.confidence_signal(None)
                       for index in fixed_sources]
        row_languages = [row_languages[index] if 0 <= index < len(row_languages) else ""
                         for index in fixed_sources]
        confidence_data = qc.confidence_report(fixed_rows, row_signals,
                                               languages=row_languages)
        confidence_data["completeness"] = completeness
        # سجل الرن: أنهي خطوة رجعت للأصل وليه. ده الملف اللي الشخص بيفتحه
        # بعدين، فالحالة لازم تكون جوّاه مش في السجل بس.
        confidence_data["audio_fallbacks"] = list(audio_fallbacks)
        confidence_data["speech_from"] = speech_from
        confidence_data["output_fallbacks"] = list(output_fallbacks)
        # المدى اللي اترفض، والكروت اللي لسه بتدّعي أكتر من اللي نصّها يقدر
        # يملاه. الاتنين في الملف اللي الشخص بيفتحه بعدين، مش في السجل بس.
        confidence_data["timing_refused"] = list(timing_refused)
        confidence_data["cues_claiming_more_than_their_text"] = list(unfillable)
        # التقرير بيتكتب جنب الترجمة اللي بيوصفها، مش جنب الاسم النهائي:
        # القارئ بيشتق مساره من مسار الترجمة، وملف جزئي لازم يلاقي تقريره.
        confidence_path = os.path.splitext(srt_path)[0] + ".confidence.json"
        with atomic_write(confidence_path, encoding="utf-8") as handle:
            json.dump(confidence_data, handle, ensure_ascii=False, indent=1)
        if confidence_data["needs_review"]:
            log("Confidence: %d of %d line(s) need review (see %s)"
                % (confidence_data["needs_review"], confidence_data["total"],
                   os.path.basename(confidence_path)))
        if confidence_data.get("flat_confidence"):
            # الهلوسة مش سطر ضعيف، هي سطور واثقة على كلام ما اتقالش - وده
            # أسوأ من سطر ناقص لأن الناقص باين. الرقم هو عدد السطور المقاسة
            # اللي كلها بنفس الثقة، ومفيش نسبة مخترعة.
            flat = sum(1 for entry in confidence_data.get("segments") or []
                       if entry.get("measured"))
            log("Confidence: %d line(s) carry one identical confidence, so the decode "
                "may have written over noise rather than transcribed speech (see %s)"
                % (flat, os.path.basename(confidence_path)))
            on_status(msg("The model wrote the same confidence on %d of %d line(s), "
                          "so these lines may be invented rather than transcribed",
                          flat, confidence_data["total"]))
        if confidence_data.get("unmeasured"):
            # القياس الناقص بيتقال: «مش مقاس» مش «سليم»، وعدده على الشاشة.
            log("Confidence: %d of %d line(s) were not measured (see %s)"
                % (confidence_data["unmeasured"], confidence_data["total"],
                   os.path.basename(confidence_path)))
            on_status(msg("%d line(s) were not measured, so their confidence is unknown",
                          confidence_data["unmeasured"]))
    except Exception:
        # الابتلاع ده هو اللي خلّى الانهيار يبقى ملف ناقص بدل خطأ مقروء:
        # الملف بيتكتب برضه، وجوّاه اللي اتمسك.
        log("Writing the confidence report failed:\n" + traceback.format_exc())
        try:
            with atomic_write(confidence_path, encoding="utf-8") as handle:
                json.dump({"version": 1, "total": len(fixed_rows),
                           "report_error": traceback.format_exc().strip().splitlines()[-1],
                           "needs_review": None}, handle, ensure_ascii=False, indent=1)
        except Exception:
            log("The confidence report could not be written at all:\n"
                + traceback.format_exc())

    if completeness["verdict"] == "unknown":
        # مفيش مدة مقاسة: مفيش حكم. الشغل بيتوقف وبيقول السبب بدل ما يسلّم
        # ملف كامل الشكل ممكن يكون جزء.
        raise RuntimeError(t(
            "Could not tell whether the transcript covers the whole file: the "
            "media duration could not be measured. The partial subtitle was "
            "saved; run the file again."))
    if completeness["verdict"] == "hole":
        # ثقب في نص الملف: الكلام اللي في النص مش موجود، والحكم ما يقدرش يقول
        # إن الملف كامل. الملف الجزئي بيتحفظ، والكاش بيتشال زي المبتور، والجملة
        # بتقول النطاق - لأن «فيه ثقب» من غير مكانه مش معلومة تنفع حد.
        _remove_quietly(transcript_path)
        _save_checkpoint(video, settings, rows, signals=signals)
        hole = completeness.get("hole") or {}
        arguments = (hole.get("start") or 0.0, hole.get("end") or 0.0,
                     completeness["duration"])
        if hole.get("checked"):
            raise RuntimeError(t(COMPLETENESS_HOLE_WITH_SPEECH) % arguments)
        raise RuntimeError(t(COMPLETENESS_HOLE_UNMEASURED) % arguments)
    if completeness["verdict"] == "truncated":
        # الملفات الجزئية محفوظة للفحص، لكن الشغل لا ينتهي "done" ولا
        # يمر لترجمة/حرق. وكاش التفريغ بيتشال: المحاولة اللي بعده كانت
        # بتقرا التفريغ المبتور من `transcript.json` وتعيد نفس السطر بدل ما
        # تشغّل الموديل تاني - والاسم الجديد لوحده ما بيصلّحش حاجة. نقطة
        # الاستكمال بتفضل، فهي اللي بتخلي المحاولة تكمّل من مكانها.
        _remove_quietly(transcript_path)
        _save_checkpoint(video, settings, rows, signals=signals)
        # السطر نفسه هو المفتاح في lang.json، وصيغته بتتغيّر مع العدّ: «آخر 1
        # ثانية» جملة غلط في اللغتين، فالثانية الواحدة ليها مفتاحها.
        tail_seconds = completeness["tail_gap"] or 0
        if completeness.get("tail_checked") is False:
            # الفحص ما اشتغلش: الحكم «مبتور» زي ما هو، لكن الجملة اللي بيقراها
            # الشخص بتقول إن الذيل ما اتفحصش بدل ما تدّعي إن ما فيهوش كلام.
            message = COMPLETENESS_TAIL_UNCHECKED
            arguments = (completeness["last_end"] or 0, completeness["duration"],
                         tail_seconds)
        else:
            # الفحص اشتغل ولقى كلام: الجملة بتقول اللي اتلقى. الجملة القديمة
            # كانت بتقول «ما طلعش كلام»، ودي مش بتتنشر غير لما الكلام يتلقى -
            # يعني كانت بتوصف عكس اللي حصل، والقارئ مكنش قادر يفرّق ملفًا بلا
            # نص عن ملف فيه سطر واحد لأن النسبة كانت بتتقري بالتقريب.
            message = COMPLETENESS_TAIL_WORDS_LEFT
            arguments = (completeness["last_end"] or 0, completeness["duration"])
        raise RuntimeError(t(message) % arguments)
    if completeness["verdict"] == "suspect":
        if completeness.get("tail_activity"):
            # التفريغ وصل لآخر الصوت، فالسطر اللي وقف بدري مش دليل على قطع:
            # اللي اتقاس إن فيه صوت بعد آخر سطر ما اتفرّغش، وده اللي بيتقال.
            on_status(t(COMPLETENESS_TAIL_ACTIVITY))
        else:
            on_status(msg("The transcript ends well before the end of the "
                          "file; check the tail before translating or burning"))
    # الشغل خلص: النقطة بتتشال. الحالة الوحيدة اللي بتفضل فيها هي «مبتور»،
    # لأن هناك الملف محتاج محاولة تانية تكمّل من نفس المكان.
    _clear_checkpoint(video)

    note = ""
    if audio_fallbacks and speech_from == "original":
        note = msg("Transcribed from the original audio: %s",
                   ", ".join(_fallback_name(item) for item in audio_fallbacks))
        on_status(note)
    elif audio_fallbacks:
        # خطوة فشلت وخطوة بعدها صلّحت الصوت: اللي اتفرّغ مش الأصل، فالجملة
        # بتقول الصوت اللي اتفرّغ فعلًا بدل ما تنسب الرجوع للأصل.
        used = ("Transcribed from the cleaned audio, not the original; skipped: %s"
                if speech_from == "denoise" else
                "Transcribed from the separated audio, not the original; skipped: %s")
        note = msg(used, ", ".join(_fallback_name(item) for item in audio_fallbacks))
        on_status(note)
    if dropped_no_speech:
        note = msg("Skipped %d likely non-speech cue(s)", dropped_no_speech)
        on_status(note)
    # محاولة كاملة بتشيل الجزء اللي سابته المحاولة المبتورة: ملفين، واحد
    # فيهم جزء، هو نفس العيب بشكل تاني.
    # والقايمة بتتبني من اللي بيبني الاسم نفسه - `transcribed_output_name` - مش
    # من حروف مكتوبة هنا: علامة `.second-pass` سابت نسخة كاملة اسمها
    # `clip.second-pass.partial.srt` جنب `clip.srt`، لأن القايمة كانت بتعرف
    # `.partial` بس. اللي بيبني الاسم هو اللي بيبني القايمة، فما يقدروش يختلفوا.
    replaced = []
    written = os.path.basename(srt_path)
    stale_names = []
    for base in (wanted_name, name):
        for verdict in ("ok", "unknown"):
            for second in (False, True):
                stale_names.append(transcribed_output_name(base, verdict, second_pass=second))
    for stale_name in dict.fromkeys(stale_names):
        if stale_name == written:
            continue
        stem = os.path.splitext(stale_name)[0]
        for stale in (os.path.join(OUT_DIR, stale_name),
                      os.path.join(OUT_DIR, stem + ".txt"),
                      os.path.join(OUT_DIR, stem + ".confidence.json")):
            if _remove_quietly(stale):
                replaced.append(os.path.basename(stale))
    if replaced:
        # المحاولة المبتورة قالت للشخص إن ملفها اتحفظ، والمحاولة الكاملة
        # بتمسحه. اللي بيمسح حاجة وعد بيها لازم يقول إنه شالها.
        said = msg("Replaced the partial from the earlier attempt: %s",
                   ", ".join(sorted(replaced)))
        log(render(said))
        on_status(said)
    report(100, None, note)
    return srt_path, txt_path, extras, len(fixed_rows)


SUBTITLE_EDIT_PATHS = [
    r"C:\Program Files\Subtitle Edit\SubtitleEdit.exe",
    r"C:\Program Files (x86)\Subtitle Edit\SubtitleEdit.exe",
]


def find_subtitle_edit():
    for path in SUBTITLE_EDIT_PATHS:
        if os.path.exists(path):
            return path
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("LOCALAPPDATA", "")):
        if not root or not os.path.isdir(root):
            continue
        for folder in ("Subtitle Edit", "SubtitleEdit"):
            candidate = os.path.join(root, folder, "SubtitleEdit.exe")
            if os.path.exists(candidate):
                return candidate
    return ""


def write_burnable_srt(source, target, top=False):
    """بيكتب نسخة UTF-8 من الترجمة قبل الحرق.

    ffmpeg بيفترض UTF-8 في فلتر الترجمة. لو الملف متحفوظ من Subtitle Edit
    كـ UTF-16 أو ANSI، الحرق بيطلع من غير نص أو بحروف بايظة. بنقراه بالبارسر
    بتاعنا (اللي بيجرب أكتر من ترميز) ونكتبه UTF-8 من غير BOM.
    """
    try:
        rows = subtitles.read_subs(source)
        if rows:
            # النص محايد، وبعدين RLM، وبعدين {\an8} اللي بتطلع السطر فوق:
            # كله من مكان واحد (subtitles.burn_ready_rows) عشان نسخة الحرق
            # والفحص ما يختلفوش على نفس السطر
            rows = subtitles.burn_ready_rows(rows, top=top)
            subtitles.write_srt(target, rows, newline="\n")
            return
    except subtitles.SubtitleDecodeError:
        raise  # An ambiguous subtitle must not be passed to FFmpeg as raw bytes.
    except Exception:
        log("Could not normalise the subtitles for burning:\n" + traceback.format_exc())
    shutil.copyfile(source, target)


def burnable_rows(subs):
    """سطور نسخة الحرق: الملف اللي ffmpeg هيقراه، مش ملف المستخدم."""
    try:
        return subtitles.read_subs(subs)
    except Exception:
        log("Could not read the burn copy of the subtitles:\n" + traceback.format_exc())
        return []


# أنواع الصوت اللي MP4 بيشيلها وكل مشغل بيفتحها. أي حاجة تانية (flac، pcm،
# vorbis، opus، wma، dts) بتتنسخ بـ-c:a copy بنجاح من ffmpeg، والملف بيفتح
# من غير صوت على QuickTime ومعرض صور الموبايل، ومفيش حاجة بتقول للمستخدم ليه.
MP4_AUDIO_COPY = ("aac", "mp3", "ac3", "eac3", "alac")


def audio_codecs(path):
    """أنواع مسارات الصوت في المصدر، أو None لما ffprobe مش موجود/فشل."""
    probe = tool_path("ffprobe")
    if not probe:
        return None
    try:
        done = subprocess.run(
            [probe, "-v", "error", "-select_streams", "a", "-show_entries",
             "stream=codec_name", "-of", "json", path],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW, timeout=60)
        if done.returncode != 0:
            return None
        data = json.loads((done.stdout or b"").decode("utf-8", "replace") or "{}")
    except Exception:
        log("Could not read the source's audio codec:\n" + traceback.format_exc())
        return None
    return [str(stream.get("codec_name") or "") for stream in data.get("streams") or []]

# أنواع مسارات الصوت اللي ممكن تتحرق، بترتيب الأفضلية في الاختيار. أي حاجة
# غير كده ما بتتشالش من السطر: الاختيار بيتقال في السجل، والمسار التاني مش
# بيتحذف من الملف الأصلي بأي حال.
def chosen_audio_track(path):
    """المسار الصوتي اللي التطبيق بيقصده: اللي الحاوية بتعلّمه default، وإلا الأول.

    بيرجع (place, tracks, why) أو None لو مفيش ffprobe أو مفيش مسار صوت.
    القاعدة دي بتتطبّق في مكان واحد: الاستخراج اللي التفريغ بيقرا منه، والحرق
    اللي بيكتب الملف النهائي. قبل كده الحرق بس هو اللي كان بيسأل، والاستخراج
    كان بيسيب ffmpeg يختار بنفسه — واختيار ffmpeg هو «أكتر مسار فيه قنوات،
    وأول واحد عند التعادل»، مش «الافتراضي اللي الحاوية بتعلّمه».
    """
    probe = tool_path("ffprobe")
    if not probe:
        return None
    tracks = []
    try:
        done = subprocess.run(
            [probe, "-v", "error", "-select_streams", "a", "-show_entries",
             "stream=index,codec_name,channels:stream_disposition=default",
             "-of", "json", path],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW, timeout=60)
        if done.returncode == 0:
            data = json.loads((done.stdout or b"").decode("utf-8", "replace") or "{}")
            tracks = data.get("streams") or []
    except Exception:
        log("Could not read the source's audio tracks:\n" + traceback.format_exc())
        tracks = []
    if not tracks:
        return None
    defaults = [place for place, track in enumerate(tracks)
                if int((track.get("disposition") or {}).get("default") or 0) == 1]
    if len(tracks) == 1:
        place, why = 0, "the only audio track"
    elif len(defaults) == 1:
        place, why = defaults[0], "the track the container marks as default"
    elif defaults:
        place, why = defaults[0], ("the first of %d tracks the container marks as default"
                                   % len(defaults))
    else:
        place, why = 0, ("the first of %d tracks; the container marks none as default"
                         % len(tracks))
    return place, tracks, why


def burn_stream_maps(path):
    """(-map …) لمسارات الحرق، والمسار الصوتي اللي اتختار مكتوب في السجل.

    القاعدة اللي الشخص بيتوقعها: المسار اللي الحاوية بتعلّمه default، وإلا
    الأول. الحرق الأفقي كان بيسيب ffmpeg يختار بنفسه وهو بيعمل كده فعلًا،
    لكن التصدير الرأسي كان بيكتب 0:a:0 صريح - أول مسار - فالملف الواحد كان
    بيطلع بموسيقى مختلفة حسب أي زر اتضغط. الاتنين بقوا على نفس الدالة.
    """
    maps = ["-map", "0:V:0"]
    choice = chosen_audio_track(path)
    if choice is None:
        # مفيش مسار صوت، أو ffprobe فشل: ffmpeg بياخد اللي موجود لو فيه
        return maps + ["-map", "0:a:0?"]
    place, tracks, why = choice
    track = tracks[place] or {}
    log("Burning: audio track %d of %d (%s, %s channel(s)) - %s"
        % (place + 1, len(tracks), track.get("codec_name") or "?",
           track.get("channels") or "?", why))
    return maps + ["-map", "0:a:%d" % place]


def _sweep_stale_claim(temp, now=None, max_age=PART_TEMP_AGE):
    """بيشيل حجز أقدم من ساعة، وبيرجّع True لو شاله.

    العمر هو اللي بيفرّق بين حجز تشغيل شغال دلوقتي وحجز عملية ماتت: الأحدث من
    ساعة بيتساب زي ما هو، عشان ما نسلبهاش من تشغيل بيكتب فيه.
    """
    now = time.time() if now is None else now
    try:
        if now - os.path.getmtime(temp) < max_age:
            return False
    except OSError:
        return False
    _remove_quietly(temp)
    return True


def claim_output(path):
    """بيحجز اسم الناتج قبل الترميز، وبيرجّع (الاسم النهائي، الملف المؤقت).

    unique_path بيختار اسم مش موجود دلوقتي وبعدين بيتكتب عليه - ده مش حجز:
    اتنين بيختاروا نفس الاسم في نفس اللحظة، والتاني بياخد الأول (أو بيمسح
    ملفه). الحرقين بنفس الفيديو كانوا بيعملوا كده بالظبط: اسم واحد، ملف واحد،
    ونص واحد بس اللي بيفضل في الآخر من غير ما حد يعرف.

    الحجز هنا هو الملف المؤقت نفسه: إنشاء حصري (O_EXCL) بيفشل لو حد تاني خد
    الاسم، فبناخد الاسم اللي بعده. الاسم النهائي مش بيتعمل غير بعد نجاح
    الترميز، زي الأول، عشان الملف الناقص ما يلبسش اسم ناتج جاهز.
    """
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    attempt = 1
    while attempt < 1000:
        candidate = path if attempt == 1 else os.path.join(
            folder, "%s_%d%s" % (stem, attempt, ext))
        temp = os.path.join(folder, ".part-" + os.path.basename(candidate))
        # الحجز اللي سابه قتل قديم مش حجز: من غير المسح ده الاسم النهائي بيفضل
        # محجوز للأبد، وكل تشغيل بعده بياخد `_2` من غير ما حد يعرف ليه.
        _sweep_stale_claim(temp)
        try:
            if os.path.exists(candidate):
                attempt += 1
                continue
            handle = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if _sweep_stale_claim(temp):
                continue  # نفس الاسم تاني، بعد ما الحجز القديم اتشال
            attempt += 1
            continue
        os.close(handle)
        return candidate, temp
    raise RuntimeError(t("Could not find a free name for the output file: ") + path)


def burn_subs(video, srt_path, job, on_status, style="", top=False, on_progress=None):
    """بيحرق الترجمة على الفيديو. خطوة اختيارية بعد ما الترجمة تخلص.

    الملف اللي بيوصل للمستخدم بيتكتب باسم مؤقت وينتقل لاسمه النهائي بعد
    نجاح الترميز، وبيتسجّل بـpix_fmt وfaststart: التفاصيل في burn_cmd.

    الفولدر اللي فيه subs.srt خاص بالمحاولة دي (burn_work_dir)، فحرق تاني في
    نفس الوقت مش بيلمسه.
    """
    with burn_work_dir() as burn_dir:
        return _burn_subs(video, srt_path, job, on_status, burn_dir, style, top,
                          on_progress=on_progress)


def _burn_subs(video, srt_path, job, on_status, burn_dir, style="", top=False, preview=False,
                seconds=30, on_progress=None):
    ffmpeg = tool_path("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(t("ffmpeg is not in PATH"))
    if not has_video_stream(video):
        # ffmpeg كان هيطلّع mp4 فيه الصوت بس من غير أي ترجمة محروقة
        raise RuntimeError(t("Burning needs a file with a video track, and this file has none"))
    os.makedirs(OUT_DIR, exist_ok=True)
    subs = os.path.join(burn_dir, "subs.srt")
    write_burnable_srt(srt_path, subs, top=top)
    # ترجمة فاضية مش ترجمة: ملف بلا سطر، أو سطور كلها مسافات، بيطلع منه mp4
    # بكود خروج صفر ومن غير أي كابشن، واسمه _subtitled. البواب هنا قبل الترميز
    # عشان السبب يتقال للمستخدم بدل خطأ ffmpeg عن ملف مش مقروء.
    if not any(str(row[2]).strip() for row in burnable_rows(subs)):
        raise RuntimeError(t("Nothing to burn: this subtitle file has no line with text in it, "
                             "so the video would come out with no captions. Fix a line and burn again."))
    name = fit_name(os.path.splitext(os.path.basename(video))[0])
    # المعاينة والحرق النهائي مسار واحد: الفرق اللي بيشوفه الشخص هو اسم الملف
    # وأول تلاتين ثانية، مش أمر تاني ولا ستايل تاني.
    suffix = "_preview.mp4" if preview else "_subtitled.mp4"
    # الاسم النهائي ملك الحرق اللي خلص بس. ffmpeg بيكتب على اللي بيديهوله على
    # طول، فقتل العملية في النص (قفل الجهاز، إنهاء المهمة) كان بيسيب mp4 ناقص
    # بنفس اسم الناتج الجاهز، والحرق اللي بعده ياخد _2 ويسبه جنبه.
    # الحجز بيحصل هنا، قبل الترميز، مش بعد ما نختار اسم ونتأمل إنه يفضل لنا.
    target, temp = claim_output(os.path.join(OUT_DIR, name + suffix))
    # الصوت بيتقرر قبل الترميز، مش بعد فشله: ffmpeg بيقبل flac جوّه mp4، فـcopy
    # "بينجح" والملف بيطلع صامت على مشغلات كتير. لو الحاوية مش شايلة الكوديك،
    # بيتحوّل لـaac من الأول، والسبب بيتكتب في السجل.
    codecs = audio_codecs(video)
    copy_audio = codecs is None or all(name in MP4_AUDIO_COPY for name in codecs)
    if codecs and not copy_audio:
        log("Burning: the source audio (%s) cannot play inside an MP4, so it is re-encoded to AAC"
            % ", ".join(sorted(set(name or "?" for name in codecs))))
    maps = burn_stream_maps(video)
    burn_note = msg("Burning the subtitles into the video (re-encode, takes time)")
    on_status(burn_note)
    # الحرق إعادة ترميز على الـCPU: ملف 38 ثانية بياخد سبع دقايق. طوله معروف
    # من الملف نفسه، فبنقرا تقدّم ffmpeg بدل ما الشريط يفضل واقف على صفر.
    length = duration_seconds(probe_video(video)[1]) or 0.0
    if preview:
        length = min(length, float(seconds)) if length else float(seconds)
    tracker = FFmpegProgress(length)

    def on_line(text):
        if on_progress is None or not tracker.feed(text):
            return
        share = tracker.share()
        if share is None:
            return
        on_progress(int(share * 100), tracker.remaining(), burn_note, False, tracker.speed)

    def burn_cmd(audio):
        return [
            ffmpeg, "-y",
        ] + (["-t", str(int(seconds))] if preview else []) + [
            "-i", video,
        ] + maps + [
            "-vf", "subtitles=subs.srt:force_style='%s'" % (style or DEFAULT_BURN_STYLE),
            "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
            # libx264 بياخد عمق اللون وصيغة العيّنات من المصدر: فيديو موبايل
            # 10-بت أو 4:2:2 كان بيطلع زي ما دخل، ومش بيتفتح على مشغلات كتير
            # (QuickTime، معرض الصور، المتصفح). الحرق بيسلّم yuv420p 8-بت دايمًا.
            "-pix_fmt", "yuv420p",
            # من غير faststart الـmoov بيفضل في آخر الملف، فالمشغل لازم ينزّل
            # الملف كله قبل ما يبدأ يعرض.
            "-movflags", "+faststart",
        ] + audio + [temp]

    try:
        run_cmd(ffmpeg_progress_cmd(burn_cmd(["-c:a", "copy"] if copy_audio
                                             else ["-c:a", "aac", "-b:a", "160k"])),
                job, cwd=burn_dir, on_line=on_line)
    except Cancelled:
        # زي الفرعين التانيين: الملف الناقص بيبان كأنه ناتج جاهز، فبنمسحه
        _remove_quietly(temp)
        raise
    except Exception:
        _remove_quietly(temp)
        if not copy_audio:
            # الكوديك اتحوّل قبل الترميز خلاص: الفشل مش من الصوت، فمفيش محاولة تانية
            raise
        # بعض الأصوات (pcm وwma مثلًا) مينفعش تتنسخ جوّه mp4: نحوّلها لـaac ونحاول تاني
        log("Burning with the original audio failed, retrying with AAC audio:\n" + traceback.format_exc())
        try:
            run_cmd(ffmpeg_progress_cmd(burn_cmd(["-c:a", "aac", "-b:a", "160k"])),
                    job, cwd=burn_dir, on_line=on_line)
        except Cancelled:
            _remove_quietly(temp)
            raise
        except Exception:
            # الملف الناقص بيبان كأنه ناتج جاهز، فبنمسحه قبل ما نطلع الخطأ
            _remove_quietly(temp)
            raise
    # الترميز خلص بنجاح: ده الوقت الوحيد اللي فيه اسم نهائي
    try:
        os.replace(temp, target)
    except Exception:
        _remove_quietly(temp)
        raise
    return target


def burn_vertical(video, srt_path, job, on_status, style):
    """One vertical MP4 with burned captions. The legacy burn is unchanged."""
    import vertical_output

    ffmpeg = tool_path("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(t("ffmpeg is not in PATH"))
    if not has_video_stream(video):
        raise RuntimeError(t("Burning needs a file with a video track, and this file has none"))

    platform = style["vertical_platform"]
    layout = vertical_output.caption_layout(style)
    color = dict(COLORS).get(style["font_color"], "#FFFFFF")
    with tempfile.TemporaryDirectory(prefix="subflow-vertical-") as work:
        measure = vertical_output.CaptionFitProbe(ffmpeg, work, style, layout,
                                                  lambda args, **kw: run_cmd(args, job, **kw))
        rows = vertical_output.prepared_rows(srt_path, layout, measure)
        emitted = {line: measure.bounds[line] for _start, _end, text in rows for line in text.splitlines()}
        os.makedirs(OUT_DIR, exist_ok=True)
        name = fit_name(os.path.splitext(os.path.basename(video))[0])
        # نفس قاعدة الحرق الأفقي: الاسم النهائي بيتكتب بعد نجاح الترميز بس،
        # والملف المؤقت جنبه في نفس الفولدر عشان النقل يبقى على نفس القرص
        target, temp = claim_output(
            os.path.join(OUT_DIR, name + "_" + platform + "_9x16.mp4"))
        on_status(msg("Burning the subtitles into the video (re-encode, takes time)"))
        vertical_output.write_captions(os.path.join(work, "captions.ass"), rows, style, color, layout)
        command = [ffmpeg, "-y", "-i", os.path.abspath(video)] + \
                   burn_stream_maps(video) + [
                   "-vf", vertical_output.FRAME_FILTER + ",ass=captions.ass",
                   "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                   "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                   "-ac", "2", "-ar", "48000", "-map_metadata", "-1",
                   "-movflags", "+faststart", temp]
        try:
            run_cmd(command, job, cwd=work)
            os.replace(temp, target)
        except Exception:
            _remove_quietly(temp)
            raise
    return target, rows, emitted


THEMES = {
    "light": {"bg": "#ffffff", "fg": "#251f21", "muted": "#585254", "panel": "#f4efec",
              "ok": "#146b2e", "warn": "#8a5a00", "err": "#c62828",
              "accent": "#2f6f60", "sel": "#d7e9e4", "border": "#d9d2cd"},
    "dark": {"bg": "#0b0b0c", "fg": "#e6e1de", "muted": "#a8a2a3", "panel": "#151517",
             "elevated": "#1c1c1f",
             "ok": "#7fd6a8", "warn": "#ffd479", "err": "#ff8a80",
             "accent": "#73a89a", "sel": "#3d5a52", "border": "#3d3d43",
             "border_strong": "#6b6b72"},
}

# التوكنز اللي العناصر نفسها بتستخدمها. القيم بتيجي من طبقة ui عشان يبقى
# مصدر واحد للألوان، ومفيش توكن بيقع من غير لون.
_UI_TOKENS = ("card", "card_border", "field", "field_border", "field_border_hover",
              "section", "accent_text", "accent_hover", "button", "button_hover",
              "underline", "select")
for _name, _source in (("dark", getattr(ui, "DARK", {})), ("light", getattr(ui, "LIGHT", {}))):
    for _token in _UI_TOKENS:
        if _token in _source:
            THEMES[_name][_token] = _source[_token]
    THEMES[_name].setdefault("card", THEMES[_name]["panel"])
    THEMES[_name].setdefault("card_border", THEMES[_name]["border"])
    THEMES[_name].setdefault("field", THEMES[_name]["bg"])
    THEMES[_name].setdefault("field_border", THEMES[_name]["border"])
    THEMES[_name].setdefault("section", THEMES[_name]["muted"])
THEMES["light"]["accent_text"] = "#ffffff"
THEMES["dark"]["accent_text"] = "#0b0b0c"


# ألوان الحالة: بنستخدم الأسماء دي في الكود بدل الأرقام
COLOR_OK = "#73a89a"
COLOR_ERR = "#ed313e"
COLOR_MUTED = "#585254"
COLOR_TEXT = "#251f21"


def theme_color(root, color):
    """بيرجع لون مناسب للوضع الليلي لو اللون من ألوان الحالة المعروفة."""
    palette = THEMES["dark" if getattr(root, "_dark", False) else "light"]
    lookup = {COLOR_OK: palette["ok"], COLOR_ERR: palette["err"],
              COLOR_MUTED: palette["muted"], COLOR_TEXT: palette["fg"]}
    return lookup.get(str(color).lower(), color)


def all_widgets(widget):
    yield widget
    try:
        children = widget.winfo_children()
    except Exception:
        return
    for child in children:
        for item in all_widgets(child):
            yield item


# ألوان قديمة لسه بتتكتب في الكود. الخلفية والنص ليهم معنيين مختلفين لنفس اللون
# (#f4efec مثلًا = لوح في الفاتح ونص في الغامق)، فكل دور له خريطته.
_LEGACY_BG = {
    "#ffffff": "bg", "white": "bg", "#f9f9f9": "bg", "#000000": "bg",
    "#f4efec": "panel", "#eeeeee": "panel", "#eef1f5": "panel", "#e8e2de": "panel",
    "#d6cfca": "border", "#d9d2cd": "border",
    "#0b0b0c": "bg", "#151517": "panel", "#1c1c1f": "panel", "#3d3d43": "border",
}
_LEGACY_FG = {
    "#251f21": "fg", "black": "fg", "#000000": "fg", "#f4efec": "fg",
    "#f4f2ef": "fg", "#ffffff": "fg",
    "#585254": "muted", "#9a9aa5": "muted", "#b9b3b5": "muted",
    "#a8a2a3": "muted", "#e6e1de": "fg", "#211d1f": "fg",
    "#ed313e": "err", "#c62828": "err", "#73a89a": "ok", "#1a7f37": "ok",
}


_DARK_THEME = [False]   # الثيم الشغال دلوقتي، عشان الخانات تتولد بلونه الصح

_TOKENS_BG = ("bg", "panel", "elevated", "card", "field", "button")
_TOKENS_FG = ("fg", "muted", "section", "accent", "ok", "warn", "err", "accent_text")
_FIELD_CLASSES = ("Entry", "Text", "Listbox", "Spinbox")


def _theme_value_maps():
    """لون -> أسماء التوكنز اللي ممكن يكون منها، من الثيمين مع بعض."""
    bg, fg = {}, {}
    for name in ("light", "dark"):
        colors = THEMES[name]
        for token in _TOKENS_BG:
            value = str(colors.get(token, "")).lower()
            if value:
                bg.setdefault(value, [])
                if token not in bg[value]:
                    bg[value].append(token)
        for token in _TOKENS_FG:
            value = str(colors.get(token, "")).lower()
            if value:
                fg.setdefault(value, token)
    return bg, fg


def _bg_token_for(widget, value, mapping):
    names = list(mapping.get(value) or [])
    if not names:
        return None
    try:
        cls = widget.winfo_class()
    except Exception:
        cls = ""
    if cls in _FIELD_CLASSES:
        for name in ("field", "bg", "panel"):
            if name in names:
                return name
    elif cls in ("Frame", "Label", "Checkbutton", "Canvas"):
        for name in ("card", "bg", "panel", "elevated", "field"):
            if name in names:
                return name
    return names[0]


def learn_tokens(root):
    """بيدّي كل عنصر توكن خلفية وتوكن نص، من لونه الحالي.

    العناصر اللي بتتعمل في الكود بـtk.Frame/tk.Label مش مسجّلة في أي مكان،
    فده اللي بيخلي الثيم يعرف يرجّعها بعد أي تبديل. بيتنادى بعد البناء وبعد
    أي تغيير في الشجرة (تاب بيتفتح، صفوف جدول بتتبني).
    """
    bg_map, fg_map = _theme_value_maps()
    learned = 0
    for widget in all_widgets(root):
        try:
            keys = widget.keys()
        except Exception:
            continue
        if "bg" in keys and not getattr(widget, "_bg_token", None):
            token = _bg_token_for(widget, str(widget.cget("bg")).lower(), bg_map)
            if token:
                widget._bg_token = token
                learned += 1
        if "fg" in keys and not getattr(widget, "_fg_token", None):
            token = fg_map.get(str(widget.cget("fg")).lower())
            if token:
                widget._fg_token = token
    return learned


def paint_tokens(root, dark):
    """بيلوّن كل عنصر من التوكن بتاعه، في الاتجاهين، من غير أي تخمين."""
    colors = THEMES["dark" if dark else "light"]
    painted = 0
    for widget in all_widgets(root):
        try:
            keys = widget.keys()
        except Exception:
            continue
        options = {}
        bg_token = getattr(widget, "_bg_token", None)
        if bg_token in colors:
            options["bg"] = colors[bg_token]
        fg_token = getattr(widget, "_fg_token", None)
        if fg_token in colors:
            options["fg"] = colors[fg_token]
        if "insertbackground" in keys and "fg" in colors:
            options["insertbackground"] = colors["fg"]
        if bg_token == "card" and "highlightbackground" in keys:
            options["highlightbackground"] = colors["card_border"]
        if bg_token == "field" and "highlightbackground" in keys:
            options["highlightbackground"] = colors["field_border"]
        if "selectcolor" in keys and bg_token:
            options["selectcolor"] = colors[bg_token]
        if "activebackground" in keys and bg_token:
            options["activebackground"] = colors[bg_token]
        if "activeforeground" in keys and fg_token in colors:
            options["activeforeground"] = colors[fg_token]
        if options:
            try:
                widget.configure(**options)
                painted += 1
            except Exception:
                diag.swallowed()
    return painted


def repaint_new_widgets(root, dark):
    """أي عنصر جديد اتضاف بعد البناء بيتعلّم توكنزه ويلوّن على طول."""
    learned = learn_tokens(root)
    if learned:
        log("Theme tokens learned for %d new widgets" % learned)
    paint_tokens(root, dark)
    return learned


def apply_theme(root, dark, store):
    """بيلوّن كل عنصر حسب الثيم المطلوب.

    مش بيعتمد على «اللون الأصلي» المخزّن، لأن العناصر بتتولد وهي متلوّنة
    بالثيم الشغّال وقت البناء. بدل كده بيترجم أي لون من ألوان الثيم التاني
    للون المقابل في الثيم الجديد — فالتبديل بيشتغل في الاتجاهين.
    """
    # ستايلات App.* بتاعة طبقة ui لازم تتحدّث مع كل تبديل.
    # بنستخدم style_tree (ستايلات بس) مش ui.apply_theme، لأن الأخيرة بتعيد طلاء
    # عناصرها المسجلة بلون محسوب من قيمتها الأصلية وده بيغلط بعد التبديل.
    try:
        ui.style_tree(dark)
    except Exception:
        log("UI style refresh failed:\n" + traceback.format_exc())
    if ui.HAS_CTK:
        return
    palette = THEMES["dark" if dark else "light"]
    other = THEMES["light" if dark else "dark"]

    _DARK_THEME[0] = bool(dark)
    # كل عنصر بيتلوّن من التوكن بتاعه. العناصر اللي لسه من غير توكن بتتعلم هنا.
    learned = learn_tokens(root)
    paint_tokens(root, dark)
    if learned:
        log("Theme %s: %d new widgets tokenised" % ("dark" if dark else "light", learned))
    bg_map, fg_map = _theme_value_maps()
    for widget in all_widgets(root):
        try:
            keys = widget.keys()
        except Exception:
            continue
        options = {}
        # احتياطي: عنصر لسه بلون الثيم التاني ومفيش له توكن.
        if "bg" in keys:
            token = _bg_token_for(widget, str(widget.cget("bg")).lower(), bg_map)
            if token:
                options["bg"] = palette[token] if token in palette else None
                options = {k: v for k, v in options.items() if v}
        if "fg" in keys:
            token = fg_map.get(str(widget.cget("fg")).lower())
            if token and token in palette:
                options["fg"] = palette[token]
        if "insertbackground" in keys:
            options["insertbackground"] = palette["fg"]
        if "highlightbackground" in keys:
            options["highlightbackground"] = palette["border"]
        if "highlightcolor" in keys:
            options["highlightcolor"] = palette["accent"]
        if "selectbackground" in keys:
            options["selectbackground"] = palette["sel"]
        if "selectforeground" in keys:
            options["selectforeground"] = palette["fg"]
        if "readonlybackground" in keys:
            options["readonlybackground"] = palette["panel"]
        if "troughcolor" in keys:
            options["troughcolor"] = palette["bg"]
        if options:
            try:
                widget.configure(**options)
            except Exception:
                diag.swallowed()
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        diag.swallowed()
    style.configure("TFrame", background=palette["bg"])
    style.configure("TLabel", background=palette["bg"], foreground=palette["fg"])
    # الأزرار الثانوية محتاجة حدّ باين في الثيمين، وإلا تذوب في خلفية الكارت
    style.configure("TButton", background=palette.get("button", palette.get("elevated", palette["panel"])),
                    foreground=palette["fg"], padding=(16, 9),
                    bordercolor=palette.get("border_strong", palette["border"]),
                    relief="solid", borderwidth=1,
                    font=("Segoe UI", ui.scaled(10)))
    style.map("TButton", background=[("active", palette["sel"]), ("disabled", palette["panel"])],
              foreground=[("disabled", palette["muted"])])
    accent_text = "#0b0b0c" if dark else "#ffffff"
    style.configure("Accent.TButton", background=palette["accent"], foreground=accent_text,
                    padding=(18, 10), font=("Segoe UI", ui.scaled(11), "bold"))
    style.map("Accent.TButton",
              background=[("active", palette["accent"]), ("disabled", palette["panel"])],
              foreground=[("disabled", palette["muted"])])
    style.configure("Cancel.TButton", background=palette["panel"], foreground=palette["fg"])
    style.map("Cancel.TButton",
              background=[("active", palette["sel"]), ("disabled", palette["panel"])],
              foreground=[("disabled", palette["muted"])])
    style.configure("TCheckbutton", background=palette["bg"], foreground=palette["fg"],
                    indicatorbackground=palette["bg"], indicatorforeground=palette["fg"],
                    indicatorsize=18, indicatormargin=(1, 1, 8, 1),
                    focuscolor=palette["bg"])
    style.map("TCheckbutton",
              background=[("active", palette["bg"])],
              indicatorbackground=[("selected", palette["accent"]),
                                   ("!selected", palette["bg"])],
              foreground=[("selected", palette["fg"]), ("!selected", palette["fg"])])
    style.configure("TNotebook", background=palette["bg"], borderwidth=0,
                    bordercolor=palette["border"], lightcolor=palette["bg"],
                    darkcolor=palette["bg"])
    for scroll_style in ("TScrollbar", "App.Vertical.TScrollbar",
                         "App.Horizontal.TScrollbar", "Vertical.TScrollbar",
                         "Horizontal.TScrollbar"):
        style.configure(scroll_style, background=palette["panel"],
                        troughcolor=palette["bg"], bordercolor=palette["bg"],
                        arrowcolor=palette["fg"], lightcolor=palette["panel"],
                        darkcolor=palette["panel"], relief="flat")
        style.map(scroll_style, background=[("active", palette["border"])],
                  arrowcolor=[("active", palette["fg"])])
    style.configure("TNotebook.Tab", background=palette["panel"], foreground=palette["fg"],
                    padding=(18, 10), font=("Segoe UI", ui.scaled(10)), borderwidth=1,
                    bordercolor=palette["border"], lightcolor=palette["panel"],
                    darkcolor=palette["panel"])
    style.map("TNotebook.Tab",
              background=[("selected", palette["bg"]), ("active", palette["sel"])],
              foreground=[("selected", palette["fg"])],
              bordercolor=[("selected", palette["border"])],
              lightcolor=[("selected", palette["bg"])],
              darkcolor=[("selected", palette["bg"])],
              expand=[("selected", (0, 0, 0, 0))])
    style.configure("Treeview", background=palette["bg"], fieldbackground=palette["bg"],
                    foreground=palette["fg"], font=("Segoe UI", ui.scaled(10)), rowheight=34,
                    bordercolor=palette["border"], lightcolor=palette["bg"],
                    darkcolor=palette["bg"], borderwidth=1)
    style.configure("Treeview.Heading", background=palette["panel"], foreground=palette["fg"],
                    font=("Segoe UI", ui.scaled(10), "bold"), relief="flat", borderwidth=0,
                    bordercolor=palette["border"])
    style.map("Treeview", background=[("selected", "#3d5a52" if dark else "#d7e9e4")],
              foreground=[("selected", palette["fg"])])
    style.configure("TEntry", fieldbackground=palette["bg"], foreground=palette["fg"],
                    insertcolor=palette["fg"], bordercolor=palette["border"],
                    lightcolor=palette["border"], darkcolor=palette["border"])
    style.map("TEntry", fieldbackground=[("readonly", palette["bg"])],
              foreground=[("readonly", palette["fg"])])
    style.configure("TCombobox", fieldbackground=palette["bg"], background=palette["panel"],
                    foreground=palette["fg"], arrowcolor=palette["fg"], arrowsize=14,
                    bordercolor=palette.get("border_strong", palette["border"]),
                    lightcolor=palette["border"], darkcolor=palette["border"])
    style.map("TCombobox",
              fieldbackground=[("readonly", palette["bg"]), ("disabled", palette["panel"])],
              foreground=[("readonly", palette["fg"]), ("disabled", palette["muted"])],
              background=[("active", palette["panel"]), ("readonly", palette["panel"])],
              arrowcolor=[("active", palette["fg"]), ("readonly", palette["fg"])],
              selectbackground=[("readonly", palette["bg"])],
              selectforeground=[("readonly", palette["fg"])])
    style.configure("TSpinbox", fieldbackground=palette["bg"], background=palette["panel"],
                    foreground=palette["fg"], arrowcolor=palette["fg"], arrowsize=14,
                    bordercolor=palette.get("border_strong", palette["border"]),
                    lightcolor=palette["border"], darkcolor=palette["border"])
    style.map("TSpinbox",
              fieldbackground=[("readonly", palette["bg"])],
              foreground=[("readonly", palette["fg"])],
              arrowcolor=[("active", palette["fg"])])
    for bar_style in ("TProgressbar", "App.Horizontal.TProgressbar"):
        style.configure(bar_style, background=palette["accent"],
                        troughcolor=palette["panel"], bordercolor=palette["border"],
                        lightcolor=palette["accent"], darkcolor=palette["accent"],
                        thickness=12)
    root.option_add("*TCombobox*Listbox.background", palette["bg"])
    root.option_add("*TCombobox*Listbox.foreground", palette["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", "#3d5a52" if dark else "#d7e9e4")
    root.option_add("*TCombobox*Listbox.selectForeground", palette["fg"])
    root.option_add("*Listbox.background", palette["bg"])
    root.option_add("*Listbox.foreground", palette["fg"])
    root.option_add("*Listbox.selectBackground", "#3d5a52" if dark else "#d7e9e4")
    root.option_add("*Listbox.selectForeground", palette["fg"])


    # تبديل الثيم لازم يعيد رسم عناصر ttk اللي اتزرعت قبل كده (شرايط التابات،
    # الأزرار). بنكبّر النافذة بكسل ونرجّعها، فTk يعيد رسم كل حاجة بالستايل الجديد.
    try:
        root.update_idletasks()
        width, height = root.winfo_width(), root.winfo_height()
        if width > 200 and height > 200:
            root.geometry("%dx%d" % (width, height + 1))
            root.update_idletasks()
            root.geometry("%dx%d" % (width, height))
            root.update_idletasks()
    except Exception:
        diag.swallowed()


def pack_text(detail, seconds):
    """نص سطر الحالة أثناء تجهيز أداة فصل الموسيقى."""
    if detail == "installing":
        return render(msg("Installing the files... %d s", seconds))
    if detail == "testing":
        return render(msg("Testing the tool on one second of audio... %d s", seconds))
    return render(msg("Downloading the music separation tool... %d s", seconds))


def pack_failure(detail):
    """سبب فشل التجهيز، بكلام المستخدم."""
    if detail == "network":
        return t("No internet connection, so nothing was downloaded. "
                 "The program is unchanged. Try again when the connection is back.")
    if detail == "disk":
        return (t("Not enough disk space for the music separation tool: it needs about %d MB free.")
                % musicpack.NEED_FREE_MB)
    if detail == "busy":
        return t("Another {product} window is installing it now. Wait for it to finish.")
    if detail == "no-pip":
        return t("This copy cannot install it by itself. Run the Setup version once, then try again.")
    if detail == "wrong-version":
        return t("The music separation tool needs Python 3.11. Run the Setup version again.")
    if detail == "cancelled":
        return t("Cancelled. Nothing in the program changed.")
    if detail == "model":
        return t("The packages installed, but the model did not download. "
                 "Press \"Continue the download\".")
    return t("The download stopped halfway and nothing in the program changed. Try again.")


class App:
    def __init__(self, root):
        # رفض الحفظ بيتقال هنا: تطبيق Tk ما كانش بيوري حاجة غير سطر في اللوج،
        # فالمستخدم كان بيفكر إن تغيير كلمة السر أو التوقيت اتحفظ.
        SAVE_REFUSED_HOOK[0] = self._save_refused
        self.root = root
        self.settings = load_settings()
        i18n.set_language(i18n.settings_language(self.settings))
        self.job = None
        self.busy = False
        self.queue = []
        self.failures = 0
        self.cancelled = False
        self.last_srt = ""
        self.last_video = ""
        # الفيديوهات المحروقة في آخر تشغيل: زرار الفتح بيقرأ منها
        self.burned_files = lastrun.load(APP_DATA)
        self.pack_phase = "idle"
        self.pack_detail = ""

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.report_callback_exception = self.report_exception
        root.title(brand.ui("{product} v") + APP_VERSION)
        if sys.platform.startswith("win"):
            try:
                icon = os.path.join(RES_DIR, "app.ico")
                if os.path.exists(icon):
                    root.iconbitmap(default=icon)
            except Exception:
                log("Could not load the icon: " + str(sys.exc_info()[1]))
        size = str(self.settings.get("geometry", "1060x840"))
        try:
            width, height = [int(part) for part in size.split("+")[0].split("x")[:2]]
        except Exception:
            width, height = 1060, 840
        try:
            screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        except Exception:
            screen_w, screen_h = 1280, 800
        width = max(780, min(width, 1060, screen_w - 40))
        height = max(560, min(height, 840, screen_h - 80))
        root.geometry("%dx%d" % (width, height))
        root.minsize(min(900, width), min(640, height))
        # F5/Escape بتاعت تاب التفريغ بس، مش من أي تاب تاني
        root.bind("<F5>", lambda e: self.choose_files() if self.current_page() == 0 else None)
        root.bind("<Escape>", lambda e: self.cancel() if self.current_page() == 0 else None)
        root.bind("<Control-equal>", lambda e: self.zoom(1))
        root.bind("<Control-plus>", lambda e: self.zoom(1))
        root.bind("<Control-minus>", lambda e: self.zoom(-1))
        try:
            ui.set_logger(log)
        except Exception:
            diag.swallowed()
        try:
            ui.apply_theme(root, bool(self.settings.get("dark")))
        except Exception:
            diag.swallowed()
        root.configure(bg="#ffffff")

        self._colors = {}
        self._layout = {}
        topbar = tk.Frame(root, bg="#ffffff")
        topbar.pack(fill="x", padx=12, pady=(8, 0))
        self.dark_var = tk.BooleanVar(value=bool(self.settings.get("dark", False)))
        tk.Checkbutton(topbar, text=t("Dark mode"), variable=self.dark_var,
                       command=self.toggle_theme, bg="#ffffff", fg="#585254",
                       font=("Segoe UI", 11), anchor="e", activebackground="#ffffff",
                       selectcolor="#ffffff").pack(side="right")
        self.language_btn = ttk.Button(topbar, text=i18n.LANG_BUTTON[i18n.language()],
                                       command=self.toggle_language, width=10)
        self.language_btn.pack(side="right", padx=(0, 14))

        self.statusbar = tk.Label(root, text=brand.ui("{product} v") + APP_VERSION, bg="#f4efec",
                                  fg="#585254", font=("Segoe UI", 10), anchor="e",
                                  padx=10, pady=5, relief="flat")
        self.statusbar.pack(fill="x", side="bottom")
        # نقطة دخول ملف المشروع التجريبي الوحيدة: بلا علم لا زر ولا
        # استيراد ولا لمس ملفات، والسلوك الحالي حرفيًا كما هو.
        self.project_adapter = None
        self.project_status = None
        _project_flag = os.environ.get("SUBFLOW_PROJECT_FILE")
        _project_on = (_project_flag.strip().lower() in ("1", "true", "on", "yes")
                       if _project_flag is not None
                       else bool(self.settings.get("project_file_experimental")))
        try:
            if _project_on:
                import tk_project_adapter as _project_adapter
                self.project_adapter = _project_adapter.TkProjectAdapter(
                    enabled=True, ask_recovery=self._ask_project_recovery,
                    on_status=self._render_project_status)
                ttk.Button(topbar, text="Open project (experimental)",
                           command=self._open_project_experimental).pack(
                               side="right", padx=(0, 14))
                self.project_status = tk.Label(
                    root, text=self.project_adapter.status().text(),
                    bg="#fff7e6", fg="#585254", font=("Segoe UI", 10),
                    anchor="e", padx=10, pady=3, relief="flat")
                self.project_status.pack(fill="x", side="bottom")
                root.after(1000, self._poll_project_status)
        except Exception:
            # فشل التجريبي لا يكسر الأساسي: نكمل بمسار SRT الحالي
            log("Experimental project file unavailable:\n"
                + traceback.format_exc())
            self.project_adapter = None
        i18n.on_language_change(self.render_status)
        i18n.on_language_change(self.render_progress)

        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        outer = tk.Frame(self.notebook, bg="#ffffff", padx=24, pady=6)
        self.notebook.add(outer, text="Transcribe")

        # سطرين بس (عنوان + سطر الشرح) بدل تلاتة: الصندوق كان بياخد ارتفاع
        # تلات سطور وهو مش محتاجهم، والفراغ الزيادة كان بيدفع التاب لسكرول.
        self.drop = tk.Label(
            outer, text=t("Drop the file here\nDrag one or more files from a folder into this box"),
            bg="#eef1f5", fg="#585254", font=("Segoe UI", 13),
            justify="center", relief="groove", bd=2, height=2)
        self.drop.pack(fill="both", expand=True)

        drop_ready = False
        if HAS_DND:
            try:
                self.drop.drop_target_register(DND_FILES)
                self.drop.dnd_bind("<<Drop>>", self.on_drop)
                self.drop.configure(cursor="hand2")
                drop_ready = True
            except Exception:
                log("Drag and drop could not be set up:\n" + traceback.format_exc())
        if not drop_ready:
            self.drop.configure(text=t("Drag and drop is not available on this PC\n\nUse the Choose a file button below"))

        row1 = tk.Frame(outer, bg="#ffffff")
        row1.pack(fill="x", pady=(8, 0))
        self.choose = ttk.Button(row1, text=t("Choose a file"), command=self.choose_files,
                                 style="Accent.TButton")
        self.choose.pack(side="right")
        self.burn_btn = ttk.Button(row1, text=t("Burn the subtitles into the video"), command=self.burn_flow)
        self.burn_btn.pack(side="right", padx=(0, 8))

        row1b = tk.Frame(outer, bg="#ffffff")
        row1b.pack(fill="x", pady=(6, 0))
        ttk.Button(row1b, text=t("Open the subtitles in Subtitle Edit"),
                   command=self.open_in_subtitle_edit).pack(side="right")
        ttk.Button(row1b, text=t("Open the video in Subtitle Edit"),
                   command=self.open_video_in_subtitle_edit).pack(side="right", padx=(0, 8))
        ttk.Button(row1b, text=t("Open the video and subtitles in Subtitle Edit"),
                   command=self.open_both_in_subtitle_edit).pack(side="right", padx=(0, 8))
        row1c = tk.Frame(outer, bg="#ffffff")
        row1c.pack(fill="x", pady=(6, 0))
        ttk.Button(row1c, text=t("Open the output folder"), command=self.open_output).pack(side="right")
        self.open_burned_btn = ttk.Button(row1c, text=t("Open the burned video"),
                                          command=self.open_burned)
        self.open_burned_btn.pack(side="right", padx=(0, 8))
        ttk.Button(row1c, text=t("Open the error log"), command=self.open_log).pack(side="right", padx=(0, 8))
        self.refresh_open_burned()

        row2 = tk.Frame(outer, bg="#ffffff")
        row2.pack(fill="x", pady=(8, 0))

        tk.Label(row2, text=t("Quality"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 10)).pack(side="right", padx=(0, 6))
        self.quality = ttk.Combobox(row2, state="readonly", width=22,
                                    values=[t(label) for label, _ in QUALITIES])
        fill_choices(self.quality, QUALITIES, self.settings["quality"])
        self.quality.pack(side="right", padx=(0, 16))
        self.quality.bind("<<ComboboxSelected>>", self.on_quality)
        i18n.on_language_change(
            lambda: fill_choices(self.quality, QUALITIES, self.settings["quality"]))

        tk.Label(row2, text=t("Language"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 10)).pack(side="right", padx=(0, 6))
        self.language = ttk.Combobox(row2, state="readonly", width=12,
                                     values=[t(label) for label, _ in LANGUAGES])
        fill_choices(self.language, LANGUAGES, self.settings["language"])
        self.language.pack(side="right")
        self.language.bind("<<ComboboxSelected>>", self.on_language)
        i18n.on_language_change(
            lambda: fill_choices(self.language, LANGUAGES, self.settings["language"]))

        # مكان التشغيل: نفس صف الإعدادات، عنصر واحد زيادة بس
        tk.Label(row2, text=t("Run on"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 10)).pack(side="right", padx=(0, 6))
        self.device = ttk.Combobox(row2, state="readonly", width=34,
                                   values=[t(label) for label, _ in DEVICES])
        fill_choices(self.device, DEVICES, self.settings.get("device", "cpu"))
        self.device.pack(side="right", padx=(0, 16))
        self.device.bind("<<ComboboxSelected>>", self.on_device)
        i18n.on_language_change(
            lambda: fill_choices(self.device, DEVICES, self.settings.get("device", "cpu")))

        self.music_pack = musicpack.MusicPack(
            APP_DATA, console_python(), frozen=FROZEN,
            demucs_cmd=lambda args, _s=None: demucs_command(demucs_device(settings) + list(args)), log=log,
            on_change=self._pack_changed, available=demucs_available)
        self.demucs_var = tk.BooleanVar(value=self.settings["demucs"])
        self.demucs_check = tk.Checkbutton(
            outer, text=t("Separate the music first (demucs) - very slow on a normal CPU"),
            variable=self.demucs_var, command=self.on_demucs,
            bg="#ffffff", fg="#585254", font=("Segoe UI", 10),
            anchor="e", activebackground="#ffffff", selectcolor="#ffffff")
        self.demucs_check.pack(fill="x", pady=(10, 0))

        # صف أداة فصل الموسيقى: الزرار والشرح، وبيتحدّثوا من غير ما البرنامج يتقفل
        self.pack_row = tk.Frame(outer, bg="#ffffff")
        self.pack_row.pack(fill="x", pady=(2, 0))
        self.pack_btn = ttk.Button(self.pack_row, text="", command=self.start_music_pack)
        self.pack_btn.pack(side="right")
        self.pack_state = tk.Label(self.pack_row, text="", bg="#ffffff", fg="#585254",
                                   font=("Segoe UI", 9), anchor="e", justify="right",
                                   wraplength=720)
        self.pack_state.pack(side="right", padx=(0, 8))
        # اللي بينزل ومين بيحدد شروطه، جنب الزرار زي النافذة التانية.
        self.pack_terms = tk.Label(outer, text=t("The pack installs demucs (MIT) and PyTorch (BSD-3-Clause) from PyPI, and downloads Meta's htdemucs model weights from Meta's server. The weights' terms are Meta's to set; we cannot grant them on Meta's behalf."),
                                   bg="#ffffff", fg="#585254", font=("Segoe UI", 9),
                                   anchor="e", justify="right", wraplength=720)
        self.pack_terms.pack(fill="x", pady=(2, 0))
        i18n.on_language_change(self.refresh_music_pack)
        self.refresh_music_pack()

        # صف دقة التوقيت: compute_type + توقيت الكلمات
        self.timing_row = tk.Frame(outer, bg="#ffffff")
        self.timing_row.pack(fill="x", pady=(4, 0))
        tk.Label(self.timing_row, text=t("Computation"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 10)).pack(side="right", padx=(0, 6))
        self.timing = ttk.Combobox(self.timing_row, state="readonly", width=24,
                                   values=[t(label) for label, _ in TIMING_OPTIONS])
        fill_choices(self.timing, TIMING_OPTIONS, self.settings.get("timing", "fast"))
        self.timing.pack(side="right")
        self.timing.bind("<<ComboboxSelected>>", self.on_timing)
        i18n.on_language_change(
            lambda: fill_choices(self.timing, TIMING_OPTIONS, self.settings.get("timing", "fast")))

        self.denoise_var = tk.BooleanVar(value=bool(self.settings.get("denoise", False)))
        self.denoise_check = tk.Checkbutton(
            outer, text=t("Remove the background noise before transcribing (highpass + afftdn)"),
            variable=self.denoise_var, command=self.on_denoise,
            bg="#ffffff", fg="#585254", font=("Segoe UI", 10), anchor="e",
            activebackground="#ffffff", selectcolor="#ffffff")
        self.denoise_check.pack(fill="x", pady=(4, 0))

        self.clean_var = tk.BooleanVar(value=self.settings["clean_video"])
        tk.Checkbutton(outer, text=t("Also produce a clean-audio video (mp4, video stream not re-encoded)"),
                       variable=self.clean_var, command=self.on_clean_video,
                       bg="#ffffff", fg="#585254", font=("Segoe UI", 10),
                       anchor="e", activebackground="#ffffff",
                       selectcolor="#ffffff").pack(fill="x", pady=(4, 0))

        self.audio_var = tk.BooleanVar(value=self.settings["audio_only"])
        tk.Checkbutton(outer, text=t("Also produce the audio alone (wav file)"),
                       variable=self.audio_var, command=self.on_audio_only,
                       bg="#ffffff", fg="#585254", font=("Segoe UI", 10),
                       anchor="e", activebackground="#ffffff",
                       selectcolor="#ffffff").pack(fill="x", pady=(2, 0))

        auto_row = tk.Frame(outer, bg="#ffffff")
        auto_row.pack(fill="x", pady=(10, 0))
        self.auto_var = tk.BooleanVar(value=bool(self.settings.get("auto_flow", False)))
        tk.Checkbutton(auto_row, text=t("Do the next steps too: tidy the subtitles and burn them"),
                       variable=self.auto_var, command=self.on_auto,
                       bg="#ffffff", fg="#585254", font=("Segoe UI", 10), anchor="e",
                       activebackground="#ffffff", selectcolor="#ffffff").pack(side="right")
        self.sync_after_var = tk.BooleanVar(value=bool(self.settings.get("sync_after", True)))
        tk.Checkbutton(auto_row, text=t("Sync the timing with the audio before burning"),
                       variable=self.sync_after_var, command=self.on_sync_after,
                       bg="#ffffff", fg="#585254", font=("Segoe UI", 10), anchor="e",
                       activebackground="#ffffff", selectcolor="#ffffff").pack(side="right",
                                                                                padx=(0, 12))
        auto_row2 = tk.Frame(outer, bg="#ffffff")
        auto_row2.pack(fill="x", pady=(4, 0))
        tk.Label(auto_row2, text=t("Also translate to"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 10)).pack(side="right", padx=(0, 6))
        auto_pairs = [("Off", "off")] + TRANSLATE_LANGS
        self.auto_lang = ttk.Combobox(auto_row2, state="readonly", width=14,
                                      values=[t(label) for label, _ in auto_pairs])
        fill_choices(self.auto_lang, auto_pairs, self.settings.get("auto_translate_to", "off"))
        self.auto_lang.pack(side="right")
        self.auto_lang.bind("<<ComboboxSelected>>", self.on_auto_lang)
        i18n.on_language_change(
            lambda: fill_choices(self.auto_lang, auto_pairs,
                                 self.settings.get("auto_translate_to", "off")))

        self.open_after_var = tk.BooleanVar(value=bool(self.settings.get("open_output_after", False)))
        tk.Checkbutton(auto_row2, text=t("Open the output folder when it finishes"),
                       variable=self.open_after_var, command=self.on_open_after,
                       bg="#ffffff", fg="#585254", font=("Segoe UI", 10), anchor="e",
                       activebackground="#ffffff", selectcolor="#ffffff").pack(side="right", padx=(0, 18))

        self.status = tk.Label(outer, text=t("Ready. Drop a file or press Choose a file."),
                               bg="#ffffff", fg="#251f21", font=("Segoe UI", 11),
                               anchor="e", justify="right", wraplength=660)
        self.status.pack(fill="x", pady=(10, 2))

        self.bar = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.bar.pack(fill="x")

        row3 = tk.Frame(outer, bg="#ffffff")
        row3.pack(fill="x", pady=(6, 0))
        self.percent = tk.Label(row3, text="", bg="#ffffff", fg="#585254",
                                font=("Segoe UI", 9), anchor="w")
        self.percent.pack(side="left")
        self.queue_label = tk.Label(row3, text="", bg="#ffffff", fg="#585254",
                                    font=("Segoe UI", 9), anchor="e")
        self.queue_label.pack(side="right")

        row4 = tk.Frame(outer, bg="#ffffff")
        row4.pack(fill="x", pady=(6, 0))
        self.cancel_btn = ttk.Button(row4, text=t("Cancel"), command=self.cancel,
                                     state="disabled", style="Cancel.TButton")
        self.cancel_btn.pack(side="right")

        self.detail = tk.Label(outer, text=t("Output is saved in the output folder."),
                               bg="#ffffff", fg="#585254", font=("Segoe UI", 9),
                               anchor="e", justify="right", wraplength=660)
        self.detail.pack(fill="x", pady=(8, 0))

        # ترتيب أبناء الصفحة (18): 0 منطقة السحب، 1-3 صفوف الملف، 4 صف اللغة
        # والموديل، 5 فصل الموسيقى، 6 صف الحزمة، 7 صف طريقة الحساب، 8-10 خيارات
        # الصوت والفيديو، 11-12 الترجمة التلقائية، 13-17 الحالة والشريط والإلغاء
        # والتفاصيل. صفّين جداد (6 و7) كانوا بره الكروت، والعدد كان لسه 16 فالترتيب
        # كان بيتخطى بصمت. الـpad/gap أضيق شوية عشان الكروت التلاتة تاخد ارتفاع
        # أقل من 90 بكسل زيادة على 3.4.34.
        self._cards(outer, [
            ("Video file and folder", [0, 1, 2, 3]),
            ("Language and model", [4, 5, 6, 7, 8, 9, 10, 11, 12]),
            ("Transcribe", [13, 14, 15, 16, 17]),
        ], 18, pad=4, gap=3, max_pady=1)
        # منطقة السحب لازم تبان كحقل جوه الكارت، مش تختفي مع لون الكارت
        try:
            self.drop.configure(background=ui.palette()["field"],
                                highlightthickness=1,
                                highlightbackground=ui.palette()["field_border"],
                                highlightcolor=ui.palette()["field_border"],
                                relief="flat", bd=0)
            self.drop._bg_token = "field"
            self.drop._border_token = "field_border"
        except Exception:
            log("Drop zone styling failed:\n" + traceback.format_exc())

        outer.bind("<Configure>", self.on_resize)

        missing = check_environment()
        if missing:
            self.set_status(msg('Something is missing on this PC. Details are below and in the error log.'), "#ed313e")
            self.detail.configure(text="\n".join(missing))
            log("Tool check: " + " | ".join(missing))
            self.root.after(300, lambda: messagebox.showwarning(
                t("Something is missing"),
                t("The app needs these:\n\n") + "\n".join(missing)))
        else:
            log("Tool check: all good")
            if not FROZEN and sys.version_info[:2] != (3, 11):
                self.set_detail(msg("Warning: running on Python %d.%d, and 3.11 is required.",
                                    *sys.version_info[:2]))

        # التبويبات: تاب «التفريغ» جاهز من الأول، والباقي بيتبني أول مرة يتفتح بس
        self.editor = None
        self.burn_tab = None
        self.translate_tab = None
        self.check_tab = None
        self.log_tab = None
        self._page_slots = {}

        def _slot(name, label):
            holder = tk.Frame(self.notebook, bg="#ffffff")
            self.notebook.add(holder, text=label)
            self._page_slots[name] = holder
            return holder

        _slot("editor", "Edit subtitles")
        _slot("burn", "Burn")
        _slot("translate", "Translate")
        _slot("check", "Check")
        _slot("log", "Log")

        start_ui_pump(self.root)
        self._page_builders = {
            1: lambda: self._build_editor_page(log),
            2: lambda: self._build_burn_page(log),
            3: lambda: self._build_translate_page(log),
            4: lambda: self._build_check_page(log),
            5: lambda: self._build_log_page(log),
        }

        # كل الصفحات بتتبني دلوقتي مرة واحدة: البناء في CTk بياخد وقت،
        # وأحسن ندفعه مرة عند الفتح بدل ما يتدفع عند أول دوسة على كل تاب.
        for _page_index in (1, 2, 3, 4, 5):
            self._ensure_page(_page_index)
        # إعادة تلوين بعد بناء كل الصفحات: الكروت والحقول بتتظبّط على ألوانها
        # النهائية مرة واحدة، بعد ما كل الودجتس تكون اتولدت.
        def _repaint_after_map():
            try:
                ui.refresh_containers()
            except Exception:
                log("Theme repaint failed:\n" + traceback.format_exc())
            try:
                repaint_new_widgets(self.root, bool(getattr(self.root, "_dark", False)))
            except Exception:
                log("Theme token refresh failed:\n" + traceback.format_exc())
        try:
            self.root.after(150, _repaint_after_map)
        except Exception:
            diag.swallowed()
        self.log_environment()
        try:
            self.notebook.select(int(self.settings.get("last_tab", 0)))
        except Exception:
            diag.swallowed()
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab)
        self._ensure_page()
        self.root._dark = bool(self.settings.get("dark"))
        if self.settings.get("dark"):
            apply_theme(self.root, True, self._colors)
        self.root.after(700, self._safe_log_layout)
        i18n.remember_layout(self.root, self._layout)
        if not i18n.is_rtl():
            i18n.retranslate(self.root)
            i18n.mirror_layout(self.root, False, self._layout)
        ui.direction_all(i18n.is_rtl())
        # نفس التطبيع اللي بيحصل بعد تبديل اللغة، عشان الفتح على الإنجليزي
        # يطلع بنفس الشكل بالظبط زي ما تكون بدّلت اللغة.
        try:
            ui.normalise_cards(self.root)
            ui.refresh_scroll_pages()
        except Exception:
            diag.swallowed()
        self.set_status(msg('Ready. Drop a file or press Choose a file.'))
        # إعادة رسم شريط الحالة بعد التلوين الأولي، عشان لونه يبقى زي ما هو
        # بعد أي تبديل لغة بالظبط (التلوين الأولي كان بيغيّر لونه لوحده).
        try:
            self.root.after(400, self.render_status)
        except Exception:
            diag.swallowed()
        i18n.on_language_change(self.render_detail)
        # الشرايط بتتعرض وقت الشغل بس، فبنخبيها بعد ما الكروت اتبنت
        try:
            self.show_bar(False)
        except Exception:
            diag.swallowed()
        try:
            self.burn_tab.show_bar(False)
        except Exception:
            diag.swallowed()
        try:
            self.translate_tab.show_bar(False)
        except Exception:
            diag.swallowed()
        # زرار الإلغاء مابانش غير لما يكون فيه شغل فعلاً
        try:
            self.cancel_btn.state(["disabled"])
            self.cancel_btn.pack_forget()
        except Exception:
            diag.swallowed()

        def _hide_idle_parts():
            """بعد أي إعادة ترتيب للصفحة (تبديل لغة أو ثيم) بنخبي أدوات الشغل تاني."""
            for action in (lambda: self.show_bar(False),
                           lambda: self.burn_tab.show_bar(False),
                           lambda: self.translate_tab.show_bar(False),
                           self._hide_cancel):
                try:
                    action()
                except Exception:
                    diag.swallowed()
            # بنسجّل التخطيط بعد الإخفاء، وإلا تبديل اللغة بيرجّع العناصر المخفية
            try:
                i18n.remember_layout(self.root, self._layout)
            except Exception:
                diag.swallowed()
        self._hide_idle_parts = _hide_idle_parts
        self.root.after(300, _hide_idle_parts)


    def _save_refused(self, reason):
        """رسالة واحدة واضحة بدل سطر في اللوج، وبعدها المستخدم يعرف إن الاختيار مؤقت."""
        try:
            messagebox.showwarning(
                brand.ui("{product}"),
                t("The settings were not saved: the settings file exists but could not "
                  "be read in this run, so writing over it would wipe it. What you see "
                  "on this screen is in effect now and will not survive closing the app."))
        except Exception:
            log("Could not show the save refusal: " + traceback.format_exc())

    def toggle_theme(self):
        before = self.root.geometry()
        dark = bool(self.dark_var.get())
        self.root._dark = dark
        self.settings["dark"] = dark
        save_settings(self.settings)
        apply_theme(self.root, dark, self._colors)
        self.keep_geometry(before)
        log("Dark mode: %s" % dark)

    def keep_geometry(self, before):
        """نرجّع الشباك لمقاسه ومكانه بالظبط بعد أي إعادة ترتيب."""
        if not before:
            return
        try:
            self.root.update_idletasks()
            if self.root.geometry() != before:
                self.root.geometry(before)
                log("Window geometry restored: %s" % before)
        except Exception:
            diag.swallowed()

    def toggle_language(self):
        """تبديل لغة الواجهة من غير ما البرنامج يتقفل."""
        before = self.root.geometry()
        new = "en" if i18n.language() == "ar" else "ar"
        # إحنا في العربي دلوقتي، فالحالة اللي على الشاشة هي الأصل. بنحدّث
        # خريطة التخطيط بيها قبل أي قلب، عشان الرجوع للعربي يرجّع نفس الشكل
        # بالظبط مش لقطة قديمة من وسط البناء.
        if i18n.language() == "ar":
            try:
                i18n.remember_layout(self.root, self._layout, overwrite=True)
            except Exception:
                diag.swallowed()
        i18n.set_language(new)
        self.settings["ui_language"] = new
        save_settings(self.settings)
        try:
            i18n.retranslate(self.root)
            i18n.mirror_layout(self.root, i18n.is_rtl(), self._layout)
            # تابات النوتبوك وعناوين الكروت مش عناصر نص عادية، فمحتاجة
            # إعادة الترجمة بتاعة طبقة العرض كمان.
            ui.retranslate_all(self.root)
            # محاذاة النصوص لازم تتبع اللغة الجديدة، وإلا عناوين الكروت
            # بتفضل محاذاة اللغة القديمة فتبان مزحلقة أو مقطوعة.
            ui.direction_all(i18n.is_rtl())
            ui.refresh_scroll_pages()
            ui.normalise_cards(self.root)
            i18n.run_rerender()
            self.language_btn.configure(text=i18n.LANG_BUTTON[new])
        except Exception:
            log("Language switch problem:\n" + traceback.format_exc())
        for key in i18n.missing():
            log("Missing translation: " + key)
        self.set_status(msg('Ready. Drop a file or press Choose a file.'))
        try:
            self._hide_idle_parts()
        except Exception:
            diag.swallowed()
        self.keep_geometry(before)
        log("UI language: " + new)

    def zoom(self, delta):
        self.font_size = max(8, min(24, getattr(self, "font_size", 10) + delta))
        style = ttk.Style(self.root)
        style.configure("Treeview", font=("Segoe UI", self.font_size),
                        rowheight=int(self.font_size * 2.3))
        style.configure("Treeview.Heading", font=("Segoe UI", self.font_size, "bold"))
        log("Font size: %d" % self.font_size)

    def report_exception(self, exc_type, exc_value, tb):
        log("Unexpected error:\n" + "".join(traceback.format_exception(exc_type, exc_value, tb)))
        try:
            messagebox.showerror(t("An error occurred"), t("An unexpected error happened and the app kept running. Details are in the error log."))
        except Exception:
            diag.swallowed()

    # -- ملف المشروع التجريبي (لا يُستدعى أيٌّ منها والعلم معطّل) -------
    def _render_project_status(self, state):
        if self.project_status is not None:
            self.project_status.configure(text=state.text())

    def _poll_project_status(self):
        if self.project_adapter is None:
            return
        try:
            self.project_adapter.poll_status()
        except Exception:
            diag.swallowed()
        self.root.after(1000, self._poll_project_status)

    def _ask_project_recovery(self, offer):
        """حوار صريح: زر لكل خيار معروض، والإلغاء لا يفتح ولا يغيّر."""
        choice = [None]
        dialog = tk.Toplevel(self.root)
        dialog.title("Project recovery")
        dialog.transient(self.root)
        dialog.grab_set()
        tk.Label(dialog, text=offer.message, wraplength=460,
                 justify="left", padx=14, pady=10).pack(fill="x")
        for option in offer.options:
            def pick(option_id=option.id):
                choice[0] = option_id
                dialog.destroy()
            ttk.Button(dialog, text=option.label, command=pick).pack(
                fill="x", padx=14, pady=3)
            if option.description:
                tk.Label(dialog, text=option.description, wraplength=460,
                         justify="left", padx=14).pack(fill="x")
        ttk.Button(dialog, text="Cancel",
                   command=dialog.destroy).pack(fill="x", padx=14, pady=8)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self.root.wait_window(dialog)
        return choice[0]

    def _open_project_experimental(self):
        if self.project_adapter is None:
            return
        path = filedialog.askopenfilename(
            title=brand.ui("Open {product} project (experimental)"),
            filetypes=[(brand.ui("{product} project"), "*.subflow *.db *.sqlite"),
                       ("All files", "*.*")])
        if not path:
            return
        try:
            self.project_adapter.open_project(path)
        except Exception as error:
            log("Experimental project open failed:\n" + traceback.format_exc())
            messagebox.showerror(brand.ui("{product}"), str(error))

    def on_close(self):
        if self.project_adapter is not None and self.project_adapter.is_open:
            try:
                self.project_adapter.close(flush=True)
            except Exception as error:
                # لا إغلاق صامت فوق حفظ فاشل؛ المستخدم يقرر
                log("Experimental project close failed:\n"
                    + traceback.format_exc())
                if not messagebox.askyesno(
                        brand.ui("{product}"),
                        "Project save failed: %s\nClose anyway?" % error):
                    return
        if self.busy or getattr(self.burn_tab, "busy", False):
            if not messagebox.askyesno(t("Work in progress"),
                                       t("Work is still running. Close the app and stop it?")):
                return
            for job in (self.job, getattr(self.burn_tab, "job", None)):
                if job is not None:
                    job["cancel"].set()
            time.sleep(0.4)
        try:
            self.settings["geometry"] = self.root.geometry()
            save_settings(self.settings)
        except Exception:
            diag.swallowed()
        self.root.destroy()

    def _cards(self, page, spec, expect, pad=6, gap=5, max_pady=2):
        """يجمّع أبناء الصفحة في كروت بعناوين. لو عدد العناصر مش زي المتوقع،
        مايعملش حاجة ويسيب الصفحة زي ما هي — أحسن من لاي أوت مكسور."""
        try:
            kids = page.pack_slaves()
            if len(kids) != expect:
                log("Card layout skipped: %d children, expected %d" % (len(kids), expect))
                return
            groups = []
            for title, indexes in spec:
                groups.append((title, [kids[i] for i in indexes if i < len(kids)]))
            ui.group_cards(page, groups, order=kids, pad=pad, gap=gap,
                           max_pady=max_pady)
        except Exception:
            log("Card layout failed:\n" + traceback.format_exc())

    def _build_editor_page(self, log):
        self.editor = EditorTab(self._page_slots["editor"], log, self.settings)
        self.editor.frame.pack(fill="both", expand=True)
        self._cards(self.editor.frame, [
            ("The file", [0, 1]),
            ("Subtitle table", [2]),
            ("Editing tools", [3, 4, 5, 6, 7]),
        ], 8, pad=5, gap=2, max_pady=1)

    def _build_burn_page(self, log):
        self.burn_tab = BurnTab(self._page_slots["burn"], log, self.settings,
                                on_burned=self.on_burned_file)
        self.burn_tab.frame.pack(fill="both", expand=True)
        self._cards(self.burn_tab.frame, [
            ("Input files", [0, 1]),
            ("Burn settings", [2, 3, 5, 6]),
            ("Burn", [4, 8, 9, 10]),
        ], 11)

    def _build_translate_page(self, log):
        self.translate_tab = TranslateTab(self._page_slots["translate"], log, self.settings)
        self.translate_tab.frame.pack(fill="both", expand=True)
        self._cards(self.translate_tab.frame, [
            ("Subtitle file", [2]),
            ("Translation settings", [3, 4, 7]),
            ("Translate", [5, 8, 9]),
        ], 10)

    def _build_check_page(self, log):
        self.check_tab = CheckTab(self._page_slots["check"], log)
        self.check_tab.frame.pack(fill="both", expand=True)
        self._cards(self.check_tab.frame, [
            ("Tools", [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]),
            ("Repair", [13, 14]),
        ], 15)

    def _build_log_page(self, log):
        self.log_tab = LogTab(self._page_slots["log"], log)
        self.log_tab.frame.pack(fill="both", expand=True)
        self._cards(self.log_tab.frame, [
            ("Log tools", [0]),
            ("Log", [1]),
        ], 2)
        try:
            self.log_tab.text.configure(background=ui.palette()["field"],
                                        highlightthickness=1,
                                        highlightbackground=ui.palette()["field_border"],
                                        highlightcolor=ui.palette()["field_border"])
            self.log_tab.text._bg_token = "field"
            self.log_tab.text._border_token = "field_border"
        except Exception:
            log("Log box styling failed:\n" + traceback.format_exc())

    def log_environment(self):
        """أول سطور في السجل: إصدار بايثون، نسخة tk، مقاس الشاشة، والخط الفعلي."""
        try:
            import tkinter.font as _fontmod
            tk_version = str(self.root.tk.call("info", "patchlevel"))
        except Exception:
            tk_version = "?"
        try:
            screen = "%dx%d" % (self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        except Exception:
            screen = "?"
        family = "?"
        try:
            family = str(_fontmod.Font(font=("Tahoma", 10)).actual("family"))
        except Exception:
            try:
                family = str(_fontmod.nametofont("TkDefaultFont").actual("family"))
            except Exception:
                diag.swallowed()
        log("Environment: Python %s | Tk %s | screen %s | ui font %s (asked for %s)" % (
            sys.version.split()[0], tk_version, screen, family, getattr(ui, "FONT_FAMILY", "?")))
        log("Environment: appearance %s | scaling %.2f" % (
            "dark" if self.settings.get("dark") else "light",
            float(getattr(ui, "SCALING", 1.0))))

    def _safe_log_layout(self):
        try:
            if not self.root.winfo_exists():
                return
        except Exception:
            return
        self.log_layout()

    def log_layout(self):
        """سطر لكل تاب: الاسم، عدد العناصر، والمقاس بعد الرسم."""
        for index, page in enumerate(getattr(self.notebook, "_pages", [])):
            widget = page["widget"]
            try:
                name = self.notebook.tab(index, "text")
            except Exception:
                name = str(index)
            try:
                def count_all(node):
                    total = 0
                    for child in node.winfo_children():
                        total += 1 + count_all(child)
                    return total
                count = count_all(widget)
                size = "%dx%d" % (widget.winfo_width(), widget.winfo_height())
                mapped = widget.winfo_ismapped()
            except Exception:
                count, size, mapped = -1, "?", "?"
            log("Tab %d (%s): children=%d size=%s mapped=%s" % (
                index, name, count, size, mapped))

    def show_page_error(self, index, detail):
        """بدل ما التاب يفضل فاضي: بنكتب الغلط جوه التاب نفسه بالأحمر."""
        try:
            holder = self.notebook._pages[index]["widget"]
        except Exception:
            return
        last = ""
        for line in str(detail).strip().splitlines()[::-1]:
            if line.strip():
                last = line.strip()
                break
        try:
            box = tk.Label(holder, text=t("This tab could not be drawn:") + "\n" + last,
                           bg="#ffffff", fg="#ed313e", font=("Tahoma", 11, "bold"),
                           anchor="e", justify="right", wraplength=860, padx=16, pady=16)
            box.pack(fill="both", expand=True)
        except Exception:
            diag.swallowed()

    def _ensure_page(self, index=None):
        """بيبني محتوى التاب أول مرة يتفتح بس، وبعد كده بيفضل موجود زي ما هو."""
        try:
            index = self.notebook.index("current") if index is None else int(index)
        except Exception:
            return
        builders = getattr(self, "_page_builders", None)
        if not builders:
            return
        builder = builders.pop(index, None)
        if builder is None:
            return
        try:
            builder()
        except Exception:
            detail = traceback.format_exc()
            log("Tab build failed: " + detail)
            self.show_page_error(index, detail)
            return
        try:
            # الصفحة اللي بتتبني متأخر لازم تتسجّل في خريطة التخطيط، وإلا أول
            # تبديل لغة بيعمل pack_forget لعناصرها ومش بيلاقيها فيرجّعها فاضية.
            i18n.remember_layout(self.root, self._layout)
        except Exception:
            diag.swallowed()
        try:
            holder = self.notebook._pages[index]["widget"]
            if not i18n.is_rtl():
                i18n.mirror_layout(holder, False, self._layout)
                i18n.retranslate(holder)
            ui.direction_all(i18n.is_rtl())
        except Exception:
            diag.swallowed()

    def on_tab(self, event=None):
        started = time.time()
        widgets_before = len(ui._REGISTRY)
        self._ensure_page()
        try:
            index = self.notebook.index("current")
        except Exception:
            index = -1
        log("Switch to tab %s: widgets %d -> %d, %.0f ms" % (
            index, widgets_before, len(ui._REGISTRY), (time.time() - started) * 1000))
        try:
            repaint_new_widgets(self.root, bool(getattr(self.root, "_dark", False)))
        except Exception:
            log("Theme token refresh failed:\n" + traceback.format_exc())
        """بيحفظ التاب الأخير، لكن بعد مهلة صغيرة عشان مش كل دوسة تكتب ملف."""
        try:
            self.settings["last_tab"] = self.notebook.index(self.notebook.select())
        except Exception:
            return
        try:
            if getattr(self, "_tab_save_job", None):
                self.root.after_cancel(self._tab_save_job)
        except Exception:
            diag.swallowed()
        try:
            self._tab_save_job = self.root.after(800, lambda: save_settings(self.settings))
        except Exception:
            save_settings(self.settings)

    def label_for(self, pairs, code):
        for label, value in pairs:
            if value == code:
                return label
        return pairs[0][0]

    def code_for(self, pairs, label):
        """كود القيمة من اللي معروض في القايمة، بأي لغة.

        قبل كده كانت المقارنة بين المفتاح الإنجليزي والنص المعروض، فاختيار
        جودة تانية في الواجهة العربية كان بيرجع لأول قيمة (small) من غير ما يبان.
        """
        marks = "\u200e\u200f\u202a\u202b\u202c"
        label = str(label).strip().strip(marks)
        key = i18n.key_for(label)
        for text, value in pairs:
            if text == label or text == key or t(text).strip().strip(marks) == label:
                return value
        for text, value in pairs:
            if t(text).strip().strip(marks) == label:
                return value
        return pairs[0][1]

    def on_resize(self, event):
        width = max(320, event.width - 20)
        for widget in (self.status, self.detail):
            widget.configure(wraplength=width)

    def set_detail(self, value):
        """سطر التفاصيل بيتخزن كمفتاح، ويتترجم وقت الرسم عشان يتبع اللغة."""
        self._detail_state = value
        self.render_detail()

    def render_detail(self):
        value = getattr(self, "_detail_state", None)
        if value is None:
            return
        try:
            self.detail.configure(text=render(value))
        except Exception:
            diag.swallowed()

    def set_status(self, text, color=COLOR_TEXT):
        self._status_state = (text, color)
        self.render_status()

    def render_status(self):
        state = getattr(self, "_status_state", None)
        if not state:
            return
        text, color = state
        text = render(text)
        color = theme_color(self.root, color)
        try:
            self.status.configure(text=text, fg=color)
        except Exception:
            diag.swallowed()
        try:
            self.statusbar.configure(text=brand.ui("%s   |   {product} v%s") % (text, APP_VERSION), fg=color)
        except Exception:
            diag.swallowed()

    def ui(self, function):
        # من خيط الشغل: بنحط الدالة في الطابور اللي بيتفضّى على الخيط الرئيسي.
        # after() مباشرة من خيط تاني ممكن يرمي "main thread is not in main loop"
        # ويسيب الشغل معلّق من غير أي رسالة.
        ui_call(self.root, function)

    def on_device(self, event=None):
        """اختيار مكان التشغيل. لو الكارت مش جاهز بنقول له ونرجع للمعالج."""
        # نص الصندوق ممكن يكون فيه علامة اتجاه (RLM)، فبنشيلها قبل المقارنة
        marks = "\u200e\u200f\u202a\u202b\u202c"
        shown = str(self.device.get()).strip().strip(marks)
        known = any(shown in (t(text).strip().strip(marks), text.strip()) for text, _ in DEVICES)
        chosen = self.code_for(DEVICES, shown) if known else "cpu"
        if not known:
            fill_choices(self.device, DEVICES, "cpu")
        self.settings["device"] = chosen
        save_settings(self.settings)
        log("Device: " + self.settings["device"])
        if self.settings["device"] == "cuda" and not cuda_available():
            self.set_detail(msg("No usable NVIDIA GPU found, so the CPU will be used. "
                                "To use a GPU, install the CUDA 12 runtime and cuDNN libraries first."))
        elif self.settings["device"] == "cuda":
            self.set_detail(msg("GPU selected. If the card runs out of memory, switch back to CPU."))

    def quality_note(self):
        """نفس الرسالة اللي بتظهر لما المستخدم يغيّر الجودة، من غير ما تحفظ حاجة."""
        quality = self.settings.get("quality")
        if quality == "large":
            self.set_detail(msg("The large model is about 2.9 GB to download and is slower than "
                                "the length of the video on a CPU. It is the most accurate for Arabic."))
        elif not model_cached(quality):
            self.set_detail(msg("The first run downloads the model (about %d MB) and that download "
                                "cannot be cancelled. It stays on the PC after that.")
                            % MODEL_SIZES_MB.get(quality, 464))

    def on_quality(self, event=None):
        self.settings["quality"] = self.code_for(QUALITIES, self.quality.get())
        save_settings(self.settings)
        log("Quality: " + self.settings["quality"])
        if self.settings["quality"] == "large":
            self.set_detail(msg("The large model is about 2.9 GB to download and is slower than "
                                "the length of the video on a CPU. It is the most accurate for Arabic."))
        elif not model_cached(self.settings["quality"]):
            # R1-3: التنزيل الأول مش ممكن يتلغي، فبنقولها بصراحة قبل ما يبدأ
            self.set_detail(msg("The first run downloads the model (about %d MB) and that download "
                                "cannot be cancelled. It stays on the PC after that.")
                            % MODEL_SIZES_MB.get(self.settings["quality"], 464))

    def on_language(self, event=None):
        self.settings["language"] = self.code_for(LANGUAGES, self.language.get())
        save_settings(self.settings)
        log("Language: " + self.settings["language"])

    def on_timing(self, event=None):
        choice = self.code_for(TIMING_OPTIONS, self.timing.get())
        self.settings["timing"] = choice
        save_settings(self.settings)
        log("Computation: %s (compute_type %s)"
            % (choice, model_args(self.settings).get("compute_type")))

    def on_demucs(self):
        self.settings["demucs"] = bool(self.demucs_var.get())
        save_settings(self.settings)
        log("Music separation: %s" % self.settings["demucs"])

    def on_denoise(self):
        self.settings["denoise"] = bool(self.denoise_var.get())
        save_settings(self.settings)
        log("Background noise removal: %s" % self.settings["denoise"])

    def on_clean_video(self):
        self.settings["clean_video"] = bool(self.clean_var.get())
        save_settings(self.settings)
        log("Clean-audio video: %s" % self.settings["clean_video"])

    def on_sync_after(self):
        self.settings["sync_after"] = bool(self.sync_after_var.get())
        save_settings(self.settings)
        log("Sync the timing before burning: %s" % self.settings["sync_after"])

    def on_auto(self):
        self.settings["auto_flow"] = bool(self.auto_var.get())
        save_settings(self.settings)
        log("Automatic next steps: %s" % self.settings["auto_flow"])

    def on_open_after(self):
        self.settings["open_output_after"] = bool(self.open_after_var.get())
        # علامة إن ده اختياره هو، مش القيمة الافتراضية القديمة
        self.settings["open_output_after_user"] = True
        save_settings(self.settings)
        log("Open the output folder when it finishes" + ": " + str(self.settings["open_output_after"]))

    def on_auto_lang(self, event=None):
        label = self.auto_lang.get()
        code = self.code_for([(t("Off"), "off")] + TRANSLATE_LANGS, label)
        self.settings["auto_translate_to"] = code
        save_settings(self.settings)
        log("Automatic translation: %s" % code)

    def current_family(self, srt_path=""):
        """عائلة اللغة: من لغة التفريغ، ولو تلقائي من اللغة اللي اتكشفت، وإلا من نص الترجمة."""
        language = str(self.settings.get("language") or "auto")
        if language == "auto":
            language = str(LAST_DETECTED or "")
        if language:
            return family_from_language(language)
        if srt_path:
            return family_from_srt(srt_path)
        return "arabic"

    def auto_style(self, srt_path=""):
        """ستايل الحرق من إعدادات تبويب الحرق، بخط مناسب للغة النص اللي بيتحرق."""
        if srt_path and os.path.exists(srt_path):
            family = family_from_srt(srt_path)
        else:
            family = self.current_family()
        font = self.settings.get("font_name") or subtitles.font_for(family)
        return burn_style(self.settings.get("font_size", subtitles.DEFAULT_FONT_SIZE),
                          dict(COLORS).get(self.settings.get("font_color", "White"), "#FFFFFF"),
                          self.settings.get("position", "Bottom"),
                          self.settings.get("outline", subtitles.DEFAULT_OUTLINE), font=font)

    def start_auto_burn(self):
        """شريط التقدم يبقى مبهم أثناء الحرق بدل ما يفضل واقف على 100%."""
        self.set_status(msg('Burning the subtitles into the video (re-encode, takes time)'))
        try:
            self.bar.configure(mode="indeterminate")
            self.bar.start(12)
        except Exception:
            diag.swallowed()

    def stop_auto_burn(self):
        try:
            self.bar.stop()
            self.bar.configure(mode="determinate")
            self.bar["value"] = 100
        except Exception:
            diag.swallowed()

    def after_transcribe(self, video, srt_path):
        """الخطوات التالية في الوضع التلقائي: ترتيب السطور، ترجمة، حرق."""
        family = self.current_family(srt_path)
        try:
            rows = subtitles.read_subs(srt_path)
            fixed = subtitles.reflow(subtitles.fix_timings(rows), family)
            subtitles.write_srt(srt_path, fixed)
            notes = subtitles.issues(fixed, family)
            log("Subtitle check: %d notes, %d lines" % (len(notes), len(fixed)))
        except Exception:
            log("Subtitle tidy failed:\n" + traceback.format_exc())
        ui_call(self.root, lambda: self.sync_translate_pair(LAST_DETECTED))
        if not self.settings.get("auto_flow"):
            return srt_path
        # التفريغ اللي واقف بدري ما بيكمّلش لترجمة وحرق: الاتنين بيتبنوا على نص
        # ناقص، والحرق بيحرق نقص. الحكم هو نفس الحكم اللي الواجهة التانية
        # بتقراه، من التقرير اللي process_one كتبه جنب الترجمة.
        tail = qc.completeness_for(srt_path)
        if str(tail.get("verdict") or "") == "suspect":
            log("Automatic next steps skipped: the transcript ends well before the "
                "end of the file - check the tail before translating or burning")
            self.tail_skipped = True
            self.ui(lambda: self.set_status(msg(
                "The transcript ends well before the end of the file; check the tail "
                "before translating or burning")))
            return srt_path
        target = self.settings.get("auto_translate_to", "off")
        # «auto» مش لغة، والـ"ar" الافتراضية مش اكتشاف. كان الكود بيحسب اللغة
        # «ar» لما مفيش اكتشاف، فبيترجم عربي (ولو الهدف عربي كان بيتخطّى بـ
        # target != source من غير أي كلمة للمستخدم). دلوقتي الحالة دي بتتقال.
        chosen = str(self.settings.get("language") or "")
        if chosen == "auto":
            chosen = ""
        source = LAST_DETECTED or chosen
        engine = engine_from_settings(self.settings)
        if target and target != "off" and not source:
            log("Automatic translation skipped: the source language was not detected, "
                "so the subtitles stay as transcribed and are not translated")
            self.translation_skipped_language = True
            self.ui(lambda: self.set_status(msg(
                'Translation skipped: the language of the file was not detected.'),
                "#ed313e"))
        elif target and target != "off" and target != source:
            pairs = translate.route(source, target) if engine == "argos" else ["direct"]
            missing = translate.missing(MODELS_DIR, source, target) if engine == "argos" else []
            if not pairs or missing:
                self.ui(lambda: self.set_status(
                    'Translation skipped: the model is not downloaded.', "#ed313e"))
                log("Translation skipped, missing models: " + sep().join(missing or ["none"]))
            else:
                self.ui(lambda: self.set_status(msg('Translating...')))
                try:
                    rows = subtitles.read_subs(srt_path)
                    log("Translation engine" + ": " + engine)
                    # ملف فيه أكتر من لغة: كل سطر بيتترجم من لغته، والسطر اللي
                    # لغته هي لغة الهدف بيتساب زي ما هو وبيتقال عدده
                    cue_sources = qc.languages_for_rows(rows, qc.cue_languages(srt_path))
                    if not any(cue_sources):
                        cue_sources = None
                    language_report = {}
                    language_kwargs = ({"sources": cue_sources, "report": language_report}
                                       if cue_sources else {})
                    result = translate.translate_rows(MODELS_DIR, source, target, rows,
                                                      engine=engine, log=log,
                                                      cancel=self.job["cancel"],
                                                      **language_kwargs)
                    if language_report.get("skipped"):
                        log("Translation: %d line(s) were already in %s and were left as they are"
                            % (language_report["skipped"], target))
                        self.ui(lambda count=language_report["skipped"]: self.set_status(msg(
                            '%d line(s) were already in the target language and were left as they are.',
                            count)))
                    result = subtitles.reflow(subtitles.fix_timings(result),
                                              subtitles.family_for(target))
                    # الفحص على اللي بيتكتب، مش على اللي جه قبله: صفوف الترجمة
                    # هي المخرج اللي المستخدم هياخده، ومحدش فحصها قبل كده.
                    unfillable = qc.spans_its_text_cannot_fill(
                        result, subtitles.family_for(target))
                    for item in unfillable:
                        log("Translated cue %d claims %.2f s for text that needs %.2f s (%s)"
                            % (item["index"] + 1, item["seconds"], item["needed"],
                               item.get("why", "")))
                    name = os.path.splitext(os.path.basename(srt_path))[0]
                    # والاكتمال بيتسأل على الصفوف اللي بتتكتب، مش على اللي جت
                    # قبلها، والاسم بيتكتب من نفس الجواب. المدة من تقرير الثقة
                    # اللي جنب التفريغ؛ ومن غيرها الحكم «مش معروف» - وده مش
                    # «تمام»، بس برضه مش «قصير»: السجل بيقول أنهي واحد.
                    media_duration = tail.get("duration")
                    translated_name, translated_verdict, coverage = translated_output(
                        name, target, len(unfillable), result, media_duration,
                        recorded=tail)
                    if translated_verdict in ("truncated", "unknown"):
                        if not media_duration:
                            log("Translated file: no media duration was recorded beside the "
                                "transcript, so its coverage is unknown")
                        else:
                            log("Translated file covers %.0f%% of the media (%s)"
                                % (100.0 * coverage, translated_verdict))
                    translated = unique_path(os.path.join(OUT_DIR, translated_name))
                    subtitles.write_srt(translated, result)
                    srt_path = translated
                    log("Saved: " + translated)
                except Exception:
                    log("Translation failed:\n" + traceback.format_exc())
                if self.job["cancel"].is_set():
                    # الإلغاء وسط الترجمة كان بيكمّل للحرق كأن مفيش حاجة حصلت
                    raise Cancelled()
        # نفس القرار اللي في الخط التلقائي في Qt: المزامنة بعد الترجمة وقبل
        # الحرق، والحرق بياخد الملف المزامن، والأصل ما بيتلمسش.
        sync_result = sync_for_burn(srt_path, video, self.settings,
                                    on_status=lambda text: self.ui(
                                        lambda: self.set_status(text)))
        if sync_result["synced"]:
            log("Synced before the burn: " + sync_result["synced"])
        elif sync_result["missing"]:
            log("Automatic syncing skipped: ffsubsync is not installed")
        elif sync_result["reason"]:
            log("Automatic syncing failed: " + sync_result["reason"])
        burn_srt = sync_result["srt"]
        if not has_video_stream(video):
            log("Audio input - skipping the burn step")
            # set_status هنا بيتمسح لأن finish بيحط رسالته في نفس الطابور,
            # فبنخزّن العلم ورسالة آخر التشغيل هي اللي بتشرح
            # نفس الحكم اللي الخطة والمحرك بيقراوه، من runplan.burns
            if runplan.burns(self.settings, False):
                self.burn_skipped_audio = True
        elif runplan.burns(self.settings, True):
            self.ui(self.start_auto_burn)
            target_path = None
            try:
                target_path = burn_subs(video, burn_srt, self.job,
                                        lambda text: self.ui(lambda: self.set_status(text)),
                                        style=self.auto_style(burn_srt),
                                        top=str(self.settings.get("position", "Bottom")).lower() == "top")
                log("Burning finished: " + target_path)
                self.burned_any = True
            except Exception:
                log("Burning the subtitles failed:\n" + traceback.format_exc())
                self.burn_failed = True
            finally:
                self.ui(self.stop_auto_burn)
            # التسجيل بره الـtry: لو تسجيل حرق ناجح وقع، المستخدم ما يتقالوش
            # إن الحرق فشل. والدالة دي بتوصل الودجتس بالطابور بنفسها.
            if target_path:
                self.on_burned_file(target_path)
        return srt_path

    def on_audio_only(self):
        self.settings["audio_only"] = bool(self.audio_var.get())
        save_settings(self.settings)
        log("Audio only: %s" % self.settings["audio_only"])

    def maybe_open_output(self):
        """بيفتح فولدر الناتج لو المستخدم سايب الخيار شغال في الإعدادات."""
        if self.settings.get("open_output_after", False):
            self.open_output()

    def open_output(self):
        os.makedirs(OUT_DIR, exist_ok=True)
        self.open_folder(OUT_DIR)

    def open_log(self):
        if RUN_LOG and os.path.exists(RUN_LOG):
            self.open_folder(RUN_LOG)
        else:
            os.makedirs(LOGS_DIR, exist_ok=True)
            self.open_folder(LOGS_DIR)

    def open_folder(self, path):
        try:
            if os.name == "nt":
                os.startfile(path)
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            log("Could not open: " + path)

    # ---------- أداة فصل الموسيقى (اختياري)
    def _pack_changed(self, phase, detail):
        """بتتنادى من خيط الشغل، فبنحوّلها للخيط الرئيسي."""
        ui_call(self.root, lambda: self.on_pack_change(phase, detail))

    def _pack_tick(self):
        if getattr(self, "pack_phase", "") != "running":
            return
        try:
            self.pack_state.configure(text=pack_text(self.pack_detail, self.music_pack.elapsed()),
                                      fg="#251f21")
            self.root.after(1000, self._pack_tick)
        except Exception:
            diag.swallowed()

    def start_music_pack(self):
        if self.music_pack.busy():
            return
        model_only = musicpack.state(APP_DATA, demucs_available) == musicpack.MODEL_MISSING
        self.pack_phase = "running"
        self.pack_detail = "downloading"
        self.pack_state.configure(text=pack_text("downloading", 0), fg="#251f21")
        self.pack_btn.configure(text=t("Cancel"), command=self.stop_music_pack)
        log("Music pack: start (model only=%s)" % model_only)
        if not self.music_pack.start(model_only=model_only):
            self.pack_phase = "failed"
            self.pack_detail = "busy"
            self.on_pack_change("failed", "busy")
            return
        self._pack_tick()

    def stop_music_pack(self):
        self.music_pack.stop()

    def on_pack_change(self, phase, detail):
        self.pack_phase = phase
        self.pack_detail = detail
        try:
            if phase == "running":
                self.pack_btn.configure(text=t("Cancel"), command=self.stop_music_pack)
                self.pack_btn.state(["!disabled"])
                self.pack_state.configure(text=pack_text(detail, self.music_pack.elapsed()),
                                          fg="#251f21")
                return
            self.refresh_music_pack()
            if phase == "done":
                self.pack_state.configure(
                    text=t("Music separation is ready. It adds about 3 minutes per 10 minutes of video."),
                    fg="#73a89a")
            elif phase == "model":
                self.pack_state.configure(
                    text=t("The packages installed, but the model did not download. "
                           "Press \"Continue the download\"."), fg="#b4791a")
            else:
                self.pack_state.configure(text=pack_failure(detail), fg="#ed313e")
        except Exception:
            log("Could not update the music pack row:\n" + traceback.format_exc())

    def refresh_music_pack(self):
        if not hasattr(self, "pack_btn"):
            return
        try:
            st = musicpack.state(APP_DATA, demucs_available)
            if st == musicpack.READY:
                self.demucs_check.configure(
                    state="normal",
                    text=t("Separate the music first (demucs) - very slow on a normal CPU"))
                self.pack_btn.pack_forget()
                self.pack_state.configure(text="")
                return
            # الشيك بوكس بيتقفل، لكن اختيار المستخدم في الإعدادات ما يتمسحش:
            # لو الحزمة اتسطّبت بعد كده لازم يلاقي اختياره زي ما هو
            self.demucs_var.set(False)
            self.demucs_check.configure(
                state="disabled",
                text=t("Separate the music first (demucs) - not available in this version"))
            self.pack_btn.pack(side="right")
            if self.pack_phase == "running":
                self.pack_btn.configure(text=t("Cancel"), command=self.stop_music_pack)
            elif st == musicpack.MODEL_MISSING:
                self.pack_btn.configure(text=t("Continue the download"),
                                        command=self.start_music_pack)
            else:
                self.pack_btn.configure(
                    text=t("Download the music separation tool (optional, about %d MB)")
                    % musicpack.DOWNLOAD_MB,
                    command=self.start_music_pack)
            self.pack_btn.state(["!disabled"])
        except Exception:
            log("Could not refresh the music pack row:\n" + traceback.format_exc())

    # ---------- الفيديو المحروق
    def refresh_open_burned(self):
        if not hasattr(self, "open_burned_btn"):
            return
        kind, _target = lastrun.action(self.burned_files)
        try:
            if kind == "folder":
                self.open_burned_btn.configure(text=t("Open the burned videos folder"))
                self.open_burned_btn.state(["!disabled"])
            elif kind == "open":
                self.open_burned_btn.configure(text=t("Open the burned video"))
                self.open_burned_btn.state(["!disabled"])
            else:
                # مفيش حرق في آخر تشغيل: الزرار مقفول، مش بيفتح حاجة غلط
                self.open_burned_btn.configure(text=t("Open the burned video"))
                self.open_burned_btn.state(["disabled"])
        except Exception:
            log("Could not refresh the burned video button:\n" + traceback.format_exc())

    def open_burned(self):
        kind, target = lastrun.action(self.burned_files)
        if kind == "open":
            log("Opening the burned video: " + target)
            self.open_folder(target)
        elif kind == "folder":
            log("Several burned videos: opening the output folder")
            self.open_output()

    def on_burned_file(self, path):
        """أي حرق ناجح بيتسجل هنا، من تاب التفريغ أو تاب الحرق.

        بتتنادى من خيط الشغل (بعد burn_subs)، فالتسجيل بيحصل هنا والتحديث
        البصري بيمشي على الطابور: أي .configure من خيط تاني ممكن يرمي
        "main thread is not in main loop".
        """
        if not path:
            return
        if path not in self.burned_files:
            self.burned_files.append(path)
        lastrun.save(APP_DATA, self.burned_files)
        ui_call(getattr(self, "open_burned_btn", None), self.refresh_open_burned)

    def latest_srt(self):
        if self.last_srt and os.path.exists(self.last_srt):
            return self.last_srt
        return newest_srt()

    def open_in_subtitle_edit(self):
        srt = self.latest_srt()
        if not srt:
            self.set_status(msg('No subtitle file yet. Transcribe a video first.'), "#ed313e")
            return
        exe = find_subtitle_edit()
        if not exe:
            self.set_status(msg('Subtitle Edit is not in its default location. You can install it, or open the subtitle file from the output folder.'), "#ed313e")
            log("Subtitle Edit not found")
            return
        try:
            subprocess.Popen([exe, srt], creationflags=NO_WINDOW)
            self.set_status(msg('Opened the subtitle file in Subtitle Edit'))
            log("Opened in Subtitle Edit: " + srt)
        except Exception:
            log("Could not open Subtitle Edit:\n" + traceback.format_exc())
            self.set_status(msg('Could not open Subtitle Edit. Try opening the file from the output folder.'), "#ed313e")

    def open_video_in_subtitle_edit(self):
        exe = find_subtitle_edit()
        if not exe:
            self.set_status(msg('Subtitle Edit is not in its default location. Install it first, then try again.'), "#ed313e")
            log("Subtitle Edit not found")
            return
        video = filedialog.askopenfilename(
            title=t("Choose the video to open in Subtitle Edit"),
            filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"),
                       (t("All files"), "*.*")])
        if not video:
            return
        try:
            subprocess.Popen([exe, video], creationflags=NO_WINDOW)
            self.set_status(msg('Opened the video in Subtitle Edit'))
            log("Opened the video in Subtitle Edit: " + video)
        except Exception:
            log("Could not open Subtitle Edit:\n" + traceback.format_exc())
            self.set_status(msg('Could not open Subtitle Edit. Try opening it yourself.'), "#ed313e")

    def open_both_in_subtitle_edit(self):
        exe = find_subtitle_edit()
        if not exe:
            self.set_status(msg('Subtitle Edit is not in its default location. Install it first, then try again.'), "#ed313e")
            log("Subtitle Edit not found")
            return
        srt = self.latest_srt()
        if not srt:
            srt = filedialog.askopenfilename(title=t("Choose the subtitle file"), initialdir=OUT_DIR,
                                             filetypes=[(t("Subtitle files"), "*.srt")])
            if not srt:
                return
        video = self.last_video
        if not video or not os.path.exists(video):
            video = filedialog.askopenfilename(
                title=t("Choose the video"),
                filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"),
                           (t("All files"), "*.*")])
            if not video:
                return
        try:
            subprocess.Popen([exe, srt, "/video:" + video], creationflags=NO_WINDOW)
            self.set_status(msg('Opened the video and subtitles in Subtitle Edit'))
            log("Opened the video and subtitles in Subtitle Edit: %s + %s" % (srt, video))
        except Exception:
            log("Could not open both, trying the subtitles alone:\n" + traceback.format_exc())
            try:
                subprocess.Popen([exe, srt], creationflags=NO_WINDOW)
                self.set_status(msg('Opened the subtitles in Subtitle Edit. Open the video yourself if it is not shown.'), "#ed313e")
            except Exception:
                log("Could not open Subtitle Edit:\n" + traceback.format_exc())
                self.set_status(msg('Could not open Subtitle Edit. Try opening it yourself.'), "#ed313e")

    def burn_flow(self):
        if self.busy:
            return
        video = filedialog.askopenfilename(
            title=t("Choose the video to burn the subtitles into"),
            filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"),
                       (t("All files"), "*.*")])
        if not video:
            return
        if not has_video_stream(video):
            messagebox.showinfo(t("Burn the subtitles into the video"),
                                t("This file is audio. Burning needs a video; "
                                  "the subtitles are ready in the output folder."))
            return
        guess = subtitle_for_video(video)
        if guess:
            srt = guess
        else:
            srt = filedialog.askopenfilename(
                title=t("Choose the subtitle file"), initialdir=OUT_DIR,
                filetypes=[(t("Subtitle files"), "*.srt")])
            if not srt:
                return

        self.busy = True
        self.cancelled = False
        self.failures = 0
        self.job = {"cancel": threading.Event(), "proc": None}
        self._start_clock()
        self.choose.state(["disabled"])
        self.burn_btn.state(["disabled"])
        self.cancel_btn.state(["!disabled"])
        self.queue_label.configure(text="")
        self.percent.configure(text="")
        self.bar.configure(mode="indeterminate")
        self.bar.start(12)
        self.detail.configure(text=os.path.basename(video))
        self.set_status(msg('Starting...'))
        threading.Thread(target=self.burn_worker, args=(video, srt), daemon=True).start()

    def burn_worker(self, video, srt):
        try:
            try:
                target = burn_subs(video, srt, self.job,
                                   lambda text: self.ui(lambda t=text: self.set_status(t)))
            except Cancelled:
                self.cancelled = True
                log("Burning the subtitles was cancelled")
            except Exception as error:
                self.failures = 1
                log("Burning the subtitles failed:\n%s\nLast command: %s" % (traceback.format_exc(), LAST_COMMAND))
                message = friendly_error(error)[:300]
                self.ui(lambda: self.set_status(msg('Burning the subtitles failed. Details are in the error log.'), "#ed313e"))
                self.ui(lambda m=message: self.detail.configure(text=m))
            else:
                log("Burning finished: " + target)
                self.on_burned_file(target)
                self.ui(lambda t=target: self.detail.configure(text=os.path.basename(t)))
        finally:
            self.ui(self.finish_burn)

    def finish_burn(self):
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar["value"] = 0
        self.busy = False
        self.choose.state(["!disabled"])
        self.burn_btn.state(["!disabled"])
        self.cancel_btn.state(["disabled"])
        if self.cancelled:
            self.set_status(msg('Cancelled.'), "#ed313e")
            beep(False)
        elif self.failures:
            beep(False)
        else:
            self.set_status(msg('Done. The subtitled video is in the output folder'), "#73a89a")
            beep(True)
            self.maybe_open_output()

    def on_drop(self, event):
        paths = list(self.root.tk.splitlist(event.data))
        self.enqueue(paths)

    def choose_files(self):
        paths = filedialog.askopenfilenames(
            title=t("Choose one or more videos or audio files"),
            filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"),
                       (t("Audio files"), "*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.opus *.wma"),
                       (t("All files"), "*.*")])
        if paths:
            self.enqueue(list(paths))

    def open_from_explorer(self, paths):
        """ملف جاي من قايمة كليك يمين في المستكشف: بيتضاف ويبدأ على طول.

        الفيديو والصوت بيمشوا في نفس مسار السحب (enqueue)، فمفيش مسار تشغيل تاني
        يتفرّع. النوع اللي التطبيق ما بيشتغلوش بيتقال بصراحة بدل ما يتبلع.
        """
        media = [path for path in paths
                 if os.path.splitext(str(path))[1].lower() in INPUT_EXTS]
        if media:
            self.enqueue(media)
            return
        name = os.path.basename(str(paths[0])) if paths else ""
        self.set_status(t("The app does not handle this file type: %s") % name,
                        "#ed313e")

    def enqueue(self, paths):
        if self.busy:
            self.set_status(msg('Wait for the current run to finish, then drop the files again.'),
                            "#b4791a")
            return
        videos = [p for p in paths if os.path.splitext(p)[1].lower() in INPUT_EXTS]
        if not videos:
            self.set_status(msg('No video or audio file in what you dropped. '
                                'Try mp4, mov, mkv, mp3 or wav.'), "#ed313e")
            return
        self.burn_skipped_audio = False
        self.burned_any = False
        self.burn_failed = False
        self.translation_skipped_language = False
        self.tail_skipped = False
        missing = [m for m in check_environment() if m.startswith("ffmpeg")]
        if missing:
            self.set_status(msg('Cannot start: ffmpeg is not in PATH.'), "#ed313e")
            return

        try:
            free = shutil.disk_usage(APP_DATA).free / (1024.0 ** 3)
        except Exception:
            free = 99.0
        _, duration_text = probe_video(videos[0])
        seconds = duration_seconds(duration_text)
        hours = seconds / 3600.0 if seconds else 0.0
        factor = 2.2 if self.settings.get("demucs") else 1.0
        quality = self.settings.get("quality")
        # حجم الموديل بيتحسب بس لو لسه ما نزلش، وإلا كنا بنرفض تشغيل شغال أصلاً
        model_gb = 0.0 if model_cached(quality) else MODEL_SIZES_MB.get(quality, 464) / 1024.0
        needed = 1.0 + model_gb + hours * 1.2 * factor
        if free < needed:
            message = (t("Not enough disk space. This file needs about %.1f GB and only %.1f GB is free.")
                       % (needed, free))
            if not messagebox.askyesno(t("Disk space"), message + t("\n\nContinue anyway?")):
                self.set_status(msg('Cancelled: not enough disk space.'), "#ed313e")
                return

        # تشغيل جديد: الزرار بيوصف آخر تشغيل، مش اللي قبله. المسح هنا بعد فحص
        # ffmpeg وسؤال المساحة: قبل كده كان لو المستخدم قال «لأ» على المساحة،
        # زرار آخر تشغيل كان بيتشال على الفاضي.
        self.burned_files = []
        lastrun.save(APP_DATA, [])
        self.refresh_open_burned()
        self.busy = True
        self.cancelled = False
        self.failures = 0
        self.queue = videos
        self.last_video = videos[0]
        threading.Thread(target=self.show_info, args=(videos[0],), daemon=True).start()
        self.job = {"cancel": threading.Event(), "proc": None}
        self._last_error = ""
        self._empty_files = 0
        self._transcribed_files = 0
        self.last_srt = ""
        self.reset_panel(buttons=False)
        self.show_bar(True)
        self.choose.state(["disabled"])
        try:
            if not self.cancel_btn.winfo_ismapped():
                self.cancel_btn.pack(side="right")
        except Exception:
            diag.swallowed()
        self.cancel_btn.state(["!disabled"])
        self.set_status(msg('Starting...'))
        threading.Thread(target=self.worker, daemon=True).start()

    def sync_translate_pair(self, detected):
        """بيظبط «من» في تاب الترجمة على اللغة اللي اتفكّت فعلاً.

        لو المستخدم اختار «من» بنفسه، اختياره هو اللي يمشي.
        """
        code = str(detected or "").lower()
        if code not in [value for _, value in TRANSLATE_LANGS]:
            return
        tab = getattr(self, "translate_tab", None)
        if tab is None or getattr(tab, "busy", False) or getattr(tab, "_user_picked_from", False):
            return
        try:
            if code == tab.to_code:
                tab.to_code = "en" if code == "ar" else "ar"
                fill_choices(tab.to_box, TRANSLATE_LANGS, tab.to_code)
            tab.from_code = code
            fill_choices(tab.from_box, TRANSLATE_LANGS, tab.from_code)
            tab.refresh_info()
            log("Translate direction follows the video: %s -> %s" % (tab.from_code, tab.to_code))
        except Exception:
            log("Translate direction sync failed:\n" + traceback.format_exc())

    def show_info(self, video):
        size, duration = probe_video(video)
        text = t("%s - %s - %d MB") % (os.path.basename(video), duration or t("unknown duration"), int(size))
        self.ui(lambda: self.detail.configure(text=text))

    def worker(self):
        try:
            total = len(self.queue)
            for index, video in enumerate(self.queue, 1):
                if self.job["cancel"].is_set():
                    break
                name = os.path.basename(video)
                self.ui(lambda n=name, i=index: self.queue_label.configure(text=t("File %d of %d: %s") % (i, total, n)))
                self.ui(lambda n=name: self.detail.configure(text=n))
                try:
                    srt_path, txt_path, extras, lines = process_one(
                        video, self.settings, self.job,
                        lambda text: self.ui(lambda t=text: self.set_status(t)),
                        lambda percent, eta, note, busy=False, speed=None: self.ui(
                            lambda p=percent, e=eta, n=note, b=busy: self.show_progress(p, e, n, b)))
                except Cancelled:
                    self.cancelled = True
                    log("Cancelled: " + video)
                    break
                except Exception as error:
                    self.failures += 1
                    log("Failed: %s\n%s\nLast command: %s" % (
                        video, traceback.format_exc(), LAST_COMMAND))
                    message = friendly_error(error)[:300]
                    self._last_error = message
                    self.ui(lambda n=name, m=message: self.set_status(
                        msg('Something went wrong with "%s". Details are in the error log.', n), "#ed313e"))
                    self.ui(lambda m=message: self.detail.configure(text=m))
                else:
                    if not lines and not srt_path:
                        self._empty_files += 1
                        self.ui(lambda: self.detail.configure(text=t("No speech found in this file")))
                        continue
                    self._transcribed_files += 1
                    self.last_srt = srt_path
                    log("Done: %s and %s" % (srt_path, txt_path))
                    try:
                        self.after_transcribe(video, srt_path)
                    except Exception:
                        log("Automatic next steps failed:\n" + traceback.format_exc())
                    self.ui(lambda s=srt_path: self.detail.configure(text=os.path.basename(s)))

        finally:
            self.ui(self.finish)

    def _hide_cancel(self):
        try:
            self.cancel_btn.state(["disabled"])
            self.cancel_btn.pack_forget()
        except Exception:
            diag.swallowed()

    def show_bar(self, visible=True):
        """الشريط بيظهر وقت الشغل بس."""
        try:
            if visible and not self.bar.winfo_ismapped():
                self.bar.pack(fill="x")
            elif not visible and self.bar.winfo_ismapped():
                self.bar.pack_forget()
        except Exception:
            diag.swallowed()

    def _start_clock(self):
        """ساعة واحدة شغالة طول التشغيل.

        الخطوات الطويلة بتبعت تحديثاتها بنفسها، لكن لو خطوة سكتت أو خلص
        الـticker بتاعها، الساعة دي بتضمن إن «عدّى» بيفضل بيتحرك ومايتجمّدش.
        """
        self._stop_clock()
        self._clock_job = self.root.after(1000, self._clock_tick)

    def _stop_clock(self):
        job = getattr(self, "_clock_job", None)
        if job:
            try:
                self.root.after_cancel(job)
            except Exception:
                diag.swallowed()
        self._clock_job = None

    def _clock_tick(self):
        self._clock_job = None
        if not self.busy:
            return
        state = getattr(self, "_progress_state", None)
        if state and state[3]:
            self.render_progress()
        self._clock_job = self.root.after(1000, self._clock_tick)

    def show_progress(self, percent, eta, note, busy=False):
        if busy:
            if getattr(self, "_busy_since", None) is None:
                self._busy_since = time.time()
        else:
            self._busy_since = None
        self._progress_state = (percent, eta, note, busy)
        self.render_progress()

    def set_bar_mode(self, busy, percent=0):
        """الشريط بيلف لما الخطوة مش معروف طولها، وبيتملي لما فيه نسبة حقيقية."""
        try:
            mode = str(self.bar.cget("mode"))
        except Exception:
            return
        try:
            if busy:
                if mode != "indeterminate":
                    self.bar.stop()
                    self.bar.configure(mode="indeterminate", maximum=100, value=0)
                    self.bar.start(60)
            else:
                if mode == "indeterminate":
                    self.bar.stop()
                self.bar.configure(mode="determinate", maximum=100)
                self.bar["value"] = percent
        except Exception:
            log("Progress bar mode failed:\n" + traceback.format_exc())

    def render_progress(self):
        state = getattr(self, "_progress_state", None)
        if not state:
            return
        percent, eta, note, busy = state
        self.set_bar_mode(busy, percent)
        note_text = render(note) if note else ""
        eta_text = render(eta) if eta else ""
        if busy:
            since = getattr(self, "_busy_since", None) or time.time()
            clock = clock_text(time.time() - since)
            text = (t("%s - %s so far") % (note_text, clock)) if note_text else clock
        elif percent >= 100:
            text = t("%d%%") % percent
        elif eta_text and note_text:
            text = t("%d%% - about %s left - %s") % (percent, eta_text, note_text)
        elif eta_text:
            text = t("%d%% - about %s left") % (percent, eta_text)
        elif note_text:
            text = t("%d%% - %s") % (percent, note_text)
        else:
            text = t("%d%%") % percent
        try:
            self.percent.configure(text=text)
        except Exception:
            diag.swallowed()

    def reset_panel(self, status=None, color=COLOR_TEXT, buttons=True):
        """بيرجّع كارت التفريغ لحالته الأولى كله مرة واحدة.

        قبل كده كان كل حاجة بتترجع لوحدها، فأي مسار بينسى حاجة بيسيب
        الشريط والعداد وسطر الملف على الشاشة بعد ما الشغل يخلص.
        """
        self._progress_state = None
        self._busy_since = None
        self.show_bar(False)
        try:
            self.bar.stop()
            self.bar.configure(mode="determinate", maximum=100, value=0)
        except Exception:
            diag.swallowed()
        try:
            self.percent.configure(text="")
        except Exception:
            diag.swallowed()
        try:
            self.queue_label.configure(text="")
        except Exception:
            diag.swallowed()
        try:
            self.detail.configure(text=t("Output is saved in the output folder."))
        except Exception:
            diag.swallowed()
        if buttons:
            try:
                self.cancel_btn.state(["disabled"])
                self.cancel_btn.pack_forget()
                self.choose.state(["!disabled"])
                self.burn_btn.state(["!disabled"])
            except Exception:
                diag.swallowed()
        if status is not None:
            self.set_status(status, color)

    def cancel(self):
        if self.job is not None:
            self.job["cancel"].set()
            self.set_status(msg('Stopping...'))
            self.cancel_btn.state(["disabled"])

    def current_page(self):
        """رقم التاب الظاهر. 0 = تاب التفريغ."""
        try:
            return int(self.notebook.index("current"))
        except Exception:
            return 0

    def finish(self):
        self.busy = False
        self._stop_clock()
        error = getattr(self, "_last_error", "")
        if self.cancelled:
            self.reset_panel(msg('Cancelled. What already finished is in the output folder.'), "#ed313e")
            beep(False)
        elif self.failures:
            self.reset_panel(msg('Done, but %d file had a problem. Check the error log.', self.failures), "#ed313e")
            if error:
                try:
                    self.detail.configure(text=error)
                except Exception:
                    diag.swallowed()
            beep(False)
        elif getattr(self, "_empty_files", 0) and not getattr(self, "_transcribed_files", 0):
            text = (msg("No speech found in this file") if self._empty_files == 1
                    else msg("No speech found in %d file(s)", self._empty_files))
            self.reset_panel(text, "#73a89a")
            self.detail.configure(text=t("No subtitle files were created."))
            beep(True)
        else:
            if getattr(self, "burn_failed", False):
                self.reset_panel(msg('Done. The files are ready in the output folder, '
                                     'but burning the subtitles failed.'), "#ed313e")
                try:
                    self.detail.configure(text=t(
                        "The subtitles are in the output folder; the burn did not finish. "
                        "The log has the reason."))
                except Exception:
                    diag.swallowed()
            elif getattr(self, "translation_skipped_language", False):
                # اللغة مااتعرفتش: الملفات جاهزة زي ما اتفشّرت، وآخر سطر في
                # التشغيل بيقول اللي حصل بدل ما يقول «تم» وخلاص
                self.reset_panel(msg('Done. The files are ready in the output folder. '
                                     'Translation was skipped: the language of the file '
                                     'was not detected.'), "#73a89a")
                try:
                    self.detail.configure(text=t(
                        "The subtitles stay as transcribed and are not translated: "
                        "the language of the file could not be detected."))
                except Exception:
                    diag.swallowed()
            elif getattr(self, "tail_skipped", False):
                # التفريغ واقف بدري: الملفات جاهزة زي ما اتفشّرت، وما اترجمتش
                # ولا اتحرقت، وآخر سطر في التشغيل بيقول كده بدل «تم» وخلاص
                self.reset_panel(msg('Done. The files are ready in the output folder. '
                                     'Translation and burning were skipped: the '
                                     'transcript ends well before the end of the file.'),
                                 "#73a89a")
                try:
                    self.detail.configure(text=t(
                        "The subtitles stay as transcribed and are not translated or "
                        "burned: the transcript ends well before the end of the file."))
                except Exception:
                    diag.swallowed()
            elif (getattr(self, "burn_skipped_audio", False)
                  and not getattr(self, "burned_any", False)):
                # الجملة دي بس لو مفيش أي حرق حصل في التشغيل ده
                self.reset_panel(msg('Done. The files are ready in the output folder. '
                                     'No mp4 was made: the input is audio.'), "#73a89a")
                try:
                    self.detail.configure(text=t(
                        "This file is audio, so there is no video to burn the subtitles into. "
                        "The subtitles are in the output folder."))
                except Exception:
                    diag.swallowed()
            else:
                self.reset_panel(msg('Done. The files are ready in the output folder'), "#73a89a")
            if getattr(self, "_empty_files", 0):
                self.detail.configure(text=t("No speech found in %d file(s)") % self._empty_files)
            beep(True)
            # الفتح بيحترم خيار «افتح فولدر الناتج»، مش بيفتح على طول
            self.maybe_open_output()
        log("Run finished: cancelled=%s failures=%s" % (self.cancelled, self.failures))


COLORS = [("White", "#FFFFFF"), ("Yellow", "#FFE066"),
          ("Green", "#8CE99A"), ("Light blue", "#8ED6FF")]


def color_hex(display):
    """كود اللون من اللي معروض في القايمة، بأي لغة."""
    key = i18n.key_for(str(display))
    for label, value in COLORS:
        if label == key or t(label) == display or label == display:
            return value
    return "#FFFFFF"


def color_code(display):
    key = i18n.key_for(str(display))
    for label, _ in COLORS:
        if label == key or t(label) == display or label == display:
            return label
    return COLORS[0][0]


def family_from_language(language):
    """عائلة اللغة من كود لغة التفريغ (أو arabic لو تلقائي)."""
    return LANG_SCRIPT.get(str(language or "").lower(), "arabic")


def family_from_srt(path):
    """يخمّن عائلة الخط من نص الترجمة نفسها."""
    try:
        rows = subtitles.read_subs(path)
    except Exception:
        return "arabic"
    return subtitles.family_from_text(" ".join(str(row[2]) for row in rows[:200]))


def ass_color(hex_color):
    value = str(hex_color).lstrip("#")
    if len(value) != 6:
        value = "FFFFFF"
    return "&H00%s%s%s" % (value[4:6], value[2:4], value[0:2])


FONT_CHOICES = ["Arial", "Segoe UI", "Tahoma", "Yu Gothic", "Malgun Gothic",
                "Noto Sans CJK JP", "Noto Sans CJK KR"]
POSITIONS = [("Bottom", "Bottom"), ("Top", "Top")]


def burn_style(font_size, color, position, outline, font="Arial"):
    """ستايل الحرق. المكان (فوق/تحت) مش هنا: شوف write_burnable_srt.

    libass بيقرا Alignment اللي جاي من force_style بأرقام SSA القديمة، والرقم 8
    (اللي معناه «فوق» في ASS الحديث) بيطلع النص في نص الكادر على الشمال. عشان
    كده الستايل دايمًا 2 (تحت)، والمكان بيتحدد في نص كل سطر بعلامة {\an8} اللي
    أرقامها ثابتة مهما كانت نسخة libass.
    """
    return ("FontName=%s,FontSize=%d,PrimaryColour=%s,OutlineColour=&H00000000,"
            "BorderStyle=1,Outline=%d,Shadow=0,Alignment=2,MarginV=30"
            % (font or "Arial", int(font_size), ass_color(color), int(outline)))


# ستايل احتياطي لما مفيش ستايل محسوب (شغل قديم، أو خطأ في قراءة الودجتس).
DEFAULT_BURN_STYLE = burn_style(18, "#FFFFFF", "Bottom", 2)
# علامة ASS بتخلّي السطر ده فوق الكادر، مستقلة عن ستايل الفلتر.
# القيمة نفسها في subtitles.TOP_TAG، وburn_ready_rows هي اللي بتحطها.
TOP_TAG = subtitles.TOP_TAG


def parse_time(value):
    text = str(value).strip().replace(".", ",")
    parts = text.split(":")
    try:
        if len(parts) == 3:
            hours, minutes, rest = parts
        elif len(parts) == 2:
            hours, minutes, rest = "0", parts[0], parts[1]
        else:
            return None
        if "," in rest:
            seconds, millis = rest.split(",")
        else:
            seconds, millis = rest, "0"
        millis = (millis + "000")[:3]
        return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000.0
    except Exception:
        return None


def parse_srt_text(text):
    rows = []
    for block in re.split(r"\r?\n\r?\n", text.strip()):
        lines = [line for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if lines[0].strip().isdigit():
            lines = lines[1:]
        if not lines or "-->" not in lines[0]:
            continue
        left, right = lines[0].split("-->", 1)
        start = parse_time(left)
        end = parse_time(right)
        if start is None or end is None:
            continue
        rows.append([start, end, " ".join(lines[1:]).strip()])
    return rows


def write_ass_file(path, rows, settings):
    """يكتب ass بنفس الخط والحجم واللون والمكان المختارين في البرنامج."""
    settings = settings or {}
    sample = " ".join(str(row[2]) for row in rows[:5])
    family = subtitles.family_from_text(sample) if sample.strip() else "arabic"
    font = settings.get("font_name") or subtitles.font_for(family)
    return subtitles.write_ass(path, rows, font=font,
                               size=int(settings.get("font_size", subtitles.DEFAULT_FONT_SIZE)
                                  or subtitles.DEFAULT_FONT_SIZE),
                               color=dict(COLORS).get(settings.get("font_color", "White"), "#FFFFFF"),
                               # «بدون حدود» (0) اختيار حقيقي، و"" غياب: القرار
                               # في مُحلّل واحد بدل نسخة تانية من القاعدة هنا
                               outline=subtitles.outline_width(settings.get("outline")),
                               position=settings.get("position", "Bottom"),
                               literal=True)


def write_srt_rows(path, rows):
    blocks = []
    for index, row in enumerate(rows, 1):
        blocks.append(str(index))
        blocks.append("%s --> %s" % (srt_time(row[0]), srt_time(row[1])))
        text = str(row[2]).replace("\r\n", "\n").replace("\r", "\n")
        lines = [" ".join(part.split()) for part in text.split("\n")]
        blocks.extend([part for part in lines if part] or [""])
        blocks.append("")
    with atomic_write(path, encoding="utf-8", newline="\r\n") as handle:
        handle.write("\n".join(blocks))


def short_path(path):
    """مسار طويل -> نسخة قصيرة للعرض (البداية + آخر جزئين)."""
    if not path:
        return ""
    try:
        parts = str(path).replace("/", "\\").split("\\")
        parts = [part for part in parts if part]
        if len(parts) <= 3:
            return str(path)
        head = parts[0]
        tail = "\\".join(parts[-2:])
        return head + "\\...\\" + tail
    except Exception:
        return str(path)


SILENT_TRACK_DBFS = -50.0
"""مستوى الصوت اللي تحته التراك مالوش صوت خالص، مش حد بين كلام وموسيقى.

اتقاس في 2 يناير 2027 بـ`ffmpeg volumedetect`، المتوسط على التراك كله: تراك
صمت رقمي بيقرا **-91.0 dBFS**، وكل تراك فيه أي محتوى بيقرا بعيد عن كده -
نغمة 440 هرتز **-21.1**، ضجة بمبيد 0.2 **-28.2**، و`e2e/arabic-sample.mp3`
بعد فك الترميز لمونو 16 كيلو **-27.7**، والملف الحقيقي اللي كشف العيب ده
**-13.0**. الأرضية دي بوّابة على «فيه صوت هنا ولا لأ»، مش مصنّف كلام/موسيقى:
الضجة فوقها، وده هو المقصود - كاشف ما لقاش حاجة على تراك فيه طاقة ممكن يكون
غلط، والمراجعة التانية بتتعلَّم غير مؤكدة بدل ما تتوثق.
"""


def audio_mean_level_dbfs(path, timeout=30):
    """متوسط مستوى التراك بالـdBFS، أو None لما ما يتقاسش.

    نفس طريقة `probe_video`: ffmpeg بيطبع القياس على الخرج الموحّد، والنص هو
    اللي بيتقرا. الغياب بيرجع None مش صفر: صفر dBFS هو أعلى صوت ممكن، فقيمة
    بتقول «مقدرتش أقيس» ما ينفعش تبان زي قيمة بتقول «صوت عالي».
    """
    try:
        ffmpeg = tool_path("ffmpeg")
        if not ffmpeg:
            return None
        result = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-i", path,
                                 "-af", "volumedetect", "-f", "null", "-"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                creationflags=NO_WINDOW, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout)
        found = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB",
                          result.stdout or "")
        return float(found.group(1)) if found else None
    except Exception:
        log("Could not measure the audio level:\n" + traceback.format_exc())
        return None


def retry_when_the_detector_found_nothing(model, track, kwargs, segments, has_energy):
    """مراجعة تانية مرة واحدة، لما الكاشف ما لقاش حاجة والتراك مش صمت.

    بيرجّع `(segments, info, second_pass)`: `info` هو اللي رجّعته المراجعة
    التانية أو None لو ما فيش مراجعة، و`second_pass` بيقول إن اللي اتقرا جه من
    مراجعة تانية عشان يتعلَّم غير مؤكد.

    الشرطين الاتنين لازمين. الكاشف اللي لقى سطور قال حاجة، والمراجعة التانية
    على الشغل اللي لقاه بتضاعف الوقت عشان تشكّك في نتيجة شغالة - فما بتشتغلش
    خالص. والتراك الصامت مالهوش كلام يطلع، فمراجعة تانية عليه بتضيع وقت
    وبتحط كلام من دماغ الموديل مكان ما مفيش كلام. واللي بيفضل هو الحالة اللي
    الكاشف بيسيب فيها الملف فاضي وفيه صوت: ساعتها اللي فشل هو فلتر الكاشف،
    وده اللي المراجعة التانية بتقيسه.
    """
    # `iter` مرة واحدة: `next(iter(list))` بيبني مكرر جديد كل مرة، والسطر اللي
    # اتقرا كان بيرجع مرتين لو اللي وصّل قايمة مش مولّد.
    segments = iter(segments)
    first = next(segments, None)
    if first is not None:
        # السطر اللي اتقرا عشان نعرف، بيرجع مكانه الأول: البيك مش جزء من
        # التفريغ، وما ينفعش يضيع سطر عشان حاجة اتقاست.
        return itertools.chain([first], segments), None, False
    if not has_energy:
        return iter(()), None, False
    again, info = model.transcribe(track, **dict(kwargs, vad_filter=False))
    return again, info, True


def probe_video(path):
    size = 0
    try:
        size = os.path.getsize(path) / (1024.0 * 1024.0)
    except Exception:
        diag.swallowed()
    duration = ""
    try:
        ffmpeg = tool_path("ffmpeg")
        if ffmpeg:
            result = subprocess.run([ffmpeg, "-i", path], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                                    text=True, encoding="utf-8", errors="replace",
                                    timeout=20)
            found = re.search(r"Duration:\s*(\d+):(\d+):(\d+)", result.stdout or "")
            if found:
                duration = "%d:%02d:%02d" % (int(found.group(1)), int(found.group(2)),
                                             int(found.group(3)))
    except Exception:
        log("Could not read the video info:\n" + traceback.format_exc())
    return size, duration


def open_folder_path(path):
    try:
        os.makedirs(path, exist_ok=True)
        if os.name == "nt":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        log("Could not open the folder:\n" + traceback.format_exc())


def beep(ok=True):
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK if ok else winsound.MB_ICONHAND)
    except Exception:
        diag.swallowed()


def newest_srt():
    if os.path.isdir(OUT_DIR):
        found = [os.path.join(OUT_DIR, name) for name in os.listdir(OUT_DIR)
                 if name.lower().endswith(".srt")]
        if found:
            return max(found, key=os.path.getmtime)
    return ""


def open_path_in_subtitle_edit(path):
    exe = find_subtitle_edit()
    if not exe:
        return t("Subtitle Edit is not in its default location")
    try:
        subprocess.Popen([exe, path], creationflags=NO_WINDOW)
        return ""
    except Exception:
        log("Could not open Subtitle Edit:\n" + traceback.format_exc())
        return t("Could not open Subtitle Edit")


class EditorTab:
    def __init__(self, parent, log_fn, settings=None):
        self.log = log_fn
        self.settings = settings or {}
        self.rows = []
        self.history = []
        self.path = ""
        self.frame = tk.Frame(parent, bg="#ffffff", padx=16, pady=6)

        top = tk.Frame(self.frame, bg="#ffffff")
        top.pack(fill="x")
        ttk.Button(top, text=t("Open a subtitle file"), command=self.open_file).pack(side="right")
        ttk.Button(top, text=t("Save"), command=self.save,
                   style="Accent.TButton").pack(side="right", padx=(0, 6))
        ttk.Button(top, text=t("Save as"), command=self.save_as).pack(side="right", padx=(0, 6))
        ttk.Button(top, text=t("Open in Subtitle Edit"), command=self.open_in_se).pack(side="right", padx=(0, 6))
        ttk.Button(top, text=t("Open the output folder"),
                   command=lambda: open_folder_path(OUT_DIR)).pack(side="right", padx=(0, 6))
        self.path_label = tk.Label(self.frame, text=t("No file open"), bg="#ffffff",
                                   fg="#585254", font=("Segoe UI", 9), anchor="e")
        self.path_label.pack(fill="x", pady=(6, 0))

        mid = tk.Frame(self.frame, bg="#ffffff")
        mid.pack(fill="both", expand=True, pady=(10, 0))
        # height هنا أقل من المساحة المتاحة: الشجرة بتتمدّد لتحت برضه،
        # والمقاس ده بس بيحدد أقل ارتفاع تطلبه، فبيسيب هامش أمان للخطوط الأكبر
        self.tree = ttk.Treeview(mid, columns=("n", "start", "end", "text"),
                                 show="headings", height=8)
        for column, title, width, anchor in (("n", "#", 46, "center"),
                                             ("start", t("Start"), 110, "center"),
                                             ("end", t("End"), 110, "center"),
                                             ("text", t("Text"), 520, "e")):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, anchor=anchor)
        scroll = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<Double-1>", self.on_double_click)
        self.frame.bind_all("<Control-o>",
                            lambda e: hotkey_if_visible(self.frame, self.open_file))
        self.frame.bind_all("<Control-s>",
                            lambda e: hotkey_if_visible(self.frame, self.save))
        self.frame.bind_all("<Control-z>",
                            lambda e: hotkey_if_visible(self.frame, self.undo))

        row1 = tk.Frame(self.frame, bg="#ffffff")
        row1.pack(fill="x", pady=(10, 0))
        for text, command in ((t("Add line"), self.add_row), (t("Delete"), self.delete_rows),
                              (t("Merge"), self.merge_rows), (t("Split"), self.split_row),
                              (t("Find and replace"), self.open_find), (t("Undo"), self.undo)):
            ttk.Button(row1, text=text, command=command).pack(side="right", padx=(0, 6))

        row_export = tk.Frame(self.frame, bg="#ffffff")
        row_export.pack(fill="x", pady=(6, 0))
        for label, kind in ((t("Export PDF"), "pdf"), (t("Export Word"), "docx"),
                            (t("Export ASS"), "ass"), (t("Export VTT"), "vtt")):
            ttk.Button(row_export, text=label,
                       command=lambda k=kind: self.export_as(k)).pack(side="right", padx=(0, 6))
        tk.Label(row_export, text=t("Export the subtitles as:"), bg="#ffffff", fg="#585254",
                 font=("Segoe UI", 9), anchor="e").pack(side="right", padx=(0, 10))

        row1b = tk.Frame(self.frame, bg="#ffffff")
        row1b.pack(fill="x", pady=(6, 0))
        self.sync_button = None
        for text, command in ((t("Tidy the lines"), self.tidy_rows),
                              (t("Check the quality"), self.check_quality),
                              (t("Sync with the video"), self.sync_with_video)):
            button = ttk.Button(row1b, text=text, command=command)
            button.pack(side="right", padx=(0, 6))
            if command == self.sync_with_video:
                self.sync_button = button
        if FROZEN and not ffsubsync_available() and self.sync_button is not None:
            # الحزمة بتيجي من غير ffsubsync، فالزرار مقفول وبيقول السبب بدل ما يفشل
            self.sync_button.configure(state="disabled",
                                       text=t("Sync with the video (not available)"))

        row2 = tk.Frame(self.frame, bg="#ffffff")
        row2.pack(fill="x", pady=(6, 0))
        for label, delta in ((t("-5 s"), -5.0), (t("-0.5 s"), -0.5), (t("+0.5 s"), 0.5), (t("+5 s"), 5.0)):
            ttk.Button(row2, text=label, command=lambda d=delta: self.shift(d)).pack(side="right", padx=(0, 6))
        tk.Label(row2, text=t("The shift applies to the selection, or to everything when nothing is selected"),
                 bg="#ffffff", fg="#585254", font=("Segoe UI", 9), anchor="e").pack(side="right", padx=(0, 14))
        tk.Label(self.frame, text=t("Double-click any cell to edit it, Enter to save."),
                 bg="#ffffff", fg="#585254", font=("Segoe UI", 9), anchor="e").pack(fill="x", pady=(8, 0))

    def selected(self):
        return sorted(int(item) for item in self.tree.selection())

    def push(self):
        self.history.append([list(row) for row in self.rows])
        if len(self.history) > 60:
            self.history.pop(0)

    def undo(self):
        if self.history:
            self.rows = self.history.pop()
            self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(index),
                             values=(index + 1, srt_time(row[0]), srt_time(row[1]), row[2]))

    def open_file(self):
        path = filedialog.askopenfilename(title=t("Choose a subtitle file"), initialdir=OUT_DIR,
                                          filetypes=[(t("Subtitle files"), "*.srt"), (t("All files"), "*.*")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            rows = subtitles.read_subs(path)
            rows = [[float(row[0]), float(row[1]), str(row[2])] for row in rows]
        except Exception:
            self.log("Could not read the file:\n" + traceback.format_exc())
            messagebox.showwarning(t("Could not open the subtitles"),
                                   t("Could not read this file: ") + os.path.basename(str(path)))
            return
        if not rows:
            self.log("No subtitle lines found in: " + str(path))
            messagebox.showwarning(
                t("Could not open the subtitles"),
                t("This file has no subtitle lines that {product} can read, so it was not opened."))
            return
        self.rows = rows
        self.history = []
        # الملف اللي مش srt (زي ass) بنقراه، وبنحفظ في srt جديد جنبه،
        # عشان Ctrl+S ما يكتبش فوق الملف الأصلي.
        target = str(path)
        if os.path.splitext(target)[1].lower() not in (".srt", ".vtt"):
            target = os.path.splitext(target)[0] + ".srt"
        self.path = target
        self.path_label.configure(text=target)
        self.refresh()
        self.log("Opened: " + str(path) + ("" if target == str(path) else " -> " + target))

    def save(self):
        if not self.path:
            self.save_as()
            return
        # حماية: مفيش كتابة ملف فاضي فوق ملف فيه ترجمة
        try:
            if not self.rows and os.path.exists(self.path) and os.path.getsize(self.path) > 0:
                self.log("Refused to write an empty file over: " + self.path)
                messagebox.showwarning(
                    t("Nothing was saved"),
                    t("{product} will not overwrite %s with an empty file.")
                    % os.path.basename(self.path))
                return
        except Exception:
            self.log("Overwrite check failed:\n" + traceback.format_exc())
        # الفحص قبل النسخة الاحتياطية: الحفظ المرفوض ما بيسيبش وراه حاجة -
        # لا ملف مكتوب ولا .bak.
        try:
            qc.refuse_unfillable_spans(self.rows, action="save")
        except qc.UnfillableSpan as error:
            messagebox.showwarning(t("Something went wrong"),
                                   unfillable_span_message(error, "save"))
            self.log(unfillable_span_message(error, "save"))
            return
        try:
            shutil.copyfile(self.path, self.path + ".bak")
        except Exception:
            self.log("Could not make a backup copy:\n" + traceback.format_exc())
        try:
            write_srt_rows(self.path, self.rows)
            self.log("Saved: " + self.path)
        except Exception:
            self.log("Could not save:\n" + traceback.format_exc())

    def save_as(self):
        path = filedialog.asksaveasfilename(title=t("Save the subtitles as"), initialdir=OUT_DIR,
                                            defaultextension=".srt",
                                            filetypes=[(t("Subtitle files"), "*.srt")])
        if path:
            self.path = path
            self.path_label.configure(text=path)
            self.save()

    def export_as(self, kind):
        """تصدير الترجمة بصيغة زيادة: vtt / ass / docx / pdf."""
        if not self.rows:
            self.log("There is nothing to export yet")
            messagebox.showinfo(t("Nothing to export"), t("Open or write some lines first."))
            return
        titles = {"vtt": "Export as WebVTT", "ass": "Export as ASS",
                  "docx": "Export as Word", "pdf": "Export as PDF"}
        extensions = {"vtt": ".vtt", "ass": ".ass", "docx": ".docx", "pdf": ".pdf"}
        extension = extensions[kind]
        try:
            qc.refuse_unfillable_spans(self.rows)
        except qc.UnfillableSpan as error:
            messagebox.showwarning(t("Something went wrong"), unfillable_span_message(error))
            self.log(unfillable_span_message(error))
            return
        base = os.path.splitext(os.path.basename(self.path or "subtitles"))[0]
        path = filedialog.asksaveasfilename(
            title=t(titles[kind]), initialdir=OUT_DIR,
            initialfile=base + extension, defaultextension=extension,
            filetypes=[(kind.upper(), "*" + extension)])
        if not path:
            return
        try:
            if kind == "vtt":
                exports.write_vtt(path, self.rows)
            elif kind == "ass":
                write_ass_file(path, self.rows, self.settings)
            elif kind == "docx":
                exports.write_docx(path, self.rows, title=base)
            else:
                if not exports.pdf_available():
                    raise RuntimeError(t("PDF export needs one extra library (fpdf2) - run the setup again to install it"))
                exports.write_pdf(path, self.rows, title=base)
        except Exception:
            self.log("Export failed:\n" + traceback.format_exc())
            messagebox.showwarning(t("Something went wrong"),
                                   t("The file was not written. Details are in the log."))
            return
        self.log("Exported: " + path)
        messagebox.showinfo(t("Done"), t("Saved:") + "\n" + path)

    def open_in_se(self):
        if self.path:
            problem = open_path_in_subtitle_edit(self.path)
            if problem:
                self.log(problem)

    def on_double_click(self, event):
        if self.tree.identify("region", event.x, event.y) != "cell":
            return
        column = self.tree.identify_column(event.x)
        item = self.tree.identify_row(event.y)
        if not item or column == "#1":
            return
        box = self.tree.bbox(item, column)
        if not box:
            return
        index = int(item)
        key = {"#2": "start", "#3": "end", "#4": "text"}.get(column)
        if key is None:
            return
        entry = tk.Entry(self.tree)
        entry.place(x=box[0], y=box[1], width=box[2], height=box[3])
        if key == "text":
            entry.insert(0, self.rows[index][2])
        else:
            entry.insert(0, srt_time(self.rows[index][0 if key == "start" else 1]))
        entry.focus()

        def commit(event=None):
            value = entry.get()
            entry.destroy()
            if key == "text":
                self.push()
                self.rows[index][2] = value
            else:
                seconds = parse_time(value)
                if seconds is None:
                    return
                self.push()
                self.rows[index][0 if key == "start" else 1] = seconds
            self.refresh()

        entry.bind("<Return>", commit)
        entry.bind("<FocusOut>", commit)
        entry.bind("<Escape>", lambda e: entry.destroy())

    def add_row(self):
        self.push()
        chosen = self.selected()
        if chosen:
            position = chosen[-1] + 1
            start = self.rows[chosen[-1]][1]
        else:
            position = len(self.rows)
            start = self.rows[-1][1] if self.rows else 0.0
        self.rows.insert(position, [start, start + 2.0, ""])
        self.refresh()
        self.tree.selection_set(str(position))

    def delete_rows(self):
        chosen = self.selected()
        if chosen:
            self.push()
            for index in reversed(chosen):
                del self.rows[index]
            self.refresh()

    def merge_rows(self):
        chosen = self.selected()
        if len(chosen) >= 2 and chosen[1] == chosen[0] + 1:
            first, second = chosen[0], chosen[1]
            self.push()
            text = (self.rows[first][2] + " " + self.rows[second][2]).strip()
            self.rows[first] = [self.rows[first][0], self.rows[second][1], text]
            del self.rows[second]
            self.refresh()

    def split_row(self):
        chosen = self.selected()
        if chosen:
            index = chosen[0]
            start, end, text = self.rows[index]
            middle = (start + end) / 2.0
            words = text.split()
            if len(words) < 2:
                # كلمة واحدة مالهاش نصين، والتقسيم كان بيكرّرها في السطرين
                self.log("Split skipped: the line has one word")
                return
            half = len(words) // 2
            self.push()
            self.rows[index] = [start, middle, " ".join(words[:half])]
            self.rows.insert(index + 1, [middle, end, " ".join(words[half:])])
            self.refresh()

    def shift(self, delta):
        chosen = self.selected() or list(range(len(self.rows)))
        self.push()
        for index in chosen:
            start, end, text = self.rows[index]
            self.rows[index] = [max(0.0, start + delta), max(0.0, end + delta), text]
        self.refresh()

    def current_family(self):
        return subtitles.family_from_text(" ".join(str(row[2]) for row in self.rows[:200]))

    def tidy_rows(self):
        if not self.rows:
            return
        self.push()
        family = self.current_family()
        self.rows = subtitles.reflow(subtitles.fix_timings(self.rows), family)
        self.refresh()
        self.log("Lines are tidy now: %d" % len(self.rows))

    def check_quality(self):
        family = self.current_family()
        notes = subtitles.issues(self.rows, family)
        counts = {}
        for note in notes:
            counts[note["kind"]] = counts.get(note["kind"], 0) + 1
        if not notes:
            messagebox.showinfo(t("Quality check"), t("No problems found."))
            return
        lines = []
        for kind, label in (("too_long", t("Too long: %d lines")),
                            ("too_fast", t("Too fast: %d lines")),
                            ("too_short", t("Too short: %d lines")),
                            ("overlap", t("Overlapping: %d lines"))):
            if counts.get(kind):
                lines.append(label % counts[kind])
        messagebox.showinfo(t("Quality check"), "\n".join(lines))

    def sync_with_video(self):
        if not self.path:
            return
        if not ffsubsync_available():
            if FROZEN:
                messagebox.showinfo(t("Sync with the video"),
                                    t("Syncing needs ffsubsync, and it is not part of this version. "
                                      "The normal setup.bat version can install it."))
            else:
                messagebox.showinfo(t("Sync with the video"),
                                    t("Install ffsubsync first: py -3.11 -m pip install ffsubsync"))
            return
        video = filedialog.askopenfilename(
            title=t("Choose the video to sync with"), initialdir=OUT_DIR,
            filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"),
                       (t("All files"), "*.*")])
        if not video:
            return
        target = self.path + ".synced.srt"
        self.log("Syncing the subtitles with the audio...")
        job = {"cancel": threading.Event(), "proc": None}

        def work():
            try:
                if FROZEN:
                    # جوّه الحزمة مفيش python: البرنامج نفسه بيشتغل في مود المزامنة
                    cmd = [sys.executable, "--ffsubsync", video, "-i", self.path, "-o", target]
                else:
                    cmd = [console_python(), "-m", "ffsubsync.ffsubsync", video, "-i", self.path,
                           "-o", target]
                run_cmd(cmd, job)
            except Exception:
                detail = traceback.format_exc()
                self.log("Sync failed:\n" + detail)
                if ffsubsync_available():
                    # ffsubsync موجود، فالمشكلة حاجة تانية: نعرض آخر سطر من الخطأ
                    last = [line for line in detail.strip().splitlines() if line.strip()][-1:]
                    shown = last[0] if last else detail.strip()[-200:]
                else:
                    shown = t("Install ffsubsync first: py -3.11 -m pip install ffsubsync")
                ui_call(self.frame, lambda text=shown: messagebox.showerror(t("Sync failed"), text))
                return
            ui_call(self.frame, lambda: self.after_sync(target))

        threading.Thread(target=work, daemon=True).start()

    def after_sync(self, path):
        if os.path.exists(path):
            self.load(path)
            self.log("Subtitles synced.")
        else:
            self.log("Sync failed:\n" + "no output file")

    def open_find(self):
        window = tk.Toplevel(self.frame)
        window.title(t("Find and replace"))
        window.configure(bg="#ffffff")
        window.geometry("440x210")
        tk.Label(window, text=t("Find"), bg="#ffffff", anchor="e").pack(fill="x", padx=14, pady=(12, 2))
        find_entry = tk.Entry(window, justify="right")
        find_entry.pack(fill="x", padx=14)
        tk.Label(window, text=t("Replace with"), bg="#ffffff", anchor="e").pack(fill="x", padx=14, pady=(8, 2))
        replace_entry = tk.Entry(window, justify="right")
        replace_entry.pack(fill="x", padx=14)

        def run(only_selected):
            needle = find_entry.get()
            if not needle:
                return
            targets = self.selected() if only_selected else list(range(len(self.rows)))
            self.push()
            count = 0
            for index in targets:
                if needle in self.rows[index][2]:
                    self.rows[index][2] = self.rows[index][2].replace(needle, replace_entry.get())
                    count += 1
            self.refresh()
            self.log("Replaced: %d lines" % count)
            window.destroy()

        buttons = tk.Frame(window, bg="#ffffff")
        buttons.pack(fill="x", padx=14, pady=12)
        ttk.Button(buttons, text=t("Replace all"), command=lambda: run(False)).pack(side="right")
        ttk.Button(buttons, text=t("In selection"), command=lambda: run(True)).pack(side="right", padx=(0, 6))
        ttk.Button(buttons, text=t("Cancel"), command=window.destroy).pack(side="left")


class BurnTab:
    def __init__(self, parent, log_fn, settings, on_burned=None):
        self.log = log_fn
        self.settings = settings
        self.on_burned = on_burned
        self.busy = False
        self.job = None
        self.last_output = ""
        self.frame = tk.Frame(parent, bg="#ffffff", padx=16, pady=6)

        self.video_var = tk.StringVar(value=settings.get("last_video", ""))
        self.srt_var = tk.StringVar(value=settings.get("last_srt", ""))
        self.pick_row(t("Video"), self.video_var, self.pick_video)
        self.pick_row(t("Subtitle file"), self.srt_var, self.pick_srt)

        # صفوف الإعدادات على عمودين، عشان الكارت يتملى بدل ما الكنترولز تتكدس يمين
        def grid_row(parent, columns=2):
            for index in range(columns):
                parent.grid_columnconfigure(index, weight=1, uniform="cfg")
            return parent

        def cell(parent, row, column, label_text, factory):
            holder = tk.Frame(parent, bg="#ffffff")
            holder.grid(row=row, column=column, sticky="ew", padx=(10, 10), pady=(0, 6))
            tk.Label(holder, text=label_text, bg="#ffffff", fg="#251f21", anchor="e",
                     font=("Segoe UI", 10)).pack(side="right", padx=(0, 6))
            widget = factory(holder)
            widget.pack(side="right")
            return widget

        options = grid_row(tk.Frame(self.frame, bg="#ffffff"))
        options.pack(fill="x", pady=(12, 0))
        self.size_box = cell(options, 0, 0, t("Font size"),
                             lambda p: ttk.Spinbox(p, from_=10, to=72, width=5))
        self.size_box.set(settings.get("font_size", subtitles.DEFAULT_FONT_SIZE))
        self.color_box = cell(options, 0, 1, t("Colour"),
                              lambda p: ttk.Combobox(p, state="readonly", width=10,
                                                     values=[t(label) for label, _ in COLORS]))
        self.color_box.set(t(settings.get("font_color", COLORS[0][0])))
        color_pairs = [(label, label) for label, _ in COLORS]
        i18n.on_language_change(
            lambda: fill_choices(self.color_box, color_pairs,
                                 self.settings.get("font_color", "White")))
        self.position_box = cell(options, 1, 0, t("Position"),
                                 lambda p: ttk.Combobox(p, state="readonly", width=6,
                                                        values=[t("Bottom"), t("Top")]))
        self.position_box.set(t(settings.get("position", "Bottom")))
        i18n.on_language_change(
            lambda: fill_choices(self.position_box, POSITIONS, self.settings.get("position", "Bottom")))
        self.outline_box = cell(options, 1, 1, t("Outline width"),
                                lambda p: ttk.Spinbox(p, from_=0, to=8, width=5))
        self.outline_box.set(settings.get("outline", subtitles.DEFAULT_OUTLINE))

        font_row = grid_row(tk.Frame(self.frame, bg="#ffffff"))
        font_row.pack(fill="x", pady=(8, 0))
        self.font_box = cell(font_row, 0, 0, t("Font"),
                             lambda p: ttk.Combobox(p, state="readonly", width=22,
                                                    values=[t("Automatic (by language)")] + FONT_CHOICES))
        self.font_box.set(settings.get("font_name") or t("Automatic (by language)"))
        i18n.on_language_change(self.refresh_font_box)
        self.preset_box = cell(font_row, 0, 1, t("Preset"),
                               lambda p: ttk.Combobox(p, state="readonly", width=16,
                                                      values=self.preset_names()))
        self.preset_box.set(t("None"))
        self.preset_box.bind("<<ComboboxSelected>>", self.apply_preset)
        # قايمة البريسِت والاختيار الحالي لازم يترجموا مع تبديل اللغة
        i18n.on_language_change(self.refresh_preset_box)

        def button_cell(parent, row, column, label_text, command):
            holder = tk.Frame(parent, bg="#ffffff")
            holder.grid(row=row, column=column, sticky="ew", padx=(10, 10), pady=(4, 0))
            ttk.Button(holder, text=label_text, command=command).pack(side="right")

        button_cell(font_row, 1, 0, t("Save preset"), self.save_preset)
        button_cell(font_row, 1, 1, t("Delete preset"), self.delete_preset)

        actions = tk.Frame(self.frame, bg="#ffffff")
        actions.pack(fill="x", pady=(16, 0))
        self.burn_btn = ttk.Button(actions, text=t("Burn the subtitles"),
                                   command=lambda: self.start(False), style="Accent.TButton")
        self.burn_btn.pack(side="right")
        self.preview_btn = ttk.Button(actions, text=t("Preview 30 seconds"), command=lambda: self.start(True))
        self.preview_btn.pack(side="right", padx=(0, 8))
        self.cancel_btn = ttk.Button(actions, text=t("Cancel"), command=self.cancel,
                                     state="disabled", style="Cancel.TButton")
        self.cancel_btn.pack(side="right", padx=(0, 8))
        openers = tk.Frame(self.frame, bg="#ffffff")
        openers.pack(fill="x", pady=(8, 0))
        ttk.Button(openers, text=t("Open the burned video in Subtitle Edit"),
                   command=self.open_output_in_se).pack(side="right")
        ttk.Button(openers, text=t("Open the output folder"),
                   command=lambda: open_folder_path(OUT_DIR)).pack(side="right", padx=(0, 8))
        openers2 = tk.Frame(self.frame, bg="#ffffff")
        openers2.pack(fill="x", pady=(6, 0))
        ttk.Button(openers2, text=t("Open the video and subtitles in Subtitle Edit"),
                   command=self.open_both).pack(side="right")
        self.frame.bind_all("<F5>",
                            lambda e: hotkey_if_visible(self.frame, lambda: self.start(False)))
        self.frame.bind_all("<Escape>",
                            lambda e: hotkey_if_visible(self.frame, self.cancel))
        # فراغ بيتمدّد: الفورم فوق وحالة الشغل تحت، بدل ما الصفحة تبان ناقصة
        spacer = tk.Frame(self.frame, bg="#ffffff")
        spacer.pack(fill="both", expand=True)

        self.status = tk.Label(self.frame, text=t("Choose a video and a subtitle file, then start."),
                               bg="#ffffff", fg="#585254", font=("Segoe UI", 10),
                               anchor="e", justify="right", wraplength=900)
        self.status.pack(fill="x", pady=(16, 6))
        self.status_line = StatusLine(self.status)
        self.bar = ttk.Progressbar(self.frame, mode="determinate", maximum=100)
        self.bar.pack(fill="x")
        self.detail = tk.Label(self.frame, text="", bg="#ffffff", fg="#585254",
                               font=("Segoe UI", 9), anchor="e", justify="right", wraplength=900)
        self.detail.pack(fill="x", pady=(6, 0))

    def pick_row(self, label, variable, command):
        row = tk.Frame(self.frame, bg="#ffffff")
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text=label, bg="#ffffff", anchor="e", width=12).pack(side="right")
        make_field(row, variable).pack(side="right", fill="x", expand=True, padx=(8, 8))
        ttk.Button(row, text=t("Choose"), command=command).pack(side="right")

    def pick_video(self):
        path = filedialog.askopenfilename(
            title=t("Choose the video"),
            filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"), (t("All files"), "*.*")])
        if path:
            self.video_var.set(path)
            self.settings["last_video"] = path
            save_settings(self.settings)

    def pick_srt(self):
        path = filedialog.askopenfilename(title=t("Choose the subtitle file"), initialdir=OUT_DIR,
                                          filetypes=[(t("Subtitle files"), "*.srt")])
        if path:
            self.srt_var.set(path)
            self.settings["last_srt"] = path
            save_settings(self.settings)

    def refresh_preset_box(self):
        """يحدّث أسماء البريسِت بلغة الواجهة الحالية من غير ما يغيّر اختياره."""
        try:
            current = str(self.preset_box.get())
        except Exception:
            current = ""
        names = list(self.preset_names())
        try:
            self.preset_box.configure(values=names)
        except Exception:
            diag.swallowed()
        if current in names:
            try:
                self.preset_box.set(current)
            except Exception:
                diag.swallowed()
        else:
            try:
                self.preset_box.set(t("None"))
            except Exception:
                diag.swallowed()

    def refresh_font_box(self):
        chosen = self.settings.get("font_name") or t("Automatic (by language)")
        self.font_box.configure(values=[t("Automatic (by language)")] + FONT_CHOICES)
        self.font_box.set(chosen if chosen in FONT_CHOICES else t("Automatic (by language)"))

    def family(self):
        """عائلة اللغة من ملف الترجمة نفسه، وإلا من لغة التفريغ."""
        srt = self.srt_var.get().strip()
        if srt and os.path.exists(srt):
            return family_from_srt(srt)
        return family_from_language(self.settings.get("language"))

    def font_name(self):
        chosen = self.font_box.get()
        if not chosen or chosen == t("Automatic (by language)"):
            return subtitles.font_for(self.family())
        return chosen

    def position_code(self):
        code = i18n.key_for(self.position_box.get())
        return "Top" if str(code).lower() == "top" else "Bottom"

    def style(self):
        return burn_style(self.size_box.get(), color_hex(self.color_box.get()),
                          self.position_code(), self.outline_box.get(),
                          font=self.font_name())

    def preset_names(self):
        presets = self.settings.get("presets") or {}
        return [t("None")] + sorted(presets.keys())

    def current_style(self):
        return {"font_size": self.size_box.get(),
                "font_color": color_code(self.color_box.get()),
                "position": self.position_code(),
                "outline": self.outline_box.get(),
                "font_name": "" if self.font_box.get() == t("Automatic (by language)")
                else self.font_box.get()}

    def apply_preset(self, event=None):
        name = self.preset_box.get()
        presets = self.settings.get("presets") or {}
        if name in presets:
            style = presets[name]
            self.size_box.set(style.get("font_size", subtitles.DEFAULT_FONT_SIZE))
            self.color_box.set(t(style.get("font_color", "White")))
            self.position_box.set(t(style.get("position", "Bottom")))
            self.outline_box.set(style.get("outline", subtitles.DEFAULT_OUTLINE))
            self.font_box.set(style.get("font_name") or t("Automatic (by language)"))
            self.save_options()

    def save_preset(self):
        name = simpledialog.askstring(t("Save preset"), t("Preset name:"),
                                      parent=self.frame)
        if not name:
            return
        presets = self.settings.get("presets") or {}
        presets[name.strip()] = self.current_style()
        self.settings["presets"] = presets
        save_settings(self.settings)
        self.preset_box.configure(values=self.preset_names())
        self.preset_box.set(name.strip())
        self.status_line.set(msg('Preset saved.'), "#73a89a")

    def delete_preset(self):
        name = self.preset_box.get()
        presets = self.settings.get("presets") or {}
        if name in presets:
            presets.pop(name, None)
            self.settings["presets"] = presets
            save_settings(self.settings)
            self.preset_box.configure(values=self.preset_names())
            self.preset_box.set(t("None"))
            self.status_line.set(msg('Preset deleted.'), "#73a89a")

    def save_options(self):
        style = self.current_style()
        self.settings["font_size"] = style["font_size"]
        self.settings["font_color"] = style["font_color"]
        self.settings["position"] = style["position"]
        self.settings["outline"] = style["outline"]
        self.settings["font_name"] = style["font_name"]
        save_settings(self.settings)

    def start(self, preview):
        if self.busy:
            return
        video = self.video_var.get().strip()
        srt = self.srt_var.get().strip()
        if not video or not os.path.exists(video):
            self.status_line.set(msg('The video file does not exist.'), "#ed313e")
            return
        if not srt or not os.path.exists(srt):
            self.status_line.set(msg('The subtitle file does not exist.'), "#ed313e")
            return
        if not tool_path("ffmpeg"):
            self.status_line.set(msg('ffmpeg is not in PATH.'), "#ed313e")
            return
        self.save_options()
        self.busy = True
        self.job = {"cancel": threading.Event(), "proc": None}
        self.burn_btn.state(["disabled"])
        self.preview_btn.state(["disabled"])
        self.cancel_btn.state(["!disabled"])
        self.show_bar(True)
        self.bar.configure(mode="indeterminate")
        self.bar.start(12)
        self.status_line.set(msg('Starting...'), "#251f21")
        self.detail.configure(text=os.path.basename(video))
        # ستايل الحرق بيتقرأ من الودجتس، فلازم يتقري على الخيط الرئيسي
        # قبل ما نبدأ خيط الشغل (Tk مش آمن من خيوط تانية).
        try:
            style = self.style()
        except Exception:
            log("Could not read the burn style, using the default:\n" + traceback.format_exc())
            style = DEFAULT_BURN_STYLE
        # المكان بيتقرا هنا (الخيط الرئيسي) ويتنقل للخيط التاني كقيمة،
        # عشان run_ffmpeg ميجيبش حاجة من الودجتس لوحده
        top = self.position_code() == "Top"
        threading.Thread(target=self.worker, args=(preview, video, srt, style, top),
                         daemon=True).start()

    def worker(self, preview, video, srt, style="", top=False):
        try:
            target = self.run_ffmpeg(preview, video, srt, style, top)
        except Cancelled:
            ui_call(self.frame, lambda: self.finish(t("Cancelled."), "#ed313e", ""))
        except Exception as error:
            self.log("Burning failed:\n%s\nLast command: %s" % (traceback.format_exc(), LAST_COMMAND))
            message = friendly_error(error)[:300]
            ui_call(self.frame, lambda: self.finish(t("An error occurred. Details are in the error log."),
                                                    "#ed313e", message))
        else:
            self.last_output = target
            self.log("Burning finished: " + target)
            if self.on_burned is not None:
                self.on_burned(target)
            ui_call(self.frame, lambda: self.finish(t("Done. The file is ready in the output folder"),
                                                    "#73a89a", os.path.basename(target)))
            if preview:
                try:
                    if os.name == "nt":
                        os.startfile(target)
                    else:
                        subprocess.Popen(["xdg-open", target])
                except Exception:
                    self.log("Could not open the file:\n" + traceback.format_exc())

    def run_ffmpeg(self, preview, video, srt, style="", top=False):
        """نفس فولدر الحرق بتاع burn_subs: كل محاولة ليها subs.srt بتاعها."""
        with burn_work_dir() as burn_dir:
            return self._run_ffmpeg(preview, video, srt, burn_dir, style, top)

    def _run_ffmpeg(self, preview, video, srt, burn_dir, style="", top=False):
        """نفس مسار الحرق: المعاينة بتنادي `_burn_subs` مش بتبني أمر لوحدها.

        التنفيذين كانوا بيدوا ستايلين ونتيجتين: المعاينة بستايل مكتوب في
        مكانه ومافيش عندها بوابة «Nothing to burn»، ولا stream maps ولا قرار
        الصوت ولا pix_fmt/faststart - فالملف اللي الشخص بيقيس عليه مش اللي
        هيتسلّم. دلوقتي فيه مسار واحد.
        """
        # التاب ده مالوش `log`، وده مش سبب يبقى ليه أمر تاني.
        on_status = getattr(self, "log", None) or (lambda text: None)
        return _burn_subs(video, srt, self.job, on_status, burn_dir, style, top,
                          preview=preview)

    def show_bar(self, visible=True):
        try:
            if visible and not self.bar.winfo_ismapped():
                self.bar.pack(fill="x")
            elif not visible and self.bar.winfo_ismapped():
                self.bar.pack_forget()
        except Exception:
            diag.swallowed()

    def finish(self, text, color, detail):
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar["value"] = 0
        self.show_bar(False)
        self.busy = False
        self.burn_btn.state(["!disabled"])
        self.preview_btn.state(["!disabled"])
        self.cancel_btn.state(["disabled"])
        self.status_line.set(text, color)
        self.detail.configure(text=detail)

    def cancel(self):
        if self.job is not None:
            self.job["cancel"].set()
            self.status_line.set(msg('Stopping...'), "#585254")

    def open_both(self):
        exe = find_subtitle_edit()
        if not exe:
            self.status_line.set(msg('Subtitle Edit is not in its default location.'), "#ed313e")
            log("Subtitle Edit not found")
            return
        video = self.video_var.get().strip()
        srt = self.srt_var.get().strip()
        if not srt or not os.path.exists(srt):
            srt = newest_srt()
        if not video or not os.path.exists(video):
            video = self.settings.get("last_video", "")
        if not video or not os.path.exists(video):
            video = filedialog.askopenfilename(
                title=t("Choose the video"),
                filetypes=[(t("Video files"), "*.mp4 *.mov *.mkv *.m4v *.avi *.webm"),
                           (t("All files"), "*.*")])
            if not video:
                return
        if not srt:
            srt = filedialog.askopenfilename(title=t("Choose the subtitle file"), initialdir=OUT_DIR,
                                             filetypes=[(t("Subtitle files"), "*.srt")])
            if not srt:
                return
        try:
            subprocess.Popen([exe, srt, "/video:" + video], creationflags=NO_WINDOW)
            self.status_line.set(msg('Opened the video and subtitles in Subtitle Edit'), "#73a89a")
            log("Opened the video and subtitles in Subtitle Edit: %s + %s" % (srt, video))
        except Exception:
            log("Could not open both:\n" + traceback.format_exc())
            try:
                subprocess.Popen([exe, srt], creationflags=NO_WINDOW)
                self.status_line.set(msg('Opened the subtitles in Subtitle Edit'), "#ed313e")
            except Exception:
                self.status_line.set(msg('Could not open Subtitle Edit.'), "#ed313e")

    def open_output_in_se(self):
        if not self.last_output or not os.path.exists(self.last_output):
            self.status_line.set(msg('No burned video yet.'), "#ed313e")
            return
        problem = open_path_in_subtitle_edit(self.last_output)
        self.status_line.set(problem or "Opened the burned video in Subtitle Edit",
                             "#ed313e" if problem else "#73a89a")


LOCK_SOCKET = None


LOCK_PORTS = (50573, 50574, 50575)


# توكن الجلسة: بيتولد مع صاحب الجلسة وبيموت معاه، وبيتكتب في ملف الجلسة عشان
# النسخة اللي بعدها تقدر تثبت إنها بتكلم صاحب الجلسة الحقيقي. توكن بيفضل بعد
# خروج النسخة كان بيبقى توكن ممكن يتنقل من ملف جلسة قديم.
_SESSION_TOKEN = [""]
PROBE_REQUEST_PREFIX = "subflow? "
# طلب رفع النافذة: بيتبعت على نفس بورت القفل. الفرق عن السؤال إن ده بيطلب فعل،
# عشان كده بيخص مسار الجلسة بالاسم ومابيتنفذش لمسار تاني.
RAISE_REQUEST_PREFIX = "subflow! "


def session_token():
    """توكن الجلسة الحالية: بيتولد أول مرة في العملية دي ويفضل معاها."""
    if not _SESSION_TOKEN[0]:
        _SESSION_TOKEN[0] = secrets.token_urlsafe(32)
    return _SESSION_TOKEN[0]


def _mac(text, token=None):
    """HMAC للتوكن على النص. ده اللي بيمشي على السلك بدل التوكن نفسه."""
    key = (token if token is not None else session_token()).encode("utf-8")
    return hmac.new(key, str(text).encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _mac_matches(expected, got):
    """مقارنة بزمن ثابت.

    الفرق الزمني على بورت محلي حاجة صغيرة، بس مقارنة بـ== بتسيب باب يتقاس،
    وhmac.compare_digest مقصودة هنا - متستبدلهاش بـ== «للتبسيط».
    """
    return hmac.compare_digest(str(expected or ""), str(got or ""))


def _request_nonce(line):
    """nonce الطلب: أول كلمة بعد البادئة، أو "" لو الطلب مش بالشكل ده."""
    text = line.decode("utf-8", "replace").strip()
    for prefix in (OPEN_REQUEST_PREFIX, PROBE_REQUEST_PREFIX):
        if text.startswith(prefix):
            rest = text[len(prefix):].strip()
            return rest.split(" ", 1)[0] if rest else ""
    return ""


def _bind_lock(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
        sock.listen(4)
    except Exception:
        try:
            sock.close()
        except Exception:
            diag.swallowed()
        raise
    return sock


def _answer_probes(sock):
    """أي نسخة تانية بتحاول تفتح، بنرد عليها بالـPID بتاعنا عشان تعرف تفتح نافذتنا.

    الرد بيتثبت بالتوكن: اللي بيسأل بيبعت nonce، وإحنا بنرد HMAC عليه. التوكن
    نفسه ما بيمشيش على السلك، وسؤال عادي ما بيسرّبش حاجة تسمح بطلب تاني -
    وطلب «open» من غير MAC مطابق بيترفض قبل ما يوصل أي مسار للطابور.
    """
    pid = os.getpid()
    token = session_token()

    def serve(connection, may_wait=True):
        try:
            connection.settimeout(0.5)
            line = _read_open_request(connection)
            nonce = _request_nonce(line)
            paths, refused = _open_paths_from_request(line, token)
            if _is_raise_request(line):
                reply = _answer_raise(line, pid, may_wait=may_wait)
            elif paths:
                OPEN_PATHS.put(paths)
                reply = "subflow %d took %d %s\n" % (
                    pid, len(paths),
                    _mac("took %s %d" % (nonce, len(paths)), token))
            elif paths == []:
                # طلب مننا بس مش مفهوم أو مش مثبت: بنقولها، عشان اللي بعت يعرف
                reply = "subflow %d ignored %s\n" % (pid, refused)
            elif nonce:
                reply = "subflow %d %s %s\n" % (
                    pid, _mac("probe %s" % nonce, token), _lease_id())
            else:
                # سؤال قديم من غير nonce: الـpid بس، ومفيش إثبات - فمش «حي»
                reply = "subflow %d\n" % pid
            connection.sendall(reply.encode())
        except Exception:
            diag.swallowed()
        finally:
            try:
                connection.close()
            except Exception:
                diag.swallowed()

    def loop():
        while True:
            try:
                connection, _ = sock.accept()
            except Exception:
                return
            # كل اتصال في خيطه: خيط واحد بيخدم اتصال واحد، فطلب رفع مستني
            # الواجهة ما بيمنعش سؤال تاني على نفس البورت - والقفل بيقعد شغال
            # وقت ما واحد بيطلب رفع.
            if _RAISE_SLOTS.acquire(blocking=False):
                def run(conn=connection):
                    try:
                        serve(conn, may_wait=True)
                    finally:
                        _RAISE_SLOTS.release()
                threading.Thread(target=run, daemon=True).start()
            else:
                # عند السقف: بنخدم هنا من غير أي انتظار. السؤال العادي بيتجاوب،
                # وطلب الرفع بيرد «queued» على طول - مش «raised» وهو مش مرفوع.
                serve(connection, may_wait=False)

    threading.Thread(target=loop, daemon=True).start()


def _lease_id(path=None):
    """بصمة المسار اللي الجلسة بتاعتنا: بورت القفل على الجهاز، والملف لكل مجلد بيانات.

    الرد على البورت لازم يقول الجلسة بتاعة أي مسار. من غير كده نسخة بمجلد بيانات
    تاني - حساب ويندوز تاني، أو مجلد تاني لشخص واحد - على نفس البورت بتتحسب إنها
    هي هي، وبتترفض بملف جلسة يخصها هي.
    """
    path = path or (_SESSION_PATH[0] or LOCK_FILE)
    try:
        key = os.path.normcase(os.path.abspath(path))
    except Exception:
        key = str(path)
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:16]


def _probe_lock(port, timeout=0.6, accept_unverified=False):
    """بيرجع dict: فيه alive، pid، verified، ورد خام. لو مفيش رد يبقى القفل ميت.

    الرد بيتقبل كدليل حياة بس لو الـHMAC بتاعه يطابق توكن الجلسة اللي في
    الملف. عملية تانية ماسكة البورت وبتقول «subflow <pid>» مش دليل إن فيه نسخة
    شغالة، وقبل كده كانت النسخة الجديدة ترفض تفتح عشانها.

    accept_unverified للسؤال اللي بعد الحجز: الملف ساعتها باسمنا أو مش موجود،
    والتوكن اللي بيتحقق بيه كان في الملف اللي اتشال، فمفيش توكن. الرد وقتها
    بيتقبل لو شكله شكل بروتوكولنا وفيه pid، وبيتسجل verified=False - وبشرط إن
    بصمة المسار اللي في الرد تكون بصمة مسارنا: البورت على الجهاز، والجلسة لكل
    مجلد بيانات، والرد من مجلد تاني مش رد على جلسة إحنا بناخدها منها.
    """
    result = {"alive": False, "pid": None, "verified": False, "reply": b""}
    token = _session_file_token()
    nonce = secrets.token_hex(8)
    try:
        probe = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    except Exception:
        return result
    try:
        probe.settimeout(timeout)
        probe.sendall(("%s%s\n" % (PROBE_REQUEST_PREFIX, nonce)).encode("ascii"))
        result["reply"] = probe.recv(128)
    except Exception:
        return result
    finally:
        try:
            probe.close()
        except Exception:
            diag.swallowed()
    text = result["reply"].decode("ascii", "ignore").strip()
    parts = text.split()
    if len(parts) < 3 or parts[0] != "subflow":
        return result
    try:
        result["pid"] = int(parts[1])
    except Exception:
        result["pid"] = None
    if token and _mac_matches(_mac("probe %s" % nonce, token), parts[2]):
        result["alive"] = True
        result["verified"] = True
    elif (accept_unverified and result["pid"] and len(parts[2]) >= 16
          and len(parts) > 3 and parts[3] == _lease_id()):
        # الشكل صح والتوكن مش متاح: بنقبل الرد كدليل حياة من غير تحقق، لأن
        # اللي بيقدر يرد علينا بالشكل ده على بورت القفل عنده مسار تاني يضر بيه
        # أكتر، والثمن هنا نافذة تانية مش منع الفتح.
        result["alive"] = True
    else:
        result["pid"] = None
    return result


# ---------------------------------------------------------------- كليك يمين
# قايمة كليك يمين في المستكشف بتشغّل نسخة تانية من البرنامج ومعاها مسارات الملفات.
# النسخة دي مش بتفتح نافذة: بتسلّم المسارات للنسخة اللي ماسكة الجلسة عن طريق نفس
# بورت الـloopback اللي القفل بيرد عليه، وبعدين بتقفل. الطابور هنا هو الحد الفاصل:
# خيط البورت بيكتب فيه، وخيط الواجهة هو الوحيد اللي بيقرا منه.
OPEN_PATHS = queue.Queue()
OPEN_REQUEST_PREFIX = "subflow open "
OPEN_REQUEST_BYTES = 64 * 1024


RAISE_REQUESTS = queue.Queue()
# قد إيه خيط البورت بيستنى الواجهة ترفع فعلًا قبل ما يرد «queued» بدل «raised».
# تكتيك الواجهة 300 مللي (Qt) و400 (Tk)، فالثانيتين دي بتدي ست محاولات تقريبًا.
# الاسم مختلف عن RAISE_WAIT_SECONDS تحت (ست ثواني، استنى نافذة تظهر): الاتنين
# انتظارين مختلفين لغرضين مختلفين، والاسم الواحد كان بيخلي واحد يلغي التاني.
RAISE_REPLY_SECONDS = 2.0
# الطالب لازم يستنى قد المستجيب أو أطول: طالب بيستنى 0.6 ثانية ومستجيب بيستنى
# ثانيتين بياخد «فشل» على نافذة اترفعت بعد 1.0 ثانية.
RAISE_ASK_TIMEOUT = RAISE_REPLY_SECONDS + 0.5
# سقف خيوط الرد. فوقه الاتصال بيتخدم في الخيط اللي بيقبل - من غير أي انتظار -
# فالسؤال العادي بيتجاوب برضه، وطلب الرفع بيرد «queued» على طول.
# محاولات إعادة أخذ الجلسة بعد رد من صاحب جلسة مشي: البورت بيتقفل بعد
# العملية بشوية، فالانتظار القصير بيكفي في الحالة العادية.
CLAIM_RETRIES = 3
CLAIM_RETRY_SECONDS = 1.0
RAISE_HANDLERS = 16
_RAISE_SLOTS = threading.BoundedSemaphore(RAISE_HANDLERS)


def take_raise_requests():
    """طلبات رفع النافذة اللي وصلت: قايمة أحداث، الواجهة بتعملها set بعد الرفع.

    الرد على الطلب بيقول «raised» بس لما الحدث يتعمل، فاللي بيرفع هو اللي
    بيقول إنه رفع - مش الخيط اللي حط الطلب في الطابور.
    """
    pending = []
    while True:
        try:
            pending.append(RAISE_REQUESTS.get_nowait())
        except queue.Empty:
            return pending


def _is_raise_request(line):
    try:
        return line.decode("utf-8", "replace").strip().startswith(RAISE_REQUEST_PREFIX)
    except Exception:
        return False


def _request_lease(line):
    """بصمة المسار اللي الطالب بيقول إنها بتاعته، أو "" لو الطلب مش طلب رفع."""
    text = line.decode("utf-8", "replace").strip()
    if not text.startswith(RAISE_REQUEST_PREFIX):
        return ""
    parts = text[len(RAISE_REQUEST_PREFIX):].split()
    return parts[0] if parts else ""


def _answer_raise(line, pid, may_wait=True):
    """رد على طلب رفع: بنرفع بس لو الطلب بيخص جلسة المسار بتاعنا.

    البورت على الجهاز، وبصمة المسار حاجة أي عملية محلية تقدر تخمّنها. الرفض
    قبل كده كان مقبول لأن أسوأ حالة فيه «فيه نسخة شغالة» وهي مش شغالة؛ الرفع
    مش كده: بيجيب نافذة حد قدام حد تاني. فالطلب لازم يقول مسار الجلسة، والرد
    بيقول «elsewhere» بدل ما يسكت.
    """
    lease = _request_lease(line)
    if not lease or lease != _lease_id():
        return "subflow %d elsewhere %s\n" % (pid, lease or "-")
    raised = threading.Event()
    RAISE_REQUESTS.put(raised)
    if not may_wait or not raised.wait(RAISE_REPLY_SECONDS):
        # الواجهة ما رفعتش في الوقت ده (خيط واجهة متجمّد، أو الطلب اتقرا بعد
        # ما الوقت خلص): بنقول «queued» بصراحة بدل «raised»، والطالب بيعتبرها
        # مش ناجحة - زي «elsewhere» بالظبط.
        return "subflow %d queued %s\n" % (pid, lease)
    return "subflow %d raised %s\n" % (pid, lease)


def _ask_to_raise(lease=None, timeout=None, port=None):
    """بنطلب من النسخة اللي ماسكة الجلسة ترفع نافذتها بنفسها. True لو قالت إنها رفعت.

    تعداد النوافذ بيفلتر على IsWindowVisible، والنافذة اللي قاعدة في التراي مخفية -
    يعني بالظبط اللي الفلتر بيرميها. اللي ماسك الجلسة عنده نافذته وعارف يرفعها،
    وبيقول إنه رفع بس لو الطلب جه على مسار جلسته.
    """
    lease = lease or _lease_id()
    timeout = RAISE_ASK_TIMEOUT if timeout is None else float(timeout)
    if timeout <= 0:
        return False
    request = ("%s%s\n" % (RAISE_REQUEST_PREFIX, lease)).encode("ascii", "replace")
    # البورت اللي رد على السؤال هو اللي بيتسأل. مستمع أخرس بيقبل الاتصال وما
    # بيردش أبدًا: مش هيدينا pid ولا بصمة جلسة، فمفيش حاجة نسألها فيه - وكان
    # كل بورت زي ده بياخد مهلة الطلب كاملة قبل ما نجرب اللي بعده.
    #
    # والمهلة دي للطلب كله، مش لكل بورت: الساعة واحدة، والبورت اللي بعديه
    # بياخد اللي فضل. طلب بمهلة نص ثانية ما يصرفش نص ثانية على كل بورت.
    deadline = time.time() + timeout
    ports = [port] if port else [candidate for candidate in LOCK_PORTS if candidate]
    for candidate in ports:
        left = deadline - time.time()
        if left <= 0:
            break
        try:
            probe = socket.create_connection(("127.0.0.1", candidate), timeout=left)
        except Exception:
            continue
        reply = ""
        try:
            probe.settimeout(max(0.05, deadline - time.time()))
            probe.sendall(request)
            reply = probe.recv(128).decode("ascii", "ignore").strip()
        except Exception:
            reply = ""
        finally:
            try:
                probe.close()
            except Exception:
                diag.swallowed()
        parts = reply.split()
        if len(parts) >= 4 and parts[0] == "subflow" and parts[2] == "raised" \
                and parts[3] == lease:
            # الرد بيوصف لحظة فاتت: صاحب الجلسة بيرد بعد ما نافذته تترفع، وممكن
            # يكون قفل بعدها. الجملة اللي الشخص بيقراها بتتكلم عن الحاضر، فما
            # ينفعش تتحكى لو العملية اللي ردت مش موجودة - «النافذة التانية
            # قدامك» وهي مش موجودة بتبعت الشخص يدوّر على حاجة مش هناك.
            try:
                answered = int(parts[1])
            except Exception:
                answered = 0
            if answered and not _pid_alive(answered):
                continue
            return True
    return False


def claim_after_refusal(pid=0, wait=None, port=None, attempts=CLAIM_RETRIES,
                        delay=CLAIM_RETRY_SECONDS):
    """(claimed, raised, closing): قرار الحارس بعد ما `acquire_single_instance()` قالت لأ.

    صاحب الجلسة اللي رد «raised» وبعدين قفل ساب الجلسة فاضية. الرسالة اللي
    بتقول «فيه نسخة شغالة» بتبقى غلط في الحالة دي، والرسالة اللي بتقول
    «النافذة التانية قدامك» بتبقى غلط كمان - فالحاجة الصح إن البرنامج يفتح.

    البورت بيتقفل بعد العملية بشوية، فبنحاول كام مرة بهدوء قبل ما نقول أي حاجة:
    المحاولة العادية بتنجح في أقل من ثانية، واللي بيستنى شوية بيلاقي البورت
    فاضي. لو كل المحاولات فشلت، `closing` بيقول للطالب إن الحاجة الوحيدة
    الصادقة هي إن النافذة السابقة لسه بتقفل - لا إن فيه نسخة شغالة (مفيش) ولا
    إن النافذة قدام الشخص (مش موجودة).
    """
    raised = raise_running_copy(pid=pid, wait=wait, port=port)
    if raised:
        return False, True, False
    for attempt in range(max(1, int(attempts))):
        try:
            if acquire_single_instance():
                return True, False, False
        except Exception:
            log("Taking the session after the holder went failed:\n" + traceback.format_exc())
            return False, False, False
        if attempt + 1 < max(1, int(attempts)):
            time.sleep(max(0.0, float(delay)))
    return False, False, True


def ask_again_while_closing(say, claim, rounds=2):
    """(claimed, closing): الجملة والمحاولة بعدها، بعدد مرات محدود.

    صندوق واحد بزرار واحد: كل ضغطة بتعيد نفس المحاولة. العدد محدود عشان
    الصندوق ما يفضلش يقول نفس الجملة للأبد - أول ضغطة بتعيد المحاولة، والتانية
    بتسيب البرنامج يخرج بالجملة الأخيرة، وده اللي البرنامج بيعمله أصلًا لما
    يرفض يفتح.
    """
    closing = True
    for _ in range(max(1, int(rounds))):
        say()
        claimed, closing = claim()
        if claimed or not closing:
            return claimed, closing
    return False, True


def take_open_paths():
    """كل الملفات اللي اتسلّمت من آخر مرة، بالترتيب. بتتنادى من خيط الواجهة."""
    paths = []
    while True:
        try:
            batch = OPEN_PATHS.get_nowait()
        except queue.Empty:
            return paths
        paths.extend(batch)


def _read_open_request(connection):
    """سطر الطلب كامل، بحد أقصى. b"" لو الطرف التاني ما بعتش حاجة."""
    chunks = []
    total = 0
    while total < OPEN_REQUEST_BYTES:
        try:
            chunk = connection.recv(min(4096, OPEN_REQUEST_BYTES - total))
        except Exception:
            break
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if chunk.endswith(b"\n"):
            break
    return b"".join(chunks)


def _open_paths_from_request(line, token):
    """(المسارات، سبب الرفض). (None، "") لما الطلب يبقى مجرد سؤال قفل عادي.

    الطلب: «subflow open <nonce> <mac> <json>» والـmac HMAC على
    «open <nonce> <json>». أي طلب من غير mac مطابق بيترفض قبل قراءة المسارات،
    فأي عملية محلية ما بقتش تقدر تدفع مسارات للطابور.
    """
    text = line.decode("utf-8", "replace").strip()
    if not text.startswith(OPEN_REQUEST_PREFIX):
        return None, ""
    parts = text[len(OPEN_REQUEST_PREFIX):].split(" ", 2)
    if len(parts) < 3:
        return [], "unauthenticated"
    nonce, mac, payload = parts
    if not _mac_matches(_mac("open %s %s" % (nonce, payload), token), mac):
        return [], "unauthenticated"
    try:
        data = json.loads(payload)
    except ValueError:
        return [], "unreadable"
    if not isinstance(data, list):
        return [], "unreadable"
    paths = [str(item) for item in data if isinstance(item, str) and item]
    if not paths:
        return [], "empty"
    return paths[:explorer_menu.MAX_PATHS], ""


# النوم اللي الكود ده بيستخدمه: مرجع في الموديول، عشان الاختبار يستبدله بدل ما
# يستبدل time.sleep للعملية كلها (نبض الجلسة بينام عليه في خيط تاني).
sleep = time.sleep

# قد إيه بنستنى نسخة لسه بتفتح: ملف الجلسة بيتكتب قبل خدمة القفل، فالتسليم في أول
# ثانية كان بيرجع False والملف يضيع والنسخة الجديدة تفتح رسالة «فيه نسخة مفتوحة».
HANDOFF_WAIT_SECONDS = 8.0
HANDOFF_STEP_SECONDS = 0.2
# رفع النافذة: أول ما العملية تبدأ مفيش نافذة ظاهرة، فمحاولة واحدة بترجع False وهي حيّة.
RAISE_WAIT_SECONDS = 6.0
RAISE_STEP_SECONDS = 0.15


def file_label(path):
    """اسم الملف من مسار ويندوز أو لينكس، من غير المسار نفسه."""
    text = str(path or "").strip().strip('"').rstrip("\\/")
    for separator in ("\\", "/"):
        text = text.rsplit(separator, 1)[-1]
    return text


def engine_from_settings(settings):
    """المحرك المختار، والافتراضي لما المفتاح مش موجود.

    الافتراضي هو محرك البرنامج (`translate.DEFAULT_ENGINE`, اللي هو "auto")،
    مش "google": "google" مش في `translate.ENGINES` في البايلد ده أصلًا -
    ENGINES هي ["auto"] + OFFLINE_ENGINES، والتحميل بيحوّل أي قيمة برّاها
    للافتراضي. فالرقم القديم كان بيسمّي محرك البرنامج مش بيوفّره، والقرار ده
    كان مكتوب تلات مرات: مسار الترجمة، وبانل اختيار المحرك، و`engine()`.
    """
    return str((settings or {}).get("translate_engine") or translate.DEFAULT_ENGINE)


def engine_note_keys(engine):
    """مفاتيح الملاحظات اللي تتعرض تحت اختيار المحرك.

    auto وhy-mt3 وargos بيشتغلوا على الجهاز، فمفيش ملاحظة إنترنت ليهم. قبل كده
    أي محرك مش argos كان بياخد «MyMemory محتاج إنترنت وله حد يومي»، فـauto
    وhy-mt3 - وهما على الجهاز - كانوا بيقولوا للمستخدم إنهم محتاجين نت.
    """
    name = str(engine or "").strip().lower()
    if name == "google":
        return ["Google needs an internet connection. Argos works offline."]
    if name == "mymemory":
        return ["MyMemory needs an internet connection and has a daily limit."]
    if name == "deepl":
        return ["DeepL needs an internet connection."]
    if name == "google_cloud":
        return ["Google Cloud needs an internet connection."]
    return []


def describe_argv(argv):
    """سطر للسجل: الخيارات زي ما هي، والمسارات باسم الملف بس.

    السجل بيتقرا من المستخدم ومن الدعم: اسم الملف بيقول إن الملف وصل ولا لأ،
    والمسار الكامل بيكشف مجلدات المستخدم من غير ما يضيف إجابة للسؤال.
    """
    parts = []
    for token in list(argv or []):
        text = str(token or "").strip()
        if not text:
            continue
        if text.startswith("-"):
            parts.append(text)
            continue
        parts.append(file_label(text) or text)
    return ", ".join(parts) if parts else "(no arguments)"


def _starting_copy_pid():
    """pid النسخة اللي ملف الجلسة بيقول إنها شغالة (0 لو مفيش)."""
    try:
        pid = _session_file_pid()
        return pid if _pid_alive(pid) else 0
    except Exception:
        return 0


def _try_open_ports(line, nonce, timeout):
    """محاولة تسليم واحدة على كل بورتات القفل. (نجحت؟، pid اللي خدها).

    الرد لازم يثبت نفسه: «took» من غير MAC مطابق للـnonce اللي بعتناه مش
    قبول. قبل كده كان أي رد فيه كلمة took كفاية، فأي عملية محلية ترد كانت
    بتخلي النسخة دي تقفل وتسيب الملف في الطابور بتاعها.
    """
    token = _session_file_token()
    if not token:
        return False, 0
    for port in LOCK_PORTS:
        try:
            probe = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        except Exception:
            continue
        reply = ""
        try:
            probe.settimeout(timeout)
            probe.sendall(line)
            reply = probe.recv(128).decode("ascii", "ignore").strip()
        except Exception:
            reply = ""
        finally:
            try:
                probe.close()
            except Exception:
                diag.swallowed()
        parts = reply.split()
        if len(parts) >= 5 and parts[0] == "subflow" and parts[2] == "took":
            if not token or not _mac_matches(
                    _mac("took %s %s" % (nonce, parts[3]), token), parts[4]):
                continue
            try:
                return True, int(parts[1])
            except (IndexError, ValueError):
                return True, 0
    return False, 0


def open_in_running_copy(paths, timeout=1.5, wait=None):
    """ملفات من كليك يمين: بنديها للنسخة اللي ماسكة الجلسة. True لو خدتها.

    النسخة اللي المستخدم شايفها «مفتوحة» ممكن تكون لسه بتفتح: ملف الجلسة بيتكتب
    قبل خدمة القفل. بنستنى ما دام فيه عملية حيّة ماسكة الجلسة، وبنسيب التشغيل
    العادي يبدأ على طول لما مفيش نسخة أصلًا.
    """
    paths = [str(path) for path in paths if str(path)][:explorer_menu.MAX_PATHS]
    if not paths:
        return False
    log("Explorer: received %d file(s): %s"
        % (len(paths), ", ".join(file_label(path) for path in paths)))
    # التوكن مش بيمشي على السلك: الطلب بيحمل nonce والـHMAC بتاعه. من غير
    # توكن في ملف الجلسة مفيش حاجة نثبت بيها، فمفيش محاولة أصلًا (والسجل
    # بيقول «مفيش نسخة خدت الملف» زي ما كان).
    token = _session_file_token()
    # ensure_ascii (الافتراضي) مقصود: الطلب بيفضل ASCII فمفيش ترميز يتلخبط في الطريق
    nonce = secrets.token_hex(8)
    payload = json.dumps(paths)
    line = (OPEN_REQUEST_PREFIX + "%s %s %s" % (
        nonce, _mac("open %s %s" % (nonce, payload), token or "no-session"),
        payload)).encode("utf-8") + b"\n"
    if wait is None:
        wait = HANDOFF_WAIT_SECONDS if _starting_copy_pid() else 0.0
    deadline = time.time() + max(0.0, float(wait))
    while True:
        handed, pid = _try_open_ports(line, nonce, timeout)
        if handed:
            # العملية دي لسه جايّة من ضغطة المستخدم على الملف، فمعاها حق المقدمة
            # دلوقتي. النسخة اللي خدت الملف محتاجاه عشان تقدر تجيب نافذتها
            # قدامه: من غير النداء ده SetForegroundWindow عندها بيرجع False
            # بصمت، والنافذة تفضل ورا باقي النوافذ والملف في الطابور.
            _allow_foreground(pid)
            log("Explorer: handed %d file(s) to the copy that owns the session (pid %s)"
                % (len(paths), pid or "?"))
            return True
        if time.time() >= deadline:
            log("Explorer: no running copy took the %d file(s) - this copy starts a window"
                % len(paths))
            return False
        sleep(HANDOFF_STEP_SECONDS)


def _pid_alive(pid):
    if not pid:
        return False
    try:
        if os.name == "nt":
            import ctypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(handle)
            return bool(ok) and code.value == 259
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def _find_window_for_pid(pid):
    """مقبض النافذة الرئيسية الظاهرة للعملية دي (ويندوز بس).

    أول نافذة بيلاقيها EnumWindows مش بالضرورة الرئيسية: نوافذ مساعدة أو صغيرة
    بتطلع الأول، ورفعها بيبان كأنه فشل. فبنستبعد النوافذ التابعة وأدوات الشريط،
    وبنفضّل اللي ليها عنوان.
    """
    if not WINDOWS or not pid:
        return 0
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        candidates = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _param):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value != int(pid) or not user32.IsWindowVisible(hwnd):
                return True
            if user32.GetWindow(hwnd, 4):              # GW_OWNER: نافذة تابعة
                return True
            if user32.GetWindowLongW(hwnd, -20) & 0x00000080:   # WS_EX_TOOLWINDOW
                return True
            titled = 1 if user32.GetWindowTextLengthW(hwnd) > 0 else 0
            candidates.append((titled, hwnd))
            return True

        user32.EnumWindows(callback, 0)
        if not candidates:
            return 0
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]
    except Exception:
        return 0


def _allow_foreground(pid):
    """النسخة دي لسه جاية من ضغطة المستخدم فمعاها حق المقدمة: بنديه للمالك.

    من غير النداء ده SetForegroundWindow في العملية التانية بيفشل بصمت على
    ويندوز، وده اللي كان بيخلي رفع النافذة ينجح مرة ويفشل مرة.
    """
    if not WINDOWS or not pid:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.AllowSetForegroundWindow(int(pid)))
    except Exception:
        return False


def _raise_window(hwnd):
    """بيجيب النافذة قدام المستخدم، وبيرجّع True بس لو بقت في المقدمة.

    قبل كده كان المعيار «النافذة ظاهرة»، وده بيبقى صح وهي في الشريط تحت، فاللوج
    بيقول True والمستخدم مش شايف حاجة.
    """
    if not WINDOWS or not hwnd:
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        kernel = ctypes.windll.kernel32
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)      # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)      # SW_SHOW
        user32.BringWindowToTop(hwnd)
        if not user32.SetForegroundWindow(hwnd):
            # العملية دي مش صاحبة المقدمة: بنشبك دخول الخيطين ونجرب تاني
            foreground = user32.GetForegroundWindow()
            current = kernel.GetCurrentThreadId()
            other = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
            attached = bool(other) and bool(user32.AttachThreadInput(current, other, True))
            try:
                user32.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    user32.AttachThreadInput(current, other, False)
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def session_taken_message(raised):
    """اللي المستخدم بيقراه لما نسخة تانية ماسكة الجلسة.

    الرسالة بتقول اللي حصل فعلًا: «النافذة التانية قدامك» بس لو الرفع نجح.
    """
    if raised:
        return t("The other {product} window is open now.")
    return t("Another {product} is already running.")


def raise_running_copy(pid=0, wait=None, port=None):
    """نافذة النسخة اللي ماسكة الجلسة قدام المستخدم. True لو بقت في المقدمة فعلًا.

    النافذة مش موجودة أول ما العملية تبدأ (الواجهة لسه بتتبني)، فمحاولة واحدة
    بترجع False والنسخة حيّة. بنستنى لحد ما تظهر، وبعدين بنرفعها.

    الطريق الأول هو إننا نطلب من صاحب الجلسة يرفع نافذته بنفسه على بورت القفل:
    نافذة قاعدة في التراي مخفية، وتعداد النوافذ بيفلتر على IsWindowVisible -
    يعني بيرمي بالظبط النافذة اللي الشخص مش لاقيها. التعداد بيفضل كخطة تانية
    لنسخة قديمة ما بتردش على الطلب ده.

    والميزانية واحدة للطريقين: `wait` هي كل اللي الشخص مستعد يستناه، والطلب
    بياخد منها على الأكتر RAISE_ASK_TIMEOUT، والتعداد بياخد اللي فضل - ولو ما
    فضلش حاجة ما بيستناش. من غير كده كان الطلب بيدفع مهلة كاملة على كل بورت
    (2.5 ثانية لكل واحد) وبعدها التعداد يستنى 6 ثواني كمان.

    أسوأ حالة لشخص واقف قدام الرفض: صاحب جلسة بيرد «queued» بعد ثانيتين، وبعدها
    مفيش نافذة تتلاقى. بالميزانية الافتراضية (ست ثواني) ده ست ثواني: 2.5 للطلب
    و3.5 للتعداد. والرفض بيتنادى بميزانية صغيرة في الاختبار اللي بيقيس الحد.
    """
    budget = max(0.0, RAISE_WAIT_SECONDS if wait is None else float(wait))
    started = time.time()
    ask = min(RAISE_ASK_TIMEOUT, budget)
    if ask > 0 and _ask_to_raise(timeout=ask, port=port or _ANSWERED_PORT[0] or None):
        return True
    if not WINDOWS:
        return False
    try:
        pid = int(pid or 0) or _DENIED_PID[0] or _live_subflow_pid()
    except Exception:
        return False
    if not pid:
        return False
    _allow_foreground(pid)
    deadline = started + budget
    while True:
        hwnd = _find_window_for_pid(pid)
        if hwnd and _raise_window(hwnd):
            return True
        if time.time() >= deadline:
            return False
        sleep(RAISE_STEP_SECONDS)



# مين صاحب الإعدادات: النسخة اللي خدت الجلسة بس هي اللي بتكتب
_OWNS_SETTINGS = [True]
_LAST_LOAD = [""]
# سبب فشل آخر قراءة، عشان رسالة الرفض تقول السبب مش «مفيش»
_LAST_LOAD_ERROR = [""]
# مين يبلّغ المستخدم إن الحفظ اترفض: تطبيق Tk بيحط هنا دالة بتفتح رسالة.
# الحارس نفسه ما بيعرفش واجهة، ورفض صامت معناه إن المستخدم فاكر إن اختياره اتحفظ.
SAVE_REFUSED_HOOK = [None]


# نبض الجلسة: صاحب الجلسة بيلمس الملف كل SESSION_HEARTBEAT ثانية، والقفل بيتعبر
# ميت لو الملف ما اتلمسش لمدة SESSION_STALE_SECONDS. العمر هو الدليل، مش إن الملف فاضي.
SESSION_HEARTBEAT = 30.0
SESSION_STALE_SECONDS = 150.0
_SESSION_LOST = [False]
_STANDING_DOWN = [False]
# لسه الجلسة بتاعتنا؟ بيتحط عند الحجز وبيتشال قبل إيقاف النبض عند الفك: النبضة
# اللي جسمها بيطول (قرص بطيء، مجلد على OneDrive) كانت بترجّع الملف بعد خروج
# نضيف، والقفل يرجع شبح.
_SESSION_HELD = [False]
# المسار اللي الجلسة اتاخدت عليه فعلًا. الجلسة بتملك مسار، مش global: لو
# LOCK_FILE اتغيّر بعد الحجز، النبض كان بيعمل ملف على المسار الجديد بمعلومات
# العملية الحية من غير ما يحجز عليه أصلًا.
_SESSION_PATH = [""]
# الملف اللي اتشال اترجع مرة واحدة خلاص، أو حاولنا وما قدرناش. الرجوع كل نبضة
# للأبد معناه إن مسح الملف من Explorer - نصيحة «البرنامج بايت» القياسية - ما
# بيعملش حاجة، والمستخدم بيشوف إن حاجة حصلت وهي ما حصلتش. مرة واحدة بتعدّي
# الحادثة، والمسح التاني بيتم على طول وبيتقال مرة واحدة في اللوج.
SESSION_DELETE_WAIT = 2.0
_SESSION_RESTORE_DONE = [False]
# اتقال مرة واحدة إن ملف الجلسة ما قدرناش نشيله. زي جيرانه: الجملة
# بتتقال للشخص، والعداد في diag لوحده مكان محدش بيبص فيه.
_SESSION_DELETE_FAILED_SAID = [False]
# والمسح اللي مش بيرجع بيتقال مرة واحدة، مش كل نبضة.
_SESSION_RESTORE_SAID = [False]
# وفشل الكتابة ليه علمه: المحاولة بتتكرر (مافيش حاجة اترجعت)، والسطر بيتقال
# مرة واحدة عشان النبضة ما تبقاش تطبع نفس السطر للأبد.
_SESSION_RESTORE_FAILED_SAID = [False]
# pid النسخة اللي رفضتنا، عشان الرفع بعد الرفض يمشي عليه بدل ما يدوّر على ملف
# إحنا شايلينه في نفس الرفض.
_DENIED_PID = [0]
# البورت اللي رد على آخر سؤال: هو الوحيد اللي يتسأل عن الرفع. مستمع أخرس بيقبل
# الاتصال وما بيردش، فمفيش داعي نصرف عليه مهلة كاملة عشان نعرف ده.
_ANSWERED_PORT = [0]


LOCK_FILE = os.path.join(APP_DATA, "session.lock")


def _session_file_text(path=None):
    """اللي مكتوب في ملف الجلسة: "pid marker" (أو pid لوحده في ملف قديم)."""
    try:
        with open(path or LOCK_FILE, "r", encoding="utf-8") as handle:
            return str(handle.read()).strip()
    except Exception:
        return ""


def _session_file_pid(path=None):
    """الـpid المكتوب في ملف الجلسة (0 لو الملف مش موجود أو مش مفهوم)."""
    text = _session_file_text(path)
    if not text:
        return 0
    try:
        return int(text.split()[0])
    except Exception:
        return 0


def _session_file_marker():
    """بصمة وقت بدء العملية اللي في الملف (فاضية لو الملف قديم أو مش مفهوم)."""
    parts = _session_file_text().split()
    return parts[1] if len(parts) > 1 else ""


def _session_file_token():
    """توكن صاحب الجلسة من الملف (فاضي لو الملف قديم أو مش مفهوم)."""
    parts = _session_file_text().split()
    return parts[2] if len(parts) > 2 else ""


def _session_file_age():
    """قد إيه من الزمن والملف ما اتلمسش (بالثواني).

    وقت في المستقبل (تغيير ساعة أو توقيت صيفي) بيتعامل كـ «طازج» (صفر)، لأن الرفض هو
    الرد الآمن: نسخة زيادة أسوأ من رسالة غلط.
    """
    try:
        return max(0.0, time.time() - os.path.getmtime(LOCK_FILE))
    except Exception:
        return 0.0


def session_lost():
    """النسخة دي كانت صاحبة الجلسة وبقت مش صاحبتها (نسخة تانية خدتها)."""
    return bool(_SESSION_LOST[0])


def _session_owner(path=None):
    """pid صاحب الجلسة، أو None لو الملف مش موجود أو مش مقروء أصلاً."""
    try:
        with open(path or LOCK_FILE, "r", encoding="utf-8") as handle:
            text = str(handle.read()).strip()
    except Exception:
        return None
    if not text:
        return None
    try:
        return int(text.split()[0])
    except Exception:
        return None


# نبض واحد للعملية: كل نداء حجز كان بيفتح خيط جديد وما بيقفلوش، فالعملية اللي
# بتحجز كذا مرة بتخلص بخيوط نايمة كتير شغالة وهي بتتقفل - وده اللي بيوقّع
# العملية على ويندوز بفساد في الـheap (0xc0000374) من غير أي استثناء.
_HEARTBEAT_LOCK = threading.Lock()
_HEARTBEAT_THREAD = [None, None, None]  # [الخيط، علامة الوقوف، المدة اللي اتبنى عليها]


def _heartbeat_thread():
    """الخيط الشغال للنبد، أو None."""
    thread = _HEARTBEAT_THREAD[0]
    return thread if thread is not None and thread.is_alive() else None


def _start_heartbeat():
    """يبدأ النبض مرة واحدة للعملية، ويرجّع الخيط الشغال.

    النداء التاني ما بيفتحش خيط تاني: بيرجّع اللي شغال. الاختبارات بتفتح وتقفل
    الجلسة كذا مرة في نفس العملية، وكل مرة كانت بتسيب خيط وراها.
    """
    thread, _stop, interval = _HEARTBEAT_THREAD
    if thread is not None and thread.is_alive() and interval != SESSION_HEARTBEAT:
        # المدة اتغيرت (اختبار بيسرّع النبض مثلاً): نعيد بناء النبض على المدة الجديدة،
        # وإلا الخيط القديم يفضل نايم على المدة القديمة ويبان كأنه مش شغال.
        _stop_heartbeat()
    with _HEARTBEAT_LOCK:
        running = _heartbeat_thread()
        if running is not None:
            return running
        stop = threading.Event()
        thread = threading.Thread(target=_heartbeat, args=(stop,),
                                  name="subflow-session-heartbeat", daemon=True)
        _HEARTBEAT_THREAD[0], _HEARTBEAT_THREAD[1], _HEARTBEAT_THREAD[2] = (
            thread, stop, SESSION_HEARTBEAT)
        thread.start()
        return thread


def _stop_heartbeat(timeout=5.0):
    """يقف النبض ويستناه يخلص. بترجّع True لو مفيش خيط شغال بعدها."""
    with _HEARTBEAT_LOCK:
        thread, stop = _HEARTBEAT_THREAD[0], _HEARTBEAT_THREAD[1]
    if stop is not None:
        stop.set()
    if thread is not None and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout)
    alive = thread is not None and thread.is_alive()
    if not alive:
        with _HEARTBEAT_LOCK:
            if _HEARTBEAT_THREAD[0] is thread:
                _HEARTBEAT_THREAD[0], _HEARTBEAT_THREAD[1], _HEARTBEAT_THREAD[2] = (
                    None, None, None)
    return not alive


def _heartbeat(stop):
    """بيلمس ملف الجلسة طول ما هو بتاعنا.

    القاعدة: بنقف بس على دليل إيجابي — الملف مقروء وباسم pid تاني. لو الملف مش مقروء
    (قفل أنتي فيرس لحظي مثلاً) بنفتكر إنه لسه بتاعنا ونكمل؛ ولو مقدرناش نلمسه بنكمل
    كمان وبنكتب في اللوج بس، من غير أي رسالة للمستخدم.
    """
    while True:
        # بنسجّل المدة اللي الخيط مستني عليها فعلاً قبل ما يستنى. من غير كده
        # الحقل بيفضل شايل المدة اللي الخيط اتولد بيها، والخيط يبقى نايم على
        # 30 ثانية بينما الطالب شايف 0.05 - فما يعرفش إنه محتاج يعيد بناء النبض،
        # والقفل ما بيلاحظش إن حد تاني خد الجلسة في الوقت اللي المفروض يلاحظ فيه.
        _HEARTBEAT_THREAD[2] = SESSION_HEARTBEAT
        if stop.wait(SESSION_HEARTBEAT):
            return
        # كل قارئ وكاتب للقفل بيمشي على المسار اللي الجلسة اتاخدت عليه، مش على
        # LOCK_FILE اللي ممكن يكون اتغيّر: النبض كان بيقرأ ويلمس الـglobal، فلو
        # فيه pid غريب على المسار الجديد الصاحب كان بيقف على ملف ما خدوش أصلًا.
        path = _SESSION_PATH[0] or LOCK_FILE
        owner = _session_owner(path)
        if owner is None:
            # الملف مش موجود ≠ الملف مش مقروء: اللي اتشال بيرجع، وده الفرق بين
            # «قفل اتشال بالغلط» و«نسخة تانية خدت الجلسة». من غير الرجوع ده،
            # مسح الملف بيسيب نسخة شغالة بلا قفل ونسخة تانية بتدخل مكانها.
            if _SESSION_HELD[0] and not os.path.exists(path):
                if _SESSION_RESTORE_DONE[0]:
                    if not _SESSION_RESTORE_SAID[0]:
                        _SESSION_RESTORE_SAID[0] = True
                        log("Session: the session file was removed again and left removed")
                elif _rewrite_session_file():
                    _SESSION_RESTORE_DONE[0] = True
                    log("Session: the session file was removed - put it back")
                else:
                    # الكتابة فشلت، فمفيش حاجة اترجعت. العلم معناه «اترجّع مرة
                    # خلاص»، ومكانه بعد نجاح الكتابة مش بعد محاولة فاشلة: أول
                    # فشل (قرص بطيء، صلاحية، ملف مقفول) كان بيقفل الفرصة الوحيدة
                    # في الجلسة، والملف ما كانش يرجع تاني أبدًا.
                    if not _SESSION_RESTORE_FAILED_SAID[0]:
                        _SESSION_RESTORE_FAILED_SAID[0] = True
                        log("Session: the session file was removed and could not be put back")
            continue                    # مش مقروء: مش دليل، فبنكمل زي ما إحنا
        if owner != os.getpid():
            if not _SESSION_LOST[0]:
                log("Session: the session file names pid %d - standing down" % owner)
            _SESSION_LOST[0] = True
            return
        try:
            os.utime(path, None)           # لمسة رخيصة: نفس المحتوى، وقت جديد
        except Exception:
            log("Session: could not touch the session file - continuing")


def _process_start_marker(pid):
    """بصمة وقت بدء العملية: بتفرّق العملية الأصلية عن عملية تانية خدت نفس الـpid."""
    try:
        pid = int(pid or 0)
    except Exception:
        return ""
    if not pid:
        return ""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return ""
            created, exited = wintypes.FILETIME(), wintypes.FILETIME()
            kernel, user = wintypes.FILETIME(), wintypes.FILETIME()
            ok = ctypes.windll.kernel32.GetProcessTimes(
                handle, ctypes.byref(created), ctypes.byref(exited),
                ctypes.byref(kernel), ctypes.byref(user))
            ctypes.windll.kernel32.CloseHandle(handle)
            if not ok:
                return ""
            return "%d" % ((created.dwHighDateTime << 32) | created.dwLowDateTime)
        with open("/proc/%d/stat" % pid, "r", encoding="utf-8", errors="replace") as handle:
            fields = handle.read().rsplit(")", 1)[-1].split()
        return fields[19]          # الحقل 22 في /proc/pid/stat
    except Exception:
        return ""


def _take_session_file():
    """بيحجز ملف الجلسة ويكتب فيه الـpid والبصمة والتوكن. لو موجود، FileExistsError.

    التوكن هنا هو اللي بيخلي النسخة اللي بعدها تثبت إنها بتكلم صاحب الجلسة:
    الملف 0600 في مجلد بيانات المستخدم، وبيتشال مع خروج صاحب الجلسة، فالتوكن
    بيموت مع الجلسة وما بيتنقلش من ملف جلسة قديم.
    """
    os.makedirs(APP_DATA, exist_ok=True)
    handle = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write("%d %s %s" % (os.getpid(),
                                _process_start_marker(os.getpid()),
                                session_token()))
    return True


def _rewrite_session_file():
    """بيرجّع ملف الجلسة باسمنا (نفس المحتوى اللي الحجز بيكتبه). True لو اتكتب.

    ما بيكتبش لو الجلسة اتفكّت في النص، ولا لو الملف موجود وباسم حد (اسمنا أو
    اسم حد تاني: مفيش حاجة نرجّعها، أو مش بتاعتنا). وبيرجّع المسار اللي الجلسة
    اتاخدت عليه بس، مش LOCK_FILE اللي ممكن يكون اتغيّر. والكتابة نفسها exclusive:
    بين القراءة والكتابة نسخة تانية ممكن تعمل ملفها، وO_TRUNC كانت بتمسحه -
    اللي كتب آخر كان بيكسب، مش اللي ماسك الجلسة. بـO_EXCL الإنشاء ما بيوقعش
    على ملف حد تاني، ولو المسار اتاخد في النص بيرجع False.
    """
    if not _SESSION_HELD[0]:
        return False
    path = _SESSION_PATH[0]
    if not path:
        return False
    if _session_file_pid(path):
        return False
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except Exception:
        return False
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write("%d %s %s" % (os.getpid(),
                                    _process_start_marker(os.getpid()),
                                    session_token()))
    except Exception:
        return False
    return True


def _drop_session_file(path=None, wait=SESSION_DELETE_WAIT):
    """بيشيل ملف الجلسة، وبيستنى المقبض اللي ماسكه، وبيقفل الصمت لو فشل.

    على ويندوز مسح ملف فيه مقبض مفتوح بيرجع `WinError 32`، والنبضة بتكتب ملف
    الجلسة كل نبضة - فالسباق بين المسح والكتابة كان بيتبلع في `except` عريض
    والملف بيفضل مكانه بلا كلمة. القفل اللي بيفضل موجود بعد خروج نظيف بيسيب
    البرنامج مقفول على الشخص، وهو عكس اللي المسح موجود عشانه.

    فالمحاولة بتتكرر لحد ما المقبض يتفك، واللي بيفضل مفتوح بيتقال مرة واحدة
    بنفس الجملة اللي فشل الرجوع بيتقال بيها - مش في `diag.swallowed` لوحده.

    و`wait` صفر على مسار البداية: البرنامج مايقفش ثمانية ثواني عشان ملف قفل
    مقبضه مش بإيده. هناك محاولة واحدة، والجملة لو فشلت، والنبضة اللي بعدها
    بتحاول تاني - الانتظار هناك بيتحسّ كإن البرنامج باظ، واللي بنحمي منه ملف.
    """
    target = path or LOCK_FILE
    deadline = time.time() + wait
    while True:
        try:
            os.remove(target)
            return True
        except FileNotFoundError:
            return True
        except PermissionError:
            if time.time() >= deadline:
                break
            time.sleep(0.02)
        except Exception:
            diag.swallowed()
            return False
    if not _SESSION_DELETE_FAILED_SAID[0]:
        _SESSION_DELETE_FAILED_SAID[0] = True
        log("Session: the session file could not be removed and stays where it is")
    return False


def _close_lock_socket():
    """بيقفل بورت القفل، فالخيط اللي بيرد عليه بيخرج.

    من غير القفل ده، النسخة اللي فكت الجلسة بتفضل ترد «فيه نسخة هنا» على
    البورت بعد ما سلّمت الجلسة، فأي نسخة جديدة بتسمع الرد وترجّع الجلسة لصاحب
    مش موجود. في البرنامج ده شباك بين release_lock في مقبض الإغلاق وموت
    العملية، وإعادة الفتح السريعة بتوقع فيه.
    """
    global LOCK_SOCKET
    sock = LOCK_SOCKET
    LOCK_SOCKET = None
    if sock is None:
        return
    # shutdown قبل close: close لوحدها بتسيب البورت بيرد، لأن الخيط الواقف في
    # accept شايل مرجع للسوكت. القياس على لينكس: بعد close الاتصال بيفضل ينجح
    # والرد بيوصل، وبعد shutdown الاتصال بيترفض.
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except Exception:
        diag.swallowed()
    try:
        sock.close()
    except Exception:
        diag.swallowed()


def _release_session():
    """عند الخروج النضيف: بنشيل ملف الجلسة بتاعنا. قفل من غير صاحب = قفل ميت."""
    # العلم بيتشال قبل إيقاف النبض: نبضة جسمها بيطول ممكن تكون لسه جوه الكتابة
    # وقت الفك، وما ينفعش ترجّع الملف بعد ما الجلسة اتفكّت.
    _SESSION_HELD[0] = False
    _stop_heartbeat()
    if _session_file_pid(_SESSION_PATH[0] or LOCK_FILE) == os.getpid():
        _drop_session_file(_SESSION_PATH[0] or LOCK_FILE)
        log("Lock: released the session")
    _SESSION_PATH[0] = ""
    _SESSION_RESTORE_DONE[0] = False
    _SESSION_RESTORE_SAID[0] = False
    _SESSION_RESTORE_FAILED_SAID[0] = False
    _SESSION_DELETE_FAILED_SAID[0] = False
    _close_lock_socket()


def shutdown():
    """الخروج النضيف: بنفك الجلسة. لازم تتنادى قبل os._exit (اللي مش بينفّذ atexit)."""
    try:
        _release_session()
    except Exception:
        log("Could not release the session:\n" + traceback.format_exc())


def release_lock():
    """فك القفل بنداء صريح من مسار الخروج. True لو الملف كان بتاعنا واتشال.

    atexit بيكفي للخروج العادي، وما بينفّذش أصلًا على os._exit. مسار القفل
    بينادي الدالة دي بنفسه قبل ما يخرج، فالملف ما بيفضلش ورا العملية ويبقى
    قفل شبح يمنع الفتح بعد كده.
    """
    try:
        # اللي بنرد بيه لازم يكون نفس الملف اللي اتفك: الاتنين على المسار اللي
        # الجلسة اتاخدت عليه، مش على LOCK_FILE اللي ممكن يكون اتغيّر.
        ours = _session_file_pid(_SESSION_PATH[0] or LOCK_FILE) == os.getpid()
        _release_session()
        return ours
    except Exception:
        log("Could not release the lock:\n" + traceback.format_exc())
        return False


def stop_child(job):
    """بيقطع الأمر الجاري (ffmpeg) حالًا بدل ما يستنى الإلغاء يوصله.

    الإلغاء بيتشاف بين خطوات الشغل، وفي عملية شغالة بيوصل في أقل من نص ثانية.
    بس المحرك ممكن يكون في خطوة طويلة في البايثون نفسه مش بتسأل عن الإلغاء؛
    قطع العملية اللي في إيده بيخلي الخيط يطلع من الانتظار ويسيب القفل.
    """
    proc = None
    try:
        proc = (job or {}).get("proc")
    except Exception:
        proc = None
    if proc is None:
        return False
    try:
        proc.terminate()
    except Exception:
        try:
            proc.kill()
        except Exception:
            return False
    log("Exit: stopped the running command")
    return True


def _live_subflow_pid():
    """pid لنسخة SubFlow بترد على بورتات القفل (0 لو مفيش حد بيرد).

    البورتات بتتسأل بس لما الملف يقول إن فيه جلسة معقولة: ملف باسم عملية ميتة،
    أو ملف ما اتلمسش من مدة طويلة، مش جلسة. قبل كده كان السؤال بيتبعت لأي حد
    ماسك البورت، فملف قديم + عملية تانية على البورت كانوا كفاية عشان النسخة
    الجديدة ترفض تفتح.
    """
    pid = _session_file_pid()
    if not pid or not _pid_alive(pid):
        return 0
    if _session_file_age() >= SESSION_STALE_SECONDS:
        return 0
    for port in LOCK_PORTS:
        info = _probe_lock(port)
        if info.get("alive") and info.get("pid"):
            _ANSWERED_PORT[0] = int(port)
            return int(info["pid"])
    return 0


def _answering_pid():
    """pid لنسخة بترد على بورتات القفل من غير ما نقرا الملف. 0 لو محدش رد.

    _live_subflow_pid() بتبدأ من الملف، فمش بتنفع للسؤال اللي بعد الحجز: الملف
    ساعتها باسمنا. اللي عايزين نعرفه هو إذا كان فيه نسخة حية شغالة من غير ملف -
    صاحب جلسة اتشال ملفه ولسه بيرد على البورت.
    """
    for port in LOCK_PORTS:
        if not port:
            continue
        info = _probe_lock(port, accept_unverified=True)
        pid = info.get("pid")
        if info.get("alive") and pid and int(pid) != os.getpid() and _pid_alive(int(pid)):
            _ANSWERED_PORT[0] = int(port)
            return int(pid)
    return 0


def _answering_copy_any_lease():
    """pid لنسخة SubFlow بترد على أي بورت قفل، أي جلسة كانت. 0 لو محدش رد.

    `_answering_pid` بترفض الرد اللي مش من نفس مسار الجلسة، لأنها بتسأل «فيه
    صاحب جلستي؟». هنا السؤال مختلف: «فيه برنامج شغال على الجهاز أصلًا؟» - نسخة
    تانية بمجلد بيانات تاني على نفس الجهاز بورتاتها هي هي، وردها دليل إن الجهاز
    فيه SubFlow حي، فنسخة ما قدرتش تحجز بورت تقدر تاخد جلستها وهي مطمنة.
    الشكل هو اللي بيتقبل، مش التوكن: اللي بيرد بالشكل ده على بورت القفل عنده
    مسار تاني يضر بيه أكتر من نافذة تانية.
    """
    for port in LOCK_PORTS:
        if not port:
            continue
        info = _probe_lock(port, accept_unverified=True)
        text = info.get("reply", b"").decode("ascii", "ignore").strip()
        parts = text.split()
        if len(parts) < 3 or parts[0] != "subflow":
            continue
        try:
            pid = int(parts[1])
        except Exception:
            continue
        if pid != os.getpid() and _pid_alive(pid):
            return pid
    return 0


def acquire_single_instance():
    """قفل النسخة الواحدة: نسخة حية ماسكة الجلسة → النسخة الجديدة ما تفتحش. قفل ميت → بيتاخد.

    الملف هو الحكم، والبورتات هي القناة اللي النسخة الحية بترد عليها. القفل بيتعبر حي لو:
      - فيه نسخة بترد على بورت بالـpid بتاعها، أو
      - الـpid اللي في الملف عايش وبنفس بصمة وقت البدء (يعني هو نفسه، مش عملية تانية
        خدت نفس الرقم).
    ولو الـpid مات، أو الرقم بقى لعملية تانية، أو الملف فاضي/مش مفهوم، بنعتبره قفل ميت
    وناخده — عشان ما نقفلش البرنامج على المستخدم بعد كراش ولا بعد إعادة استخدام pid.
    """
    global LOCK_SOCKET, LOCK_PORTS
    for attempt in range(4):
        try:
            _take_session_file()
        except FileExistsError:
            pid = _session_file_pid()
            stored = _session_file_marker()
            live = _live_subflow_pid()
            if live and live != os.getpid():
                log(brand.ui("Lock: another {product} owns the session (pid %d) - not starting") % live)
                # رقم النسخة اللي ردّت هو اللي النداء اللي بعدنا محتاجه عشان يرفع
                # نافذتها. الرفع بيسأل البورت تاني وبيوصله، بس الرقم بيتسجّل هنا
                # كمان عشان اللي بيقرا الحالة بعد الرفض يلاقي نفس الرقم اللي رد.
                _DENIED_PID[0] = int(live)
                return False
            if not pid:
                # ملف من غير pid: لو لسه طازة ممكن يكون نسخة بتكتبه دلوقتي، فبنستنى؛
                # ولو بايت من زمان يبقى قفل ميت.
                if attempt == 0:
                    time.sleep(0.05)
                    continue
                if _session_file_age() < SESSION_STALE_SECONDS:
                    log("Lock: session file has no pid but was touched recently - not starting")
                    return False
                log("Lock: session file holds no pid and is old - treating it as stale")
                _drop_session_file(wait=0)
                continue
            if pid == os.getpid():
                log("Lock: session file is ours from an earlier try - taking it back")
                _drop_session_file(wait=0)
                continue
            if not _pid_alive(pid):
                log("Lock: session file names pid %d and it is gone - taking it" % pid)
                _drop_session_file(wait=0)
                continue
            now = _process_start_marker(pid)
            if stored and now and now != stored:
                # نفس الرقم، عملية تانية: ويندوز أعاد استخدام الـpid
                log("Lock: pid %d now belongs to another program - taking the session" % pid)
                _drop_session_file(wait=0)
                continue
            if not (stored and now and now == stored):
                # مش قادرين نأكد نسخة SubFlow حية (مفيش بصمة، أو البصمة الحالية مش مقروءة).
                # قبل ما نحكم بالتقادم بنسأل البورتات تاني بعد نص ثانية: لابتوب صحى من
                # النوم ممكن يكون صاحبه لسه ما اتجدولش، وسؤال واحد بيطلع فاضي وهو حي.
                time.sleep(0.5)
                again = _live_subflow_pid()
                if again and again != os.getpid():
                    log("Lock: port answered on the second probe (pid %d) - not starting" % again)
                    _DENIED_PID[0] = int(again)
                    return False
                age = _session_file_age()
                if age < SESSION_STALE_SECONDS:
                    log("Lock: session file was touched %.0fs ago - not starting" % age)
                    # ده الرفض العادي لنسخة لسه بتفتح: الملف مكتوب باسمها، العملية
                    # عايشة، والبورت لسه ما اتفتحش. مفيش رد على البورت، فـ
                    # _live_subflow_pid بيرجع صفر، والرفع ما بيلاقي حاجة يرفعها.
                    # الرقم اللي الملف سمّاه هو كل اللي عندنا، وبيتسجّل هنا.
                    _DENIED_PID[0] = int(pid)
                    return False
                log("Lock: session file untouched for %.0fs and nobody answers the ports "
                    "- taking it" % age)
                _drop_session_file(wait=0)
                continue
            if _session_file_age() >= SESSION_STALE_SECONDS:
                # العملية عايشة، بس ملفها ما اتلمسش من SESSION_STALE_SECONDS ومفيش
                # بورت بيرد: دي نسخة متجمّدة، مش نسخة شغالة. صاحب الجلسة بيلمس
                # الملف كل نبضة، فالعمر هو الدليل إن النبض وقف. القفل في الحالة دي
                # بيمنع المستخدم من الفتح للأبد، وده أسوأ من إن النسخة المتجمّدة
                # تصحى وتلاقي الملف باسم حد تاني وتنسحب (session_lost).
                log("Lock: pid %d is alive but its session file has not been touched for "
                    "%.0fs and nobody answers the ports - taking the wedged session"
                    % (pid, _session_file_age()))
                _drop_session_file(wait=0)
                continue
            log("Lock: session file names pid %d and it is still alive - not starting" % pid)
            _DENIED_PID[0] = int(pid)
            return False
        except Exception:
            log("Lock: could not create the session file:\n" + traceback.format_exc())
            return False
        # المسار بيتسجل هنا، قبل ما نفتح بورت الرد: الرد بيقول الجلسة بتاعة أي مسار،
        # ولازم يكون المسار اللي اتاخد فعلًا مش global ممكن يتغيّر بعد كده.
        _SESSION_PATH[0] = LOCK_FILE
        # بعد الحجز: نتأكد إن الملف لسه باسمنا. لو نسخة تانية سبقتنا ومسحته،
        # بننسحب بدل ما الاتنين يفتكروا إنهم أصحاب الجلسة
        if _session_file_pid() != os.getpid():
            log("Lock: our session file was taken by another copy - not starting")
            return False
        # المسار كان فاضي، بس ده مش دليل إن مفيش حد شغال: مسح ملف الجلسة بيسيب
        # صاحبه حي من غير ملف. بنسأل البورتات، ولو فيه نسخة بترد بنرجّع الجلسة
        # بدل ما نفتح نسخة تانية وتقفل نافذة المستخدم القديمة.
        live = _answering_pid()
        if live:
            log("Lock: the session file was missing but a copy answers on the lock "
                "port (pid %d) - giving the session back" % live)
            # الـpid ده هو اللي النداء اللي بعدنا محتاجه عشان يرفع النافذة التانية.
            # من غير تسجيله بيرجع يقراه من الملف اللي إحنا لسه شايلينه.
            _DENIED_PID[0] = int(live)
            _drop_session_file(LOCK_FILE)
            return False
        break
    else:
        log("Lock: could not take the session after 4 tries - not starting")
        return False

    # بورت بنرد عليه بالـpid، عشان النسخة اللي بعدنا تعرف إن فيه نسخة حية (مش شرط للقفل)
    listening = False
    for port in LOCK_PORTS:
        try:
            sock = _bind_lock(port)
        except OSError:
            continue
        LOCK_SOCKET = sock
        listening = True
        if port == 0:
            # صفر معناه «سيب النظام يختار»: البورت اللي اتاخد هو اللي بيتسأل بعد
            # كده. من غيره كل سؤال بعد كده بيروح لبورت صفر ومحدش بيرد.
            LOCK_PORTS = (sock.getsockname()[1],)
        _answer_probes(sock)
        break

    if not listening:
        # الحجز مش دليل على مستمع. لو مفيش بورت اتحجز، السؤال هو: فيه نسخة
        # SubFlow بترد على أي بورت؟ لو فيه - ولو بجلسة تانية على نفس الجهاز -
        # يبقى الجهاز فيه برنامج شغال، والنسخة دي بتاخد جلستها زي ما كانت.
        # ولو محدش بيرد (التلاتة في TIME_WAIT، أو ماسكاهم برنامج صامت)، مفيش
        # حد هيرد على سؤال النسخة اللي بعدنا: هي هتشوف ملف باسم عملية حية
        # ومحدش بيرد، فتعتبره قفل ميت وتاخده - والاتنين يكتبوا في نفس مجلد
        # الخروج. في الحالة دي بنقولها ونسيب الجلسة بدل ما ندّعيها.
        answering = _answering_copy_any_lease()
        if not answering:
            log("Lock: none of the lock ports %s could be bound and no copy answers on "
                "them - not claiming the session" % (LOCK_PORTS,))
            try:
                _drop_session_file(LOCK_FILE)
            except Exception:
                diag.swallowed()
            _SESSION_HELD[0] = False
            _SESSION_PATH[0] = ""
            return False
        log("Lock: no lock port could be bound but a copy answers (pid %d) - taking "
            "our session without a listener of our own" % answering)
    try:
        import atexit
        atexit.register(_release_session)
    except Exception:
        diag.swallowed()
    _SESSION_LOST[0] = False
    _SESSION_HELD[0] = True
    _SESSION_PATH[0] = LOCK_FILE
    _start_heartbeat()
    log("Lock: we own the session (pid %d)" % os.getpid())
    return True


def duration_seconds(text):
    parts = str(text or "").split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    except Exception:
        diag.swallowed()
    return 0


def friendly_engine_error(engine, error):
    """رسالة مفهومة بدل نص الخطأ الإنجليزي."""
    if isinstance(error, qc.UnfillableSpan):
        # الرفض ده مش من المحرك: بييجي من مستند الشخص نفسه وقت الدمج. قبل
        # كده كان بيوصل «cue 1 at 60.00 s» على إنه فشل ترجمة، فالشخص بيدوّر
        # على إعداد مش هو المشكلة.
        return unfillable_span_message(error)
    text = str(error)
    if "cancel" in text.lower():
        return t("Cancelled.")
    low = text.lower()
    # مفتاح ناقص ومفتاح مرفوض حاجتين مختلفتين: الأولى المستخدم يحطّه، والتانية
    # الخدمة رفضته. الرسالة الغلط بتخلّي المستخدم يدوّر على مفتاح جديد وهو لسه
    # ما حطش واحد أصلاً.
    if "api key" in low and "missing" in low:
        return t("That engine needs an API key and none is saved. Add it in Settings; nothing was sent anywhere.")
    if "api key" in low and "rejected" in low:
        return t("The translation service rejected the API key")
    if "quota" in low:
        return t("The translation service quota is finished")
    if engine == "google":
        return t("Google refused the requests. Try again later or use Argos.")
    if engine == "mymemory":
        return t("MyMemory quota finished. Try later or use Argos.")
    return text[:200]


class TranslateTab:
    """تبويب الترجمة: Argos محليًا، ومفيش زوج مباشر بين العربي والكوري/الياباني
    فالطريق بيمشي على الإنجليزي."""

    def __init__(self, parent, log_fn, settings):
        self.log = log_fn
        self.settings = settings
        self.busy = False
        self.cancel_flag = threading.Event()
        self.last_output = ""
        self.frame = tk.Frame(parent, bg="#ffffff", padx=16, pady=6)

        tk.Label(self.frame, text=t("Translate"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 16, "bold"), anchor="e").pack(fill="x")
        tk.Label(self.frame,
                 text=t("Translate the subtitle file on this PC. Nothing is uploaded."),
                 bg="#ffffff", fg="#585254", font=("Segoe UI", 10),
                 anchor="e", justify="right", wraplength=880).pack(fill="x", pady=(2, 10))

        row = tk.Frame(self.frame, bg="#ffffff")
        row.pack(fill="x", pady=(4, 0))
        tk.Label(row, text=t("Subtitle file"), bg="#ffffff", anchor="e",
                 width=12).pack(side="right")
        self.srt_var = tk.StringVar(value="")
        make_field(row, self.srt_var).pack(
            side="right", fill="x", expand=True, padx=(8, 8))
        ttk.Button(row, text=t("Choose"), command=self.pick_srt).pack(side="right")

        langs = tk.Frame(self.frame, bg="#ffffff")
        langs.pack(fill="x", pady=(8, 0))
        tk.Label(langs, text=t("From"), bg="#ffffff", anchor="e").pack(side="right", padx=(0, 6))
        self.from_code = "ar"
        self.to_code = "en"
        self.from_box = ttk.Combobox(langs, state="readonly", width=12,
                                     values=[t(label) for label, _ in TRANSLATE_LANGS])
        fill_choices(self.from_box, TRANSLATE_LANGS, self.from_code)
        self.from_box.pack(side="right", padx=(0, 18))
        i18n.on_language_change(
            lambda: fill_choices(self.from_box, TRANSLATE_LANGS, self.from_code))
        tk.Label(langs, text=t("To"), bg="#ffffff", anchor="e").pack(side="right", padx=(0, 6))
        self.to_box = ttk.Combobox(langs, state="readonly", width=12,
                                   values=[t(label) for label, _ in TRANSLATE_LANGS])
        fill_choices(self.to_box, TRANSLATE_LANGS, self.to_code)
        self.to_box.pack(side="right")
        i18n.on_language_change(
            lambda: fill_choices(self.to_box, TRANSLATE_LANGS, self.to_code))
        self.from_box.bind("<<ComboboxSelected>>", self.on_from)
        self.to_box.bind("<<ComboboxSelected>>", self.on_to)

        engine_row = tk.Frame(self.frame, bg="#ffffff")
        engine_row.pack(fill="x", pady=(8, 0))
        tk.Label(engine_row, text=t("Translation engine"), bg="#ffffff",
                 anchor="e").pack(side="right", padx=(0, 6))
        self._engine = engine_from_settings(settings)
        self.engine_box = ttk.Combobox(
            engine_row, state="readonly", width=20,
            values=[t(translate.ENGINE_LABEL[name]) for name in translate.ENGINES])
        fill_choices(self.engine_box, ENGINE_PAIRS, self._engine)
        self.engine_box.pack(side="right")
        self.engine_box.bind("<<ComboboxSelected>>", self.on_engine)
        i18n.on_language_change(
            lambda: fill_choices(self.engine_box, ENGINE_PAIRS, self._engine))

        buttons = tk.Frame(self.frame, bg="#ffffff")
        buttons.pack(fill="x", pady=(12, 0))
        self.download_btn = ttk.Button(buttons, text=t("Download the model"),
                                       command=self.download_models)
        self.download_btn.pack(side="right")
        self.translate_btn = ttk.Button(buttons, text=t("Translate the subtitles"),
                                        command=self.start, style="Accent.TButton")
        self.translate_btn.pack(side="right", padx=(0, 8))
        self.cancel_btn = ttk.Button(buttons, text=t("Cancel"), command=self.cancel,
                                     state="disabled", style="Cancel.TButton")
        self.cancel_btn.pack(side="right", padx=(0, 8))
        ttk.Button(buttons, text=t("Open the output folder"),
                   command=lambda: open_folder_path(OUT_DIR)).pack(side="left")

        self.info = tk.Label(self.frame, text="", bg="#ffffff", fg="#585254",
                             font=("Segoe UI", 10), anchor="e", justify="right",
                             wraplength=880)
        spacer = tk.Frame(self.frame, bg="#ffffff")
        spacer.pack(fill="both", expand=True)
        self.info.pack(fill="x", pady=(12, 4))
        self.status = tk.Label(self.frame, text="", bg="#ffffff", fg="#585254",
                               font=("Segoe UI", 11), anchor="e", justify="right",
                               wraplength=880)
        self.status.pack(fill="x", pady=(4, 4))
        self.status_line = StatusLine(self.status)
        self.bar = ttk.Progressbar(self.frame, mode="determinate", maximum=100)
        # لازم يتعبّى وقت البناء عشان عدد أبناء الصفحة يفضل زي ما كروت التاب متوقعة،
        # وبعد ما الكروت تتبني بيتخبّى (show_bar(False)).
        self.bar.pack(fill="x")
        i18n.on_language_change(self.refresh_info)
        self.refresh_info()

    def engine(self):
        return getattr(self, "_engine", translate.DEFAULT_ENGINE)

    def on_from(self, event=None):
        self.from_code = self.code_of(self.from_box.get(), self.from_code)
        self._user_picked_from = True
        self.refresh_info()

    def on_to(self, event=None):
        self.to_code = self.code_of(self.to_box.get(), self.to_code)
        self.refresh_info()

    def code_of(self, display, default):
        for label, code in TRANSLATE_LANGS:
            if t(label) == display:
                return code
        return default

    def on_engine(self, event=None):
        for name in translate.ENGINES:
            if t(translate.ENGINE_LABEL[name]) == self.engine_box.get():
                self._engine = name
        self.settings["translate_engine"] = self._engine
        save_settings(self.settings)
        log("Translation engine" + ": " + self.engine())
        self.refresh_info()

    def codes(self):
        return self.from_code, self.to_code

    def refresh_info(self, event=None):
        src, dst = self.codes()
        engine = self.engine()
        if engine != "argos":
            self.download_btn.state(["disabled"])
            notes = [t(key) for key in engine_note_keys(engine)]
            notes.append(t("Automatic translation of Egyptian dialect is rough. Read it before you use it."))
            self.info.configure(text="\n".join(notes),
                                fg=theme_color(self.info.winfo_toplevel(),
                                               COLOR_MUTED))
            return
        pairs = translate.route(src, dst)
        if not pairs:
            self.download_btn.state(["disabled"])
            self.info.configure(text=t("This direction is not supported."), fg="#ed313e")
            return
        ready = [pair for pair in pairs if translate.is_installed(MODELS_DIR, pair)]
        missing = [pair for pair in pairs if pair not in ready]
        # الزرار يتفعّل بس لو فيه حاجة ناقصة فعلاً
        # الزرار بيفضل شغال دايمًا: لو الموديل موجود بيقول كده، مش بيسكت
        self.download_btn.state(["!disabled"])
        parts = []
        if translate.pivot_needed(src, dst):
            parts.append(t("There is no direct model for this pair, so it goes through English."))
        if missing:
            parts.append(t("Needs a one-time download: %s (about %d MB).")
                         % (sep().join(missing), translate.total_size_mb(missing)))
        else:
            parts.append(t("The model is ready on this PC."))
        parts.append(t("Automatic translation of Egyptian dialect is rough. Read it before you use it."))
        self.info.configure(text="\n".join(parts),
                            fg=theme_color(self.info.winfo_toplevel(),
                                           COLOR_MUTED))

    def pick_srt(self):
        path = filedialog.askopenfilename(title=t("Choose a subtitle file"), initialdir=OUT_DIR,
                                          filetypes=[(t("Subtitle files"), "*.srt *.ass"),
                                                     (t("All files"), "*.*")])
        if path:
            self.srt_var.set(path)

    def download_models(self):
        if self.busy:
            self.status_line.set(msg('Something is already running. Wait for it to finish.'), "#b4791a")
            return
        src, dst = self.codes()
        try:
            pairs = translate.missing(MODELS_DIR, src, dst)
        except Exception:
            self.log("Could not work out which model is missing:\n" + traceback.format_exc())
            self.status_line.set(msg('Could not work out which model is missing.'), "#ed313e")
            return
        if not pairs:
            self.log("Download pressed but the model is already installed: %s-%s" % (src, dst))
            self.status_line.set(msg('The model is ready on this PC.'), "#73a89a")
            return
        self.busy = True
        self.cancel_flag.clear()
        self.show_bar(True)
        self.bar["value"] = 0
        self.download_btn.state(["disabled"])
        self.translate_btn.state(["disabled"])
        self.cancel_btn.state(["!disabled"])
        self.status_line.set(msg('Downloading: %s', sep().join(pairs)))
        self.log("Model download started: " + ", ".join(pairs))
        try:
            self.bar.configure(mode="indeterminate")
            self.bar.start(12)
        except Exception:
            diag.swallowed()
        threading.Thread(target=self.download_worker, args=(pairs,), daemon=True).start()

    def download_worker(self, pairs):
        first = {"done": False}

        def progress(read, total, pair=""):
            percent = int(read * 100 / total) if total else 0

            def update(p=percent, n=pair):
                if not first["done"]:
                    first["done"] = True
                    try:
                        self.bar.stop()
                        self.bar.configure(mode="determinate")
                    except Exception:
                        diag.swallowed()
                self.set_progress(p, t("Downloading %s: %d%%") % (n, p))

            ui_call(self.frame, update)

        try:
            for pair in pairs:
                self.log("Downloading model package: " + pair)
                translate.install(MODELS_DIR, pair, progress=progress,
                                  cancel=self.cancel_flag)
        except Exception as error:
            message = str(error)[:200]
            self.log("Download failed:\n" + traceback.format_exc())
            reason = download_reason(error)
            ui_call(self.frame, lambda: self.done(
                t("Download failed: ") + reason + " (" + message + ")", "#ed313e"))
        else:
            ui_call(self.frame, lambda: self.done(t("The model is ready on this PC."), "#73a89a"))
        finally:
            ui_call(self.frame, self.refresh_info)

    def show_bar(self, visible=True):
        try:
            if visible and not self.bar.winfo_ismapped():
                self.bar.pack(fill="x")
            elif not visible and self.bar.winfo_ismapped():
                self.bar.pack_forget()
        except Exception:
            diag.swallowed()

    def set_progress(self, percent, text):
        self.bar["value"] = percent
        self.status_line.set(text, "#585254")

    def start(self):
        if self.busy:
            return
        path = self.srt_var.get().strip()
        if not path or not os.path.exists(path):
            self.status_line.set(msg('The subtitle file does not exist.'), "#ed313e")
            return
        src, dst = self.codes()
        if src == dst:
            self.status_line.set(msg('Pick two different languages.'), "#ed313e")
            return
        engine = self.engine()
        if engine == "argos":
            missing = translate.missing(MODELS_DIR, src, dst)
            if missing:
                self.status_line.set(msg('Download the model first: %s', sep().join(missing)),
                                      "#ed313e")
                return
        self.busy = True
        self.cancel_flag.clear()
        self.show_bar(True)
        self.translate_btn.state(["disabled"])
        self.download_btn.state(["disabled"])
        self.cancel_btn.state(["!disabled"])
        self.bar["value"] = 0
        self.status_line.set(msg('Translating...'), "#251f21")
        threading.Thread(target=self.worker, args=(path, src, dst, engine), daemon=True).start()

    def worker(self, path, src, dst, engine="google"):
        try:
            rows = subtitles.read_subs(path)
            if not rows:
                raise RuntimeError(t("No subtitle lines in this file."))
            def progress(step, steps, done, total):
                percent = int(100 * (step + done / float(max(1, total))) / steps)
                ui_call(self.frame, lambda p=percent: self.set_progress(p, t("Translating... %d%%") % p))
            self.log("Translation engine" + ": " + engine)
            result = translate.translate_rows(MODELS_DIR, src, dst, rows,
                                              engine=engine, progress=progress,
                                              cancel=self.cancel_flag, log=self.log)
            family = subtitles.family_for(dst)
            result = subtitles.reflow(subtitles.fix_timings(result), family)
            name = os.path.splitext(os.path.basename(path))[0]
            target = unique_path(os.path.join(OUT_DIR, "%s_%s.srt" % (name, dst)))
            subtitles.write_srt(target, result)
        except Exception as error:
            self.log("Translation failed:\n" + traceback.format_exc())
            message = friendly_engine_error(engine, error)
            ui_call(self.frame, lambda: self.done(t("Translation failed: ") + message, "#ed313e"))
        else:
            self.last_output = target
            count = len(result)
            ui_call(self.frame, lambda: self.done(
                t("Done. %d lines saved in the output folder") % count, "#73a89a", target))

    def done(self, text, color, path=""):
        self.busy = False
        self.bar["value"] = 0
        self.show_bar(False)
        self.translate_btn.state(["!disabled"])
        self.cancel_btn.state(["disabled"])
        self.refresh_info()
        if path:
            text = text + "\n" + os.path.basename(path)
        self.status_line.set(text, color)
        if path:
            self.log("Saved: " + path)

    def cancel(self):
        self.cancel_flag.set()
        self.status_line.set(msg('Stopping...'), "#585254")


class CheckTab:
    def __init__(self, parent, log_fn):
        self.log = log_fn
        self.busy = False
        self.missing = []
        self.optional = []
        self.frame = tk.Frame(parent, bg="#ffffff", padx=16, pady=6)

        tk.Label(self.frame, text=t("Check"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 16, "bold"), anchor="e").pack(fill="x")
        self.subtitle = tk.Label(self.frame, text="", bg="#ffffff", fg="#585254",
                                 font=("Segoe UI", 9), anchor="e")
        self.subtitle.pack(fill="x", pady=(2, 12))
        i18n.on_language_change(self.render_subtitle)
        self.render_subtitle()

        self.values = {}
        self._fix_proc = None
        for key, title in (("python", t("Python 3.11")),
                           ("ffmpeg", "ffmpeg"),
                           ("whisper", "faster-whisper"),
                           ("demucs", "demucs"),
                           ("dnd", t("tkinterdnd2 (drag and drop)")),
                           ("subs", "pysubs2"),
                           ("trans", t("Translation engine")),
                           ("sync", "ffsubsync"),
                           ("subtitle", "Subtitle Edit"),
                           ("models", t("Transcription models")),
                           ("trmodels", t("Translation models"))):
            # عمودين: اسم الأداة بعرض ثابت، وعمود الحالة بيمدّد لعرض الكارت كله
            row = tk.Frame(self.frame, bg="#ffffff")
            row.pack(fill="x", pady=3)
            row.grid_columnconfigure(0, weight=0, minsize=210)
            row.grid_columnconfigure(1, weight=1)
            tk.Label(row, text=title, bg="#ffffff", fg="#251f21", anchor="e",
                     font=("Segoe UI", 10, "bold"), width=26).grid(
                row=0, column=1, sticky="e", padx=(0, 10))
            value = tk.Label(row, text="...", bg="#ffffff", fg="#585254", anchor="w",
                             font=("Segoe UI", 10), justify="left")
            value.grid(row=0, column=0, sticky="ew")
            self.values[key] = value

        buttons = tk.Frame(self.frame, bg="#ffffff")
        buttons.pack(fill="x", pady=(16, 0))
        ttk.Button(buttons, text=t("Check again"), command=self.refresh).pack(side="right")
        self.packages_btn = None
        if not FROZEN:
            # جوّه الحزمة مفيش pip، فالقائمة فاضية: الزرار مش بيظهر أصلاً
            self.packages_btn = ttk.Button(buttons, text=t("Packages..."), command=self.open_packages)
            self.packages_btn.pack(side="left")
        self.fix_btn = ttk.Button(buttons, text=t("Fix what is missing"), command=self.fix,
                                  style="Accent.TButton")
        self.fix_btn.pack(side="right", padx=(0, 8))

        self.status = tk.Label(self.frame, text="", bg="#ffffff", fg="#585254",
                               anchor="e", justify="right", wraplength=900)
        self.status.pack(fill="x", pady=(12, 0))
        self.status_line = StatusLine(self.status)
        self.packages = None
        self.packages_window = None
        i18n.on_language_change(self.refresh)
        self.refresh()

    def open_packages(self):
        """نافذة الحزم (تحديث وتثبيت). نافذة لوحدها عشان تاب الفحص يفضل زي ما هو."""
        try:
            if self.packages_window is not None and self.packages_window.winfo_exists():
                self.packages_window.lift()
                self.packages_window.focus_force()
                return self.packages
        except Exception:
            diag.swallowed()
        window = tk.Toplevel(self.frame)
        window.title(t("Packages"))
        window.configure(bg="#ffffff")
        window.geometry("780x470")
        holder = tk.Frame(window, bg="#ffffff", padx=14, pady=10)
        holder.pack(fill="both", expand=True)
        status = tk.Label(window, text="", bg="#ffffff", fg="#585254", anchor="e",
                          justify="right", wraplength=740)
        status.pack(fill="x", padx=14, pady=(0, 10), side="bottom")
        self.packages = PackagesPanel(holder, self.log, StatusLine(status))
        self.packages_window = window
        try:
            dark = bool(getattr(self.frame.winfo_toplevel(), "_dark", False))
            repaint_new_widgets(window, dark)
            window.configure(bg=THEMES["dark" if dark else "light"]["bg"])
        except Exception:
            log("Could not theme the packages window:\n" + traceback.format_exc())
        return self.packages

    def render_subtitle(self):
        try:
            self.subtitle.configure(text=brand.ui("{product} v") + APP_VERSION
                                    + t(" - tools status on this PC"))
        except Exception:
            diag.swallowed()

    def model_state(self):
        base = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
        found = []
        for size in [code for _, code in QUALITIES]:
            if model_cached(size):
                found.append(size)
        if found:
            return t("Available: ") + sep().join(found)
        return t("Not downloaded yet (downloads on the first transcription)")

    def translation_models(self):
        found = [pair for pair in translate.PACKAGES
                 if translate.is_installed(MODELS_DIR, pair)]
        if found:
            return t("Available: ") + sep().join(found)
        return t("Not downloaded yet")

    def refresh(self):
        self.missing = []
        self.optional = []
        version = sys.version.split()[0]
        if not FROZEN and sys.version_info[:2] != (3, 11):
            version += t(" (3.11 required)")
        self.values["python"].configure(text=version)
        found_ffmpeg = tool_path("ffmpeg")
        self.values["ffmpeg"].configure(text=short_path(found_ffmpeg) or t("not in PATH"))
        if found_ffmpeg:
            ui.add_tooltip(self.values["ffmpeg"], found_ffmpeg)
        # ffmpeg نقص حقيقي: البرنامج ما بيعرفش يشتغل من غيره
        if not found_ffmpeg:
            self.missing.append("ffmpeg")
        for key, module, label in (("whisper", "faster_whisper", "faster-whisper"),):
            try:
                found = importlib.util.find_spec(module) is not None
            except Exception:
                found = False
            self.values[key].configure(text=t("installed") if found else t("missing"))
            if not found:
                self.missing.append(label)
        self.values["dnd"].configure(text=t("available") if HAS_DND else t("missing (drag and drop will be off, the button still works)"))
        if not HAS_DND:
            self.missing.append("tkinterdnd2")
        for key, module in (("subs", "pysubs2"), ("trans", "ctranslate2")):
            try:
                found = importlib.util.find_spec(module) is not None
            except Exception:
                found = False
            self.values[key].configure(text=t("installed") if found else t("missing"))
            if not found:
                self.missing.append(module)
        try:
            found = importlib.util.find_spec("ffsubsync") is not None
        except Exception:
            found = False
        self.values["sync"].configure(text=t("installed") if found else t("missing (optional)"))
        if not found:
            self.optional.append("ffsubsync")
        # فصل الموسيقى اختياري بقى: مش بنعدّه نقص ولا بنحمرّ الشاشة بسببه
        try:
            has_demucs = importlib.util.find_spec("demucs") is not None
        except Exception:
            has_demucs = False
        self.values["demucs"].configure(
            text=t("installed") if has_demucs
            else t("not installed - get it from the Transcribe tab (optional)"))
        if not has_demucs and "demucs" not in self.optional:
            self.optional.append("demucs")
        self.values["trmodels"].configure(text=self.translation_models())
        self.values["subtitle"].configure(text=find_subtitle_edit() or t("not found (optional)"))
        self.values["models"].configure(text=self.model_state())
        if self.missing:
            self.status_line.set(t("Missing: ") + sep().join(self.missing) + t(". Press \"Fix what is missing\"."),
                                  "#ed313e")
        elif self.optional:
            self.status_line.set(
                t("All the required tools are present. Optional tools you can add: ")
                + sep().join(self.optional), "#b4791a")
        else:
            self.status_line.set(msg('All the required tools are present.'), "#73a89a")
        try:
            # الزرار بيفضل شغال طول ما مفيش شغل جاري، وبعدين fix() نفسها بتقول
            # للمستخدم الحالة (كله موجود / الحزمة فيها أدواتها). قبل كده كان
            # بيتقفل لما مفيش أدوات ناقصة، وزرار Tk المقفول بياكل الضغطة من غير
            # أي رد، فكان بيبان عطلان.
            self.fix_btn.state(["disabled"] if self.busy else ["!disabled"])
            if getattr(self, "packages_btn", None) is not None:
                self.packages_btn.state(["disabled"] if self.busy else ["!disabled"])
        except Exception:
            diag.swallowed()

    def fix(self):
        if self.busy:
            self.status_line.set(msg('Something is already running. Wait for it to finish.'), "#b4791a")
            return
        if FROZEN:
            # جوّه الحزمة مفيش بايثون نستدعيه بـ pip، و sys.executable هو البرنامج
            # نفسه: تشغيله بـ -m pip معناه إننا نفتح نسخة تانية من البرنامج.
            self.log("Fix pressed inside the bundle - tools are bundled, nothing to install")
            self.status_line.set(
                msg('This version comes with its tools inside it, so there is nothing to install here. '
                    'Use the normal setup.bat version if a tool is missing.'),
                "#73a89a")
            return
        if "ffmpeg" in self.missing:
            # ffmpeg مش بيتركب بـpip، فبنفتح نافذة ظاهرة تشغّل bootstrap كامل:
            # التقدم وطلب صلاحيات winget بيبانوا للمستخدم، والبرنامج ما بيتعلّقش
            if self.busy:
                self.status_line.set(msg('Something is already running. Wait for it to finish.'), "#b4791a")
                return
            self.busy = True
            self.fix_btn.state(["disabled"])
            self.packages_btn.state(["disabled"])
            self.install_tools_window()
            return
        # المطلوب بس. الاختياري (demucs/ffsubsync) ما بيتثبتش من هنا أبداً:
        # demucs بيسحب torch بحوالي 2.5 جيجا، وده مش قرار الزرار ده.
        packages = [name for name in self.missing if name != "Subtitle Edit"]
        if not packages:
            self.status_line.set(msg('Nothing is missing to install.'), "#73a89a")
            return
        self.busy = True
        self.fix_btn.state(["disabled"])
        self.packages_btn.state(["disabled"])
        self.status_line.set(t("Installing: ") + sep().join(packages), "#251f21")
        threading.Thread(target=self.run_fix, args=(packages,), daemon=True).start()

    def install_tools_window(self):
        """يشغّل bootstrap في نافذة كونسول ظاهرة: ffmpeg + المكتبات."""
        script = os.path.join(APP_DATA, "bootstrap.py")
        if not os.path.exists(script):
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bootstrap.py")
        self.log("Opening a window to install ffmpeg and the packages: " + script)
        try:
            flags = 0x00000010 if os.name == "nt" else 0   # CREATE_NEW_CONSOLE
            self._fix_proc = subprocess.Popen([console_python(), script], creationflags=flags,
                                              cwd=os.path.dirname(script))
            self.frame.after(1500, self._watch_fix_proc)
            self.status_line.set(
                msg('A window opened and it is installing ffmpeg and the packages. '
                    'Leave it until it finishes, then press "Check again".'), "#b4791a")
        except Exception:
            self.log("Could not open the install window:\n" + traceback.format_exc())
            self._free_buttons()
            self.status_line.set(msg('Could not open the install window. Run setup.bat again.'), "#ed313e")

    def _free_buttons(self):
        """يفكّ الزرارين ويصفّر busy. لازم تتنادى في كل مسار بيخلص فيه الشغل."""
        try:
            self.busy = False
        except Exception:
            diag.swallowed()
        for button in (getattr(self, "fix_btn", None), getattr(self, "packages_btn", None)):
            if button is None:
                continue
            try:
                button.state(["!disabled"])
            except Exception:
                diag.swallowed()

    def _watch_fix_proc(self):
        """لحد ما نافذة التثبيت تقفل: بنسيب الزرار مقفول، وبعدها بنفكّه ونحدّث."""
        try:
            if self._fix_proc is not None and self._fix_proc.poll() is None:
                self.frame.after(1500, self._watch_fix_proc)
                return
            self._fix_proc = None
            self._free_buttons()
            self.log("The install window finished.")
            self.refresh()
        except Exception:
            self.log("Watching the install window failed:\n" + traceback.format_exc())
            self._free_buttons()

    def run_fix(self, packages):
        command = [console_python(), "-m", "pip", "install"] + packages
        self.log("Installing: " + " ".join(packages))
        try:
            output = run_cmd(command)
        except Exception as error:
            detail = traceback.format_exc()
            log("Install failed:\n" + detail)
            message = str(error)[:250]
            ui_call(self.frame, lambda: self.done(t("Install failed: ") + message, "#ed313e"))
        else:
            tail = [line for line in (output or "").strip().splitlines() if line.strip()][-3:]
            log("Install finished OK: " + " | ".join(tail))
            ui_call(self.frame, lambda: self.done(
                t("Install finished. Close the app and open it again for it to work."), "#73a89a"))

    def done(self, text, color):
        self._free_buttons()
        # التحديث الأول، وبعدين الرسالة، عشان رسالة النتيجة تفضل ظاهرة
        self.refresh()
        self.status_line.set(text, color)


class PackagesPanel:
    """قسم الحزم في تاب الفحص: القائمة، البحث عن تحديثات، تحديث، وتثبيت حزمة بالاسم.

    كل أوامر pip بتشتغل في خيط وبتبلّغ الواجهة عن طريق ui_call، وبتتسجّل في السجل.
    جوّه الحزمة (FROZEN) الحزم اللي مع البرنامج ثابتة ومتتحدّثش من هنا؛
    الإضافات بتتثبّت في فولدر المستخدم.
    """

    def __init__(self, parent, log_fn, status_line):
        self.log = log_fn
        self.status_line = status_line
        self.busy = False
        self.latest = {}
        self.names = {}
        self.frame = tk.Frame(parent, bg="#ffffff")
        self.frame.pack(fill="x", pady=(14, 0))
        tk.Label(self.frame, text=t("Packages"), bg="#ffffff", fg="#251f21",
                 font=("Segoe UI", 12, "bold"), anchor="e").pack(fill="x")
        mid = tk.Frame(self.frame, bg="#ffffff")
        mid.pack(fill="x", pady=(6, 0))
        self.tree = ttk.Treeview(mid, columns=("name", "version", "latest", "kind"),
                                 show="headings", height=5, selectmode="extended")
        for column, title, width, anchor in (("name", t("Package"), 230, "e"),
                                             ("version", t("Installed"), 110, "center"),
                                             ("latest", t("Latest"), 110, "center"),
                                             ("kind", t("Source"), 110, "center")):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, anchor=anchor)
        scroll = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="right", fill="x", expand=True)
        scroll.pack(side="left", fill="y")

        row = tk.Frame(self.frame, bg="#ffffff")
        row.pack(fill="x", pady=(8, 0))
        self.buttons = []
        for text, command in ((t("Reload list"), self.reload),
                              (t("Check for package updates"), self.check_updates),
                              (t("Update selected"), self.update_selected),
                              (t("Update all"), self.update_all)):
            button = ttk.Button(row, text=text, command=command)
            button.pack(side="right", padx=(0, 6))
            self.buttons.append(button)
        if FROZEN:
            # الحزمة بتشيل pip جوّاها وده بيكسر التشغيل، فالأزرار دي مقفولة
            for button in self.buttons:
                if button.cget("text") != t("Reload list"):
                    button.configure(state="disabled")
            tk.Label(self.frame,
                     text=t("Installing or updating packages is not available in the exe version. "
                            "Use the normal setup.bat version for that."),
                     bg="#ffffff", fg="#585254", font=("Segoe UI", 9), anchor="e").pack(fill="x", pady=(6, 0))
        row2 = tk.Frame(self.frame, bg="#ffffff")
        row2.pack(fill="x", pady=(8, 0))
        self.install_btn = ttk.Button(row2, text=t("Install"), command=self.install)
        self.install_btn.pack(side="right")
        if FROZEN:
            self.install_btn.configure(state="disabled")
        self.buttons.append(self.install_btn)
        self.entry = ttk.Entry(row2, justify="right")
        self.entry.pack(side="right", fill="x", expand=True, padx=(0, 8))
        self.entry.bind("<Return>", lambda event: self.install())
        tk.Label(row2, text=t("Add a package:"), bg="#ffffff", fg="#585254",
                 font=("Segoe UI", 10), anchor="e").pack(side="right", padx=(0, 8))
        self.reload()

    # ---------- القائمة (من غير pip: قراءة الـmetadata بتاعت بايثون)
    def installed(self):
        import importlib.metadata as metadata
        rows = {}
        extra = set()
        if FROZEN and os.path.isdir(EXTRA_DIR):
            try:
                for dist in metadata.distributions(path=[EXTRA_DIR]):
                    name = (dist.metadata["Name"] or "").strip()
                    if name:
                        extra.add(name.lower())
                        rows[name.lower()] = (name, dist.version, t("Extra"))
            except Exception:
                log("Could not read the extra packages:\n" + traceback.format_exc())
        for dist in metadata.distributions():
            try:
                name = (dist.metadata["Name"] or "").strip()
            except Exception:
                name = ""
            if name and name.lower() not in rows:
                rows[name.lower()] = (name, dist.version, t("Bundled") if FROZEN else "")
        return sorted(rows.values(), key=lambda item: item[0].lower())

    def reload(self):
        try:
            data = self.installed()
        except Exception:
            log("Could not list the packages:\n" + traceback.format_exc())
            data = []
        self.tree.delete(*self.tree.get_children())
        self.names = {}
        for name, version, kind in data:
            latest = self.latest.get(name.lower(), "")
            item = self.tree.insert("", "end", values=(name, version, latest, kind))
            self.names[item] = (name, kind)
        self.log("Packages listed: %d" % len(data))

    def set_busy(self, busy):
        self.busy = busy
        for button in self.buttons:
            try:
                button.state(["disabled"] if busy else ["!disabled"])
            except Exception:
                diag.swallowed()

    def say(self, text, color="#585254"):
        self.status_line.set(text, color)

    # ---------- شغل pip في خيط
    def start(self, label, work, done):
        if self.busy:
            self.say(msg('Something is already running. Wait for it to finish.'), "#b4791a")
            return
        self.set_busy(True)
        self.say(label, "#251f21")

        def run():
            try:
                result = work()
            except Exception as error:
                log("Package job failed:\n" + traceback.format_exc())
                text = str(error)[:250]
                log("Package job error shown to the user: " + text)
                ui_call(self.frame, lambda: self.finish(t("Update failed: ") + text, "#ed313e"))
            else:
                ui_call(self.frame, lambda: done(result))
        threading.Thread(target=run, daemon=True).start()

    def finish(self, text, color):
        log("Package job finished: " + str(text)[:200])
        self.set_busy(False)
        self.reload()
        self.say(text, color)

    def tail(self, output):
        lines = [line for line in (output or "").strip().splitlines() if line.strip()][-3:]
        log("pip output: " + " | ".join(lines))

    def fetch_outdated(self, on_tick=None):
        # --timeout/--retries بتمنع pip من إنه يعلّق على الشبكة، والمهلة الكبيرة
        # دي شبكة أمان لو حصل حاجة تانية.
        output = run_cmd(pip_command(["--timeout", "20", "--retries", "1",
                                      "list", "--outdated", "--format=json"]),
                         tick=on_tick, timeout=240)
        start = output.find("[")
        data = json.loads(output[start:]) if start >= 0 else []
        return {str(item.get("name", "")).lower(): str(item.get("latest_version", "")) for item in data}

    def check_updates(self):
        started = time.time()

        def tick():
            # عدّاد بسيط في سطر الحالة، عشان يبان إن الشغل شغال مش واقف
            text = msg("Searching for package updates (needs internet)... %d s", int(time.time() - started))
            ui_call(self.frame, lambda: self.say(text, "#251f21"))

        def work():
            return self.fetch_outdated(tick)

        def done(result):
            self.latest = result
            log("Update check finished in %.1f s: %d package(s) have a newer version"
                % (time.time() - started, len(result)))
            self.finish(msg("%d packages can be updated.", len(result)) if result
                        else msg("All packages are up to date."), "#73a89a")
        self.log("Looking for package updates")
        self.start(msg("Searching for package updates (needs internet)..."), work, done)

    def selected_names(self):
        picked = []
        for item in self.tree.selection():
            if item in self.names:
                picked.append(self.names[item])
        return picked

    def update_packages(self, names, label):
        names = list(names)

        def work():
            install_locked(names, log=self.log)
            return names

        def done(result):
            for name in result:
                self.latest.pop(name.lower(), None)
            self.finish(t("Done. Close the app and open it again so the change takes effect."), "#73a89a")
        self.log("Updating packages: " + " ".join(names))
        self.start(t("Updating: ") + sep().join(names), work, done)

    def split_bundled(self, pairs):
        """جوّه الحزمة: الحزم المدمجة مش بتتحدّث من هنا."""
        if not FROZEN:
            return [name for name, kind in pairs], []
        ok_names = [name for name, kind in pairs if kind == t("Extra")]
        blocked = [name for name, kind in pairs if kind != t("Extra")]
        return ok_names, blocked

    def update_selected(self):
        picked = self.selected_names()
        if not picked:
            self.say(msg("Select one or more packages first."), "#b4791a")
            return
        names, blocked = self.split_bundled(picked)
        if blocked and not names:
            self.say(msg(brand.ui("This package is part of the program itself and cannot be updated from here. "
                         "Install the next {product} version instead.")), "#b4791a")
            return
        self.update_packages(names, "")

    def update_all(self):
        if self.busy:
            self.say(msg('Something is already running. Wait for it to finish.'), "#b4791a")
            return
        known = [(name, kind) for item, (name, kind) in self.names.items()
                 if name.lower() in self.latest]
        if not known:
            self.say(msg("Press Check for package updates first."), "#b4791a")
            return
        names, blocked = self.split_bundled(known)
        # "حدّث الكل" بيسيب الحزم الأساسية (ممكن ترقيتها تكسر البرنامج). المستخدم يحدّثها بنفسه لو عايز.
        protected = [name for name in names if name.lower() in CORE_PACKAGES]
        names = [name for name in names if name.lower() not in CORE_PACKAGES]
        if protected:
            self.log("Update all skipped core packages: " + " ".join(protected))
        if not names:
            self.say(msg(brand.ui("This package is part of the program itself and cannot be updated from here. "
                         "Install the next {product} version instead.")) if blocked else
                     msg("Only core packages have updates. Select them yourself to update them."), "#b4791a")
            return
        self.update_packages(names, "")

    def install(self):
        names = valid_package_names(self.entry.get())
        if not names:
            self.say(msg("Type a valid package name first (letters, numbers and . _ - only)."), "#b4791a")
            return

        def work():
            install_locked(names, log=self.log)
            return names

        def done(result):
            self.finish(t("Done. Close the app and open it again so the change takes effect."), "#73a89a")
        self.log("Installing packages: " + " ".join(names))
        self.start(t("Installing: ") + sep().join(names), work, done)


class LogTab:
    def __init__(self, parent, log_fn):
        self.log = log_fn
        self.frame = tk.Frame(parent, bg="#ffffff", padx=16, pady=6)

        top = tk.Frame(self.frame, bg="#ffffff")
        top.pack(fill="x")
        ttk.Button(top, text=t("Refresh"), command=self.refresh).pack(side="right")
        ttk.Button(top, text=t("Copy all"), command=self.copy).pack(side="right", padx=(0, 8))
        ttk.Button(top, text=t("Open the logs folder"),
                   command=lambda: open_folder_path(LOGS_DIR)).pack(side="right", padx=(0, 8))
        self.path_label = tk.Label(top, text="", bg="#ffffff", fg="#585254",
                                   font=("Segoe UI", 9), anchor="e")
        self.path_label.pack(side="right", padx=(0, 14))

        box = tk.Frame(self.frame, bg="#ffffff")
        box.pack(fill="both", expand=True, pady=(10, 0))
        self.text = tk.Text(box, wrap="word", height=20, font=("Consolas", 9))
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.refresh()
        i18n.on_language_change(self.refresh)

    def refresh(self):
        self.path_label.configure(text=RUN_LOG or t("No log"))
        try:
            with open(RUN_LOG, "r", encoding="utf-8") as handle:
                content = "".join(handle.readlines()[-500:])
        except Exception:
            content = t("No log yet.")
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.configure(state="disabled")
        self.text.see("end")

    def copy(self):
        try:
            self.frame.clipboard_clear()
            self.frame.clipboard_append(self.text.get("1.0", "end"))
            self.log("Log copied")
        except Exception:
            log("Could not copy the log:\n" + traceback.format_exc())



def _reload_ui():
    """بعد ما ننزّل مكتبة الواجهة، بنعيد تحميل ui عشان تبقى الواجهة الجديدة."""
    import importlib
    import site
    try:
        site.addsitedir(site.getusersitepackages())
    except Exception:
        diag.swallowed()
    importlib.invalidate_caches()
    try:
        importlib.reload(ui)
    except Exception:
        log("Could not reload the UI layer:\n" + traceback.format_exc())
    globals()["tk"] = ui.tk
    globals()["ttk"] = ui.ttk


def ensure_ui_ready(root):
    """الواجهة بقت tkinter/ttk القياسي اللي جوه بايثون، فمفيش مكتبة واجهة تتسطّب.
    الدالة دي بقت بتفحص الأدوات اللي الشغل محتاجها، ومش بتمنع البرنامج من الإقلاع."""
    try:
        missing = firstrun.missing_packages()
    except Exception:
        log("Package check failed:\n" + traceback.format_exc())
        missing = []
    if missing:
        names = ", ".join(package for _module, package, _required in missing)
        log("Missing packages: " + names)
        try:
            firstrun.run(root)
        except Exception:
            log("The package window failed:\n" + traceback.format_exc())
    else:
        log("All packages present")
    return True


def show_splash(root):
    """شاشة بداية صغيرة بتظهر لحد ما النافذة تبنى (خصوصًا جوّه الحزمة)."""
    try:
        colors = {"bg": "#1f1f23", "fg": "#e6e1de", "dim": "#a8a2a3"}
        splash = tk.Toplevel(root)
        splash.overrideredirect(True)
        splash.configure(bg=colors["bg"])
        width, height = 460, 230
        screen_w = splash.winfo_screenwidth()
        screen_h = splash.winfo_screenheight()
        splash.geometry("%dx%d+%d+%d" % (width, height,
                                         (screen_w - width) // 2,
                                         (screen_h - height) // 2))
        icon = os.path.join(RES_DIR, "app.ico")
        try:
            if os.path.exists(icon):
                splash.iconbitmap(icon)
        except Exception:
            diag.swallowed()
        tk.Label(splash, text=brand.ui("{product}"), bg=colors["bg"], fg=colors["fg"],
                 font=("Segoe UI", 24, "bold")).pack(pady=(48, 4))
        tk.Label(splash, text="v" + APP_VERSION, bg=colors["bg"], fg=colors["dim"],
                 font=("Segoe UI", 11)).pack()
        tk.Label(splash, text=t("Getting things ready..."), bg=colors["bg"],
                 fg=colors["dim"], font=("Segoe UI", 10)).pack(pady=(18, 0))
        splash.update_idletasks()
        splash.update()
        return splash
    except Exception:
        log("Splash failed:\n" + traceback.format_exc())
        return None


def run_tool_mode(argv):
    """البرنامج بينده نفسه في وضع أداة (pip/demucs/ffsubsync) جوّه الحزمة.

    قبل كده main() مكانش بيقرا argv خالص، فلو النسخة اتحوّلت لحزمة كان أي نداء
    زي ده هيفتح نافذة تانية بدل ما ينفّذ الأمر.
    """
    import runpy
    if "--pip" in argv:
        index = argv.index("--pip")
        sys.argv = ["pip"] + argv[index + 1:]
        runpy.run_module("pip", run_name="__main__", alter_sys=True)
        return True
    if "--demucs" in argv:
        index = argv.index("--demucs")
        _run_demucs_cli(argv[index + 1:])
        return True
    if "--ffsubsync" in argv:
        index = argv.index("--ffsubsync")
        sys.argv = ["ffsubsync"] + argv[index + 1:]
        runpy.run_module("ffsubsync.ffsubsync", run_name="__main__", alter_sys=True)
        return True
    return False


def run_selftest():
    """فحص الحزمة نفسها: كل المكتبات والأدوات المدمجة بتتفتح؟ بيكتب النتيجة في
    %LOCALAPPDATA%\\<product>\\logs\\selftest.txt (الـexe من غير كونسول) وبيرجّع 0 لو كله تمام."""
    problems = []
    lines = [brand.ui("{product} %s selftest") % APP_VERSION]
    for module in ("faster_whisper", "ctranslate2", "av", "tokenizers", "onnxruntime",
                   "sentencepiece", "pysubs2", "fpdf", "arabic_reshaper", "bidi",
                   "huggingface_hub", "tkinter", "pip"):
        try:
            __import__(module)
            lines.append("OK   import " + module)
        except Exception as error:
            problems.append(module)
            lines.append("FAIL import %s: %s" % (module, error))
    for tool in ("ffmpeg", "ffprobe"):
        path = tool_path(tool)
        try:
            done = subprocess.run([path, "-version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  creationflags=NO_WINDOW, timeout=30)
            if done.returncode != 0:
                raise RuntimeError("exit code %d" % done.returncode)
            lines.append("OK   %s -> %s" % (tool, path))
        except Exception as error:
            problems.append(tool)
            lines.append("FAIL %s (%s): %s" % (tool, path, error))
    lang = os.path.join(RES_DIR, "lang.json")
    if os.path.exists(lang):
        lines.append("OK   lang.json")
    else:
        problems.append("lang.json")
        lines.append("FAIL lang.json not found in " + RES_DIR)
    lines.append("RESULT " + ("FAILED: " + ", ".join(problems) if problems else "PASSED"))
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(os.path.join(LOGS_DIR, "selftest.txt"), "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except Exception:
        pass
    try:
        print("\n".join(lines))
    except Exception:
        pass
    return 1 if problems else 0


def run_cli_mode(argv):
    """جوّه الـexe مفيش python.exe، فالبرنامج نفسه بيشتغل كأداة بالأوضاع دي:

        Mihbar.exe --pip ...        pip (تثبيت الإضافات في فولدر المستخدم)
        Mihbar.exe --demucs ...     فصل الموسيقى
        Mihbar.exe --ffsubsync ...  مزامنة الترجمة
        Mihbar.exe --e2e ...        فحص شامل للنسخة المثبتة (للاختبار فقط)

    الأوضاع دي كان مكتوب إنها موجودة (pip_command وdemucs_command وزرار المزامنة)
    بس مفيش كود بيستقبلها، فكل واحدة منهم كانت بتفتح نافذة SubFlow تانية.
    بترجّع False لو مفيش وضع مطلوب، وإلا بتنهي العملية بكود الخروج.

    --e2e وضع اختبار بحت: مش بيتنادى من أي مكان في الواجهة، ومش بيظهر
    للمستخدم في أي مسار، وبيتوقف عند أول سطر قبل ما Qt تتفتح أصلاً.
    اللي بيستخدمه هو خط CI في .github/workflows/build-windows.yml عشان
    يثبت إن الملف التنفيذي المثبَّت بيفرّغ ويترجم ويحرق فعلاً.
    """
    if len(argv) >= 2 and argv[1] == "--selftest":
        raise SystemExit(run_selftest())
    if len(argv) >= 2 and argv[1] == "--e2e":
        import e2e_smoke
        raise SystemExit(e2e_smoke.main(list(argv[2:])))
    if len(argv) >= 2 and argv[1] in ("--register-shell", "--unregister-shell",
                                      "--show-shell"):
        # قايمة كليك يمين: نفس الموديول اللي setup.bat بينادي عليه من الكود المصدري
        raise SystemExit(explorer_menu.main(list(argv[1:])))
    if len(argv) < 2 or argv[1] not in ("--pip", "--demucs", "--ffsubsync"):
        return False
    mode, rest = argv[1], list(argv[2:])
    if os.path.isdir(EXTRA_DIR) and EXTRA_DIR not in sys.path:
        sys.path.insert(0, EXTRA_DIR)
    code = 0
    try:
        if mode == "--pip":
            from pip._internal.cli.main import main as pip_main
            code = pip_main(rest)
        elif mode == "--demucs":
            _run_demucs_cli(rest)
        else:
            from ffsubsync.ffsubsync import main as ffsubsync_main
            sys.argv = ["ffsubsync"] + rest
            code = ffsubsync_main()
    except SystemExit as stop:
        code = stop.code
    except Exception:
        traceback.print_exc()
        code = 1
    if isinstance(code, int) or code is None:
        raise SystemExit(code or 0)
    print(code, file=sys.stderr)
    raise SystemExit(1)


def main():
    if run_tool_mode(sys.argv[1:]):
        return
    start_log()
    log("Version: " + APP_VERSION)
    log("Python: %s" % sys.version.split()[0])
    log("Path: " + BASE_DIR)
    log("App data: " + APP_DATA)
    # argv كل إقلاع: من غيره ما ينفعش نعرف إن ملف كليك يمين وصل، ولا أنه ضاع
    log("Launch: argv " + describe_argv(sys.argv[1:]))
    # ملف جاي من قايمة كليك يمين في المستكشف: لو فيه نسخة ماسكة الجلسة، هي اللي
    # بتاخده، والنسخة دي بتقفل من غير نافذة ومن غير رسالة "البرنامج مفتوح بالفعل"
    handed = explorer_menu.paths_from_argv(sys.argv[1:])
    if handed and open_in_running_copy(handed):
        return
    ui.pin_scaling(1.0)
    root = ui.Root()
    # نافذة واحدة بس: الرئيسية مستخبية لحد ما تتبني وتتلوّن كلها وبعدين تظهر مرة واحدة.
    # (قبل كده كان بيظهر root أبيض صغير + سبلاش + النافذة الرئيسية بيضا قبل ما تتلوّن)
    try:
        root.withdraw()
        root.configure(bg=ui.palette()["bg"])
    except Exception:
        diag.swallowed()
    splash = None
    # بنسجّل نتيجة فحص AVX بس، مش بنحذّر منه: الفحص مش موثوق كفاية،
    # والتحذير الحقيقي بيطلع لو تحميل الموديل نفسه فشل بتعليمة غير مدعومة.
    try:
        log("AVX reported by the CPU: %s" % cpu_has_avx())
    except Exception:
        diag.swallowed()

    try:
        app = App(root)
        try:
            # نفس ملاحظة أول تنزيل، من غير ما نستنى المستخدم يغيّر الاختيار
            app.quality_note()
        except Exception:
            log("quality note failed:\n" + traceback.format_exc())
    except Exception:
        log("Building the window failed:\n" + traceback.format_exc())
        try:
            messagebox.showwarning(brand.ui("{product}"),
                                   t("Something went wrong while starting. Details are in the log."))
        except Exception:
            diag.swallowed()
        try:
            root.destroy()
        except Exception:
            diag.swallowed()
        return

    try:
        root.configure(bg=ui.palette()["bg"])
        root.update_idletasks()
        app.log_layout()
    except Exception:
        log("Could not show the window:\n" + traceback.format_exc())
    try:
        root.deiconify()
        root.update_idletasks()
        log("Main window shown once, after the theme was applied")
    except Exception:
        log("deiconify failed:\n" + traceback.format_exc())
    # السبلا ش بيتقفل بعد ما النافذة الحقيقية تظهر
    try:
        if splash is not None:
            root.after(900, splash.destroy)
    except Exception:
        diag.swallowed()

    # الحارس بعد ما النافذة ظهرت: لو فيه نسخة شغالة بنحاول نفتح نافذتها،
    # ولو نافذتها مش موجودة بناخد القفل منها بدل ما نقفل البرنامج على المستخدم.
    try:
        if not acquire_single_instance():
            # بنحاول نرفع نافذة النسخة اللي ماسكة الجلسة (ويندوز بس)، وبعدين بنقولها
            claimed_after, raised, closing = claim_after_refusal()
            log("Raised the other window: %s" % raised)
            if closing and not claimed_after:
                def _say():
                    try:
                        messagebox.showinfo(brand.ui("{product}"),
                                            t("The previous window is still closing. Try again in a moment."))
                    except Exception:
                        diag.swallowed()

                def _claim():
                    result = claim_after_refusal()
                    log("Raised the other window: %s" % result[1])
                    return result[0], result[2]

                claimed_after, closing = ask_again_while_closing(_say, _claim)
            if claimed_after:
                # اللي كان ماسك الجلسة رد وبعدين مشي: الجلسة بقت فاضية، والبرنامج
                # بيفتح. مفيش رسالة، لأن الاتنين - «شغالة» و«النافذة قدامك» - غلط.
                log(brand.ui("The other {product} window had gone - this copy owns the session"))
            else:
                if closing:
                    # الجملة الأخيرة هي اللي اتقالت: النافذة السابقة لسه بتقفل.
                    log(brand.ui("The previous window is still closing - leaving this copy"))
                elif raised:
                    log(brand.ui("Another {product} window was brought forward - leaving this copy"))
                else:
                    log(brand.ui("Another {product} owns the session - leaving this copy"))
                _OWNS_SETTINGS[0] = False
                try:
                    if not closing:
                        messagebox.showinfo(brand.ui("{product}"), session_taken_message(raised))
                except Exception:
                    diag.swallowed()
                try:
                    root.destroy()
                except Exception:
                    diag.swallowed()
                os._exit(0)
    except Exception:
        log("Single-instance check failed:\n" + traceback.format_exc())
    else:
        _OWNS_SETTINGS[0] = True

    # الملفات اللي جت مع التشغيل ده، واللي بتوصل بعد كده من كليك يمين: بتتسحب هنا
    # على خيط الواجهة، لأن خيط البورت ما ينفعش يلمس Tk
    if handed:
        app.open_from_explorer(handed)

    def take_handed_over():
        # نسخة تانية طلبت إن النافذة دي تيجي قدام - نافذة في التراي مخفية،
        # وتعداد النوافذ في النسخة التانية ما بيشوفهاش.
        try:
            pending = take_raise_requests()
            if pending:
                root.deiconify()
                root.lift()
                for request in pending:
                    request.set()
        except Exception:
            diag.swallowed()
        try:
            paths = take_open_paths()
        except Exception:
            paths = []
            log("Could not read the handed-over files:\n" + traceback.format_exc())
        if paths:
            try:
                root.deiconify()
                root.lift()
            except Exception:
                diag.swallowed()
            app.open_from_explorer(paths)
        root.after(400, take_handed_over)

    root.after(400, take_handed_over)

    def watch_session():
        """لو نسخة تانية خدت الجلسة: بنوقف الشغل بمسار زرار الإلغاء، وبعدين نقفل.

        رسالة واحدة بس بتقول إن نافذة تانية بقت صاحبة البرنامج، وإن النسخة دي وقفت،
        وإيه اللي حصل في الملف اللي كان شغال عليه.
        """
        try:
            if session_lost() and not _STANDING_DOWN[0]:
                _STANDING_DOWN[0] = True      # الرسالة بتظهر مرة واحدة بس
                log("Session: another copy took over - standing down")
                try:
                    app.cancel()          # نفس مسار زرار «إلغاء»: الخيط بيفك لوحده
                except Exception:
                    log("Session: cancel failed:\n" + traceback.format_exc())
                try:
                    message = t("Another copy of {product} took over, so this window will close to avoid a conflict.")
                    try:
                        # مفيش عندنا علامة «متعدل» في تاب Tk، فالجملة شرطية وبتفضل صح في الحالتين
                        if app.editor is not None and getattr(app.editor, "rows", None):
                            message += "\n" + t("Any edits you had not saved are gone.")
                        else:
                            message += "\n" + t("The files on the disk were not changed.")
                    except Exception:
                        diag.swallowed()
                    messagebox.showinfo(brand.ui("{product}"), message)
                except Exception:
                    diag.swallowed()
                try:
                    root.destroy()
                except Exception:
                    diag.swallowed()
                shutdown()
                os._exit(0)
        except Exception:
            diag.swallowed()
        try:
            root.after(5000, watch_session)
        except Exception:
            diag.swallowed()

    try:
        root.after(5000, watch_session)
    except Exception:
        diag.swallowed()

    root.mainloop()
    log("Exiting")
    # os._exit مش بينفّذ atexit، فالجلسة بتتقفل هنا بالنص: من غير كده جلسة Tk
    # بتنتهي من غير سطر نهاية خالص
    try:
        events.end_session(0)
    except Exception:
        diag.swallowed()
    # os._exit مش بينفّذ atexit، فلازم نفك القفل بإيدينا قبل ما نخرج
    shutdown()
    os._exit(0)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    if FROZEN:
        # inside the exe there is no python.exe: the tool modes run in this same file
        run_cli_mode(sys.argv)
    try:
        main()
    except Exception:
        log("The app crashed:\n" + traceback.format_exc())
        raise
