"""Rendering engine: run-splitting, loop, control layer, literal templates."""
import pathlib

import pytest

from ce import library
from ce.docx_engine import (MergeContext, MergeError, normalize_template, paragraph_text,
                            render, template_tokens)
from ce.docx_engine import W_NS, w
from xml.etree import ElementTree as ET
import io
import zipfile

from helpers import make_docx, paragraph

ROOT = pathlib.Path(__file__).resolve().parents[1]


def paragraphs_of(docx_bytes: bytes) -> list[str]:
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(docx_bytes)).read("word/document.xml"))
    return [paragraph_text(p) for p in root.iter(w("p"))]


def ctx(**values) -> MergeContext:
    return MergeContext(values=values)


# ------------------------------------------------------------------ as-is behaviour
def test_token_split_across_runs_is_resolved():
    # Word splits "${office_name}" into 3 runs after any edit
    doc = make_docx(paragraph("المكتب: ${off", "ice_", "name} — وهران"))
    payload, report = render(doc, ctx(office_name="مكتب الاختبار"))
    assert report.unresolved == []
    assert paragraphs_of(payload) == ["المكتب: مكتب الاختبار — وهران"]


def test_split_token_keeps_run_formatting_of_first_run():
    doc = make_docx(paragraph("A ${of", "fice_name} B"))
    payload, _ = render(doc, ctx(office_name="X"))
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(payload)).read("word/document.xml"))
    runs = root.findall(f".//{w('r')}")
    assert all(r.find(w("rPr")) is not None for r in runs)   # bold preserved


def test_loop_repeats_clause_paragraphs():
    doc = make_docx(paragraph("${block}"), paragraph("${titre}"),
                    paragraph("${clause}"), paragraph("${/block}"))
    clauses = [{"title": "حضر", "body": "حضر السيد أحمد."},
               {"title": "الثمن", "body": "الثمن محدد."}]
    payload, report = render(doc, ctx(), clauses)
    assert paragraphs_of(payload) == ["حضر", "حضر السيد أحمد.", "الثمن", "الثمن محدد."]
    assert report.clauses_rendered == 2
    assert report.ok


def test_multiline_clause_body_adds_paragraphs():
    doc = make_docx(paragraph("${block}"), paragraph("${titre}"),
                    paragraph("${clause}"), paragraph("${/block}"))
    payload, _ = render(doc, ctx(), [{"title": "t", "body": "سطر1\nسطر2"}])
    assert paragraphs_of(payload) == ["t", "سطر1", "سطر2"]


def test_nested_block_is_refused_not_misrendered():
    doc = make_docx(paragraph("${block}"), paragraph("${titre}"),
                    paragraph("${block}"), paragraph("${clause}"), paragraph("${/block}"),
                    paragraph("${/block}"))
    _, report = render(doc, ctx(), [{"title": "t", "body": "b"}])
    assert any(d.code == "NESTED_BLOCK" for d in report.errors)


def test_unresolved_token_blocks_in_strict_mode():
    doc = make_docx(paragraph("قيمة: ${unknown_token}"))
    _, report = render(doc, ctx())
    assert report.unresolved == ["unknown_token"]
    with pytest.raises(MergeError):
        render(doc, ctx(), strict=True)


def test_empty_critical_value_is_diagnosed():
    doc = make_docx(paragraph("رقم: ${num_acte}"))
    _, report = render(doc, MergeContext(values={"num_acte": ""}))
    assert report.empty == ["num_acte"]


# ------------------------------------------------------------------ control layer
def test_if_else_and_each():
    doc = make_docx(paragraph("${if:seller}"), paragraph("البائع: ${seller}"),
                    paragraph("${else}"), paragraph("لا بائع"), paragraph("${/if}"),
                    paragraph("${each:parties}"), paragraph("- ${name}"),
                    paragraph("${/each}"))
    mctx = MergeContext(values={"seller": "أحمد"},
                        lists={"parties": [{"name": "أ"}, {"name": "ب"}]})
    payload, _ = render(doc, mctx)
    assert paragraphs_of(payload) == ["البائع: أحمد", "- أ", "- ب"]


def test_if_false_uses_else_branch():
    doc = make_docx(paragraph("${if:x=1}"), paragraph("نعم"), paragraph("${else}"),
                    paragraph("لا"), paragraph("${/if}"))
    payload, _ = render(doc, MergeContext(values={"x": "2"}))
    assert paragraphs_of(payload) == ["لا"]


def test_stray_control_marker_is_error():
    doc = make_docx(paragraph("نص"), paragraph("${titre}"))
    _, report = render(doc, ctx(), [{"title": "t", "body": "b"}])
    assert any(d.code == "STRAY_CONTROL" for d in report.errors)


# ------------------------------------------------------------------ literal library
def test_templates_are_normalised_when_tokens_are_split():
    doc = make_docx(paragraph("${off", "ice_name} و ${ty", "pe_acte}"))
    fixed, findings = normalize_template(doc)
    assert findings and findings[0]["split_tokens"] == 2
    assert paragraphs_of(fixed) == ["${office_name} و ${type_acte}"]


@pytest.mark.parametrize("key", library.EXTRACTED_KEYS)
def test_every_extracted_template_renders_without_leftover_tokens(key):
    """No template in the library may survive rendering with a live token."""
    raw = (ROOT / "assets" / "templates" / "source" / f"{key}.docx").read_bytes()
    inventory = template_tokens(raw)
    # every token of the template is filled with an inert dummy value: the test
    # proves the *engine* leaves no live token behind, not that the data is real
    values = {name: "قيمة" for name in inventory["names"]}
    mctx = MergeContext(values=values, lists={"parties": [{"name": "أ"}]})
    payload, report = render(raw, mctx, [{"title": "بند", "body": "نص البند"}])
    assert report.unresolved == [], report.unresolved
    leftover = template_tokens(payload)["tokens"]
    assert leftover == [], leftover
