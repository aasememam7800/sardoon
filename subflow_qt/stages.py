# -*- coding: utf-8 -*-
"""مراحل الشغل لكل ملف، من الأحداث اللي المحرك بيبعتها فعلًا.

مفيش تقدّم مخترع هنا: المراحل بتتحرك من رسائل المحرك نفسها (نفس مفاتيح
الرسايل اللي التاب القديم كان بيعرضها)، والوقت بيتقاس بالساعة. المرحلة اللي
المحرك ما بيعملش لها رسالة بتفضل "جايّة" لحد ما تبدأ.

الترتيب هو ترتيب المحرك الحقيقي:
استخراج الصوت → فصل الموسيقى → إزالة الضوضاء → بناء نسخة الصوت النضيف →
التفريغ → الترجمة → ضبط التوقيت → الحرق.

والمرحلة اللي مش جزء من التشغيل الحالي بتتشال من القايمة خالص (مش بتتعرض رمادية).
"ضبط التوقيت» بيرجع للقايمة دلوقتي لأن له خطوة في الخط التلقائي: المزامنة
بتشتغل بعد الترجمة وقبل الحرق لما المفتاح شغال (وهو شغال افتراضيًا)، والحرق
بياخد النسخة المزامنة والأصل ما بيتلمسش.
"""
import time

import runplan

from .strings import tr

AUDIO = "audio"
DENOISE = "denoise"
SEPARATE = "separate"
CLEAN_VIDEO = "clean_video"
TRANSCRIBE = "transcribe"
TRANSLATE = "translate"
SYNC = "sync"
BURN = "burn"

ORDER = (AUDIO, SEPARATE, DENOISE, CLEAN_VIDEO, TRANSCRIBE, TRANSLATE, SYNC, BURN)

# المراحل اللي الخط التلقائي بيعملها فعلًا، بترتيبها. المرحلة ما تدخلش الخطة
# غير وهي هنا: ده اللي بيمنع مرحلة تتعرض وتفضل «جايّة» لحد آخر الملف وبعدين
# تتحول «اتخطّت» من غير كلمة - اللي حصل مع «ضبط التوقيت». مرحلة جديدة تدخل
# هنا لما يكون ليها خطوة في التشغيل التلقائي، مش قبل كده.
AUTOMATIC = (AUDIO, SEPARATE, DENOISE, CLEAN_VIDEO, TRANSCRIBE, TRANSLATE, SYNC, BURN)

TITLES = {AUDIO: "stage_audio", DENOISE: "stage_denoise", SEPARATE: "stage_separate",
          CLEAN_VIDEO: "stage_clean_video", TRANSCRIBE: "stage_transcribe",
          TRANSLATE: "stage_translate", SYNC: "stage_sync", BURN: "stage_burn"}

COMING = "coming"
RUNNING = "running"
DONE = "done"
FAILED = "failed"
SKIPPED = "skipped"

STATE_KEYS = {COMING: "stage_state_coming", RUNNING: "stage_state_running",
              DONE: "stage_state_done", FAILED: "stage_state_failed",
              SKIPPED: "stage_state_skipped"}

# رسايل المحرك الحقيقية → المرحلة. المفاتيح هي نفس نصوص المحرك قبل الترجمة،
# وبنطابق كمان النص المترجم عشان الرسايل اللي المحرك بيبعتها مترجمة أصلًا
# (زي "Translating...").
MESSAGES = {
    AUDIO: ("Extracting the audio",
            "The extracted audio is from an earlier attempt, continuing from there"),
    DENOISE: ("Removing the background noise",),
    SEPARATE: ("Separating music from speech (the slowest step)",),
    CLEAN_VIDEO: ("Building the clean-audio video",),
    TRANSCRIBE: ("Loading the transcription model (first time it downloads)",
                 "Transcribing",
                 "Saving the files"),
    TRANSLATE: ("Translating...",),
    SYNC: ("Syncing the subtitles with the audio...",),
    BURN: ("Burning the subtitles into the video (re-encode, takes time)",),
}


