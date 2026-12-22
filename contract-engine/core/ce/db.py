"""SQLite access layer + migrations.

Design notes (see docs/ADR/ADR-002-sqlite-repository.md):
  * SQLite is the single store; every read/write goes through ``ce.repos``.
  * No module outside this package imports ``sqlite3`` (enforced by test).
  * The DB file lives in the application data directory, never in a served path
    (REQ-SEC-01 adapted for a single-user desktop app).
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sqlite3
from datetime import datetime, timezone
from typing import Any, Sequence

SCHEMA_VERSION = "7"
MIGRATIONS_DIR = pathlib.Path(__file__).with_name("migrations")


def utcnow() -> str:
    """Single source of truth for timestamps (ISO-8601, seconds precision)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def app_data_dir() -> pathlib.Path:
    """Resolve the application data directory.

    Overridable through ``CE_DATA_DIR`` (used by tests and by the installer).
    """
    env = os.environ.get("CE_DATA_DIR")
    if env:
        p = pathlib.Path(env).expanduser()
    else:
        p = pathlib.Path.home() / ".local" / "share" / "contract-engine"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _migration_files() -> list[tuple[int, pathlib.Path]]:
    """ملفات الترحيل مع رقمها (0003_x.sql → 3)، مرتّبة."""
    files = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        prefix = path.name.split("_", 1)[0]
        if prefix.isdigit():
            files.append((int(prefix), path))
    return files


def _pending_migrations(current: str | None) -> list[tuple[int, pathlib.Path]]:
    """الترحيلات التي لم تُطبَّق بعد فقط.

    قبل هذا كانت كل الملفات تُنفَّذ عند أي تغيير في الإصدار، فقاعدة في الإصدار 4
    تفشل عند الترقية لأن `ALTER TABLE` في 0003 مُطبَّق سلفًا. الآن يُطبَّق ما رقمه
    أكبر من إصدار القاعدة فقط — والترقية من أي إصدار سابق تمرّ.
    """
    try:
        baseline = int(current) if current else 0
    except ValueError:
        baseline = 0
    return [(number, path) for number, path in _migration_files() if number > baseline]


