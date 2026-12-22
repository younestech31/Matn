"""Official DOCX/PDF export and vault file access."""
from __future__ import annotations

from .. import library, lifecycle
from ..db import sha256_hex, utcnow
from ..export import generated_name_is_opaque, safe_human_name, to_pdf
from ..validation import format_issue, validate_render
from .common import EngineError


class ExportServiceMixin:
    def _require_approved_acte_template(self, depot_id: int) -> None:
        """أصل العقد المُصدَّر يجب أن يُصيَّر بالقالب الذي اعتمده الموثق.

        الاعتماد يسجّل بصمة قالب أصل العقد. الاعتمادات القديمة (قبل الترحيل 0008)
        كانت كلها بالقالب الافتراضي، فتُقارن بصمته. إن تغيّر القالب بعد الاعتماد
        يُرفض التصدير بدل إنشاء أصل يختلف عمّا اعتمده الموثق.
        """
        attestation = self.attestations.by_depot(depot_id) or {}
        pinned = attestation.get("template_sha") or sha256_hex(
            self.default_template_bytes("acte"))
        if pinned != self.template_fingerprint("acte"):
            raise EngineError(
                "التصدير ممنوع: قالب أصل العقد تغيّر بعد اعتماد هذا الإصدار، ولا يُصدَّر "
                "أصل معتمد بقالب مختلف. أعِد القالب الذي اعتُمد به أو افتح مراجعة جديدة "
                "لاعتمادها بالقالب الحالي."
            )

    def export_document(
        self,
        depot_id: int,
        template_key: str,
        doc_type: str | None = None,
        idem_key: str = "",
    ) -> dict:
        self._require("export")
        self.require_active_license("تصدير الوثائق الرسمية")
        depot = self.depot(depot_id)
        if not depot.get("is_approved") or not self._current_revision_attested(depot_id):
            revision = self._current_revision(depot_id)
            raise EngineError(
                f"التصدير ممنوع: الإصدار {revision} غير معتمد "
                "(اعتماد إصدار سابق لا يجيز تصدير إصدار أحدث) — REQ-VER-01"
            )
        acte = self.actes.by_depot(depot_id)
        if not depot.get("is_indexed") or not acte:
            raise EngineError("يجب فهرسة العقد المعتمد في السجل قبل تصدير الوثائق الرسمية")
        if template_key == "acte":
            self._require_approved_acte_template(depot_id)
        payload, report = self.render_preview(depot_id, template_key, mode="official")
        result = validate_render(report, payload, require_index=True, require_signing_date=True)
        if not result.ok:
            raise EngineError(
                "الوثيقة تحتوي مشاكل تمنع التصدير: "
                + " | ".join(format_issue(i) for i in result.errors)
            )
        key = doc_type or (
            library.BY_KEY.get(template_key).doc_type
            if template_key in library.BY_KEY
            else template_key
        )
        if idem_key:
            existing = self.files.find_one(
                "depot_id=? AND idem_key=?", (depot_id, idem_key)
            )
            if existing is not None:
                self.audit.append(
                    "local",
                    "file.export.idem_key",
                    "acte",
                    acte["id"],
                    f"key={idem_key} reuse uuid={existing['uuid']}",
                    "REQ-OPS-01",
                )
                return {
                    "id": existing["id"],
                    "uuid": existing["uuid"],
                    "rel_path": existing["rel_path"],
                    "bytes": existing["bytes"],
                    "sha256": existing["sha256"],
                    "doc_type": existing["doc_type"],
                    "report": report.summary(),
                    "idempotent": True,
                    "idem_key": idem_key,
                }

        digest = sha256_hex(payload)
        for existing in ([] if idem_key else self.files.for_depot(depot_id, mode="official")):
            if existing["sha256"] == digest and existing["doc_type"] == key:
                self.audit.append(
                    "local",
                    "file.export.idempotent",
                    "acte",
                    acte["id"],
                    f"{template_key} reuse uuid={existing['uuid']}",
                    "REQ-OPS-01",
                )
                if self.depot(depot_id)["state"] in (lifecycle.APPROVED, lifecycle.INDEXED):
                    self._set_state(depot_id, lifecycle.EXPORTED, reason="تصدير")
                return {
                    "id": existing["id"],
                    "uuid": existing["uuid"],
                    "rel_path": existing["rel_path"],
                    "bytes": existing["bytes"],
                    "sha256": existing["sha256"],
                    "doc_type": key,
                    "report": report.summary(),
                    "idempotent": True,
                }
        stored = self.vault.store(payload, "docx")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"],
            doc_type=key,
            mode="official",
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=safe_human_name(
                depot["party1"], key, acte["num"], acte["year"]
            ),
            bytes=stored.bytes,
            sha256=stored.sha256,
            template_key=template_key,
            unresolved=len(report.unresolved),
            attested=1 if template_key == "acte" else 0,
            created_at=utcnow(),
            created_by="local",
            idem_key=idem_key,
        )
        self.audit.append(
            "local",
            "file.export",
            "acte",
            acte["id"],
            f"{template_key} uuid={stored.uuid} sha256={stored.sha256[:16]}…",
            "REQ-SEC-01",
        )
        if self.depot(depot_id)["state"] in (lifecycle.APPROVED, lifecycle.INDEXED):
            self._set_state(depot_id, lifecycle.EXPORTED, reason="تصدير")
        return {
            "id": file_id,
            **stored.as_dict(),
            "doc_type": key,
            "report": report.summary(),
            "idem_key": idem_key,
            "idempotent": False,
        }

    def export_pdf(
        self,
        depot_id: int,
        generated_id: int,
        *,
        official_only: bool = False,
    ) -> dict:
        self._require("export")
        self.require_active_license("تصدير ملف PDF")
        acte = self.actes.by_depot(depot_id)
        row = self.files.get(generated_id)
        if not row or int(row["depot_id"]) != int(depot_id):
            raise EngineError("ملف غير موجود لهذا العقد")
        pdf, renderer = to_pdf(self.vault.read(row["rel_path"]))
        faithful = renderer == "libreoffice"
        if official_only and not faithful:
            raise EngineError(
                "التصدير الرسمي لملف PDF يتطلب محرّك تحويل معتمدًا "
                "(مرجع القبول النهائي: Microsoft Word على Windows، أو LibreOffice بعد التحقق). "
                "المُصيِّر النصي البديل مخصّص للمعاينة غير الرسمية فقط."
            )
        pdf_sha = sha256_hex(pdf)
        pdf_doc_type = row["doc_type"] + "_pdf"
        pdf_mode = row.get("mode") or "official"
        # Idempotency for PDF: reuse existing identical PDF (same SHA-256, doc_type, mode, template_key)
        existing_rows = (
            self.files.for_depot(depot_id, mode=pdf_mode)
            if hasattr(self.files, "for_depot")
            else []
        )
        for existing in existing_rows:
            if (
                existing.get("sha256") == pdf_sha
                and existing.get("doc_type") == pdf_doc_type
                and existing.get("template_key") == row.get("template_key")
            ):
                entity = "acte" if acte else "depot"
                entity_id = acte["id"] if acte else depot_id
                self.audit.append(
                    "local",
                    "file.pdf.idempotent",
                    entity,
                    entity_id,
                    f"renderer={renderer} faithful={int(faithful)} reuse uuid={existing['uuid']}",
                    "REQ-OPS-01",
                )
                return {
                    "id": existing["id"],
                    "uuid": existing["uuid"],
                    "rel_path": existing["rel_path"],
                    "bytes": existing["bytes"],
                    "sha256": existing["sha256"],
                    "renderer": renderer,
                    "faithful": faithful,
                    "official_pdf": faithful,
                    "delivery_allowed": faithful,
                    "word_verified": False,
                    "idempotent": True,
                    "note": (
                        "PDF مُحوّل عبر LibreOffice وهو مطابق للقالب — يُنصح بالتحقق النهائي "
                        "من الحقول والتنسيق عبر Microsoft Word على Windows قبل الاعتماد الرسمي."
                        if faithful
                        else "معاينة نصية غير رسمية فقط (fallback-text-rtl) — التنسيق ليس مطابقًا "
                        "للقالب ولا يُسمح بتسليمها كأصل رسمي."
                    ),
                }
        stored = self.vault.store(pdf, "pdf")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"] if acte else None,
            doc_type=pdf_doc_type,
            mode=pdf_mode,
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=row["original_name"].replace(".docx", ".pdf"),
            bytes=stored.bytes,
            sha256=stored.sha256,
            template_key=row["template_key"],
            unresolved=0,
            attested=row["attested"],
            created_at=utcnow(),
            created_by="local",
        )
        entity = "acte" if acte else "depot"
        entity_id = acte["id"] if acte else depot_id
        self.audit.append(
            "local",
            "file.pdf",
            entity,
            entity_id,
            f"renderer={renderer} faithful={int(faithful)} official_only={int(official_only)} uuid={stored.uuid}",
            "REQ-SEC-01",
        )
        return {
            "id": file_id,
            "renderer": renderer,
            "faithful": faithful,
            "official_pdf": faithful,
            "delivery_allowed": faithful,
            "word_verified": False,
            "idempotent": False,
            "note": (
                "PDF مُحوّل عبر LibreOffice وهو مطابق للقالب — يُنصح بالتحقق النهائي "
                "من الحقول والتنسيق عبر Microsoft Word على Windows قبل الاعتماد الرسمي."
                if faithful
                else "معاينة نصية غير رسمية فقط (fallback-text-rtl) — التنسيق ليس مطابقًا "
                "للقالب ولا يُسمح بتسليمها كأصل رسمي."
            ),
            **stored.as_dict(),
        }

    def get_generated_file_location(self, generated_id: int) -> dict:
        """Return safe metadata for an official generated file without duplicating it."""
        row = self.files.get(generated_id)
        if not row:
            raise EngineError("ملف غير موجود")
        if not generated_name_is_opaque(row["rel_path"]):
            raise EngineError("مسار غير مطابق لسياسة التخزين (SEC-01)")
        return {
            "id": row["id"],
            "depot_id": row["depot_id"],
            "doc_type": row["doc_type"],
            "mode": row.get("mode") or "official",
            "original_name": row.get("original_name") or "",
            "sha256": row["sha256"],
            "bytes": int(row.get("bytes") or 0),
            "created_at": row.get("created_at") or "",
            "vault_stored": True,
        }

    def open_file_bytes(self, generated_id: int) -> bytes:
        row = self.files.get(generated_id)
        if not row:
            raise EngineError("ملف غير موجود")
        if not generated_name_is_opaque(row["rel_path"]):
            raise EngineError("مسار غير مطابق لسياسة التخزين (SEC-01)")
        return self.vault.read(row["rel_path"])
