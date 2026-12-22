"""PySide6 QWebChannel adapter exposing Matn's BridgeDispatcher with zero HTTP server.

Uses a dedicated single-thread worker (SerialBridgeWorker) so:
  - SQLite/Engine connections stay strictly thread-local.
  - Heavy DOCX/backup/restore calls do not freeze the Qt UI thread when called
    via ``invokeAsync(request_id, raw_json)`` + ``responseReady`` signal.
  - ``invoke(raw_json)`` remains available for synchronous compatibility.
"""
from __future__ import annotations

import base64
import binascii
import json
import pathlib
import re
import sys

from PySide6.QtCore import (
    Q_ARG,
    QIODevice,
    QMetaObject,
    QObject,
    QSaveFile,
    QStandardPaths,
    Qt,
    Signal,
    Slot,
)
from PySide6.QtWidgets import QFileDialog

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
        self._parent_window = parent
        self._worker = SerialBridgeWorker(
            factory=lambda: BridgeDispatcher(self._data_dir),
            parse_request=parse_and_validate_request,
            error_envelope=error_envelope,
            error_codes={
                "invalid_request": ERROR_INVALID_REQUEST,
                "internal": ERROR_INTERNAL,
            },
        )

    @staticmethod
    def _safe_download_name(filename: str) -> str:
        """Reduce a suggested export name to a safe, plain filename."""
        candidate = re.split(r"[\\/]", str(filename or ""))[-1]
        candidate = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", candidate).strip(" .")
        if not candidate:
            candidate = "document"
        reserved = {"CON", "PRN", "AUX", "NUL"} | {
            f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
        }
        if candidate.split(".", 1)[0].upper() in reserved:
            candidate = f"_{candidate}"
        if len(candidate) > 180:
            suffix = pathlib.Path(candidate).suffix[:16]
            stem = candidate[:-len(suffix)] if suffix else candidate
            candidate = stem[: 180 - len(suffix)] + suffix
        return candidate

    @staticmethod
    def _download_filter(filename: str) -> str:
        suffix = pathlib.Path(filename).suffix.lower()
        labels = {
            ".docx": "مستند Word (*.docx)",
            ".pdf": "مستند PDF (*.pdf)",
            ".zip": "أرشيف ZIP (*.zip)",
            ".ceb": "نسخة احتياطية مشفّرة (*.ceb)",
            ".json": "ملف JSON (*.json)",
        }
        return f"{labels.get(suffix, 'كل الملفات (*)')};;كل الملفات (*)"

    @Slot(str, str, str, result=str)
    def saveFile(self, filename: str, mime: str, content_b64: str) -> str:  # noqa: N802
        """Open a native Save As dialog and atomically write trusted app export bytes."""
        try:
            encoded = str(content_b64 or "")
            if not encoded:
                raise ValueError("لا توجد بيانات لحفظها")
            payload = base64.b64decode(encoded, validate=True)
            if not payload:
                raise ValueError("الملف الناتج فارغ")

            safe_name = self._safe_download_name(filename)
            downloads = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DownloadLocation
            )
            start_dir = pathlib.Path(downloads) if downloads else pathlib.Path.home()
            if not start_dir.is_dir():
                documents = QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DocumentsLocation
                )
                start_dir = pathlib.Path(documents) if documents else pathlib.Path.home()
            if not start_dir.is_dir():
                start_dir = pathlib.Path.home()
            initial_path = start_dir / safe_name

            target, _selected_filter = QFileDialog.getSaveFileName(
                self._parent_window,
                "حفظ الملف",
                str(initial_path),
                self._download_filter(safe_name),
            )
            if not target:
                return json.dumps(
                    {"ok": True, "saved": False, "canceled": True},
                    ensure_ascii=False,
                )

            output = QSaveFile(target)
            if not output.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString() or "تعذّر فتح الملف للكتابة")
            written = output.write(payload)
            if written != len(payload):
                error = output.errorString() or "لم تُكتب كل بايتات الملف"
                output.cancelWriting()
                raise OSError(error)
            if not output.commit():
                raise OSError(output.errorString() or "تعذّر تثبيت الملف المحفوظ")

            saved_path = pathlib.Path(target).expanduser().resolve()
            return json.dumps(
                {
                    "ok": True,
                    "saved": True,
                    "canceled": False,
                    "filename": saved_path.name,
                    "path": str(saved_path),
                    "bytes": len(payload),
                    "mime": str(mime or "application/octet-stream"),
                },
                ensure_ascii=False,
            )
        except Exception as exc:  # Qt/OS dialog failures must return through QWebChannel
            return json.dumps(
                {"ok": False, "error": str(exc) or "تعذّر حفظ الملف"},
                ensure_ascii=False,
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
