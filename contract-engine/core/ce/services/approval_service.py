"""Lifecycle gates, signing dates, attestation approval, revisions, and timelines."""
from __future__ import annotations

from datetime import date, datetime

from .. import approval, authoring, lifecycle
from ..db import utcnow
from ..export import safe_human_name
from ..lifecycle import Actor, GateResult
from ..validation import format_issue, validate_render
from .common import (
    SIGNING_DATE_RULE_LABELS_AR,
    SIGNING_DATE_RULES,
    TIMELINE_LABELS,
    EngineError,
)


class ApprovalServiceMixin:
    # ------------------------------------------------------- signing dates
    def signing_date_rule(self, depot_id: int | None = None) -> str:
        default_rule = (self.settings.get("signing.date_rule", "last") or "last").strip()
        if default_rule not in SIGNING_DATE_RULES:
            default_rule = "last"
        if depot_id is None:
            return default_rule
        depot = self.depot(depot_id)
        override = (depot.get("signing_date_rule") or "").strip()
        return override if override in SIGNING_DATE_RULES else default_rule

    def set_signing_date_rule(
        self, rule: str, depot_id: int | None = None, actor: str = "local"
    ) -> dict:
        clean = (rule or "").strip()
        if depot_id is None:
            if clean not in SIGNING_DATE_RULES:
                raise EngineError(f"قاعدة تاريخ الإمضاء غير معروفة: {rule}")
            self.settings.set("signing.date_rule", clean)
            self.audit.append(actor, "signing.rule_default", "system", 0, clean, "REQ-DATA-01")
            return {"rule": clean, "label": SIGNING_DATE_RULE_LABELS_AR[clean]}
        if clean not in ("", *SIGNING_DATE_RULES):
            raise EngineError(f"قاعدة تاريخ الإمضاء غير معروفة: {rule}")
        self._require("draft.edit")
        draft = self.brouillons.by_depot(depot_id)
        if draft and draft["frozen"]:
            raise EngineError(
                "المسوّدة مقفولة بعد الاعتماد — افتح إصدارًا جديدًا لتعديل قاعدة التاريخ"
            )
        self.depots.set_signing_date_rule(depot_id, clean)
        resolved = self.resolve_signing_date(depot_id)
        self.depots.update(depot_id, signature_at=resolved["date"] or "")
        self.audit.append(actor, "signing.rule", "depot", depot_id, resolved["rule"], "REQ-DATA-01")
        return resolved

    def signing_dates(self, depot_id: int) -> list[dict]:
        return self.signing_dates_repo.for_depot(depot_id)

    def set_signing_dates(
        self,
        depot_id: int,
        dates: list[dict],
        rule: str | None = None,
        actor: str = "local",
    ) -> dict:
        """يضبط سلسلة تواريخ الإمضاء المرتّبة (1، 2، 3…) لملف الإيداع."""
        self._require("draft.edit")
        self.depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if draft and draft["frozen"]:
            raise EngineError(
                "المسوّدة مقفولة بعد الاعتماد — افتح إصدارًا جديدًا لتعديل تواريخ الإمضاء"
            )
        cleaned: list[dict] = []
        designated_seen = False
        for idx, item in enumerate(dates or [], start=1):
            raw_date = authoring.normalize_digits(str(item.get("signed_at") or "").strip())
            if not raw_date:
                raise EngineError(f"تاريخ الإمضاء #{idx} فارغ")
            parsed: date | None = None
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
                try:
                    parsed = datetime.strptime(raw_date[:10], fmt).date()
                    break
                except ValueError:
                    continue
            if parsed is None:
                raise EngineError(f"تاريخ الإمضاء #{idx} غير صالح: {raw_date}")
            is_des = bool(item.get("is_designated")) and not designated_seen
            if is_des:
                designated_seen = True
            cleaned.append({
                "seq": idx,
                "signed_at": parsed.isoformat(),
                "party_label": str(item.get("party_label") or "").strip()[:120],
                "note": str(item.get("note") or "").strip()[:300],
                "is_designated": 1 if is_des else 0,
            })
        if rule is not None:
            clean_rule = (rule or "").strip()
            if clean_rule not in ("", *SIGNING_DATE_RULES):
                raise EngineError(f"قاعدة تاريخ الإمضاء غير معروفة: {rule}")
            self.depots.set_signing_date_rule(depot_id, clean_rule)
        self.signing_dates_repo.replace_for_depot(depot_id, cleaned)
        resolved = self.resolve_signing_date(depot_id)
        self.depots.update(depot_id, signature_at=resolved["date"] or "")
        self.audit.append(
            actor,
            "signing.dates_set",
            "depot",
            depot_id,
            f"count={len(cleaned)} rule={resolved['rule']} effective={resolved['date'] or '-'}",
            "REQ-DATA-01",
        )
        return resolved

    def resolve_signing_date(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        dates = self.signing_dates_repo.for_depot(depot_id)
        default_rule = self.signing_date_rule(None)
        override_rule = (depot.get("signing_date_rule") or "").strip()
        rule = override_rule if override_rule in SIGNING_DATE_RULES else default_rule
        selected: dict | None = None
        missing_designated = False
        if dates:
            if rule == "first":
                selected = dates[0]
            elif rule == "designated":
                selected = next((d for d in dates if int(d.get("is_designated") or 0) == 1), None)
                if selected is None:
                    missing_designated = True
            else:
                selected = dates[-1]
        if selected is not None:
            return {
                "date": selected["signed_at"],
                "rule": rule,
                "rule_label": SIGNING_DATE_RULE_LABELS_AR.get(rule, rule),
                "office_default_rule": default_rule,
                "override_rule": override_rule,
                "source": "signing_date",
                "selected": selected,
                "dates": dates,
                "missing_designated": False,
            }
        acte = self.actes.by_depot(depot_id)
        if not missing_designated and acte and (acte.get("act_date") or "").strip():
            return {
                "date": str(acte["act_date"]),
                "rule": rule,
                "rule_label": SIGNING_DATE_RULE_LABELS_AR.get(rule, rule),
                "office_default_rule": default_rule,
                "override_rule": override_rule,
                "source": "acte",
                "selected": None,
                "dates": dates,
                "missing_designated": False,
            }
        return {
            "date": "",
            "rule": rule,
            "rule_label": SIGNING_DATE_RULE_LABELS_AR.get(rule, rule),
            "office_default_rule": default_rule,
            "override_rule": override_rule,
            "source": "",
            "selected": None,
            "dates": dates,
            "missing_designated": missing_designated,
        }

    # --------------------------------------------------------------- lifecycle
    def lifecycle_context(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        variables = self.variable_values(depot_id) if draft else {}
        doc = authoring.parse(draft["markdown"]) if draft else None
        unfilled = authoring.unresolved_in(draft["markdown"], variables) if draft else []
        attestation = self.attestations.by_depot(depot_id)
        official_files = self.files.for_depot(depot_id, mode="official")
        regs = self.integrations.for_acte(acte["id"], "registration") if acte else []
        pubs = self.integrations.for_acte(acte["id"], "publication") if acte else []
        deliveries = self.deliveries.for_acte(acte["id"]) if acte else []
        archives = self.archives.for_acte(acte["id"]) if acte else []
        signing = self.resolve_signing_date(depot_id)
        wc_status = self.working_copy_status(depot_id)
        render_unresolved: list[str] = []
        render_empty: list[str] = []
        if draft:
            payload, report = self.render_preview(depot_id, mode="official")
            render_res = validate_render(
                report,
                payload,
                require_index=bool(acte),
                require_signing_date=bool(signing["date"]),
            )
            render_unresolved = sorted(set(
                render_res.items_of("UNRESOLVED_TOKEN")
                + render_res.items_of("LEFTOVER_TOKEN")
                + render_res.items_of("TECHNICAL_ARTIFACT")
            ))
            render_empty = render_res.items_of("EMPTY_CRITICAL")
        typed = self.validate_variables(depot_id) if draft else {"errors": []}
        attachments = self.verify_attachments(depot_id)
        rev_no = int(draft["revision_no"] or 1) if draft else 1
        rev_attested = bool(
            draft
            and any(
                int(a["revision_no"]) == rev_no
                for a in self.attestations.all_for_depot(depot_id)
            )
        )
        return {
            "missing_documents": self.missing_documents(depot_id),
            "docs_enforced": self.type_docs_enforced(depot["type_acte_id"]),
            "typed_errors": [
                f"{e['name']}: {e['message']}" for e in typed["errors"] if e["reason"] != "empty"
            ],
            "attachments_bad": [b["label"] for b in attachments["bad"]],
            "type_acte_id": depot["type_acte_id"],
            "declared_value": depot["declared_value"],
            "party1": depot["party1"],
            "is_approved": bool(depot.get("is_approved")),
            "is_indexed": bool(depot.get("is_indexed")),
            "draft_markdown": draft["markdown"] if draft else "",
            "clause_count": len(doc.clauses) if doc else 0,
            "draft_warnings": doc.warnings if doc else [],
            "unfilled_variables": unfilled,
            "preamble_present": bool(
                doc and any(w.startswith("PREAMBLE_PRESENT") for w in doc.warnings)
            ),
            "render_unresolved": render_unresolved,
            "render_empty": render_empty,
            "working_copy_verified": bool(wc_status["up_to_date"]),
            "working_copy_reason": wc_status["reason"],
            "attestation_exists": attestation is not None,
            "revision_no": rev_no,
            "revision_attested": rev_attested,
            "generated_ok": any(f["unresolved"] == 0 for f in official_files),
            "registration_ref": bool(regs),
            "publication_ref": bool(pubs),
            "delivery_ref": bool(deliveries),
            "archive_ref": bool(archives),
        }

    def evaluate(
        self, depot_id: int, target: str, actor: Actor | None = None
    ) -> GateResult:
        lc = lifecycle.Lifecycle(lambda: self.lifecycle_context(depot_id))
        return lc.evaluate(self.depot(depot_id)["state"], target, actor or self.actor())

    def next_step(self, depot_id: int, actor: Actor | None = None) -> str | None:
        lc = lifecycle.Lifecycle(lambda: self.lifecycle_context(depot_id))
        return lc.best_next(self.depot(depot_id)["state"], actor or self.actor())

    def advance(
        self,
        depot_id: int,
        target: str,
        actor: Actor | None = None,
        force: bool = False,
        reason: str = "",
    ) -> None:
        actor = actor or self.actor()
        depot = self.depot(depot_id)
        if target == lifecycle.APPROVED:
            raise EngineError("الاعتماد يتم عبر approve() لأنه يولّد الإشهاد والبصمة")
        if target == lifecycle.INDEXED and not depot.get("is_approved"):
            raise EngineError("لا يمكن الفهرسة قبل اعتماد المسوّدة وتوقيعها")
        gate = self.evaluate(depot_id, target, actor)
        if not gate:
            if not force:
                raise EngineError("انتقال مرفوض: " + " | ".join(gate.reasons))
            if not (reason or "").strip():
                raise EngineError(
                    "تجاوز بوابة مرفوض بلا سبب مكتوب (REQ-AUD-01): "
                    + " | ".join(gate.reasons)
                )
            self.audit.append(
                actor.label,
                "state.override",
                "depot",
                depot_id,
                f"{depot['state']} → {target}: {reason}",
                "REQ-AUD-01",
            )
        self._set_state(depot_id, target, actor, reason)

    def _set_state(
        self,
        depot_id: int,
        target: str,
        actor: Actor | None = None,
        reason: str = "",
    ) -> None:
        """Write the state and mirror it on the act (no gate evaluation)."""
        actor = actor or self.actor()
        depot = self.depot(depot_id)
        self.depots.set_state(depot_id, target)
        acte = self.actes.by_depot(depot_id)
        if acte:
            self.actes.update(acte["id"], state=target)
        self.audit.append(
            actor.label,
            "state.transition",
            "depot",
            depot_id,
            f"{depot['state']} → {target} {reason}".strip(),
            "REQ-STATE-01",
        )

    def _try_advance(self, depot_id: int, target: str) -> None:
        gate = self.evaluate(depot_id, target)
        if gate:
            self.advance(depot_id, target)

    # ---------------------------------------------------------------- approval
    def _require(self, permission: str) -> Actor:
        actor = self.actor()
        if not actor.can(permission):
            self.audit.append(
                "local",
                "permission.denied",
                "system",
                0,
                f"{actor.username} ({actor.role}) -> {permission}",
                "REQ-ROLE-01",
            )
            raise EngineError(
                f"صلاحية مرفوضة: الدور «{actor.role}» لا يملك «{permission}»"
            )
        return actor

    def _current_revision(self, depot_id: int) -> int:
        draft = self.brouillons.by_depot(depot_id)
        return int(draft["revision_no"] or 1) if draft else 1

    def _current_revision_attested(self, depot_id: int) -> bool:
        revision = self._current_revision(depot_id)
        return any(
            int(a["revision_no"]) == revision
            for a in self.attestations.all_for_depot(depot_id)
        )

    def approve(self, depot_id: int, signer: str = "local", notes: str = "") -> dict:
        """VER-01/VER-02: verify working copy fingerprint, freeze the draft, seal the hash."""
        self._require("approve")
        depot = self.depot(depot_id)
        current_draft = self.brouillons.by_depot(depot_id)
        if not current_draft:
            raise EngineError("لا توجد مسوّدة لهذا الملف")
        current_revision = int(current_draft["revision_no"] or 1)
        already = [
            a
            for a in self.attestations.all_for_depot(depot_id)
            if int(a["revision_no"]) == current_revision
        ]
        if already:
            raise EngineError(
                f"الإصدار {current_revision} معتمَد مسبقًا (REQ-VER-01) — "
                "افتح إصدارًا جديدًا للتعديل"
            )
        gate = self.evaluate(depot_id, lifecycle.APPROVED)
        if not gate:
            raise EngineError("لا يمكن الاعتماد: " + " | ".join(gate.reasons))
        acte = self.actes.by_depot(depot_id)
        signing = self.resolve_signing_date(depot_id)
        payload, report = self.render_preview(depot_id, "acte", mode="official")
        result = validate_render(
            report,
            payload,
            require_index=bool(acte),
            require_signing_date=bool(signing["date"]),
        )
        if not result.ok:
            raise EngineError(
                "الوثيقة غير صالحة: " + " | ".join(format_issue(i) for i in result.errors)
            )
        stored = self.vault.store(payload, "docx")
        row = approval.build(
            depot,
            acte,
            current_draft["markdown"],
            payload,
            stored.rel_path,
            signer,
            notes,
            revision=current_revision,
            brouillon_id=current_draft["id"],
        )
        # تثبيت قالب أصل العقد الذي اعتُمد به: التصدير لاحقًا لا يُنشئ أصلًا بقالب آخر
        row["template_sha"] = self.template_fingerprint("acte")
        self.attestations.create(**row)
        num_for_name = int(acte["num"]) if acte else int(depot["ref_no"])
        year_for_name = int(acte["year"]) if acte else int(depot["year"])
        self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"] if acte else None,
            doc_type="acte",
            mode="official",
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=safe_human_name(depot["party1"], "acte", num_for_name, year_for_name),
            bytes=stored.bytes,
            sha256=stored.sha256,
            template_key="acte",
            unresolved=len(report.unresolved),
            attested=1,
            created_at=utcnow(),
            created_by=signer,
        )
        self.brouillons.freeze(current_draft["id"])
        self.depots.set_approved(depot_id)
        self._set_state(depot_id, lifecycle.APPROVED, self.actor(signer), reason=row["number"])
        self.audit.append(
            signer,
            "acte.attest",
            "depot",
            depot_id,
            f"{row['number']} sha256={stored.sha256[:16]}…",
            "REQ-VER-01",
        )
        return {"attestation": self.attestations.by_depot(depot_id), "file": stored.as_dict()}

    # ====================================================================== #
    # فحص الجاهزية والاعتماد المباشر
    # ====================================================================== #
    def _readiness_checks(self, depot_id: int) -> list[dict]:
        """الفحوص الحيّة المستمرة التي تسبق الاعتماد، كل واحد بحالته ورسالته العربية."""
        ctx = self.lifecycle_context(depot_id)
        checked = []

        if ctx["unfilled_variables"] or ctx["typed_errors"]:
            message = "; ".join(
                filter(
                    None,
                    [
                        (
                            "متغيرات غير معبّأة: " + "، ".join(ctx["unfilled_variables"])
                        )
                        if ctx["unfilled_variables"]
                        else "",
                        (
                            "قيم لا تطابق نوعها: " + "، ".join(ctx["typed_errors"])
                        )
                        if ctx["typed_errors"]
                        else "",
                    ],
                )
            )
            checked.append({"code": "variables", "status": "error", "message": message})
        else:
            checked.append({
                "code": "variables",
                "status": "ok",
                "message": "كل المتغيرات معبّأة وصحيحة النوع",
            })

        render_issue = "; ".join(
            filter(
                None,
                [
                    (
                        "رموز قالب غير محلولة: " + "، ".join(ctx["render_unresolved"])
                    )
                    if ctx["render_unresolved"]
                    else "",
                    (
                        "قيم فارغة في رموز إلزامية: " + "، ".join(ctx["render_empty"])
                    )
                    if ctx["render_empty"]
                    else "",
                    "نص قبل أول بند (#) — يُضاف في القالب" if ctx["preamble_present"] else "",
                ],
            )
        )
        checked.append({
            "code": "render",
            "status": "error" if render_issue else "ok",
            "message": render_issue or "القالب يُصيَّر بلا رموز معلّقة",
        })

        if ctx["working_copy_verified"]:
            checked.append({
                "code": "working_copy",
                "status": "ok",
                "message": "نسخة العمل محمَّلة ومطابقة لآخر تعديل",
            })
        else:
            checked.append({
                "code": "working_copy",
                "status": "error",
                "message": ctx["working_copy_reason"] or "نسخة العمل غير محمّلة",
            })

        attachments = self.verify_attachments(depot_id)
        documents = []
        if ctx["missing_documents"]:
            documents.append(
                "وثائق ناقصة (مطلوبة عند الفهرسة): " + "، ".join(ctx["missing_documents"])
            )
        if attachments["bad"]:
            documents.append(
                "مرفقات غير سليمة: " + "، ".join(b["label"] for b in attachments["bad"])
            )
        checked.append({
            "code": "documents",
            "status": "warning" if documents else "ok",
            "message": "; ".join(documents) or "كل الوثائق المطلوبة مرفقة ببصمة",
        })

        if ctx["revision_attested"]:
            checked.append({
                "code": "attestation",
                "status": "ok",
                "message": f"الإصدار {ctx['revision_no']} معتمَد ومجمَّد",
            })
        else:
            checked.append({
                "code": "attestation",
                "status": "warning",
                "message": "الإصدار الحالي قيد التحرير ولم يُعتمَد بعد",
            })
        return checked

    def approval_queue(self) -> dict:
        """المسوّدات المحرَّرة وحالتها من حيث الجاهزية ونسخة العمل والاعتماد."""
        rows = []
        for depot in self.depots.all():
            if depot["state"] != lifecycle.DRAFTED or depot.get("is_approved"):
                continue
            draft = self.brouillons.by_depot(depot["id"])
            if not draft:
                continue
            gate = self.evaluate(depot["id"], lifecycle.APPROVED)
            checks = self._readiness_checks(depot["id"])
            ctx = self.lifecycle_context(depot["id"])
            wc = self.working_copy_status(depot["id"])
            draft_errors = [
                c for c in checks if c["code"] in {"variables", "render"} and c["status"] == "error"
            ]
            rows.append({
                "depot_id": depot["id"],
                "ref_no": depot["ref_no"],
                "party1": depot["party1"],
                "party2": depot["party2"],
                "type_label": self.depot_view(depot["id"])["type"].get("label_ar") or "—",
                "received_at": depot["received_at"],
                "revision": ctx["revision_no"],
                "approvable": gate.ok,
                "needs_working_copy": (not draft_errors) and (not wc["up_to_date"]),
                "working_copy": wc,
                "blocking": list(gate.reasons),
                "checks": checks,
                "warnings": len([c for c in checks if c["status"] == "warning"]),
            })
        rows.sort(key=lambda r: (str(r["received_at"] or ""), r["depot_id"]))
        return {
            "rows": rows,
            "count": len(rows),
            "ready": len([r for r in rows if r["approvable"]]),
        }

    # ====================================================================== #
    # المسار الزمني للملف (المرحلتان الرابعة والخامسة)
    # ====================================================================== #
    def _timeline_entities(self, depot_id: int) -> list[tuple[str, str]]:
        """كيانات هذا الملف في سلسلة التدقيق: الإيداع، المسوّدة، العقد."""
        pairs = [("depot", str(depot_id))]
        draft = self.brouillons.by_depot(depot_id)
        if draft:
            pairs.append(("brouillon", str(draft["id"])))
        acte = self.actes.by_depot(depot_id)
        if acte:
            pairs.append(("acte", str(acte["id"])))
        return pairs

    def timeline(self, depot_id: int, limit: int = 200) -> list[dict]:
        """ما جرى على هذا الملف، من سلسلة التدقيق نفسها، بترتيب الحدوث."""
        wanted = set(self._timeline_entities(depot_id))
        entries = [
            e
            for e in self.audit.entries(2000)
            if (e["entity"], str(e["entity_id"])) in wanted
        ]
        entries.sort(key=lambda e: e["id"])
        labels = TIMELINE_LABELS
        state_labels = lifecycle.LABELS_AR
        out = []
        for entry in entries[-limit:]:
            label = labels.get(entry["action"], entry["action"])
            detail = entry["detail"] or ""
            if entry["action"] in {"state.transition", "state.override"} and "→" in detail:
                target = detail.split("→", 1)[1].strip().split(" ")[0]
                label = f"{label}: {state_labels.get(target, target)}"
            out.append({
                "id": entry["id"],
                "at": entry["at"],
                "actor": entry["actor"],
                "action": entry["action"],
                "label": label,
                "detail": detail,
                "entity": entry["entity"],
                "entity_id": entry["entity_id"],
                "req_ref": entry["req_ref"],
            })
        return out

    def timeline_summary(self, depot_id: int) -> dict:
        """ماذا بقي: الخطوة التالية المعلنة، وما ينقص الملف الآن."""
        depot = self.depot(depot_id)
        state = depot["state"]
        remaining = []
        if not depot.get("is_indexed"):
            missing = self.missing_documents(depot_id)
            if missing:
                prefix = (
                    "وثائق إلزامية ناقصة قبل الفهرسة: "
                    if self.type_docs_enforced(depot["type_acte_id"])
                    else "مرفقات اختيارية غير مرفوعة: "
                )
                remaining.append({
                    "code": "documents",
                    "label": prefix + "، ".join(missing),
                })
        draft = self.brouillons.by_depot(depot_id)
        if state in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.DRAFTED) and draft:
            ready = self.draft_readiness(depot_id)
            remaining.append({"code": "draft", "label": ready["headline"]})
        checks = self._readiness_checks(depot_id) if draft else []
        for check in checks:
            if check["status"] == "error":
                remaining.append({"code": check["code"], "label": check["message"]})
        next_step = self.next_step(depot_id)
        chain_ok, _message = self.verify_audit()
        return {
            "depot_id": depot_id,
            "state": state,
            "state_label": lifecycle.LABELS_AR.get(state, state),
            "is_approved": bool(depot.get("is_approved")),
            "is_indexed": bool(depot.get("is_indexed")),
            "next_step": next_step,
            "next_step_label": lifecycle.LABELS_AR.get(next_step, next_step) if next_step else "",
            "remaining": remaining,
            "chain_ok": chain_ok,
            "steps": len(self.timeline(depot_id)),
        }

    # ====================================================================== #
    # إصدار جديد بعد الاعتماد (REQ-VER-02)
    # ====================================================================== #
    def open_new_revision(
        self, depot_id: int, reason: str, signer: str = "local"
    ) -> dict:
        self._require("draft.edit")
        self.depot(depot_id)
        attestations = self.attestations.all_for_depot(depot_id)
        if not attestations:
            raise EngineError("لا يمكن فتح إصدار قبل الاعتماد الأول")
        if not (reason or "").strip():
            raise EngineError("سبب فتح الإصدار الجديد مطلوب (REQ-AUD-01)")
        draft = self.brouillons.open_new_revision_by_depot(depot_id, reason.strip())
        self._set_state(
            depot_id,
            lifecycle.DRAFTED,
            self.actor(signer),
            reason=f"إصدار {draft['revision_no']}: {reason.strip()}",
        )
        self.audit.append(
            signer,
            "draft.new_revision",
            "brouillon",
            draft["id"],
            f"rev={draft['revision_no']} reason={reason.strip()} "
            f"previous_attestation={attestations[-1]['number']}",
            "REQ-VER-02",
        )
        return self.brouillon_view(depot_id)

    def revision_history(self, depot_id: int) -> list[dict]:
        attestations = {
            a["revision_no"]: a for a in self.attestations.all_for_depot(depot_id)
        }
        out = []
        for draft in self.brouillons.versions_by_depot(depot_id):
            att = attestations.get(draft["revision_no"])
            out.append({
                "revision_no": draft["revision_no"],
                "frozen": bool(draft["frozen"]),
                "current": draft["superseded_by"] is None,
                "reason": draft["reason"],
                "updated_at": draft["updated_at"],
                "working_copy_at": draft.get("working_copy_at") or None,
                "attestation": att["number"] if att else None,
                "brouillon_sha": att["brouillon_sha"] if att else None,
                "docx_sha": att["docx_sha"] if att else None,
            })
        return out
