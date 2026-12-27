# -*- coding: utf-8 -*-
"""ترجمات Qt الجاهزة: أزرار Yes/No و«OK» و«Cancel» بتتكلم لغة الواجهة.

Qt بيرسم أزرار الحوارات القياسية من ترجماته هو (`qtbase_<lang>.qm` جنب
PySide6). من غير `QTranslator` مفيش ترجمة، فمربع سؤال في واجهة عربية بيطلع
بأزرار إنجليزية - وده أول حاجة الشخص بيقراها في مربع بياخد منه قرار.
"""
import os

from PySide6 import QtCore


def translations_dir():
    return QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath)


def install(app, language):
    """يحط ترجمة Qt للغة، ويشيل اللي قبلها. بيرجّع True لو اتحمّلت.

    الإنجليزي مش محتاج ملف: ده الافتراضي في Qt، فبنجيب المترجمين ونرجع False.
    """
    for translator in getattr(app, "_subflow_translators", []) or []:
        app.removeTranslator(translator)
    app._subflow_translators = []
    language = str(language or "").strip()
    if not language or language.startswith("en"):
        return False
    path = os.path.join(translations_dir(), "qtbase_%s.qm" % language)
    if not os.path.exists(path):
        return False
    translator = QtCore.QTranslator(app)
    if not translator.load(path):
        return False
    app.installTranslator(translator)
    app._subflow_translators = [translator]
    return True
