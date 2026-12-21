"""حدود النظام: تُعلَن في المنتج، وتُصدَّر إلى الوثائق، ولا تتباعد النسختان."""
from __future__ import annotations

import pathlib

from ce import limits

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_every_limit_is_written_in_arabic_with_a_decision():
    rows = limits.catalogue()
    assert len(rows) >= 10
    for row in rows:
        assert row["title"].strip() and row["today"].strip() and row["remains"].strip()
        assert any("\u0600" <= ch <= "\u06ff" for ch in row["title"])
        assert row["status"] in limits.STATUS_LABELS
        assert row["status_label"].strip()


def test_the_hard_limits_from_the_review_are_declared():
    keys = {row["key"] for row in limits.catalogue()}
    for needed in ("ocr", "signature", "accounting", "sqlcipher", "retention",
                   "pdfa", "templates", "windows"):
        assert needed in keys, needed


def test_windows_status_matches_the_verified_ci_scope():
    row = next(row for row in limits.catalogue() if row["key"] == "windows")
    assert row["status"] == limits.PARTIAL
    assert "PyInstaller" in row["today"]
    assert "Inno Setup" in row["today"]
    assert "OfficeData" in row["today"] and "License" in row["today"]
    assert "DPAPI" in row["remains"]
    assert "Authenticode" in row["remains"]


def test_sqlcipher_and_retention_are_not_claimed_as_supported():
    by_key = {row["key"]: row for row in limits.catalogue()}
    assert by_key["sqlcipher"]["status"] == limits.NOT_SUPPORTED
    assert by_key["retention"]["status"] == limits.NOT_SUPPORTED
    assert "46" in by_key["sqlcipher"]["today"]


def test_the_docs_file_matches_the_catalogue():
    """ملف الوثائق مولَّد: أي بند يُضاف بلا تحديث الملف يُفشل الاختبار."""
    docs = ROOT / "docs" / "limits.md"
    assert docs.exists(), "docs/limits.md مفقود — ولّده بـ tools/cli.py limits --markdown"
    assert docs.read_text(encoding="utf-8") == limits.as_markdown()


def test_the_summary_counts_every_row():
    report = limits.summary()
    assert report["total"] == len(limits.LIMITS)
    assert sum(report["counts"].values()) == report["total"]


def test_the_engine_exposes_the_limits(tmp_path):
    from ce.service import Engine

    engine = Engine(data_dir=tmp_path / "data")
    report = engine.limits()
    assert report["total"] == len(limits.LIMITS)
    assert any(row["status"] == limits.NOT_SUPPORTED for row in report["rows"])


def _cli(tmp_path, *args):
    import contextlib
    import io
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    import cli

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(["--data-dir", str(tmp_path / "data"), *args])
    return code, buffer.getvalue()


def test_the_cli_prints_the_limits_as_json(tmp_path):
    import json

    code, out = _cli(tmp_path, "limits")
    assert code == 0
    payload = json.loads(out)
    assert payload["total"] == len(limits.LIMITS)
    assert payload["rows"][0]["status_label"]


def test_the_cli_can_write_the_markdown_file(tmp_path):
    target = tmp_path / "limits.md"
    code, out = _cli(tmp_path, "limits", "--markdown", "--out", str(target))
    assert code == 0
    assert target.read_text(encoding="utf-8") == limits.as_markdown()
