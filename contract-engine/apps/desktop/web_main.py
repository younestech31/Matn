#!/usr/bin/env python3
"""Native PySide6 desktop window hosting Matn's HTML/CSS/JS shell over QWebChannel.

Usage (requires PySide6 + PySide6-WebEngine + requirements.txt installed locally):
    python contract-engine/apps/desktop/web_main.py
"""
from __future__ import annotations

import argparse
import pathlib
import sys

from PySide6.QtCore import QFile, QIODevice, QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_ROOT = HERE.parents[1]
REPO_ROOT = HERE.parents[2]
_MONO_WEB_DIST = REPO_ROOT / "web" / "dist" / "index.html"
_PKG_WEB_DIST = ENGINE_ROOT / "desktop_runtime" / "web" / "dist" / "index.html"
ROOT = REPO_ROOT if _MONO_WEB_DIST.is_file() or not _PKG_WEB_DIST.is_file() else ENGINE_ROOT
WEB_DIST = _MONO_WEB_DIST if _MONO_WEB_DIST.is_file() or not _PKG_WEB_DIST.is_file() else _PKG_WEB_DIST

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from web_bridge import QtCEBridge  # noqa: E402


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


class MatnWebWindow(QMainWindow):
    def __init__(self, data_dir: pathlib.Path, html_path: pathlib.Path) -> None:
        super().__init__()
        self.setWindowTitle("مَتْن — محرّر العقود")
        self.resize(1380, 860)

        self.view = QWebEngineView(self)
        self.page = QWebEnginePage(self.view)
        self.page.scripts().insert(_qwebchannel_script())
        self.view.setPage(self.page)

        self.channel = QWebChannel(self.page)
        self.bridge = QtCEBridge(data_dir, self)
        self.channel.registerObject("ceBridge", self.bridge)
        self.page.setWebChannel(self.channel)

        self.view.load(QUrl.fromLocalFile(str(html_path.resolve())))
        self.setCentralWidget(self.view)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.bridge.close()
        super().closeEvent(event)


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch Matn desktop UI on contract-engine")
    parser.add_argument("--data-dir", default=str(ROOT / "data" / "ce"))
    parser.add_argument("--html", default=str(WEB_DIST))
    args = parser.parse_args()

    html_path = pathlib.Path(args.html)
    if not html_path.is_file():
        print(f"UI bundle missing: {html_path}. Run: python3 web/build_web.py", file=sys.stderr)
        return 1

    app = QApplication(sys.argv)
    win = MatnWebWindow(pathlib.Path(args.data_dir), html_path)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
