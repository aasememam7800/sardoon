# -*- coding: utf-8 -*-
"""المحركات التلاتة - التنسيقات وOCR وTTS - خلف واجهة واحدة للبرنامج.

المشكلة اللي الملف ده بيقفلها: الطبقة اللي بتحكي مع المحركات (`engine_link`)
بتتكلم بلغة عقد: مسار باكيدج، قدرة، خطة، نتيجة. لو كل صفحة في الواجهة كلّمت
الطبقة بنفسها، كان كل سطح جديد هيكرّر: منين المحركات، فين الحالة، إمتى نسأل
قبل الصوت الأونلاين، وإزاي الخطأ يتحوّل جملة. والصفحة اللي تنسى واحدة من دول
هتبان شغالة وهي بتعمل حاجة تانية.

فالملف ده هو المكان الوحيد اللي بيعرف:
  * منين المحركات بتتقرا (مجلد واحد تحت بيانات البرنامج، أو `SARDON_ENGINES`)؛
  * فين الحالة بتتكتب (مجلد تحت بيانات البرنامج، مش جنب المحرك)؛
  * إن الصوت اللي بيتولد من خدمة على الشبكة ما بيشتغلش غير لما الشخص يقول آه
    في اللحظة دي - الموافقة بتتسأل مرة واحدة لكل تشغيل وما بتتحفظش؛
  * إزاي كود خطأ من الطبقة يبقى مفتاح جملة في `subflow_qt/strings.py`؛
  * إن الإلغاء بيروح للطبقة كـevent، والتقدم بيرجع كـ(نسبة، مرحلة).

مفيش Qt هنا عن قصد: الحالات والموافقة والإلغاء بيتستوا من غير نافذة، واللي
بيتعرض على الشاشة في `subflow_qt/engines_page.py`.
"""
import json
import os
import threading

import brand

# مجلد المحركات: كل محرك في مجلد جوّاه `manifest.json`. المتغير بيسمح بتشغيل
# محركات من مكان تاني (جهاز المطوّر، أو اختبار بباكيدج حقيقي) من غير ما
# البرنامج يتغيّر.
ENGINES_ENV = "SARDON_ENGINES"
ENGINES_DIRNAME = "engines"
STATE_DIRNAME = "engine-state"

# عمليات العقد: أسماء الطبقة، مش أسماء البرنامج. البرنامج بيسمّي أزراره.
READ = "read"
DUB = "dub"
CONVERT = "convert"

# امتدادات بتحكم أي مفتاح إدخال بيتكتب للـOCR. الطبقة هي اللي بتقرر بعد كده
# المحرك ده يقبل النوع ده ولا لأ - الاختيار هنا بيسمّي المدخل، مش بيوافق عليه.
_PDF_EXTS = (".pdf",)
_VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".mts")

# كل كود من أكواد الطبقة ليه مفتاح جملة. الكود اللي مش هنا بيرجع للجملة العامة
# وبيفضل التفصيل بتاع الطبقة جنبها - عشان ما يبقاش فيه سبب مخفي.
PROBLEM_KEYS = {
    "engine_missing": "engines_not_installed",
    "manifest_missing": "engines_not_installed",
    "manifest_unreadable": "engines_cannot_load",
    "manifest_invalid": "engines_cannot_load",
    "manifest_disagrees": "engines_cannot_load",
    "entry_missing": "engines_cannot_load",
    "entry_unimportable": "engines_cannot_load",
    "factory_failed": "engines_cannot_load",
    "contract_version_unsupported": "engines_cannot_load",
    "capability_failed": "engines_cannot_load",
    "capability_mismatch": "engines_cannot_load",
    "no_engine": "engines_no_engine",
    "engine_ineligible": "engines_no_engine",
    "state_root_missing": "engines_state_failed",
    "state_not_writable": "engines_state_failed",
    "state_inside_engine": "engines_state_failed",
    "state_inside_package": "engines_state_failed",
    "state_locked": "engines_busy",
    "plan_invalid": "engines_failed",
    "inputs_collide": "engines_failed",
    "workspace_exists": "engines_failed",
    "run_raised": "engines_failed",
    "run_timed_out": "engines_timed_out",
    "run_cancelled": "engines_cancelled",
    "run_died": "engines_failed",
    "engine_changed": "engines_failed",
    "result_invalid": "engines_failed",
    "result_document_missing": "engines_failed",
    "output_missing": "engines_failed",
    "output_outside_workspace": "engines_failed",
    "output_kind_unknown": "engines_failed",
    "output_kind_missing": "engines_failed",
    "output_not_regular_file": "engines_failed",
    "output_size_changed": "engines_failed",
    "output_identity_changed": "engines_failed",
    "output_digest_changed": "engines_failed",
    "output_name_unchecked": "engines_failed",
    "output_never_settled": "engines_failed",
    "output_name_unreadable": "engines_failed",
}


