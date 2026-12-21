# -*- coding: utf-8 -*-
"""قصّ محتوى Qt غير الضروري من جدول TOC الخاص بـ PyInstaller.

تُستدعى من ``installer/matn_desktop.spec`` مباشرة بعد مرحلة ``Analysis``.
القواعد مبرَّرة معماريًا (لا حذف يدوي للملفات بعد البناء):

1. موارد WebEngine ذات اللاحقة ``.debug.`` — نسخ بناء **Debug** فقط بحسب
   توثيق Qt («Debug builds use separate snapshots with the file name
   extension .debug.bin»)، وملف DevTools المخصص للبناء Debug وحده يبلغ نحو
   72 MiB. مَتْن يُبنى Release ولا يفتح أدوات المطوّر أصلًا.
2. حزم لغات WebEngine داخل ``qtwebengine_locales`` — تُبقي لغات المنتج:
   العربية (``ar.pak``) والفرنسية (``fr.pak``)، مع ``en-US.pak`` كاحتياط
   Chromium للغات الأخرى (يسقط تلقائيًا إلى en-US عند غياب حزمة اللغة، وأثر
   اللغة هنا محصور في نصوص Chromium المدمجة كقائمة السياط — واجهة مَتْن
   نفسها تحدّدها حزمة HTML).
3. شجرة استيراد QML كاملة (``PySide6/qml/``) — واجهة مَتْن widgets +
   QWebEngineView ولا تستورد أي وحدة ``QtQml``/``QtQuick``. المكتبات التي
   تُجمع هنا (Qt Quick وQt 3D وQt Charts وQt Multimedia وQt Location...)
   أقسام QML داخل الشجرة لا يستخدمها المنتج. روابط DLL الفعلية — مثل
   ``Qt6Quick.dll`` و``Qt6Qml.dll`` و``Qt6QuickWidgets.dll`` التي يستوردها
   ``Qt6WebEngineCore.dll`` — تبقى في الحزمة تلقائيًا عبر تحليل الاعتماديات
   الثنائية؛ القصّ يمسّ بيانات Python فقط.

الوحدات في ``excludes`` داخل الـ spec تمنع خطافات PyInstaller من توليد هذه
البيانات أصلًا (خط الدفاع الأول)، والقصّ هنا خط دفاع ثانٍ يثبّت السياسة
عند تغيّر الخطافات، ويُختبر بـ ``tests/test_bundle_trim.py`` ويُفرض فعليًا
على الحزمة الجاهزة في خطوة «Report Windows build footprint» بالـ CI.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

#: لغات المنتج + احتياط Chromium. أي لغة جديدة تُضاف هنا فقط.
WEBENGINE_LOCALES_KEEP = frozenset({"ar.pak", "fr.pak", "en-US.pak"})

_QT_PREFIX = "PySide6/"


def trim_reason(dest: str) -> str | None:
    """سبب قصّ عنصر TOC، أو ``None`` إن كان العنصر مطلوبًا في الحزمة.

    ``dest`` هو المسار الوجهة داخل الحزمة (أول عنصر في سجل TOC)؛ تُطبَّق
    القواعد على الملفات القادمة من حزمة PySide6 فقط حتى لا تمسّ بيانات مَتْن
    (``desktop_runtime/`` و``ce/migrations/`` و``assets/templates/``).
    """
    path = str(dest or "").replace("\\", "/")
    if not path.startswith(_QT_PREFIX):
        return None
    name = path.rsplit("/", 1)[-1]
    if "/resources/" in path and ".debug." in name:
        return "webengine-debug-resource"
    if "/qtwebengine_locales/" in path and name not in WEBENGINE_LOCALES_KEEP:
        return "webengine-locale"
    if "/qml/" in path:
        return "qml-import-tree"
    return None


def trim_toc(entries: Iterable[tuple]) -> tuple[list, dict[str, int]]:
    """يفصل بيانات политика القصّ عن جدول TOC.

    يعيد ``(المحتفَظ به، عدد مقطوع لكل سبب)`` مع الحفاظ على ترتيب العناصر
    وشكل السجلات كما هي (قوائم ثلاثية ``dest/src/typecode``).
    """
    kept: list = []
    dropped: Counter[str] = Counter()
    for entry in entries:
        if isinstance(entry, (tuple, list)) and entry:
            dest = entry[0]
        else:
            dest = entry
        reason = trim_reason(dest)
        if reason is None:
            kept.append(entry)
        else:
            dropped[reason] += 1
    return kept, dict(dropped)
