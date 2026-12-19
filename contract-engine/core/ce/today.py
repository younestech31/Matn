"""لوحة اليوم: ما ينتظر عملًا الآن، مرتّبًا بالأولوية — لا مجرّد أعداد.

لوحة القيادة كانت تعرض عدّادات («3 مسوّدات جاهزة») ولا تقول أيّها ولا ماذا
يُفعل بها. هذه القائمة تجيب: المرجع، والأطراف، والفعل المطلوب بالعربية، ولماذا.
"""
from __future__ import annotations

import datetime as _dt
from typing import Callable

from . import lifecycle

#: أنواع الملفات النهائية التي تُسلَّم للطرف
EXPORT_KINDS = frozenset({"acte", "copie", "extrait", "attestation_vente",
                          "publication", "fiscale", "hypotheque", "boal"})

#: ترتيب الأولوية: العمل المتوقف عند موظّف أولى بالانتباه من عمل لم يبدأ.
PRIORITY = {
    "review": 1,        # طابور المراجعة يوقف كل ما بعده
    "missing": 2,       # نقص وثائق يمنع الفهرسة
    "draft": 3,         # مسودّة جاهزة تنتظر الإحالة
    "deliver": 4,       # ملف نهائي جاهز وبلا تسليم مسجَّل
    "archive": 5,       # مسلَّم بلا حزمة أرشيف
}

ACTION_LABELS = {
    "review": "قرار مراجعة: اعتماد أو إعادة",
    "missing": "متابعة الوثائق الناقصة",
    "draft": "إحالة المسودّة إلى المراجعة",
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

    # 1) طابور المراجعة (استعلام واحد يُستعمل في الصفحة نفسها)
    for row in engine.review_queue()["rows"]:
        depot = by_id.get(row["depot_id"])
        if not depot:
            continue
        reason = ("جاهز للاعتماد" if row["approvable"]
                  else "موقوف: " + "، ".join(row["blocking"][:2]))
        add(depot, "review", reason)

    # 2) نقص الوثائق، ثم 3) مسوّدات جاهزة للإحالة
    for depot in by_id.values():
        if depot["state"] in (lifecycle.DEPOSIT, lifecycle.READY):
            missing = engine.missing_documents(depot["id"])
            if missing:
                add(depot, "missing",
                    f"{len(missing)} وثيقة ناقصة: " + "، ".join(missing[:2]))
    for row in engine.drafts_ready():
        depot = by_id.get(row["depot_id"])
        if depot:
            add(depot, "draft", row.get("headline") or "المسودّة مكتملة")

    # 4) معتمد بلا تصدير، 5) مصدَّر بلا تسليم، 6) مسلَّم بلا أرشيف
    for depot in by_id.values():
        acte = engine.actes.by_depot(depot["id"])
        if not acte:
            continue
        files = engine.files.for_acte(acte["id"])
        # «مصدَّر» يعني ملفًا نهائيًا خارج الوصولات والنسخ المؤقتة
        exported = [f for f in files
                    if f["doc_type"] in EXPORT_KINDS and not f["doc_type"].endswith("_pdf")]
        deliveries = engine.deliveries.for_acte(acte["id"])
        if exported and not deliveries:
            add(depot, "deliver", f"{len(exported)} ملفًا جاهزًا للتسليم")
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
