"""Single-thread sequential worker for Matn's BridgeDispatcher.

Ensures:
  1. SQLite/Engine connections are created, used, and closed on ONE dedicated thread.
  2. Heavy operations (DOCX rendering, backups, restore verification) never block
     the Qt UI thread when invoked asynchronously via QWebChannel signals.
"""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
import hashlib
import json
import queue
import threading
import time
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
        max_async_results: int = 256,
        async_result_ttl: float = 300.0,
        close_timeout: float = 30.0,
    ) -> None:
        self._factory = factory
        self._parse_request = parse_request
        self._error_envelope = error_envelope
        self._error_codes = error_codes
        self._max_async_results = max(1, int(max_async_results))
        self._async_result_ttl = max(0.0, float(async_result_ttl))
        self._close_timeout = max(0.1, float(close_timeout))
        self._tasks: queue.Queue[tuple[str, Callable[[str], None]] | None] = queue.Queue()
        self._async_results: OrderedDict[str, tuple[str, float, str]] = OrderedDict()
        self._async_callbacks: dict[str, list[Callable[[str], None]]] = {}
        self._async_hashes: dict[str, str] = {}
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

    def _prune_async_results_locked(self, now: float | None = None) -> None:
        ts = time.monotonic() if now is None else now
        if self._async_result_ttl > 0:
            expired = [
                k for k, (_h, created_at, _payload) in self._async_results.items()
                if ts - created_at > self._async_result_ttl
            ]
            for k in expired:
                self._async_results.pop(k, None)
        while len(self._async_results) > self._max_async_results:
            self._async_results.popitem(last=False)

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
        """Execute an asynchronous request once and share its result by request ID and payload hash."""
        key = str(request_id or "")
        if not key:
            self.submit(raw_json, on_done)
            return

        req_hash = hashlib.sha256(str(raw_json).encode("utf-8", errors="surrogatepass")).hexdigest()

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

            now = time.monotonic()
            self._prune_async_results_locked(now)
            entry = self._async_results.get(key)
            if entry is not None and entry[0] == req_hash:
                self._async_results.move_to_end(key)
                cached = entry[2]
            else:
                if entry is not None:
                    self._async_results.pop(key, None)

                if key in self._async_callbacks:
                    if self._async_hashes.get(key) == req_hash:
                        self._async_callbacks[key].append(on_done)
                        return
                    conflict = self._error_envelope(
                        self._error_codes["invalid_request"],
                        "تعارض معرّف الطلب مع حمولة مختلفة",
                        kind="protocol",
                        req_id=key,
                    )
                    cached = json.dumps(conflict, ensure_ascii=False)
                else:
                    def capture(payload: str) -> None:
                        with self._lock:
                            ts = time.monotonic()
                            self._async_results[key] = (req_hash, ts, payload)
                            self._async_results.move_to_end(key)
                            self._prune_async_results_locked(ts)
                            self._async_hashes.pop(key, None)
                            callbacks = self._async_callbacks.pop(key, [])
                        for callback in callbacks:
                            try:
                                callback(payload)
                            except Exception:
                                pass

                    self._async_hashes[key] = req_hash
                    self._async_callbacks[key] = [on_done]
                    self._tasks.put((raw_json, capture))
                    return

        on_done(cached)

    def get_async_result(self, request_id: str) -> str:
        key = str(request_id or "")
        if not key:
            return ""
        with self._lock:
            self._prune_async_results_locked()
            entry = self._async_results.get(key)
            if entry is None:
                return ""
            self._async_results.move_to_end(key)
            return entry[2]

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

    def close(self, timeout: float | None = None) -> None:
        wait_timeout = self._close_timeout if timeout is None else max(0.0, float(timeout))
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._tasks.put(None)
        self._thread.join(timeout=wait_timeout)
