"""Real PySide6 QWebEngineView + QWebChannel desktop shell integration test.

Runs in CI where PySide6-Addons + libegl1 + QT_QPA_PLATFORM=offscreen are installed,
and skips cleanly on environments without Qt WebEngine.

Verifies:
  1. MatnWebWindow loads the trusted local web/dist/index.html bundle.
  2. MatnWebEnginePage blocks external navigation and popup windows.
  3. QWebChannel connects JS <-> QtCEBridge asynchronously via invokeAsync.
  4. Creating a depot, drafting, computing tafqeet (year_letters), and exporting
     a working-copy DOCX succeed over the live desktop bridge.
  5. Closing the window and reopening a fresh MatnWebWindow preserves saved data.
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
    HAVE_QT_WEBENGINE = True
except Exception:
    HAVE_QT_WEBENGINE = False


def _pump_until(predicate, timeout_ms: int = 10000) -> bool:
    app = QApplication.instance()
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    poll = QTimer()
    poll.setInterval(50)

    def check() -> None:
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

    def _invoke(self, win, method: str, **params) -> dict:
        raw = win.bridge.invoke(json.dumps({"id": "dt-1", "method": method, "params": params}))
        data = json.loads(raw)
        self.assertTrue(data.get("ok"), f"{method} failed: {data}")
        return data["result"]

    def test_desktop_window_isolation_qwebchannel_and_persistence(self) -> None:
        self.assertTrue(WEB_DIST.is_file(), "Run python3 web/build_web.py first")
        with tempfile.TemporaryDirectory() as td:
            data_dir = pathlib.Path(td) / "office"

            win = web_main.MatnWebWindow(data_dir, WEB_DIST)
            loaded = {"ok": False}
            win.view.loadFinished.connect(lambda ok: loaded.__setitem__("ok", bool(ok)))
            win.show()
            try:
                self.assertTrue(_pump_until(lambda: loaded["ok"], 15000), "Local web bundle failed to load")

                # Security policy checks on live MatnWebEnginePage.
                self.assertFalse(
                    win.page.acceptNavigationRequest(
                        QUrl("https://example.com/"),
                        QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
                        True,
                    )
                )
                self.assertIsNone(win.page.createWindow(QWebEnginePage.WebWindowType.WebBrowserTab))

                # Confirm QWebChannel exposed Matn's CE client in desktop mode.
                is_qt = self._run_js(win, "Boolean(globalThis.CE && globalThis.CE.isQt())")
                self.assertTrue(is_qt)

                # Confirm async invokeAsync + responseReady round-trip from JS.
                self._run_js(
                    win,
                    "window.__matnMeta = null; globalThis.CE.call('meta', {}).then(r => window.__matnMeta = r.contract.api_version);",
                )
                self.assertTrue(_pump_until(lambda: self._run_js(win, "window.__matnMeta") is not None, 10000))
                self.assertEqual(self._run_js(win, "window.__matnMeta"), "1.0")

                # Core workflow over QtCEBridge.
                depot = self._invoke(win, "create_depot", party1="أحمد", party2="سليم", type_label="بيع عقار")
                depot_id = int(depot["depot_id"])
                md = "# المادة الأولى: السنة\nالسنة: [السنة|year_letters].\n"
                self._invoke(win, "start_draft", depot_id=depot_id, markdown=md)
                self._invoke(win, "set_variable", depot_id=depot_id, name="السنة", value="2026-03-04")
                self.assertEqual(
                    self._invoke(win, "tafqeet", kind="year", value="2026-03-04")["text"],
                    "ألفان وستة وعشرون (2026)",
                )
                wc = self._invoke(win, "download_working_copy", depot_id=depot_id)
                raw_docx = base64.b64decode(wc["download"]["content_b64"])
                with zipfile.ZipFile(io.BytesIO(raw_docx)) as zf:
                    self.assertIn("word/document.xml", zf.namelist())
            finally:
                win.close()

            # Reopen fresh window on the same data_dir and confirm persistence.
            win2 = web_main.MatnWebWindow(data_dir, WEB_DIST)
            try:
                rows = self._invoke(win2, "search_depots", query="أحمد")["rows"]
                self.assertTrue(any(int(r["id"]) == depot_id for r in rows))
            finally:
                win2.close()


if __name__ == "__main__":
    unittest.main()
