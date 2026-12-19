"""لوحة اليوم: ما ينتظر عملًا الآن، مرتّبًا بالأولوية — لا مجرّد أعداد."""
from __future__ import annotations

import datetime as _dt

from . import lifecycle

#: أنواع الملفات النهائية التي تُسلَّم للطرف
EXPORT_KINDS = frozenset({"acte", "copie", "extrait", "attestation_vente",
                          "publication", "fiscale", "hypotheque", "boal"})

#: ترتيب الأولوية وفق الدورة الفعلية للعقد
PRIORITY = {
    "approve": 1,   # مسوّدة جاهزة مع نسخة عمل مطابقة تنتظر الاعتماد
    "index": 2,     # عقد معتمد بانتظار الفهرسة في السجل
    "missing": 3,   # نقص وثائق يمنع الفهرسة
    "draft": 4,     # مسوّدة تحتاج استكمالًا أو تحميل نسخة عمل
    "deliver": 5,   # ملف نهائي جاهز وبلا تسليم مسجَّل
    "archive": 6,   # مسلَّم بلا حزمة أرشيف
}

ACTION_LABELS = {
    "approve": "اعتماد النسخة الموقّعة",
    "index": "فهرسة العقد المعتمد في السجل",
    "missing": "متابعة الوثائق الناقصة",
    "draft": "استكمال الصياغة وتحميل نسخة العمل",
    "deliver": "تسجيل تسليم الوثيقة",
    "archive": "إنشاء حزمة الأرشيف",
}


def build(engine, limit: int = 8, today: _dt.date | None = None) -> list[dict]:
    """يجمع عمل اليوم من نفس مصادر الحقيقة التي تستهلكها الصفحات."""
    today = today or _dt.date.today()
    stale_days = engine.followup_settings()["stale_days"]
    items: list[dict] = []

    def add(depot: dict, kind: str, reason: str) -> None:
        received = str(depot.get("received_at") or "")[:10]
        try:
            age = (today - _dt.date.fromisoformat(received)).days
        except ValueError:
            age = 0
        items.append({
            "depot_id": depot["id"], "ref_no": depot["ref_no"],
            "party1": depot.get("party1") or "", "party2": depot.get("party2") or "",
            "state": depot["state"],
            "state_label": lifecycle.LABELS_AR.get(depot["state"], depot["state"]),
            "kind": kind, "action": ACTION_LABELS[kind], "reason": reason,
            "age_days": age, "stale": age > stale_days,
            "priority": PRIORITY[kind],
        })

    by_id = {depot["id"]: depot for depot in engine.depots.all()}

    # 1) مسوّدات قيد التحرير / جاهزة للاعتماد
    for row in engine.approval_queue()["rows"]:
        depot = by_id.get(row["depot_id"])
        if not depot:
            continue
        if row["approvable"]:
            add(depot, "approve", "نسخة العمل متطابقة وجاهزة للاعتماد والتجميد")
        elif row.get("needs_working_copy"):
            add(depot, "draft", "المسوّدة مكتملة — حمّل نسخة العمل للمراجعة قبل الاعتماد")
        else:
            add(depot, "draft", "موقوف: " + "، ".join(row["blocking"][:2]))

    # 2) عقود معتمدة بانتظار الفهرسة + نقص الوثائق
    for depot in by_id.values():
        missing = engine.missing_documents(depot["id"])
        if depot.get("is_approved") and not depot.get("is_indexed"):
            if missing:
                add(depot, "missing",
                    f"معتمد ولكن {len(missing)} وثيقة ناقصة قبل الفهرسة: " + "، ".join(missing[:2]))
            else:
                add(depot, "index", "معتمد ومكتمل الوثائق — جاهز للترقيم في الفهرس")
            continue
        if depot["state"] in (lifecycle.DEPOSIT, lifecycle.READY) and missing:
            add(depot, "missing",
                f"{len(missing)} وثيقة ناقصة: " + "، ".join(missing[:2]))

    # 3) مصدَّر بلا تسليم، مسلَّم بلا أرشيف
    for depot in by_id.values():
        acte = engine.actes.by_depot(depot["id"])
        if not acte:
            continue
        files = engine.files.for_depot(depot["id"], mode="official")
        exported = [f for f in files
                    if f["doc_type"] in EXPORT_KINDS and not f["doc_type"].endswith("_pdf")]
        deliveries = engine.deliveries.for_acte(acte["id"])
        if exported and not deliveries:
            add(depot, "deliver", f"{len(exported)} ملفًا رسميًا جاهزًا للتسليم")
        if deliveries and not engine.archives.for_acte(acte["id"]):
            add(depot, "archive", "تسليم مسجَّل بلا حزمة أرشيف")

    items.sort(key=lambda item: (item["priority"], -item["age_days"], item["depot_id"]))
    return items[:limit]


def summary(engine, limit: int = 8) -> dict:
    """القائمة + عدد كل نوع، لعرض شريط واحد في لوحة القيادة."""
    items = build(engine, limit=1000)
    counts: dict[str, int] = {}
    for item in items:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return {"items": items[:limit], "total": len(items),
            "counts": counts, "labels": ACTION_LABELS}
