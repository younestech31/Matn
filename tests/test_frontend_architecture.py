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


def _ts_files() -> list[pathlib.Path]:
    web_src = REPO_ROOT / "web" / "src"
    if not web_src.is_dir():
        return []
    return sorted(
        p
        for p in web_src.rglob("*")
        if p.is_file()
        and p.suffix in {".ts", ".tsx"}
        and not p.name.endswith((".test.ts", ".test.tsx"))
    )


def _strip_js_comments(code: str) -> str:
    """Remove // and /* */ comments so explanatory notes do not trigger false positives."""
    return re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", code)


def test_react_src_respects_python_engine_and_security_boundaries() -> None:
    """Enforce equivalent architectural guarantees on the new web/src React/TS layer."""
    ts_files = _ts_files()
    assert ts_files, "Expected TypeScript/TSX files under web/src"

    forbidden_everywhere = (
        "window.print(",
        "FileReader",
        "new Blob",
        "createObjectURL",
        "downloadBase64",
        "fileToBase64",
        "readAsDataURL",
        "btoa(",
        "dangerouslySetInnerHTML",
        "localStorage",
        "sessionStorage",
        "tafqeetKindForFilter",
        "split('|')",
        'split("|")',
        "match(/^#",
        "matchAll(/",
    )
    offenders: list[str] = []
    for path in ts_files:
        text = _strip_js_comments(path.read_text(encoding="utf-8"))
        rel = path.relative_to(REPO_ROOT).as_posix()
        for token in forbidden_everywhere:
            if token in text:
                offenders.append(f"{rel}: {token}")
        if path.name != "bridge.ts":
            transport_tokens = (".files[", ".files &&", ".text()", "fetch('/api/ce'", 'fetch("/api/ce"')
            for token in transport_tokens:
                if token in text:
                    offenders.append(f"{rel}: {token}")
            if path.name != "ceTypes.ts" and "webChannelTransport" in text:
                offenders.append(f"{rel}: webChannelTransport")
    assert not offenders, "Forbidden boundary violation(s) in web/src: " + "; ".join(offenders)


def test_react_api_preserves_working_copy_backup_external_and_method_allowlist() -> None:
    """Verify web/src API adapter covers all 112 CE methods and preserves backup_external."""
    import json

    ce_api = (REPO_ROOT / "web" / "src" / "api" / "ceApi.ts").read_text(encoding="utf-8")
    assert "downloadWorkingCopy" in ce_api
    assert "backup_external: options?.backupExternal === true" in ce_api
    assert "backup_external: true" not in ce_api
    assert "download_working_copy" in ce_api

    methods_json = json.loads((REPO_ROOT / "server" / "ce_methods.json").read_text(encoding="utf-8"))
    ce_types = (REPO_ROOT / "web" / "src" / "api" / "ceTypes.ts").read_text(encoding="utf-8")
    block = re.search(r"CE_ALLOWED_METHODS\s*=\s*\[([\s\S]*?)\]\s*as\s*const", ce_types)
    assert block is not None, "CE_ALLOWED_METHODS missing in web/src/api/ceTypes.ts"
    declared = re.findall(r"'([a-z0-9_]+)'", block.group(1))
    assert set(declared) == set(methods_json), (
        f"CE_ALLOWED_METHODS mismatch: missing={set(methods_json) - set(declared)}, "
        f"extra={set(declared) - set(methods_json)}"
    )


def test_no_business_logic_or_any_leak_in_react_features() -> None:
    """Block business-logic, direct I/O, Vanilla global calls, and `any` types in React UI features."""
    feature_files = [
        p
        for p in _ts_files()
        if any(seg in p.relative_to(REPO_ROOT / "web" / "src").parts for seg in ("features", "components", "app"))
    ]
    assert feature_files, "Expected React feature/component/app files under web/src"

    forbidden_patterns = (
        (r":\s*any\b", "explicit `: any` type"),
        (r"\bas\s+any\b", "`as any` cast"),
        (r"<any>", "`<any>` generic"),
        (r"\bglobalThis\.CE\b", "direct globalThis.CE call (use useCeApi)"),
        (r"\bglobalThis\.MatnUI\b", "direct globalThis.MatnUI access"),
        (r"\bwindow\.MatnUI\b", "direct window.MatnUI access"),
        (r"\bfetch\s*\(", "direct fetch() call (use useCeApi)"),
        (r"from\s+['\"](?:better-sqlite3|sqlite3?|sql\.js|docx|pdfkit|fs|node:fs|path|node:path)['\"]", "direct DB/DOCX/PDF/FS import"),
        (r"\bverify_chain\b|\bsha256_hex\b|\bmissing_documents\b", "Python engine business logic token"),
    )
    offenders: list[str] = []
    for path in feature_files:
        text = _strip_js_comments(path.read_text(encoding="utf-8"))
        rel = path.relative_to(REPO_ROOT).as_posix()
        for pattern, label in forbidden_patterns:
            if re.search(pattern, text):
                offenders.append(f"{rel}: {label}")
    assert not offenders, "Architecture leak(s) found in React UI: " + "; ".join(offenders)


