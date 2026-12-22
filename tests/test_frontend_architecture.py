"""Architectural guard tests enforcing Python-as-engine / JS-as-presentation boundaries.

See ``ARCHITECTURE-BOUNDARIES.md`` for the mandatory rules.
"""
from __future__ import annotations

import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB_JS = REPO_ROOT / "web" / "js"


def _js_files() -> list[pathlib.Path]:
    return sorted(WEB_JS.rglob("*.js"))


def test_no_window_print_in_web_js() -> None:
    """Contract output must go through Python DOCX/PDF engine, never browser window.print()."""
    offenders: list[str] = []
    for path in _js_files():
        text = path.read_text(encoding="utf-8")
        if re.search(r"\bwindow\.print\s*\(", text):
            offenders.append(path.relative_to(REPO_ROOT).as_posix())
    assert not offenders, (
        "Forbidden window.print() found in web/js (use Python DOCX/PDF export instead): "
        + ", ".join(offenders)
    )


def test_no_file_bytes_handling_in_web_js() -> None:
    """JS must never read/write file contents (FileReader/Blob/base64 helpers).

    Files are picked by native Qt dialogs (desktop) or streamed raw to the
    local server (HTTP preview) and read/written by Python via paths. The
    only ``.files`` access allowed is inside bridge.js, where the browser
    picker hands the File object itself to fetch — bytes are never parsed.
    """
    forbidden = (
        "FileReader",
        "new Blob",
        "createObjectURL",
        "downloadBase64",
        "fileToBase64",
        "readAsDataURL",
        "btoa(",
    )
    offenders: list[str] = []
    for path in _js_files():
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if token in text:
                offenders.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {token}")
    assert not offenders, (
        "Forbidden in-JS file handling found in web/js (Python must read/write "
        "files by path via CE.pickOpenFile/pickSaveFile): " + "; ".join(offenders)
    )


def test_no_file_input_reading_outside_bridge() -> None:
    """Reading picked files (``.files``, ``file.text()``) is bridge-only HTTP fallback."""
    offenders: list[str] = []
    for path in _js_files():
        if path.name == "bridge.js":
            continue
        text = path.read_text(encoding="utf-8")
        for token in (".files[", ".files &&", ".text()"):
            if token in text:
                offenders.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {token}")
    assert not offenders, (
        "File inputs must be picked through CE.pickOpenFile in bridge.js, "
        "never read directly in views: " + "; ".join(offenders)
    )


def test_no_contract_syntax_parsing_in_web_js() -> None:
    """[name|filter] parsing and tafqeet classification are Python-only.

    The engine returns pre-segmented clause bodies (authoring.body_segments)
    and markdown_stats counts; the UI renders them verbatim.
    """
    forbidden = (
        "tafqeetKindForFilter",
        "split('|')",
        'split("|")',
        "match(/^#",
        "matchAll(/",
    )
    offenders: list[str] = []
    for path in _js_files():
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if token in text:
                offenders.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {token}")
    assert not offenders, (
        "Contract-syntax parsing found in web/js (Python owns [var|filter] "
        "analysis): " + "; ".join(offenders)
    )


def test_native_qt_file_dialogs_exist_on_gui_thread_bridge() -> None:
    """Desktop file picking must exist in the Qt bridge (GUI thread), not JS."""
    web_bridge = (
        REPO_ROOT / "contract-engine" / "apps" / "desktop" / "web_bridge.py"
    ).read_text(encoding="utf-8")
    assert "QFileDialog" in web_bridge
    assert "def pickOpenFile" in web_bridge
    assert "def pickSaveFile" in web_bridge
    bridge_js = (WEB_JS / "bridge.js").read_text(encoding="utf-8")
    assert "pickOpenFile" in bridge_js and "pickSaveFile" in bridge_js


def test_no_download_base64_for_working_copy() -> None:
    """Working copy must be managed at a single local path by Python, never via browser Blob."""
    editor_events = (WEB_JS / "views" / "editor_events.js").read_text(encoding="utf-8")
    # Ensure downloadWorkingCopyHandler does not call downloadBase64
    match = re.search(
        r"const\s+downloadWorkingCopyHandler\s*=.*?\n\s*\};",
        editor_events,
        re.DOTALL,
    )
    assert match is not None, "downloadWorkingCopyHandler not found in editor_events.js"
    assert "downloadBase64" not in match.group(0), (
        "downloadWorkingCopyHandler must not use downloadBase64/Blob for working copies"
    )
    assert "data-preserve-external" in editor_events, (
        "Externally modified working copies must present an explicit preservation decision"
    )
    assert "backup_external: true" in editor_events, (
        "The preservation action must opt into backup_external at the Python engine boundary"
    )
