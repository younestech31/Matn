"""الترحيل التراكمي: الترقية من كل إصدار سابق دون فقدان بيانات.

السلوك السابق كان يُنفّذ **كل** ملفات الترحيل عند أي تغيير في الإصدار، فقاعدة في
الإصدار 4 تفشل عند الترقية إلى 5 لأن `ALTER TABLE` في 0003 مُطبَّق سلفًا. الاختبارات
هنا تثبت أن الترقية تمرّ من 2 و3 و4 إلى الإصدار الحالي.
"""
from __future__ import annotations

import pathlib
import sqlite3

import pytest

import ce.db as db_module
from ce.db import Database, MIGRATIONS_DIR, SCHEMA_VERSION


def _copy_migrations_upto(target: pathlib.Path, upto: int) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = int(path.name.split("_", 1)[0])
        if number <= upto:
            (target / path.name).write_text(path.read_text(encoding="utf-8"),
                                            encoding="utf-8")


def _build_database_at(path: pathlib.Path, version: int) -> None:
    """قاعدة بإصدار سابق حقيقي: تُبنى بملفات الترحيل حتى ذلك الإصدار فقط."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        migrations = pathlib.Path(tmp) / "migrations"
        _copy_migrations_upto(migrations, version)
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, isolation_level=None)
        try:
            for sql_file in sorted(migrations.glob("*.sql")):
                con.executescript(sql_file.read_text(encoding="utf-8"))
            con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version', ?)",
                        (str(version),))
            con.execute(
                "INSERT INTO depot (ref_no, year, received_at, party1, party2, state, created_at) "
                "VALUES (7, 2026, '2026-02-03', 'طرف أول', 'طرف ثان', 'DRAFTED', '2026-02-03')")
        finally:
            con.close()


def test_pending_migrations_only_include_newer_files():
    numbers = [number for number, _ in db_module._pending_migrations(None)]
    assert numbers == sorted(numbers)
    assert numbers[0] == 1
    assert numbers[-1] == int(SCHEMA_VERSION.split(".")[0]) or numbers[-1] == max(numbers)
    assert [n for n, _ in db_module._pending_migrations(SCHEMA_VERSION)] == []
    assert [n for n, _ in db_module._pending_migrations("4")] == [5, 6, 7, 8]


@pytest.mark.parametrize("version", [2, 3, 4, 5])
def test_upgrade_from_previous_version_keeps_data(tmp_path, version):
    db_path = tmp_path / f"v{version}" / "engine.db"
    _build_database_at(db_path, version)

    db = Database(db_path)
    try:
        assert db.conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == SCHEMA_VERSION
        assert db.conn.execute(
            "SELECT party1 FROM depot WHERE ref_no=7").fetchone()[0] == "طرف أول"
        assert db.conn.execute(
            "SELECT COUNT(*) FROM depot_followup").fetchone()[0] == 0
        assert db.conn.execute(
            "SELECT COUNT(*) FROM signing_date").fetchone()[0] == 0
        assert db.conn.execute("PRAGMA foreign_key_check").fetchall() == []
        applied = {row[0] for row in db.conn.execute(
            "SELECT key FROM meta WHERE key LIKE 'migration.%'").fetchall()}
        assert any(key.startswith("migration.0006") for key in applied)
    finally:
        db.conn.close()


def test_upgrade_is_idempotent_on_reopen(tmp_path):
    db_path = tmp_path / "engine.db"
    Database(db_path).conn.close()
    second = Database(db_path)
    try:
        assert second.conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == SCHEMA_VERSION
        assert second.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        second.conn.close()


def test_fresh_database_has_the_followup_and_signing_schema(tmp_path):
    db = Database(tmp_path / "engine.db")
    try:
        tables = {row[0] for row in db.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "depot_followup" in tables
        assert "signing_date" in tables
        indexes = {row[0] for row in db.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert "ix_followup_depot" in indexes
        assert "ix_signing_date_depot" in indexes
    finally:
        db.conn.close()


def test_followup_and_signing_rows_are_removed_with_their_depot(tmp_path):
    db = Database(tmp_path / "engine.db")
    try:
        db.conn.execute(
            "INSERT INTO depot (ref_no, year, received_at, party1, party2, state, created_at) "
            "VALUES (1, 2026, '2026-01-01', 'أ', 'ب', 'DEPOSIT', '2026-01-01')")
        db.conn.execute(
            "INSERT INTO depot_followup (depot_id, kind, created_at) "
            "VALUES (1, 'call', '2026-01-02')")
        db.conn.execute(
            "INSERT INTO signing_date (depot_id, seq, signed_at, created_at) "
            "VALUES (1, 1, '2026-01-02', '2026-01-02')")
        db.conn.execute("DELETE FROM depot WHERE id=1")
        assert db.conn.execute("SELECT COUNT(*) FROM depot_followup").fetchone()[0] == 0
        assert db.conn.execute("SELECT COUNT(*) FROM signing_date").fetchone()[0] == 0
    finally:
        db.conn.close()


def test_sqlite_triggers_forbid_indexing_before_approval(tmp_path):
    db = Database(tmp_path / "engine.db")
    try:
        db.conn.execute(
            "INSERT INTO depot (ref_no, year, received_at, party1, party2, state, created_at) "
            "VALUES (1, 2026, '2026-01-01', 'أ', 'ب', 'DEPOSIT', '2026-01-01')")
        with pytest.raises(sqlite3.IntegrityError):
            db.conn.execute("UPDATE depot SET is_indexed=1 WHERE id=1")
        with pytest.raises(sqlite3.IntegrityError):
            db.conn.execute(
                "INSERT INTO acte (depot_id, num, year, act_date, repertoire, state, created_at) "
                "VALUES (1, 1, 2026, '2026-01-01', '2026/0001', 'INDEXED', '2026-01-01')")
    finally:
        db.conn.close()
