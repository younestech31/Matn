#!/usr/bin/env python3
"""Native PySide6 desktop window hosting Matn's HTML/CSS/JS shell over QWebChannel.

Enforces strict QWebEnginePage isolation via web_policy:
  - Only loads the exact resolved local HTML bundle (blocks external URLs & other files).
  - Blocks popups/new windows and denies all browser feature permissions.
  - Disables remote access from local content, insecure content, and plugins.

Usage (requires PySide6 + PySide6-Addons + requirements.txt installed locally):
    python contract-engine/apps/desktop/web_main.py
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import tempfile
from datetime import datetime

from PySide6.QtCore import QFile, QIODevice, QTimer, QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_ROOT = HERE.parents[1]
REPO_ROOT = HERE.parents[2]
_MEIPASS = pathlib.Path(getattr(sys, "_MEIPASS", ENGINE_ROOT))


def _resolve_default_web_dist() -> tuple[pathlib.Path, pathlib.Path]:
    """Prefer React; keep Vanilla JS as an automatic rollback when React is absent."""
    if getattr(sys, "frozen", False):
        packaged_dist = _MEIPASS / "desktop_runtime" / "web" / "dist"
        candidates = [
            (packaged_dist / "react-shell.html", ENGINE_ROOT),
            (packaged_dist / "index.html", ENGINE_ROOT),
        ]
    else:
        mono_dist = REPO_ROOT / "web" / "dist"
        packaged_dist = ENGINE_ROOT / "desktop_runtime" / "web" / "dist"
        candidates = [
            (mono_dist / "react-shell.html", REPO_ROOT),
            (packaged_dist / "react-shell.html", ENGINE_ROOT),
            (mono_dist / "index.html", REPO_ROOT),
            (packaged_dist / "index.html", ENGINE_ROOT),
        ]

    for html_path, root_path in candidates:
        if html_path.is_file():
            return html_path, root_path

    return candidates[0]


WEB_DIST, ROOT = _resolve_default_web_dist()


def default_data_dir() -> pathlib.Path:
    if not getattr(sys, "frozen", False):
        return ROOT / "data" / "ce"
    if sys.platform.startswith("win"):
        base = pathlib.Path(os.environ.get("LOCALAPPDATA") or (pathlib.Path.home() / "AppData" / "Local"))
        return base / "Matn" / "OfficeData"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "Matn" / "OfficeData"
    base = pathlib.Path(os.environ.get("XDG_DATA_HOME") or (pathlib.Path.home() / ".local" / "share"))
    return base / "contract-engine"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from web_bridge import QtCEBridge  # noqa: E402
from web_policy import (  # noqa: E402
    apply_web_settings,
    connect_permission_denial,
    is_allowed_navigation_url,
    should_allow_popup,
)


def _qwebchannel_script() -> QWebEngineScript:
    script = QWebEngineScript()
    script.setName("qwebchannel")
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    script.setRunsOnSubFrames(False)
    qfile = QFile(":/qtwebchannel/qwebchannel.js")
    if qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        script.setSourceCode(bytes(qfile.readAll()).decode("utf-8"))
        qfile.close()
    return script


class MatnWebEnginePage(QWebEnginePage):
    """Restricted QWebEnginePage dedicated strictly to Matn's local desktop shell."""

    def __init__(self, trusted_html: pathlib.Path, parent=None) -> None:
        super().__init__(parent)
        self._trusted_html = pathlib.Path(trusted_html).resolve()
        apply_web_settings(self.settings(), QWebEngineSettings.WebAttribute)
        self._permission_guard = connect_permission_denial(
            self,
            denied_policy=QWebEnginePage.PermissionPolicy.PermissionDeniedByUser,
        )

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:  # noqa: N802
        if not is_main_frame:
            return False
        return is_allowed_navigation_url(url.toString(), self._trusted_html)

    def createWindow(self, _win_type):  # noqa: N802
        return None if not should_allow_popup() else super().createWindow(_win_type)


class MatnWebWindow(QMainWindow):
    def __init__(self, data_dir: pathlib.Path, html_path: pathlib.Path) -> None:
        super().__init__()
        self.setWindowTitle("مَتْن — محرّر العقود")
        self.resize(1380, 860)

        resolved_html = pathlib.Path(html_path).resolve()
        self.html_path = resolved_html
        self.data_dir = pathlib.Path(data_dir)

        self.view = QWebEngineView(self)
        self.page = MatnWebEnginePage(resolved_html, self.view)
        self.page.scripts().insert(_qwebchannel_script())
        self.view.setPage(self.page)

        self.channel = QWebChannel(self.page)
        self.bridge = QtCEBridge(self.data_dir, self)
        self.channel.registerObject("ceBridge", self.bridge)
        self.page.setWebChannel(self.channel)

        self.view.load(QUrl.fromLocalFile(str(resolved_html)))
        self.setCentralWidget(self.view)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.bridge.close()
        super().closeEvent(event)


