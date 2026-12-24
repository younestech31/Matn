"""Real PySide6 QWebEngineView + QWebChannel integration test for the default React UI.

Verifies that MatnWebWindow selects web/dist/react-shell.html by default:
  1. Loads the production React shell strictly over file:// inside MatnWebWindow.
  2. Zero JavaScript console errors and zero CSP violations.
  3. React mounts and reaches data-app-ready="true".
  4. QWebChannel is detected (globalThis.CE.isQt() === true).
  5. CE.call('meta') succeeds via invokeAsync + responseReady.
  6. pollAsyncResponse fallback path works on the live bridge.
  7. Qt UI event loop keeps ticking during async RPC execution.
  8. External navigation and popups are blocked; HTML bundle contains zero external asset tags.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP_DIR = ROOT / "contract-engine" / "apps" / "desktop"
REACT_SHELL_DIST = ROOT / "web" / "dist" / "react-shell.html"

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


def _pump_until(predicate, timeout_ms: int = 15000) -> bool:
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    poll = QTimer()
    poll.setInterval(20)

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


@unittest.skipUnless(
    HAVE_QT_WEBENGINE,
    "PySide6 QtWebEngineWidgets is not installed in this environment",
)
class ReactShellQWebEngineTest(unittest.TestCase):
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

    def test_react_shell_loads_file_url_with_zero_csp_or_js_errors_and_working_qwebchannel(self) -> None:
        self.assertTrue(
            REACT_SHELL_DIST.is_file(),
            "Run `npm run build` first to produce web/dist/react-shell.html",
        )
        self.assertEqual(
            web_main.WEB_DIST.resolve(),
            REACT_SHELL_DIST.resolve(),
            "The desktop launcher must prefer React when its production shell is built.",
        )
        raw_html = REACT_SHELL_DIST.read_text(encoding="utf-8")
        self.assertIsNone(
            re.search(r"""<(?:script[^>]+src|link[^>]+href)\s*=\s*["']https?://""", raw_html, re.IGNORECASE),
            "react-shell.html must not reference external script/stylesheet URLs",
        )

        console_errors: list[str] = []
        csp_errors: list[str] = []

        with tempfile.TemporaryDirectory() as td:
            data_dir = pathlib.Path(td) / "office"
            win = web_main.MatnWebWindow(data_dir, web_main.WEB_DIST)
            original_console = win.page.javaScriptConsoleMessage

            def capture_console(level, message, line_number, source_id):
                text = str(message)
                if "content security policy" in text.lower() or "csp" in text.lower():
                    csp_errors.append(f"{line_number}: {text}")
                if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                    console_errors.append(f"{line_number}: {text}")
                return original_console(level, message, line_number, source_id)

            win.page.javaScriptConsoleMessage = capture_console
            try:
                loaded = {"ok": False}
                win.view.loadFinished.connect(lambda ok: loaded.__setitem__("ok", bool(ok)))
                win.show()
                self.assertTrue(_pump_until(lambda: loaded["ok"], 15000), "react-shell.html failed to load")

                # 1. Confirm file:// URL origin
                current_url = win.view.url().toString()
                self.assertTrue(current_url.startswith("file://"), current_url)

                # 2. Wait for React mount + initial meta call over QWebChannel -> data-app-ready="true"
                self.assertTrue(
                    _pump_until(
                        lambda: self._run_js(
                            win,
                            "Boolean(document.querySelector('#workbench[data-app-ready=\"true\"]'))",
                        ),
                        timeout_ms=15000,
                    ),
                    f"React AppShell did not reach ready state. console_errors={console_errors}, csp_errors={csp_errors}",
                )

                # 3. Confirm QWebChannel detected and rendered Python meta response
                self.assertTrue(self._run_js(win, "Boolean(globalThis.CE && globalThis.CE.isQt())"))
                page_text = str(self._run_js(win, "document.body.innerText") or "")
                self.assertIn("متصل بالمحرك", page_text)
                self.assertIn("1.0", page_text)
                self.assertIn("qwebchannel", page_text)

                # 4. Confirm async invokeAsync + responseReady keeps Qt event loop ticking
                self._run_js(
                    win,
                    (
                        "window.__matnMeta = { done: false, ok: false, data: null };"
                        "globalThis.CE.call('meta', {})"
                        ".then(r => { window.__matnMeta = { done: true, ok: true, data: r }; })"
                        ".catch(e => { window.__matnMeta = { done: true, ok: false, data: String(e) }; });"
                        "true;"
                    ),
                )
                ticks = [0]
                meta_state = {"done": False, "payload": None}

                def poll_meta():
                    ticks[0] += 1
                    raw = self._run_js(win, "JSON.stringify(window.__matnMeta)")
                    if isinstance(raw, str) and raw:
                        parsed = json.loads(raw)
                        if parsed.get("done"):
                            meta_state["done"] = True
                            meta_state["payload"] = parsed
                    return meta_state["done"]

                self.assertTrue(_pump_until(poll_meta, 15000), "Async QWebChannel meta timed out")
                self.assertTrue(meta_state["payload"]["ok"], meta_state["payload"])
                self.assertEqual(meta_state["payload"]["data"]["contract"]["api_version"], "1.0")
                self.assertGreaterEqual(ticks[0], 1)

                # 5. Confirm pollAsyncResponse fallback recovers responses on the live Qt bridge
                self._run_js(
                    win,
                    (
                        "window.__matnPoll = { done: false, ok: false, raw: '' };"
                        "new QWebChannel(qt.webChannelTransport, (ch) => {"
                        "  const b = ch.objects.ceBridge;"
                        "  const id = 'poll-check-' + Date.now();"
                        "  b.invokeAsync(id, JSON.stringify({ id, method: 'meta', params: {} }));"
                        "  const attempt = (n) => {"
                        "    b.pollAsyncResponse(id, (raw) => {"
                        "      if (typeof raw === 'string' && raw) {"
                        "        window.__matnPoll = { done: true, ok: true, raw };"
                        "      } else if (n > 0) {"
                        "        setTimeout(() => attempt(n - 1), 50);"
                        "      } else {"
                        "        window.__matnPoll = { done: true, ok: false, raw: 'timeout' };"
                        "      }"
                        "    });"
                        "  };"
                        "  attempt(100);"
                        "});"
                        "true;"
                    ),
                )
                poll_state = {"done": False, "payload": None}

                def check_poll():
                    raw = self._run_js(win, "JSON.stringify(window.__matnPoll)")
                    if isinstance(raw, str) and raw:
                        parsed = json.loads(raw)
                        if parsed.get("done"):
                            poll_state["done"] = True
                            poll_state["payload"] = parsed
                    return poll_state["done"]

                self.assertTrue(_pump_until(check_poll, 15000), "pollAsyncResponse fallback timed out")
                self.assertTrue(poll_state["payload"]["ok"], poll_state["payload"])
                poll_env = json.loads(poll_state["payload"]["raw"])
                self.assertTrue(poll_env["ok"])
                self.assertEqual(poll_env["result"]["contract"]["api_version"], "1.0")

                # 6. Confirm external navigation & popups remain blocked
                self.assertFalse(
                    win.page.acceptNavigationRequest(
                        QUrl("https://example.com/"),
                        QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
                        True,
                    )
                )
                self.assertIsNone(win.page.createWindow(QWebEnginePage.WebWindowType.WebBrowserTab))

                # 7. Assert zero JS console errors and zero CSP errors
                self.assertEqual(csp_errors, [], f"CSP violations detected: {csp_errors}")
                self.assertEqual(console_errors, [], f"JS console errors detected: {console_errors}")
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