class EnginesProblem(RuntimeError):
    """حاجة منعت الشغل، ومعاها مفتاح الجملة اللي الشخص بيقراها.

    الرسالة نفسها (`str`) هي كلام الطبقة أو نظام الملفات: بتتعرض في سطر لوحده
    تحت الجملة، ومش بتتحوّل لجملة البرنامج - لأنها دليل، مش كلام البرنامج.
    """

    def __init__(self, key, detail=""):
        self.key = key
        self.detail = str(detail or "")
        super().__init__(self.detail or key)


class ConsentRefused(EnginesProblem):
    """الصوت بيتولد من خدمة على الشبكة والشخص ما قالش آه."""

    def __init__(self, provider, detail=""):
        self.provider = str(provider or "")
        super().__init__("tts_consent_refused", detail or self.provider)


class Result(object):
    """نتيجة تشغيل واحد، بالكلام اللي البرنامج بيقوله والملفات اللي اتكتبت."""

    def __init__(self, status, files, key, params, detail, verified, conforming,
                 engine_id, workspace):
        self.status = status
        self.files = list(files)
        self.key = key
        self.params = tuple(params)
        self.detail = detail
        self.verified = bool(verified)
        self.conforming = bool(conforming)
        self.engine_id = engine_id
        self.workspace = workspace

    @property
    def cancelled(self):
        return self.status == "cancelled"


def components_dir():
    """المجلد اللي فيه مجلدات المحركات."""
    override = (os.environ.get(ENGINES_ENV) or "").strip()
    if override:
        return override
    return os.path.join(brand.data_dir(), ENGINES_DIRNAME)


def engine_dirs(path=None):
    """مجلدات المحركات: اللي في المتغير (مفصولة بـos.pathsep) أو كل مجلد تحته.

    الترتيب ثابت (مفاتيح مرتّبة) عشان تشغيلين على نفس الجهاز يشوفوا نفس القائمة
    بنفس الترتيب، والاختبار ما يعتمدش على ترتيب `os.listdir`.
    """
    if path:
        return [item for item in str(path).split(os.pathsep) if item.strip()]
    root = components_dir()
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    found = []
    for name in names:
        full = os.path.join(root, name)
        if os.path.isdir(full) and os.path.isfile(os.path.join(full, "manifest.json")):
            found.append(full)
    return found


def state_root():
    return os.path.join(brand.data_dir(), STATE_DIRNAME)


def _stage(event):
    """(نسبة، مرحلة) من حدث تقدّم من الطبقة.

    الطبقة بتبعت كسر من واحد؛ اللي بيوصل للواجهة رقم من 100 واسم مرحلة، لأن
    الشريط بيعرض رقم والنص بيقول إيه اللي بيحصل - والاتنين مش نفس الحاجة.
    """
    fraction = getattr(event, "fraction", None)
    try:
        percent = 0 if fraction is None else int(round(max(0.0, min(1.0, float(fraction))) * 100))
    except (TypeError, ValueError):
        percent = 0
    return percent, str(getattr(event, "stage", "") or "")


