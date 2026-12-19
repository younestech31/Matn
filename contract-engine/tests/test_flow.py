"""End-to-end lifecycle, gates, immutability and the Phase-1 KPI."""
import pathlib
import re

import pytest

from ce import lifecycle
from ce.service import EngineError
from ce.validation import validate_render

MD = """# حضر
حضر السيد [الطرف الأول] و السيد [الطرف الثاني] بخصوص [موضوع العقد].
# التصريح
يصرح الطرفان بقيمة [قيمة العقد] دج.
"""

VALUES = {"الطرف الأول": "أحمد الاختبار", "الطرف الثاني": "سعاد النموذج",
          "موضوع العقد": "بيع عقار", "قيمة العقد": "2000000"}


def prepare(engine, **kw):
    depot = engine.seed_demo()
    acte = engine.index_acte(depot, act_date="2026-03-04", pages=7, **kw)
    engine.start_draft(depot, markdown=MD)
    for name, value in VALUES.items():
        engine.set_variable(depot, name, value)
    return depot, acte


def test_gate_blocks_index_while_documents_missing(engine):
    depot = engine.create_depot("أحمد الاختبار", "سعاد النموذج", "بيع عقار", 1000.0)
    assert engine.missing_documents(depot)
    with pytest.raises(EngineError):
        engine.index_acte(depot, act_date="2026-03-04")


def test_full_lifecycle_to_archive(engine):
    depot, acte = prepare(engine)
    assert engine.depot(depot)["state"] == "DRAFTED"

    engine.advance(depot, lifecycle.REVIEW)
    engine.approve(depot, signer="local")
    assert engine.depot(depot)["state"] == "APPROVED"

    exported = engine.export_document(depot, "acte")
    assert engine.depot(depot)["state"] == "EXPORTED"
    assert exported["sha256"]

    engine.record_registration(depot, "REG-001", "2026-03-10", "محافظة وهران", 12000)
    engine.record_publication(depot, "PUB-001", "2026-03-20", "محافظة وهران", 3000)
    engine.deliver(depot, "acte", "أحمد الاختبار")
    package = engine.archive_package(depot)
    assert package["files"] >= 1
    assert engine.depot(depot)["state"] == "ARCHIVED"


def test_kpi_no_bracket_variable_or_empty_number_in_any_output(engine):
    depot, acte = prepare(engine)
    engine.advance(depot, lifecycle.REVIEW)
    engine.approve(depot, signer="local")
    for key in ("acte", "extrait", "publication", "fiscale", "attistation", "recu_depot"):
        row = engine.export_document(depot, key)
        payload = engine.open_file_bytes(row["id"])
        text = _text(payload)
        # لا رمز متغيّر غير محلول في **كل** نص المستند (لا شرط ينجح دائمًا)
        unresolved = re.findall(r"\[[^\]\n]{1,40}\]", text)
        assert not unresolved, f"رموز غير محلولة في {key}: {unresolved[:3]}"
        assert "${" not in text
        assert "](" not in text
        # no empty fascicle number
        assert "رقم الفهرس: \n" not in text
        assert acte["repertoire"] in text or key not in {"acte", "extrait"}


def _text(docx_bytes):
    from ce.export import docx_text
    return "\n".join(docx_text(docx_bytes))


def test_approval_freezes_the_draft(engine):
    depot, _ = prepare(engine)
    engine.advance(depot, lifecycle.REVIEW)
    result = engine.approve(depot, signer="local")
    assert result["attestation"]["docx_sha"]
    from ce.service import EngineError as E
    with pytest.raises(E):
        engine.save_draft(depot, MD + "\n# بند جديد\nنص\n")


def test_attestation_hash_matches_stored_file(engine):
    from ce import approval
    depot, _ = prepare(engine)
    engine.advance(depot, lifecycle.REVIEW)
    result = engine.approve(depot, signer="local")
    att = engine.attestations.by_acte(engine.actes.by_depot(depot)["id"])
    payload = engine.open_file_bytes(
        engine.files.for_acte(engine.actes.by_depot(depot)["id"])[0]["id"])
    assert approval.verify(att, payload)


def test_export_before_approval_is_refused(engine):
    depot, _ = prepare(engine)
    with pytest.raises(EngineError):
        engine.export_document(depot, "acte")


def test_unfilled_variable_blocks_review_and_approval(engine):
    depot, _ = prepare(engine)
    engine.set_variable(depot, "موضوع العقد", "")
    gate = engine.evaluate(depot, lifecycle.REVIEW)
    assert not gate, gate
    assert any("غير معبّأة" in r for r in gate.reasons)


def test_audit_chain_detects_tampering(engine):
    depot, _ = prepare(engine)
    ok, _ = engine.verify_audit()
    assert ok
    # the append-only triggers normally forbid this: drop one to simulate an
    # attacker with full database access, then prove the hash chain notices
    engine.db.execute("DROP TRIGGER audit_log_no_update")
    engine.db.execute("UPDATE audit_log SET action='tampered' WHERE id=2")
    ok, msg = engine.verify_audit()
    assert not ok


def test_pdf_export_produces_a_pdf(engine):
    depot, _ = prepare(engine)
    engine.advance(depot, lifecycle.REVIEW)
    engine.approve(depot, signer="local")
    row = engine.export_document(depot, "acte")
    pdf = engine.export_pdf(depot, row["id"])
    payload = engine.open_file_bytes(pdf["id"])
    assert payload.startswith(b"%PDF")
