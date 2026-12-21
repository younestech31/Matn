"""Comprehensive OOXML preservation, Arabic feminine ordinal pagination, recipe separation,
template independence, and PDF fidelity policy test suite.

Runs with stdlib unittest (no pytest/LibreOffice/Microsoft Word required).
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
from xml.etree import ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
CE_ROOT = ROOT / "contract-engine"
sys.path.insert(0, str(CE_ROOT / "core"))

from ce import letters, library, recipes  # noqa: E402
from ce.db import Database  # noqa: E402
from ce.docx_engine import (  # noqa: E402
    MergeContext,
    normalize_template,
    paragraph_text,
    render,
    template_tokens,
    w,
)
from ce.docx_pagination import (  # noqa: E402
    apply_dynamic_pagination,
    build_pagination_paragraph,
    evaluate_word_fields,
    field_nesting_depth,
    inspect_template_layout,
)
from ce.repos import TemplateRepo  # noqa: E402
from ce.services.export_service import ExportServiceMixin  # noqa: E402
from ce.services.common import EngineError  # noqa: E402


CONTENT_TYPES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/settings.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
    '</Types>'
)

ROOT_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/>'
    '</Relationships>'
)

DOC_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rIdSettings" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" '
    'Target="settings.xml"/>'
    '</Relationships>'
)

SETTINGS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>'
)


def make_custom_docx(body_xml: str, extra_parts: dict[str, str | bytes] | None = None) -> bytes:
    """Build a valid minimal OOXML DOCX package with arbitrary body XML and extra parts."""
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
        'mc:Ignorable="w14">'
        f'<w:body>{body_xml}</w:body>'
        '</w:document>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", ROOT_RELS_XML)
        zf.writestr("word/_rels/document.xml.rels", DOC_RELS_XML)
        zf.writestr("word/settings.xml", SETTINGS_XML)
        zf.writestr("word/document.xml", doc_xml)
        for name, data in (extra_parts or {}).items():
            zf.writestr(name, data)
    return buf.getvalue()


def doc_root(docx_bytes: bytes) -> ET.Element:
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        return ET.fromstring(zf.read("word/document.xml"))


def doc_xml_text(docx_bytes: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        return zf.read("word/document.xml").decode("utf-8")


class DocxOOXMLPreservationTest(unittest.TestCase):
    def test_preserves_tabs_tabstops_breaks_rtl_styles_and_fields_on_render(self) -> None:
        body = (
            '<w:p w14:paraId="1A2B3C4D">'
            '<w:pPr>'
            '<w:bidi/>'
            '<w:jc w:val="both"/>'
            '<w:spacing w:before="120" w:after="60" w:line="360"/>'
            '<w:tabs><w:tab w:val="right" w:pos="9000"/><w:tab w:val="center" w:pos="4500"/></w:tabs>'
            '</w:pPr>'
            '<w:r><w:rPr><w:b/><w:sz w:val="28"/></w:rPr><w:t>المكتب: </w:t></w:r>'
            '<w:r><w:rPr><w:b/><w:color w:val="112233"/></w:rPr><w:t>${off</w:t></w:r>'
            '<w:r><w:rPr><w:b/><w:color w:val="112233"/></w:rPr><w:t>ice_name}</w:t></w:r>'
            '<w:r><w:tab/></w:r>'
            '<w:r><w:rPr><w:i/></w:rPr><w:t>المرجع: ${num_acte}</w:t></w:r>'
            '<w:r><w:br/></w:r>'
            '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            '<w:r><w:instrText xml:space="preserve"> NUMPAGES \\# "0" </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            '<w:r><w:t>1</w:t></w:r>'
            '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            '</w:p>'
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
        )
        raw = make_custom_docx(body)
        ctx = MergeContext(values={"office_name": "مكتب الأستاذ كريم", "num_acte": "2026/42"})
        out, report = render(raw, ctx)
        self.assertTrue(report.ok, report.summary())

        root = doc_root(out)
        xml_str = doc_xml_text(out)
        # No ElementTree synthetic ns0:/ns1: corruption on standard OOXML prefixes
        self.assertNotIn("ns0:", xml_str)
        self.assertNotIn("ns1:", xml_str)
        # Preserved paragraph properties & RTL
        self.assertEqual(len(list(root.iter(w("bidi")))), 1)
        self.assertEqual(len(list(root.iter(w("tabs")))), 1)
        self.assertEqual(len(list(root.iter(w("tab")))), 3)  # 2 tab stops + 1 run-level w:tab
        self.assertEqual(len(list(root.iter(w("br")))), 1)
        # Preserved live Word field
        self.assertEqual(len(list(root.iter(w("fldChar")))), 3)
        instrs = ["".join(el.itertext()).strip() for el in root.iter(w("instrText"))]
        self.assertEqual(instrs, ['NUMPAGES \\# "0"'])
        # Preserved distinct run formatting (bold, color, italic)
        self.assertTrue(list(root.iter(w("b"))))
        self.assertTrue(list(root.iter(w("color"))))
        self.assertTrue(list(root.iter(w("i"))))
        # Replaced tokens cleanly without losing text around barriers
        full_text = paragraph_text(next(root.iter(w("p"))))
        self.assertIn("مكتب الأستاذ كريم", full_text)
        self.assertIn("2026/42", full_text)

    def test_normalize_template_merges_only_split_token_spans(self) -> None:
        body = (
            '<w:p>'
            '<w:pPr><w:bidi/><w:tabs><w:tab w:val="right" w:pos="8000"/></w:tabs></w:pPr>'
            '<w:r><w:rPr><w:b/></w:rPr><w:t>عنوان: </w:t></w:r>'
            '<w:r><w:rPr><w:color w:val="AA0000"/></w:rPr><w:t>${off</w:t></w:r>'
            '<w:r><w:rPr><w:color w:val="AA0000"/></w:rPr><w:t>ice_name}</w:t></w:r>'
            '<w:r><w:tab/></w:r>'
            '<w:r><w:rPr><w:i/></w:rPr><w:t>و ${ty</w:t></w:r>'
            '<w:r><w:rPr><w:i/></w:rPr><w:t>pe_acte}</w:t></w:r>'
            '<w:r><w:br/></w:r>'
            '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            '<w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            '<w:r><w:t>1</w:t></w:r>'
            '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            '</w:p>'
            '<w:sectPr/>'
        )
        raw = make_custom_docx(body)
        fixed, findings = normalize_template(raw)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["split_tokens"], 2)

        root = doc_root(fixed)
        # All non-text OOXML and distinct run styles survive normalization
        self.assertEqual(len(list(root.iter(w("tabs")))), 1)
        self.assertEqual(len(list(root.iter(w("tab")))), 2)
        self.assertEqual(len(list(root.iter(w("br")))), 1)
        self.assertEqual(len(list(root.iter(w("fldChar")))), 3)
        self.assertTrue(list(root.iter(w("b"))))
        self.assertTrue(list(root.iter(w("i"))))
        self.assertTrue(list(root.iter(w("color"))))
        texts = [t.text or "" for t in root.iter(w("t"))]
        self.assertIn("${office_name}", texts)
        self.assertIn("و ${type_acte}", texts)

    def test_multiline_clause_expansion_preserves_tabs_styles_and_tables(self) -> None:
        body = (
            '<w:p><w:r><w:t>${block}</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:bidi/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>البند: </w:t></w:r>'
            '<w:r><w:tab/></w:r><w:r><w:rPr><w:u w:val="single"/></w:rPr><w:t>${titre}</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:bidi/><w:tabs><w:tab w:val="left" w:pos="500"/></w:tabs></w:pPr>'
            '<w:r><w:tab/></w:r><w:r><w:rPr><w:i/></w:rPr><w:t>${clause}</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>${/block}</w:t></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>خلية جدول: ${c_1}</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            '<w:sectPr/>'
        )
        raw = make_custom_docx(body)
        ctx = MergeContext(values={"c_1": "السيد أحمد"})
        clauses = [{"title": "الثمن", "body": "سطر أول\nسطر ثاني"}]
        out, report = render(raw, ctx, clauses)
        self.assertTrue(report.ok, report.summary())
        root = doc_root(out)
        # Title preserved w:tab + bold + underline
        paras = list(root.find(w("body")).findall(w("p")))
        self.assertEqual(len(paras), 3)
        self.assertEqual(len(list(paras[0].iter(w("tab")))), 1)
        self.assertTrue(list(paras[0].iter(w("b"))))
        self.assertTrue(list(paras[0].iter(w("u"))))
        self.assertEqual(len(list(paras[1].iter(w("tab")))), 2)  # 1 tabStop + 1 run tab
        self.assertEqual(len(list(paras[2].iter(w("tab")))), 2)
        self.assertEqual(paragraph_text(paras[1]), "سطر أول")
        self.assertEqual(paragraph_text(paras[2]), "سطر ثاني")
        # Table preserved and populated
        tbl_text = "".join(t.text or "" for t in next(root.iter(w("tbl"))).iter(w("t")))
        self.assertEqual(tbl_text, "خلية جدول: السيد أحمد")

    def test_all_17_reference_templates_preserve_ooxml_node_counts_on_render(self) -> None:
        from ce.docx_engine import _marker

        source_dir = CE_ROOT / "assets" / "templates" / "source"
        if not source_dir.is_dir():
            self.skipTest("legacy reference source templates not present")

        def _node_counts(docx_bytes: bytes, *, skip_control_markers: bool) -> dict[str, int]:
            root = doc_root(docx_bytes)
            run_tabs = tab_stops = brs = flds = 0
            for p in root.iter(w("p")):
                if skip_control_markers:
                    mk = _marker(p)
                    if mk in ("block", "/block", "else", "/if", "/each") or (
                        mk and (mk.startswith("if:") or mk.startswith("ifnot:") or mk.startswith("each:"))
                    ):
                        continue
                run_tabs += sum(1 for r in p.iter(w("r")) for c in r if c.tag == w("tab"))
                tab_stops += sum(len(list(t.findall(w("tab")))) for t in p.iter(w("tabs")))
                brs += len(list(p.iter(w("br"))))
                flds += len(list(p.iter(w("fldChar")))) + len(list(p.iter(w("fldSimple"))))
            return {
                "run_tabs": run_tabs,
                "tab_stops": tab_stops,
                "br": brs,
                "fld": flds,
                "sections": len(list(root.iter(w("sectPr")))),
            }

        for key in library.EXTRACTED_KEYS:
            path = source_dir / f"{key}.docx"
            if not path.is_file():
                continue
            raw = path.read_bytes()
            before_render = _node_counts(raw, skip_control_markers=True)
            inv = template_tokens(raw)
            ctx = MergeContext(
                values={name: "قيمة" for name in inv["names"]},
                lists={"parties": [{"name": "طرف"}]},
            )
            rendered, report = render(raw, ctx, [{"title": "بند", "body": "نص"}])
            self.assertEqual(report.unresolved, [], f"{key}: unresolved {report.unresolved}")
            after_render = _node_counts(rendered, skip_control_markers=False)
            for metric in ("run_tabs", "tab_stops", "br", "fld"):
                self.assertGreaterEqual(after_render[metric], before_render[metric], f"{key}:{metric}")
            self.assertEqual(after_render["sections"], before_render["sections"], key)

            # normalize_template must never drop ANY node (including on marker paragraphs).
            before_norm = _node_counts(raw, skip_control_markers=False)
            normalized, _findings = normalize_template(raw)
            after_norm = _node_counts(normalized, skip_control_markers=False)
            self.assertEqual(after_norm, before_norm, f"{key}: normalize_template altered OOXML counts")


class ArabicFeminineOrdinalPaginationTest(unittest.TestCase):
    def test_page_ordinal_feminine_simple_and_compound(self) -> None:
        expected = {
            1: "الأولى",
            2: "الثانية",
            3: "الثالثة",
            4: "الرابعة",
            5: "الخامسة",
            10: "العاشرة",
            11: "الحادية عشرة",
            12: "الثانية عشرة",
            13: "الثالثة عشرة",
            19: "التاسعة عشرة",
            20: "العشرون",
            21: "الحادية والعشرون",
            22: "الثانية والعشرون",
            30: "الثلاثون",
            45: "الخامسة والأربعون",
            99: "التاسعة والتسعون",
            100: "المائة",
            101: "المائة والأولى",
            111: "المائة والحادية عشرة",
            120: "المائة والعشرون",
            200: "المائتان",
            999: "التسعمائة والتاسعة والتسعون",
        }
        for n, want in expected.items():
            self.assertEqual(letters.page_ordinal_feminine(n), want, f"n={n}")
        for invalid in (0, -1, 1000, True, False, "1"):
            with self.assertRaises(ValueError):
                letters.page_ordinal_feminine(invalid)  # type: ignore[arg-type]

    def test_dynamic_word_fields_for_1_2_3_and_compound_pages(self) -> None:
        p = build_pagination_paragraph(max_pages=60)
        # Depth must stay strictly <= 2 (safe far below Word's ~20-level limit)
        self.assertLessEqual(field_nesting_depth(p), 2)

        # 1 page document
        self.assertEqual(evaluate_word_fields(p, page=1, numpages=1), "الصفحة الأولى والأخيرة")

        # 2 page document
        self.assertEqual(evaluate_word_fields(p, page=1, numpages=2), "الصفحة الأولى ../..")
        self.assertEqual(evaluate_word_fields(p, page=2, numpages=2), "الصفحة الثانية والأخيرة")

        # 3 page document
        self.assertEqual(evaluate_word_fields(p, page=1, numpages=3), "الصفحة الأولى ../..")
        self.assertEqual(evaluate_word_fields(p, page=2, numpages=3), "الصفحة الثانية ../..")
        self.assertEqual(evaluate_word_fields(p, page=3, numpages=3), "الصفحة الثالثة والأخيرة")

        # Growth / shrinkage on the SAME unchanged OOXML paragraph
        self.assertEqual(evaluate_word_fields(p, page=2, numpages=4), "الصفحة الثانية ../..")
        self.assertEqual(evaluate_word_fields(p, page=2, numpages=2), "الصفحة الثانية والأخيرة")
        self.assertEqual(evaluate_word_fields(p, page=11, numpages=12), "الصفحة الحادية عشرة ../..")
        self.assertEqual(evaluate_word_fields(p, page=12, numpages=12), "الصفحة الثانية عشرة والأخيرة")
        self.assertEqual(evaluate_word_fields(p, page=45, numpages=45), "الصفحة الخامسة والأربعون والأخيرة")

    def test_apply_dynamic_pagination_sets_update_fields_and_keeps_section_continuity(self) -> None:
        body = (
            '<w:p><w:r><w:t>قسم 1</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:pPr></w:p>'
            '<w:p><w:r><w:t>قسم 2</w:t></w:r></w:p>'
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
        )
        raw = make_custom_docx(body)
        out, meta = apply_dynamic_pagination(
            raw, policy="arabic_ordinal_footer", create_footer_if_missing=True
        )
        self.assertTrue(meta["applied"])
        self.assertTrue(meta["update_fields_enabled"])
        layout = inspect_template_layout(out)
        self.assertTrue(layout["update_fields_on_open"])
        self.assertEqual(layout["section_count"], 2)
        self.assertTrue(all(s["continuous_numbering"] for s in layout["sections"]))

    def test_preserves_legal_footnote_footers_on_br4bis_and_proce_verbal(self) -> None:
        source_dir = CE_ROOT / "assets" / "templates" / "source"
        for key in ("br4bis", "proce_verbal"):
            path = source_dir / f"{key}.docx"
            if not path.is_file():
                continue
            recipe = recipes.get_recipe(key)
            self.assertEqual(recipe.pagination_policy, "preserve_template")
            raw = path.read_bytes()
            out, meta = apply_dynamic_pagination(raw, policy=recipe.pagination_policy)
            self.assertFalse(meta["applied"])
            self.assertEqual(out, raw)

    def test_upgrades_acte_footer_without_mutating_source_on_disk(self) -> None:
        acte_path = CE_ROOT / "assets" / "templates" / "source" / "acte.docx"
        if not acte_path.is_file():
            self.skipTest("acte.docx not present")
        original = acte_path.read_bytes()
        before_sha = hashlib.sha256(original).hexdigest()
        out, meta = apply_dynamic_pagination(original, policy="arabic_ordinal_footer")
        self.assertTrue(meta["applied"])
        self.assertIn("word/footer1.xml", meta["updated_footers"])
        self.assertEqual(hashlib.sha256(acte_path.read_bytes()).hexdigest(), before_sha)
        layout = inspect_template_layout(out)
        self.assertTrue(layout["update_fields_on_open"])
        self.assertTrue(layout["footers"][0]["has_arabic_ordinal_if"])


class RecipesDecouplingAndPdfPolicyTest(unittest.TestCase):
    def test_recipes_separate_administrative_docs_and_exclude_contract_types(self) -> None:
        self.assertNotIn("بيع على التصاميم", recipes.DOCUMENT_RECIPES)
        self.assertNotIn("vente_sur_plan", recipes.DOCUMENT_RECIPES)
        for key in ("fiscale", "br4bis", "boal", "recu_depot", "hypoth", "proce_verbal"):
            self.assertFalse(recipes.get_recipe(key).include_clauses, key)
        for key in ("acte", "copie_acte"):
            self.assertTrue(recipes.get_recipe(key).include_clauses, key)
            self.assertEqual(recipes.get_recipe(key).clause_mode, "full_draft")

    def test_library_prefers_matn_owned_templates_over_legacy_reference(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source_dir = base / "source"
            matn_dir = base / "matn"
            lib_dir = base / "lib"
            source_dir.mkdir()
            matn_dir.mkdir()

            legacy_bytes = b"legacy-acte"
            matn_bytes = b"matn-acte-v2"
            (source_dir / "acte.docx").write_bytes(legacy_bytes)
            (matn_dir / "acte.docx").write_bytes(matn_bytes)
            (base / "manifest_matn.json").write_text(
                json.dumps(
                    {
                        "files": [
                            {
                                "key": "acte",
                                "file": "acte.docx",
                                "version": "2.0",
                                "sha256": hashlib.sha256(matn_bytes).hexdigest(),
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            db = Database(base / "test.db")
            try:
                repo = TemplateRepo(db)
                library.install(db, source_dir, lib_dir, repo, matn_dir=matn_dir)
                self.assertEqual((lib_dir / "acte.docx").read_bytes(), matn_bytes)
                rep = library.registry_report(source_dir, matn_dir=matn_dir)
                acte_row = next(r for r in rep["rows"] if r["key"] == "acte")
                self.assertEqual(acte_row["origin"], "matn_owned")
                self.assertEqual(acte_row["version"], "2.0")
            finally:
                db.conn.close()

    def test_pdf_policy_rejects_fallback_for_official_only(self) -> None:
        class _DummyFiles:
            def get(self, _id):
                return {
                    "id": 1,
                    "depot_id": 10,
                    "doc_type": "acte",
                    "mode": "official",
                    "rel_path": "docx/ab/abc.docx",
                    "original_name": "acte.docx",
                    "template_key": "acte",
                    "attested": 1,
                }

            def create(self, **_kwargs):
                return 2

        class _DummyActes:
            def by_depot(self, _id):
                return {"id": 5}

        class _DummyVault:
            def read(self, _path):
                return b"docx"

            def store(self, payload, kind):
                class _S:
                    uuid = "0" * 32
                    rel_path = f"{kind}/00/{'0' * 32}.{kind}"
                    bytes = len(payload)
                    sha256 = "a" * 64

                    def as_dict(self):
                        return {"uuid": self.uuid, "rel_path": self.rel_path, "bytes": self.bytes, "sha256": self.sha256}

                return _S()

        class _DummyAudit:
            def append(self, *_args):
                return None

        class _DummyService(ExportServiceMixin):
            files = _DummyFiles()
            actes = _DummyActes()
            vault = _DummyVault()
            audit = _DummyAudit()

            def _require(self, _perm):
                return None

            def require_active_license(self, _action):
                return None

        svc = _DummyService()
        with mock.patch("ce.services.export_service.to_pdf", return_value=(b"%PDF-1.4", "fallback-text-rtl")):
            res = svc.export_pdf(10, 1)
            self.assertFalse(res["faithful"])
            self.assertFalse(res["official_pdf"])
            self.assertFalse(res["delivery_allowed"])
            self.assertFalse(res["word_verified"])
            with self.assertRaises(EngineError):
                svc.export_pdf(10, 1, official_only=True)


if __name__ == "__main__":
    unittest.main()
