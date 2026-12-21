"""PySide6 QWebChannel adapter exposing Matn's BridgeDispatcher with zero HTTP server.

Uses a dedicated single-thread worker (SerialBridgeWorker) so:
  - SQLite/Engine connections stay strictly thread-local.
  - Heavy DOCX/backup/restore calls do not freeze the Qt UI thread when called
    via ``invokeAsync(request_id, raw_json)`` + ``responseReady`` signal.
  - ``invoke(raw_json)`` remains available for synchronous compatibility.
"""
from __future__ import annotations

import pathlib
import sys

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, Signal, Slot

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_ROOT = pathlib.Path(__file__).resolve().parents[2]
REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_MEIPASS = pathlib.Path(getattr(sys, "_MEIPASS", ENGINE_ROOT))
_FROZEN_SERVER = _MEIPASS / "desktop_runtime" / "server"
_MONO_SERVER = REPO_ROOT / "server"
_PKG_SERVER = ENGINE_ROOT / "desktop_runtime" / "server"
if getattr(sys, "frozen", False) and (_FROZEN_SERVER / "ce_bridge.py").is_file():
    SERVER_DIR = _FROZEN_SERVER
elif (_MONO_SERVER / "ce_bridge.py").is_file():
    SERVER_DIR = _MONO_SERVER
else:
    SERVER_DIR = _PKG_SERVER
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from bridge_worker import SerialBridgeWorker  # noqa: E402
from ce_bridge import (  # noqa: E402
    ERROR_INTERNAL,
    ERROR_INVALID_REQUEST,
    BridgeDispatcher,
    error_envelope,
    parse_and_validate_request,
)


class QtCEBridge(QObject):
    """Exposed to JavaScript as ``channel.objects.ceBridge``."""

    responseReady = Signal(str, str)

    def __init__(self, data_dir: pathlib.Path | str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._data_dir = pathlib.Path(data_dir)
        self._worker = SerialBridgeWorker(
            factory=lambda: BridgeDispatcher(self._data_dir),
            parse_request=parse_and_validate_request,
            error_envelope=error_envelope,
            error_codes={
                "invalid_request": ERROR_INVALID_REQUEST,
                "internal": ERROR_INTERNAL,
            },
        )

    @Slot(str, str)
    def invokeAsync(self, request_id: str, raw_json: str) -> None:  # noqa: N802
        req_id = str(request_id or "")
        self._worker.submit_once(
            req_id,
            raw_json,
            lambda payload: QMetaObject.invokeMethod(
                self,
                "_emitAsyncResponse",
                Qt.ConnectionType.QueuedConnection,
                Q_ARG(str, req_id),
                Q_ARG(str, payload),
            ),
        )

    @Slot(str, result=str)
    def pollAsyncResponse(self, request_id: str) -> str:  # noqa: N802
        return self._worker.get_async_result(request_id)

    @Slot(str, str)
    def _emitAsyncResponse(self, request_id: str, payload: str) -> None:  # noqa: N802
        self.responseReady.emit(request_id, payload)

    @Slot(str, result=str)
    def invoke(self, raw_json: str) -> str:
        return self._worker.call_sync(raw_json)

    def close(self) -> None:
        self._worker.close()
