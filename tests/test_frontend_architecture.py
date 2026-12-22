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
