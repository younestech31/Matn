"""Draft authoring, revisions, variables, exclusions, working copies, and template inspection."""
from __future__ import annotations

import json
import pathlib
from typing import Iterable

from .. import authoring, library, lifecycle, tokens, working_copies
from ..db import sha256_hex, utcnow
from ..docx_engine import normalize_template, template_token_stream, template_tokens
from ..validation import format_issue, validate_render
from .common import (
    VARIABLE_REASON_AR,
    EngineError,
    _check_typed_value,
    _simple_diff,
)


class DraftServiceMixin:
    # -------------------------------------------------------------- authoring
    def modele_labels(self) -> list[dict]:
        return self.modeles.all()

    def create_modele(
        self, type_label: str, label: str, markdown: str, direction: str = "RTL"
    ) -> int:
        type_row = self.types.by_label(type_label) or {"id": self.types.ensure(type_label)}
        modele_id = self.modeles.create(
            type_acte_id=type_row["id"],
            label=label,
            markdown=markdown,
            direction=direction,
            source="local",
            created_at=utcnow(),
        )
        doc = authoring.parse(markdown)
        for clause in doc.clauses:
            self.clauses.create(
                modele_id=modele_id,
                position=clause.position,
                title=clause.title,
                body=clause.body,
                include_default=1,
            )
        return modele_id

    def start_draft(
        self,
        depot_id: int,
        modele_id: int | None = None,
        markdown: str | None = None,
        actor: str = "local",
    ) -> dict:
        self._require("draft.edit")
        depot = self.depot(depot_id)
        if markdown is None:
            modele = self.modeles.get(modele_id) if modele_id else None
            if modele is None:
                raise EngineError("اختر نموذجًا أو ألصق نصًا")
            markdown = modele["markdown"]
        draft = self.brouillons.ensure_by_depot(
            depot_id,
            modele_id,
            markdown,
            direction=(self.modeles.get(modele_id) or {}).get("direction", "RTL")
            if modele_id
            else "RTL",
        )
        self._sync_variables(draft["id"], markdown)
        if not self.revisions.for_brouillon(draft["id"]):
            self.revisions.append(draft["id"], actor, markdown, "", "بداية التحرير")
        self.audit.append(
            actor, "draft.start", "brouillon", draft["id"], f"modele={modele_id}", "REQ-DATA-01"
        )
        if depot["state"] in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.INDEXED):
            self._set_state(depot_id, lifecycle.DRAFTED, self.actor(actor), reason="تحرير")
        return self.brouillon_view(depot_id)

    def brouillon_view(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            raise EngineError("لا توجد مسوّدة")
        stored = {v["name"]: v for v in self.variables.for_brouillon(draft["id"])}
        doc = authoring.parse(draft["markdown"])
        variables = []
        for var in doc.variables:
            row = stored.get(var.name)
            variables.append({
                "name": var.name,
                "vtype": (row or {}).get("vtype") or var.vtype,
                "value": (row or {}).get("value", ""),
                "occurrences": var.occurrences,
                "clauses": var.clauses,
            })
        values_by_name = {v["name"]: v.get("value", "") for v in variables}
        return {
            "depot": depot,
            "acte": acte,
            "draft": draft,
            # Segments are Python-parsed presentation structure: the UI renders
            # them verbatim and never re-parses [name|filter] syntax itself.
            "clauses": [
                {**c.as_dict(), "segments": authoring.body_segments(c.body, values_by_name)}
                for c in doc.clauses
            ],
            "variables": variables,
            "warnings": doc.warnings,
            "excluded": self.exclusions(depot_id),
            "working_copy": self.working_copy_status(depot_id),
            "signing": self.resolve_signing_date(depot_id),
        }

    def _sync_variables(self, brouillon_id: int, markdown: str) -> None:
        doc = authoring.parse(markdown)
        existing = {v["name"]: v for v in self.variables.for_brouillon(brouillon_id)}
        for var in doc.variables:
            row = existing.get(var.name)
            self.variables.upsert(
                brouillon_id,
                var.name,
                (row or {}).get("vtype") or var.vtype,
                (row or {}).get("value", ""),
            )

    def save_draft(
        self, depot_id: int, markdown: str, actor: str = "local", reason: str = ""
    ) -> dict:
        self._require("draft.edit")
        draft = self.brouillons.by_depot(depot_id)
        if draft is None:
            raise EngineError("لا توجد مسوّدة")
        if draft["frozen"]:
            raise EngineError(
                "المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — افتح إصدارًا جديدًا أولًا"
            )
        self.brouillons.save_markdown(draft["id"], markdown)
        self._sync_variables(draft["id"], markdown)
        diff = _simple_diff(draft["markdown"], markdown)
        self.revisions.append(draft["id"], actor, markdown, diff, reason or "حفظ")
        self.audit.append(
            actor,
            "draft.save",
            "brouillon",
            draft["id"],
            f"chars={len(markdown)} diff_lines={len(diff.splitlines())}",
            "REQ-AUD-01",
        )
        if self.depot(depot_id)["state"] in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.INDEXED):
            self._set_state(depot_id, lifecycle.DRAFTED, self.actor(actor), reason="تحرير")
        return self.brouillon_view(depot_id)

    # ------------------------------------------------------------ إصدارات النص
    def _draft_row(self, depot_id: int) -> dict:
        self.depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            raise EngineError(VARIABLE_REASON_AR["no-draft"])
        return draft

    def _snapshot_rows(self, draft: dict) -> list[dict]:
        """اللقطة 1 هي النصّ الابتدائي؛ الترقيم بحسب ترتيب الإضافة لا الوقت."""
        rows = self.revisions.for_brouillon(draft["id"])
        rows.sort(key=lambda r: (str(r["created_at"]), int(r["id"])))
        return rows

    def snapshot_history(self, depot_id: int, limit: int = 50) -> list[dict]:
        draft = self._draft_row(depot_id)
        rows = self._snapshot_rows(draft)
        total = len(rows)
        out = []
        for index, row in enumerate(rows, start=1):
            out.append({
                "revision": index,
                "actor": row["actor"],
                "created_at": row["created_at"],
                "reason": row["reason"] or "",
                "chars": len(row["snapshot_md"] or ""),
                "diff_lines": len((row["diff"] or "").splitlines()),
                "current": index == total,
            })
        out.reverse()
        return out[:limit]

    def snapshot_view(self, depot_id: int, revision: int) -> dict:
        draft = self._draft_row(depot_id)
        rows = self._snapshot_rows(draft)
        if not 1 <= int(revision) <= len(rows):
            raise EngineError(f"لا يوجد إصدار رقم {revision} (المتاح: 1..{len(rows)})")
        row = rows[int(revision) - 1]
        return {
            "revision": int(revision),
            "actor": row["actor"],
            "created_at": row["created_at"],
            "reason": row["reason"] or "",
            "markdown": row["snapshot_md"] or "",
            "diff": row["diff"] or "",
        }

    def restore_snapshot(self, depot_id: int, revision: int, actor: str = "local") -> dict:
        """يعيد نصّ إصدار سابق **كإصدار جديد** — السجل لا يُعاد كتابته."""
        self._require("draft.edit")
        draft = self._draft_row(depot_id)
        if draft["frozen"]:
            raise EngineError(
                "المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — افتح إصدارًا جديدًا أولًا"
            )
        snapshot = self.snapshot_view(depot_id, revision)
        reason = f"استعادة الإصدار {int(revision)}"
        diff = _simple_diff(draft["markdown"], snapshot["markdown"])
        self.brouillons.save_markdown(draft["id"], snapshot["markdown"])
        self._sync_variables(draft["id"], snapshot["markdown"])
        self.revisions.append(draft["id"], actor, snapshot["markdown"], diff, reason)
        self.audit.append(
            actor,
            "draft.restore",
            "brouillon",
            draft["id"],
            f"revision={int(revision)}",
            "REQ-AUD-01",
        )
        return self.brouillon_view(depot_id)

    def set_variable(
        self,
        depot_id: int,
        name: str,
        value: str,
        vtype: str | None = None,
        actor: str = "local",
    ) -> None:
        self._require("draft.edit")
        draft = self._draft_row(depot_id)
        if draft["frozen"]:
            raise EngineError(
                "المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — افتح إصدارًا جديدًا أولًا"
            )
        existing = {v["name"]: v for v in self.variables.for_brouillon(draft["id"])}
        current = existing.get(name, {})
        if vtype is None:
            vtype = current.get("vtype") or authoring.guess_type(name)
        self.variables.upsert(draft["id"], name, vtype, value)
        self.audit.append(
            actor, "variable.set", "brouillon", draft["id"], f"{name}({vtype})", "REQ-VAR-01"
        )

    def variable_values(self, depot_id: int) -> dict[str, str]:
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return {}
        return {v["name"]: v["value"] for v in self.variables.for_brouillon(draft["id"])}

    def set_exclusions(self, depot_id: int, positions: Iterable[int]) -> None:
        self._require("draft.edit")
        draft = self._draft_row(depot_id)
        if draft["frozen"]:
            raise EngineError(
                "المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — افتح إصدارًا جديدًا أولًا"
            )
        self.settings.set_json(f"draft.excluded.{draft['id']}", sorted(int(p) for p in positions))

    def exclusions(self, depot_id: int) -> list[int]:
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return []
        return self.settings.get_json(f"draft.excluded.{draft['id']}", [])

    # --------------------------------------- working copy & fingerprint
    def _compute_draft_fingerprint(self, depot_id: int, draft: dict | None = None) -> str:
        """بصمة حتمية تجمع النص والمتغيرات والاستثناءات وتواريخ الإمضاء وبيانات الأطراف."""
        depot = self.depot(depot_id)
        draft = draft or self.brouillons.by_depot(depot_id)
        if not draft:
            return ""
        vars_payload = sorted(
            [
                {"name": v["name"], "vtype": v["vtype"], "value": v["value"]}
                for v in self.variables.for_brouillon(draft["id"])
            ],
            key=lambda x: x["name"],
        )
        signing = self.resolve_signing_date(depot_id)
        dates_payload = [
            {
                "seq": int(d["seq"]),
                "signed_at": d["signed_at"],
                "party_label": d.get("party_label") or "",
                "is_designated": int(d.get("is_designated") or 0),
            }
            for d in signing["dates"]
        ]
        canonical = {
            "revision_no": int(draft.get("revision_no") or 1),
            "markdown": draft.get("markdown") or "",
            "variables": vars_payload,
            "exclusions": sorted(int(p) for p in self.exclusions(depot_id)),
            "signing_dates": dates_payload,
            "signing_date_rule": signing["rule"],
            "depot": {
                "party1": depot.get("party1") or "",
                "party2": depot.get("party2") or "",
                "declared_value": float(depot.get("declared_value") or 0),
                "type_acte_id": depot.get("type_acte_id"),
            },
        }
        # قالب المكتب الفعّال يدخل البصمة: تغييره يجعل نسخ العمل القديمة غير محدثة.
        # لا يُضاف المفتاح إطلاقًا عند عدم وجود تخصيص، فتبقى بصمات المكاتب كما هي.
        office = self.office_template_fingerprints()
        if office:
            canonical["office_templates"] = office
        encoded = json.dumps(
            canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return sha256_hex(encoded)

    def draft_fingerprint(self, depot_id: int) -> str:
        return self._compute_draft_fingerprint(depot_id)

    def working_copy_root(self) -> pathlib.Path:
        configured = (self.settings.get("working_copy.root_dir") or "").strip()
        if configured:
            return pathlib.Path(configured).expanduser()
        return working_copies.default_working_root()

    def _working_copy_rel_path(self, depot: dict, template_key: str = "acte") -> str:
        acte = self.actes.by_depot(depot["id"])
        year = int(acte["year"]) if acte else int(depot["year"])
        ref_no = int(acte["num"]) if acte else int(depot["ref_no"])
        return working_copies.build_rel_path(year, ref_no, template_key)

    def working_copy_status(self, depot_id: int, template_key: str = "acte") -> dict:
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return {
                "downloaded": False,
                "up_to_date": False,
                "stale": False,
                "status": "not_created",
                "orphaned": False,
                "externally_modified": False,
                "exists_on_disk": False,
                "filename": working_copies.working_filename(template_key),
                "rel_path": "",
                "abs_path": "",
                "file_bytes": 0,
                "file_sha256": "",
                "disk_sha256": "",
                "fingerprint": "",
                "working_copy_fingerprint": "",
                "working_copy_docx_sha": "",
                "working_copy_at": "",
                "last_generated_at": "",
                "file": None,
                "reason": "لا توجد مسوّدة بعد",
            }
        current_fp = self._compute_draft_fingerprint(depot_id, draft)
        recorded_fp = draft.get("working_copy_fingerprint") or ""
        record = self.working_copies.get_for(depot_id, template_key)
        root = self.working_copy_root()
        rel_path = record["rel_path"] if record else ""
        abs_path_str = ""
        exists_on_disk = False
        file_bytes = 0
        disk_sha = ""
        externally_modified = False

        if record and rel_path:
            try:
                abs_path = working_copies.resolve_safe_path(root, rel_path)
                abs_path_str = str(abs_path)
                if abs_path.is_file():
                    exists_on_disk = True
                    file_bytes = abs_path.stat().st_size
                    disk_sha = working_copies.file_sha256(abs_path)
                    if record.get("file_sha256") and disk_sha != record["file_sha256"]:
                        externally_modified = True
            except working_copies.WorkingCopyPathError:
                abs_path_str = ""

        # Orphan detection: no DB record, but a file already sits at the exact
        # path the engine would write to. It must be reported (and protected by
        # atomic_write's orphan rule), never treated as "no working copy yet".
        orphaned = False
        if not record and not (draft.get("working_copy_docx_sha") or ""):
            try:
                orphan_rel = self._working_copy_rel_path(self.depot(depot_id), template_key)
                orphan_abs = working_copies.resolve_safe_path(root, orphan_rel)
                if orphan_abs.is_file():
                    orphaned = True
                    rel_path = orphan_rel
                    abs_path_str = str(orphan_abs)
                    exists_on_disk = True
                    file_bytes = orphan_abs.stat().st_size
                    disk_sha = working_copies.file_sha256(orphan_abs)
                    externally_modified = True
            except (working_copies.WorkingCopyPathError, EngineError, KeyError, TypeError, ValueError):
                orphaned = False

        # Fall back to recorded_fp for legacy DBs upgraded from v6 without a local record yet
        effective_fp = (record.get("draft_fingerprint") if record else "") or recorded_fp
        downloaded = bool(record or recorded_fp)
        up_to_date = bool(
            effective_fp
            and effective_fp == current_fp
            and not externally_modified
            and (not record or exists_on_disk)
        )
        stale = bool(effective_fp and effective_fp != current_fp)

        if orphaned:
            status = "orphaned"
            reason = (
                "يوجد ملف في مسار نسخة العمل المتوقع دون سجل مقابل في قاعدة البيانات "
                "(ملف يتيم) — لن يُستبدل تلقائيًا؛ قارنه ثم اختر الاحتفاظ بنسخة خارجية والتحديث"
            )
        elif not downloaded:
            status = "not_created"
            reason = "لم تُنشأ نسخة العمل للمراجعة بعد — أنشئ نسخة العمل أولًا"
        elif externally_modified:
            status = "externally_modified"
            reason = (
                "تم تعديل ملف نسخة العمل خارج برنامج مَتْن — "
                "لن يُستبدل تلقائيًا حفاظًا على تعديلاتك"
            )
        elif record and not exists_on_disk:
            status = "missing"
            reason = "ملف نسخة العمل مفقود من المسار المحلي — أعد توليده"
        elif stale:
            status = "stale"
            reason = (
                "تم تعديل المسوّدة أو المتغيرات أو تواريخ الإمضاء بعد إنشاء نسخة العمل"
                " أو تغيّر قالب المكتب — حدّث نسخة العمل للمطابقة قبل الاعتماد"
            )
        elif up_to_date:
            status = "up_to_date"
            reason = ""
        else:
            status = "unavailable"
            reason = "حالة نسخة العمل غير متاحة"

        working_files = self.files.for_depot(depot_id, mode="working")
        latest_file = working_files[-1] if working_files else None
        last_at = (record.get("last_generated_at") if record else "") or (draft.get("working_copy_at") or "")
        return {
            "downloaded": downloaded,
            "up_to_date": up_to_date,
            "stale": stale,
            "status": status,
            "orphaned": orphaned,
            "externally_modified": externally_modified,
            "exists_on_disk": exists_on_disk,
            "filename": working_copies.working_filename(template_key),
            "rel_path": rel_path,
            "abs_path": abs_path_str,
            "file_bytes": file_bytes or (int(record["file_bytes"]) if record else 0),
            "file_sha256": (record.get("file_sha256") if record else "") or (draft.get("working_copy_docx_sha") or ""),
            "disk_sha256": disk_sha,
            "fingerprint": current_fp,
            "working_copy_fingerprint": effective_fp,
            "downloaded_fingerprint": effective_fp,
            "current_fingerprint": current_fp,
            "working_copy_docx_sha": (record.get("file_sha256") if record else "") or (draft.get("working_copy_docx_sha") or ""),
            "working_copy_at": last_at,
            "last_generated_at": last_at,
            "file": latest_file,
            "reason": reason,
        }

    def save_working_copy(
        self,
        depot_id: int,
        template_key: str = "acte",
        actor: str = "local",
        backup_external: bool = False,
    ) -> dict:
        """Create or atomically update the single local working copy for (depot_id, template_key)."""
        return self.download_working_copy(
            depot_id,
            template_key=template_key,
            actor=actor,
            backup_external=backup_external,
        )

    def download_working_copy(
        self,
        depot_id: int,
        template_key: str = "acte",
        actor: str = "local",
        backup_external: bool = False,
    ) -> dict:
        """يولّد أو يُحدِّث نسخة عمل محلية واحدة للمراجعة (DOCX) دون تجميد المسوّدة أو تكرار الملفات."""
        self._require("draft.edit")
        depot = self.depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            raise EngineError("لا توجد مسوّدة لتحميل نسخة العمل")
        if draft["frozen"]:
            raise EngineError(
                "هذا الإصدار معتمَد ومقفل — استعمل التصدير الرسمي أو افتح إصدارًا جديدًا"
            )
        readiness = self.validate_variables(depot_id)
        unfilled = authoring.unresolved_in(draft["markdown"], self.variable_values(depot_id))
        typed_bad = [e for e in readiness["errors"] if e["reason"] != "empty"]
        if unfilled or typed_bad:
            msgs = []
            if unfilled:
                msgs.append("متغيرات غير معبّأة: " + "، ".join(unfilled))
            if typed_bad:
                msgs.append(
                    "قيم غير صالحة: "
                    + "، ".join(f"{e['name']} ({e['message']})" for e in typed_bad)
                )
            raise EngineError("أكمل حقول المسوّدة قبل إنشاء نسخة العمل: " + " | ".join(msgs))

        payload, report = self.render_preview(depot_id, template_key, mode="working")
        result = validate_render(report, payload, require_index=False, require_signing_date=False)
        if not result.ok:
            raise EngineError(
                "نسخة العمل غير صالحة: " + " | ".join(format_issue(i) for i in result.errors)
            )

        fp = self._compute_draft_fingerprint(depot_id, draft)
        payload_sha = sha256_hex(payload)
        root = self.working_copy_root()
        existing = self.working_copies.get_for(depot_id, template_key)
        rel_path = existing["rel_path"] if existing else self._working_copy_rel_path(depot, template_key)
        target = working_copies.resolve_safe_path(root, rel_path)

        # Idempotent reuse: if file exists on disk, matches recorded SHA-256, and matches draft fingerprint,
        # do NOT write a new file or insert a duplicate DB row.
        if existing and target.is_file():
            disk_sha = working_copies.file_sha256(target)
            if (
                disk_sha == existing["file_sha256"]
                and existing["draft_fingerprint"] == fp
                and existing["file_sha256"] == payload_sha
            ):
                if draft.get("working_copy_fingerprint") != fp:
                    self.brouillons.record_working_copy(
                        draft["id"], fp, disk_sha, existing["last_generated_at"]
                    )
                self.audit.append(
                    actor,
                    "draft.working_copy.reused",
                    "brouillon",
                    draft["id"],
                    f"{template_key} rev={draft.get('revision_no', 1)} fp={fp[:16]} sha256={disk_sha[:16]}",
                    "REQ-VER-01",
                )
                return {
                    "id": existing["id"],
                    "action": "reused",
                    "idempotent": True,
                    "template_key": template_key,
                    "filename": working_copies.working_filename(template_key),
                    "rel_path": rel_path,
                    "abs_path": str(target),
                    "bytes": target.stat().st_size,
                    "sha256": disk_sha,
                    "doc_type": f"working_{template_key}",
                    "mode": "working",
                    "working_copy_fingerprint": fp,
                    "working_copy_at": existing["last_generated_at"],
                    "up_to_date": True,
                    "frozen": False,
                    "status": "up_to_date",
                    "report": report.summary(),
                }

        # Adoption path: no DB record, but the file on disk is byte-identical
        # to what the engine would write now. Adopting it loses nothing (the
        # bytes are exactly the current rendering) and repairs the missing
        # record instead of tripping the orphan rule. Any *different* orphan
        # content still goes through atomic_write's protection below.
        if not existing and target.is_file():
            if working_copies.file_sha256(target) == payload_sha:
                downloaded_at = utcnow()
                record = self.working_copies.upsert(
                    depot_id,
                    template_key,
                    revision_no=int(draft.get("revision_no") or 1),
                    rel_path=rel_path,
                    file_sha256=payload_sha,
                    draft_fingerprint=fp,
                    file_bytes=target.stat().st_size,
                    status="up_to_date",
                    generated_at=downloaded_at,
                )
                self.brouillons.record_working_copy(
                    draft["id"], fp, payload_sha, downloaded_at
                )
                self.audit.append(
                    actor,
                    "draft.working_copy.adopted",
                    "brouillon",
                    draft["id"],
                    f"{template_key} rev={draft.get('revision_no', 1)} fp={fp[:16]} sha256={payload_sha[:16]}",
                    "REQ-VER-01",
                )
                return {
                    "id": record["id"],
                    "action": "adopted",
                    "idempotent": True,
                    "template_key": template_key,
                    "filename": working_copies.working_filename(template_key),
                    "rel_path": rel_path,
                    "abs_path": str(target),
                    "bytes": target.stat().st_size,
                    "sha256": payload_sha,
                    "doc_type": f"working_{template_key}",
                    "mode": "working",
                    "working_copy_fingerprint": fp,
                    "working_copy_at": downloaded_at,
                    "up_to_date": True,
                    "frozen": False,
                    "status": "up_to_date",
                    "report": report.summary(),
                }

        # Atomic write with external-edit and locked-file protection.
        # Legacy DBs upgraded from v6 may hold the last written SHA-256 on the
        # draft row without a working_copy record yet — honor it as the
        # expected hash; with neither record, atomic_write applies the orphan
        # rule (refuses to overwrite an unrecorded file unless the caller
        # explicitly chose backup_external).
        expected_sha = (existing["file_sha256"] if existing else "") or (draft.get("working_copy_docx_sha") or "")
        try:
            write_res = working_copies.atomic_write(
                root,
                rel_path,
                payload,
                expected_existing_sha256=expected_sha,
                backup_external=backup_external,
            )
        except working_copies.WorkingCopyExternallyModifiedError as exc:
            self.working_copies.set_status(depot_id, template_key, "externally_modified")
            raise EngineError(str(exc)) from exc
        except working_copies.WorkingCopyError as exc:
            raise EngineError(str(exc)) from exc

        downloaded_at = utcnow()
        action = "updated" if existing else "created"
        record = self.working_copies.upsert(
            depot_id,
            template_key,
            revision_no=int(draft.get("revision_no") or 1),
            rel_path=write_res.rel_path,
            file_sha256=write_res.sha256,
            draft_fingerprint=fp,
            file_bytes=write_res.bytes,
            status="up_to_date",
            generated_at=downloaded_at,
        )
        self.brouillons.record_working_copy(draft["id"], fp, write_res.sha256, downloaded_at)
        self.audit.append(
            actor,
            f"draft.working_copy.{action}",
            "brouillon",
            draft["id"],
            f"{template_key} rev={draft.get('revision_no', 1)} fp={fp[:16]} sha256={write_res.sha256[:16]}"
            + (f" backup={pathlib.Path(write_res.backup_path).name}" if write_res.backup_path else ""),
            "REQ-VER-01",
        )
        return {
            "id": record["id"],
            "action": action,
            "idempotent": False,
            "template_key": template_key,
            "filename": working_copies.working_filename(template_key),
            "rel_path": write_res.rel_path,
            "abs_path": str(write_res.abs_path),
            "backup_path": write_res.backup_path,
            "bytes": write_res.bytes,
            "sha256": write_res.sha256,
            "doc_type": f"working_{template_key}",
            "mode": "working",
            "original_name": working_copies.working_filename(template_key),
            "working_copy_fingerprint": fp,
            "working_copy_at": downloaded_at,
            "up_to_date": True,
            "frozen": False,
            "status": "up_to_date",
            "report": report.summary(),
        }

    def open_working_copy(self, depot_id: int, template_key: str = "acte") -> dict:
        """Open the current local working copy in the OS default application (Microsoft Word)."""
        record = self.working_copies.get_for(depot_id, template_key)
        if not record:
            raise EngineError("لا توجد نسخة عمل محفوظة لهذا العقد بعد")
        path = working_copies.resolve_safe_path(self.working_copy_root(), record["rel_path"])
        try:
            working_copies.open_in_default_app(path)
        except working_copies.WorkingCopyError as exc:
            raise EngineError(str(exc)) from exc
        return {"opened": True, "abs_path": str(path), "rel_path": record["rel_path"]}

    def reveal_working_copy(self, depot_id: int, template_key: str = "acte") -> dict:
        """Open the folder containing the current local working copy in the OS file explorer."""
        record = self.working_copies.get_for(depot_id, template_key)
        if not record:
            raise EngineError("لا توجد نسخة عمل محفوظة لهذا العقد بعد")
        path = working_copies.resolve_safe_path(self.working_copy_root(), record["rel_path"])
        try:
            working_copies.reveal_in_explorer(path)
        except working_copies.WorkingCopyError as exc:
            raise EngineError(str(exc)) from exc
        return {"revealed": True, "abs_path": str(path), "rel_path": record["rel_path"]}

    def inventory_legacy_working_files(self) -> dict:
        """Conservative metadata inventory of legacy working-file records.

        This reports duplicate hashes among rows with mode='working'. It does not
        prove that vault bytes are reclaimable or inspect archive/delivery references.
        Physical cleanup remains disabled until Vault has safe unlink/reference checks.
        """
        rows = self.files.find("mode=?", ("working",))
        total_bytes = 0
        seen_shas: set[str] = set()
        duplicates = []
        unique = []
        for r in rows:
            b = int(r.get("bytes") or 0)
            total_bytes += b
            sha = r.get("sha256") or ""
            item = {
                "id": r["id"],
                "depot_id": r["depot_id"],
                "original_name": r.get("original_name") or "",
                "bytes": b,
                "sha256": sha,
                "created_at": r.get("created_at") or "",
            }
            if sha and sha in seen_shas:
                duplicates.append(item)
            else:
                if sha:
                    seen_shas.add(sha)
                unique.append(item)
        return {
            "total_files": len(rows),
            "unique_count": len(unique),
            "duplicate_count": len(duplicates),
            "duplicate_bytes": sum(d["bytes"] for d in duplicates),
            "reclaimable_bytes": 0,
            "cleanup_supported": False,
            "total_bytes": total_bytes,
            "duplicates": duplicates,
            "unique": unique,
            "official_excluded": True,
        }

    def cleanup_legacy_working_files(self, *, dry_run: bool = True, confirmed: bool = False) -> dict:
        """Read-only guard until physical vault deletion and reference checks are implemented.

        The current Vault has no unlink operation. Deleting generated_file rows alone
        would orphan encrypted blobs while falsely reporting reclaimed disk space.
        """
        inv = self.inventory_legacy_working_files()
        if not dry_run:
            raise EngineError(
                "تنظيف النسخ القديمة معطّل حاليًا: حذف سجل قاعدة البيانات وحده لا يحذف "
                "ملف الخزنة المشفّر، ولا توجد بعد آلية موثوقة لفحص المراجع وحذف الملف فعليًا."
            )
        return {
            "dry_run": True,
            "deleted": 0,
            "reclaimed_bytes": 0,
            "cleanup_supported": False,
            **inv,
        }

    # ---------------------------------------------------------------- library
    def install_library(self) -> library.InstallResult:
        """ثبّت القوالب الرسمية أو أصلح الناقص والمختلف منها دون مساس ببيانات أخرى."""
        return library.install(self.templates_dir, self.lib_dir, self.templates)

    def parity(self) -> dict:
        return library.parity_report(self.templates, self.templates_dir, self.lib_dir)

    def library_status(self) -> dict:
        """هل المكتبة الرسمية كاملة ومثبّتة؟ (17 قالبًا بمطابقة البيان)"""
        check = library.check_library(self.templates_dir)
        pending = library.pending_install(self.templates_dir, self.lib_dir)
        return {
            "expected": check["expected"],
            "verified": check["verified"],
            "installed": check["expected"] - len(pending),
            "pending": pending,
            "problems": check["problems"],
            "ready": check["complete"] and not pending,
        }

    def template_status(self) -> list[dict]:
        return self.templates.all()

    # ------------------------------------------------------------ VAR-03 index
    def clause_index(self) -> list[dict]:
        """Central clause index over the literal texts (REQ-VAR-03)."""
        return [
            dict(r)
            for r in self.db.query(
                "SELECT c.id, c.modele_id, c.position, c.title, c.body, m.label AS modele "
                "FROM clause c LEFT JOIN act_modele m ON m.id = c.modele_id "
                "ORDER BY m.label, c.position"
            )
        ]

    def search_clauses(self, query: str, limit: int = 50) -> list[dict]:
        q = (query or "").strip()
        if not q:
            return []
        return [
            dict(r)
            for r in self.db.query(
                "SELECT c.id, c.modele_id, c.position, c.title, c.body, m.label AS modele "
                "FROM clause c LEFT JOIN act_modele m ON m.id = c.modele_id "
                "WHERE c.title LIKE ? OR c.body LIKE ? ORDER BY m.label, c.position LIMIT ?",
                (f"%{q}%", f"%{q}%", limit),
            )
        ]

    def clause_usage(self, text: str) -> int:
        """How often a clause text is reused across modèles (verbatim count)."""
        return sum(1 for row in self.clause_index() if row["body"] == text)

    def drafts_ready(self) -> list[dict]:
        """مسوّدات اكتملت حقولها — قائمة عمل المحرّر."""
        out = []
        for depot in self.depots.all():
            if depot["state"] != lifecycle.DRAFTED or depot.get("is_approved"):
                continue
            if not self.brouillons.by_depot(depot["id"]):
                continue
            ready = self.draft_readiness(depot["id"])
            if ready["ok"]:
                out.append({
                    "depot_id": depot["id"],
                    "ref_no": depot["ref_no"],
                    "party1": depot["party1"],
                    "party2": depot["party2"],
                    "headline": ready["headline"],
                })
        return out

    def work_queue(self, limit: int = 8) -> dict:
        """ما ينتظر عملًا الآن — الفعل بالعربية مع المرجع والسبب."""
        from .. import today as today_module

        return today_module.summary(self, limit=limit)

    # ====================================================================== #
    # فاحص القوالب الكامل (REQ-TPL-02)
    # ====================================================================== #
    KNOWN_EXPORT_TOKENS = {
        "office_name", "office_name_fr", "office_addr", "office_addr_fr", "office_wilaya",
        "office_baladia", "office_tasjil", "office_tel", "office_fax", "office_mail",
        "notaire_name", "notaire_title", "notaire_qualite", "office_tel_fax",
        "type_acte", "nom_acte", "c_1", "c_2", "party_1", "party_2", "parties",
        "act_value", "declared_value", "today_date", "today_iso", "today_year", "date",
        "num_acte", "n_anne", "n_anne_year", "repertoire", "repertoire_ar",
        "repertoire_paren", "date_acte", "act_date", "pages_acte", "pages2lettre_acte",
        "date2lettre_acte", "date2lettre_acte_only", "anne2lettre_acte",
        "jourmois2lettre_acte", "act_value_letters", "prix_vente", "khoms_value",
        "valeur_khoms", "total", "total_chiffre", "totalLettre",
        "tasjil_acte", "tasjil_date", "tasjil_tax", "pub_conserv", "pub_conserv_wilaya",
        "pub_tax", "pub_journal", "pub_general", "boal_text_ar", "boal_text_fr",
        "client_name", "client_n", "adresse", "numtolettre", "tva", "espece", "cheque",
        "Motif", "ministere", "unite_travail", "name", "id_f", "index", "index2",
        "sm_f", "taba3", "at3ab", "chahr", "champre", "consultation", "autre",
        "frais_dossier", "fiscal_par1", "fiscal_par2", "fiscal_par3", "fiscal_par4",
        "fiscal_par5", "letters_ar",
    }
    CONTROL_TOKENS = {"block", "/block", "titre", "clause", "else", "/if", "/each"}

    def template_report(self, key: str) -> dict:
        """تقرير فاحص كامل: مقسوم/مجهول/مكرّر/غير مستخدم/بنية الكتل."""
        return self._report_from_bytes(self.template_bytes(key), key)

    def check_template_bytes(self, payload: bytes, name: str = "<bytes>") -> dict:
        """فحص قالب **قبل** تثبيته: نفس الفاحص على بايتات خام (يُستخدم في CLI)."""
        return self._report_from_bytes(payload, name)

    def _report_from_bytes(self, raw: bytes, key: str) -> dict:
        _payload, findings = normalize_template(raw)
        inventory = template_tokens(raw)
        token_list = inventory["tokens"]
        names = []
        for raw_token in token_list:
            name = raw_token.strip("${}").split("|")[0]
            names.append(name)
        stream = [t.strip("${}") for t in template_token_stream(raw)]
        control = [
            n
            for n in names
            if n in self.CONTROL_TOKENS or n.startswith(("if:", "ifnot:", "each:", "req:"))
        ]
        data_names = [n for n in names if n not in control]
        duplicates = sorted({n for n in data_names if data_names.count(n) > 1})
        unknown = sorted({n for n in data_names if n not in self.KNOWN_EXPORT_TOKENS})
        structure = self._structure_problems(stream)
        balance = {
            "block_open": names.count("block"),
            "block_close": names.count("/block"),
            "if_open": sum(1 for n in names if n.startswith(("if:", "ifnot:"))),
            "if_close": names.count("/if"),
            "else": names.count("else"),
            "each_open": sum(1 for n in names if n.startswith("each:")),
            "each_close": names.count("/each"),
        }
        unbalanced = bool(structure)
        return {
            "key": key,
            "tokens": len(token_list),
            "control_tokens": sorted(set(control)),
            "split_tokens": sum(f["split_tokens"] for f in findings),
            "unknown_tokens": unknown,
            "duplicate_tokens": duplicates,
            "unused_tokens": [],
            "balance": balance,
            "structure": structure,
            "unbalanced": unbalanced,
            "ok": not unknown and not unbalanced,
        }

    @staticmethod
    def _structure_problems(names: list[str]) -> list[dict]:
        """تحليل بنيوي لترتيب الكتل وتداخلها، لا مجرد عدّ فتح وإغلاق."""
        stack: list[str] = []
        problems: list[dict] = []

        def opener(name: str) -> str:
            if name.startswith(("if:", "ifnot:")):
                return "if"
            if name.startswith("each:"):
                return "each"
            if name == "block":
                return "block"
            return ""

        closers = {"/if": "if", "/each": "each", "/block": "block"}

        for position, name in enumerate(names):
            if name == "else":
                if not stack or stack[-1] != "if":
                    problems.append({
                        "reason": "else-outside-if",
                        "position": position,
                        "token": name,
                    })
                continue
            if name in closers:
                expected = closers[name]
                if not stack:
                    problems.append({
                        "reason": "close-without-open",
                        "position": position,
                        "token": name,
                    })
                elif stack[-1] != expected:
                    problems.append({
                        "reason": "mismatched-nesting",
                        "position": position,
                        "token": name,
                        "open": stack[-1],
                    })
                    stack.pop()
                else:
                    stack.pop()
                continue
            k = opener(name)
            if k:
                stack.append(k)
        if stack:
            problems.append({"reason": "unclosed-block", "open": list(stack)})
        return problems

    def template_report_for_depot(self, depot_id: int, key: str) -> dict:
        report = self.template_report(key)
        ctx = self.build_context(depot_id)
        provided = set(ctx.values) | set(ctx.variables) | set(ctx.entity_tags)
        report["unused_tokens"] = sorted(
            {
                n
                for n in ctx.values
                if isinstance(ctx.values[n], str) and n not in report.get("_used", set())
            }
            - self._template_names(key)
        )
        report["missing_in_context"] = sorted(
            n
            for n in self._template_names(key)
            if n not in self.KNOWN_EXPORT_TOKENS and n not in provided
        )
        return report

    def _template_names(self, key: str) -> set[str]:
        inventory = template_tokens(self.template_bytes(key))
        names = set()
        for raw_token in inventory["tokens"]:
            names.add(raw_token.strip("${}").split("|")[0])
        return names - self.CONTROL_TOKENS

    # ====================================================================== #
    # التحقق الدلالي للمتغيرات (REQ-VAR-01)
    # ====================================================================== #
    def validate_variables(self, depot_id: int) -> dict:
        """يفرض النوع: مبلغ رقمي، تاريخ مقروء، شخص من السجل، مساحة موجبة…"""
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return {
                "errors": [],
                "warnings": [],
                "ok": False,
                "reason": VARIABLE_REASON_AR["no-draft"],
                "message": VARIABLE_REASON_AR["no-draft"],
            }
        rows = self.variables.for_brouillon(draft["id"])
        errors, warnings = [], []
        for row in rows:
            name, vtype, value = row["name"], row["vtype"], (row["value"] or "").strip()
            reason = "empty" if not value else _check_typed_value(vtype, value, self)
            if reason:
                errors.append({
                    "name": name,
                    "vtype": vtype,
                    "reason": reason,
                    "field": name,
                    "message": VARIABLE_REASON_AR.get(reason, reason),
                })
        filter_kinds = {
            "letters": "amount",
            "amount_letters": "amount",
            "amount_words_with_digits": "amount",
            "area": "area",
            "area_letters": "area",
            "area_words_with_digits": "area",
            "date_ar": "date",
            "date_letters": "date",
            "date_words_with_digits": "date",
            "year_letters": "year",
            "number_letters": "number",
            "number_words_with_digits": "number",
        }
        for token in tokens.scan(draft["markdown"], syntaxes=("bracket",)).tokens:
            kinds = [
                filter_kinds[f.split("=", 1)[0].strip()]
                for f in token.filters
                if f.split("=", 1)[0].strip() in filter_kinds
            ]
            if not kinds:
                continue
            row = next((r for r in rows if r["name"] == token.name), None)
            if row and row["value"] and not any(e["name"] == token.name for e in errors):
                try:
                    for spec in token.filters:
                        if spec.split("=", 1)[0].strip() in filter_kinds:
                            tokens.apply_filter(row["value"], spec)
                except ValueError as exc:
                    errors.append({
                        "name": token.name,
                        "field": token.name,
                        "vtype": row["vtype"],
                        "reason": f"{kinds[0]}-filter",
                        "message": str(exc),
                    })
        return {"errors": errors, "warnings": warnings, "ok": not errors}

    def draft_readiness(self, depot_id: int) -> dict:
        """فحص الجاهزية المستمر للمسوّدة — نسخة العمل والاعتماد بدون مرحلة وسيطة."""
        draft = self.brouillons.by_depot(depot_id)
        working_copy = self.working_copy_status(depot_id)
        signing = self.resolve_signing_date(depot_id)
        if not draft:
            message = VARIABLE_REASON_AR["no-draft"]
            return {
                "ok": False,
                "approvable": False,
                "blocking": [{"field": "", "name": "", "code": "no-draft", "message": message}],
                "warnings": [],
                "headline": message,
                "working_copy": working_copy,
                "signing": signing,
                "checks": [],
            }
        blocking = []
        doc = authoring.parse(draft["markdown"])
        if not doc.clauses:
            blocking.append({
                "field": "",
                "name": "",
                "code": "no-clauses",
                "message": VARIABLE_REASON_AR["no-clauses"],
            })
        for error in self.validate_variables(depot_id)["errors"]:
            blocking.append({
                "field": error["field"],
                "name": error["field"],
                "code": error["reason"],
                "message": error["message"],
            })
        warnings = [
            {"field": "", "code": w.split(":", 1)[0], "message": w}
            for w in doc.warnings
        ]
        approvable = bool(self.evaluate(depot_id, lifecycle.APPROVED))
        if blocking:
            count = len(blocking)
            headline = "حقل واحد يحتاج إكمالًا" if count == 1 else f"{count} حقول تحتاج إكمالًا"
        elif approvable:
            headline = "المسوّدة ونسخة العمل جاهزتان للاعتماد"
        elif working_copy["stale"]:
            headline = "تغيّرت المسوّدة — أعد تحميل نسخة العمل للمراجعة قبل الاعتماد"
        else:
            headline = "المسوّدة مكتملة — حمّل نسخة العمل للمراجعة قبل الاعتماد"
        return {
            "ok": not blocking,
            "approvable": approvable,
            "blocking": blocking,
            "warnings": warnings,
            "headline": headline,
            "working_copy": working_copy,
            "signing": signing,
            "checks": self._readiness_checks(depot_id),
        }