# شرط كل مرحلة: متى التشغيل بيعملها فعلًا. المرحلة والشرط بيتكتبوا مع بعض،
# عشان ما يبقاش فيه مرحلة في AUTOMATIC من غير شرط ولا شرط من غير مرحلة -
# ده اللي كان بيخلي «ضبط التوقيت» يفضل في الخطة وهو مش بيعمل حاجة.
WANTED = {
    AUDIO: lambda settings, video, mode: True,
    SEPARATE: lambda settings, video, mode: bool(settings.get("demucs")),
    DENOISE: lambda settings, video, mode: bool(settings.get("denoise")),
    CLEAN_VIDEO: lambda settings, video, mode: bool(settings.get("clean_video")) and video,
    TRANSCRIBE: lambda settings, video, mode: True,
    TRANSLATE: lambda settings, video, mode: mode in ("transcribe_translate", "translate"),
    SYNC: lambda settings, video, mode: bool(settings.get("sync_after", True)),
    BURN: lambda settings, video, mode: runplan.burns(settings, video),
}


def plan(settings, mode, has_video=None):
    """المراحل اللي التشغيل ده بيعملها فعلًا، بترتيب المحرك.

    `has_video` None معناها إن السؤال ما اتقاسش: بنحط مراحل الفيديو عشان
    المرحلة تتعرض لو حصلت، واللي بيعلّمها «مش معروف» هي الشاشة.

    الخطة بتتبني من `AUTOMATIC` نفسه، مرحلة مرحلة، بشرطها من `WANTED`: مفيش
    قايمة تانية بتتكتب جنبه، فما ينفعش مرحلة تظهر من غير شرط ولا شرط يبقى
    لوحده.
    """
    settings = settings or {}
    may_have_video = has_video is not False
    return [stage for stage in AUTOMATIC
            if WANTED[stage](settings, may_have_video, mode)]


def _lookup():
    """جدول المطابقة: النص الإنجليزي والمترجم لكل مرحلة.

    المحرك بيبعت رسايل مترجمة أصلًا في بعض الخطوات (الترجمة والحرق)، فبنحط
    النص المترجم كمان مش الإنجليزي بس.
    """
    import i18n
    table = {}
    for stage, messages in MESSAGES.items():
        for text in messages:
            table[text] = stage
            try:
                translated = i18n.t_raw(text)
            except Exception:
                translated = text
            table[translated] = stage
            table[translated.rstrip(".")] = stage
    return table


def classify(value, rendered=""):
    """رسالة المحرك → مرحلة. بيرجّع "" لو الرسالة مش بتاعة مرحلة معروفة."""
    table = _lookup()
    candidates = []
    if isinstance(value, (tuple, list)) and value:
        candidates.append(value[0])
    if isinstance(value, str):
        candidates.append(value)
    if rendered:
        candidates.append(rendered)
    for candidate in candidates:
        text = str(candidate or "").strip()
        if not text:
            continue
        if text in table:
            return table[text]
        if text.startswith("Finished ") and "%" in text:
            return TRANSCRIBE
    return ""


class Stage(object):
    """مرحلة واحدة: حالتها، وقتها، ونتيجتها بالكلام."""

    __slots__ = ("id", "state", "started", "ended", "result", "note")

    def __init__(self, stage_id):
        self.id = stage_id
        self.state = COMING
        self.started = 0.0
        self.ended = 0.0
        self.result = ""
        self.note = ""

    def elapsed(self, now=None):
        if not self.started:
            return 0.0
        end = self.ended or (now if now is not None else time.monotonic())
        return max(0.0, end - self.started)

    def title(self):
        return tr(TITLES.get(self.id, self.id))

    def state_text(self):
        return tr(STATE_KEYS.get(self.state, "stage_state_coming"))


def skip_reason(completeness, ran_auto):
    """السبب اللي بيتكتب جنب المراحل اللي ما اشتغلتش، أو "" لو مفيش سبب معروف.

    التفريغ اللي وقف بدري بيوقف السلسلة كلها في العامل: مفيش ترجمة ولا حرق
    على نص ناقص. المراحل بتفضل في الخطة (الشخص طلبها)، فبتتحول «اتخطّت» -
    والسبب واحد ومكتوب هنا عشان الواجهة ما تخترعوش بنفسها.
    """
    if ran_auto:
        return ""
    verdict = str((completeness or {}).get("verdict") or "")
    if verdict in ("suspect", "truncated", "unknown"):
        return tr("stage_result_stopped_early")
    return ""