class Engines(object):
    """الواجهة اللي البرنامج بيكلّمها. الطبقة بتتحمّل مرة واحدة، وقت أول سؤال."""

    def __init__(self, dirs=None, state=None, brand_name=None, link=None, layer=None):
        self._dirs = list(dirs) if dirs is not None else engine_dirs()
        self._state = state or state_root()
        self._brand_name = brand_name or brand.PRODUCT_NAME
        self._link = link
        self._layer = layer
        self._discovered = None
        self._lock = threading.Lock()

    # ---- التحميل ----
    def layer(self):
        """الطبقة نفسها. مش موجودة = مشكلة بتتقال، مش traceback."""
        if self._layer is None:
            try:
                from engine_link import brand as layer_brand
                from engine_link import errors as layer_errors
                from engine_link import link as layer_link
                from engine_link import model as layer_model
                from engine_link import router as layer_router
            except ImportError as error:
                raise EnginesProblem("engines_layer_missing", str(error))
            self._layer = _Layer(layer_brand, layer_errors, layer_link, layer_model,
                                 layer_router)
        return self._layer

    def link(self):
        with self._lock:
            if self._link is None:
                layer = self.layer()
                if not self._dirs:
                    raise EnginesProblem("engines_not_installed", components_dir())
                self._link = layer.engine_link(
                    engine_dirs=self._dirs,
                    state_root=self._state,
                    brand=layer.brand(self._brand_name))
            return self._link

    def discover(self):
        """قائمة المحركات اللي اتحمّلت، أو مشكلة. بتتحسب مرة واحدة."""
        if self._discovered is None:
            try:
                link = self.link()
                link.discover()
            except EnginesProblem:
                raise
            except Exception as error:                     # الطبقة بترمي أنواع كتير
                raise EnginesProblem("engines_cannot_load", str(error))
            ids = [handle.engine_id for handle in getattr(link, "handles", [])]
            if not ids:
                detail = "; ".join(link.failure_sentences()) or components_dir()
                raise EnginesProblem("engines_not_installed", detail)
            self._discovered = ids
        return list(self._discovered)

    def ready(self):
        """(جاهز؟، مفتاح المشكلة، التفصيل). للصفحة تعرض الحالة قبل أي ضغطة."""
        try:
            ids = self.discover()
        except EnginesProblem as problem:
            return False, problem.key, problem.detail
        except Exception as error:                     # أي حاجة تانية مش traceback
            return False, "engines_cannot_load", str(error)
        return True, "", ", ".join(ids)

    def online_provider(self):
        """اسم المزوّد اللي المحرك نفسه بيقول إنه على الشبكة، أو فاضي.

        البرنامج ما بيخمّنش مزوّد: بيقرا المانيفست اللي الباكيدج شايله. مزوّد مش
        معلن = مفيش سؤال موافقة، ومفيش `online_consent` بيتكتب. لو أكتر من محرك
        أعلن مزوّد على الشبكة، اللي بيولّد صوت هو اللي بيتاخد - الصوت هو اللي
        بيسأل عنه الشخص، مش أي خدمة تانية.
        """
        self.discover()
        link = self.link()
        found = []
        for handle in getattr(link, "handles", []):
            path = os.path.join(handle.directory, "manifest.json")
            try:
                with open(path, encoding="utf-8") as opened:
                    document = json.load(opened)
            except (OSError, ValueError):
                continue
            for row in document.get("providers") or []:
                if isinstance(row, dict) and row.get("id") and row.get("network") is True:
                    found.append((getattr(handle, "engine_id", ""), str(row["id"])))
                    break
        for engine_id, provider in found:
            if engine_id == "tts":
                return provider
        return found[0][1] if found else ""

    def options(self, operation, inputs=None):
        """كل قيمة المحرك بيعلنها للعملية دي: (بعد، قيمة، نص، متاح؟، سبب الرفض).

        دي قراءة إعلان، مش قائمة في البرنامج. اللي مش متاح بيوصل هنا بسببه
        عشان الصفحة تقوله، وما بيتشالش بصمت.
        """
        self.discover()
        link = self.link()
        try:
            rows = link.choices(operation, dict(inputs or {}))
        except EnginesProblem:
            raise
        except Exception as error:
            raise EnginesProblem("engines_cannot_load", str(error))
        out = []
        for row in rows:
            out.append((str(getattr(row, "dimension", "")),
                        str(getattr(row, "value", "")),
                        str(getattr(row, "label", "") or getattr(row, "value", "")),
                        bool(getattr(row, "available", True)),
                        str(getattr(row, "reason", "") or "")))
        return out

    # ---- العمليات التلاتة ----
    def read(self, path, language, out_dir, progress=None, cancel=None):
        """نص من صورة أو PDF أو فيديو: عملية `read` بتاعة OCR."""
        if not path or not os.path.isfile(path):
            raise EnginesProblem("engines_need_file", str(path or ""))
        extension = os.path.splitext(path)[1].lower()
        if extension in _PDF_EXTS:
            inputs = {"pdf": path}
        elif extension in _VIDEO_EXTS:
            inputs = {"video": path}
        else:
            inputs = {"image": path}
        return self._run(READ, inputs, {"lang": language}, out_dir, progress, cancel)

    def speak(self, subtitles, language, out_dir, fmt="mp3", consent=None,
              progress=None, cancel=None):
        """صوت من ملف ترجمة: عملية `dub`.

        `consent(provider, language)` بيتسأل في اللحظة، ولو رجّع False الشغل
        ما بيمشيش. الموافقة مش إعداد ومش بتتحفظ: كل تشغيل بيسأل تاني.
        """
        if not subtitles or not os.path.isfile(subtitles):
            raise EnginesProblem("engines_need_file", str(subtitles or ""))
        options = {"languages": [{"tag": language}], "format": fmt}
        provider = self.online_provider()
        if provider:
            if consent is None or not consent(provider, language):
                raise ConsentRefused(provider)
            options["provider"] = provider
            options["online_consent"] = True
        return self._run(DUB, {"subtitles": subtitles}, options, out_dir, progress, cancel)

    def convert(self, path, target_format, out_dir, intent="video",
                progress=None, cancel=None):
        """تحويل ملف: عملية `convert` بتاعة محرك التنسيقات."""
        if not path or not os.path.isfile(path):
            raise EnginesProblem("engines_need_file", str(path or ""))
        options = {"intent": intent, "target_format": target_format}
        return self._run(CONVERT, {"media": path}, options, out_dir, progress, cancel)

    # ---- التشغيل ----
    def _run(self, operation, inputs, options, out_dir, progress, cancel):
        layer = self.layer()
        self.discover()
        link = self.link()
        out_dir = out_dir or brand.data_dir()
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as error:
            raise EnginesProblem("engines_state_failed", str(error))
        request = layer.request(operation=operation, inputs=dict(inputs),
                                options=dict(options), output_base=out_dir)
        try:
            plan = link.route(request)
        except layer.route_refused as refusal:
            raise EnginesProblem(self.key_for(getattr(refusal, "code", "")),
                                 getattr(refusal, "sentence", "") or str(refusal))
        except layer.error as error:
            raise EnginesProblem(self.key_for(getattr(error, "code", "")), str(error))
        report = None
        if progress is not None:
            def report(event):
                percent, stage = _stage(event)
                progress(percent, stage)
        try:
            outcome = link.run(plan, progress=report, cancel=cancel)
        except layer.error as error:
            raise EnginesProblem(self.key_for(getattr(error, "code", "")), str(error))
        return self._result(link, outcome)

    def _result(self, link, outcome):
        files = [output.path for output in outcome.outputs if output.path]
        status = str(outcome.status)
        if status == "cancelled":
            key, params = "engines_cancelled", ()
        elif not outcome.verified:
            key, params = "engines_finished_unverified", (len(files),)
        elif not outcome.conforming:
            key, params = "engines_finished_not_conforming", (len(files),)
        else:
            key, params = "engines_finished", (len(files),)
        return Result(status=status, files=files, key=key, params=params,
                      detail=link.outcome_sentence(outcome),
                      verified=outcome.verified, conforming=outcome.conforming,
                      engine_id=getattr(outcome, "engine_id", ""),
                      workspace=getattr(outcome, "workspace", ""))

    @staticmethod
    def key_for(code):
        return PROBLEM_KEYS.get(str(code or ""), "engines_failed")


class _Layer(object):
    """أسماء الطبقة في مكان واحد، عشان الاختبار يقدر يحط بديلها."""

    def __init__(self, brand_module, errors_module, link_module, model_module,
                 router_module):
        self.brand = brand_module.Brand
        self.engine_link = link_module.EngineLink
        self.request = router_module.Request
        self.route_refused = router_module.RouteRefused
        self.error = errors_module.EngineLinkError
        self.quantity = model_module.Quantity
