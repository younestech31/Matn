"""مكتبة القوالب الرسمية الموحّدة: 17 ملف DOCX رسميًا هي مصدر الإنتاج الوحيد.

يفحص هذا الملف سلامة المكتبة (البصمات، الرفض، الإصلاح)، وبقاء بنية OOXML بعد
التصيير، وبوابة التصدير لكل قالب. الفحص بنيوي؛ لا يدّعي مطابقة بصرية في Word.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

from ce import library, recipes
from ce.docx_engine import MergeContext, parse_xml_preserving_ns, render, template_tokens, w
from ce.docx_package import package_problems
from ce.docx_pagination import apply_dynamic_pagination
from ce.export import docx_text
from ce.service import Engine, EngineError
from helpers import docx_part, make_docx, paragraph

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "assets" / "templates"
MATN_DIR = TEMPLATES / "matn"
KEYS = library.OFFICIAL_KEYS

#: بصمات الملفات الرسمية الأصلية — مثبّتة هنا مستقلةً عن البيان عمدًا: تغيير قالب
#: مع بيانه معًا يجب أن يُسقط الاختبار.
ORIGINAL_SHA256 = {
    "acte": "32f6791dd7d65aaf0f50d18963d51b3c983403851191a112d81c75df9647e3c8",
    "attistation": "1d849b03133b01444ab7bc06dee51a24d09e4426bfab96655322dac26d05d08f",
    "boal": "96c49aea9ee58807face224691bdacbbbca6680f4bcd7b22d20877a096ea53c2",
    "br4bis": "e364cfb4b1d9bfe39cdd6c5867a21d4fb3695e3d0d350edf69363e4923f8ce0b",
    "bulletin_versement": "b4fc92aa9ffca8c3eca4a37d16efd9057e24ff5a336113899b58ec17df27d0d5",
    "copie_acte": "32f6791dd7d65aaf0f50d18963d51b3c983403851191a112d81c75df9647e3c8",
    "extrait": "482da140c4e6ad697aac0d297039fa008ba4cc540061ef6f2adcc935f4962525",
    "extrait_donation": "6ee8f38f27abc37a8680bcd788dfbedac68aca642e92d65828c5b4b13ea27260",
    "extrait_location": "8e40ddea3a49acf6234a0ca1df093afeb5348d311c1de59b72e5f9c28d1bb353",
    "fiche_versement": "d49d9c8698f7a9d469ba88e309b997f12391b26a11264b25db79432d3ba7e906",
    "fiche_versement_ar": "81d58ff3e37ce141e5c032b9de68ff2843568b04538c3b6d6cf68f014b3267b8",
    "fiscale": "85fb7ae007edcece9aba0515dfcc5d2495a71a68dc0ec2ae25c423a67f8d902f",
    "hypoth": "b97dfb8558616ed11c87ef24950cf11ed3b860e10932d06bc76439063060c5f3",
    "proce_verbal": "d3bb22b0123e00b9fb2ef0f77439394877cd25743ddafe202efc0b4f7fb7a0d8",
    "publication": "650ed5ab5440f5a7a9c2151288e54ba862e40f21fb861d43ce5037c221be1fd3",
    "recu_compta": "6670c188143b6cdb5d3c765c651b0d782d105e4ca1876413a996c39eec03dfc9",
    "recu_depot": "ce38ba91f52770fb40e490d913ce58cbcb2baa898df9edd4298eb3ee6e8ae887",
}

#: وثائق محاسبية لا يوفّر التطبيق بياناتها (ADR-009): تُرفض ولا تُصدَّر ناقصة.
NEEDS_ACCOUNTING_DATA = {
    "recu_compta": "tasjil",
    "fiche_versement": "cheque",
    "fiche_versement_ar": "cheque",
}


@pytest.fixture
def library_copy(tmp_path):
    """نسخة قابلة للإتلاف من المكتبة وبيانها."""
    root = tmp_path / "templates"
    shutil.copytree(MATN_DIR, root / "matn")
    shutil.copy2(TEMPLATES / library.MANIFEST_NAME, root)
    return root / "matn"


@pytest.fixture
def indexed_depot(engine):
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04", pages=7)
    return depot


# ------------------------------------------------------------------ integrity
def test_library_is_exactly_the_17_official_files():
    check = library.check_library(MATN_DIR)
    assert check["problems"] == {}
    assert check["verified"] == check["expected"] == 17
    assert {name[:-5]: row["sha256"] for name, row in check["files"].items()} == ORIGINAL_SHA256
    for row in library.load_manifest(MATN_DIR).values():
        assert row["original_sha256"] == ORIGINAL_SHA256[row["key"]]
        assert row["reference_path"] and row["label"]
        assert row["transformations"] == []


def test_no_second_library_or_generator_remains():
    assert sorted(p.name for p in TEMPLATES.iterdir()) == [
        "README.md", "inventory.json", "manifest_matn.json", "matn"]
    assert not list(TEMPLATES.glob("*.docx"))
    assert not (ROOT / "tools" / "build_matn_templates.py").exists()
    assert not (ROOT / "tools" / "extract_library.py").exists()


def test_types_without_an_official_file_stay_declared_missing(engine):
    report = library.registry_report(MATN_DIR)
    assert report["counts"] == {"official": 17, "broken_path": 1, "missing": 8}
    rows = {row["key"]: row for row in engine.templates.all()}
    for dt in library.DOC_TYPES:
        if dt.key in KEYS:
            assert rows[dt.key]["status"] == "INSTALLED"
        else:
            expected = "BROKEN_PATH" if dt.key == "reference" else "MISSING_IN_REFERENCE"
            assert rows[dt.key]["status"] == expected
            assert not (engine.lib_dir / f"{dt.key}.docx").exists()


@pytest.mark.parametrize("args", [["--quiet"], []])
def test_verifier_accepts_the_shipped_library(args):
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "verify_library.py"), *args],
                            capture_output=True, text=True, encoding="utf-8",
                            env=_utf8_env())
    assert result.returncode == 0, result.stdout + result.stderr


def _utf8_env() -> dict[str, str]:
    import os
    return {**os.environ, "PYTHONIOENCODING": "utf-8"}


# -------------------------------------------------------------------- refusal
def _drop_manifest(root):
    (root.parent / library.MANIFEST_NAME).unlink()


def _swap_both(root):
    """قالب مستبدل مع بيان محدَّث: يُكشف بغياب سجل التحويل المعتمد."""
    data = make_docx(paragraph("${office_name}"))
    (root / "acte.docx").write_bytes(data)
    path = root.parent / library.MANIFEST_NAME
    manifest = json.loads(path.read_text(encoding="utf-8"))
    row = next(r for r in manifest["files"] if r["key"] == "acte")
    row.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    path.write_text(json.dumps(manifest), encoding="utf-8")


@pytest.mark.parametrize("damage, reason", [
    (lambda root: (root / "acte.docx").unlink(), "missing-file"),
    (lambda root: (root / "acte.docx").write_bytes(b"PK"), "size-mismatch"),
    (lambda root: (root / "acte.docx").write_bytes(
        (root / "acte.docx").read_bytes()[:-1] + b"\x01"), "hash-mismatch"),
    (_drop_manifest, "not-in-manifest"),
    (_swap_both, "undocumented-change"),
])
def test_damaged_library_is_refused_and_never_substituted(library_copy, tmp_path, damage, reason):
    damage(library_copy)
    assert library.check_library(library_copy)["problems"]["acte"] == reason
    eng = Engine(data_dir=tmp_path / "data", templates_dir=library_copy)
    try:
        result = eng.install_library()
        assert not result.complete
        assert result.problems["acte"] == reason
        assert not (eng.lib_dir / "acte.docx").exists()
        assert eng.library_status()["ready"] is False
        with pytest.raises(EngineError):
            eng.template_bytes("acte")
    finally:
        eng.close()


def test_an_extra_docx_makes_the_library_invalid(library_copy):
    (library_copy / "invented.docx").write_bytes(make_docx(paragraph("نص")))
    (library_copy.parent / "source").mkdir()
    (library_copy.parent / "source" / "acte.docx").write_bytes(b"PK")
    problems = library.check_library(library_copy)["problems"]
    assert problems == {"matn/invented.docx": "unlisted-file", "source/acte.docx": "unlisted-file"}


def test_reinstall_repairs_only_the_damaged_files(engine):
    depot = engine.seed_demo_full()
    before = engine.depot(depot)
    untouched = engine.lib_dir / "fiscale.docx"
    stamp = untouched.stat().st_mtime_ns
    (engine.lib_dir / "acte.docx").unlink()
    (engine.lib_dir / "extrait.docx").write_bytes(b"altered")
    status = engine.library_status()
    assert (status["installed"], status["pending"], status["ready"]) == (15, ["acte", "extrait"], False)

    assert engine.install_library().complete
    assert engine.library_status()["ready"] is True
    assert engine.parity()["all_identical"] is True
    assert untouched.stat().st_mtime_ns == stamp
    assert engine.depot(depot) == before


def test_upgrade_replaces_templates_of_a_previous_version(engine):
    """مكتب ثُبّتت فيه قوالب مختلفة من إصدار سابق ينتقل إلى الرسمية تلقائيًا."""
    for key in KEYS:
        (engine.lib_dir / f"{key}.docx").write_bytes(make_docx(paragraph(key)))
    assert engine.library_status()["pending"] == list(KEYS)
    assert engine.install_library().complete
    assert engine.parity()["all_identical"] is True


# ------------------------------------------------------------- OOXML retention
_KEPT_IN_BODY = ("pgSz", "pgMar", "pgBorders", "headerReference", "footerReference", "bidi",
                 "rtlGutter", "tbl", "tr", "tc", "tblBorders", "tcBorders", "tab", "br",
                 "fldChar", "instrText", "drawing", "pict")


def _structure(payload: bytes, *, skip: tuple[str, ...] = ()) -> dict:
    root = parse_xml_preserving_ns(docx_part(payload, "word/document.xml"))
    # فقرات التحكّم وحدها (وحلقة البنود) يحق للتصيير حذفها أو تكرارها
    loop = {id(el) for p in root.iter(w("p"))
            if "".join(t.text or "" for t in p.iter(w("t"))).strip() in skip for el in p.iter()}
    return {tag: [sorted(el.attrib.items()) for el in root.iter(w(tag)) if id(el) not in loop]
            for tag in _KEPT_IN_BODY}


@pytest.mark.parametrize("key", KEYS)
def test_render_keeps_the_official_layout(key):
    raw = (MATN_DIR / f"{key}.docx").read_bytes()
    values = {name: "قيمة" for name in template_tokens(raw)["names"]}
    rendered, report = render(raw, MergeContext(values=values), [{"title": "بند", "body": "نص"}])
    assert report.unresolved == [] and not report.errors
    assert template_tokens(rendered)["tokens"] == []
    assert package_problems(rendered) == []
    markers = ("${block}", "${/block}")
    assert _structure(rendered) == _structure(raw, skip=markers)
    # الأنماط والخطوط والإعدادات والترويسات غير الحاملة للرموز: بايتًا ببايت
    for part in ("word/styles.xml", "word/fontTable.xml", "word/settings.xml",
                 "word/_rels/document.xml.rels", "[Content_Types].xml"):
        assert docx_part(rendered, part) == docx_part(raw, part), part

    paginated, meta = apply_dynamic_pagination(
        rendered, policy=recipes.get_recipe(key).pagination_policy)
    assert package_problems(paginated) == []
    assert docx_part(paginated, "word/document.xml") == docx_part(rendered, "word/document.xml")
    assert meta["applied"] is (key in {"acte", "copie_acte", "publication", "attistation", "hypoth"})


# ---------------------------------------------------------------- export gate
@pytest.mark.parametrize("key", [k for k in KEYS if k not in NEEDS_ACCOUNTING_DATA])
def test_official_template_exports_for_an_indexed_act(engine, indexed_depot, key):
    row = engine.export_document(indexed_depot, key)
    payload = engine.open_file_bytes(row["id"])
    text = "\n".join(docx_text(payload))
    assert text.strip(), "وثيقة فارغة"
    assert "${" not in text
    assert "دج دج" not in text and "دج DA" not in text
    assert package_problems(payload) == []
    if key in ("acte", "extrait"):
        assert engine.actes.by_depot(indexed_depot)["repertoire"] in text


@pytest.mark.parametrize("key, token", NEEDS_ACCOUNTING_DATA.items())
def test_documents_with_missing_data_are_blocked_not_exported_blank(engine, indexed_depot, key, token):
    with pytest.raises(EngineError, match=token):
        engine.export_document(indexed_depot, key)


def test_block_without_clause_tokens_is_a_frame_not_a_loop():
    raw = make_docx(paragraph("${block}"), paragraph("وصل ${office_name}"),
                    paragraph("${/block}"), paragraph("خاتمة"))
    ctx = MergeContext(values={"office_name": "مكتب"})
    for clauses in ([], [{"title": "أ", "body": "ب"}, {"title": "ج", "body": "د"}]):
        payload, report = render(raw, ctx, clauses)
        assert [t for t in docx_text(payload) if t.strip()] == ["وصل مكتب", "خاتمة"]
        assert not report.errors


def test_template_reports_flag_only_the_known_open_question(engine):
    for key in KEYS:
        report = engine.template_report(key)
        assert report["unbalanced"] is False, key
        expected = ["c", "tasjil"] if key == "recu_compta" else []
        assert report["unknown_tokens"] == expected, key
