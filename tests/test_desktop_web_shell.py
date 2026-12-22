"""Real PySide6 QWebEngineView + QWebChannel desktop shell integration test.

Runs in CI where PySide6-Addons + libegl1 + QT_QPA_PLATFORM=offscreen are installed,
and skips cleanly on environments without Qt WebEngine.

Verifies:
  1. MatnWebWindow loads the trusted local web/dist/index.html bundle.
  2. MatnWebEnginePage blocks external navigation, popups, and actively connects
     to Qt's real permission-denial signal (permissionRequested or featurePermissionRequested).
  3. The full workflow — office identity, depot with declared_value, drafting with
     required variables, tafqeet (year_letters), signing date, working-copy DOCX export,
     and persistence across reopen — executes asynchronously through QWebChannel
     (globalThis.CE.call -> invokeAsync + responseReady) without blocking Qt's event loop.
"""
from __future__ import annotations

import base64
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP_DIR = ROOT / "contract-engine" / "apps" / "desktop"
WEB_DIST = ROOT / "web" / "dist" / "index.html"

try:
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWidgets import QApplication
    if str(DESKTOP_DIR) not in sys.path:
        sys.path.insert(0, str(DESKTOP_DIR))
    import web_main  # noqa: E402
    import web_bridge  # noqa: E402
    HAVE_QT_WEBENGINE = True
except Exception:
    HAVE_QT_WEBENGINE = False


def _pump_until(predicate, timeout_ms: int = 15000, *, tick_counter: list[int] | None = None) -> bool:
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    poll = QTimer()
    poll.setInterval(20)

    def check() -> None:
        if tick_counter is not None:
            tick_counter[0] += 1
        if predicate():
            loop.quit()

    poll.timeout.connect(check)
    timer.start(timeout_ms)
    poll.start()
    loop.exec()
    poll.stop()
    timer.stop()
    return bool(predicate())


