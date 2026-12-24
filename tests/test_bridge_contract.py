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
            dispatcher = ce_bridge.BridgeDispatcher(
                pathlib.Path(td) / "office", auto_vault=False
            )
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
            self.assertGreaterEqual(worker._close_timeout, 30.0)
        finally:
            worker.close()

    def test_submit_once_bounds_cache_and_rejects_payload_hash_collisions(self) -> None:
        executions = {"count": 0}
        gate = threading.Event()
        started = threading.Event()

        class FakeDispatcher:
            def dispatch(self, method: str, params: dict) -> dict:
                executions["count"] += 1
                if method == "slow":
                    started.set()
                    gate.wait(timeout=2.0)
                return {"ok": True, "api_version": ce_bridge.API_VERSION, "result": {"n": params.get("n")}}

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
            max_async_results=2,
            async_result_ttl=0.12,
        )
        try:
            def run_once(req_id: str, method: str, n: int) -> dict:
                ev = threading.Event()
                holder: list[dict] = []
                raw = json.dumps({"id": req_id, "method": method, "params": {"n": n}})
                worker.submit_once(req_id, raw, lambda p: (holder.append(json.loads(p)), ev.set()))
                self.assertTrue(ev.wait(timeout=5.0))
                return holder[0]

            # 1. LRU eviction: keep r1 alive by touching it before r3 arrives.
            self.assertEqual(run_once("r1", "echo", 1)["result"]["n"], 1)
            self.assertEqual(run_once("r2", "echo", 2)["result"]["n"], 2)
            self.assertTrue(worker.get_async_result("r1"))
            self.assertEqual(run_once("r3", "echo", 3)["result"]["n"], 3)
            self.assertEqual(worker.get_async_result("r2"), "")
            self.assertTrue(worker.get_async_result("r1"))
            self.assertTrue(worker.get_async_result("r3"))

            # 2. Reusing an existing request_id with a different payload re-executes cleanly.
            self.assertEqual(run_once("r1", "echo", 99)["result"]["n"], 99)

            # 3. Conflicting payload for an in-flight request_id rejects immediately without harming the first call.
            slow_done = threading.Event()
            conflict_done = threading.Event()
            slow_out: list[dict] = []
            conflict_out: list[dict] = []
            worker.submit_once(
                "inflight-1",
                json.dumps({"id": "inflight-1", "method": "slow", "params": {"n": 10}}),
                lambda p: (slow_out.append(json.loads(p)), slow_done.set()),
            )
            self.assertTrue(started.wait(timeout=2.0))
            worker.submit_once(
                "inflight-1",
                json.dumps({"id": "inflight-1", "method": "echo", "params": {"n": 20}}),
                lambda p: (conflict_out.append(json.loads(p)), conflict_done.set()),
            )
            self.assertTrue(conflict_done.wait(timeout=2.0))
            self.assertFalse(conflict_out[0]["ok"])
            self.assertEqual(conflict_out[0]["code"], ce_bridge.ERROR_INVALID_REQUEST)
            gate.set()
            self.assertTrue(slow_done.wait(timeout=2.0))
            self.assertTrue(slow_out[0]["ok"])
            self.assertEqual(slow_out[0]["result"]["n"], 10)

            # 4. TTL expiration clears cached entries and permits re-execution.
            time.sleep(0.18)
            self.assertEqual(worker.get_async_result("inflight-1"), "")
            before = executions["count"]
            run_once("r3", "echo", 3)
            self.assertEqual(executions["count"], before + 1)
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


