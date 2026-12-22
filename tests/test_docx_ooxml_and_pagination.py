"""Comprehensive OOXML preservation, Arabic feminine ordinal pagination, recipe separation,
template independence, and PDF fidelity policy test suite.

Runs with stdlib unittest (no pytest/LibreOffice/Microsoft Word required).
"""
from __future__ import annotations

import hashlib
import io
import pathlib
import sys
import unittest
from unittest import mock
import zipfile
from xml.etree import ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
CE_ROOT = ROOT / "contract-engine"
sys.path.insert(0, str(CE_ROOT / "core"))

from ce import docx_import, letters, library, recipes  # noqa: E402
from ce.docx_engine import (  # noqa: E402
    MergeContext,
    RenderReport,
    normalize_template,
    paragraph_text,
    render,
    rendered_text_tokens,
    serialize_xml,
    template_tokens,
    w,
)
from ce.docx_package import package_problems  # noqa: E402
from ce.docx_pagination import (  # noqa: E402
    apply_dynamic_pagination,
    build_pagination_paragraph,
    detect_static_page_labels,
    evaluate_word_fields,
    field_nesting_depth,
    inspect_template_layout,
    is_static_page_label,
    strip_static_page_labels,
)
from ce.services.export_service import ExportServiceMixin  # noqa: E402
from ce.services.common import EngineError  # noqa: E402
from ce.validation import Issue, assert_exportable, format_issue, validate_render  # noqa: E402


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

    def test_all_17_official_templates_preserve_ooxml_node_counts_on_render(self) -> None:
        from ce.docx_engine import _marker

        source_dir = CE_ROOT / "assets" / "templates" / "matn"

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

        for key in library.OFFICIAL_KEYS:
            path = source_dir / f"{key}.docx"
            raw = path.read_bytes()
            before_render = _node_counts(raw, skip_control_markers=True)
            inv = template_tokens(raw)
            ctx = MergeContext(
                values={name: "قيمة" for name in inv["names"]},
                lists={"parties": [{"name": "طرف"}]},
            )
            rendered, report = render(raw, ctx, [{"title": "بند", "body": "نص"}])
            self.assertEqual(report.unresolved, [], f"{key}: unresolved {report.unresolved}")
            # Post-render scan must find ZERO leftover ${...} or [...] tokens across ALL 17 templates
            # (catches tokens split by w:proofErr, w:lastRenderedPageBreak, bookmarks, etc.).
            leftover = rendered_text_tokens(rendered)
            self.assertEqual(leftover["dollar_tokens"], [], f"{key}: leftover {leftover['dollar_tokens']}")
            after_render = _node_counts(rendered, skip_control_markers=False)
            for metric in ("run_tabs", "tab_stops", "br", "fld"):
                self.assertGreaterEqual(after_render[metric], before_render[metric], f"{key}:{metric}")
            self.assertEqual(after_render["sections"], before_render["sections"], key)

            # normalize_template must never drop ANY node (including on marker paragraphs).
            before_norm = _node_counts(raw, skip_control_markers=False)
            normalized, _findings = normalize_template(raw)
            after_norm = _node_counts(normalized, skip_control_markers=False)
            self.assertEqual(after_norm, before_norm, f"{key}: normalize_template altered OOXML counts")

    def test_proof_err_and_last_rendered_page_break_do_not_break_tokens(self) -> None:
        body = (
            '<w:p>'
            '<w:r><w:rPr><w:rtl/></w:rPr><w:t>${</w:t></w:r>'
            '<w:proofErr w:type="spellStart"/>'
            '<w:r><w:lastRenderedPageBreak/><w:t>tasjil_acte</w:t></w:r>'
            '<w:proofErr w:type="spellEnd"/>'
            '<w:r><w:rPr><w:rtl/></w:rPr><w:t>}</w:t></w:r>'
            '<w:r><w:tab/></w:r>'
            '</w:p>'
            '<w:sectPr/>'
        )
        raw = make_custom_docx(body)
        ctx = MergeContext(values={"tasjil_acte": "مسجل تحت رقم 12/2026"})
        out, report = render(raw, ctx)
        self.assertTrue(report.ok, report.summary())
        root = doc_root(out)
        # Token replaced cleanly AND proofErr + lastRenderedPageBreak + tab preserved intact.
        self.assertEqual(rendered_text_tokens(out)["dollar_tokens"], [])
        self.assertEqual(paragraph_text(next(root.iter(w("p")))), "مسجل تحت رقم 12/2026")
        self.assertEqual(len(list(root.iter(w("proofErr")))), 2)
        self.assertEqual(len(list(root.iter(w("lastRenderedPageBreak")))), 1)
        self.assertEqual(len(list(root.iter(w("tab")))), 1)

        # normalize_template also re-assembles proofErr-split tokens cleanly.
        norm, findings = normalize_template(raw)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["split_tokens"], 1)
        norm_texts = [t.text or "" for t in doc_root(norm).iter(w("t"))]
        self.assertIn("${tasjil_acte}", norm_texts)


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
        source_dir = CE_ROOT / "assets" / "templates" / "matn"
        for key in ("br4bis", "proce_verbal"):
            path = source_dir / f"{key}.docx"
            recipe = recipes.get_recipe(key)
            self.assertEqual(recipe.pagination_policy, "preserve_template")
            raw = path.read_bytes()
            out, meta = apply_dynamic_pagination(raw, policy=recipe.pagination_policy)
            self.assertFalse(meta["applied"])
            self.assertEqual(out, raw)

    def test_upgrades_acte_footer_without_mutating_source_on_disk(self) -> None:
        acte_path = CE_ROOT / "assets" / "templates" / "matn" / "acte.docx"
        original = acte_path.read_bytes()
        before_sha = hashlib.sha256(original).hexdigest()
        out, meta = apply_dynamic_pagination(original, policy="arabic_ordinal_footer")
        self.assertTrue(meta["applied"])
        self.assertIn("word/footer1.xml", meta["updated_footers"])
        self.assertEqual(hashlib.sha256(acte_path.read_bytes()).hexdigest(), before_sha)
        layout = inspect_template_layout(out)
        self.assertTrue(layout["update_fields_on_open"])
        self.assertTrue(layout["footers"][0]["has_arabic_ordinal_if"])

        # Footer XML must be compact (< 80 KB), properly declared, balanced, and clean.
        with zipfile.ZipFile(io.BytesIO(out)) as zf:
            ftr_bytes = zf.read("word/footer1.xml")
            settings_bytes = zf.read("word/settings.xml")
        self.assertTrue(ftr_bytes.startswith(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'))
        self.assertTrue(settings_bytes.startswith(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'))
        self.assertLess(len(ftr_bytes), 80_000, f"footer1.xml unexpectedly large: {len(ftr_bytes)} bytes")

        ftr_root = ET.fromstring(ftr_bytes)
        p = ftr_root.find(w("p"))
        self.assertIsNotNone(p)
        ppr = p.find(w("pPr"))
        self.assertIsNotNone(ppr)
        ppr_tags = [el.tag for el in list(ppr)]
        # ECMA-376 CT_PPr ordering: pStyle < bidi < jc < rPr
        self.assertLess(ppr_tags.index(w("pStyle")), ppr_tags.index(w("bidi")))
        self.assertLess(ppr_tags.index(w("bidi")), ppr_tags.index(w("jc")))
        self.assertEqual(ppr_tags[-1], w("rPr"))

        fldchars = list(ftr_root.iter(w("fldChar")))
        kinds = [el.get(w("fldCharType")) for el in fldchars]
        self.assertEqual(kinds.count("begin"), kinds.count("separate"))
        self.assertEqual(kinds.count("begin"), kinds.count("end"))
        dirty_begins = [el for el in fldchars if el.get(w("fldCharType")) == "begin" and el.get(w("dirty")) == "true"]
        # 60 ordinal IFs + 1 overflow IF + 1 suffix IF = 62 outer dirty fields (no redundant inner dirty flags)
        self.assertEqual(len(dirty_begins), 62)
        self.assertLessEqual(field_nesting_depth(p), 2)
        # Re-evaluating the generated footer paragraph matches 1, 2, 3, and 29-page contracts syntactically
        self.assertEqual(evaluate_word_fields(p, page=1, numpages=1), "الصفحة الأولى والأخيرة")
        self.assertEqual(evaluate_word_fields(p, page=2, numpages=29), "الصفحة الثانية ../..")
        self.assertEqual(evaluate_word_fields(p, page=29, numpages=29), "الصفحة التاسعة والعشرون والأخيرة")


NUMBERING = (
    '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> PA</w:instrText></w:r>'
    '<w:r><w:instrText>GE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
    '<w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
    '<w:r><w:t xml:space="preserve"> من </w:t></w:r>'
    '<w:fldSimple w:instr=" NUMPAGES "><w:r><w:t>1</w:t></w:r></w:fldSimple>'
    '<w:r><w:t xml:space="preserve"> صفحة</w:t></w:r>'
)


def footer_xml(*paragraphs: str) -> str:
    return ('<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            + "".join(paragraphs) + "</w:ftr>")


def with_footers(*footers: str, styles: str = "") -> bytes:
    """Document with one section per footer, all parts correctly wired."""
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ct = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    body, rels, types, parts = "", "", "", {}
    for n, footer in enumerate(footers, start=1):
        sect = f'<w:sectPr><w:footerReference w:type="default" r:id="rIdF{n}"/></w:sectPr>'
        body += sect if n == len(footers) else f"<w:p><w:pPr>{sect}</w:pPr></w:p>"
        rels += f'<Relationship Id="rIdF{n}" Type="{rel}/footer" Target="footer{n}.xml"/>'
        types += f'<Override PartName="/word/footer{n}.xml" ContentType="{ct}.footer+xml"/>'
        parts[f"word/footer{n}.xml"] = footer
    if styles:
        rels += f'<Relationship Id="rIdSt" Type="{rel}/styles" Target="styles.xml"/>'
        types += f'<Override PartName="/word/styles.xml" ContentType="{ct}.styles+xml"/>'
        parts["word/styles.xml"] = styles
    files = {}
    with zipfile.ZipFile(io.BytesIO(make_custom_docx(body, parts))) as zf:
        files = {n: zf.read(n) for n in zf.namelist()}
    files["word/_rels/document.xml.rels"] = DOC_RELS_XML.replace(
        "</Relationships>", rels + "</Relationships>").encode()
    files["[Content_Types].xml"] = CONTENT_TYPES_XML.replace("</Types>", types + "</Types>").encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def part(docx: bytes, name: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(docx)) as zf:
        return zf.read(name)


class OfficialContractPaginationTest(unittest.TestCase):
    """Field structure of the real official footers (not a Word rendering proof)."""

    CONTRACTS = ("acte", "copie_acte", "publication")

    def _paginated(self, key: str) -> tuple[bytes, bytes]:
        raw = (CE_ROOT / "assets" / "templates" / "matn" / f"{key}.docx").read_bytes()
        out, meta = apply_dynamic_pagination(raw, policy=recipes.get_recipe(key).pagination_policy)
        self.assertTrue(meta["applied"], key)
        self.assertEqual(meta["updated_footers"], ["word/footer1.xml"], key)
        return raw, out

    def test_wording_for_every_page_of_short_long_and_out_of_range_contracts(self) -> None:
        for key in self.CONTRACTS:
            footer = ET.fromstring(part(self._paginated(key)[1], "word/footer1.xml")).find(w("p"))
            for total in (1, 2, 3, 12, 60, 61, 75):
                labels = [evaluate_word_fields(footer, page=n, numpages=total).strip()
                          for n in range(1, total + 1)]
                with self.subTest(key=key, total=total):
                    self.assertEqual([x for x in labels if "والأخيرة" in x], labels[-1:])
                    self.assertTrue(all(x.endswith("../..") for x in labels[:-1]))
                    self.assertEqual(len(set(labels)), total)
                    if total == 1:
                        self.assertEqual(labels, ["الصفحة الأولى والأخيرة"])
                    if total == 3:
                        self.assertEqual(labels, ["الصفحة الأولى ../..", "الصفحة الثانية ../..",
                                                  "الصفحة الثالثة والأخيرة"])
                    if total > 60:
                        self.assertEqual(labels[60].split()[1], "61")

    def test_only_footer_and_settings_change_and_side_of_page_is_kept(self) -> None:
        for key in self.CONTRACTS:
            raw, out = self._paginated(key)
            self.assertEqual(package_problems(out), [], key)
            with zipfile.ZipFile(io.BytesIO(raw)) as a, zipfile.ZipFile(io.BytesIO(out)) as b:
                self.assertEqual(a.namelist(), b.namelist())
                changed = {n for n in a.namelist() if a.read(n) != b.read(n)}
            self.assertEqual(changed, {"word/footer1.xml", "word/settings.xml"}, key)
            # The official style is already RTL, so jc=right means the left side there.
            jc = ET.fromstring(part(out, "word/footer1.xml")).find(f"{w('p')}/{w('pPr')}/{w('jc')}")
            self.assertEqual(jc.get(w("val")), "right", key)

    def test_ltr_footer_keeps_its_side_when_turned_rtl(self) -> None:
        p = f'<w:p><w:pPr><w:jc w:val="right"/></w:pPr>{NUMBERING}</w:p>'
        rtl_style = ('<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                     '<w:style w:type="paragraph" w:default="1" w:styleId="N"><w:pPr><w:bidi/></w:pPr>'
                     '</w:style></w:styles>')
        for styles, expected in (("", "left"), (rtl_style, "right")):
            out, _ = apply_dynamic_pagination(with_footers(footer_xml(p), styles=styles))
            ppr = ET.fromstring(part(out, "word/footer1.xml")).find(f"{w('p')}/{w('pPr')}")
            self.assertEqual(ppr.find(w("jc")).get(w("val")), expected)
            self.assertIsNotNone(ppr.find(w("bidi")))

    def test_all_sections_are_numbered_and_other_footers_stay_untouched(self) -> None:
        legal = footer_xml("<w:p><w:r><w:t>المادة 93 مكرر</w:t></w:r></w:p>")
        doc = with_footers(footer_xml(f"<w:p>{NUMBERING}</w:p>"), legal,
                           footer_xml(f"<w:p>{NUMBERING}</w:p>"))
        out, meta = apply_dynamic_pagination(doc)
        self.assertEqual(meta["updated_footers"], ["word/footer1.xml", "word/footer3.xml"])
        self.assertEqual(part(out, "word/footer2.xml"), part(doc, "word/footer2.xml"))
        self.assertEqual(part(out, "word/document.xml"), part(doc, "word/document.xml"))
        self.assertEqual(package_problems(out), [])

    def test_text_tokens_and_foreign_fields_beside_the_numbering_survive(self) -> None:
        extra = ('<w:r><w:t>ملاحظة ${x}</w:t></w:r><w:r><w:tab/></w:r>'
                 '<w:fldSimple w:instr=" SECTIONPAGES "><w:r><w:t>4</w:t></w:r></w:fldSimple>'
                 '<w:fldSimple w:instr=" PAGEREF ref "><w:r><w:t>7</w:t></w:r></w:fldSimple>'
                 '<w:r><w:tab/></w:r>')
        out, _ = apply_dynamic_pagination(with_footers(footer_xml(f"<w:p>{extra}{NUMBERING}</w:p>")))
        root = ET.fromstring(part(out, "word/footer1.xml"))
        self.assertIn("ملاحظة ${x}", "".join(t.text or "" for t in root.iter(w("t"))))
        self.assertEqual([f.get(w("instr")) for f in root.iter(w("fldSimple"))],
                         [" SECTIONPAGES ", " PAGEREF ref "])
        self.assertEqual(len([t for r in root.iter(w("r")) for t in r.findall(w("tab"))]), 2)
        self.assertTrue(evaluate_word_fields(root.find(w("p")), page=2, numpages=2)
                        .endswith("الصفحة الثانية والأخيرة"))

    def test_render_keeps_namespaces_that_ignorable_relies_on(self) -> None:
        payload, _ = render(make_custom_docx("<w:p><w:r><w:t>${a}</w:t></w:r></w:p>"),
                            MergeContext(values={"a": "ب"}))
        self.assertIn(b"xmlns:w14=", part(payload, "word/document.xml"))
        self.assertEqual(package_problems(payload), [])
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            files = {n: zf.read(n) for n in zf.namelist()}
        files["word/document.xml"] = files["word/document.xml"].replace(
            b'mc:Ignorable="w14"', b'mc:Ignorable="w14 w99"')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        self.assertEqual(package_problems(buf.getvalue()),
                         ["word/document.xml: undeclared mc:Ignorable prefix w99"])


class RecipesDecouplingAndPdfPolicyTest(unittest.TestCase):
    def test_recipes_separate_administrative_docs_and_exclude_contract_types(self) -> None:
        self.assertNotIn("بيع على التصاميم", recipes.DOCUMENT_RECIPES)
        self.assertNotIn("vente_sur_plan", recipes.DOCUMENT_RECIPES)
        for key in ("fiscale", "br4bis", "boal", "recu_depot", "hypoth", "proce_verbal"):
            self.assertFalse(recipes.get_recipe(key).include_clauses, key)
        for key in ("acte", "copie_acte"):
            self.assertTrue(recipes.get_recipe(key).include_clauses, key)
            self.assertEqual(recipes.get_recipe(key).clause_mode, "full_draft")

    def test_pagination_field_control_and_instr_runs_have_no_rtl(self) -> None:
        base_ppr = ET.fromstring(
            '<w:pPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:pStyle w:val="Footer"/><w:jc w:val="right"/><w:rPr><w:sz w:val="20"/></w:rPr>'
            '</w:pPr>'
        )
        base_rpr = ET.fromstring(
            '<w:rPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:rFonts w:cs="Arial"/><w:rtl/><w:cs/><w:sz w:val="20"/>'
            '</w:rPr>'
        )
        p = build_pagination_paragraph(max_pages=5, base_ppr=base_ppr, base_rpr=base_rpr)
        ppr_tags = [el.tag for el in list(p.find(w("pPr")))]
        self.assertLess(ppr_tags.index(w("pStyle")), ppr_tags.index(w("bidi")))
        self.assertLess(ppr_tags.index(w("bidi")), ppr_tags.index(w("jc")))
        self.assertEqual(ppr_tags[-1], w("rPr"))

        instr_runs = 0
        fldchar_runs = 0
        arabic_text_runs = 0
        numeric_text_runs = 0
        for r in p.findall(w("r")):
            rpr = r.find(w("rPr"))
            has_rtl = rpr is not None and rpr.find(w("rtl")) is not None
            if r.find(w("instrText")) is not None:
                instr_runs += 1
                self.assertFalse(has_rtl, "w:instrText run must NOT carry w:rtl")
                instr_val = r.find(w("instrText")).text or ""
                # Word formats the refreshed IF result after its quoted text, so only
                # those instructions carry the footer's formatting (never w:rtl).
                holds_label = any("\u0600" <= ch <= "\u06FF" for ch in instr_val)
                self.assertEqual(rpr is not None, holds_label or '"../.."' in instr_val, instr_val)
                self.assertNotIn("  ", instr_val, f"double space in instrText: {instr_val!r}")
            elif r.find(w("fldChar")) is not None:
                fldchar_runs += 1
                self.assertFalse(has_rtl, "w:fldChar run must NOT carry w:rtl")
                self.assertIsNone(rpr, "w:fldChar run should omit redundant w:rPr")
            elif r.find(w("t")) is not None:
                txt = r.find(w("t")).text or ""
                if any("\u0600" <= ch <= "\u06FF" for ch in txt):
                    arabic_text_runs += 1
                    self.assertTrue(has_rtl, f"visible Arabic w:t run must keep w:rtl: {txt!r}")
                elif txt.strip().isdigit():
                    numeric_text_runs += 1
                    self.assertFalse(has_rtl, f"numeric cached w:t run must NOT carry w:rtl: {txt!r}")
        self.assertGreater(instr_runs, 0)
        self.assertGreater(fldchar_runs, 0)
        self.assertGreater(arabic_text_runs, 0)
        self.assertGreater(numeric_text_runs, 0)

        # Standalone UTF-8 XML declaration with double quotes
        xml_out = serialize_xml(p)
        self.assertTrue(xml_out.startswith(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'))

        # format_issue / assert_exportable surface exact offending items
        issue = Issue("TECHNICAL_ARTIFACT", "تسرّبت عبارة تقنية", items=["النص المستورد"])
        self.assertIn("النص المستورد", format_issue(issue))
        raw_art = make_custom_docx('<w:p><w:r><w:t>النص المستورد</w:t></w:r></w:p><w:sectPr/>')
        res_art = validate_render(RenderReport(), raw_art, require_index=True)
        with self.assertRaises(ValueError) as ctx:
            assert_exportable(res_art)
        self.assertIn("النص المستورد", str(ctx.exception))

    def test_validate_render_blocks_leftover_tokens_artifacts_and_static_page_labels(self) -> None:
        # 1. Leftover ${tasjil_acte} MUST fail even if report.unresolved is empty!
        raw_tok = make_custom_docx('<w:p><w:r><w:t>ختام: ${tasjil_acte}</w:t></w:r></w:p><w:sectPr/>')
        res = validate_render(RenderReport(), raw_tok, require_index=True)
        self.assertFalse(res.ok)
        self.assertEqual(res.items_of("LEFTOVER_TOKEN"), ["${tasjil_acte}"])

        # 2. Technical importer marker MUST fail official export.
        raw_art = make_custom_docx('<w:p><w:r><w:t>النص المستورد</w:t></w:r></w:p><w:sectPr/>')
        res_art = validate_render(RenderReport(), raw_art, require_index=True)
        self.assertFalse(res_art.ok)
        self.assertIn("النص المستورد", res_art.items_of("TECHNICAL_ARTIFACT"))

        # 3. Standalone legacy static page label MUST fail official export,
        #    while normal legal prose mentioning «الصفحة» MUST pass!
        self.assertTrue(is_static_page_label("الصفحة الثانية ../.."))
        self.assertTrue(is_static_page_label("الصفحة الرابعة عشرة ../.."))
        self.assertTrue(is_static_page_label("الصفحة السادسة عشرة والأخيرة"))
        self.assertFalse(is_static_page_label("كما ورد في الصفحة الأولى من دفتر الشروط."))

        raw_pag = make_custom_docx(
            '<w:p><w:r><w:t>كما ورد في الصفحة الأولى من دفتر الشروط.</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>الصفحة السادسة عشرة والأخيرة</w:t></w:r></w:p>'
            '<w:sectPr/>'
        )
        res_pag = validate_render(RenderReport(), raw_pag, require_index=True)
        self.assertFalse(res_pag.ok)
        self.assertEqual(res_pag.items_of("STATIC_PAGE_LABEL"), ["الصفحة السادسة عشرة والأخيرة"])
        self.assertEqual(len(detect_static_page_labels(raw_pag)), 1)

        cleaned, removed = strip_static_page_labels(raw_pag)
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0]["text"], "الصفحة السادسة عشرة والأخيرة")
        self.assertTrue(validate_render(RenderReport(), cleaned, require_index=True).ok)

    def test_docx_import_omits_technical_headings_and_flags_static_page_labels(self) -> None:
        raw = make_custom_docx(
            '<w:p><w:r><w:t>حضر أمامنا البائع والمشتري.</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>الصفحة الثانية ../..</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>الثمن</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>اتفق الطرفان على مبلغ [الثمن].</w:t></w:r></w:p>'
            '<w:sectPr/>'
        )
        imported = docx_import.parse_docx(raw, filename="contract.docx")
        self.assertNotIn("النص المستورد", imported["markdown"])
        self.assertNotIn("بند مستورد", imported["markdown"])
        self.assertTrue(imported["metadata"]["had_unheaded_text"])
        self.assertEqual(imported["metadata"]["detected_page_labels"], ["الصفحة الثانية ../.."])
        self.assertTrue(any("ترقيم" in w for w in imported["warnings"]))

        stripped = docx_import.parse_docx(raw, filename="contract.docx", strip_static_page_labels=True)
        self.assertNotIn("الصفحة الثانية ../..", stripped["markdown"])
        self.assertEqual(stripped["metadata"]["removed_page_labels"], ["الصفحة الثانية ../.."])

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