def finish_with_reasons(pipeline, info):
    """يختم مراحل الملف، وبيمرّر السبب لو الشغل وقف قبلها.

    الحكم على «وقف بدري» من `info["completeness"]` اللي المحرك كتبه، ومن
    `info["auto"]`: لو الخطوات التلقائية اشتغلت يبقى مفيش مرحلة متخطّية
    للسبب ده. الدالة هنا عشان القرار يتختبر من غير ما نفتح نافذة.
    """
    info = dict(info or {})
    auto = info.get("auto") or {}
    pipeline.finish_all(reason=skip_reason(info.get("completeness"), bool(auto)))
    return pipeline


class Pipeline(object):
    """مراحل ملف واحد. أي رسالة من المحرك بتقدّم المرحلة اللي بعدها."""

    def __init__(self, stage_ids=()):
        self.stages = [Stage(stage_id) for stage_id in stage_ids]
        self.finished = False

    # ---------- قراءة ----------
    def __len__(self):
        return len(self.stages)

    def ids(self):
        return [stage.id for stage in self.stages]

    def get(self, stage_id):
        for stage in self.stages:
            if stage.id == stage_id:
                return stage
        return None

    def current(self):
        for stage in self.stages:
            if stage.state == RUNNING:
                return stage
        return None

    def running_id(self):
        stage = self.current()
        return stage.id if stage is not None else ""

    # ---------- تعديل ----------
    def add(self, stage_id):
        """مرحلة اتضافت بعد التخطيط (زي الحرق اليدوي بعد التفريغ)."""
        if self.get(stage_id) is not None:
            return self.get(stage_id)
        stage = Stage(stage_id)
        self.stages.append(stage)
        return stage

    def start(self, stage_id):
        """بداية مرحلة: اللي كان شغال قبلها بيتقفل كـ«خلص» لو لسه مفتوح."""
        stage = self.get(stage_id)
        if stage is None:
            return None
        for other in self.stages:
            if other.state == RUNNING and other is not stage:
                other.state = DONE
                other.ended = other.ended or time.monotonic()
        stage.state = RUNNING
        stage.started = stage.started or time.monotonic()
        stage.ended = 0.0
        return stage

    def finish(self, stage_id, state=DONE, result=""):
        stage = self.get(stage_id)
        if stage is None:
            return None
        stage.state = state
        stage.ended = time.monotonic()
        if result:
            stage.result = result
        return stage

    def skip(self, stage_id, reason=""):
        return self.finish(stage_id, SKIPPED, reason)

    def fail(self, stage_id, reason=""):
        return self.finish(stage_id, FAILED, reason)

    def finish_all(self, failed=False, reason=""):
        """آخر الملف: اللي لسه ما بدأش بيتشال من «جايّة» لـ«اتخطّى».

        المرحلة اللي ما اشتغلتش بقالها سبب بيتكتب جنبها. من غيره الصف بيقول
        «اتخطّت» وبس، واللي قدامه ما يعرفش إذا كانت اتخطّت لأنها مش محتاجة
        ولا لأن الشغل وقف قبلها.
        """
        for stage in self.stages:
            if stage.state == RUNNING:
                stage.state = FAILED if failed else DONE
                stage.ended = time.monotonic()
            elif stage.state == COMING:
                stage.state = SKIPPED
                if reason and not stage.result:
                    stage.result = reason
        self.finished = True

    def apply_message(self, value, rendered=""):
        """رسالة محرك → بداية المرحلة اللي بعد اللي شغالة."""
        stage_id = classify(value, rendered)
        if not stage_id or self.get(stage_id) is None:
            return ""
        stage = self.get(stage_id)
        if stage.state in (COMING, SKIPPED, FAILED):
            if stage.state == SKIPPED:
                stage.state = COMING
            self.start(stage_id)
        return stage_id

    def snapshot(self, now=None):
        """قايمة صغيرة للرسم: (العنوان، الحالة، نص الحالة، الوقت، النتيجة)."""
        now = now if now is not None else time.monotonic()
        out = []
        for stage in self.stages:
            out.append({"id": stage.id, "title": stage.title(), "state": stage.state,
                        "state_text": stage.state_text(), "elapsed": stage.elapsed(now),
                        "result": stage.result})
        return out
