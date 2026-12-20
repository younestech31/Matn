"""Single-thread sequential worker for Matn's BridgeDispatcher.

Ensures:
  1. SQLite/Engine connections are created, used, and closed on ONE dedicated thread.
  2. Heavy operations (DOCX rendering, backups, restore verification) never block
     the Qt UI thread when invoked asynchronously via QWebChannel signals.
"""
from __future__ import annotations

import json
import queue
import threading
from collections.abc import Callable
from typing import Any


class SerialBridgeWorker:
    """Runs all BridgeDispatcher calls sequentially on a single daemon thread."""

    def __init__(
        self,
        factory: Callable[[], Any],
        parse_request: Callable[[str], tuple[str, dict[str, Any], Any]],
        error_envelope: Callable[..., dict[str, Any]],
        *,
        error_codes: dict[str, str],
    ) -> None:
        self._factory = factory
        self._parse_request = parse_request
        self._error_envelope = error_envelope
        self._error_codes = error_codes
        self._tasks: queue.Queue[tuple[str, Callable[[str], None]] | None] = queue.Queue()
        self._closed = False
        self._lock = threading.Lock()
        self._init_error: BaseException | None = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="matn-engine-worker", daemon=True)
        self._thread.start()
        self._ready.wait()
        if self._init_error is not None:
            raise self._init_error

    @property
    def thread_id(self) -> int | None:
        return self._thread.ident

    def _run(self) -> None:
        dispatcher = None
        try:
            dispatcher = self._factory()
        except BaseException as exc:
            self._init_error = exc
            self._ready.set()
            return
        self._ready.set()
        try:
            while True:
                item = self._tasks.get()
                if item is None:
                    break
                raw_json, on_done = item
                response = self._execute(dispatcher, raw_json)
                try:
                    on_done(response)
                except Exception:
                    pass
        finally:
            if dispatcher is not None:
                try:
                    dispatcher.close()
                except Exception:
                    pass

    def _execute(self, dispatcher: Any, raw_json: str) -> str:
        req_id: Any = None
        try:
            method, params, req_id = self._parse_request(raw_json)
            resp = dispatcher.dispatch(method, params)
            if req_id is not None:
                resp["id"] = req_id
        except ValueError as exc:
            code = getattr(exc, "code", self._error_codes["invalid_request"])
            message = getattr(exc, "message", str(exc))
            resp = self._error_envelope(code, message, kind="protocol", req_id=req_id)
        except Exception as exc:
            resp = self._error_envelope(
                self._error_codes["internal"],
                f"خطأ جسر سطح المكتب: {exc}",
                kind="internal",
                req_id=req_id,
            )
        return json.dumps(resp, ensure_ascii=False)

    def submit(self, raw_json: str, on_done: Callable[[str], None]) -> None:
        with self._lock:
            if self._closed:
                env = self._error_envelope(
                    self._error_codes["internal"],
                    "جسر سطح المكتب مغلق",
                    kind="internal",
                )
                on_done(json.dumps(env, ensure_ascii=False))
                return
            self._tasks.put((raw_json, on_done))

    def call_sync(self, raw_json: str, timeout: float = 120.0) -> str:
        done = threading.Event()
        holder: list[str] = []

        def _capture(payload: str) -> None:
            holder.append(payload)
            done.set()

        self.submit(raw_json, _capture)
        if not done.wait(timeout=timeout):
            env = self._error_envelope(
                self._error_codes["internal"],
                "انتهت مهلة تنفيذ العملية",
                kind="internal",
            )
            return json.dumps(env, ensure_ascii=False)
        return holder[0]

    def close(self, timeout: float = 5.0) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._tasks.put(None)
        self._thread.join(timeout=timeout)
