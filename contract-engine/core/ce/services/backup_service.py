"""Consistent SQLite snapshot backup, encrypted .ceb restore, and office system telemetry."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import re

from .. import crypto, db as db_module
from ..db import sha256_hex, utcnow
from .common import EngineError


class BackupServiceMixin:
    # ------------------------------------------------------------------ OPS-01
    COUNTED_TABLES = (
        "depot",
        "acte",
        "brouillon",
        "brouillon_variable",
        "revision",
        "depot_document",
        "generated_file",
        "attestation",
        "signing_date",
        "delivery",
        "integration_ref",
        "audit_log",
    )

    def _db_snapshot(self) -> tuple[bytes, dict]:
        """لقطة **متسقة** من القاعدة عبر SQLite Online Backup API."""
        import sqlite3

        memory = sqlite3.connect(":memory:")
        try:
            self.db.conn.backup(memory)
            counts: dict[str, int] = {}
            for table in self.COUNTED_TABLES:
                try:
                    counts[table] = int(
                        memory.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    )
                except sqlite3.Error:
                    counts[table] = -1
            try:
                payload = memory.serialize()
            except AttributeError:  # pragma: no cover - Python < 3.11
                import tempfile

                with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as fh:
                    tmp = pathlib.Path(fh.name)
                disk = sqlite3.connect(tmp)
                try:
                    memory.backup(disk)
                finally:
                    disk.close()
                payload = tmp.read_bytes()
                tmp.unlink(missing_ok=True)
        finally:
            memory.close()
        return payload, counts

    def backup(self, dest: pathlib.Path | str, dest_is_zip: bool = False) -> dict:
        """نسخة احتياطية: قاعدة (لقطة متسقة) + خزنة + manifest بالبصمات."""
        import io as _io
        import zipfile

        dest = pathlib.Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        manifest: list[dict] = []
        buffer = _io.BytesIO()
        payload, counts = self._db_snapshot()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("engine.db", payload)
            manifest.append({
                "path": "engine.db",
                "sha256": sha256_hex(payload),
                "bytes": len(payload),
            })
            for path in sorted(self.vault.root.rglob("*")):
                if path.is_symlink():
                    raise EngineError("لا يمكن نسخ الخزنة مع وجود رابط رمزي: " + str(path))
                if not path.is_file():
                    continue
                payload = path.read_bytes()
                rel = path.relative_to(self.data_dir).as_posix()
                zf.writestr(rel, payload)
                manifest.append({
                    "path": rel,
                    "sha256": sha256_hex(payload),
                    "bytes": len(payload),
                })
            zf.writestr(
                "manifest.json",
                json.dumps(
                    {
                        "files": manifest,
                        "counts": counts,
                        "schema_version": db_module.SCHEMA_VERSION,
                        "created_at": utcnow(),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
        inner = buffer.getvalue()

        if self.keyring.configured and dest_is_zip:
            raise EngineError(
                "التشفير مفعّل: لا تُنشأ نسخة ZIP غير مشفّرة. "
                "النسخة الاحتياطية تُكتب دائمًا حاوية .ceb مشفّرة "
                "(لا يوجد مسار تصدير صريح في هذه النسخة)."
            )
        if not self.keyring.configured:
            dest.write_bytes(inner)
            encrypted = False
        else:
            salt = base64.b64decode(self.settings.get("crypto.kdf_salt"))
            wrapped = base64.b64decode(self.settings.get("crypto.wrapped_dek"))
            iterations = int(str(self.settings.get("crypto.kdf")).split("$")[1])
            container = crypto.pack_backup_container(
                self.keyring.require_unlocked(),
                salt,
                wrapped,
                iterations,
                inner,
                {
                    "files": len(manifest),
                    "created_at": utcnow(),
                    "scheme_db": "field-level",
                },
            )
            dest.write_bytes(container)
            encrypted = True
        self.audit.append(
            "local",
            "system.backup",
            "system",
            0,
            f"{dest.name} files={len(manifest)} encrypted={int(encrypted)}",
            "REQ-OPS-01",
        )
        warning = (
            None
            if encrypted
            else "نسخة غير مشفّرة: التشفير غير مفعّل أصلًا في هذه القاعدة"
        )
        return {
            "path": str(dest),
            "files": len(manifest),
            "encrypted": encrypted,
            "warning": warning,
            "bytes": dest.stat().st_size,
            "sha256": sha256_hex(dest.read_bytes()),
            "counts": counts,
        }

    @classmethod
    def restore_backup(
        cls,
        src: pathlib.Path | str,
        target_dir: pathlib.Path | str,
        passphrase: str | None = None,
    ) -> dict:
        """Validate the complete archive in an isolated staging directory before publication."""
        import hashlib
        import io
        import stat
        import tempfile
        import zipfile

        src = pathlib.Path(src)
        target = pathlib.Path(target_dir)
        if target.is_symlink() or (
            target.exists() and (not target.is_dir() or any(target.iterdir()))
        ):
            raise EngineError(
                "مجلد الاستعادة يجب أن يكون جديدًا أو فارغًا، ولا يجوز الكتابة فوق بيانات موجودة"
            )
        max_archive, max_file, max_total, max_entries = (
            1024**3,
            2 * 1024**3,
            4 * 1024**3,
            10000,
        )
        if src.stat().st_size > max_archive:
            raise EngineError("حجم النسخة يتجاوز الحد المسموح للاستعادة")
        blob = src.read_bytes()
        if crypto.is_sealed(blob) or blob.startswith(crypto.MAGIC_BACKUP):
            if not passphrase:
                raise EngineError("نسخة مشفّرة: عبارة المرور مطلوبة")
            inner, header = crypto.unpack_backup_container(blob, passphrase)
        else:
            inner, header = blob, {"format": "plain"}

        def safe_name(name: str) -> bool:
            if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
                return False
            parts = name.split("/")
            return all(
                part not in {"", ".", ".."} and ":" not in part for part in parts
            ) and (
                name in {"engine.db", "manifest.json"}
                or (len(parts) >= 2 and parts[0] == "vault")
            )

        try:
            with zipfile.ZipFile(io.BytesIO(inner)) as zf:
                entries = zf.infolist()
                names = [entry.filename for entry in entries]
                if not entries or len(entries) > max_entries or len(set(names)) != len(names):
                    raise EngineError("أعضاء النسخة مكررة أو تتجاوز الحد المسموح")
                if "manifest.json" not in names or "engine.db" not in names:
                    raise EngineError("النسخة لا تحتوي ملف البيانات أو بيان المحتويات")
                total = 0
                for entry in entries:
                    mode = (entry.external_attr >> 16) & 0xFFFF
                    file_type = stat.S_IFMT(mode)
                    if (
                        not safe_name(entry.filename)
                        or entry.is_dir()
                        or file_type not in (0, stat.S_IFREG)
                        or entry.flag_bits & 1
                    ):
                        raise EngineError("تحتوي النسخة مسارًا أو نوع ملف غير آمن")
                    total += entry.file_size
                    if entry.file_size > max_file or total > max_total:
                        raise EngineError("حجم محتويات النسخة يتجاوز الحد المسموح للاستعادة")
                info = zf.getinfo("manifest.json")
                if info.file_size > 8 * 1024 * 1024:
                    raise EngineError("بيان محتويات النسخة كبير جدًا")
                parsed = json.loads(zf.read(info))
                if isinstance(parsed, dict):
                    manifest = parsed.get("files", [])
                    expected_counts = parsed.get("counts", {})
                    schema_version = parsed.get("schema_version", "")
                else:
                    manifest, expected_counts, schema_version = parsed, {}, ""
                if not isinstance(manifest, list) or not isinstance(expected_counts, dict):
                    raise EngineError("بيان محتويات النسخة غير صالح")
                if any(
                    k not in cls.COUNTED_TABLES or (v is not None and type(v) is not int)
                    for k, v in expected_counts.items()
                ):
                    raise EngineError("عدادات النسخة غير صالحة")
                files = {}
                for item in manifest:
                    if not isinstance(item, dict):
                        raise EngineError("بيان محتويات النسخة غير صالح")
                    name, digest = item.get("path"), item.get("sha256")
                    if (
                        not safe_name(name)
                        or name == "manifest.json"
                        or name in files
                        or not isinstance(digest, str)
                        or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    ):
                        raise EngineError(
                            "بيان محتويات النسخة يتضمن ملفًا غير صالح أو مكررًا"
                        )
                    files[name] = item
                if "engine.db" not in files or set(names) != set(files) | {"manifest.json"}:
                    raise EngineError("أعضاء النسخة لا تطابق بيان المحتويات")

                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(
                    prefix=".matn-restore-", dir=target.parent
                ) as tmp:
                    stage = pathlib.Path(tmp) / "contents"
                    stage.mkdir()
                    (stage / "manifest.json").write_bytes(zf.read(info))
                    for name, item in files.items():
                        dest = stage.joinpath(*name.split("/"))
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        digest = hashlib.sha256()
                        with zf.open(name) as source, dest.open("xb") as output:
                            while True:
                                chunk = source.read(1024 * 1024)
                                if not chunk:
                                    break
                                digest.update(chunk)
                                output.write(chunk)
                        if digest.hexdigest() != item["sha256"]:
                            raise EngineError(
                                f"نسخة تالفة: الملف {name} لا يطابق بصمته"
                            )
                        if "bytes" in item and (
                            type(item["bytes"]) is not int
                            or item["bytes"] != dest.stat().st_size
                        ):
                            raise EngineError(
                                f"نسخة تالفة: حجم الملف {name} غير مطابق"
                            )
                    content = cls._verify_restored_content(stage, expected_counts)
                    if not content["ok"]:
                        raise EngineError(
                            "النسخة المستعادة لا تطابق محتوى النسخة عند أخذها: "
                            + " | ".join(content["problems"])
                        )
                    if target.is_symlink() or (
                        target.exists() and (not target.is_dir() or any(target.iterdir()))
                    ):
                        raise EngineError("مجلد الاستعادة لم يعد فارغًا")
                    if target.exists():
                        target.rmdir()
                    os.replace(stage, target)
        except (zipfile.BadZipFile, UnicodeError, json.JSONDecodeError, KeyError, OSError) as exc:
            raise EngineError("النسخة الاحتياطية غير صالحة أو تعذرت استعادتها") from exc
        return {
            "restored_to": str(target),
            "files": len(manifest),
            "counts": content["counts"],
            "schema_version": schema_version,
            "header": {k: v for k, v in header.items() if k != "wrapped_dek"},
        }

    @staticmethod
    def _verify_restored_content(target: pathlib.Path, expected: dict) -> dict:
        """يتحقق من **المحتوى** لا من الأسماء."""
        import sqlite3

        problems: list[str] = []
        counts: dict[str, int] = {}
        db_file = target / "engine.db"
        if not db_file.exists():
            return {"ok": False, "counts": {}, "problems": ["engine.db مفقود"]}
        con = sqlite3.connect(db_file)
        try:
            check = con.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                problems.append(f"integrity_check: {check}")
            for table, want in expected.items():
                if want is None or want < 0:
                    continue
                try:
                    got = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                except sqlite3.Error as exc:
                    problems.append(f"{table}: {exc}")
                    continue
                counts[table] = got
                if got != want:
                    problems.append(f"{table}: المتوقع {want} والموجود {got}")
        finally:
            con.close()
        return {"ok": not problems, "counts": counts, "problems": problems}

    def system_info(self) -> dict:
        office = self.office.get_office()
        return {
            "data_dir": str(self.data_dir),
            "vault": self.vault.usage(),
            "office_configured": bool(office["name_ar"]),
            "users_enabled": self.settings.users_enabled(),
            "ai_enabled": self.settings.ai_enabled(),
            "db_bytes": (self.data_dir / "engine.db").stat().st_size
            if (self.data_dir / "engine.db").exists()
            else 0,
        }
