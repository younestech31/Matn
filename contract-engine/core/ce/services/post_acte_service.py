"""Post-act registration, publication, delivery receipts, archiving, and compliance."""
from __future__ import annotations

from datetime import date
import json
import re

from .. import lifecycle, receipt, receipt_pdf
from ..db import sha256_hex, utcnow
from .common import EngineError, _fmt_date


class PostActeServiceMixin:
    def record_registration(
        self,
        depot_id: int,
        ref_no: str,
        ref_date: str,
        office_name: str,
        tax: float = 0.0,
        note: str = "",
    ) -> int:
        self._require("integrate")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        ref_id = self.integrations.create(
            acte_id=acte["id"],
            kind="registration",
            ref_no=ref_no,
            ref_date=ref_date,
            office_name=office_name,
            tax=float(tax),
            note=note,
            created_at=utcnow(),
        )
        self.audit.append(
            "local",
            "integration.registration",
            "acte",
            acte["id"],
            f"{ref_no} {office_name}",
            "REQ-LEG-01",
        )
        self._try_advance(depot_id, lifecycle.REGISTERED)
        return ref_id

    def record_publication(
        self,
        depot_id: int,
        ref_no: str,
        ref_date: str,
        conservancy: str,
        tax: float = 0.0,
        note: str = "",
    ) -> int:
        self._require("integrate")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        ref_id = self.integrations.create(
            acte_id=acte["id"],
            kind="publication",
            ref_no=ref_no,
            ref_date=ref_date,
            office_name=conservancy,
            tax=float(tax),
            note=note,
            created_at=utcnow(),
        )
        self.audit.append(
            "local",
            "integration.publication",
            "acte",
            acte["id"],
            f"{ref_no} {conservancy}",
            "REQ-LEG-01",
        )
        self._try_advance(depot_id, lifecycle.PUBLISHED)
        return ref_id

    def deliver(
        self,
        depot_id: int,
        doc_kind: str,
        recipient: str,
        ref_no: str = "",
        note: str = "",
    ) -> int:
        self._require("deliver")
        self.require_active_license("تسجيل تسليم الوثائق")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery_id = self.deliveries.create(
            acte_id=acte["id"],
            doc_kind=doc_kind,
            ref_no=ref_no,
            recipient=recipient,
            delivered_at=utcnow(),
            state="DELIVERED",
            note=note,
        )
        self.audit.append(
            "local",
            "delivery.register",
            "acte",
            acte["id"],
            f"{doc_kind} → {recipient}",
            "REQ-LEG-01",
        )
        self._try_advance(depot_id, lifecycle.DELIVERED)
        return delivery_id

    def delivery_receipt(
        self,
        depot_id: int,
        delivery_id: int,
        actor: str = "local",
        as_pdf: bool = False,
    ) -> dict:
        """وصل تسليم قابل للطبع: من استلم، ماذا، متى، وبأي بصمة."""
        self._require("deliver")
        self.require_active_license("إصدار وصل التسليم")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery = self.deliveries.get(delivery_id)
        if not delivery or delivery["acte_id"] != acte["id"]:
            raise EngineError(f"لا يوجد تسليم رقم {delivery_id} لهذا العقد")
        office = self.office.get_office()
        depot = self.depot(depot_id)
        attestation = self.attestations.by_acte(acte["id"])
        lines = [
            f"المكتب: {office['name_ar']} — {office['wilaya']}",
            f"رقم العقد: {acte['year']}/{int(acte['num']):04d}"
            + (f" (ملحق {int(acte['bis'])})" if acte.get("bis") else ""),
            f"تاريخ العقد: {_fmt_date(acte['act_date'])}",
            f"نوع العقد: {self.depot_view(depot_id)['type'].get('label_ar') or '—'}",
            f"الأطراف: {depot['party1']} / {depot['party2']}",
            f"الوثيقة المسلَّمة: {delivery['doc_kind']}",
            f"المستلم: {delivery['recipient']}",
            f"تاريخ التسليم: {str(delivery['delivered_at'])[:19].replace('T', ' ')}",
            f"مرجع التسليم: {delivery['ref_no'] or '—'}",
        ]
        if attestation:
            lines.append(f"بصمة النسخة المعتمدة: {attestation['docx_sha'][:32]}…")
        if delivery.get("note"):
            lines.append(f"ملاحظة: {delivery['note']}")
        lines.append("توقيع المستلم: ................................")
        previous = self._receipt_prints(acte["id"], delivery_id)
        print_no = len(previous) + 1
        issued_at = utcnow()
        if print_no > 1:
            origin = self.files.get(previous[0]["id"])
            lines.append(
                f"نسخة معادة رقم {print_no} — الأصل طُبع في "
                f"{str(origin['created_at'])[:19].replace('T', ' ')}"
            )
        payload = receipt.build_receipt(
            "وصل تسليم وثيقة" + ("" if print_no == 1 else f" (نسخة معادة {print_no})"),
            lines,
            footer="يُسلَّم هذا الوصل مع الوثيقة، ويُحفظ أصلُه في ملف العقد.",
        )
        stored = self.vault.store(payload, "docx")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"],
            doc_type="wasl_taslim",
            mode="official",
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=f"wasl_{acte['num']}.docx",
            bytes=stored.bytes,
            sha256=stored.sha256,
            template_key="",
            unresolved=0,
            attested=1,
            created_at=issued_at,
            created_by=actor,
        )
        action = "delivery.receipt" if print_no == 1 else "delivery.receipt_reprint"
        self.audit.append(
            actor,
            action,
            "acte",
            acte["id"],
            f"delivery={delivery_id} print_no={print_no} sha256={stored.sha256[:16]}",
            "REQ-LEG-01",
        )
        result = {
            "id": file_id,
            "sha256": stored.sha256,
            "bytes": stored.bytes,
            "text": receipt.extract_text(payload),
            "print_no": print_no,
            "reprint": print_no > 1,
            "issued_at": issued_at,
            "filename": f"wasl_{acte['num']}.docx",
        }
        if as_pdf:
            pdf = receipt_pdf.render_pdf(
                self.receipt_meta(
                    depot_id, delivery_id, print_no=print_no, issued_at=issued_at
                )
            )
            renderer, faithful = "receipt-a4", True
            result.update({
                "render": pdf,
                "renderer": renderer,
                "faithful": faithful,
                "pdf_sha256": sha256_hex(pdf),
                "pdf_bytes": len(pdf),
                "filename": f"wasl_{acte['num']}.pdf",
                "note": "وصل A4 مصمَّم (ترويسة المكتب، جدول حقول، خانتا توقيع) — لا حاجة إلى Word",
            })
            self.audit.append(
                actor,
                "delivery.receipt_pdf",
                "acte",
                acte["id"],
                f"delivery={delivery_id} print_no={print_no} renderer={renderer} faithful={int(faithful)}",
                "REQ-LEG-04",
            )
        return result

    def receipt_meta(
        self,
        depot_id: int,
        delivery_id: int,
        *,
        print_no: int = 1,
        issued_at: str = "",
    ) -> dict:
        """بيانات الوصل كما تُرسم على الورق (منفصلة عن الرسم لتُختبر)."""
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery = self.deliveries.get(delivery_id)
        if not delivery or delivery["acte_id"] != acte["id"]:
            raise EngineError(f"لا يوجد تسليم رقم {delivery_id} لهذا العقد")
        office = self.office.get_office()
        depot = self.depot(depot_id)
        attestation = self.attestations.by_acte(acte["id"])
        office_line = " · ".join(
            part
            for part in (
                office.get("addr_ar"),
                office.get("tasjil_office"),
                f"الهاتف {office['tel']}" if office.get("tel") else "",
                office.get("mail"),
            )
            if part
        )
        fields = [
            (
                "رقم العقد",
                f"{acte['year']}/{int(acte['num']):04d}"
                + (f" (ملحق {int(acte['bis'])})" if acte.get("bis") else ""),
            ),
            ("تاريخ العقد", _fmt_date(acte["act_date"])),
            ("نوع العقد", self.depot_view(depot_id)["type"].get("label_ar") or "—"),
            ("الأطراف", f"{depot['party1']} / {depot['party2']}"),
            ("الوثيقة المسلَّمة", delivery["doc_kind"]),
            ("المستلم", delivery["recipient"]),
            ("تاريخ التسليم", str(delivery["delivered_at"])[:19].replace("T", " ")),
            ("مرجع التسليم", delivery["ref_no"] or "—"),
        ]
        if attestation:
            fields.append(("بصمة النسخة المعتمدة", attestation["docx_sha"][:32]))
        if delivery.get("note"):
            fields.append(("ملاحظة التسليم", delivery["note"]))
        digest = (attestation or {}).get("docx_sha", "")[:32] or acte.get("chain_hash", "")[:32]
        return {
            "office_name": office.get("name_ar") or "",
            "office_line": office_line,
            "document_title": "وصل تسليم وثيقة",
            "subtitle": "" if print_no == 1 else f"نسخة معادة رقم {print_no}",
            "statement": (
                "أقرّ أنا الموقّع أدناه باستلام الوثيقة الموصوفة أعلاه، وأتحمّل مسؤولية حفظها."
            ),
            "fields": fields,
            "note": "يُسلَّم هذا الوصل مع الوثيقة، ويُحفظ أصلُه في ملف العقد.",
            "signature_labels": ["توقيع المستلم", "خاتم المكتب"],
            "footer": "لا يُعتدّ بهذا الوصل بلا توقيع المستلم. أي كشط أو تعديل يُبطله.",
            "print_no": print_no,
            "digest": digest,
            "issued_at": str(issued_at)[:16].replace("T", " "),
        }

    def _receipt_prints(
        self, acte_id: int, delivery_id: int | None = None
    ) -> list[dict]:
        rows = [
            row
            for row in self.files.for_acte(acte_id)
            if row["doc_type"] == "wasl_taslim"
        ]
        if not rows:
            return []
        owners: dict[str, str] = {}
        for entry in self.audit.entries(2000):
            if entry["action"] not in {"delivery.receipt", "delivery.receipt_reprint"}:
                continue
            detail = entry["detail"] or ""
            digest = re.search(r"sha256=([0-9a-f]{16})", detail)
            owner = re.search(r"delivery=(\d+)", detail)
            if digest:
                owners[digest.group(1)] = owner.group(1) if owner else ""
        if delivery_id is not None:
            wanted = str(int(delivery_id))
            rows = [
                row
                for row in rows
                if owners.get(str(row["sha256"])[:16]) == wanted
            ]
        rows.sort(key=lambda row: (str(row["created_at"]), int(row["id"])))
        return rows

    def receipt_history(self, depot_id: int, delivery_id: int) -> list[dict]:
        """كل طبعات وصل تسليم معيّن: رقمها، وقتها، وبصمتها."""
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery = self.deliveries.get(delivery_id)
        if not delivery or delivery["acte_id"] != acte["id"]:
            raise EngineError(f"لا يوجد تسليم رقم {delivery_id} لهذا العقد")
        out = []
        for index, row in enumerate(self._receipt_prints(acte["id"], delivery_id), start=1):
            out.append({
                "print_no": index,
                "id": row["id"],
                "at": row["created_at"],
                "sha256": row["sha256"],
                "bytes": row["bytes"],
                "reprint": index > 1,
            })
        return out

    def verify_archive_for(self, depot_id: int) -> dict:
        """فحص حزمة أرشيف ملف واحد من دون فحص المكتب كله."""
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        folder = f"{acte['year']}/{int(acte['num']):04d}"
        if not (self.vault.root / "archive" / folder / "manifest.json").exists():
            return {"folder": folder, "ok": False, "reason": "no-package", "files": 0, "bad": []}
        return self.verify_archive(folder)

    def archive_package(self, depot_id: int) -> dict:
        """REQ-DOC-01 / ARCH-01: حزمة أرشيف واحدة تشمل كل مكوّنات العقد."""
        self._require("archive")
        self.require_active_license("أرشفة حزمة العقد")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        attachments = self.verify_attachments(depot_id)
        if not attachments["ok"]:
            raise EngineError("أرشفة مرفوضة: مرفق مفقود أو بصمته مختلفة")
        folder = f"{acte['year']}/{acte['num']:04d}"
        target_dir = self.vault.root / "archive" / folder
        target_dir.mkdir(parents=True, exist_ok=True)
        manifest: list[dict] = []

        def _write(name: str, payload: bytes, kind: str) -> None:
            digest = self.vault.put(f"archive/{folder}/{name}", payload)
            manifest.append({
                "file": name,
                "kind": kind,
                "sha256": digest,
                "bytes": len(payload),
            })
            self.archives.create(
                acte_id=acte["id"],
                folder=folder,
                rel_path=f"archive/{folder}/{name}",
                sha256=digest,
                created_at=utcnow(),
            )

        for row in self.files.for_depot(depot_id, mode="official"):
            payload = self.vault.read(row["rel_path"])
            _write(f"doc_{row['doc_type']}_{row['uuid'][:8]}.docx", payload, "generated")

        for doc in self.depot_docs.for_depot(depot_id):
            if not doc["stored_uuid"]:
                continue
            payload = self.document_bytes(doc["id"])
            ext = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}.get(
                doc["mime"], "bin"
            )
            _write(f"src_{doc['id']}_{doc['stored_uuid'][:8]}.{ext}", payload, "attachment")

        records = {
            "acte": {
                k: acte[k]
                for k in ("id", "num", "year", "bis", "act_date", "pages", "repertoire")
            },
            "integrations": self.integrations.for_acte(acte["id"]),
            "deliveries": self.deliveries.for_acte(acte["id"]),
            "attestations": self.attestations.all_for_acte(acte["id"]),
            "revisions": self.revision_history(depot_id),
            "documents": self.depot_docs.for_depot(depot_id),
            "numbering": {
                "chain_seq": acte["chain_seq"],
                "chain_hash": acte["chain_hash"],
                "chain_prev": acte["chain_prev"],
            },
        }
        _write(
            "records.json",
            json.dumps(records, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
            "records",
        )

        audit_rows = self.db.query(
            "SELECT * FROM audit_log WHERE entity='acte' AND entity_id=? ORDER BY id",
            (str(acte["id"]),),
        )
        audit_ok, audit_msg = self.verify_audit()
        _write(
            "audit.json",
            json.dumps(
                {
                    "chain_ok": audit_ok,
                    "message": audit_msg,
                    "entries": [dict(r) for r in audit_rows],
                },
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8"),
            "audit",
        )

        manifest_payload = json.dumps(
            {
                "acte": acte["repertoire"],
                "files": manifest,
                "attachments_ok": attachments["ok"],
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        manifest_sha = self.vault.put(f"archive/{folder}/manifest.json", manifest_payload)
        self.archive_seals.create(
            acte_id=acte["id"],
            folder=folder,
            manifest_sha256=manifest_sha,
            files=len(manifest),
            created_at=utcnow(),
        )
        self.audit.append(
            "local",
            "archive.package",
            "acte",
            acte["id"],
            f"folder={folder} files={len(manifest)} manifest={manifest_sha[:16]}",
            "REQ-DOC-01",
        )
        self._try_advance(depot_id, lifecycle.ARCHIVED)
        return {
            "folder": folder,
            "files": len(manifest),
            "attachments": sum(1 for m in manifest if m["kind"] == "attachment"),
            "generated": sum(1 for m in manifest if m["kind"] == "generated"),
            "manifest_sha256": manifest_sha,
        }

    def verify_archive(self, folder: str) -> dict:
        """تحقّق دوري من سلامة الأرشيف (ARCH-01): كل ملف مقابل بصمته في manifest."""
        target_dir = self.vault.root / "archive" / folder
        manifest_path = target_dir / "manifest.json"
        if not manifest_path.exists():
            raise EngineError("لا توجد حزمة أرشيف بهذا المسار")
        manifest_raw = self.vault.read(f"archive/{folder}/manifest.json")
        manifest = json.loads(manifest_raw.decode("utf-8"))
        bad = []
        for item in manifest["files"]:
            try:
                payload = self.vault.read(f"archive/{folder}/{item['file']}")
            except FileNotFoundError:
                bad.append({"file": item["file"], "reason": "missing"})
                continue
            except Exception as exc:  # noqa: BLE001
                bad.append({"file": item["file"], "reason": f"unreadable: {exc}"})
                continue
            if sha256_hex(payload) != item["sha256"]:
                bad.append({"file": item["file"], "reason": "hash-mismatch"})
        seal = self.archive_seals.find_one("folder=?", (folder,))
        if seal is None:
            bad.append({"file": "manifest.json", "reason": "no-seal"})
        elif sha256_hex(manifest_raw) != seal["manifest_sha256"]:
            bad.append({"file": "manifest.json", "reason": "manifest-mismatch"})
        elif len(manifest["files"]) != int(seal["files"]):
            bad.append({"file": "manifest.json", "reason": "file-count-mismatch"})
        return {
            "folder": folder,
            "files": len(manifest["files"]),
            "bad": bad,
            "ok": not bad,
            "sealed": seal is not None,
            "manifest_sha256": sha256_hex(manifest_raw),
        }

    def compliance_status(self, window_days: int | None = None) -> dict:
        """Legal deadlines as a tracked obligation."""
        window = window_days or int(self.settings.get("legal.window_days", "30") or 30)
        today = date.today()
        rows: list[dict] = []
        for acte in self.actes.all():
            try:
                act_date = date.fromisoformat(str(acte["act_date"])[:10])
            except ValueError:
                continue
            age = (today - act_date).days
            registered = bool(self.integrations.for_acte(acte["id"], "registration"))
            published = bool(self.integrations.for_acte(acte["id"], "publication"))
            at_risk = age > window and not registered
            rows.append({
                "acte_id": acte["id"],
                "repertoire": acte["repertoire"],
                "act_date": acte["act_date"],
                "days_elapsed": age,
                "registered": registered,
                "published": published,
                "at_risk": at_risk,
                "window_days": window,
                "remaining": max(0, window - age),
            })
        return {
            "window_days": window,
            "at_risk": [r for r in rows if r["at_risk"]],
            "items": rows,
        }

    def monthly_report(self) -> dict:
        """Monthly compliance report (LEG-01): per month, counts + at-risk list."""
        status = self.compliance_status()
        monthly: dict[str, dict] = {}
        for row in status["items"]:
            month = str(row["act_date"])[:7]
            bucket = monthly.setdefault(
                month, {"acts": 0, "registered": 0, "published": 0, "at_risk": 0}
            )
            bucket["acts"] += 1
            bucket["registered"] += 1 if row["registered"] else 0
            bucket["published"] += 1 if row["published"] else 0
            bucket["at_risk"] += 1 if row["at_risk"] else 0
        return {
            "window_days": status["window_days"],
            "months": dict(sorted(monthly.items())),
            "at_risk": status["at_risk"],
        }
