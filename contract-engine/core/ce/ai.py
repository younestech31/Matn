"""AI assistant placeholder (REQ-AI-01).

The reference system ships an in-context assistant ("المساعد الذكي") with no
documented data policy (open question #9). In this build the assistant is:

* **disabled by default** (`ai.enabled = 0`);
* refuses to run while no explicit consent is recorded (`ai.consent`);
* never sends anything outside the machine — the local implementation only
  returns deterministic helpers (clause outline, variable suggestions);
* logs every request (actor, purpose, payload size, timestamp) into the audit
  trail when enabled.
"""
from __future__ import annotations

from dataclasses import dataclass

from .authoring import parse


class AssistantDisabled(RuntimeError):
    pass


@dataclass
class AssistantRequest:
    purpose: str
    text: str
    actor: str = "local"


class Assistant:
    def __init__(self, settings, audit) -> None:
        self.settings = settings
        self.audit = audit

    @property
    def enabled(self) -> bool:
        return self.settings.ai_enabled()

    @property
    def consent(self) -> str:
        return self.settings.ai_consent()

    def require(self) -> None:
        if not self.enabled:
            raise AssistantDisabled(
                "المساعد الذكي معطّل افتراضيًا (REQ-AI-01) — فعّله من الإعدادات")
        if not self.consent:
            raise AssistantDisabled(
                "لا يوجد إقرار موافقة مسجّل — لا تُرسل أي بيانات قبل الموافقة")

    def outline(self, request: AssistantRequest) -> dict:
        """Local-only helper: structure analysis of a draft (no network)."""
        self.require()
        doc = parse(request.text)
        result = {
            "clauses": [{"position": c.position, "title": c.title,
                         "chars": len(c.body)} for c in doc.clauses],
            "variables": [v.name for v in doc.variables],
            "engine": "local-deterministic",
        }
        self.audit.append(
            actor=request.actor, action="ai.outline", entity="assistant",
            entity_id=request.purpose, req_ref="REQ-AI-01",
            detail=f"chars={len(request.text)} clauses={len(doc.clauses)} network=0")
        return result
