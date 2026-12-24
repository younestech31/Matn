"""Vault encryption, PII inventory, audit, RBAC roles, office identity, limits, and licensing."""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any

from .. import crypto, lifecycle, licensing, security
from ..crypto import CryptoError
from ..db import sha256_hex, utcnow
from ..lifecycle import Actor
from .common import IDENTITY_LABELS, IDENTITY_REQUIRED, EngineError

DEFAULT_IDLE_LOCK_MINUTES = 15


class SecurityServiceMixin:
    def _setup_auto_vault(self) -> None:
        """Initialize a new office only; never migrate existing user data implicitly."""
        import secrets
        from .. import system_secrets

        if not crypto.HAVE_AESGCM:
            self.auto_vault_status = "unavailable"
            return
        account = system_secrets.new_id()
        recovery = secrets.token_urlsafe(32)
        try:
            system_secrets.store(account, recovery)
        except system_secrets.SecretStoreUnavailable:
            self.auto_vault_status = "unavailable"
            return
        self.settings.set("security.auto_vault.id", account)
        self.settings.set("security.auto_vault.state", "pending")
        try:
            self.setup_encryption(recovery)
            self.settings.set("security.auto_vault.recovery_pending", "1")
            self.settings.set("security.auto_vault.state", "active")
        except Exception as exc:
            raise EngineError(
                "تعذّر إكمال إعداد التشفير التلقائي؛ البيانات لم تُحذف. لا تعِد التهيئة قبل فحص الحالة"
            ) from exc
        self.auto_vault_status = "active"

    # ====================================================================== #
    # تشفير في حالة السكون (ADR-011)
    # ====================================================================== #
    def setup_encryption(self, passphrase: str) -> dict:
        """تفعيل التشفير لأول مرة: يولّد مفتاح بيانات ويلفّه بعبارة المرور."""
        if self.keyring.configured:
            raise EngineError("التشفير مفعّل مسبقًا — استخدم unlock_encryption")
        self.keyring.setup(passphrase)
        migrated_files = self.vault.reencrypt_all()
        migrated_rows = self.encrypt_existing_pii()
        remaining = self.vault.inventory()["plaintext"]
        if remaining:
            raise EngineError(
                "ترحيل غير مكتمل: ملفات ما زالت غير مشفّرة: " + ", ".join(remaining[:5])
            )
        self.audit.append(
            "local",
            "crypto.setup",
            "system",
            0,
            f"scheme={crypto.scheme_name()} files={migrated_files} rows={migrated_rows}",
            "SEC-06",
        )
        return {
            "scheme": crypto.scheme_name(),
            "migrated_files": migrated_files,
            "migrated_rows": migrated_rows,
        }

    def unlock_encryption(self, passphrase: str) -> bool:
        """فتح الخزنة — والمحاولة الفاشلة تُسجَّل أيضًا (SEC-06)."""
        try:
            self.keyring.unlock(passphrase)
        except Exception:
            self.audit.append(
                "local", "crypto.unlock_failed", "system", 0, "wrong passphrase", "SEC-06"
            )
            raise
        self.audit.append("local", "crypto.unlock", "system", 0, "ok", "SEC-06")
        return True

    def idle_lock_minutes(self) -> int:
        """دقائق الترك قبل القفل التلقائي؛ الافتراضي 15 دقيقة (0 = معطّل صراحةً)."""
        raw = self.settings.get("security.idle_lock_minutes")
        if raw is None or not str(raw).strip():
            return DEFAULT_IDLE_LOCK_MINUTES
        try:
            return max(0, int(raw))
        except ValueError:
            return DEFAULT_IDLE_LOCK_MINUTES

    def set_idle_lock_minutes(self, minutes: int) -> int:
        value = int(minutes)
        if value < 0 or value > 240:
            raise EngineError("مدة القفل عند الترك بين 0 و240 دقيقة (0 = معطّل)")
        self.settings.set("security.idle_lock_minutes", str(value))
        self.audit.append(
            "local", "security.idle_lock", "system", 0, f"minutes={value}", "SEC-06"
        )
        return value

    IMMUTABLE_PII_TABLES = ("attestation", "audit_log")

    def encrypt_existing_pii(self) -> int:
        """ترحيل بيانات كُتبت قبل تفعيل التشفير."""
        from ..crypto import PII_COLUMNS

        self.keyring.require_unlocked()
        migrated = 0
        for table, cols in PII_COLUMNS.items():
            present = {
                row[1]
                for row in self.db.conn.execute(f"PRAGMA table_info('{table}')")
            }
            if not present:
                continue
            readable = [col for col in cols if col in present]
            if table == "audit_log":
                migrated += self._reseal_audit_chain(readable)
                continue
            if table in self.IMMUTABLE_PII_TABLES:
                migrated += self._reseal_immutable(table, readable)
                continue
            for row in self.db.conn.execute(
                f"SELECT id, {', '.join(readable)} FROM {table}"
            ):
                updates = {}
                for col in readable:
                    value = row[col]
                    if (
                        isinstance(value, str)
                        and value
                        and not crypto.is_sealed_text(value)
                    ):
                        updates[col] = self.keyring.encrypt_text(value, f"{table}.{col}")
                if updates:
                    assignments = ", ".join(f"{k}=?" for k in updates)
                    self.db.conn.execute(
                        f"UPDATE {table} SET {assignments} WHERE id=?",
                        (*updates.values(), row["id"]),
                    )
                    migrated += 1
        self.audit.append(
            "local", "crypto.migrate_pii", "system", 0, f"rows={migrated}", "SEC-06"
        )
        return migrated

    def _reseal_audit_chain(self, _cols: list[str]) -> int:
        rows = self.db.raw_rows("SELECT * FROM audit_log ORDER BY id")
        if not rows:
            return 0
        pending = [
            row
            for row in rows
            if isinstance(row["detail"], str)
            and row["detail"]
            and not crypto.is_sealed_text(row["detail"])
        ]
        if not pending:
            return 0
        triggers = [
            row[0]
            for row in self.db.conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='audit_log'"
            )
            if row[0]
        ]
        for sql in triggers:
            name = sql.split("TRIGGER", 1)[1].split()[0].strip('"')
            self.db.conn.execute(f'DROP TRIGGER IF EXISTS "{name}"')
        prev = "GENESIS"
        for row in rows:
            detail = row["detail"]
            if isinstance(detail, str) and detail and not crypto.is_sealed_text(detail):
                detail = self.keyring.encrypt_text(detail, "audit_log.detail")
            payload = (
                f"{prev}|{row['at']}|{row['actor']}|{row['action']}|"
                f"{row['entity']}|{row['entity_id']}|{detail}|{row['req_ref']}"
            )
            entry = sha256_hex(payload.encode("utf-8"))
            self.db.conn.execute(
                "UPDATE audit_log SET detail=?, prev_hash=?, entry_hash=? WHERE id=?",
                (detail, prev, entry, row["id"]),
            )
            prev = entry
        for sql in triggers:
            self.db.conn.execute(sql)
        return len(pending)

    def _reseal_immutable(self, table: str, cols: list[str]) -> int:
        if not cols:
            return 0
        rows = self.db.conn.execute(f"SELECT * FROM {table}").fetchall()
        pending = [
            row
            for row in rows
            if any(
                isinstance(row[col], str)
                and row[col]
                and not crypto.is_sealed_text(row[col])
                for col in cols
            )
        ]
        if not pending:
            return 0
        ddl = self.db.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()[0]
        triggers = [
            row[0]
            for row in self.db.conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name=?",
                (table,),
            ).fetchall()
            if row[0]
        ]
        tmp = f"_{table}_reseal"
        self.db.conn.execute(f"DROP TABLE IF EXISTS {tmp}")
        self.db.conn.execute(
            ddl.replace(f'CREATE TABLE "{table}"', f'CREATE TABLE "{tmp}"', 1)
            .replace(f"CREATE TABLE {table}", f"CREATE TABLE {tmp}", 1)
            .replace(f"CREATE TABLE IF NOT EXISTS {table}", f"CREATE TABLE IF NOT EXISTS {tmp}", 1)
        )
        names = [row[1] for row in self.db.conn.execute(f"PRAGMA table_info('{tmp}')")]
        marks = ", ".join("?" for _ in names)
        self.db.conn.execute("PRAGMA foreign_keys=OFF")
        try:
            for row in rows:
                values = []
                for name in names:
                    value = row[name]
                    if (
                        name in cols
                        and isinstance(value, str)
                        and value
                        and not crypto.is_sealed_text(value)
                    ):
                        value = self.keyring.encrypt_text(value, f"{table}.{name}")
                    values.append(value)
                self.db.conn.execute(
                    f"INSERT INTO {tmp} ({', '.join(names)}) VALUES ({marks})", values
                )
            self.db.conn.execute(f"DROP TABLE {table}")
            self.db.conn.execute(f"ALTER TABLE {tmp} RENAME TO {table}")
            for sql in triggers:
                self.db.conn.execute(sql)
        finally:
            self.db.conn.execute("PRAGMA foreign_keys=ON")
        return len(pending)

    @property
    def locked(self) -> bool:
        """هل القاعدة مشفّرة ومقفلة الآن (تحتاج عبارة المرور قبل أي قراءة)؟"""
        return self.keyring.configured and not self.keyring.unlocked

    def lock_encryption(self) -> None:
        self.keyring.lock()

    def rotate_passphrase(self, current: str, new: str, actor: str = "local") -> dict:
        """تغيير عبارة المرور مع التحقق."""
        if self.settings.get("security.auto_vault.id"):
            raise EngineError("لا يمكن تغيير رمز الاسترداد من إعدادات الخزنة القديمة")
        if not self.keyring.configured:
            raise EngineError("التشفير غير مفعّل — لا عبارة مرور لتغييرها")
        if len((new or "").strip()) < 8:
            raise EngineError("عبارة المرور الجديدة قصيرة: 8 محارف على الأقل")
        try:
            self.keyring.change_passphrase(current, new)
        except (ValueError, CryptoError) as exc:
            raise EngineError("عبارة المرور الحالية غير صحيحة") from exc
        self.keyring.lock()
        try:
            self.keyring.unlock(new)
        except (ValueError, CryptoError) as exc:  # pragma: no cover - دفاع
            raise EngineError("تعذّر التحقق من عبارة المرور الجديدة") from exc
        self.audit.append(
            actor,
            "crypto.rotate",
            "system",
            0,
            f"scheme={crypto.scheme_name()} files_untouched=1",
            "SEC-06",
        )
        return {"rotated": True, "scheme": crypto.scheme_name()}

    # ====================================================================== #
    # فحص الصحة
    # ====================================================================== #
    def _archive_folders(self) -> list[str]:
        root = self.vault.root / "archive"
        if not root.exists():
            return []
        return sorted(
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_dir() and (p / "manifest.json").exists()
        )

    def health_check(self, allow_unencrypted: bool = False) -> dict:
        """حكم واحد على النظام: السلسلة، الترقيم، المرفقات، الأرشيف، التشفير."""
        report: dict[str, Any] = {}
        checks: list[dict] = []

        def note(name: str, label: str, ok: bool, detail: str = "") -> None:
            checks.append({
                "name": name,
                "label": label,
                "status": "ok" if ok else "error",
                "detail": detail,
            })

        audit_ok, audit_msg = self.verify_audit()
        report["audit_chain"] = {"ok": audit_ok, "detail": audit_msg}
        note("audit_chain", "سلسلة التدقيق", audit_ok, audit_msg)

        chain = self.verify_numbering_chain()
        report["numbering_chain"] = chain
        note(
            "numbering_chain",
            "سلسلة الترقيم",
            bool(chain["ok"]),
            f"{len(chain.get('issues', []))} ملاحظة" if not chain["ok"] else "",
        )

        problems: list[dict] = []
        for depot in self.depots.all():
            result = self.verify_attachments(depot["id"])
            for problem in result.get("problems", []):
                problems.append({"depot": depot["id"], **problem})
        report["attachments"] = {"ok": not problems, "problems": problems}
        note(
            "attachments",
            "مرفقات الملفات",
            not problems,
            f"{len(problems)} مرفقًا مخالفًا" if problems else "",
        )

        archives = []
        for folder in self._archive_folders():
            result = self.verify_archive(folder)
            archives.append({"folder": folder, **result})
        identity = self.identity_status()
        report["identity"] = identity
        note(
            "identity",
            "هوية المكتب",
            bool(identity["complete"]),
            "ناقص: " + "، ".join(identity["missing"])
            if identity["missing"]
            else identity["name_ar"],
        )

        report["archives"] = archives
        archives_ok = all(item["ok"] for item in archives)
        note(
            "archives",
            "حزم الأرشيف",
            archives_ok,
            f"{len([a for a in archives if not a['ok']])} حزمة مخالفة"
            if not archives_ok
            else f"{len(archives)} حزمة سليمة",
        )

        status = self.encryption_status()
        report["encryption"] = status
        if not status["configured"]:
            enc_ok = allow_unencrypted
            report["encryption_verdict"] = (
                "غير مفعّل — مسموح لبيانات العرض فقط"
                if allow_unencrypted
                else "غير مفعّل: لا يجوز إصدار حكم سليم على قاعدة غير مشفّرة"
            )
        elif (
            status["vault_plaintext_files"]
            or status["pii_values"]
            or status["pii_unscanned"]
            or status["pii_unclassified"]
        ):
            parts = []
            if status["vault_plaintext_files"]:
                parts.append(
                    f"{status['vault_plaintext_files']} ملفًا غير مشفّر: "
                    + ", ".join(status["vault_plaintext_sample"])
                )
            if status["pii_values"]:
                parts.append(
                    f"{status['pii_values']} قيمة شخصية صريحة في القاعدة: "
                    + ", ".join(status["pii_plaintext"][:5])
                )
            if status["pii_unscanned"]:
                parts.append("ما لم يُفحص: " + ", ".join(status["pii_unscanned"][:5]))
            if status["pii_unclassified"]:
                parts.append("جداول غير مصنَّفة: " + ", ".join(status["pii_unclassified"][:5]))
            enc_ok = False
            report["encryption_verdict"] = " | ".join(parts)
        else:
            enc_ok = True
            report["encryption_verdict"] = "مفعّل وكل ملفات الخزنة مشفّرة"
        note("encryption", "التشفير", enc_ok, report["encryption_verdict"])

        report["roles_enabled"] = self.settings.users_enabled()
        report["checks"] = checks
        report["ok"] = all(check["status"] == "ok" for check in checks)
        return report

    def pii_inventory(self) -> dict:
        """جرد أعمدة PII."""
        report = self.db.plaintext_pii()
        locations = [
            f"{item['table']}.{item['column']}#{item['row']}"
            for item in report["locations"][:20]
        ]
        ok = (
            not report["locations"]
            and not report["unscanned"]
            and not report["unclassified"]
        )
        return {
            "plaintext_values": len(report["locations"]),
            "locations": locations,
            "unscanned": report["unscanned"],
            "unclassified": report["unclassified"],
            "checked": report["checked"],
            "ok": ok,
        }

    def encryption_status(self) -> dict:
        """حالة حقيقية: تُفحص الملفات على القرص وأعمدة PII، لا مجرّد علم التفعيل."""
        inventory = self.vault.inventory()
        pii = self.pii_inventory()
        return {
            "configured": self.keyring.configured,
            "unlocked": self.keyring.unlocked,
            "scheme": crypto.scheme_name(),
            "vault_encrypted": inventory["encrypted"],
            "vault_files": inventory["files"],
            "vault_plaintext_files": len(inventory["plaintext"]),
            "vault_plaintext_sample": inventory["plaintext"][:10],
            "pii_values": pii["plaintext_values"],
            "pii_plaintext": pii["locations"],
            "pii_unscanned": pii["unscanned"],
            "pii_unclassified": pii["unclassified"],
            "pii_checked": pii["checked"],
            "pii_ok": pii["ok"],
        }

    # ====================================================================== #
    # الأدوار والصلاحيات (REQ-ROLE-01 — قدرة داخلية معطّلة في النسخة أحادية المستخدم)
    # ====================================================================== #
    # المنتج المعلَن والموزّع أحادي المستخدم فقط؛ هذه الدوال غير مكشوفة عبر جسر
    # الواجهة (ce_methods.json) ومحظورة نهائيًا داخل النسخة المجمّعة (frozen).
    def enable_users(self, enabled: bool = True) -> None:
        if enabled and licensing.is_frozen_build():
            raise EngineError("تعدد المستخدمين والأدوار معطّل نهائيًا في الإصدار المكتبي أحادي المستخدم")
        self._require("admin")
        self.settings.set("users.enabled", "1" if enabled else "0")
        self.audit.append(
            "local", "users.toggle", "system", 0, f"enabled={int(enabled)}", "REQ-ROLE-01"
        )

    def create_user(
        self, username: str, password: str, role: str, display_name: str = ""
    ) -> int:
        if licensing.is_frozen_build():
            raise EngineError("تعدد المستخدمين والأدوار معطّل نهائيًا في الإصدار المكتبي أحادي المستخدم")
        self._require("admin")
        if role not in lifecycle.ROLE_PERMISSIONS:
            raise EngineError(f"دور غير معروف: {role}")
        existing = self.users.by_username(username)
        if existing:
            raise EngineError("اسم المستخدم مستعمل")
        user_id = self.users.create(
            username=username,
            display_name=display_name or username,
            password_hash=security.hash_password(password),
            role=role,
            enabled=1,
            created_at=utcnow(),
        )
        self.audit.append(
            "local", "user.create", "app_user", user_id, f"{username}/{role}", "REQ-ROLE-01"
        )
        return user_id

    def login(self, username: str, password: str) -> Actor:
        if licensing.is_frozen_build():
            raise EngineError("تعدد المستخدمين والأدوار معطّل نهائيًا في الإصدار المكتبي أحادي المستخدم")
        row = self.users.by_username(username)
        if row is None or not row["enabled"]:
            raise EngineError("مستخدم غير موجود أو معطّل")
        if not security.verify_password(password, row["password_hash"]):
            self.audit.append(
                username, "user.login_failed", "app_user", row["id"], "", "REQ-ROLE-01"
            )
            raise EngineError("كلمة المرور غير صحيحة")
        self._actor = Actor(username=username, role=row["role"], users_enabled=True)
        self.audit.append(
            username, "user.login", "app_user", row["id"], row["role"], "REQ-ROLE-01"
        )
        return self._actor

    def logout(self) -> None:
        if self._actor:
            self.audit.append(
                self._actor.username, "user.logout", "app_user", 0, "", "REQ-ROLE-01"
            )
        self._actor = None

    def current_actor(self) -> Actor | None:
        return self._actor

    def can(self, permission: str) -> bool:
        return self.actor().can(permission)

    # -------------------------------------------------------------- audit utilities
    def audit_entries(self, limit: int = 100) -> list[dict]:
        return self.audit.entries(limit)

    def verify_audit(self) -> tuple[bool, str]:
        return self.audit.verify_chain()

    def export_audit(self, dest: pathlib.Path | str, depot_id: int | None = None) -> dict:
        """تصدير تدقيقي قابل للتحقق."""
        dest = pathlib.Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        entries = [dict(r) for r in self.db.query("SELECT * FROM audit_log ORDER BY id")]
        payload: dict[str, Any] = {
            "exported_at": utcnow(),
            "entries": entries,
            "chain": dict(zip(("ok", "message"), self.verify_audit())),
            "numbering_chain": self.verify_numbering_chain(),
        }
        if depot_id is not None:
            acte = self.actes.by_depot(depot_id)
            draft_ids = [d["id"] for d in self.brouillons.versions_by_depot(depot_id)]
            revisions = []
            for draft_id in draft_ids:
                for row in self.db.query(
                    "SELECT * FROM revision WHERE brouillon_id=? ORDER BY id",
                    (draft_id,),
                ):
                    revisions.append(dict(row))
            if draft_ids or acte:
                payload["depot"] = {
                    "acte": dict(acte) if acte else None,
                    "attestations": self.attestations.all_for_depot(depot_id),
                    "revisions": revisions,
                    "history": self.revision_history(depot_id),
                }
        blob = json.dumps(
            payload, ensure_ascii=False, indent=2, default=str
        ).encode("utf-8")
        envelope = {
            "format": "ce-audit-1",
            "entries": len(entries),
            "sha256": sha256_hex(blob),
            "chain_ok": payload["chain"]["ok"],
        }
        dest.write_text(
            json.dumps({**envelope, "payload": payload}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.audit.append(
            "local",
            "audit.export",
            "system",
            0,
            f"file={dest.name} sha256={envelope['sha256'][:16]}…",
            "REQ-AUD-01",
        )
        return {
            "path": str(dest),
            "entries": len(entries),
            "sha256": envelope["sha256"],
            "chain_ok": envelope["chain_ok"],
        }

    # ====================================================================== #
    # هوية المكتب والحدود والترخيص المرتبط بالجهاز
    # ====================================================================== #
    IDENTITY_FIELDS = (
        "name_ar",
        "name_fr",
        "addr_ar",
        "addr_fr",
        "wilaya",
        "baladia",
        "tasjil_office",
        "tel",
        "fax",
        "mail",
    )

    def limits(self) -> dict:
        """حدود النظام المعلنة (المصدر الوحيد: `ce.limits`)."""
        from .. import limits as limits_module

        return limits_module.summary()

    def identity_status(self) -> dict:
        """هل يعرّف المكتب نفسه؟ وما الناقص بأسمائه العربية؟"""
        office = self.office.get_office()
        missing = [
            IDENTITY_LABELS[key]
            for key in IDENTITY_REQUIRED
            if not str(office.get(key) or "").strip()
        ]
        return {
            "complete": not missing,
            "missing": missing,
            "name_ar": office.get("name_ar") or "",
            "name_fr": office.get("name_fr") or "",
            "wilaya": office.get("wilaya") or "",
        }

    def save_office_identity(self, fields: dict, actor: str = "local") -> dict:
        """يحفظ الهوية بعد التحقّق منها، ويرفض الحفظ الناقص أو المشوّه."""
        clean = {
            key: str(fields.get(key, "") or "").strip()
            for key in self.IDENTITY_FIELDS
            if key in fields
        }
        merged = dict(self.office.get_office())
        merged.update(clean)

        missing = [
            IDENTITY_LABELS[key]
            for key in IDENTITY_REQUIRED
            if not str(merged.get(key) or "").strip()
        ]
        if missing:
            raise EngineError("هوية المكتب ناقصة: " + "، ".join(missing))

        mail = str(merged.get("mail") or "").strip()
        if mail and (
            "@" not in mail
            or mail.startswith("@")
            or mail.endswith("@")
            or " " in mail
        ):
            raise EngineError("البريد الإلكتروني غير صالح (يجب أن يحتوي @ بلا فراغ)")
        for key in ("tel", "fax"):
            value = str(merged.get(key) or "").strip()
            if value and not re.fullmatch(r"[0-9+()\-\s.]{4,}", value):
                raise EngineError(f"{IDENTITY_LABELS[key]} غير صالح: أرقام ورموز فقط")

        self.office.save_office(**clean)
        self.audit.append(
            actor,
            "office.identity_saved",
            "office",
            1,
            "fields=" + ",".join(sorted(clean)) if clean else "fields=none",
            "REQ-OPS-06",
        )
        return self.identity_status()

    def _license_manager(self) -> licensing.LicenseManager:
        return licensing.LicenseManager(self.data_dir)

    def license_status(self, public_key_b64: str | None = None) -> dict[str, Any]:
        info = self._license_manager().status(public_key_b64=public_key_b64)
        paused = bool(licensing.LICENSING_ENFORCEMENT_PAUSED)
        info["enforcement_paused"] = paused
        info["enforced"] = False if paused else bool(
            licensing.is_frozen_build() or getattr(self, "enforce_license", False)
        )
        return info

    def activation_request(self, office_name: str = "") -> dict[str, Any]:
        resolved_office = str(office_name or "").strip()
        if not resolved_office and not self.locked:
            try:
                office = self.office.get_office() or {}
                resolved_office = str(office.get("name_ar") or office.get("name_fr") or "").strip()
            except Exception:
                resolved_office = ""
        return licensing.build_activation_request(office_name=resolved_office)

    def require_active_license(self, action_label: str = "التصدير والتسليم") -> dict[str, Any]:
        if licensing.LICENSING_ENFORCEMENT_PAUSED:
            return {"enforced": False, "enforcement_paused": True, "licensed": True}
        if not licensing.is_frozen_build() and not getattr(self, "enforce_license", False):
            return {"enforced": False, "licensed": True}
        status = self.license_status()
        if not status.get("licensed"):
            if not self.locked:
                self.audit.append(
                    "local",
                    "license.blocked",
                    "license",
                    0,
                    f"action={action_label} status={status.get('status', '')}",
                    "REQ-LIC-01",
                )
            reason = status.get("error") or "لا يوجد ترخيص نشط مربوط بهذا الجهاز"
            raise EngineError(
                f"يتطلب {action_label} ترخيصًا صالحًا لهذا الجهاز ({reason}) "
                "— فعّل الترخيص من الإعدادات ← ترخيص الجهاز"
            )
        return status

    def activate_license(
        self, content: str, public_key_b64: str | None = None
    ) -> dict[str, Any]:
        try:
            info = self._license_manager().activate(
                content, public_key_b64=public_key_b64
            )
        except ValueError as exc:
            raise EngineError(str(exc)) from exc
        if not self.locked:
            self.audit.append(
                "local",
                "license.activated",
                "license",
                0,
                f"id={info.get('license_id', '')} edition={info.get('edition', '')}",
                "REQ-LIC-01",
            )
        return info

    def deactivate_license(
        self, public_key_b64: str | None = None
    ) -> dict[str, Any]:
        try:
            res = self._license_manager().deactivate(public_key_b64=public_key_b64)
        except ValueError as exc:
            raise EngineError(str(exc)) from exc
        receipt = res.get("transfer_receipt") or {}
        if not self.locked:
            self.audit.append(
                "local",
                "license.deactivated",
                "license",
                0,
                f"id={receipt.get('license_id', '')} receipt={str(receipt.get('receipt_sha256', ''))[:16]}",
                "REQ-LIC-01",
            )
        return res
