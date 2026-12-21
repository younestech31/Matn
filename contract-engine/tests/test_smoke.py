"""مكتبة القوالب: تثبيت مَتْن الأصلي + مسار المطابقة القديمة كتشخيص صريح فقط."""
import hashlib
import pathlib
import shutil

from ce import library
from ce.service import Engine

ROOT = pathlib.Path(__file__).resolve().parents[1]
MATN_DIR = ROOT / "assets" / "templates" / "matn"
SOURCE_DIR = ROOT / "assets" / "templates" / "source"


def test_library_install_parity(engine):
    """المثبَّت = قوالب مَتْن الأصلية الـ17 بمطابقة بيان SHA-256 (ADR-018)."""
    p = engine.parity()
    assert p["extracted_files"] == 17
    assert p["installed"] == 17
    assert p["observed_rows"] == 26
    # النسخ المرجعية لم تعد مصدر التثبيت: المطابقة الحرفية للمصدر شرط تشخيصي
    # في مسار منفصل (أدناه)، وليست شرط المسار الافتراضي.
    assert p["all_identical"] is False
    manifest = library.load_matn_manifest(MATN_DIR)
    assert sorted(manifest) == sorted(library.EXTRACTED_KEYS)
    for key, row in manifest.items():
        data = (engine.lib_dir / f"{key}.docx").read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["sha256"], key


def test_legacy_reference_parity_is_a_diagnostic_path(tmp_path):
    """المطابقة الحرفية مع ملفات source تتطلب تفعيلًا صريحًا — لا تثبيتًا افتراضيًا."""
    src = tmp_path / "source"
    src.mkdir()
    for path in sorted(SOURCE_DIR.glob("*.docx")):
        shutil.copy2(path, src / path.name)
    shutil.copy2(
        ROOT / "assets" / "templates" / "manifest_source.json",
        tmp_path / "manifest_source.json",
    )
    eng = Engine(data_dir=tmp_path / "data", source_dir=src)
    try:
        strict = eng.install_library()
        assert strict.installed == 0, "التثبيت الافتراضي لا يثبت المرجعية أبدًا"
        assert not (eng.lib_dir / "acte.docx").exists()

        legacy = eng.install_library(allow_legacy_reference=True)
        assert legacy.installed == 17
        assert not legacy.mismatched
        p = eng.parity()
        assert p["installed"] == 17
        assert p["all_identical"] is True, "المطابقة التشخيصية: بايتًا ببايت مع المصدر"
    finally:
        eng.close()


def test_library_status_reports_owned_and_pending(engine):
    status = engine.library_status()
    assert status["owned"] == 17
    assert status["installed"] == 17
    assert status["pending"] == []

    (engine.lib_dir / "acte.docx").unlink()
    status = engine.library_status()
    assert status["pending"] == ["acte"]
    assert status["installed"] == 16

    engine.install_library()
    assert engine.library_status()["pending"] == []


def test_demo_flow_until_index(engine):
    depot = engine.seed_demo()
    assert engine.depot(depot)["state"] == "DEPOSIT"
    engine.start_draft(depot, markdown="# حضر\nحضر السيد [الطرف الأول].\n")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار")
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    assert engine.depot(depot)["is_approved"] == 1
    acte = engine.index_acte(depot, act_date="2026-03-04", pages=7)
    assert acte["repertoire"]
    assert engine.depot(depot)["state"] == "INDEXED"
    assert engine.depot(depot)["is_indexed"] == 1
