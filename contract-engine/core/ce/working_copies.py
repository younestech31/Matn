"""Centralized local working copy lifecycle manager (Python-only filesystem layer).

Design rules:
  * Working copies live in a dedicated local directory outside the Vault and
    completely separate from the 17 official source templates.
  * Each (depot_id, template_key) maps to ONE stable file path keyed by
    internal numeric ID and year — never by party names alone.
  * Every write is atomic (temp file in the same directory -> fsync -> SHA-256
    verify -> os.replace) so a crash or lock never leaves a partial/corrupted file.
  * External modifications (file edited in Microsoft Word outside Matn) are
    detected by comparing the on-disk SHA-256 against the last engine-written
    SHA-256, and silent overwrites are strictly blocked.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
import pathlib
import platform
import subprocess
import uuid

from .db import sha256_hex


class WorkingCopyError(RuntimeError):
    """Base error for working copy filesystem operations."""


class WorkingCopyLockedError(WorkingCopyError):
    """Raised when the target DOCX is locked (e.g. currently open in Word)."""


class WorkingCopyExternallyModifiedError(WorkingCopyError):
    """Raised when the on-disk working copy differs from the last engine SHA-256."""

    def __init__(self, message: str, *, path: pathlib.Path, disk_sha256: str, expected_sha256: str) -> None:
        super().__init__(message)
        self.path = path
        self.disk_sha256 = disk_sha256
        self.expected_sha256 = expected_sha256


class WorkingCopyOrphanedError(WorkingCopyExternallyModifiedError):
    """Raised when a file exists at the expected working-copy path but the engine
    has NO record of it (no DB row, no legacy SHA-256).

    This is the orphan case: a leftover file from a previous install, a lost DB
    record, or a file the user placed there themselves. It must never be
    silently overwritten — only an explicit ``backup_external=True`` decision
    (the UI preservation choice) may replace it, and only after a durable
    backup copy is kept next to it.
    """


class WorkingCopyPathError(PermissionError):
    """Raised when a path escapes the managed Matn working copies root."""


def default_working_root() -> pathlib.Path:
    """Resolve the default local directory for Matn working copies."""
    env = os.environ.get("MATN_WORKING_DIR", "").strip()
    if env:
        return pathlib.Path(env).expanduser()
    return pathlib.Path.home() / "Documents" / "Matn" / "نسخ العمل"


def working_filename(template_key: str = "acte") -> str:
    """Return a clean, stable filename for a given template key."""
    key = (template_key or "acte").strip()
    if key == "acte":
        return "نسخة العمل.docx"
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in key).strip("_") or "doc"
    return f"نسخة العمل - {safe}.docx"


def build_rel_path(year: int, ref_no: int, template_key: str = "acte") -> str:
    """Build the relative path inside the working copies root.

    Uses year and internal numeric reference (e.g. ``2026/125-2026/نسخة العمل.docx``)
    so contracts with similar party names never collide.
    """
    return f"{int(year)}/{int(ref_no)}-{int(year)}/{working_filename(template_key)}"


def resolve_safe_path(root: pathlib.Path, rel_path: str) -> pathlib.Path:
    """Resolve ``rel_path`` under ``root`` and reject traversal or symlink escapes."""
    raw = str(rel_path).replace("\\", "/")
    pure = pathlib.PurePosixPath(raw)
    segments = raw.split("/")
    if pure.is_absolute() or not pure.parts or any(s in ("..", ".", "") for s in segments):
        raise WorkingCopyPathError(f"مسار نسخة العمل غير صالح أو خارج المجلد المخصص: {rel_path}")
    resolved_root = pathlib.Path(root).resolve()
    candidate = (resolved_root / pure).resolve()
    if not candidate.is_relative_to(resolved_root):
        raise WorkingCopyPathError(f"مسار نسخة العمل خارج المجلد المخصص (محاولة تجاوز أو رابط رمزي): {rel_path}")
    return candidate


def file_sha256(path: pathlib.Path) -> str:
    """Compute SHA-256 hex digest of an existing file."""
    return sha256_hex(path.read_bytes())


@dataclass
class WriteResult:
    abs_path: pathlib.Path
    rel_path: str
    sha256: str
    bytes: int
    backup_path: str = ""


def _backup_external_file(target: pathlib.Path) -> pathlib.Path:
    """Create a unique, durable backup of an externally modified file."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    unique = uuid.uuid4().hex[:8]
    backup = target.with_name(
        f"{target.stem}_نسخة_خارجية_{stamp}_{unique}{target.suffix}"
    )
    try:
        # Exclusive creation prevents a same-second backup from overwriting an earlier one.
        with backup.open("xb") as handle:
            handle.write(target.read_bytes())
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        backup.unlink(missing_ok=True)
        raise
    return backup


