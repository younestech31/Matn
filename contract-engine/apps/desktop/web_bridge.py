"""PySide6 QWebChannel adapter exposing Matn's BridgeDispatcher with zero HTTP server.

Honors ADR-001: offline single-user Qt 6 desktop application — no FastAPI,
no Flask, no open localhost port, no external network access.
"""
from __future__ import annotations

import json
import pathlib
import sys

from PySide6.QtCore import QObject, Slot

ENGINE_ROOT = pathlib.Path(__file__).resolve().parents[2]
REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_MONO_SERVER = REPO_ROOT / "server"
_PKG_SERVER = ENGINE_ROOT / "desktop_runtime" / "server"
SERVER_DIR = _MONO_SERVER if (_MONO_SERVER / "ce_bridge.py").is_file() else _PKG_SERVER
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from ce_bridge import BridgeDispatcher  # noqa: E402


class QtCEBridge(QObject):
    """Exposed to JavaScript as ``channel.objects.ceBridge``."""

    def __init__(self, data_dir: pathlib.Path | str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.dispatcher = BridgeDispatcher(data_dir)

    @Slot(str, result=str)
    def invoke(self, raw_json: str) -> str:
        try:
            req = json.loads(raw_json)
            method = str(req.get("method", ""))
            params = req.get("params") or {}
            resp = self.dispatcher.dispatch(method, params)
        except Exception as exc:
            resp = {"ok": False, "error": f"خطأ جسر سطح المكتب: {exc}"}
        return json.dumps(resp, ensure_ascii=False)

    def close(self) -> None:
        self.dispatcher.close()
