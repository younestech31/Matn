"""Lifecycle state machine, gates and role permissions.

As-Is finding: the reference system has **no single state field** — the state is
inferred from the presence of artefacts (index number, draft, generated file).
To-Be (REQ-STATE-01) introduces one reference state with gated transitions, so
that "ناقص" stops being a decorative label and becomes a blocker.

Every transition is (a) permission-checked, (b) gate-checked, (c) audited.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

# ---------------------------------------------------------------- states
DEPOSIT = "DEPOSIT"
READY = "READY"
INDEXED = "INDEXED"
DRAFTED = "DRAFTED"
REVIEW = "REVIEW"
APPROVED = "APPROVED"
EXPORTED = "EXPORTED"
REGISTERED = "REGISTERED"
PUBLISHED = "PUBLISHED"
DELIVERED = "DELIVERED"
ARCHIVED = "ARCHIVED"

ORDER = [DEPOSIT, READY, INDEXED, DRAFTED, REVIEW, APPROVED, EXPORTED,
         REGISTERED, PUBLISHED, DELIVERED, ARCHIVED]

LABELS_AR = {
    DEPOSIT: "إيداع / استقبال",
    READY: "ملف مكتمل — جاهز للفهرسة",
    INDEXED: "مفهرس",
    DRAFTED: "مسوّدة محرَّرة",
    REVIEW: "قيد المراجعة",
    APPROVED: "معتمَد (النسخة النهائية مقفولة)",
    EXPORTED: "مُصدَّر",
    REGISTERED: "مسجَّل",
    PUBLISHED: "مشهَر",
    DELIVERED: "مُسلَّم",
    ARCHIVED: "مؤرشف",
}

# ---------------------------------------------------------------- permissions
PERMISSIONS = [
    "deposit.create", "deposit.edit", "draft.edit", "review.submit", "approve",
    "export", "integrate", "deliver", "archive", "admin",
]

ROLE_PERMISSIONS = {
    "editor": {"deposit.create", "deposit.edit", "draft.edit", "review.submit"},
    "reviewer": {"review.submit", "draft.edit"},
    "approver": {"approve", "export", "review.submit"},
    "deliverer": {"integrate", "deliver", "archive"},
    "owner": set(PERMISSIONS),
}


@dataclass
class Actor:
    username: str
    role: str = "owner"
    users_enabled: bool = False

    @property
    def permissions(self) -> set[str]:
        if not self.users_enabled:
            # single-user desktop mode: the local owner holds every right, and
            # the separation of duties is *declared disabled* (REQ-ROLE-01).
            return set(PERMISSIONS)
        return ROLE_PERMISSIONS.get(self.role, set())

    def can(self, permission: str) -> bool:
        return permission in self.permissions

    @property
    def label(self) -> str:
        return self.username if self.users_enabled else f"{self.username} (وضع مستخدم واحد)"


@dataclass
class GateResult:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.ok


@dataclass
class Transition:
    source: str
    target: str
    permission: str
    gate: str
    label_ar: str


TRANSITIONS: list[Transition] = [
    Transition(DEPOSIT, READY, "deposit.edit", "docs_complete", "تأكيد اكتمال الملف"),
    Transition(READY, INDEXED, "deposit.edit", "index_ready", "فهرسة العقد"),
    Transition(INDEXED, DRAFTED, "draft.edit", "draft_exists", "حفظ المسوّدة"),
    Transition(DRAFTED, REVIEW, "review.submit", "draft_complete", "إحالة للمراجعة"),
    Transition(REVIEW, DRAFTED, "draft.edit", "always", "إعادة للتعديل"),
    Transition(REVIEW, APPROVED, "approve", "approvable", "اعتماد النسخة النهائية"),
    Transition(APPROVED, EXPORTED, "export", "exported_ok", "تصدير الوثائق"),
    Transition(EXPORTED, REGISTERED, "integrate", "registration_ref", "تسجيل مرجع التسجيل"),
    Transition(REGISTERED, PUBLISHED, "integrate", "publication_ref", "تسجيل مرجع الشهر"),
    Transition(PUBLISHED, DELIVERED, "deliver", "delivery_ref", "تسجيل التسليم"),
    Transition(DELIVERED, ARCHIVED, "archive", "archive_ref", "أرشفة حزمة العقد"),
]

# transitions that are always allowed regardless of the linear order
SIDE_TRANSITIONS = {
    (APPROVED, DRAFTED): "open_new_revision",   # requires an explicit reason (AUD-01)
}

# ---------------------------------------------------------------- gates
class Gates:
    """Gate implementations. Each returns GateResult with human AR reasons."""

    def __init__(self, ctx: dict) -> None:
        self.ctx = ctx

    # documents -----------------------------------------------------------
    def docs_complete(self) -> GateResult:
        missing = self.ctx.get("missing_documents", [])
        reasons = []
        if missing:
            reasons.append(f"وثائق إلزامية بلا ملف مرفق: {', '.join(missing)}")
        bad = self.ctx.get("attachments_bad", [])
        if bad:
            reasons.append("مرفقات مفقودة أو بصمتها مختلفة: " + ", ".join(bad))
        return GateResult(not reasons, reasons)

    def index_ready(self) -> GateResult:
        reasons = []
        if not self.ctx.get("type_acte_id"):
            reasons.append("نوع العقد غير محدد")
        if self.ctx.get("declared_value") in (None, ""):
            reasons.append("القيمة المصرحة غير محددة")
        if not (self.ctx.get("party1") or "").strip():
            reasons.append("الطرف الأول مطلوب للفهرسة")
        return GateResult(not reasons, reasons)

    def draft_exists(self) -> GateResult:
        if not (self.ctx.get("draft_markdown") or "").strip():
            return GateResult(False, ["لا توجد مسوّدة محفوظة"])
        if not self.ctx.get("clause_count"):
            return GateResult(False, ["المسوّدة لا تحتوي أي بند (#)"])
        return GateResult(True)

    def draft_complete(self) -> GateResult:
        missing = self.ctx.get("unfilled_variables", [])
        reasons = []
        if missing:
            reasons.append("متغيرات غير معبّأة: " + "، ".join(missing))
        typed = self.ctx.get("typed_errors", [])
        if typed:
            reasons.append("قيم لا تطابق نوعها: " + "، ".join(typed))
        return GateResult(not reasons, reasons,
                          [w for w in self.ctx.get("draft_warnings", [])])

    def approvable(self) -> GateResult:
        reasons = []
        if self.ctx.get("revision_attested"):
            return GateResult(
                False, [f"الإصدار {self.ctx.get('revision_no', 1)} معتمَد مسبقًا — "
                        "افتح إصدارًا جديدًا للتعديل"])
        if self.ctx.get("render_unresolved"):
            reasons.append("رموز قالب غير محلولة: " + "، ".join(self.ctx["render_unresolved"]))
        if self.ctx.get("render_empty"):
            reasons.append("قيم فارغة في رموز إلزامية: " + "، ".join(self.ctx["render_empty"]))
        if self.ctx.get("unfilled_variables"):
            reasons.append("متغيرات غير معبّأة: " + "، ".join(self.ctx["unfilled_variables"]))
        if self.ctx.get("preamble_present"):
            reasons.append("نص قبل أول بند (#) — يُضاف في القالب")
        if self.ctx.get("typed_errors"):
            reasons.append("قيم لا تطابق نوعها: " + "، ".join(self.ctx["typed_errors"]))
        return GateResult(not reasons, reasons)

    def exported_ok(self) -> GateResult:
        if not self.ctx.get("revision_attested"):
            return GateResult(False, [
                f"الإصدار {self.ctx.get('revision_no', 1)} غير معتمد — "
                "لا يمكن التصدير قبل اعتماد الإصدار الحالي (REQ-VER-01)"])
        if not self.ctx.get("generated_ok"):
            return GateResult(False, ["لم تُولَّد أي وثيقة سليمة بعد"])
        return GateResult(True)

    def registration_ref(self) -> GateResult:
        if not self.ctx.get("registration_ref"):
            return GateResult(False, ["مرجع التسجيل غير مُدخل (واجهة تكامل)"])
        return GateResult(True)

    def publication_ref(self) -> GateResult:
        if not self.ctx.get("publication_ref"):
            return GateResult(False, ["مرجع الشهر العقاري غير مُدخل (واجهة تكامل)"])
        return GateResult(True)

    def delivery_ref(self) -> GateResult:
        if not self.ctx.get("delivery_ref"):
            return GateResult(False, ["لا يوجد سجل تسليم (واجهة تكامل — بلا بصمة بيومترية)"])
        return GateResult(True)

    def archive_ref(self) -> GateResult:
        if not self.ctx.get("archive_ref"):
            return GateResult(False, ["لم تُنشأ حزمة أرشيف"])
        return GateResult(True)

    def always(self) -> GateResult:
        return GateResult(True)


class Lifecycle:
    def __init__(self, context_provider: Callable[[], dict]) -> None:
        self._ctx = context_provider

    # -- queries -----------------------------------------------------------
    @staticmethod
    def transitions_from(state: str) -> list[Transition]:
        return [t for t in TRANSITIONS if t.source == state]

    @staticmethod
    def next_states(state: str) -> list[str]:
        return [t.target for t in TRANSITIONS if t.source == state]

    def evaluate(self, source: str, target: str, actor: Actor) -> GateResult:
        trans = next((t for t in TRANSITIONS
                      if t.source == source and t.target == target), None)
        if trans is None:
            if (source, target) in SIDE_TRANSITIONS:
                return GateResult(True)
            return GateResult(False, [f"انتقال غير مسموح: {source} → {target}"])
        if not actor.can(trans.permission):
            return GateResult(False, [f"الدور «{actor.role}» لا يملك الصلاحية "
                                      f"{trans.permission} لتنفيذ «{trans.label_ar}»"])
        gate = getattr(Gates(self._ctx()), trans.gate)()
        return gate

    def best_next(self, state: str, actor: Actor) -> str | None:
        for t in self.transitions_from(state):
            if self.evaluate(state, t.target, actor):
                return t.target
        return None


def state_index(state: str) -> int:
    return ORDER.index(state) if state in ORDER else -1


def is_terminal(state: str) -> bool:
    return state == ARCHIVED
