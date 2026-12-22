"""Python-owned clause segmentation for the editor UI (ARCHITECTURE-BOUNDARIES).

The web UI renders ``segments`` verbatim; these tests pin the Python-side
parsing (variable chips, filters, tafqeet kinds) so no second parser is
ever needed in JavaScript.
"""
from __future__ import annotations

from ce import authoring, tokens


def test_tafqeet_kind_mapping_is_python_owned() -> None:
    assert tokens.tafqeet_kind_for_filter("letters") == "amount"
    assert tokens.tafqeet_kind_for_filter("amount_letters=gen") == "amount"
    assert tokens.tafqeet_kind_for_filter("amount_words_with_digits") == "amount"
    assert tokens.tafqeet_kind_for_filter("date_ar") == "date"
    assert tokens.tafqeet_kind_for_filter("date_words_with_digits=nom") == "date"
    assert tokens.tafqeet_kind_for_filter("year_letters") == "year"
    assert tokens.tafqeet_kind_for_filter("area") == "area"
    assert tokens.tafqeet_kind_for_filter("area_words_with_digits") == "area"
    assert tokens.tafqeet_kind_for_filter("number_letters") == "number"
    assert tokens.tafqeet_kind_for_filter("int") == ""
    assert tokens.tafqeet_kind_for_filter("") == ""


def test_body_segments_classify_variables_and_filters() -> None:
    body = (
        "باع [الطرف الأول] العقار بمبلغ "
        "[المبلغ|amount_letters] و[المساحة|area] في "
        "**تاريخ لاحق** ووسم [وسم:شخص] بتاريخ [التاريخ|date_ar]"
    )
    segments = authoring.body_segments(body, {"المبلغ": "1000", "التاريخ": "2026-03-04"})
    kinds = [(s["type"], s.get("name") or s.get("text") or "") for s in segments]
    assert kinds[0] == ("text", "باع ")
    var_by_name = {s["name"]: s for s in segments if s["type"] == "variable"}
    assert var_by_name["المبلغ"]["tafqeet_kind"] == "amount"
    assert var_by_name["المبلغ"]["filters"] == ["amount_letters"]
    assert var_by_name["المبلغ"]["value"] == "1000"
    assert var_by_name["المبلغ"]["filled"] is True
    assert var_by_name["المساحة"]["tafqeet_kind"] == "area"
    assert var_by_name["المساحة"]["filled"] is False
    assert var_by_name["التاريخ"]["tafqeet_kind"] == "date"
    assert {s["type"] for s in segments} == {"text", "variable", "strong", "ref"}
    strong = next(s for s in segments if s["type"] == "strong")
    assert strong["text"] == "تاريخ لاحق"
    ref = next(s for s in segments if s["type"] == "ref")
    assert ref["text"] == "وسم:شخص"


def test_depot_view_clauses_carry_python_segments(demo) -> None:
    engine, depot_id, _acte = demo
    engine.start_draft(
        depot_id,
        markdown="# الثمن\nالمبلغ [الثمن] وبالحروف [الثمن|amount_letters].",
    )
    engine.set_variable(depot_id, "الثمن", "1000")
    view = engine.depot_view(depot_id)
    assert view["clauses"], "demo draft must expose clauses"
    for clause in view["clauses"]:
        assert clause["segments"], "every clause must carry Python segments"
        for seg in clause["segments"]:
            assert seg["type"] in {"text", "strong", "ref", "variable"}
            if seg["type"] == "variable":
                assert set(seg) >= {"name", "raw", "filters", "tafqeet_kind", "value", "filled"}
