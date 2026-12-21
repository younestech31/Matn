"""One test per requirement family: VAR-03, PERF-01, OPS-01, AI-01, TPL-03, DOC-01."""
import pathlib
import time

import pytest

from ce.ai import AssistantDisabled

ROOT = pathlib.Path(__file__).resolve().parents[1]


# VAR-03 — central clause index over literal texts ---------------------------
def test_clause_index_keeps_texts_literal_and_searchable(engine):
    markdown = "# حضر\nحضر السيد [الطرف الأول].\n# الثمن\nالثمن [الثمن] دج.\n"
    engine.create_modele("بيع عقار", "نموذج أ", markdown)
    engine.create_modele("بيع عقار", "نموذج ب", markdown)
    index = engine.clause_index()
    assert len(index) == 4
    bodies = [row["body"] for row in index if row["title"] == "الثمن"]
    assert bodies[0] == "الثمن [الثمن] دج."      # verbatim, not normalised
    assert engine.clause_usage(bodies[0]) == 2
    hits = engine.search_clauses("الطرف الأول")
    assert hits and "الطرف الأول" in hits[0]["body"]


# PERF-01 — measured budgets -------------------------------------------------
def test_render_budget_for_a_large_act(engine):
    depot = engine.seed_demo_full()
    body = "\n".join(f"# بند {i}\nنص البند رقم {i} مع [الثمن] دج." for i in range(200))
    engine.save_draft(depot, body)
    engine.set_variable(depot, "الثمن", "1000")
    start = time.perf_counter()
    payload, report = engine.render_preview(depot, "acte")
    elapsed = time.perf_counter() - start
    assert report.clauses_rendered == 200
    # الحد الأدنى معايَر على قالب مَتْن الأصلي المضغوط (بلا تضخيم مقصود):
    # الوثيقة الناتجة يجب أن تكون مستندة حقيقية بعد بنود الـ200.
    assert len(payload) > 4_000
    assert elapsed < 5.0, f"render took {elapsed:.2f}s (budget 5s)"


def test_depot_listing_budget(engine):
    start = time.perf_counter()
    engine.depots.all()
    engine.parity()
    assert time.perf_counter() - start < 2.0


# OPS-01 — backup ------------------------------------------------------------
def test_backup_contains_db_vault_and_manifest(engine, tmp_path):
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04")
    engine.export_document(depot, "acte")
    out = engine.backup(tmp_path / "backup.zip")
    import json, zipfile
    with zipfile.ZipFile(out["path"]) as zf:
        names = zf.namelist()
        manifest = json.loads(zf.read("manifest.json"))
    files = manifest["files"] if isinstance(manifest, dict) else manifest
    assert "engine.db" in names
    # الملفات الموجودة في الخزنة يجب أن تكون داخل النسخة فعلًا
    vault_files = [p for p in (engine.vault.root).rglob("*") if p.is_file()]
    assert vault_files, "الاختبار يحتاج ملفًا واحدًا على الأقل في الخزنة"
    for path in vault_files:
        rel = path.relative_to(engine.data_dir).as_posix()
        assert rel in names, f"{rel} غير موجود في النسخة الاحتياطية"
    assert files and all(row.get("sha256") for row in files)
    assert manifest["counts"]["depot"] >= 1      # المحتوى نفسه محسوب في الـmanifest
    assert manifest["schema_version"]


def test_system_info_reports_paths(engine):
    info = engine.system_info()
    assert info["db_bytes"] > 0 and "files" in info["vault"]


# AI-01 — assistant disabled by default --------------------------------------
def test_assistant_is_disabled_and_refuses_to_run(engine):
    from ce.ai import AssistantRequest
    with pytest.raises(AssistantDisabled):
        engine.assistant.outline(AssistantRequest(purpose="test", text="# أ\nنص"))


def test_assistant_requires_consent_even_when_enabled(engine):
    from ce.ai import AssistantRequest
    engine.settings.set("ai.enabled", "1")
    with pytest.raises(AssistantDisabled):
        engine.assistant.outline(AssistantRequest(purpose="test", text="# أ\nنص"))
    engine.settings.set("ai.consent", "127")
    result = engine.assistant.outline(AssistantRequest(purpose="test", text="# أ\nنص"))
    assert result["engine"] == "local-deterministic"


# TPL-03 — golden templates --------------------------------------------------
GOLDEN_DIR = ROOT / "tests" / "golden"


@pytest.mark.parametrize("key", ["acte", "extrait", "publication", "fiscale"])
def test_golden_output_is_stable(engine, key):
    """Frozen text snapshot of each key template with a deterministic context."""
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04", pages=7)
    payload, _ = engine.render_preview(depot, key)
    from ce.export import docx_text
    text = "\n".join(t for t in docx_text(payload) if t.strip())
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    golden = GOLDEN_DIR / f"{key}.txt"
    if not golden.exists():
        golden.write_text(text, encoding="utf-8")
        pytest.skip(f"golden created: {golden.name}")
    assert text == golden.read_text(encoding="utf-8"), (
        f"output of template '{key}' changed — update the golden file only if the "
        "change is intended (TPL-03)")


# LEG-01 — deadlines as tracked obligations ----------------------------------
def test_compliance_tracks_deadlines_and_flags_risk(engine):
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2025-01-02", pages=3)
    status = engine.compliance_status(window_days=30)
    assert status["items"] and status["items"][0]["days_elapsed"] > 30
    assert status["at_risk"], "an old act with no registration must be flagged"


def test_registration_clears_the_risk_and_report_aggregates(engine):
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04")
    engine.export_document(depot, "acte")
    engine.record_registration(depot, "REG-1", "2026-03-10", "محافظة وهران", 100)
    status = engine.compliance_status(window_days=30)
    assert not status["at_risk"]
    report = engine.monthly_report()
    assert report["months"]


# OPS-01 — idempotent export -------------------------------------------------
def test_export_is_idempotent_for_identical_inputs(engine):
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04")
    first = engine.export_document(depot, "extrait")
    second = engine.export_document(depot, "extrait")
    assert second.get("idempotent") is True
    assert first["sha256"] == second["sha256"]
    same = [f for f in engine.files.for_depot(depot, mode="official") if f["doc_type"] == "extrait"]
    assert len(same) == 1, "no duplicate artefact on retry"
