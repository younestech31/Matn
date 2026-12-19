"""النسخ الاحتياطي من المنتج نفسه (لا من الاختبارات فقط).

`Engine.backup` و`Engine.restore_backup` كانا موجودين ومُختبرين، لكن **لا زرّ
ولا أمر** يصل إليهما: مكتب لا يستطيع أخذ نسخة احتياطية دون كتابة بايثون. هذا
ملف يثبت أن النسخة والاستعادة يعملان من الشاشة وسطر الأوامر، وأن الاستعادة
تُرفض إن كانت النسخة معطوبة.
"""
from __future__ import annotations

import pathlib

import pytest

from ce.service import Engine, EngineError

PASS = "عبارة-نسخ-قوية-555"


def _office(tmp_path) -> Engine:
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=pathlib.Path(__file__).resolve().parents[1]
                    / "assets" / "templates" / "source")
    engine.install_library()
    engine.seed_demo_office()
    return engine


def _cli(tmp_path, *args) -> tuple[int, str]:
    import contextlib
    import io
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
    import cli

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(["--data-dir", str(tmp_path / "data"), *args])
    return code, buffer.getvalue()


def test_cli_backup_writes_a_verified_container(tmp_path):
    import json

    _office(tmp_path).seed_demo_full()
    code, out = _cli(tmp_path, "backup", "--out", str(tmp_path / "snap.ceb"))
    assert code == 0
    payload = json.loads(out)
    assert payload["files"] > 0
    assert payload["sha256"]
    assert (tmp_path / "snap.ceb").exists()


def test_cli_backup_of_an_encrypted_office_requires_the_vault(tmp_path, monkeypatch):
    """التشفير مفعّل: النسخة تُكتب مشفّرة، ولا تُقبل نسخة صريحة."""
    import json

    engine = _office(tmp_path)
    engine.seed_demo()
    engine.setup_encryption(PASS)
    monkeypatch.setenv("CE_PASSPHRASE", PASS)      # العملية الجديدة تفتح الخزنة
    code, out = _cli(tmp_path, "backup", "--out", str(tmp_path / "plain.zip"), "--zip")
    assert code == 2, "نسخة ZIP صريحة مع تشفير مفعّل يجب أن تُرفض"

    code, out = _cli(tmp_path, "backup", "--out", str(tmp_path / "snap.ceb"))
    assert code == 0
    assert json.loads(out)["encrypted"] is True


def test_cli_restore_roundtrip_reports_verified_files(tmp_path):
    import json

    engine = _office(tmp_path)
    depot = engine.seed_demo_full()
    _cli(tmp_path, "backup", "--out", str(tmp_path / "snap.zip"), "--zip")
    engine.close()

    code, out = _cli(tmp_path, "restore", "--from", str(tmp_path / "snap.zip"),
                     "--to", str(tmp_path / "restored"))
    assert code == 0
    payload = json.loads(out)
    assert payload["files"] > 0
    assert (tmp_path / "restored" / "engine.db").exists()
    # القاعدة المستعادة تفتح ومعها العقد
    restored = Engine(data_dir=tmp_path / "restored")
    try:
        assert [d["id"] for d in restored.depots.all()] == [depot]
    finally:
        restored.close()


def test_cli_restore_of_an_encrypted_backup_needs_the_passphrase(tmp_path, monkeypatch):
    engine = _office(tmp_path)
    engine.seed_demo()
    engine.setup_encryption(PASS)
    monkeypatch.setenv("CE_PASSPHRASE", PASS)
    _cli(tmp_path, "backup", "--out", str(tmp_path / "snap.ceb"))
    monkeypatch.delenv("CE_PASSPHRASE", raising=False)
    engine.close()

    code, out = _cli(tmp_path, "restore", "--from", str(tmp_path / "snap.ceb"),
                     "--to", str(tmp_path / "r1"))
    assert code == 2 and "عبارة المرور" in out
    code, out = _cli(tmp_path, "restore", "--from", str(tmp_path / "snap.ceb"),
                     "--to", str(tmp_path / "r2"), "--passphrase", PASS)
    assert code == 0
    assert (tmp_path / "r2" / "engine.db").exists()


def test_cli_restore_refuses_a_corrupted_backup(tmp_path):
    """بايت واحد معطوب ⇒ رفض كامل، بلا كتابة نصف استعادة."""
    import zipfile

    engine = _office(tmp_path)
    engine.seed_demo_full()
    _cli(tmp_path, "backup", "--out", str(tmp_path / "snap.zip"), "--zip")
    engine.close()

    source = tmp_path / "snap.zip"
    with zipfile.ZipFile(source) as zf:
        names = zf.namelist()
        broken = {name: zf.read(name) for name in names}
    target_name = "engine.db"
    broken[target_name] = broken[target_name][:-8] + b"BROKEN!!"
    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(corrupt, "w") as zf:
        for name, payload in broken.items():
            zf.writestr(name, payload)

    code, out = _cli(tmp_path, "restore", "--from", str(corrupt),
                     "--to", str(tmp_path / "half"))
    assert code == 2
    assert "تالفة" in out or "بصمت" in out
