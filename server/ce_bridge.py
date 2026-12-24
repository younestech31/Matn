"""JSON-RPC bridge facade around contract-engine's ce.service.Engine.

Reused identically by:
1. Local Express preview server (server.js -> stdin/stdout JSON lines)
2. PySide6 desktop shell (contract-engine/apps/desktop/web_bridge.py -> QWebChannel)

Strictly respects the core facade rule and frozen-draft / audit invariants.
"""
from __future__ import annotations

import base64
import dataclasses
import hashlib
import json
import os
import pathlib
import sys
import tempfile
import uuid
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
_MONO_CORE = ROOT / "contract-engine" / "core"
_PKG_CORE = ROOT.parent / "core"
CE_CORE = _MONO_CORE if _MONO_CORE.is_dir() else _PKG_CORE
if str(CE_CORE) not in sys.path:
    sys.path.insert(0, str(CE_CORE))

from ce import (  # noqa: E402
    arabic_linguist,
    authoring,
    crypto,
    docx_import,
    editor_ops,
    lifecycle,
    library,
    modele_manager,
    party_registry,
)
from ce.service import Engine, EngineError  # noqa: E402

# One explicit allowlist shared by HTTP and the local QWebChannel dispatcher.
ALLOWED_CE_METHODS = frozenset(json.loads((HERE / "ce_methods.json").read_text("utf-8")))

API_VERSION = "1.0"
MAX_REQUEST_BYTES = 16 * 1024 * 1024  # 16 MiB cap for JSON-RPC payloads (legacy base64 params only)
#: Hard cap for files read/written by *path* (the supported UI flow). Reading a
#: file directly in Python avoids the ~33% Base64 inflation and the JSON cap,
#: so scanned PDFs and large backups are bounded by this limit instead.
MAX_FILE_BYTES = 64 * 1024 * 1024

ERROR_INVALID_REQUEST = "INVALID_REQUEST"
ERROR_PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
ERROR_UNKNOWN_METHOD = "UNKNOWN_METHOD"
ERROR_INVALID_PARAMS = "INVALID_PARAMS"
ERROR_LOCKED = "LOCKED"
ERROR_ENGINE_ERROR = "ENGINE_ERROR"
ERROR_INTERNAL = "INTERNAL_ERROR"

ERROR_CODES = (
    ERROR_INVALID_REQUEST,
    ERROR_PAYLOAD_TOO_LARGE,
    ERROR_UNKNOWN_METHOD,
    ERROR_INVALID_PARAMS,
    ERROR_LOCKED,
    ERROR_ENGINE_ERROR,
    ERROR_INTERNAL,
)

# Methods allowed when the vault is locked so the user can inspect status or unlock.
_UNLOCK_ALLOWED_METHODS = frozenset({
    "meta",
    "security_status",
    "unlock_encryption",
    "lock_encryption",
    "license_status",
    "export_activation_request",
    "activate_license",
    "activate_license_file",
})


