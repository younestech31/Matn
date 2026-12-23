# -*- mode: python ; coding: utf-8 -*-
# ruff: noqa: F821
"""PyInstaller specification for Matn standalone desktop runtime.

Bundles:
  - Python contract-engine core & migrations
  - The official DOCX template library (assets/templates/matn/ + manifest_matn.json)
  - Self-contained web/dist/index.html & bridge dispatcher runtime
  - PySide6 QtCore / QtWebChannel / QtWebEngineWidgets runtime
Does NOT bundle study/ or matn-comparison/.

Footprint policy (see installer/bundle_trim.py): unused Qt module hooks are
suppressed via `excludes`, and debug-only WebEngine resources, non-product
locale packs and the QML import tree are trimmed from the TOC after Analysis.
Runtime link dependencies (Qt6Quick/Qt6Qml/Qt6PrintSupport DLLs, ...) are
collected through binary dependency analysis and are never touched here.
"""
from __future__ import annotations

import os
import pathlib
import sys

SPEC_DIR = pathlib.Path(SPECPATH).resolve()
ENGINE_DIR = SPEC_DIR.parent
REPO_DIR = ENGINE_DIR.parent

if str(SPEC_DIR) not in sys.path:
    sys.path.insert(0, str(SPEC_DIR))

sys.path.insert(0, str(ENGINE_DIR / "core"))

from bundle_trim import trim_toc  # noqa: E402
from ce import library, licensing  # noqa: E402

BUILD_CHANNEL = os.environ.get("MATN_BUILD_CHANNEL", "production").strip().lower() or "production"
if BUILD_CHANNEL not in licensing.BUILD_CHANNELS:
    raise SystemExit(f"matn_desktop.spec: unsupported MATN_BUILD_CHANNEL={BUILD_CHANNEL!r}")

QA_PUBLIC_KEY_B64 = os.environ.get("MATN_QA_PUBLIC_KEY_B64", "").strip()
CHANNEL_BUILD_DIR = ENGINE_DIR / "build" / "generated_channel"
CHANNEL_MODULE_PATH = CHANNEL_BUILD_DIR / "_matn_build_channel.py"
CHANNEL_PATHEX: list[str] = []
CHANNEL_HIDDEN: list[str] = []

if BUILD_CHANNEL == "qa":
    if not QA_PUBLIC_KEY_B64:
        raise SystemExit(
            "matn_desktop.spec: MATN_QA_PUBLIC_KEY_B64 is required when MATN_BUILD_CHANNEL=qa"
        )
    try:
        validated_qa_pub = licensing.validate_public_key_b64(QA_PUBLIC_KEY_B64)
    except ValueError as exc:
        raise SystemExit(f"matn_desktop.spec: invalid MATN_QA_PUBLIC_KEY_B64: {exc}") from exc
    if validated_qa_pub == licensing.DEFAULT_PUBLIC_KEY_B64:
        raise SystemExit("matn_desktop.spec: QA build must use an independent QA public key")
    CHANNEL_BUILD_DIR.mkdir(parents=True, exist_ok=True)
    CHANNEL_MODULE_PATH.write_text(
        '"""Build-time generated channel manifest (never contains private keys)."""\n'
        'BUILD_CHANNEL = "qa"\n'
        f"QA_PUBLIC_KEY_B64 = {validated_qa_pub!r}\n",
        encoding="utf-8",
    )
    CHANNEL_PATHEX.append(str(CHANNEL_BUILD_DIR))
    CHANNEL_HIDDEN.append("_matn_build_channel")
else:
    if QA_PUBLIC_KEY_B64:
        raise SystemExit(
            "matn_desktop.spec: MATN_QA_PUBLIC_KEY_B64 must NOT be set during a production build"
        )
    CHANNEL_MODULE_PATH.unlink(missing_ok=True)

WEB_DIST = REPO_DIR / "web" / "dist" / "index.html"
if not WEB_DIST.is_file():
    WEB_DIST = ENGINE_DIR / "desktop_runtime" / "web" / "dist" / "index.html"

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
    *CHANNEL_HIDDEN,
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
    pathex=[*CHANNEL_PATHEX, str(ENGINE_DIR / "core"), str(ENGINE_DIR / "apps" / "desktop"), str(SERVER_DIR)],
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
