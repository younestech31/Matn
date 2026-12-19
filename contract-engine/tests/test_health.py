"""فحص الصحة: حكم واحد على النظام كله، من المحرّك لا من سطر الأوامر.

قبل هذه الجولة كان فحص السلامة يعيش داخل `cli.py`: الشاشة لا تستطيع تشغيله،
وأي مسار آخر يكتب نسخته الخاصة فيتباعد الحكمان. الآن `Engine.health_check()`
هي المصدر الوحيد، وسطر الأوامر يستهلكها كما هي.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from ce import lifecycle
from ce.service import Engine, EngineError

PASS = "عبارة-مرور-قوية-777"


def _healthy(tmp_path) -> Engine:
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=pathlib.Path(__file__).resolve().parents[1]
                    / "assets" / "templates" / "source")
    engine.install_library()
    engine.seed_demo_office()
    return engine


def test_health_check_reports_every_section(tmp_path):
    engine = _healthy(tmp_path)
    report = engine.health_check()
    assert set(report) >= {"audit_chain", "numbering_chain", "attachments",
                           "archives", "encryption_verdict", "ok", "checks"}
    assert all("ok" in part for part in (report["audit_chain"], report["numbering_chain"]))
    assert isinstance(report["archives"], list)
    assert report["ok"] in (True, False)


def test_health_check_is_clean_on_a_fresh_encrypted_office(tmp_path):
    engine = _healthy(tmp_path)
    engine.setup_encryption(PASS)
    report = engine.health_check()
    assert report["ok"] is True, json.dumps(report, ensure_ascii=False)[:600]
    failing = [c for c in report["checks"] if c["status"] != "ok"]
    assert failing == []


def test_unencrypted_database_is_not_declared_healthy(tmp_path):
    engine = _healthy(tmp_path)
    engine.seed_demo()
    report = engine.health_check()
    assert report["ok"] is False
    assert "غير مفعّل" in report["encryption_verdict"]
    # وللبيانات التجريبية فقط: حكم صريح لا صمت
    allowed = engine.health_check(allow_unencrypted=True)
    assert allowed["ok"] is True
    assert "مسموح" in allowed["encryption_verdict"]


def test_health_check_names_the_broken_archive(tmp_path):
    engine = _healthy(tmp_path)
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04")
    package = engine.archive_package(depot)
    # العبث بملف داخل الحزمة بعد الختم — عبر مسار مسجَّل في الأرشيف نفسه
    acte = engine.actes.by_depot(depot)
    victim = engine.archives.for_acte(acte["id"])[0]["rel_path"]
    (engine.vault.root / victim).write_bytes(b"tampered")

    report = engine.health_check()
    assert report["ok"] is False
    assert report["archives"], "الحزم يجب أن تُفحص كلها"
    assert report["archives"][0]["ok"] is False
    assert any(item["reason"] in {"hash-mismatch", "unreadable"} or
               str(item["reason"]).startswith("unreadable")
               for item in report["archives"][0]["bad"])


def test_health_check_counts_files_in_each_archive(tmp_path):
    engine = _healthy(tmp_path)
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04")
    package = engine.archive_package(depot)
    report = engine.health_check()
    assert report["archives"][0]["folder"] == package["folder"]
    assert report["archives"][0]["files"] == package["files"]


def test_health_check_flags_a_plaintext_pii_value(tmp_path):
    engine = _healthy(tmp_path)
    engine.seed_demo()
    engine.setup_encryption(PASS)
    # كتابة صفّ صريح متعمّدة (اختبار كشف لا اختبار كتابة)
    engine.db.conn.execute("UPDATE person SET first_name='صريح' WHERE id=1")
    engine.db.conn.commit()
    report = engine.health_check()
    assert report["ok"] is False
    assert report["encryption"]["pii_values"] >= 1


def test_health_check_summary_lists_one_line_per_check(tmp_path):
    engine = _healthy(tmp_path)
    report = engine.health_check()
    names = {check["name"] for check in report["checks"]}
    assert names >= {"audit_chain", "numbering_chain", "attachments", "archives",
                     "encryption"}
    assert all(check["label"].strip() for check in report["checks"])
    assert all(check["status"] in {"ok", "error"} for check in report["checks"])


def test_cli_check_and_engine_agree(tmp_path):
    """لا رأيان: مخرجات `cli check` هي مخرجات المحرّك نفسها."""
    import contextlib
    import io
    import sys

    engine = _healthy(tmp_path)
    engine.seed_demo()
    direct = engine.health_check()

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
    import cli
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(["--data-dir", str(tmp_path / "data"), "check"])
    payload = json.loads(buffer.getvalue())
    assert payload["ok"] == direct["ok"]
    assert payload["audit_chain"]["ok"] == direct["audit_chain"]["ok"]
    assert len(payload["archives"]) == len(direct["archives"])
    assert code in (0, 2)
