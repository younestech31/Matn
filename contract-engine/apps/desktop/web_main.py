#!/usr/bin/env python3
"""Native PySide6 desktop window hosting Matn's HTML/CSS/JS shell over QWebChannel.

Enforces strict QWebEnginePage isolation via web_policy:
  - Only loads the exact resolved local HTML bundle (blocks external URLs & other files).
  - Blocks popups/new windows and denies all browser feature permissions.
  - Disables remote access from local content, insecure content, and plugins.

Usage (requires PySide6 + PySide6-Addons + requirements.txt installed locally):
    python contract-engine/apps/desktop/web_main.py
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys

from PySide6.QtCore import QFile, QIODevice, QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_ROOT = HERE.parents[1]
REPO_ROOT = HERE.parents[2]
_MEIPASS = pathlib.Path(getattr(sys, "_MEIPASS", ENGINE_ROOT))
_MONO_WEB_DIST = REPO_ROOT / "web" / "dist" / "index.html"
_PKG_WEB_DIST = ENGINE_ROOT / "desktop_runtime" / "web" / "dist" / "index.html"
_FROZEN_WEB_DIST = _MEIPASS / "desktop_runtime" / "web" / "dist" / "index.html"
ROOT = REPO_ROOT if _MONO_WEB_DIST.is_file() or not _PKG_WEB_DIST.is_file() else ENGINE_ROOT
if getattr(sys, "frozen", False) and _FROZEN_WEB_DIST.is_file():
    WEB_DIST = _FROZEN_WEB_DIST
elif _MONO_WEB_DIST.is_file() or not _PKG_WEB_DIST.is_file():
    WEB_DIST = _MONO_WEB_DIST
else:
    WEB_DIST = _PKG_WEB_DIST


def default_data_dir() -> pathlib.Path:
    if not getattr(sys, "frozen", False):
        return ROOT / "data" / "ce"
    if sys.platform.startswith("win"):
        base = pathlib.Path(os.environ.get("LOCALAPPDATA") or (pathlib.Path.home() / "AppData" / "Local"))
        return base / "Matn" / "OfficeData"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "Matn" / "OfficeData"
    base = pathlib.Path(os.environ.get("XDG_DATA_HOME") or (pathlib.Path.home() / ".local" / "share"))
    return base / "contract-engine"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from web_bridge import QtCEBridge  # noqa: E402
from web_policy import (  # noqa: E402
    apply_web_settings,
    connect_permission_denial,
    is_allowed_navigation_url,
    should_allow_popup,
)


def _qwebchannel_script() -> QWebEngineScript:
    script = QWebEngineScript()
    script.setName("qwebchannel")
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    script.setRunsOnSubFrames(False)
    qfile = QFile(":/qtwebchannel/qwebchannel.js")
    if qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        script.setSourceCode(bytes(qfile.readAll()).decode("utf-8"))
        qfile.close()
    return script


class MatnWebEnginePage(QWebEnginePage):
    """Restricted QWebEnginePage dedicated strictly to Matn's local desktop shell."""

    def __init__(self, trusted_html: pathlib.Path, parent=None) -> None:
        super().__init__(parent)
        self._trusted_html = pathlib.Path(trusted_html).resolve()
        apply_web_settings(self.settings(), QWebEngineSettings.WebAttribute)
        self._permission_guard = connect_permission_denial(
            self,
            denied_policy=QWebEnginePage.PermissionPolicy.PermissionDeniedByUser,
        )

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:  # noqa: N802
        if not is_main_frame:
            return False
        return is_allowed_navigation_url(url.toString(), self._trusted_html)

    def createWindow(self, _win_type):  # noqa: N802
        return None if not should_allow_popup() else super().createWindow(_win_type)


class MatnWebWindow(QMainWindow):
    def __init__(self, data_dir: pathlib.Path, html_path: pathlib.Path) -> None:
        super().__init__()
        self.setWindowTitle("مَتْن — محرّر العقود")
        self.resize(1380, 860)

        resolved_html = pathlib.Path(html_path).resolve()
        self.html_path = resolved_html
        self.data_dir = pathlib.Path(data_dir)

        self.view = QWebEngineView(self)
        self.page = MatnWebEnginePage(resolved_html, self.view)
        self.page.scripts().insert(_qwebchannel_script())
        self.view.setPage(self.page)

        self.channel = QWebChannel(self.page)
        self.bridge = QtCEBridge(self.data_dir, self)
        self.channel.registerObject("ceBridge", self.bridge)
        self.page.setWebChannel(self.channel)

        self.view.load(QUrl.fromLocalFile(str(resolved_html)))
        self.setCentralWidget(self.view)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.bridge.close()
        super().closeEvent(event)


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch Matn desktop UI on contract-engine")
    parser.add_argument("--data-dir", default=str(default_data_dir()))
    parser.add_argument("--html", default=str(WEB_DIST))
    args = parser.parse_args()

    html_path = pathlib.Path(args.html)
    if not html_path.is_file():
        print(f"UI bundle missing: {html_path}. Run: python3 web/build_web.py", file=sys.stderr)
        return 1

    app = QApplication(sys.argv)
    win = MatnWebWindow(pathlib.Path(args.data_dir), html_path)
    app.aboutToQuit.connect(win.bridge.close)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
