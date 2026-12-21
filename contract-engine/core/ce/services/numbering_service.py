"""Notarial repertoire indexing and tamper-evident numbering chain."""
from __future__ import annotations

from datetime import date

from .. import lifecycle, numbering
from ..db import sha256_hex, utcnow
from .common import EngineError


class NumberingServiceMixin:
    # ------------------------------------------------------------- indexing
    def numbering_config(self) -> numbering.Numbering:
        office = self.office.get_office()
        return numbering.Numbering(
            pattern=office["num_pattern"],
            pad=int(office["num_pad"]),
            letters_ar=office["letters_ar"],
            letters_fr=office["letters_fr"],
            allow_duplicate=bool(office["allow_duplicate"]),
        )

    def index_acte(
        self,
        depot_id: int,
        act_date: str | None = None,
        pages: int = 1,
        copies: int = 1,
        requested_num: int | None = None,
        value2: float = 0.0,
        monthly: float = 0.0,
        months: int = 0,
        actor: str = "local",
    ) -> dict:
        """فهرسة العقد في السجل الرسمي: ممنوعة قبل اعتماد المسوّدة (is_indexed => is_approved)."""
        depot = self.depot(depot_id)
        if not depot.get("is_approved"):
            raise EngineError("لا يمكن الفهرسة قبل اعتماد المسوّدة وتوقيعها")
        if depot.get("is_indexed") or self.actes.by_depot(depot_id):
            raise EngineError("هذا الملف مفهرس مسبقًا")
        gate = self.evaluate(depot_id, lifecycle.INDEXED)
        if not gate:
            raise EngineError("لا يمكن الفهرسة: " + " | ".join(gate.reasons))
        effective_date = (
            act_date
            or self.resolve_signing_date(depot_id)["date"]
            or date.today().isoformat()
        )
        cfg = self.numbering_config()
        year = int(effective_date[:4])
        num, bis = numbering.assign(
            lambda y, n, b: self.actes.exists_repertoire(y, n, b),
            year,
            cfg,
            requested_num,
        )
        acte_id = self.actes.create(
            depot_id=depot_id,
            num=num,
            year=year,
            act_date=effective_date,
            pages=pages,
            copies=copies,
            type_acte_id=depot["type_acte_id"],
            value2=value2,
            monthly=monthly,
            months=months,
            repertoire=cfg.format(num, year, bis),
            bis=bis,
            state=lifecycle.INDEXED,
            created_at=utcnow(),
        )
        self._seal_chain(acte_id)
        self.depots.set_indexed(depot_id)
        # ربط الصفوف الموجودة بالعقد الجديد دون لمس محتوى المسوّدة المعتمدة
        self.brouillons.bind_acte(depot_id, acte_id)
        self.files.bind_acte(depot_id, acte_id)
        self._set_state(depot_id, lifecycle.INDEXED, self.actor(actor), reason="فهرسة")
        self.audit.append(
            actor,
            "acte.index",
            "acte",
            acte_id,
            f"repertoire={cfg.format(num, year, bis)}",
            "REQ-NUM-01",
        )
        return self.actes.get(acte_id)

    # ====================================================================== #
    # سلسلة بصمات الترقيم (REQ-NUM-01)
    # ====================================================================== #
    def _seal_chain(self, acte_id: int) -> dict:
        acte = self.actes.get(acte_id)
        tip = self.actes.chain_tip()
        seq = int(tip["chain_seq"]) + 1 if tip else 1
        prev = tip["chain_hash"] if tip else "GENESIS"
        payload = "|".join([
            prev,
            str(acte["year"]),
            str(acte["num"]),
            str(acte["bis"]),
            str(acte["act_date"]),
            acte["repertoire"],
        ])
        digest = sha256_hex(payload.encode("utf-8"))
        self.actes.update(acte_id, chain_prev=prev, chain_hash=digest, chain_seq=seq)
        # نقطة تحقق مستقلة: عدد العقود وآخر تسلسل وبصمته.
        self.numbering_heads.upsert_year(int(acte["year"]), seq, digest)
        self.audit.append(
            "local",
            "numbering.chain",
            "acte",
            acte_id,
            f"seq={seq} hash={digest[:16]}… head={self.numbering_heads.count_for_year(int(acte['year']))}",
            "REQ-NUM-01",
        )
        return {"seq": seq, "chain_hash": digest, "chain_prev": prev}

    def verify_numbering_chain(self) -> dict:
        """يكشف الحذف/الإدراج/إعادة الترتيب في تسلسل أرقام العقود، ويُظهر الفجوات."""
        rows = self.actes.chained()
        breaks: list[dict] = []
        prev_hash = "GENESIS"
        expected_seq = 1
        for row in rows:
            recomputed = sha256_hex(
                "|".join([
                    str(row["chain_prev"]),
                    str(row["year"]),
                    str(row["num"]),
                    str(row["bis"]),
                    str(row["act_date"]),
                    row["repertoire"],
                ]).encode("utf-8")
            )
            if row["chain_prev"] != prev_hash:
                breaks.append({
                    "acte_id": row["id"],
                    "reason": "prev-link-mismatch",
                    "repertoire": row["repertoire"],
                })
            if recomputed != row["chain_hash"]:
                breaks.append({
                    "acte_id": row["id"],
                    "reason": "hash-mismatch",
                    "repertoire": row["repertoire"],
                })
            if int(row["chain_seq"]) != expected_seq:
                breaks.append({
                    "acte_id": row["id"],
                    "reason": "sequence-gap",
                    "expected": expected_seq,
                    "found": row["chain_seq"],
                })
            prev_hash = row["chain_hash"]
            expected_seq = int(row["chain_seq"]) + 1
        gaps: list[dict] = []
        years = sorted({int(r["year"]) for r in self.actes.all()})
        for year in years:
            nums = sorted({int(r["num"]) for r in self.actes.all() if int(r["year"]) == year})
            if not nums:
                continue
            missing = [n for n in range(1, max(nums) + 1) if n not in nums]
            if missing:
                gaps.append({"year": year, "missing": missing})
        heads = []
        for head in self.numbering_heads.all():
            year = int(head["year"])
            acts = [r for r in self.actes.all() if int(r["year"]) == year]
            actual_acts = len(acts)
            actual_max = max((int(r["chain_seq"]) for r in acts), default=0)
            tail = next((r for r in acts if int(r["chain_seq"]) == int(head["last_seq"])), None)
            heads.append({
                "year": year,
                "expected_acts": int(head["acts"]),
                "actual_acts": actual_acts,
                "expected_last_seq": int(head["last_seq"]),
                "actual_last_seq": actual_max,
                "head_hash_ok": bool(tail and tail["chain_hash"] == head["last_hash"]),
            })
            if actual_acts != int(head["acts"]):
                breaks.append({
                    "year": year,
                    "reason": "head-act-count-mismatch",
                    "expected": int(head["acts"]),
                    "found": actual_acts,
                })
            if actual_max != int(head["last_seq"]):
                breaks.append({
                    "year": year,
                    "reason": "head-seq-truncated",
                    "expected": int(head["last_seq"]),
                    "found": actual_max,
                })
            elif tail is None or tail["chain_hash"] != head["last_hash"]:
                breaks.append({"year": year, "reason": "head-hash-mismatch"})
        return {
            "ok": not breaks and not gaps,
            "chained": len(rows),
            "breaks": breaks,
            "gaps": gaps,
            "heads": heads,
        }
