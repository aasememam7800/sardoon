# -*- coding: utf-8 -*-
"""تحرير نوافذ الاختبار بعد ما تتقفل.

`close()` بيقفل النافذة بس مش بيحرّرها: الـC++ object بيفضل مسجّل في
QApplication، وكل تست بيسيب وراه نافذة كاملة بأولادها. عدّاد
`app.allWidgets()` بيطلع من 0 لـ4,700 بعد عشرين تست، والتستات اللي بعدهم
بتقعد أبطأ (3.3× في القياس) لأنها بتشتغل والآلاف لسه حيّة.

`deleteLater()` لوحده مش كفاية هنا: الحذف المؤجّل بيتنفّذ لما الـevent loop
يرجع، ومفيش loop شغّال في التشغيل ده - الأداة بتعدّي على processEvents بس،
و`processEvents` مش بيوصّل DeferredDelete. فبنبعته إحنا بعد ما نطلب الحذف.

مش بنستخدم shiboken6.delete مباشرةً لأن الحذف عبر Qt بيمشي على نفس مسار
الأولاد والـthreads اللي Qt بيمشيه في الإغلاق العادي.
"""
try:
    from PySide6 import QtCore
    HAVE_QT = True
except Exception:                 # مش كل جهاز فيه Qt، والملف بيتستورد عادي
    QtCore = None
    HAVE_QT = False


def _stop_the_armed_close(widget):
    """بيوقف مؤقت القفل ويشيل «بيقفل» من ويدجت بيتحرّر.

    الويدجت اللي مش نافذة رئيسية ماعندهوش الحاجات دي، وده طبيعي.
    """
    closing = getattr(widget, "_closing", None)
    stop = getattr(closing, "stop", None)
    if callable(stop):
        try:
            stop()
        except Exception:          # مؤقت اتوقف أو الويدجت اتحرّر
            pass
    if getattr(widget, "_close_pending", None):
        widget._close_pending = False


def destroy(widget):
    """يقفل الويدجت ويحرّره هو وكل أولاده. آمن لو اتقفل أو اتحرّر قبل كده.

    التحرير مش مستخدم بيقفل النافذة. لو النافذة لسه شغالة، `close()` بتوصل
    لـ`_close_app` اللي بيسأل «تقفل والشغل شغال؟» بـ`QMessageBox.question`،
    ومفيش حد يجاوب في تشغيل اختبار: التست بيعلّق للأبد بدل ما يفشل. حصل فعلًا
    على ويندوز في شظية #173، والـstack وقت الإلغاء كان
    `_ask_quit -> _close_app -> closeEvent -> _callCleanup`.

    فبنقول للنافذة إنها بتقف الأول - نفس العلم اللي الخروج العادي بيحطه -
    فتقفل من غير سؤال وتوقف الشغل بنفس المسار.

    والقفل المستني بيتوقف كمان. `close()` بيسيب `_close_pending` مرفوع ومؤقت
    `_closing` شغال لما الشغل لسه شغال: النافذة بتتقفل، و`deleteLater` بيمشي،
    والمؤقت بيفضل حيّ يكتب في `events.session_dir()` - اللي بتبقى جلسة التست
    اللي بعده. ده اللي كتب `close.forced` بتاع حالة في مجلد حالة تانية.
    """
    if not HAVE_QT:                   # مفيش Qt يعني مفيش ويدجت يتحرّر
        return
    if getattr(widget, "_standing_down", None) is False:
        widget._standing_down = True
    _stop_the_armed_close(widget)
    try:
        widget.close()
    except RuntimeError:            # الـC++ object اتحرّر خلاص
        return
    # بعد close() كمان: نافذة كان فيها شغل لسه بيدخل مسار «بيقفل» من جديد
    # ويبدأ المؤقت تاني، فالمكانين الاتنين لازم يتنضفوا.
    _stop_the_armed_close(widget)
    widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