SMOKE_TIMEOUT_MS = 120_000
SMOKE_POLL_MS = 150
SMOKE_STAGE_MS = 45_000
_SMOKE_LOG = pathlib.Path(tempfile.gettempdir()) / "matn-smoke.log"


def _smoke_log(message: str) -> None:
    """سطر واحد في سجل الفحص وstderr — يلتقطهما CI عند الفشل."""
    line = f"{datetime.now().isoformat(timespec='seconds')} {message}"
    try:
        with _SMOKE_LOG.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
    print(line, file=sys.stderr)


def run_smoke_test(app: QApplication, win: MatnWebWindow) -> None:
    """فحص ذاتي للنسخة المجمّعة يُستدعى قبل ``app.exec()``.

    السلسلة: تحميل حزمة HTML ← جسر QWebChannel ← ``meta`` (المحرك
    والتصديرات والقوالب) ← ``license_status`` ← ``backup_create`` ← طباعة
    الصفحة إلى PDF. النتيجة تمرّر عبر ``QCoreApplication.exit``:
    0 نجاح، 1 فشل تحقّق، 2 انتهاك المهلة.

    ملاحظة تنفيذية: ``runJavaScript`` يعيد قيمة اكتمال التعبير فقط ولا ينتظر
    الوعود (والمكتبة تسلّم الكائنات كسلسلة فارغة)، لذلك النداءات غير
    المتزامنة تكتب نتيجتها في ``window.__matnSmoke`` ونراقبها بالتدوير —
    النمط نفسه الذي تستخدمه ``tests/test_desktop_web_shell.py``.
    """
    outcome: dict = {"done": False, "timer": None}

    def finish(rc: int, stage: str) -> None:
        if outcome["done"]:
            return
        outcome["done"] = True
        _smoke_log(f"stage={stage} rc={rc}")
        app.exit(rc)

    def step_sync(js: str, stage: str, on_ok) -> None:  # noqa: ANN001
        """خطوة تعيد قيمة نصية متزامنة من التعبير نفسه (مثل فحص isQt)."""
        _smoke_log(f"stage={stage} start")

        def on_value(value: object) -> None:
            text = value if isinstance(value, str) else ""
            if text == "OK":
                on_ok()
            else:
                finish(1, f"{stage}:{text[:160] or 'no-result'}")

        win.page.runJavaScript(js, on_value)

    def step_queued(js: str, stage: str, on_ok) -> None:  # noqa: ANN001
        """خطوة نداء غير متزامن: تُشغَّل مرة ثم تُراقب ``window.__matnSmoke``."""
        _smoke_log(f"stage={stage} start")
        ptimer = QTimer(win)
        ptimer.setInterval(SMOKE_POLL_MS)
        remaining = {"ticks": max(1, SMOKE_STAGE_MS // SMOKE_POLL_MS)}

        def poll() -> None:
            if outcome["done"]:
                ptimer.stop()
                return
            remaining["ticks"] -= 1
            if remaining["ticks"] <= 0:
                ptimer.stop()
                finish(2, f"{stage}:stage-timeout")
                return

            def on_value(value: object) -> None:
                if outcome["done"]:
                    ptimer.stop()
                    return
                text = value if isinstance(value, str) else ""
                if not text:
                    return  # لا توجد نتيجة بعد — يستمر التدوير
                ptimer.stop()
                if text == "OK":
                    on_ok()
                else:
                    finish(1, f"{stage}:{text[:160]}")

            win.page.runJavaScript("window.__matnSmoke || ''", on_value)

        ptimer.timeout.connect(poll)
        ptimer.start()
        # الترتيب مضمون: سكربت الإقلاع يسبق أول تدوير في طابور الإطارات نفسه.
        win.page.runJavaScript(js, lambda _value: None)

    def call_js(method: str, check: str) -> str:
        return (
            "window.__matnSmoke = null;"
            f"try {{ Promise.resolve(globalThis.CE.call({json.dumps(method)}, {{}}))"
            f".then(r => {{ window.__matnSmoke = ({check}) ? 'OK' : 'ERR:shape'; }})"
            ".catch(e => { window.__matnSmoke = 'ERR:' + ((e && e.message) || e); }); }"
            "catch (e) { window.__matnSmoke = 'ERR:sync:' + ((e && e.message) || e); }"
            "'QUEUED';"
        )

    def on_printed(_path: str, ok: bool) -> None:
        finish(0 if ok else 1, "print-pdf-ok" if ok else "print-pdf-failed")

    def start_print() -> None:
        _smoke_log("stage=print-pdf start")
        pdf_path = pathlib.Path(tempfile.gettempdir()) / "matn-smoke-print.pdf"
        pdf_path.unlink(missing_ok=True)
        win.page.pdfPrintingFinished.connect(on_printed)
        try:
            win.page.printToPdf(str(pdf_path))
        except Exception as exc:  # noqa: BLE001 — أي فشل متزامن يُسجَّل في سجل الفحص
            finish(1, f"print-pdf-raised:{exc}")

    def on_backup_ok() -> None:
        start_print()

    def on_license_ok() -> None:
        step_queued(
            call_js("backup_create", "r && r.filename && r.bytes > 0"),
            "backup",
            on_backup_ok,
        )

    def on_meta_ok() -> None:
        step_queued(
            call_js("license_status", "r && typeof r === 'object'"),
            "license",
            on_license_ok,
        )

    def on_bridge() -> None:
        step_queued(
            call_js("meta", "r && r.contract && r.contract.api_version === '1.0'"),
            "meta",
            on_meta_ok,
        )

    def on_react_ready() -> None:
        step_sync(
            "Boolean(globalThis.CE && globalThis.CE.isQt()) ? 'OK' : 'ERR:isQt-unavailable'",
            "bridge",
            on_bridge,
        )

    def on_loaded(ok: bool) -> None:
        if not ok:
            finish(1, "load-failed")
            return
        _smoke_log("stage=load ok")
        wait_for_react = (
            "window.__matnSmoke = null;"
            "window.__matnReactStarted = Date.now();"
            "(function waitForMatnReact(){"
            "if (document.getElementById('matn-react-root') && "
            "document.querySelector('#workbench[data-app-ready=true]')) {"
            "window.__matnSmoke = 'OK'; return;}"
            f"if (Date.now() - window.__matnReactStarted > {SMOKE_STAGE_MS}) {{"
            "window.__matnSmoke = 'ERR:react-app-not-ready'; return;}"
            "setTimeout(waitForMatnReact, 80);"
            "})();'QUEUED';"
        )
        step_queued(wait_for_react, "react-ui", on_react_ready)

    def on_timeout() -> None:
        finish(2, "timeout")

    win.view.loadFinished.connect(on_loaded)
    timer = QTimer(win)
    timer.setSingleShot(True)
    timer.timeout.connect(on_timeout)
    outcome["timer"] = timer  # يبقى حيًا طوال حلقة الأحداث عبر إغلاقات finish/on_timeout
    timer.start(SMOKE_TIMEOUT_MS)
    _smoke_log(
        f"smoke start (timeout {SMOKE_TIMEOUT_MS} ms) web={win.html_path} exists={win.html_path.is_file()} frozen={bool(getattr(sys, 'frozen', False))}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch Matn desktop UI on contract-engine")
    parser.add_argument("--data-dir", default=str(default_data_dir()))
    parser.add_argument("--html", default=str(WEB_DIST))
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="CI: load the shell, round-trip meta/license/backup over QWebChannel, "
        "print to PDF, then exit (0 ok / 1 failed / 2 timeout)",
    )
    args = parser.parse_args()

    html_path = pathlib.Path(args.html)
    if not html_path.is_file():
        print(f"UI bundle missing: {html_path}. Run: npm run build", file=sys.stderr)
        if args.smoke_test:
            _smoke_log(f"ui-bundle-missing:{html_path}")
        return 1

    app = QApplication(sys.argv)
    win = MatnWebWindow(pathlib.Path(args.data_dir), html_path)
    app.aboutToQuit.connect(win.bridge.close)
    win.show()
    if args.smoke_test:
        # في وضع الفحص نستبدل معالج الاستثناءات لتسجيله في سجل الفحص بدل
        # نافذة الخطأ التي يعرضها PyInstaller في النسخة بلا كونسول.
        def _log_uncaught(exc_type, exc, _tb) -> None:
            _smoke_log(f"uncaught:{exc_type.__name__}:{exc}")

        sys.excepthook = _log_uncaught
        run_smoke_test(app, win)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
