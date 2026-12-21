# -*- mode: python ; coding: utf-8 -*-
# ruff: noqa: F821
"""PyInstaller specification for Matn standalone desktop runtime.

Bundles:
  - Python contract-engine core & migrations
  - Self-contained web/dist/index.html & bridge dispatcher runtime
  - PySide6 QtCore / QtWebChannel / QtWebEngineWidgets runtime
Does NOT bundle reference source templates, study/, or matn-comparison/.
"""
from __future__ import annotations

import pathlib

SPEC_DIR = pathlib.Path(SPECPATH).resolve()
ENGINE_DIR = SPEC_DIR.parent
REPO_DIR = ENGINE_DIR.parent

WEB_DIST = REPO_DIR / "web" / "dist" / "index.html"
if not WEB_DIST.is_file():
    WEB_DIST = ENGINE_DIR / "desktop_runtime" / "web" / "dist" / "index.html"

SERVER_DIR = REPO_DIR / "server"
if not (SERVER_DIR / "ce_bridge.py").is_file():
    SERVER_DIR = ENGINE_DIR / "desktop_runtime" / "server"

datas = [
    (str(ENGINE_DIR / "core" / "ce" / "migrations"), "ce/migrations"),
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

a = Analysis(
    [str(ENGINE_DIR / "apps" / "desktop" / "web_main.py")],
    pathex=[str(ENGINE_DIR / "core"), str(ENGINE_DIR / "apps" / "desktop"), str(SERVER_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest"],
    noarchive=False,
)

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