class InstallerAndPackagingPolicyTest(unittest.TestCase):
    def test_linux_and_windows_installers_separate_runtime_from_office_data(self) -> None:
        install_sh = (ROOT / "contract-engine" / "installer" / "install.sh").read_text("utf-8")
        self.assertIn('VENV="$RUNTIME_DIR/venv"', install_sh)
        self.assertNotIn('VENV="$DATA_DIR/venv"', install_sh)

        iss_path = ROOT / "contract-engine" / "installer" / "windows" / "matn.iss"
        iss = iss_path.read_text("utf-8")
        self.assertIn("AppId={{8F64B3A4-2E8C-4D7E-A71F-8D6C3F0E9A11}", iss)
        self.assertIn(r"DefaultDirName={localappdata}\Matn\Program", iss)
        self.assertIn(r'Name: "{localappdata}\Matn\OfficeData"; Flags: uninsneveruninstall', iss)
        self.assertIn(r'Name: "{localappdata}\Matn\License"; Flags: uninsneveruninstall', iss)
        self.assertIn("OutputBaseFilename=Matn-Setup-{#MyAppVersion}", iss)
        self.assertIn("Arabic.isl", iss)
        self.assertIn("DataPreservedNote", iss)
        self.assertNotIn("Matn-QA-" + "Setup-", iss)
        self.assertNotIn("Build" + "Channel", iss)

        spec_path = ROOT / "contract-engine" / "installer" / "matn_desktop.spec"
        spec_src = spec_path.read_text("utf-8")
        compile(spec_src, str(spec_path), "exec")
        self.assertIn("desktop_runtime/web/dist", spec_src)
        self.assertIn("desktop_runtime/server", spec_src)
        self.assertIn("library.check_library", spec_src)
        self.assertIn("matn_license_issuer", spec_src)
        self.assertNotIn("_matn_build" + "_channel", spec_src)
        self.assertNotIn("MATN_BUILD_" + "CHANNEL", spec_src)
        self.assertNotIn("MATN_QA_" + "PUBLIC_KEY_B64", spec_src)

        ps_build = (ROOT / "contract-engine" / "installer" / "windows" / "build_windows.ps1").read_text("utf-8")
        self.assertIn("matn_desktop.spec", ps_build)
        self.assertIn("web\\build_web.py", ps_build)
        self.assertIn("-SignCertPath", ps_build)
        self.assertIn("AllowUnsignedDevBuild", ps_build)
        self.assertIn("signtool verify /pa /all", ps_build)
        self.assertIn("signtool.exe", ps_build)
        self.assertIn("SHA256SUMS.txt", ps_build)
        self.assertIn('Matn-Setup-*.exe', ps_build)
        self.assertNotIn("Matn-QA-" + "Setup-", ps_build)
        self.assertNotIn("Build" + "Channel", ps_build)
        self.assertNotIn("QaPublicKey" + "B64", ps_build)

        legacy_main = (ROOT / "contract-engine" / "apps" / "desktop" / "main.py").read_text("utf-8")
        self.assertIn("MATN_ALLOW_LEGACY_QT", legacy_main)

        ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
        self.assertIn("windows-build:", ci_yml)
        self.assertIn("windows-latest", ci_yml)
        self.assertIn("build_windows.ps1", ci_yml)
        self.assertIn("AllowUnsignedDevBuild", ci_yml)
        self.assertIn("unins000.exe", ci_yml)
        self.assertIn("SHA256SUMS.txt", ci_yml)
        self.assertIn("tags:\n      - 'v*'", ci_yml)
        self.assertIn("LICENSING_ENFORCEMENT_PAUSED", ci_yml)
        self.assertIn("startsWith(github.ref, 'refs/tags/')", ci_yml)
        self.assertNotIn("MATN_QA_" + "LICENSE_PUBLIC_KEY_B64", ci_yml)
        self.assertNotIn("Build" + "Channel", ci_yml)
        self.assertNotIn("Matn-(QA-)?" + "Setup-", ci_yml)

        self.assertTrue((ROOT / "contract-engine" / "tools" / "matn_license_issuer.py").is_file())
        public_dir = ROOT / "public"
        if public_dir.exists():
            self.assertEqual(list(public_dir.rglob("matn-activation-request-*.json")), [])

    def test_web_build_and_package_builder_are_decoupled_from_legacy_src(self) -> None:
        build_web_src = (ROOT / "web" / "build_web.py").read_text("utf-8")
        self.assertNotIn('ROOT / "src"', build_web_src)
        self.assertTrue((ROOT / "web" / "assets" / "base.css").is_file())
        self.assertTrue((ROOT / "web" / "assets" / "icons.js").is_file())
        self.assertTrue((ROOT / "web" / "assets" / "fonts" / "amiri.css").is_file())

        for rel in (
            "web/js/features/drafting.js",
            "web/js/features/linguistics.js",
            "web/js/features/parties.js",
            "web/js/features/models_backup.js",
            "web/js/views/editor_lifecycle.js",
            "web/js/views/editor_workspace.js",
            "web/js/views/editor_events.js",
            "contract-engine/core/ce/services/rendering_service.py",
            "contract-engine/core/ce/services/export_service.py",
            "contract-engine/core/ce/services/post_acte_service.py",
        ):
            self.assertTrue((ROOT / rel).is_file(), f"Missing split module: {rel}")

        self.assertFalse((ROOT / "app").exists())
        self.assertFalse((ROOT / "Matn-Blueprint-AR.pdf").exists())

        bp_src = (ROOT / "contract-engine" / "installer" / "build_package.py").read_text("utf-8")
        self.assertNotIn('"src"', bp_src)


