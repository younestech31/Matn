# -*- mode: python ; coding: utf-8 -*-
# ruff: noqa: F821
"""PyInstaller specification for Matn standalone desktop runtime.

Bundles:
  - Python contract-engine core & migrations
  - The official DOCX template library (assets/templates/matn/ + manifest_matn.json)
  - Self-contained React default web/dist/react-shell.html + Vanilla fallback web/dist/index.html and bridge dispatcher runtime
  - PySide6 QtCore / QtWebChannel / QtWebEngineWidgets runtime
Does NOT bundle study/ or matn-comparison/.

Footprint policy (see installer/bundle_trim.py): unused Qt module hooks are
suppressed via `excludes`, and debug-only WebEngine resources, non-product
locale packs and the QML import tree are trimmed from the TOC after Analysis.
Runtime link dependencies (Qt6Quick/Qt6Qml/Qt6PrintSupport DLLs, ...) are
collected through binary dependency analysis and are never touched here.
"""
from __future__ import annotations

import pathlib
import sys

SPEC_DIR = pathlib.Path(SPECPATH).resolve()
ENGINE_DIR = SPEC_DIR.parent
REPO_DIR = ENGINE_DIR.parent

if str(SPEC_DIR) not in sys.path:
    sys.path.insert(0, str(SPEC_DIR))

sys.path.insert(0, str(ENGINE_DIR / "core"))

from bundle_trim import trim_toc  # noqa: E402
from ce import library  # noqa: E402

WEB_DIST_DIR = REPO_DIR / "web" / "dist"
if not (WEB_DIST_DIR / "index.html").is_file():
    WEB_DIST_DIR = ENGINE_DIR / "desktop_runtime" / "web" / "dist"
WEB_DIST = WEB_DIST_DIR / "index.html"
REACT_WEB_DIST = WEB_DIST_DIR / "react-shell.html"
if not WEB_DIST.is_file():
    raise SystemExit(f"matn_desktop.spec: Vanilla fallback shell is missing: {WEB_DIST}")
if not REACT_WEB_DIST.is_file():
    raise SystemExit(
        "matn_desktop.spec: React production shell is missing. "
        "Run npm run build before packaging."
    )

SERVER_DIR = REPO_DIR / "server"
if not (SERVER_DIR / "ce_bridge.py").is_file():
    SERVER_DIR = ENGINE_DIR / "desktop_runtime" / "server"

# مكتبة القوالب الرسمية إلزامية: لا تجميع إن نقص ملف من الـ17 أو خالف بصمته.
MATN_TEMPLATES_DIR = ENGINE_DIR / "assets" / "templates" / "matn"
MATN_MANIFEST = MATN_TEMPLATES_DIR.parent / library.MANIFEST_NAME
template_check = library.check_library(MATN_TEMPLATES_DIR)
if not template_check["complete"]:
    raise SystemExit(
        "matn_desktop.spec: مكتبة القوالب الرسمية غير مكتملة أو لا تطابق "
        f"manifest_matn.json: {template_check['problems']}"
    )

datas = [
    (str(ENGINE_DIR / "core" / "ce" / "migrations"), "ce/migrations"),
    (str(MATN_TEMPLATES_DIR), "assets/templates/matn"),
    (str(MATN_MANIFEST), "assets/templates"),
    # React is the default UI; the Vanilla shell remains available for rollback.
    (str(REACT_WEB_DIST), "desktop_runtime/web/dist"),
    (str(WEB_DIST), "desktop_runtime/web/dist"),
    (str(SERVER_DIR / "ce_bridge.py"), "desktop_runtime/server"),
    (str(SERVER_DIR / "ce_methods.json"), "desktop_runtime/server"),
]

hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "cryptography",
    "fpdf",
    "arabic_reshaper",
    "bidi",
]

# وحدات لا تستخدمها واجهة مَتْن (widgets + QWebEngineView + QWebChannel).
# القاعدة الأولى والأهم: QtWebEngineCore/Widgets يستورد Qt6Quick وQt6Qml
# وQt6QuickWidgets على Windows، فيقود خطافات PyInstaller إلى شجرة QML كاملة
# (نحو 2,600 ملف بين Qt Quick/3D/Charts/Multimedia/Location) وترجمات
# declarative وملفات scenegraph (PyInstaller #6447). الاستبعاد يوقف السلسلة
# عند مصادرها؛ DLLs الفعلية تبقى تلقائيًا عبر تحليل الاعتماديات الثنائية،
# والوحدات المتبقية هنا درع لمستقبل أي استيراد غير مقصود.
excludes = [
    "tkinter",
    "unittest",
    # سلسلة QML: استيراد فعلي من روابط QtWebEngine — payload خطافاتها كله غير مطلوب
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuick3D",
    # مكدّسات UI/ميزة تُشحن داخل شجرة QML أو Addons ولا يستوردها المنتج
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtCharts",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtLocation",
    "PySide6.QtTextToSpeech",
    "PySide6.QtSensors",
    "PySide6.QtPositioning",  # geo only: web_policy يرفض إذن الموقع أصلًا
    "PySide6.QtWebEngineQuick",  # المخرج المقصود QWebEngineWidgets فقط
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
]

a = Analysis(
    [str(ENGINE_DIR / "apps" / "desktop" / "web_main.py")],
    pathex=[str(ENGINE_DIR / "core"), str(ENGINE_DIR / "apps" / "desktop"), str(SERVER_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

for group_name, entries in (("datas", a.datas), ("pure", a.pure), ("scripts", a.scripts)):
    for item in entries:
        entry_name = str(item[0]).lower()
        if "matn_license_issuer" in entry_name or entry_name.endswith((".key", ".pem", ".pfx")):
            raise SystemExit(
                f"matn_desktop.spec: forbidden vendor key/issuer asset in {group_name}: {item[0]}"
            )

# سياسة الحجم: قصّ موارد Debug ولغات WebEngine وشجرة QML من TOC قبل التجميع
# (خط الدفاع الثاني؛ الخط الأول excludes أعلاه). لا يُحذف أي DLL هنا.
a.datas, dropped_datas = trim_toc(a.datas)
a.binaries, dropped_binaries = trim_toc(a.binaries)
if dropped_datas or dropped_binaries:
    print("matn_desktop.spec: footprint trim applied:")
    for source, counts in (("data", dropped_datas), ("binary", dropped_binaries)):
        for reason, count in sorted(counts.items()):
            print(f"  - {count} {source} entries dropped ({reason})")

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Matn",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Matn",
)
