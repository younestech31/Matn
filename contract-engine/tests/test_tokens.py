"""Token layer: 4 syntaxes, filters, aliases, entity tags, diagnostics (REQ-VAR-02)."""
import pytest

from ce.tokens import MergeContext, scan


def test_scan_all_four_syntaxes():
    text = "A ${office_name} B {$x} C {num_acte} D [المشتري] E ${/block}"
    rep = scan(text)
    syntaxes = {t.syntax for t in rep.tokens}
    assert {"primary", "legacy_brace", "brace", "bracket"} <= syntaxes
    # the control token is scanned but flagged, never treated as a variable
    assert [t.name for t in rep.tokens if not t.is_control] == [
        "office_name", "x", "num_acte", "المشتري"]
    assert rep.tokens[-1].is_control


def test_filters_are_parsed():
    rep = scan("${total|money} et ${total|letters}")
    assert rep.tokens[0].filters == ["money"]
    assert rep.tokens[1].filters == ["letters"]


def test_resolution_order_context_alias_variable_entity_default():
    ctx = MergeContext(
        values={"office_name": "مكتب أ", "num_acte": "12/2026"},
        variables={"المشتري": "سعاد"},
        entity_tags={"party1.اللقب": "الاختبار"},
        aliases={"num_acte": "رقم_العقد"},
    )
    assert ctx.resolve(scan("${office_name}").tokens[0]).source == "context"
    assert ctx.resolve(scan("[المشتري]").tokens[0]).value == "سعاد"
    assert ctx.resolve(scan("[party1.اللقب]").tokens[0]).source == "entity"
    alias_res = ctx.resolve(scan("${رقم_العقد}").tokens[0])
    assert alias_res.source == "alias" and alias_res.value == "12/2026"
    res = ctx.resolve(scan("${motif|default=بدون}").tokens[0])
    assert res.value == "بدون" and res.source == "default"


def test_unresolved_is_reported_per_symbol():
    ctx = MergeContext()
    rep = scan("${a} ${b} ${a}")
    res = [ctx.resolve(t) for t in rep.tokens]
    assert all(r.source == "unresolved" for r in res)


def test_arabic_and_latin_names_coexist():
    ctx = MergeContext(values={"office_name": "مكتب", "office_name_fr": "Etude"})
    assert ctx.resolve(scan("${office_name}").tokens[0]).value == "مكتب"
    assert ctx.resolve(scan("${office_name_fr}").tokens[0]).value == "Etude"