class PathBasedFileIoTest(unittest.TestCase):
    """Path-based file ops (native-dialog flow) + HTTP staging roots policy."""

    def test_attach_and_backup_roundtrip_by_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            dispatcher = ce_bridge.BridgeDispatcher(base / "office", auto_vault=False)
            try:
                depot_id = dispatcher.engine.seed_demo()
                # attach_document by source_path (desktop picked file)
                picked = base / "scan.pdf"
                picked.write_bytes(b"%PDF-1.4 path-based")
                attached = dispatcher.dispatch("attach_document", {
                    "depot_id": depot_id,
                    "label": "شهادة ميلاد البائع",
                    "filename": "scan.pdf",
                    "source_path": str(picked),
                })
                self.assertTrue(attached["ok"], attached)
                # Desktop-picked files are never deleted by the read.
                self.assertTrue(picked.exists())

                # backup_create writes directly to the picked destination.
                dest = base / "out" / "matn-backup.ceb"
                created = dispatcher.dispatch("backup_create", {"dest_path": str(dest)})
                self.assertTrue(created["ok"], created)
                result = created["result"]
                self.assertTrue(result["saved"])
                self.assertEqual(result["abs_path"], str(dest.resolve()))
                self.assertNotIn("content_b64", result)
                self.assertTrue(dest.is_file() and dest.stat().st_size > 0)

                # backup_verify by path against that very file.
                verified = dispatcher.dispatch(
                    "backup_verify", {"source_path": str(dest)}
                )
                self.assertTrue(verified["ok"], verified)

                # markdown_stats is computed in Python.
                stats = dispatcher.dispatch(
                    "markdown_stats",
                    {"markdown": "# بند أول\nنص [المبلغ|amount_letters]\n\n# بند ثانٍ\n[المبلغ]"},
                )
                self.assertTrue(stats["ok"], stats)
                self.assertEqual(stats["result"]["clause_count"], 2)
                self.assertEqual(stats["result"]["variable_count"], 1)

                # save_generated_file to a picked destination.
                saved = dispatcher.dispatch("save_generated_file", {
                    "generated_id": 999999, "dest_path": str(base / "x.docx"),
                })
                self.assertFalse(saved["ok"])  # unknown id -> engine error envelope
            finally:
                dispatcher.close()

    def test_http_roots_restrict_paths_to_staging_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            data_dir = base / "office"
            dispatcher = ce_bridge.BridgeDispatcher(
                data_dir,
                auto_vault=False,
                file_roots=[data_dir / "uploads", data_dir / "downloads"],
            )
            try:
                outside = base / "secret.txt"
                outside.write_text("secret", encoding="utf-8")
                rejected = dispatcher.dispatch(
                    "backup_verify", {"source_path": str(outside)}
                )
                self.assertFalse(rejected["ok"], rejected)
                self.assertIn("المسموحة", rejected["error"])
                # Relative paths are rejected outright.
                relative = dispatcher.dispatch(
                    "backup_verify", {"source_path": "uploads/../secret.txt"}
                )
                self.assertFalse(relative["ok"], relative)

                # Staged dest (no dest_path) lands under downloads/ and is
                # reported as staged_rel for the one-time HTTP download.
                created = dispatcher.dispatch("backup_create", {})
                self.assertTrue(created["ok"], created)
                staged_rel = created["result"]["staged_rel"]
                self.assertTrue(staged_rel.startswith("downloads" + "/"))
                # Wire format is POSIX on every OS (Windows CI regression guard).
                self.assertNotIn("\\", staged_rel)
                self.assertTrue((data_dir / staged_rel).is_file())
            finally:
                dispatcher.close()


if __name__ == "__main__":
    unittest.main()