def atomic_write(
    root: pathlib.Path,
    rel_path: str,
    payload: bytes,
    *,
    expected_existing_sha256: str = "",
    backup_external: bool = False,
) -> WriteResult:
    """Write ``payload`` atomically to ``root/rel_path`` with external-edit and lock protection.

    Orphan rule: when the target file already exists but the caller has no
    recorded SHA-256 for it (``expected_existing_sha256`` empty — no DB record),
    the write is refused unless the caller makes the explicit preservation
    decision via ``backup_external=True`` (which first keeps a durable backup).
    A missing target file is the only case a first write proceeds silently.
    """
    target = resolve_safe_path(root, rel_path)
    expected_new_sha = sha256_hex(payload)
    backup_path_str = ""

    # External modification / orphan protection
    if target.exists():
        if not target.is_file():
            raise WorkingCopyError(f"المسار ليس ملفًا صالحًا: {target}")
        disk_sha = file_sha256(target)
        if not expected_existing_sha256:
            # Orphan: a file is present where the engine expects its working
            # copy, but no record proves the engine wrote it. Never overwrite
            # it silently — require the explicit preservation decision.
            if not backup_external:
                raise WorkingCopyOrphanedError(
                    "يوجد ملف نسخة عمل في المسار المتوقع دون سجل مقابل له في قاعدة البيانات "
                    "(ملف يتيم من نسخة سابقة أو فقدان سجل) — لن يُستبدل تلقائيًا حفاظًا عليه. "
                    "اختر «الاحتفاظ بنسخة خارجية والتحديث» أو ألغِ العملية.",
                    path=target,
                    disk_sha256=disk_sha,
                    expected_sha256="",
                )
            backup_path_str = str(_backup_external_file(target))
        elif disk_sha != expected_existing_sha256:
            if not backup_external:
                raise WorkingCopyExternallyModifiedError(
                    "تم تعديل ملف نسخة العمل خارج برنامج مَتْن — لن يُستبدل تلقائيًا حفاظًا على تعديلاتك. "
                    "اختر «الاحتفاظ بنسخة خارجية والتحديث» أو ألغِ العملية.",
                    path=target,
                    disk_sha256=disk_sha,
                    expected_sha256=expected_existing_sha256,
                )
            backup_path_str = str(_backup_external_file(target))

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:10]}.tmp")
    try:
        with open(tmp, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        tmp_sha = file_sha256(tmp)
        if tmp_sha != expected_new_sha:
            raise WorkingCopyError("فشل التحقق من سلامة الملف المؤقت (عدم تطابق SHA-256)")
        try:
            os.replace(tmp, target)
        except PermissionError as exc:
            raise WorkingCopyLockedError(
                "تعذّر تحديث نسخة العمل لأن الملف مفتوح أو مقفل في برنامج آخر (مثل Microsoft Word). "
                "أغلق الملف ثم أعد المحاولة — تم الإبقاء على آخر نسخة سليمة."
            ) from exc
        except OSError as exc:
            # Windows sharing violation (WinError 32) / lock error (WinError 33)
            if getattr(exc, "winerror", None) in (5, 32, 33):
                raise WorkingCopyLockedError(
                    "تعذّر تحديث نسخة العمل لأن الملف مفتوح أو مقفل في Microsoft Word. "
                    "أغلق الملف ثم أعد المحاولة — تم الإبقاء على آخر نسخة سليمة."
                ) from exc
            raise
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    return WriteResult(
        abs_path=target,
        rel_path=rel_path,
        sha256=expected_new_sha,
        bytes=len(payload),
        backup_path=backup_path_str,
    )


def open_in_default_app(path: pathlib.Path) -> None:
    """Open a DOCX file using the OS default application (e.g. Microsoft Word)."""
    if not path.exists():
        raise WorkingCopyError("ملف نسخة العمل غير موجود على القرص")
    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        raise WorkingCopyError(
            f"تعذّر فتح الملف بالتطبيق الافتراضي (تأكد من تثبيت Microsoft Word أو قارئ DOCX): {exc}"
        ) from exc


def reveal_in_explorer(path: pathlib.Path) -> None:
    """Open the containing folder and highlight the file when supported."""
    if not path.exists():
        raise WorkingCopyError("ملف نسخة العمل غير موجود على القرص")
    system = platform.system()
    try:
        if system == "Windows":
            subprocess.Popen(["explorer", f"/select,{path}"])
        elif system == "Darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
    except OSError as exc:
        raise WorkingCopyError(f"تعذّر فتح مجلد نسخة العمل: {exc}") from exc
