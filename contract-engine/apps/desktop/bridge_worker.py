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
        self._async_results: dict[str, str] = {}
        self._async_callbacks: dict[str, list[Callable[[str], None]]] = {}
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

    def submit_once(self, request_id: str, raw_json: str, on_done: Callable[[str], None]) -> None:
        """Execute an asynchronous request once and share its result by request ID."""
        key = str(request_id or "")
        if not key:
            self.submit(raw_json, on_done)
            return

        with self._lock:
            if self._closed:
                env = self._error_envelope(
                    self._error_codes["internal"],
                    "جسر سطح المكتب مغلق",
                    kind="internal",
                )
                cached = json.dumps(env, ensure_ascii=False)
                on_done(cached)
                return

            cached = self._async_results.get(key)
            if cached is not None:
                pass
            elif key in self._async_callbacks:
                self._async_callbacks[key].append(on_done)
                return
            else:
                def capture(payload: str) -> None:
                    with self._lock:
                        self._async_results[key] = payload
                        callbacks = self._async_callbacks.pop(key, [])
                    for callback in callbacks:
                        try:
                            callback(payload)
                        except Exception:
                            pass

                self._async_callbacks[key] = [on_done]
                self._tasks.put((raw_json, capture))
                return

        on_done(cached)

    def get_async_result(self, request_id: str) -> str:
        with self._lock:
            return self._async_results.get(str(request_id or ""), "")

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