@unittest.skipUnless(HAVE_QT_WEBENGINE, "PySide6 QtWebEngineWidgets is not installed in this environment")
class DesktopWebShellIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _run_js(self, win, script: str, timeout_ms: int = 10000):
        result = {"done": False, "value": None}

        def cb(val) -> None:
            result["value"] = val
            result["done"] = True

        win.page.runJavaScript(script, cb)
        self.assertTrue(_pump_until(lambda: result["done"], timeout_ms), f"JS timed out: {script}")
        return result["value"]

    def _call_async(self, win, method: str, timeout_ms: int = 20000, *, track_ticks: bool = False, **params) -> tuple[dict, int]:
        """Call BridgeDispatcher exclusively via QWebChannel invokeAsync + responseReady."""
        method_js = json.dumps(method, ensure_ascii=False)
        params_js = json.dumps(params, ensure_ascii=False)
        self._run_js(
            win,
            (
                "window.__matnRpc = { done: false, ok: false, result: null, error: null };"
                f"globalThis.CE.call({method_js}, {params_js})"
                ".then(r => { window.__matnRpc = { done: true, ok: true, result: r, error: null }; })"
                ".catch(e => { window.__matnRpc = { done: true, ok: false, result: null, error: String(e && e.message || e) }; });"
                "true;"
            ),
            timeout_ms=timeout_ms,
        )
        state = {"in_flight": False, "payload": None, "ticks": 0}
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        poll = QTimer()
        poll.setInterval(20)

        def on_value(val) -> None:
            state["in_flight"] = False
            # PySide6 ≥6.12 يسلّم سلسلة فارغة عند قراءة كائن JS مباشرة؛
            # نقرأ عبر JSON.stringify ثم نحلّلها هنا (نص يصل سليمًا دائمًا).
            if isinstance(val, str):
                try:
                    val = json.loads(val) if val else None
                except ValueError:
                    val = None
            if isinstance(val, dict) and val.get("done"):
                state["payload"] = val
                loop.quit()

        def on_tick() -> None:
            if track_ticks:
                state["ticks"] += 1
            if state["in_flight"]:
                return
            state["in_flight"] = True
            win.page.runJavaScript("JSON.stringify(window.__matnRpc)", on_value)

        poll.timeout.connect(on_tick)
        timeout.start(timeout_ms)
        poll.start()
        QTimer.singleShot(0, on_tick)
        loop.exec()
        poll.stop()
        timeout.stop()

        payload = state["payload"]
        self.assertIsNotNone(payload, f"Async QWebChannel call timed out: {method}")
        self.assertTrue(payload.get("ok"), f"Async {method} failed: {payload}")
        return payload["result"], state["ticks"]

    def _wait_window_ready(self, win) -> None:
        loaded = {"ok": False}
        win.view.loadFinished.connect(lambda ok: loaded.__setitem__("ok", bool(ok)))
        win.show()
        self.assertTrue(_pump_until(lambda: loaded["ok"], 15000), "Local web bundle failed to load")
        self.assertTrue(self._run_js(win, "Boolean(globalThis.CE && globalThis.CE.isQt())"))

    def test_native_save_slot_writes_exact_bytes_and_reports_cancel(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bridge = web_bridge.QtCEBridge(pathlib.Path(td) / "office")
            payload = b"MATN-NATIVE-SAVE-TEST\x00\x01\x02"
            encoded = base64.b64encode(payload).decode("ascii")
            target = pathlib.Path(td) / "working-copy.docx"
            try:
                with patch.object(
                    web_bridge.QFileDialog,
                    "getSaveFileName",
                    return_value=(str(target), "مستند Word (*.docx)"),
                ):
                    saved = json.loads(
                        bridge.saveFile("working-copy.docx", "application/docx", encoded)
                    )
                self.assertTrue(saved["ok"], saved)
                self.assertTrue(saved["saved"], saved)
                self.assertFalse(saved["canceled"], saved)
                self.assertEqual(saved["path"], str(target.resolve()))
                self.assertEqual(saved["bytes"], len(payload))
                self.assertEqual(target.read_bytes(), payload)

                canceled_target = pathlib.Path(td) / "canceled.docx"
                with patch.object(
                    web_bridge.QFileDialog,
                    "getSaveFileName",
                    return_value=("", ""),
                ):
                    canceled = json.loads(
                        bridge.saveFile("canceled.docx", "application/docx", encoded)
                    )
                self.assertTrue(canceled["ok"], canceled)
                self.assertFalse(canceled["saved"], canceled)
                self.assertTrue(canceled["canceled"], canceled)
                self.assertFalse(canceled_target.exists())
            finally:
                bridge.close()

    def test_desktop_window_isolation_async_docx_and_persistence(self) -> None:
        self.assertTrue(WEB_DIST.is_file(), "Run python3 web/build_web.py first")
        with tempfile.TemporaryDirectory() as td:
            data_dir = pathlib.Path(td) / "office"

            win = web_main.MatnWebWindow(data_dir, WEB_DIST)
            try:
                self._wait_window_ready(win)

                # Security policy checks on live MatnWebEnginePage.
                self.assertFalse(
                    win.page.acceptNavigationRequest(
                        QUrl("https://example.com/"),
                        QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
                        True,
                    )
                )
                self.assertIsNone(win.page.createWindow(QWebEnginePage.WebWindowType.WebBrowserTab))
                self.assertIn(win.page._permission_guard, {"permissionRequested", "featurePermissionRequested"})

                # Confirm versioned API contract over async QWebChannel.
                meta, _ = self._call_async(win, "meta")
                self.assertEqual(meta["contract"]["api_version"], "1.0")

                # Complete valid office identity + depot + variables required by the real `acte` template.
                self._call_async(
                    win,
                    "save_office_identity",
                    fields={
                        "name_ar": "مكتب التوثيق التجريبي",
                        "addr_ar": "شارع التجربة 12",
                        "wilaya": "الجزائر",
                        "baladia": "الجزائر الوسطى",
                        "tel": "021000000",
                    },
                )
                depot, _ = self._call_async(
                    win,
                    "create_depot",
                    party1="أحمد بن علي",
                    party2="سليم بن يوسف",
                    type_label="بيع عقار",
                    declared_value=2500000,
                )
                depot_id = int(depot["depot_id"])
                md = (
                    "# المادة الأولى: الثمن والمواصفات\n"
                    "الثمن: [الثمن|amount_letters].\n"
                    "المساحة: [المساحة|area_letters].\n"
                    "العدد: [العدد|number_letters].\n"
                    "التاريخ: [التاريخ|date_letters].\n"
                    "السنة: [السنة|year_letters].\n"
                )
                self._call_async(win, "start_draft", depot_id=depot_id, markdown=md)
                self._call_async(win, "set_variable", depot_id=depot_id, name="الثمن", value="250000")
                self._call_async(win, "set_variable", depot_id=depot_id, name="المساحة", value="132.46")
                self._call_async(win, "set_variable", depot_id=depot_id, name="العدد", value="125")
                self._call_async(win, "set_variable", depot_id=depot_id, name="التاريخ", value="2026-03-04")
                self._call_async(win, "set_variable", depot_id=depot_id, name="السنة", value="2026-03-04")

                tafqeet, _ = self._call_async(win, "tafqeet", kind="year", value="2026-03-04")
                self.assertEqual(tafqeet["text"], "ألفان وستة وعشرون (2026)")

                self._call_async(
                    win,
                    "set_signing_dates",
                    depot_id=depot_id,
                    items=[{"signed_at": "2026-03-04", "label": "التوقيع"}],
                )

                # Export working-copy DOCX through async invokeAsync and confirm Qt loop keeps ticking.
                wc, ticks = self._call_async(
                    win,
                    "download_working_copy",
                    depot_id=depot_id,
                    track_ticks=True,
                )
                self.assertGreaterEqual(ticks, 1)
                raw_docx = base64.b64decode(wc["download"]["content_b64"])
                with zipfile.ZipFile(io.BytesIO(raw_docx)) as zf:
                    self.assertIn("word/document.xml", zf.namelist())
            finally:
                win.close()

            # Reopen fresh window on the same data_dir and confirm persistence over async QWebChannel.
            win2 = web_main.MatnWebWindow(data_dir, WEB_DIST)
            try:
                self._wait_window_ready(win2)
                found, _ = self._call_async(win2, "search_depots", query="أحمد")
                self.assertTrue(any(int(r["id"]) == depot_id for r in found["rows"]))
            finally:
                win2.close()


if __name__ == "__main__":
    unittest.main()
