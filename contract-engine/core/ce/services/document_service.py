"""Document context rendering, DOCX/PDF export, integrations, delivery receipts, and archiving."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json
import os
import re

from .. import authoring, library, letters, lifecycle, receipt, receipt_pdf
from ..db import sha256_hex, utcnow
from ..docx_engine import MergeContext, RenderReport, render
from ..export import generated_name_is_opaque, safe_human_name, to_pdf
from ..persons import entity_tags
from ..validation import validate_render
from .common import EngineError, _fmt_date


class DocumentServiceMixin:
    # ------------------------------------------------------------- rendering
    def _office_values(self) -> dict[str, str]:
        o = self.office.get_office()
        return {
            "office_name": o["name_ar"],
            "office_name_fr": o["name_fr"],
            "office_addr": o["addr_ar"],
            "office_addr_fr": o["addr_fr"],
            "office_wilaya": o["wilaya"],
            "office_baladia": o["baladia"],
            "office_tasjil": o["tasjil_office"],
            "office_tel": o["tel"],
            "office_fax": o["fax"],
            "office_mail": o["mail"],
            "notaire_name": o["name_ar"],
            "notaire_title": f"الأستاذ/ {o['name_ar']}",
            "notaire_qualite": f"موثق بـ {o['wilaya']}",
            "office_tel_fax": f"{o['tel']} / {o['fax']}".strip(" /"),
        }

    def today(self) -> date:
        """تاريخ اليوم المرجعي لسياق المستندات (قابل للتثبيت بـ CE_TODAY)."""
        pinned = os.environ.get("CE_TODAY", "").strip()
        if pinned:
            try:
                return date.fromisoformat(pinned[:10])
            except ValueError:
                pass
        return date.today()

    def build_context(self, depot_id: int, *, mode: str = "official") -> MergeContext:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        type_row = self.types.get(depot["type_acte_id"]) or {}
        today = self.today()
        signing = self.resolve_signing_date(depot_id)
        act_date = signing["date"] or (acte["act_date"] if acte else "")
        values = self._office_values()
        declared_val = Decimal(str(depot["declared_value"] or 0))
        khoms = (declared_val / 5).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        values.update({
            "type_acte": type_row.get("label_ar", ""),
            "nom_acte": type_row.get("label_ar", ""),
            "c_1": depot["party1"],
            "c_2": depot["party2"],
            "party_1": depot["party1"],
            "party_2": depot["party2"],
            "parties": f"بين {depot['party1']} و {depot['party2']}".strip(),
            "act_value": f"{declared_val:,.2f}",
            "declared_value": f"{declared_val:,.2f}",
            "act_value_letters": letters.amount_to_words(declared_val, with_numbers=True),
            "prix_vente": letters.amount_to_words(declared_val, with_numbers=True),
            "khoms_value": letters.amount_to_words(khoms, with_numbers=True),
            "valeur_khoms": letters.amount_to_words(khoms, with_numbers=True),
            "total": f"{declared_val:,.2f} دج",
            "total_chiffre": f"{declared_val:,.2f}",
            "numtolettre": letters.amount_to_words(declared_val, with_numbers=True),
            "totalLettre": letters.amount_to_words(declared_val, with_numbers=True),
            "today_date": today.strftime("%Y/%m/%d"),
            "today_iso": today.isoformat(),
            "today_year": str(today.year),
            "date": today.strftime("%Y/%m/%d"),
            "client_name": depot["party1"],
            "client_n": "",
            "adresse": self.office.get_office()["addr_ar"],
            "boal_text_ar": "",
            "boal_text_fr": "",
            "tasjil_acte": "",
            "tasjil_date": "",
            "tasjil_tax": "",
            "pub_conserv": "",
            "pub_conserv_wilaya": "",
            "pub_tax": "",
        })
        if act_date:
            values.update({
                "date_acte": _fmt_date(act_date),
                "act_date": _fmt_date(act_date),
                "date2lettre_acte": letters.day_month_year_with_digits(act_date),
                "date2lettre_acte_only": letters.date_to_words(act_date, with_numbers=True),
                "anne2lettre_acte": letters.year_to_words(act_date, with_numbers=True),
                "jourmois2lettre_acte": (
                    f"{letters.day_month_to_words(act_date)} ({_fmt_date(act_date)})"
                ),
            })
        elif mode == "working":
            values.update({
                "date_acte": "[تاريخ الإمضاء]",
                "act_date": "[تاريخ الإمضاء]",
                "date2lettre_acte": "[تاريخ الإمضاء]",
                "date2lettre_acte_only": "[تاريخ الإمضاء]",
                "anne2lettre_acte": "[السنة عند الإمضاء]",
                "jourmois2lettre_acte": "[اليوم والشهر عند الإمضاء]",
            })
        else:
            values.update({
                "date_acte": "",
                "act_date": "",
                "date2lettre_acte": "",
                "date2lettre_acte_only": "",
                "anne2lettre_acte": "",
                "jourmois2lettre_acte": "",
            })

        if acte:
            values.update({
                "num_acte": acte["repertoire"],
                "n_anne": str(acte["num"]),
                "n_anne_year": acte["repertoire"],
                "repertoire": f"{acte['year']}/{acte['num']}",
                "repertoire_ar": f"{acte['num']}/{acte['year']}",
                "repertoire_paren": f"({acte['year']}/{acte['num']})",
                "pages_acte": str(acte["pages"]),
                "pages2lettre_acte": f"{letters.number_to_words(acte['pages'])} ({acte['pages']})",
            })
            values.update(self._fiscal_paragraphs(depot, acte, type_row))
            registration = self.integrations.for_acte(acte["id"], "registration")
            if registration:
                reg = registration[-1]
                values.update({
                    "tasjil_acte": f"مسجل بـ{reg['office_name']} تحت رقم {reg['ref_no']}",
                    "tasjil_date": _fmt_date(reg["ref_date"]),
                    "tasjil_tax": f"{reg['tax']:,.2f}",
                })
            publication = self.integrations.for_acte(acte["id"], "publication")
            if publication:
                pub = publication[-1]
                values.update({
                    "pub_conserv": pub["office_name"],
                    "pub_conserv_wilaya": pub["office_name"],
                    "pub_tax": f"{pub['tax']:,.2f}",
                })
        else:
            if mode == "working":
                values.update({
                    "num_acte": "[يُخصَّص عند الفهرسة]",
                    "n_anne": "[قيد الفهرسة]",
                    "n_anne_year": f"[ملف رقم {depot['ref_no']}/{depot['year']}]",
                    "repertoire": "[غير مفهرس بعد]",
                    "repertoire_ar": "[غير مفهرس بعد]",
                    "repertoire_paren": "(غير مفهرس بعد)",
                    "pages_acte": "—",
                    "pages2lettre_acte": "—",
                })
            else:
                values.update({
                    "num_acte": "",
                    "n_anne": "",
                    "n_anne_year": "",
                    "repertoire": "",
                    "repertoire_ar": "",
                    "repertoire_paren": "",
                    "pages_acte": "",
                    "pages2lettre_acte": "",
                })
            values.update(self._fiscal_paragraphs(depot, None, type_row))

        entity_tags_map: dict[str, str] = {}
        for index, name in enumerate((depot["party1"], depot["party2"]), start=1):
            person = self.find_person_by_full_name(name)
            if person:
                entity_tags_map.update(entity_tags(person, prefix=f"party{index}."))
        lists = {"parties": self._party_list(depot)}
        aliases = {
            "today_date": "تاريخ_اليوم",
            "num_acte": "رقم_العقد",
            "type_acte": "نوع_العقد",
            "office_name": "اسم_المكتب",
            "office_addr": "عنوان_المكتب",
            "c_1": "الطرف_الأول",
            "c_2": "الطرف_الثاني",
            "act_value": "قيمة_العقد",
        }
        draft = self.brouillons.by_depot(depot_id)
        variables = self.variable_values(depot_id) if draft else {}
        return MergeContext(
            values=values,
            variables=variables,
            entity_tags=entity_tags_map,
            aliases=aliases,
            lists=lists,
        )

    def _party_list(self, depot: dict) -> list[dict]:
        out = []
        for name in [depot["party1"], depot["party2"]]:
            if not name:
                continue
            person = self.find_person_by_full_name(name)
            out.append({
                "name": name,
                "nom": person.last_name if person else "",
                "prenom": person.first_name if person else "",
                "id_number": person.id_number if person else "",
                "paragraph": person.paragraph() if person else name,
            })
        return out

    def _fiscal_paragraphs(
        self, depot: dict, acte: dict | None, type_row: dict
    ) -> dict:
        """Derived composite paragraphs."""
        seller = self.find_person_by_full_name(depot["party1"])
        buyer = self.find_person_by_full_name(depot["party2"])
        ref_line = (
            f"مرجع العقد {acte['repertoire']} بتاريخ {_fmt_date(acte['act_date'])}"
            if acte
            else f"إيداع رقم {depot['ref_no']}/{depot['year']}"
        )
        return {
            "fiscal_par1": (
                f"عقد {type_row.get('label_ar', '')} — "
                f"القيمة المصرحة {float(depot['declared_value']):,.2f} دج"
            ),
            "fiscal_par2": ref_line,
            "fiscal_par3": seller.paragraph() if seller else "",
            "fiscal_par4": buyer.paragraph() if buyer else "",
            "fiscal_par5": letters.amount_to_words(depot["declared_value"], with_numbers=True),
        }

    def template_bytes(self, key: str) -> bytes:
        path = self.lib_dir / f"{key}.docx"
        if not path.exists():
            raise EngineError(f"القالب «{key}» غير مثبّت — راجع المكتبة")
        return path.read_bytes()

    def render_preview(
        self, depot_id: int, template_key: str = "acte", mode: str = "official"
    ) -> tuple[bytes, RenderReport]:
        context = self.build_context(depot_id, mode=mode)
        clauses = self._clauses_for(depot_id)
        return render(self.template_bytes(template_key), context, clauses)

    def _clauses_for(self, depot_id: int) -> list[dict]:
        draft = self.brouillons.by_depot(depot_id)
        markdown = draft["markdown"] if draft else ""
        return authoring.to_clauses(
            markdown,
            self.variable_values(depot_id),
            excluded_positions=self.exclusions(depot_id),
        )

    # ----------------------------------------------------------------- export
    def export_document(
        self,
        depot_id: int,
        template_key: str,
        doc_type: str | None = None,
        idem_key: str = "",
    ) -> dict:
        self._require("export")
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
        payload, report = self.render_preview(depot_id, template_key, mode="official")
        result = validate_render(report, payload, require_index=True, require_signing_date=True)
        if not result.ok:
            raise EngineError(
                "الوثيقة تحتوي مشاكل تمنع التصدير: "
                + " | ".join(i.message for i in result.errors)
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

    def export_pdf(self, depot_id: int, generated_id: int) -> dict:
        acte = self.actes.by_depot(depot_id)
        row = self.files.get(generated_id)
        if not row or int(row["depot_id"]) != int(depot_id):
            raise EngineError("ملف غير موجود لهذا العقد")
        pdf, renderer = to_pdf(self.vault.read(row["rel_path"]))
        stored = self.vault.store(pdf, "pdf")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"] if acte else None,
            doc_type=row["doc_type"] + "_pdf",
            mode=row.get("mode") or "official",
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
        faithful = renderer == "libreoffice"
        entity = "acte" if acte else "depot"
        entity_id = acte["id"] if acte else depot_id
        self.audit.append(
            "local",
            "file.pdf",
            entity,
            entity_id,
            f"renderer={renderer} faithful={int(faithful)} uuid={stored.uuid}",
            "REQ-SEC-01",
        )
        return {
            "id": file_id,
            "renderer": renderer,
            "faithful": faithful,
            "note": (
                "PDF مطابق للقالب (LibreOffice)"
                if faithful
                else "PDF بنسخة نصية بديلة — التنسيق ليس مطابقًا للقالب، لا تُسلّمه كأصل رسمي بلا تنبيه"
            ),
            **stored.as_dict(),
        }

    def open_file_bytes(self, generated_id: int) -> bytes:
        row = self.files.get(generated_id)
        if not row:
            raise EngineError("ملف غير موجود")
        if not generated_name_is_opaque(row["rel_path"]):
            raise EngineError("مسار غير مطابق لسياسة التخزين (SEC-01)")
        return self.vault.read(row["rel_path"])

    # ---------------------------------------------------------- integrations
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
        acte = self.actes.by_depot(depot_id)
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

    # ------------------------------------------------------------------ LEG-01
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
