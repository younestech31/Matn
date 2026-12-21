"""Pure-Python tests for Matn's typed bridge contract, QWebEngine policy, and async worker.

Runs without PySide6 installed so every environment verifies:
  1. API version, stable error codes, payload size limits, and strict request validation.
  2. Strict local-only navigation allowlist and popup/permission denial in web_policy.
  3. Single-thread sequential execution and clean shutdown in SerialBridgeWorker.
  4. Parity between BridgeDispatcher responses and SerialBridgeWorker JSON envelopes.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER_DIR = ROOT / "server"
DESKTOP_DIR = ROOT / "contract-engine" / "apps" / "desktop"
for p in (str(SERVER_DIR), str(DESKTOP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import ce_bridge  # noqa: E402
from bridge_worker import SerialBridgeWorker  # noqa: E402
import web_policy  # noqa: E402


class BridgeContractTest(unittest.TestCase):
    def test_request_validation_enforces_types_and_size_limits(self) -> None:
        method, params, req_id = ce_bridge.parse_and_validate_request(
            json.dumps({"id": "r1", "method": " meta ", "params": {"a": 1}})
        )
        self.assertEqual(method, "meta")
        self.assertEqual(params, {"a": 1})
        self.assertEqual(req_id, "r1")

        # None params normalize to {}
        method, params, _ = ce_bridge.parse_and_validate_request(json.dumps({"method": "meta"}))
        self.assertEqual(method, "meta")
        self.assertEqual(params, {})

        with self.assertRaises(ce_bridge.RequestValidationError) as ctx:
            ce_bridge.parse_and_validate_request("{not-json")
        self.assertEqual(ctx.exception.code, ce_bridge.ERROR_INVALID_REQUEST)

        with self.assertRaises(ce_bridge.RequestValidationError) as ctx:
            ce_bridge.parse_and_validate_request(json.dumps(["meta"]))
        self.assertEqual(ctx.exception.code, ce_bridge.ERROR_INVALID_REQUEST)

        with self.assertRaises(ce_bridge.RequestValidationError) as ctx:
            ce_bridge.parse_and_validate_request(json.dumps({"method": "", "params": {}}))
        self.assertEqual(ctx.exception.code, ce_bridge.ERROR_INVALID_REQUEST)

        with self.assertRaises(ce_bridge.RequestValidationError) as ctx:
            ce_bridge.parse_and_validate_request(json.dumps({"method": "meta", "params": [1, 2]}))
        self.assertEqual(ctx.exception.code, ce_bridge.ERROR_INVALID_PARAMS)

        with self.assertRaises(ce_bridge.RequestValidationError) as ctx:
            ce_bridge.parse_and_validate_request("x" * 64, max_bytes=32)
        self.assertEqual(ctx.exception.code, ce_bridge.ERROR_PAYLOAD_TOO_LARGE)

    def test_dispatcher_returns_api_version_and_stable_error_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dispatcher = ce_bridge.BridgeDispatcher(pathlib.Path(td) / "office")
            try:
                meta = dispatcher.dispatch("meta", {})
                self.assertTrue(meta["ok"])
                self.assertEqual(meta["api_version"], ce_bridge.API_VERSION)
                self.assertEqual(meta["result"]["contract"]["api_version"], ce_bridge.API_VERSION)
                self.assertEqual(meta["result"]["contract"]["methods_count"], len(ce_bridge.ALLOWED_CE_METHODS))

                unknown = dispatcher.dispatch("non_existent_op", {})
                self.assertFalse(unknown["ok"])
                self.assertEqual(unknown["api_version"], ce_bridge.API_VERSION)
                self.assertEqual(unknown["code"], ce_bridge.ERROR_UNKNOWN_METHOD)

                bad_params = dispatcher.dispatch("tafqeet", {"unexpected": "x"})
                self.assertFalse(bad_params["ok"])
                self.assertEqual(bad_params["code"], ce_bridge.ERROR_INVALID_PARAMS)

                not_dict = dispatcher.dispatch("meta", ["bad"])  # type: ignore[arg-type]
                self.assertFalse(not_dict["ok"])
                self.assertEqual(not_dict["code"], ce_bridge.ERROR_INVALID_PARAMS)

                engine_err = dispatcher.dispatch("tafqeet", {"kind": "year", "value": "not-a-date"})
                self.assertFalse(engine_err["ok"])
                self.assertEqual(engine_err["code"], ce_bridge.ERROR_ENGINE_ERROR)
            finally:
                dispatcher.close()


class WebEnginePolicyTest(unittest.TestCase):
    def test_navigation_allowlist_permits_only_exact_trusted_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td).resolve()
            trusted = base / "web" / "dist" / "index.html"
            sibling = base / "web" / "dist" / "other.html"
            trusted.parent.mkdir(parents=True)
            trusted.write_text("<html></html>", encoding="utf-8")
            sibling.write_text("<html></html>", encoding="utf-8")

            self.assertTrue(web_policy.is_allowed_navigation_url(trusted.as_uri(), trusted))
            self.assertTrue(web_policy.is_allowed_navigation_url(trusted.as_uri() + "#settings", trusted))
            self.assertTrue(web_policy.is_allowed_navigation_url("about:blank", trusted))

            blocked = [
                "",
                "https://example.com/",
                "http://127.0.0.1:3000/",
                "javascript:alert(1)",
                "data:text/html,<h1>x</h1>",
                "ftp://example.com/file",
                "file://evil.example/share/index.html",
                sibling.as_uri(),
                trusted.as_uri() + "?foo=bar",
                f"file://{trusted.parent}/../dist/index.html",
            ]
            for url in blocked:
                self.assertFalse(web_policy.is_allowed_navigation_url(url, trusted), f"Should block: {url}")

            self.assertFalse(web_policy.should_allow_popup())
            self.assertFalse(web_policy.should_grant_permission())

    def test_connect_permission_denial_wires_modern_and_legacy_qt_signals(self) -> None:
        class FakeSignal:
            def __init__(self) -> None:
                self.slots: list = []

            def connect(self, fn) -> None:
                self.slots.append(fn)

            def emit(self, *args) -> None:
                for fn in self.slots:
                    fn(*args)

        class FakePermission:
            def __init__(self) -> None:
                self.denied = False
                self.granted = False

            def deny(self) -> None:
                self.denied = True

            def grant(self) -> None:
                self.granted = True

        # Qt 6.8+ modern permissionRequested signal
        class ModernPage:
            def __init__(self) -> None:
                self.permissionRequested = FakeSignal()

        modern = ModernPage()
        self.assertEqual(web_policy.connect_permission_denial(modern), "permissionRequested")
        perm = FakePermission()
        modern.permissionRequested.emit(perm)
        self.assertTrue(perm.denied)
        self.assertFalse(perm.granted)

        # Qt 6.6-6.7 legacy featurePermissionRequested signal
        class LegacyPage:
            def __init__(self) -> None:
                self.featurePermissionRequested = FakeSignal()
                self.decisions: list[tuple] = []

            def setFeaturePermission(self, origin, feature, policy) -> None:  # noqa: N802
                self.decisions.append((origin, feature, policy))

        legacy = LegacyPage()
        self.assertEqual(
            web_policy.connect_permission_denial(legacy, denied_policy="DENIED"),
            "featurePermissionRequested",
        )
        legacy.featurePermissionRequested.emit("file:///app", "camera")
        self.assertEqual(legacy.decisions, [("file:///app", "camera", "DENIED")])

    def test_apply_web_settings_disables_all_supported_high_risk_flags(self) -> None:
        class FakeEnum:
            LocalContentCanAccessRemoteUrls = "local_remote"
            AllowRunningInsecureContent = "insecure"
            JavascriptCanOpenWindows = "popups"
            PluginsEnabled = "plugins"

        class FakeSettings:
            def __init__(self) -> None:
                self.values: dict[str, bool] = {}

            def setAttribute(self, attr: str, value: bool) -> None:  # noqa: N802
                self.values[attr] = value

        settings = FakeSettings()
        applied = web_policy.apply_web_settings(settings, FakeEnum)
        self.assertEqual(
            applied,
            [
                "LocalContentCanAccessRemoteUrls",
                "AllowRunningInsecureContent",
                "JavascriptCanOpenWindows",
                "PluginsEnabled",
            ],
        )
        self.assertTrue(all(val is False for val in settings.values.values()))


class SerialBridgeWorkerTest(unittest.TestCase):
    def test_submit_once_deduplicates_delayed_mutating_request(self) -> None:
        executions = {"count": 0}

        class FakeDispatcher:
            def __init__(self) -> None:
                pass

            def dispatch(self, method: str, params: dict) -> dict:
                executions["count"] += 1
                time.sleep(0.15)
                return {"ok": True, "api_version": ce_bridge.API_VERSION, "result": params}

            def close(self) -> None:
                pass

        worker = SerialBridgeWorker(
            factory=FakeDispatcher,
            parse_request=ce_bridge.parse_and_validate_request,
            error_envelope=ce_bridge.error_envelope,
            error_codes={
                "invalid_request": ce_bridge.ERROR_INVALID_REQUEST,
                "internal": ce_bridge.ERROR_INTERNAL,
            },
        )
        try:
            results: list[str] = []
            done = threading.Event()

            def collect(payload: str) -> None:
                results.append(payload)
                if len(results) == 2:
                    done.set()

            raw = json.dumps({"id": "mutate-1", "method": "echo", "params": {"n": 1}})
            worker.submit_once("mutate-1", raw, collect)
            worker.submit_once("mutate-1", raw, collect)

            self.assertTrue(done.wait(timeout=5.0))
            self.assertEqual(executions["count"], 1)
            self.assertEqual(results[0], results[1])
            self.assertEqual(json.loads(results[0])["result"], {"n": 1})
            self.assertEqual(
                json.loads(worker.get_async_result("mutate-1"))["result"],
                {"n": 1},
            )

            cached_callbacks = 0

            def cached_collect(_payload: str) -> None:
                nonlocal cached_callbacks
                cached_callbacks += 1

            worker.submit_once("mutate-1", raw, cached_collect)
            self.assertEqual(cached_callbacks, 1)
            self.assertEqual(executions["count"], 1)
        finally:
            worker.close()

    def test_worker_runs_sequentially_on_single_background_thread_and_matches_contract(self) -> None:
        seen_threads: set[int | None] = set()
        caller_thread = threading.get_ident()
        closed_flag = {"closed": False}

        class FakeDispatcher:
            def __init__(self) -> None:
                seen_threads.add(threading.get_ident())

            def dispatch(self, method: str, params: dict) -> dict:
                seen_threads.add(threading.get_ident())
                if method == "echo":
                    return {"ok": True, "api_version": ce_bridge.API_VERSION, "result": params}
                return ce_bridge.error_envelope(ce_bridge.ERROR_UNKNOWN_METHOD, f"unknown: {method}")

            def close(self) -> None:
                seen_threads.add(threading.get_ident())
                closed_flag["closed"] = True

        worker = SerialBridgeWorker(
            factory=FakeDispatcher,
            parse_request=ce_bridge.parse_and_validate_request,
            error_envelope=ce_bridge.error_envelope,
            error_codes={
                "invalid_request": ce_bridge.ERROR_INVALID_REQUEST,
                "internal": ce_bridge.ERROR_INTERNAL,
            },
        )
        try:
            results: list[tuple[str, dict]] = []
            done = threading.Event()

            def collect(req_id: str):
                def _cb(raw: str) -> None:
                    results.append((req_id, json.loads(raw)))
                    if len(results) == 3:
                        done.set()
                return _cb

            worker.submit(json.dumps({"id": "1", "method": "echo", "params": {"n": 1}}), collect("1"))
            worker.submit(json.dumps({"id": "2", "method": "bad", "params": {}}), collect("2"))
            worker.submit("{broken-json", collect("3"))
            self.assertTrue(done.wait(timeout=5.0))

            self.assertEqual([r[0] for r in results], ["1", "2", "3"])
            self.assertTrue(results[0][1]["ok"])
            self.assertEqual(results[0][1]["result"], {"n": 1})
            self.assertEqual(results[1][1]["code"], ce_bridge.ERROR_UNKNOWN_METHOD)
            self.assertEqual(results[2][1]["code"], ce_bridge.ERROR_INVALID_REQUEST)

            sync_resp = json.loads(worker.call_sync(json.dumps({"id": "4", "method": "echo", "params": {"ok": True}})))
            self.assertEqual(sync_resp["id"], "4")
            self.assertEqual(sync_resp["result"], {"ok": True})
        finally:
            worker.close()

        self.assertTrue(closed_flag["closed"])
        self.assertEqual(len(seen_threads), 1)
        self.assertNotIn(caller_thread, seen_threads)


if __name__ == "__main__":
    unittest.main()