class RequestValidationError(ValueError):
    """Raised when a raw JSON-RPC request violates the Matn bridge contract."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def error_envelope(code: str, message: str, kind: str = "protocol", req_id: Any = None) -> dict[str, Any]:
    env: dict[str, Any] = {
        "ok": False,
        "api_version": API_VERSION,
        "code": code,
        "kind": kind,
        "error": message,
    }
    if req_id is not None:
        env["id"] = req_id
    return env


def parse_and_validate_request(raw_json: str, max_bytes: int = MAX_REQUEST_BYTES) -> tuple[str, dict[str, Any], Any]:
    """Validate raw JSON text against the typed bridge envelope before dispatch."""
    if not isinstance(raw_json, str):
        raise RequestValidationError(ERROR_INVALID_REQUEST, "طلب غير صالح: النص المتوقع JSON")
    if len(raw_json.encode("utf-8")) > max_bytes:
        raise RequestValidationError(ERROR_PAYLOAD_TOO_LARGE, "حجم الطلب يتجاوز الحد الأقصى المسموح")
    try:
        req = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise RequestValidationError(ERROR_INVALID_REQUEST, f"تنسيق JSON غير صالح: {exc.msg}") from exc
    if not isinstance(req, dict):
        raise RequestValidationError(ERROR_INVALID_REQUEST, "يجب أن يكون الطلب كائن JSON")
    method = req.get("method")
    if not isinstance(method, str) or not method.strip():
        raise RequestValidationError(ERROR_INVALID_REQUEST, "اسم العملية (method) مفقود أو غير صالح")
    params = req.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise RequestValidationError(ERROR_INVALID_PARAMS, "معاملات العملية (params) يجب أن تكون كائن JSON")
    return method.strip(), params, req.get("id")


def _plain(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _plain(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, pathlib.Path):
        return str(obj)
    if isinstance(obj, bytes):
        return base64.b64encode(obj).decode("ascii")
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_plain(v) for v in obj]
    return obj


def _file_sha256(path: pathlib.Path) -> str:
    """Streamed SHA-256 (never loads a whole backup/file into memory)."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BridgeDispatcher:
    """Explicit allowlisted JSON dispatcher over one Engine instance."""

    def __init__(
        self,
        data_dir: pathlib.Path | str,
        demo_mode: bool | None = None,
        *,
        auto_vault: bool | None = None,
        file_roots: list[pathlib.Path | str] | None = None,
    ) -> None:
        self.data_dir = pathlib.Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        # Path-based file I/O policy:
        #  * Desktop (QWebChannel, file_roots=None): the user picked the path in
        #    a native Qt dialog on the GUI thread, so any absolute path the
        #    office user chose is legitimate input/output.
        #  * HTTP preview (stdio bridge behind server.js): file_roots restricts
        #    source/destination paths to server-staged directories
        #    (<data_dir>/uploads and <data_dir>/downloads) so a session token
        #    can never turn into arbitrary local file read/write.
        self.file_roots: tuple[pathlib.Path, ...] | None = (
            None if file_roots is None
            else tuple(pathlib.Path(r).expanduser().resolve() for r in file_roots)
        )
        self.uploads_dir = self.data_dir / "uploads"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.downloads_dir = self.data_dir / "downloads"
        self.downloads_dir.mkdir(parents=True, exist_ok=True)
        if demo_mode is None:
            demo_mode = os.environ.get("MATN_DEMO_MODE", "0").strip().lower() in ("1", "true", "yes")
        self.demo_mode = bool(demo_mode)
        # auto_vault=True هو مسار الإنتاج (تشفير تلقائي عند توفّر مخزن أسرار
        # النظام — Credential Manager على Windows). الاختبارات التي تتوقع
        # محرّكًا غير مُشفًّا تمرّر auto_vault=False صراحةً أو تضبط
        # MATN_AUTO_VAULT=0 في بيئة العمليات الفرعية.
        if auto_vault is None:
            auto_vault = (
                os.environ.get("MATN_AUTO_VAULT", "1").strip().lower()
                not in ("0", "false", "no", "off")
            )
        self.engine = Engine(self.data_dir / "engine.db", auto_vault=bool(auto_vault))
        self._bootstrap()

    def _bootstrap(self) -> None:
        if self.engine.locked:
            return
        self.engine.seed_baseline()
        # الجاهزية = القوالب الرسمية الـ17 كلها مطابقة للبيان ومثبّتة (ADR-018).
        if self.engine.library_status()["pending"]:
            self.engine.install_library()
        status = self.engine.library_status()
        if not status["ready"]:
            faults = [f"{name} ({reason})" for name, reason in status["problems"].items()]
            faults += [key for key in status["pending"] if key not in status["problems"]]
            raise EngineError(
                "مكتبة القوالب الرسمية غير مكتملة — لا يُشغَّل البرنامج قبل إصلاحها "
                f"({status['installed']}/{status['expected']}): " + "، ".join(faults[:8])
            )
        if self.demo_mode and not self.engine.depots.all():
            self.engine.seed_demo_full()

    def op_load_demo_data(self) -> dict[str, Any]:
        """Explicitly load sample demo data ONLY on a completely empty database."""
        if self.engine.depots.all():
            raise EngineError("لا يمكن تحميل البيانات التجريبية لأن قاعدة البيانات تحتوي بالفعل على ملفات")
        depot_id = self.engine.seed_demo_full()
        return {"depot_id": depot_id, "dashboard": self.op_dashboard()}

    def close(self) -> None:
        self.engine.close()

    # ------------------------------------------------------------ path-based file I/O
    def _checked_path(self, raw: str, *, write: bool = False) -> pathlib.Path:
        """Resolve a caller-supplied absolute path and enforce the roots policy."""
        text = str(raw or "").strip()
        if not text:
            raise EngineError("مسار الملف مطلوب")
        path = pathlib.Path(text).expanduser()
        if not path.is_absolute():
            raise EngineError("مسار الملف يجب أن يكون مطلقًا (يُنتقى من حوار نظام التشغيل)")
        resolved = path.resolve()
        if self.file_roots is not None and not any(
            resolved == root or resolved.is_relative_to(root) for root in self.file_roots
        ):
            raise EngineError("مسار الملف خارج المجلدات المسموحة لهذه الجلسة")
        if write:
            if resolved.is_dir():
                raise EngineError("مسار الحفظ يشير إلى مجلد لا ملف")
        elif not resolved.is_file():
            raise EngineError(f"الملف غير موجود: {resolved.name}")
        return resolved

    def _read_source_file(self, raw: str) -> tuple[bytes, pathlib.Path]:
        """Read a picked/staged file in Python (never via the web UI).

        Staged HTTP uploads (under ``<data_dir>/uploads``) are deleted after
        the read so they do not accumulate; user files picked on the desktop
        are never deleted.
        """
        path = self._checked_path(raw)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise EngineError(
                f"حجم الملف يتجاوز الحد الأقصى المسموح ({MAX_FILE_BYTES // (1024 * 1024)} MiB)"
            )
        data = path.read_bytes()
        try:
            if path.is_relative_to(self.uploads_dir.resolve()):
                path.unlink(missing_ok=True)
        except OSError:
            pass
        return data, path

    def _payload_from(self, *, source_path: str = "", content_b64: str = "") -> tuple[bytes, str]:
        """Return (bytes, display filename) from a path or a legacy base64 param."""
        if source_path:
            data, path = self._read_source_file(source_path)
            return data, path.name
        if content_b64:
            return base64.b64decode(str(content_b64).encode("ascii"), validate=True), ""
        raise EngineError("مصدر الملف مطلوب: امسح/اختر ملفًا أولًا (مسار ملف من حوار النظام)")

    def _staged_dest(self, filename: str) -> tuple[pathlib.Path, str]:
        """Destination inside the HTTP downloads staging dir + its data-relative path."""
        safe = pathlib.Path(str(filename or "document.bin")).name or "document.bin"
        subdir = self.downloads_dir / uuid.uuid4().hex
        subdir.mkdir(parents=True, exist_ok=True)
        dest = subdir / safe
        # POSIX separators in the wire format: consumers (server.js
        # path.resolve, tests) must not depend on the host OS separator —
        # on Windows str(Path) would yield backslashes.
        return dest, dest.relative_to(self.data_dir).as_posix()

    def _write_dest_file(self, data: bytes, dest_path: str, filename: str) -> dict[str, Any]:
        """Write ``data`` to a picked destination, or stage it for HTTP download."""
        if len(data) > MAX_FILE_BYTES:
            raise EngineError(
                f"حجم الملف يتجاوز الحد الأقصى المسموح ({MAX_FILE_BYTES // (1024 * 1024)} MiB)"
            )
        sha = hashlib.sha256(data).hexdigest()
        if dest_path:
            dest = self._checked_path(dest_path, write=True)
        else:
            dest, staged_rel = self._staged_dest(filename)
            dest.write_bytes(data)
            return {
                "saved": False, "filename": dest.name, "bytes": len(data),
                "sha256": sha, "staged_rel": staged_rel,
            }
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        return {
            "saved": True, "filename": dest.name, "bytes": len(data),
            "sha256": sha, "abs_path": str(dest),
        }

    def _dest_for_write(self, dest_path: str, filename: str) -> tuple[pathlib.Path, str]:
        """Choose a write destination: picked path or a staged downloads file."""
        if dest_path:
            return self._checked_path(dest_path, write=True), ""
        dest, staged_rel = self._staged_dest(filename)
        return dest, staged_rel

    def _require_draft(self, depot_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
        depot = self.engine.depot(int(depot_id))
        draft = self.engine.brouillons.by_depot(int(depot_id))
        if not draft:
            raise EngineError("لا توجد مسوّدة محفوظة لهذا الملف")
        return depot, draft

    def _require_editable_draft(self, depot_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
        depot, draft = self._require_draft(depot_id)
        if draft.get("frozen"):
            raise EngineError("المسوّدة مجمّدة بعد الاعتماد — افتح مراجعة جديدة للتعديل")
        return depot, draft

    def _clause_meta_key(self, draft_id: int) -> str:
        return f"draft.clause_meta.{int(draft_id)}"

    def _clause_rules_key(self, draft_id: int) -> str:
        return f"draft.clause_rules.{int(draft_id)}"

    def _sync_rule_exclusions(self, depot_id: int, draft_id: int, markdown: str) -> list[int]:
        manual = self.engine.settings.get_json(f"draft.manual_excluded.{draft_id}", [])
        rules = self.engine.settings.get_json(self._clause_rules_key(draft_id), {})
        values = self.engine.variable_values(depot_id)
        combined, hidden_by_rule = editor_ops.effective_exclusions(markdown, manual, rules, values)
        self.engine.set_exclusions(depot_id, combined)
        return hidden_by_rule

    def dispatch(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(method, str) or not method.strip():
            return error_envelope(ERROR_INVALID_REQUEST, "اسم العملية غير صالح", kind="protocol")
        method = method.strip()
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return error_envelope(ERROR_INVALID_PARAMS, "معاملات غير صالحة", kind="params")
        handler = getattr(self, f"op_{method}", None) if method in ALLOWED_CE_METHODS else None
        if handler is None:
            return error_envelope(ERROR_UNKNOWN_METHOD, f"عملية غير مدعومة: {method}", kind="protocol")
        if self.engine.locked and method not in _UNLOCK_ALLOWED_METHODS:
            return error_envelope(
                ERROR_LOCKED,
                "الخزنة مقفلة — أدخل عبارة المرور للمتابعة",
                kind="engine",
            )
        try:
            result = handler(**params)
            return {"ok": True, "api_version": API_VERSION, "result": _plain(result)}
        except (EngineError, ValueError) as exc:
            code = ERROR_LOCKED if "مقفلة" in str(exc) else ERROR_ENGINE_ERROR
            return error_envelope(code, str(exc), kind="engine")
        except TypeError as exc:
            return error_envelope(ERROR_INVALID_PARAMS, f"خطأ في المعاملات: {exc}", kind="params")
        except Exception as exc:  # pragma: no cover
            return error_envelope(ERROR_INTERNAL, str(exc), kind="internal")

    # ------------------------------------------------------------ metadata
    def op_meta(self) -> dict[str, Any]:
        office = self.engine.office.get_office()
        actor = self.engine.actor()
        return {
            "states": [
                {"key": s, "label": lifecycle.LABELS_AR.get(s, s), "index": i}
                for i, s in enumerate(lifecycle.ORDER)
            ],
            "transitions": [
                {"source": t.source, "target": t.target, "permission": t.permission, "label": t.label_ar}
                for t in lifecycle.TRANSITIONS
            ],
            "variable_types": [{"key": k, "label": label} for k, label in authoring.VARIABLE_TYPES],
            "grammar_roles": [{"key": k, "label": v} for k, v in arabic_linguist.ROLE_LABELS_AR.items()],
            "party_kinds": [{"key": k, "label": v} for k, v in party_registry.KIND_LABELS_AR.items()],
            "act_types": self.engine.type_labels(),
            "modeles": modele_manager.list_modeles(self.engine),
            "office": {
                k: office.get(k, "")
                for k in (
                    "name_ar", "name_fr", "addr_ar", "addr_fr",
                    "wilaya", "baladia", "tasjil_office", "tel", "fax", "mail",
                )
            },
            "identity": self.engine.identity_status(),
            "followup_settings": self.engine.followup_settings(),
            "signing_date_rule": self.engine.signing_date_rule(),
            "signing_rules": [
                {"key": "last", "label": "آخر تاريخ إمضاء"},
                {"key": "first", "label": "أول تاريخ إمضاء"},
                {"key": "designated", "label": "التاريخ المعيّن (المحدَّد)"},
            ],
            "limits": self.engine.limits(),
            "actor": {
                "username": actor.username,
                "role": actor.role,
                "users_enabled": actor.users_enabled,
                "label": actor.label,
            },
            "contract": {
                "api_version": API_VERSION,
                "max_request_bytes": MAX_REQUEST_BYTES,
                "max_file_bytes": MAX_FILE_BYTES,
                "methods_count": len(ALLOWED_CE_METHODS),
                "error_codes": list(ERROR_CODES),
            },
            "doc_types": [
                {
                    "key": d.key, "label": d.label, "group": d.group,
                    "doc_type": d.doc_type, "downloadable": d.downloadable, "note": d.note,
                }
                for d in library.DOC_TYPES
            ],
            "license": self.engine.license_status(),
        }

    # ------------------------------------------------------------ dashboard
    def op_dashboard(self, limit: int = 12) -> dict[str, Any]:
        audit_ok, audit_msg = self.engine.verify_audit()
        return {
            "work_queue": self.engine.work_queue(limit=int(limit)),
            "approval_queue": self.engine.approval_queue(),
            "drafts_ready": self.engine.drafts_ready(),
            "compliance": self.engine.compliance_status(),
            "reception": self.engine.reception_overview(),
            "parity": self.engine.parity(),
            "modeles_count": len(self.engine.modeles.all()),
            "audit": {"ok": audit_ok, "message": audit_msg},
            "numbering": self.engine.verify_numbering_chain(),
            "monthly": self.engine.monthly_report(),
            "system": self.engine.system_info(),
            "identity": self.engine.identity_status(),
            "depots": self.engine.search_depots("", limit=100),
            "reminders": self.engine.reminders(),
        }

    # ------------------------------------------------------------ reception
    def op_search_depots(
        self, query: str = "", state: str = "", only_missing: bool = False, limit: int = 200
    ) -> dict[str, Any]:
        rows = self.engine.search_depots(
            query=query, state=state or None, only_missing=bool(only_missing), limit=int(limit)
        )
        type_map = {t["id"]: t["label_ar"] for t in self.engine.types.all()}
        for row in rows:
            row["state_label"] = lifecycle.LABELS_AR.get(row["state"], row["state"])
            row["type_label"] = type_map.get(row.get("type_acte_id"), "")
        return {
            "rows": rows,
            "overview": self.engine.reception_overview(),
            "reminders": self.engine.reminders(),
        }

    def op_create_depot(
        self, party1: str, party2: str, type_label: str, declared_value: float = 0.0,
        received_at: str = "", phone1: str = "", phone2: str = "", note: str = "", priority: int = 0,
    ) -> dict[str, Any]:
        if not (party1 or "").strip():
            raise EngineError("اسم الطرف الأول مطلوب")
        if self.engine.locked:
            raise EngineError("الخزنة مقفلة — افتحها بعبارة المرور من الإعدادات قبل إنشاء الملف")
        depot_id = self.engine.create_depot(
            party1=party1.strip(), party2=(party2 or "").strip(), type_label=type_label.strip(),
            declared_value=float(declared_value or 0), received_at=received_at or None,
            phone1=(phone1 or "").strip(), phone2=(phone2 or "").strip(),
            note=(note or "").strip(), priority=int(priority or 0),
        )
        return {"depot_id": depot_id, "view": self.op_depot_detail(depot_id=depot_id)}

    def op_mark_document(self, depot_id: int, label: str, received: bool = True) -> dict[str, Any]:
        self.engine.mark_document(int(depot_id), str(label), bool(received))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_attach_document(
        self, depot_id: int, label: str, filename: str = "", content_b64: str = "",
        mime: str = "", source_path: str = "",
    ) -> dict[str, Any]:
        # Supported UI flow: source_path picked via a native dialog / staged
        # upload and read here in Python. content_b64 remains only as a legacy
        # parameter for non-UI API/tests callers (capped by MAX_REQUEST_BYTES).
        payload, picked_name = self._payload_from(source_path=source_path, content_b64=content_b64)
        res = self.engine.attach_document(
            int(depot_id), str(label), str(filename or picked_name), payload, mime=str(mime or "")
        )
        return {"attachment": res, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_detach_document(self, depot_id: int, label: str) -> dict[str, Any]:
        self.engine.detach_document(int(depot_id), str(label))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_set_docs_complete(self, depot_id: int, complete: bool = True) -> dict[str, Any]:
        if not isinstance(complete, bool):
            raise TypeError("معلمة complete يجب أن تكون منطقية (true أو false)")
        self.engine.confirm_docs_complete(int(depot_id), complete)
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_docs_policy_list(self) -> dict[str, Any]:
        return {"rows": self.engine.docs_policy_list()}

    def op_set_type_docs_policy(self, type_label: str, enforce_before_index: bool) -> dict[str, Any]:
        rows = self.engine.set_type_docs_policy(str(type_label), bool(enforce_before_index))
        return {"rows": rows}

    def op_save_required_document(
        self, type_label: str, label: str, mandatory: bool = True, doc_id: int | None = None
    ) -> dict[str, Any]:
        did = int(doc_id) if doc_id not in (None, "", 0) else None
        rows = self.engine.save_required_document(
            str(type_label), str(label), mandatory=bool(mandatory), doc_id=did
        )
        return {"rows": rows}

    def op_delete_required_document(self, doc_id: int) -> dict[str, Any]:
        rows = self.engine.delete_required_document(int(doc_id))
        return {"rows": rows}

    def op_log_followup(
        self, depot_id: int, kind: str = "call", contact: str = "", outcome: str = "",
        note: str = "", next_action_at: str = "", channel: str = "",
    ) -> dict[str, Any]:
        fid = self.engine.log_followup(
            int(depot_id), kind=str(kind), contact=str(contact), outcome=str(outcome),
            note=str(note), next_action_at=str(next_action_at), channel=str(channel),
        )
        return {"followup_id": fid, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_index_acte(
        self, depot_id: int, act_date: str = "", pages: int = 1, copies: int = 1,
        value2: float = 0.0, monthly: float = 0.0, months: int = 0,
    ) -> dict[str, Any]:
        self.engine.index_acte(
            int(depot_id), act_date=act_date or None, pages=int(pages or 1), copies=int(copies or 1),
            value2=float(value2 or 0), monthly=float(monthly or 0), months=int(months or 0),
        )
        return self.op_depot_detail(depot_id=int(depot_id))

    # ------------------------------------------------------------ depot / editor
    def op_depot_detail(self, depot_id: int) -> dict[str, Any]:
        did = int(depot_id)
        view = self.engine.depot_view(did)
        draft = view.get("draft")
        has_draft = draft is not None
        readiness = self.engine.draft_readiness(did) if has_draft else None
        validation = self.engine.validate_variables(did) if has_draft else None
        next_step = self.engine.next_step(did)
        current_state = view["depot"]["state"]
        transitions = []
        for t in lifecycle.TRANSITIONS:
            if t.source == current_state:
                gate = self.engine.evaluate(did, t.target)
                transitions.append({
                    "source": t.source, "target": t.target,
                    "target_label": lifecycle.LABELS_AR.get(t.target, t.target),
                    "label": t.label_ar, "ok": gate.ok,
                    "reasons": gate.reasons, "warnings": gate.warnings,
                })
        view["readiness"] = readiness
        view["validation"] = validation
        view["next_step"] = next_step
        view["next_step_label"] = lifecycle.LABELS_AR.get(next_step, next_step) if next_step else ""
        view["transitions"] = transitions
        view["revisions"] = self.engine.revision_history(did) if has_draft else []
        view["snapshots"] = self.engine.snapshot_history(did, limit=50) if has_draft else []
        view["followups"] = self.engine.followup_history(did)
        view["timeline"] = self.engine.timeline(did, limit=80)
        view["timeline_summary"] = self.engine.timeline_summary(did)
        view["attachments_check"] = self.engine.verify_attachments(did)
        view["archive_verify"] = self.engine.verify_archive_for(did) if view.get("archives") else None

        if has_draft:
            draft_id = int(draft["id"])
            view["clause_meta"] = self.engine.settings.get_json(self._clause_meta_key(draft_id), {})
            view["clause_rules"] = self.engine.settings.get_json(self._clause_rules_key(draft_id), {})
            view["manual_excluded"] = self.engine.settings.get_json(f"draft.manual_excluded.{draft_id}", [])
            if not draft.get("frozen"):
                view["rule_hidden"] = self._sync_rule_exclusions(did, draft_id, draft["markdown"])
            else:
                rules = view["clause_rules"]
                values = self.engine.variable_values(did)
                _, view["rule_hidden"] = editor_ops.effective_exclusions(
                    draft["markdown"], view["manual_excluded"], rules, values
                )
            view["party_bindings"] = party_registry.get_draft_bindings(self.engine, draft_id)
            view["excluded"] = self.engine.exclusions(did)
        else:
            view["clause_meta"] = {}
            view["clause_rules"] = {}
            view["manual_excluded"] = []
            view["rule_hidden"] = []
            view["party_bindings"] = {}

        installed = {r["key"]: r for r in self.engine.template_status() if r.get("status") == "INSTALLED"}
        view["export_templates"] = [
            {"key": d.key, "label": d.label, "group": d.group, "doc_type": d.doc_type}
            for d in library.DOC_TYPES if d.key in installed
        ]
        view["modeles"] = modele_manager.list_modeles(self.engine)
        view["office"] = self.engine.office.get_office()
        return view

    def op_start_draft(self, depot_id: int, modele_id: int | None = None, markdown: str | None = None) -> dict[str, Any]:
        mid = int(modele_id) if modele_id not in (None, "", 0) else None
        self.engine.start_draft(int(depot_id), modele_id=mid, markdown=markdown)
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_save_draft(self, depot_id: int, markdown: str, reason: str = "") -> dict[str, Any]:
        self.engine.save_draft(int(depot_id), str(markdown), reason=str(reason or "حفظ"))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_preview_draft_text(self, depot_id: int, markdown: str | None = None,
                              values: dict[str, str] | None = None) -> dict[str, Any]:
        """Render an unsaved editor preview without changing the draft or its values."""
        _, draft = self._require_draft(depot_id)
        stored_values = self.engine.variable_values(int(depot_id))
        if draft.get("frozen"):
            # Never preview client-supplied edits as if they belonged to an approved revision.
            markdown = draft["markdown"]
        else:
            markdown = draft["markdown"] if markdown is None else str(markdown)
            if values is not None:
                if not isinstance(values, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                                           for k, v in values.items()):
                    raise ValueError("قيم المتغيرات غير صالحة")
                stored_values.update(values)
        clauses = authoring.to_clauses(markdown, stored_values,
                                       excluded_positions=self.engine.exclusions(int(depot_id)))
        lines = []
        for clause in clauses:
            if clause["title"]:
                lines.append("# " + clause["title"])
            lines.append(clause["body"])
        return {"text": "\n".join(lines)}

    def op_set_variable(self, depot_id: int, name: str, value: str, vtype: str | None = None) -> dict[str, Any]:
        self._require_editable_draft(depot_id)
        self.engine.set_variable(int(depot_id), str(name), str(value), vtype=vtype or None)
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_set_exclusions(self, depot_id: int, positions: list[int]) -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        draft_id = int(draft["id"])
        clean = sorted({int(p) for p in positions})
        self.engine.settings.set_json(f"draft.manual_excluded.{draft_id}", clean)
        self._sync_rule_exclusions(int(depot_id), draft_id, draft["markdown"])
        return self.op_depot_detail(depot_id=int(depot_id))

    # ------------------------------------------------------------ Batch 1: clause & variable ops
    def op_clause_add(self, depot_id: int, title: str, body: str = "", after_pos: int | None = None) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        md = editor_ops.add_clause(draft["markdown"], str(title), str(body), after_pos=after_pos)
        self.engine.save_draft(int(depot_id), md, reason=f"إضافة بند: {title}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_clause_update(self, depot_id: int, pos: int, title: str | None = None, body: str | None = None) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        md = editor_ops.update_clause(draft["markdown"], int(pos), title=title, body=body)
        self.engine.save_draft(int(depot_id), md, reason=f"تعديل البند {int(pos) + 1}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_insert_variable(self, depot_id: int, pos: int, name: str) -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        clean_name = str(name or "").strip()
        if not clean_name:
            raise EngineError("اسم المتغير مطلوب")
        clauses = authoring.parse(draft["markdown"]).clauses
        target = next((c for c in clauses if c.position == int(pos)), None)
        if target is None:
            raise EngineError(f"البند رقم {int(pos) + 1} غير موجود")
        new_body = f"{target.body} [{clean_name}]".strip()
        md = editor_ops.update_clause(draft["markdown"], int(pos), body=new_body)
        self.engine.save_draft(int(depot_id), md, reason=f"إدراج متغير [{clean_name}] في البند {int(pos) + 1}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_append_grammar_phrase(self, depot_id: int, pos: int, phrase: str) -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        clean_phrase = str(phrase or "").strip()
        if not clean_phrase:
            raise EngineError("العبارة اللغوية مطلوبة")
        clauses = authoring.parse(draft["markdown"]).clauses
        target = next((c for c in clauses if c.position == int(pos)), None)
        if target is None:
            raise EngineError(f"البند رقم {int(pos) + 1} غير موجود")
        new_body = f"{target.body} {clean_phrase}".strip()
        md = editor_ops.update_clause(draft["markdown"], int(pos), body=new_body)
        self.engine.save_draft(int(depot_id), md, reason=f"إدراج صياغة لغوية في البند {int(pos) + 1}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_clause_duplicate(self, depot_id: int, pos: int) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        md = editor_ops.duplicate_clause(draft["markdown"], int(pos))
        self.engine.save_draft(int(depot_id), md, reason=f"تكرار البند {int(pos) + 1}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_clause_delete(self, depot_id: int, pos: int) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        md = editor_ops.delete_clause(draft["markdown"], int(pos))
        self.engine.save_draft(int(depot_id), md, reason=f"حذف البند {int(pos) + 1}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_clause_move(self, depot_id: int, from_pos: int, to_pos: int) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        md = editor_ops.move_clause(draft["markdown"], int(from_pos), int(to_pos))
        self.engine.save_draft(int(depot_id), md, reason=f"إعادة ترتيب البند {int(from_pos) + 1} → {int(to_pos) + 1}")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_clause_set_meta(self, depot_id: int, pos: int, align: str = "right") -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        if align not in editor_ops.ALIGN_VALUES:
            raise EngineError("محاذاة غير صالحة")
        key = self._clause_meta_key(draft["id"])
        meta = self.engine.settings.get_json(key, {})
        meta[str(int(pos))] = {**(meta.get(str(int(pos))) or {}), "align": align}
        self.engine.settings.set_json(key, meta)
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_clause_set_rule(
        self, depot_id: int, pos: int, var: str = "", op: str = "nonempty", value: str = ""
    ) -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        draft_id = int(draft["id"])
        key = self._clause_rules_key(draft_id)
        rules = self.engine.settings.get_json(key, {})
        if not (var or "").strip():
            rules.pop(str(int(pos)), None)
        else:
            if op not in editor_ops.RULE_OPS:
                raise EngineError("عامل شرط غير مدعوم")
            rules[str(int(pos))] = {"var": var.strip(), "op": op, "value": str(value or "")}
        self.engine.settings.set_json(key, rules)
        self._sync_rule_exclusions(int(depot_id), draft_id, draft["markdown"])
        self.engine.audit.append("local", "clause.rule", "brouillon", draft_id, f"pos={pos}:{var}:{op}", "REQ-AUD-01")
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_var_rename(self, depot_id: int, old_name: str, new_name: str) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        old_val_map = self.engine.variable_values(int(depot_id))
        md, count = editor_ops.rename_variable(draft["markdown"], old_name, new_name)
        if not count:
            raise EngineError(f"المتغير «{old_name}» غير مستخدم في النص")
        self.engine.save_draft(int(depot_id), md, reason=f"إعادة تسمية المتغير: {old_name} ← {new_name}")
        if old_name in old_val_map:
            self.engine.set_variable(int(depot_id), new_name.strip(), old_val_map[old_name])
        return {"count": count, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_var_remove(self, depot_id: int, name: str, replace_with: str = "") -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        md, count = editor_ops.remove_variable(draft["markdown"], name, replace_with=str(replace_with or ""))
        self.engine.save_draft(int(depot_id), md, reason=f"حذف المتغير: {name}")
        return {"count": count, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_var_occurrences(self, depot_id: int, name: str) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        return {"items": editor_ops.variable_occurrences(draft["markdown"], name)}

    def op_snapshot_view(self, depot_id: int, revision: int) -> dict[str, Any]:
        return self.engine.snapshot_view(int(depot_id), int(revision))

    def op_snapshot_diff(self, depot_id: int, from_rev: int, to_rev: int | None = None) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        before = self.engine.snapshot_view(int(depot_id), int(from_rev))["markdown"]
        after = (
            self.engine.snapshot_view(int(depot_id), int(to_rev))["markdown"]
            if to_rev is not None
            else draft["markdown"]
        )
        return editor_ops.structured_diff(before, after)

    def op_restore_snapshot(self, depot_id: int, revision: int) -> dict[str, Any]:
        self.engine.restore_snapshot(int(depot_id), int(revision))
        return self.op_depot_detail(depot_id=int(depot_id))

    # ------------------------------------------------------------ Batch 2: grammar, tafqeet, linguist
    def op_grammar_compute(
        self, role_key: str, gender: str = "m", count: str = "singular",
        grammatical_case: str = "nom", definite: bool = True,
    ) -> dict[str, Any]:
        return {
            "word": arabic_linguist.inflect(role_key, gender=gender, count=count, grammatical_case=grammatical_case, definite=bool(definite)),
            "phrase": arabic_linguist.agree_phrase(role_key, gender=gender, count=count, grammatical_case=grammatical_case, definite=bool(definite)),
        }

    def op_tafqeet(self, kind: str, value: str, grammatical_case: str = "nom") -> dict[str, Any]:
        from ce import letters
        result = {"text": arabic_linguist.tafqeet(str(kind), str(value), grammatical_case)}
        if kind == "amount":
            result["normalized"] = f"{letters.parse_amount(value):,.2f}"
            result["words"] = letters.amount_to_words(value, with_numbers=True, grammatical_case=grammatical_case)
        elif kind == "area":
            result["words"] = letters.area_to_words(value, with_numbers=True, grammatical_case=grammatical_case)
        elif kind == "date":
            result["words"] = letters.date_to_words(str(value), with_numbers=True, grammatical_case=grammatical_case)
        elif kind == "year":
            result["words"] = letters.year_to_words(str(value), with_numbers=True)
        elif kind == "number":
            result["words"] = arabic_linguist.tafqeet("number", str(value), grammatical_case)
        return result

    def op_linguist_analyze(self, depot_id: int) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        bv = self.engine.brouillon_view(int(depot_id))
        bindings = party_registry.get_draft_bindings(self.engine, int(draft["id"]))
        return arabic_linguist.analyze(draft["markdown"], variables=bv["variables"], bound_roles=bindings)

    def op_linguist_apply(
        self, depot_id: int, suggestion_ids: list[str], confirmed_sensitive: bool = False
    ) -> dict[str, Any]:
        _, draft = self._require_draft(depot_id)
        bv = self.engine.brouillon_view(int(depot_id))
        updated, applied = arabic_linguist.apply_suggestions(
            draft["markdown"], list(suggestion_ids),
            confirmed_sensitive=bool(confirmed_sensitive),
            variables=bv["variables"],
        )
        if applied:
            self.engine.save_draft(int(depot_id), updated, reason=f"تطبيق {applied} اقتراحات من المساعد اللغوي")
        return {"applied": applied, "view": self.op_depot_detail(depot_id=int(depot_id))}

    # ------------------------------------------------------------ Batch 3: parties & snapshots
    def op_parties_list(self) -> dict[str, Any]:
        rows = party_registry.list_parties(self.engine)
        return {"rows": [{**r, "summary": party_registry.format_summary(r)} for r in rows]}

    def op_party_save(self, payload: dict[str, Any], party_id: str | None = None) -> dict[str, Any]:
        data = dict(payload)
        if "members_raw" in data and not data.get("members"):
            parsed_members = []
            for raw_line in str(data.pop("members_raw") or "").splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                parts = [p.strip() for p in line.split("|", 2)]
                parsed_members.append({
                    "name": parts[0] if len(parts) > 0 else "",
                    "identifier": parts[1] if len(parts) > 1 else "",
                    "share": parts[2] if len(parts) > 2 else "",
                })
            data["members"] = parsed_members
        rec = party_registry.save_party(self.engine, data, party_id=party_id or None)
        return {"party": rec, "rows": self.op_parties_list()["rows"]}

    def op_party_delete(self, party_id: str) -> dict[str, Any]:
        party_registry.delete_party(self.engine, str(party_id))
        return {"rows": self.op_parties_list()["rows"]}

    def op_party_bind(self, depot_id: int, party_id: str, var_name: str, role_label: str = "") -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        binding = party_registry.bind_party_to_variable(
            self.engine, int(depot_id), int(draft["id"]), str(party_id), str(var_name), role_label=str(role_label or "")
        )
        return {"binding": binding, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_party_unbind(self, depot_id: int, var_name: str) -> dict[str, Any]:
        _, draft = self._require_editable_draft(depot_id)
        party_registry.unbind_party(self.engine, int(draft["id"]), str(var_name))
        return {"view": self.op_depot_detail(depot_id=int(depot_id))}

    # ------------------------------------------------------------ Batch 4: DOCX import, templates, clauses, backup
    def op_docx_import_preview(
        self, filename: str = "", content_b64: str = "", depot_id: int | None = None,
        source_path: str = "",
    ) -> dict[str, Any]:
        payload, picked_name = self._payload_from(source_path=source_path, content_b64=content_b64)
        current_md = ""
        if depot_id is not None:
            draft = self.engine.brouillons.by_depot(int(depot_id))
            current_md = draft["markdown"] if draft else ""
        return docx_import.parse_docx(
            payload, filename=str(filename or picked_name), current_markdown=current_md
        )

    def op_markdown_stats(self, markdown: str = "") -> dict[str, Any]:
        """Clause/variable counts for the modele editor — parsed in Python only."""
        doc = authoring.parse(str(markdown or ""))
        return {
            "clause_count": len(doc.clauses),
            "variable_count": len(doc.variables),
            "variables": [v.name for v in doc.variables],
        }

    def op_activate_license_file(self, source_path: str = "", public_key_b64: str = "") -> dict[str, Any]:
        """Activate a license picked from disk; Python reads and validates the file."""
        data, _picked = self._read_source_file(source_path)
        if len(data) > 1024 * 1024:
            raise EngineError("ملف الترخيص يتجاوز الحجم الأقصى (1 MiB)")
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EngineError("محتوى ملف الترخيص ليس نصًا UTF-8 صالحًا") from exc
        return self.op_activate_license(content, public_key_b64=public_key_b64)

    def op_docx_import_apply(self, depot_id: int, markdown: str, filename: str = "import.docx") -> dict[str, Any]:
        self.engine.save_draft(int(depot_id), str(markdown), reason=f"استيراد Word: {filename}")
        return self.op_depot_detail(depot_id=int(depot_id))

    # ------------------------------------------------------------ Contract Models (act_modele, distinct from fixed .docx templates)
    def op_modeles_list(self, query: str = "", type_label: str = "") -> dict[str, Any]:
        return {"rows": modele_manager.list_modeles(self.engine, query=str(query), type_label=str(type_label))}

    def op_modele_get(self, modele_id: int) -> dict[str, Any]:
        return modele_manager.get_modele(self.engine, int(modele_id))

    def op_modele_create(
        self, type_label: str, label: str, markdown: str, direction: str = "RTL"
    ) -> dict[str, Any]:
        rec = modele_manager.create_modele(
            self.engine, str(type_label), str(label), str(markdown), direction=str(direction or "RTL")
        )
        return {"modele": rec, "modeles": modele_manager.list_modeles(self.engine)}

    def op_modele_update(
        self, modele_id: int, label: str | None = None, type_label: str | None = None, markdown: str | None = None
    ) -> dict[str, Any]:
        rec = modele_manager.update_modele(
            self.engine, int(modele_id), label=label, type_label=type_label, markdown=markdown
        )
        return {"modele": rec, "modeles": modele_manager.list_modeles(self.engine)}

    def op_modele_duplicate(self, modele_id: int, new_label: str = "") -> dict[str, Any]:
        rec = modele_manager.duplicate_modele(self.engine, int(modele_id), new_label=str(new_label or ""))
        return {"modele": rec, "modeles": modele_manager.list_modeles(self.engine)}

    def op_modele_save(self, depot_id: int, label: str, type_label: str = "") -> dict[str, Any]:
        """Save current draft structure as a reusable contract model (values stripped, unrelated to .docx template)."""
        rec = modele_manager.save_from_draft(
            self.engine, int(depot_id), str(label), type_label=str(type_label or "")
        )
        return {"id": rec["id"], "modele": rec, "modeles": modele_manager.list_modeles(self.engine)}

    def op_modele_delete(self, modele_id: int) -> dict[str, Any]:
        modele_manager.delete_modele(self.engine, int(modele_id))
        return {"modeles": modele_manager.list_modeles(self.engine)}

    def op_search_clauses(self, query: str = "", limit: int = 40) -> dict[str, Any]:
        return {"rows": self.engine.search_clauses(str(query), limit=int(limit))}

    def op_backup_create(
        self, dest_path: str = "", include_content_b64: bool = False
    ) -> dict[str, Any]:
        """Create a backup directly at a picked destination (or staged for HTTP).

        The engine writes the file itself; bytes are only returned base64-encoded
        when a legacy caller explicitly asks via ``include_content_b64``.
        """
        # Predictable suggested name; the engine decides encrypted vs plain ZIP.
        dest, staged_rel = self._dest_for_write(dest_path, "matn-contract-engine-backup.ceb")
        info = self.engine.backup(dest, dest_is_zip=False)
        encrypted = bool(info["encrypted"])
        if not dest_path and not encrypted:
            # Staged name should carry the real extension for the browser save.
            staged = dest.with_name("matn-contract-engine-backup.zip")
            dest.replace(staged)
            dest = staged
            staged_rel = dest.relative_to(self.data_dir).as_posix()
        data_len = dest.stat().st_size
        sha = _file_sha256(dest)
        result: dict[str, Any] = {
            "filename": dest.name,
            "mime": "application/octet-stream" if encrypted else "application/zip",
            "bytes": data_len,
            "sha256": sha,
            "info": info,
            "saved": bool(dest_path),
        }
        if dest_path:
            result["abs_path"] = str(dest)
        else:
            result["staged_rel"] = staged_rel
        if include_content_b64:
            if data_len > MAX_FILE_BYTES:
                raise EngineError("حجم النسخة يتجاوز حد الإرجاع المضمّن (content_b64)")
            result["content_b64"] = base64.b64encode(dest.read_bytes()).decode("ascii")
        return result

    def op_backup_verify(
        self, content_b64: str = "", passphrase: str = "", source_path: str = ""
    ) -> dict[str, Any]:
        """Verify hashes, membership and database integrity using the same safe restore path."""
        if source_path:
            src = self._checked_path(source_path)
            staged_cleanup = src.is_relative_to(self.uploads_dir.resolve())
            try:
                raw_len = src.stat().st_size
                sha = _file_sha256(src)
                with tempfile.TemporaryDirectory() as td:
                    report = self.engine.restore_backup(
                        src, pathlib.Path(td) / "restored", passphrase=passphrase or None
                    )
                return {"ok": True, "bytes": raw_len, "sha256": sha,
                        "entries": report["files"] + 1, "report": report}
            finally:
                if staged_cleanup:
                    src.unlink(missing_ok=True)
        raw = base64.b64decode(content_b64.encode("ascii"), validate=True)
        with tempfile.TemporaryDirectory() as td:
            src = pathlib.Path(td) / "upload.ceb"
            src.write_bytes(raw)
            report = self.engine.restore_backup(src, pathlib.Path(td) / "restored",
                                                passphrase=passphrase or None)
            return {"ok": True, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                    "entries": report["files"] + 1, "report": report}

    def op_audit_export(
        self, depot_id: int | None = None, dest_path: str = "", include_content_b64: bool = False
    ) -> dict[str, Any]:
        dest, staged_rel = self._dest_for_write(dest_path, "matn-audit-export.json")
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.engine.export_audit(dest, depot_id=int(depot_id) if depot_id else None)
        data = dest.read_bytes()
        result: dict[str, Any] = {
            "filename": dest.name,
            "mime": "application/json",
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "saved": bool(dest_path),
        }
        if dest_path:
            result["abs_path"] = str(dest)
        else:
            result["staged_rel"] = staged_rel
        if include_content_b64:
            result["content_b64"] = base64.b64encode(data).decode("ascii")
        return result

    # ------------------------------------------------------------ lifecycle, working copy, signing dates & approval
    def op_advance(self, depot_id: int, target: str, force: bool = False, reason: str = "") -> dict[str, Any]:
        if force:
            raise EngineError("تجاوز بوابات سير العمل غير متاح عبر الجسر")
        self.engine.advance(int(depot_id), str(target), force=False, reason=str(reason or ""))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_draft_readiness(self, depot_id: int) -> dict[str, Any]:
        return self.engine.draft_readiness(int(depot_id))

    def op_approval_queue(self) -> dict[str, Any]:
        return self.engine.approval_queue()

    def op_working_copy_status(self, depot_id: int, template_key: str = "acte") -> dict[str, Any]:
        return self.engine.working_copy_status(int(depot_id), str(template_key or "acte"))

    def op_save_working_copy(
        self, depot_id: int, template_key: str = "acte", backup_external: bool = False
    ) -> dict[str, Any]:
        res = self.engine.save_working_copy(
            int(depot_id),
            str(template_key or "acte"),
            backup_external=bool(backup_external),
        )
        return {"file": res, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_download_working_copy(
        self, depot_id: int, template_key: str = "acte", backup_external: bool = False
    ) -> dict[str, Any]:
        # Working copies are now managed at a single local path by Python — no browser Blob download.
        res = self.engine.download_working_copy(
            int(depot_id),
            str(template_key or "acte"),
            backup_external=bool(backup_external),
        )
        return {"file": res, "download": None, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_open_working_copy(self, depot_id: int, template_key: str = "acte") -> dict[str, Any]:
        return self.engine.open_working_copy(int(depot_id), str(template_key or "acte"))

    def op_reveal_working_copy(self, depot_id: int, template_key: str = "acte") -> dict[str, Any]:
        return self.engine.reveal_working_copy(int(depot_id), str(template_key or "acte"))

    def op_get_generated_file_location(self, generated_id: int) -> dict[str, Any]:
        return self.engine.get_generated_file_location(int(generated_id))

    def op_inventory_legacy_working_files(self) -> dict[str, Any]:
        return self.engine.inventory_legacy_working_files()

    def op_signing_dates(self, depot_id: int) -> dict[str, Any]:
        return self.engine.resolve_signing_date(int(depot_id))

    def op_set_signing_dates(
        self, depot_id: int, items: list[dict[str, Any]], rule: str | None = None
    ) -> dict[str, Any]:
        did = int(depot_id)
        self.engine.set_signing_dates(did, list(items or []))
        if rule is not None:
            self.engine.set_signing_date_rule(str(rule), depot_id=did)
        return {"signing": self.engine.resolve_signing_date(did), "view": self.op_depot_detail(depot_id=did)}

    def op_set_signing_date_rule(self, rule: str, depot_id: int | None = None) -> dict[str, Any]:
        did = int(depot_id) if depot_id not in (None, "", 0) else None
        val = self.engine.set_signing_date_rule(str(rule), depot_id=did)
        if did is not None:
            return {"signing_date_rule": val, "view": self.op_depot_detail(depot_id=did)}
        return {"signing_date_rule": val, "settings": self.op_settings()}

    def op_approve(self, depot_id: int, signer: str = "local", notes: str = "") -> dict[str, Any]:
        att = self.engine.approve(int(depot_id), signer=str(signer or "local"), notes=str(notes or ""))
        return {"approval": att, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_open_new_revision(self, depot_id: int, reason: str, signer: str = "local") -> dict[str, Any]:
        self.engine.open_new_revision(int(depot_id), str(reason), signer=str(signer or "local"))
        return self.op_depot_detail(depot_id=int(depot_id))

    # ------------------------------------------------------------ export & integrations
    def op_preview_report(self, depot_id: int, template_key: str = "acte") -> dict[str, Any]:
        payload, report = self.engine.render_preview(int(depot_id), str(template_key))
        return {
            "template_key": template_key, "bytes": len(payload),
            "report": report.summary(),
            "unresolved": sorted(set(report.unresolved)),
            "empty": sorted(set(report.empty)),
        }

    def op_export_document(self, depot_id: int, template_key: str = "acte") -> dict[str, Any]:
        res = self.engine.export_document(int(depot_id), str(template_key))
        return {"file": res, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_export_pdf(self, depot_id: int, generated_id: int) -> dict[str, Any]:
        res = self.engine.export_pdf(int(depot_id), int(generated_id))
        return {"file": res, "view": self.op_depot_detail(depot_id=int(depot_id))}

    def op_delivery_receipt(self, depot_id: int, delivery_id: int, as_pdf: bool = False) -> dict[str, Any]:
        res = self.engine.delivery_receipt(int(depot_id), int(delivery_id), as_pdf=bool(as_pdf))
        file_id = res.get("id") or res.get("file_id")
        filename = ""
        if file_id:
            row = self.engine.files.get(int(file_id))
            filename = (row.get("original_name") if row else "") or ""
        # No embedded bytes: the UI saves the generated file via
        # save_generated_file to a path it picks (native dialog / staged HTTP).
        return {
            "receipt": res, "file_id": file_id, "filename": filename, "download": None,
            "view": self.op_depot_detail(depot_id=int(depot_id)),
        }

    def op_receipt_history(self, depot_id: int, delivery_id: int) -> dict[str, Any]:
        return {"rows": self.engine.receipt_history(int(depot_id), int(delivery_id))}

    def op_template_report_for_depot(self, depot_id: int, template_key: str = "acte") -> dict[str, Any]:
        rep = self.engine.template_report_for_depot(int(depot_id), str(template_key))
        rep.pop("_used", None)
        return rep

    def op_save_generated_file(self, generated_id: int, dest_path: str = "") -> dict[str, Any]:
        """Copy a vault-stored generated file to a picked destination (or stage it).

        This is the supported UI export path: Python writes the bytes to the
        exact path chosen in the native save dialog — no base64 round-trip.
        """
        row = self.engine.files.get(int(generated_id))
        if not row:
            raise EngineError("ملف غير موجود")
        filename = row["original_name"] or f"{row['uuid']}.docx"
        data = self.engine.open_file_bytes(int(generated_id))
        result = self._write_dest_file(data, dest_path, filename)
        result.update({"id": row["id"], "generated_id": row["id"], "sha256": row["sha256"]})
        return result

    def op_download_file(self, generated_id: int) -> dict[str, Any]:
        row = self.engine.files.get(int(generated_id))
        if not row:
            raise EngineError("ملف غير موجود")
        data = self.engine.open_file_bytes(int(generated_id))
        return {
            "id": row["id"],
            "filename": row["original_name"] or f"{row['uuid']}.docx",
            "mime": "application/pdf" if str(row["doc_type"]).endswith("_pdf")
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "sha256": row["sha256"], "bytes": len(data),
            "content_b64": base64.b64encode(data).decode("ascii"),
        }

    def op_record_registration(
        self, depot_id: int, ref_no: str, ref_date: str, office_name: str, tax: float = 0.0, note: str = ""
    ) -> dict[str, Any]:
        self.engine.record_registration(int(depot_id), str(ref_no), str(ref_date), str(office_name), float(tax or 0), str(note))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_record_publication(
        self, depot_id: int, ref_no: str, ref_date: str, conservancy: str, tax: float = 0.0, note: str = ""
    ) -> dict[str, Any]:
        self.engine.record_publication(int(depot_id), str(ref_no), str(ref_date), str(conservancy), float(tax or 0), str(note))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_deliver(self, depot_id: int, doc_kind: str, recipient: str, ref_no: str = "", note: str = "") -> dict[str, Any]:
        self.engine.deliver(int(depot_id), str(doc_kind), str(recipient), ref_no=str(ref_no), note=str(note))
        return self.op_depot_detail(depot_id=int(depot_id))

    def op_archive_package(self, depot_id: int) -> dict[str, Any]:
        res = self.engine.archive_package(int(depot_id))
        return {"archive": res, "view": self.op_depot_detail(depot_id=int(depot_id))}

    # ------------------------------------------------------------ library & settings
    def op_library(self) -> dict[str, Any]:
        statuses = {r["key"]: r for r in self.engine.template_status()}
        office = self.engine.office_template_statuses()
        parity = self.engine.parity()
        rows = []
        for d in library.DOC_TYPES:
            st = statuses.get(d.key, {})
            row = {
                "key": d.key, "label": d.label, "group": d.group, "doc_type": d.doc_type,
                "reference_path": d.reference_path or "", "note": d.note,
                "status": st.get("status", "UNKNOWN"), "sha256": st.get("file_sha256", ""), "bytes": st.get("bytes", 0),
            }
            if d.key in office:
                # حالة استخدام القالب فقط: لا بصمات ولا مسارات داخلية في الواجهة
                row["default_available"] = st.get("status") == "INSTALLED"
                row["office_state"] = office[d.key]["office_state"]
                row["office_imported_at"] = office[d.key]["office_imported_at"]
            rows.append(row)
        return {"parity": parity, "rows": rows}

    # ------------------------------------------ تخصيص قوالب المكاتب (Python مصدر الحقيقة)
    def op_import_office_template(self, key: str, source_path: str = "") -> dict[str, Any]:
        """استيراد قالب معدّل من Word: Python يقرأ الملف بالمسار ويفحصه ثم يفعّله."""
        if not source_path:
            raise EngineError("اختر ملف DOCX أولًا")
        data, _path = self._read_source_file(source_path)
        result = self.engine.import_office_template(str(key), data)
        return {**result, "label": library.BY_KEY[str(key)].label}

    def op_restore_default_template(self, key: str) -> dict[str, Any]:
        """استعادة الافتراضي لنوع واحد فقط."""
        result = self.engine.restore_default_template(str(key))
        return {**result, "label": library.BY_KEY[str(key)].label}

    def op_download_default_template(self, key: str, dest_path: str = "") -> dict[str, Any]:
        data = self.engine.default_template_bytes(str(key))
        return self._template_download(data, str(key), "الأصلي", dest_path)

    def op_download_office_template(self, key: str, dest_path: str = "") -> dict[str, Any]:
        data = self.engine.download_office_template_bytes(str(key))
        return self._template_download(data, str(key), "قالب المكتب", dest_path)

    def _template_download(self, data: bytes, key: str, suffix: str,
                           dest_path: str = "") -> dict[str, Any]:
        label = library.BY_KEY[key].label
        result = self._write_dest_file(data, dest_path, f"{label} - {suffix}.docx")
        result["key"] = key
        return result

    def op_install_library(self) -> dict[str, Any]:
        result = self.engine.install_library()
        if not result.complete:
            raise EngineError("تعذّر تثبيت بعض القوالب الرسمية: " + "، ".join(
                f"{key} ({reason})" for key, reason in result.problems.items()))
        return self.op_library()

    def op_template_report(self, key: str) -> dict[str, Any]:
        return self.engine.template_report(str(key))

    def op_settings(self) -> dict[str, Any]:
        office = self.engine.office.get_office()
        audit_ok, audit_msg = self.engine.verify_audit()
        return {
            "office": {
                k: office.get(k, "")
                for k in (
                    "name_ar", "name_fr", "addr_ar", "addr_fr", "wilaya", "baladia",
                    "tasjil_office", "tel", "fax", "mail", "num_pattern", "num_pad",
                )
            },
            "identity": self.engine.identity_status(),
            "followup_settings": self.engine.followup_settings(),
            "signing_date_rule": self.engine.signing_date_rule(),
            "system": self.engine.system_info(),
            "encryption": self.engine.encryption_status(),
            "auto_vault": self.engine.auto_vault_status,
            "auto_managed": bool(self.engine.settings.get("security.auto_vault.id")),
            "idle_lock_minutes": self.engine.idle_lock_minutes(),
            "health": self.engine.health_check(),
            "pii_inventory": self.engine.pii_inventory(),
            "audit": {"ok": audit_ok, "message": audit_msg},
            "audit_entries": self.engine.audit_entries(limit=100),
            "numbering": self.engine.verify_numbering_chain(),
            "limits": self.engine.limits(),
            "modeles": self.op_meta()["modeles"],
            "license": self.engine.license_status(),
            "docs_policies": self.engine.docs_policy_list(),
        }

    def op_save_office_identity(self, fields: dict[str, Any]) -> dict[str, Any]:
        status = self.engine.save_office_identity(dict(fields))
        return {"identity": status, "settings": self.op_settings()}

    def op_set_followup_settings(self, stale_days: int = 7, reminder_days: int = 3, channel: str = "هاتف") -> dict[str, Any]:
        updated = self.engine.set_followup_settings(
            stale_days=int(stale_days), reminder_days=int(reminder_days), channel=str(channel)
        )
        return {"followup_settings": updated, "settings": self.op_settings()}

    # ------------------------------------------------------------ Health, Compliance, Restore & Single-Machine Lock
    def op_health_check(self, allow_unencrypted: bool = False) -> dict[str, Any]:
        return {
            "health": self.engine.health_check(allow_unencrypted=bool(allow_unencrypted) and self.demo_mode),
            "pii_inventory": self.engine.pii_inventory(),
        }

    def op_compliance_status(self, window_days: int | None = None) -> dict[str, Any]:
        return self.engine.compliance_status(window_days=int(window_days) if window_days else None)

    def op_drafts_ready(self) -> dict[str, Any]:
        return {"rows": self.engine.drafts_ready()}

    def op_backup_restore_check(
        self, content_b64: str = "", passphrase: str = "", source_path: str = ""
    ) -> dict[str, Any]:
        """Safely test full restore integrity in an isolated temp folder without overwriting the active DB."""
        if source_path:
            src = self._checked_path(source_path)
            staged_cleanup = src.is_relative_to(self.uploads_dir.resolve())
            try:
                with tempfile.TemporaryDirectory() as td:
                    report = self.engine.restore_backup(
                        src, pathlib.Path(td) / "restored", passphrase=passphrase or None
                    )
                return {"ok": True, "report": report}
            finally:
                if staged_cleanup:
                    src.unlink(missing_ok=True)
        raw = base64.b64decode(content_b64.encode("ascii"), validate=True)
        with tempfile.TemporaryDirectory() as td:
            src = pathlib.Path(td) / "backup.ceb"
            target = pathlib.Path(td) / "restored"
            src.write_bytes(raw)
            report = self.engine.restore_backup(src, target, passphrase=passphrase or None)
            return {"ok": True, "report": report}

    def op_security_status(self) -> dict[str, Any]:
        return {
            "encryption": self.engine.encryption_status(),
            "idle_lock_minutes": self.engine.idle_lock_minutes(),
            "locked": bool(self.engine.locked),
            "automatic": self.engine.auto_vault_status,
            "auto_managed": bool(self.engine.settings.get("security.auto_vault.id")),
            "recovery_pending": self.engine.settings.get("security.auto_vault.recovery_pending") == "1",
            "allow_plaintext": bool(self.demo_mode or os.environ.get("CE_ALLOW_PLAINTEXT") == "1"),
            "can_setup_encryption": bool(crypto.HAVE_AESGCM or crypto.ALLOW_FALLBACK),
            "strong_crypto": bool(crypto.HAVE_AESGCM),
        }

    def op_auto_recovery_code(self) -> dict[str, Any]:
        from ce import system_secrets
        if self.engine.locked or self.engine.settings.get("security.auto_vault.recovery_pending") != "1":
            raise EngineError("رمز الاسترداد غير متاح")
        account = self.engine.settings.get("security.auto_vault.id")
        if not account:
            raise EngineError("لا يوجد مفتاح استرداد تلقائي")
        return {"recovery_code": system_secrets.load(account)}

    def op_ack_auto_recovery(self) -> dict[str, Any]:
        if self.engine.locked or self.engine.settings.get("security.auto_vault.recovery_pending") != "1":
            raise EngineError("رمز الاسترداد غير متاح")
        self.engine.settings.set("security.auto_vault.recovery_pending", "0")
        return {"acknowledged": True}

    def op_set_idle_lock(self, minutes: int) -> dict[str, Any]:
        val = self.engine.set_idle_lock_minutes(int(minutes))
        return {"idle_lock_minutes": val, "security": self.op_security_status()}

    def op_setup_encryption(self, passphrase: str) -> dict[str, Any]:
        res = self.engine.setup_encryption(str(passphrase))
        return {"result": res, "security": self.op_security_status()}

    def op_unlock_encryption(self, passphrase: str) -> dict[str, Any]:
        ok = self.engine.unlock_encryption(str(passphrase))
        account = self.engine.settings.get("security.auto_vault.id")
        if account and self.engine.settings.get("security.auto_vault.state") == "active":
            from ce import system_secrets
            try:
                system_secrets.store(account, str(passphrase))
                self.engine.auto_vault_status = "active"
            except system_secrets.SecretStoreUnavailable:
                self.engine.auto_vault_status = "manual"
        self._bootstrap()
        return {"unlocked": ok, "security": self.op_security_status()}

    def op_lock_encryption(self) -> dict[str, Any]:
        self.engine.lock_encryption()
        return {"security": self.op_security_status()}

    def op_rotate_passphrase(self, current: str, new: str) -> dict[str, Any]:
        res = self.engine.rotate_passphrase(str(current), str(new))
        return {"result": res, "security": self.op_security_status()}

    def _checked_license_key(self, public_key_b64: str = "") -> str | None:
        from ce import licensing
        raw = str(public_key_b64 or "").strip()
        if licensing.is_frozen_build() and (raw or os.environ.get("MATN_LICENSE_PUBLIC_KEY", "").strip()):
            return licensing.resolve_public_key(raw or None)
        return raw or None

    def op_license_status(self, public_key_b64: str = "") -> dict[str, Any]:
        return self.engine.license_status(public_key_b64=self._checked_license_key(public_key_b64))

    def op_export_activation_request(self, office_name: str = "", dest_path: str = "") -> dict[str, Any]:
        """Build and write a canonical activation request JSON containing the full 64-hex device_id."""
        req = self.engine.activation_request(office_name=str(office_name or ""))
        code = str(req.get("device_code") or "device").strip()
        payload = (json.dumps(req, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        return {
            "request": req,
            "request_file": self._write_dest_file(
                payload, dest_path, f"matn-activation-request-{code}.json"
            ),
        }

    def op_activate_license(self, content: str, public_key_b64: str = "") -> dict[str, Any]:
        return self.engine.activate_license(
            str(content or ""),
            public_key_b64=self._checked_license_key(public_key_b64),
        )

    def op_deactivate_license(self, public_key_b64: str = "", dest_path: str = "") -> dict[str, Any]:
        """Deactivate and write the transfer receipt JSON to the picked path.

        The UI picks the save destination *before* calling (so cancelling the
        dialog never deactivates anything); Python writes the receipt file.
        """
        res = self.engine.deactivate_license(public_key_b64=self._checked_license_key(public_key_b64))
        receipt = res.get("transfer_receipt") if isinstance(res, dict) else None
        result: dict[str, Any] = dict(res) if isinstance(res, dict) else {"result": res}
        if receipt:
            license_id = str(receipt.get("license_id") or "device")
            payload = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            result["receipt_file"] = self._write_dest_file(
                payload, dest_path, f"matn-transfer-receipt-{license_id}.json"
            )
        return result


def _serve_stdio(data_dir: pathlib.Path, demo_mode: bool = False) -> None:
    # HTTP preview transport: paths are confined to the server-staged uploads
    # and downloads directories (the desktop QWebChannel transport is not).
    dispatcher = BridgeDispatcher(
        data_dir,
        demo_mode=demo_mode,
        file_roots=[data_dir / "uploads", data_dir / "downloads"],
    )
    sys.stdout.write(json.dumps({
        "ready": True,
        "api_version": API_VERSION,
        "data_dir": str(data_dir),
        "demo_mode": dispatcher.demo_mode,
    }) + "\n")
    sys.stdout.flush()
    try:
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                method, params, req_id = parse_and_validate_request(raw)
                resp = dispatcher.dispatch(method, params)
                resp["id"] = req_id
            except RequestValidationError as exc:
                resp = error_envelope(exc.code, exc.message, kind="protocol")
                resp["id"] = None
            except Exception as exc:
                resp = error_envelope(ERROR_INTERNAL, f"خطأ بروتوكول: {exc}", kind="internal")
                resp["id"] = None
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    finally:
        dispatcher.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Matn <-> contract-engine JSON-RPC bridge")
    parser.add_argument("--data-dir", default=str(ROOT / "data" / "ce"))
    parser.add_argument("--demo", action="store_true", help="Seed sample demo files when the database is empty")
    args = parser.parse_args()
    demo_env = os.environ.get("MATN_DEMO_MODE", "0").strip().lower() in ("1", "true", "yes")
    _serve_stdio(pathlib.Path(args.data_dir), demo_mode=bool(args.demo or demo_env))
