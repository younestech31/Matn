"""المرحلة الرابعة/الخامسة — مسار الملف: ما جرى، ومتى، ومن فعله، وما بقي.

الملف في النظام المرجعي يُتابَع من دفاتر مختلفة: الاستقبال يعرف الإيداع، المحرّر
يعرف المسوّدة، والمراجع يعرف الاعتماد. هنا مسار واحد مرتّب زمنيًا من سلسلة
التدقيق نفسها (لا من ذاكرة الواجهة)، ومعه ما تبقّى صراحةً.
"""
from __future__ import annotations

import pytest

from ce import lifecycle
from ce.service import Engine

DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.
"""


def _ready(demo) -> tuple[Engine, int]:
    engine, depot, _acte = demo
    engine.start_draft(depot, markdown=DRAFT)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")
    return engine, depot


def test_timeline_records_the_deposit_and_the_draft(demo):
    engine, depot = _ready(demo)
    steps = engine.timeline(depot)
    actions = [step["action"] for step in steps]
    assert "depot.create" in actions
    assert "draft.start" in actions
    assert "variable.set" in actions


def test_timeline_is_in_chronological_order_with_its_own_clock(demo):
    engine, depot = _ready(demo)
    engine.download_working_copy(depot)
    steps = engine.timeline(depot)
    ids = [step["id"] for step in steps]
    assert ids == sorted(ids), "المسار يجب أن يكون بترتيب الحدوث"
    assert all(step["at"] for step in steps)


def test_timeline_translates_actions_to_arabic_labels(demo):
    engine, depot = _ready(demo)
    engine.download_working_copy(depot)
    steps = engine.timeline(depot)
    assert all(step["label"].strip() for step in steps)
    transition = [s for s in steps if s["action"] == "state.transition"][-1]
    assert "مسوّدة" in transition["label"] or "محرَّر" in transition["label"]


def test_timeline_marks_what_is_still_missing(demo):
    """المسار يقول ما بقي: خطوة تالية معروفة، ونواقص لم تُنجَز."""
    engine, depot = _ready(demo)
    engine.download_working_copy(depot)
    state = engine.timeline_summary(depot)
    assert state["state"] == lifecycle.DRAFTED
    assert state["next_step"] == lifecycle.APPROVED
    assert state["remaining"], "لا بدّ من خطوات متبقية"
    assert all(item["label"].strip() for item in state["remaining"])


def test_timeline_hides_other_files_entries(demo):
    engine, depot = _ready(demo)
    other = engine.create_depot(party1="كريم حداد", party2="ليلى مرابط",
                                type_label="بيع عقار", received_at="2026-03-02")
    steps = engine.timeline(depot)
    assert all(step["detail"] is not None for step in steps)
    foreign = [step for step in steps
               if step["entity"] == "depot" and int(step["entity_id"]) != depot]
    assert not foreign, "مسار الملف يحمل أحداث غيره"
    other_steps = engine.timeline(other)
    assert all(step["entity_id"] == str(other) or step["entity"] != "depot"
               for step in other_steps)


def test_timeline_covers_the_whole_lifecycle_after_approval(demo):
    engine, depot = _ready(demo)
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    steps = engine.timeline(depot)
    actions = [step["action"] for step in steps]
    assert "acte.attest" in actions, "الاعتماد يجب أن يظهر في المسار"
    summary = engine.timeline_summary(depot)
    assert summary["state"] == lifecycle.APPROVED
    assert summary["next_step"] == lifecycle.INDEXED

    engine.index_acte(depot, act_date="2026-03-04")
    summary2 = engine.timeline_summary(depot)
    assert summary2["state"] == lifecycle.INDEXED
    assert summary2["next_step"] == lifecycle.EXPORTED


def test_timeline_of_an_empty_file_is_honest(demo):
    engine, depot, _acte = demo
    steps = engine.timeline(depot)
    assert steps, "الإيداع وحده حدث"
    assert steps[0]["action"] == "depot.create"


def test_timeline_verifies_against_the_audit_chain(demo):
    """المسار مشتقّ من السلسلة، فإن انكسرت السلسلة لا يُدّعى سلامتها."""
    engine, depot = _ready(demo)
    ok, _message = engine.verify_audit()
    assert ok and engine.timeline_summary(depot)["chain_ok"] is True