class Database:
    """Thin wrapper around a single SQLite connection."""

    def __init__(self, path: pathlib.Path | str | None = None) -> None:
        self.path = pathlib.Path(path) if path else app_data_dir() / "engine.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA synchronous = FULL")
        #: optional at-rest cipher (see ce.crypto.Keyring); set by the Engine
        self.keyring = None
        try:
            self.migrate()
            self.integrity = self.quick_check()
        except BaseException:
            # فشل الترحيل أثناء الإقلاع: أغلق الاتصال قبل إعادة الرمي —
            # وإلا يبقى الملف مقفلًا على Windows فلا يُحذف مجلد البيانات المؤقت.
            self.conn.close()
            raise

    # ------------------------------------------------------------------ schema
    def migrate(self) -> None:
        cur = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='meta'")
        current = None
        if cur.fetchone():
            row = self.conn.execute(
                "SELECT value FROM meta WHERE key='schema_version'").fetchone()
            current = row["value"] if row else None
        if current == SCHEMA_VERSION:
            return
        # إعادة بناء الجداول (DROP + RENAME) تتطلب تعطيل فرض المفاتيح الأجنبية،
        # ثم يُفحص التكامل بعدها فحصًا صريحًا — لا نثق بأن الترحيل سليم.
        self.conn.execute("PRAGMA foreign_keys = OFF")
        try:
            for number, sql_file in _pending_migrations(current):
                self.conn.executescript(sql_file.read_text(encoding="utf-8"))
                self.conn.execute(
                    "INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"migration.{number:04d}.applied_at", utcnow()))
            problems = self.conn.execute("PRAGMA foreign_key_check").fetchall()
            if problems:
                raise RuntimeError(
                    "ترحيل غير سليم: مخالفات مفاتيح أجنبية: " +
                    ", ".join(str(dict(row)) for row in problems[:3]))
        finally:
            self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (SCHEMA_VERSION,))

    # --------------------------------------------------------------- utilities
    def execute(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        return self.conn.execute(sql, params)

    def quick_check(self) -> str:
        """فحص سلامة الملف عند الفتح (يكشف تلفًا/انقطاعًا غير نظيف)."""
        row = self.conn.execute("PRAGMA quick_check").fetchone()
        return row[0] if row else "unknown"

    # -- cipher-aware reads -------------------------------------------------
    def _table_of(self, sql: str) -> str:
        """
        اسم الجدول المستهدف من جملة SELECT بسيطة (يكفي لتحديد أعمدة التشفير).
        """
        lowered = sql.lower()
        if "from" not in lowered:
            return ""
        tail = lowered.split("from", 1)[1].strip()
        token = tail.split()[0].strip("\"'`()")
        if "." in token:                      # alias: from depot d
            token = token.split()[0]
        return token

    def plaintext_pii(self) -> dict:
        """جرد فعلي لا يتجاوز ما لم يستطع فحصه.

        يُقرأ من SQLite مباشرةً (يرى WAL أيضًا) وبلا فكّ تشفير، ولا يُعيد القيمة
        نفسها بل موضعها. الأهم: الخطأ لا يُسكَت عنه —
        * عمود مطلوب غير موجود ⇒ `unscanned`
        * جدول غير مصنَّف (لا مشفّر ولا مُعلن خاليًا من PII) ⇒ `unclassified`
        وكلاهما **فشل** في `pii_inventory()`، لأن جردًا لم يفحص كل شيء ليس جردًا.
        """
        from .crypto import NO_PII_TABLES, PII_COLUMNS, is_sealed_text
        found: list[dict] = []
        unscanned: list[str] = []
        checked = 0
        for table, cols in PII_COLUMNS.items():
            present = {row[1] for row in
                       self.conn.execute(f"PRAGMA table_info('{table}')").fetchall()}
            if not present:
                unscanned.append(f"{table} (الجدول مفقود)")
                continue
            for col in cols:
                if col not in present:
                    unscanned.append(f"{table}.{col} (العمود مفقود)")
            readable = [col for col in cols if col in present]
            if not readable:
                continue
            try:
                rows = self.conn.execute(
                    f"SELECT id, {', '.join(readable)} FROM {table}").fetchall()
            except sqlite3.Error as exc:          # جدول بلا عمود id أو قفل/تلف
                unscanned.append(f"{table} ({exc})")
                continue
            for row in rows:
                for col in readable:
                    value = row[col]
                    checked += 1
                    if isinstance(value, str) and value and not is_sealed_text(value):
                        found.append({"table": table, "column": col, "row": row["id"]})

        known = set(PII_COLUMNS) | set(NO_PII_TABLES)
        unclassified = sorted(
            row[0] for row in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'").fetchall()
            if row[0] not in known and not row[0].startswith("_"))
        return {"locations": found, "unscanned": unscanned,
                "unclassified": unclassified, "checked": checked}

    def _guard_locked(self, table: str) -> None:
        """يفشل بصوت عالٍ بدل تسريب نص مشفّر إلى الواجهة (REQ-SEC-06)."""
        kr = self.keyring
        if kr is None or not getattr(kr, "configured", False):
            return
        if getattr(kr, "unlocked", False):
            return
        from .crypto import PII_COLUMNS, REDACTED_WHEN_LOCKED, LockedError
        if table in REDACTED_WHEN_LOCKED:
            return
        if table in PII_COLUMNS:
            raise LockedError(
                "البيانات مشفّرة ومقفلة: أدخل عبارة المرور قبل القراءة (REQ-SEC-06)")

    def _decrypt_rows(self, sql: str, rows: list[sqlite3.Row]) -> list[sqlite3.Row]:
        from .crypto import PII_COLUMNS
        table = self._table_of(sql)
        if table not in PII_COLUMNS:
            return rows
        self._guard_locked(table)
        if self.keyring is None or not getattr(self.keyring, "unlocked", False):
            from .crypto import REDACTED_WHEN_LOCKED
            # الحجب للخزنة المشفّرة المقفلة فقط؛ قاعدة غير مشفّرة تُقرأ كما هي.
            if table in REDACTED_WHEN_LOCKED and getattr(self.keyring, "configured", False):
                out = []
                for row in rows:
                    item = dict(row)
                    for col in ("detail",):
                        if col in item and item[col]:
                            item[col] = ""
                    item["sealed"] = True
                    out.append(item)
                return out
            return rows
        from .crypto import decrypt_row
        out = []
        for row in rows:
            out.append(decrypt_row(self.keyring, table, row))
        return out

    def query(self, sql: str, params: Sequence[Any] = ()) -> list:
        rows = list(self.conn.execute(sql, params).fetchall())
        return self._decrypt_rows(sql, rows)

    def query_one(self, sql: str, params: Sequence[Any] = ()):
        row = self.conn.execute(sql, params).fetchone()
        if row is None:
            return None
        decrypted = self._decrypt_rows(sql, [row])
        return decrypted[0]

    def _with_sealed_defaults(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        """يُدخل قيم DEFAULT النصية للأعمدة المختومة كي تُختم هي أيضًا.

        بدونها يبقى `INSERT` بلا عمود `nationality` مثلًا، فتملأ SQLite القيمة
        الافتراضية `'جزائرية'` **بعد** طبقة التشفير — نص صريح في القاعدة.
        """
        from .crypto import PII_COLUMNS
        cols = PII_COLUMNS.get(table, ())
        missing = [col for col in cols if col not in data]
        if not missing:
            return data
        out = dict(data)
        for row in self.conn.execute(f"PRAGMA table_info('{table}')"):
            name, dflt = row[1], row[4]
            if name not in missing or dflt is None:
                continue
            value = str(dflt).strip()
            if value.startswith("'") and value.endswith("'") and len(value) > 1:
                out[name] = value[1:-1]
        return out

    def insert(self, table: str, data: dict[str, Any]) -> int:
        self._guard_locked(table)
        if self.keyring is not None and getattr(self.keyring, "unlocked", False):
            data = self._with_sealed_defaults(table, data)
            from .crypto import encrypt_row
            data = encrypt_row(self.keyring, table, data)
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        cur = self.conn.execute(
            f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(data.values()))
        return int(cur.lastrowid)

    def upsert(self, table: str, data: dict[str, Any], conflict: Sequence[str],
               update: Sequence[str] = ()) -> None:
        """إدراج/تحديث يمرّ بطبقة التشفير كاملًا (لا SQL خام لأعمدة PII)."""
        self._guard_locked(table)
        if self.keyring is not None and getattr(self.keyring, "unlocked", False):
            from .crypto import encrypt_row
            data = encrypt_row(self.keyring, table, data)
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        targets = list(update) or [c for c in data if c not in conflict]
        assignment = ", ".join(f"{c}=excluded.{c}" for c in targets)
        self.conn.execute(
            f"INSERT INTO {table} ({cols}) VALUES ({marks}) "
            f"ON CONFLICT({', '.join(conflict)}) DO UPDATE SET {assignment}",
            tuple(data.values()))

    def update(self, table: str, pk_col: str, pk_val: Any, data: dict[str, Any]) -> None:
        # جدار الحماية نفسه المطلوب في insert: لا تحديث لجدول حسّاس والخزنة مقفلة،
        # وإلا كُتبت قيم صريحة في القاعدة (بل وفي ملف WAL) بلا تشفير (P0).
        self._guard_locked(table)
        if self.keyring is not None and getattr(self.keyring, "unlocked", False):
            from .crypto import encrypt_row
            data = encrypt_row(self.keyring, table, data)
        assignments = ", ".join(f"{k}=?" for k in data)
        self.conn.execute(
            f"UPDATE {table} SET {assignments} WHERE {pk_col}=?", (*data.values(), pk_val))

    def seal_row(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        """يختم صفًّا قبل كتابته (يُستخدم حين تُحسب البصمة على المخزَّن)."""
        if self.keyring is not None and getattr(self.keyring, "unlocked", False):
            from .crypto import encrypt_row
            return encrypt_row(self.keyring, table, data)
        return data

    def insert_raw(self, table: str, data: dict[str, Any]) -> int:
        """إدراج قيم مختومة مسبقًا — لا يُشفّر ثانيةً ولا يمرّ بالحارس نفسه."""
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        cur = self.conn.execute(
            f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(data.values()))
        return int(cur.lastrowid)

    def raw_rows(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """صفوف كما هي في القرص (بلا فكّ تشفير) — لسجل التدقيق والسلسلة."""
        return list(self.conn.execute(sql, params).fetchall())

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.query_one("SELECT value FROM settings WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def get_json_setting(self, key: str, default: Any = None) -> Any:
        raw = self.get_setting(key)
        return json.loads(raw) if raw else default

    def set_json_setting(self, key: str, value: Any) -> None:
        self.set_setting(key, json.dumps(value, ensure_ascii=False))

    # ------------------------------------------------------------ transactions
    def transaction(self):
        """Context manager for an explicit transaction."""
        return _Tx(self)

    def close(self) -> None:
        self.conn.close()


class _Tx:
    def __init__(self, db: Database) -> None:
        self.db = db

    def __enter__(self) -> Database:
        self.db.conn.execute("BEGIN IMMEDIATE")
        return self.db

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            self.db.conn.execute("COMMIT")
        else:
            self.db.conn.execute("ROLLBACK")
        return False


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def new_uuid() -> str:
    """Opaque file identity (REQ-SEC-01: no guessable names)."""
    import uuid
    return uuid.uuid4().hex
