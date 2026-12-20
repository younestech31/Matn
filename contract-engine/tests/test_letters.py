"""Arabic numbers/dates in words (flagged «مستنتج» in the study: wording not documented)."""
from ce import letters


def test_numbers():
    assert letters.number_to_words(0) == "صفر"
    assert letters.number_to_words(7) == "سبعة"
    assert letters.number_to_words(2026).startswith("ألفان")
    assert "مليون" in letters.number_to_words(2_000_000)


def test_amount_with_digits():
    out = letters.amount_to_words(2_000_000, with_numbers=True)
    assert out == "مليونان دينار جزائري (2,000,000 دج)"
    expected = ("خمسة آلاف وثمانمائة وثمانية وثمانون دينار جزائري "
                "وأربعة وستون سنتيم (5,888.64 دج)")
    assert letters.amount_to_words("5888.64", with_numbers=True) == expected
    assert letters.amount_to_words("1", currency="يورو", with_numbers=True) == "واحد يورو (1 يورو)"


def test_date_parts():
    assert letters.year_to_words("2026-03-04").startswith("ألفان")
    assert "مارس" in letters.day_month_to_words("2026-03-04")
    assert letters.date_to_words("2026-03-04") == "الرابع مارس عام ألفان وستة وعشرون"
    assert letters.date_to_words("2026-03-04", with_numbers=True) == "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)"
    assert letters.date_to_words("04/03/2026", with_numbers=True) == "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)"
    assert letters.date_to_words("٢٠٢٦/٠٣/٠٤", with_numbers=True) == "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)"
    assert letters.year_to_words("2026-03-04", with_numbers=True) == "ألفان وستة وعشرون (2026)"
    assert letters.number_to_words(125, with_numbers=True) == "مائة وخمسة وعشرون (125)"
    assert letters.date_to_words("1998-12-12") == "الثاني عشر ديسمبر عام ألف وتسعمائة وثمانية وتسعون"
    assert letters.date_to_words("2026-12-22", grammatical_case="gen") == "الثاني والعشرين ديسمبر عام ألفين وستة وعشرين"
    assert letters.day_month_to_words("2026-03-04") == "الرابع مارس"
    assert letters.area_to_words("132.46", "gen") == "مائة واثنين وثلاثين متر مربع وستة وأربعين ديسيمتر مربع"
    assert letters.area_to_words("132.46") == "مائة واثنان وثلاثون متر مربع وستة وأربعون ديسيمتر مربع"
    assert letters.area_to_words("0.01") == "ديسيمتر مربع واحد"
    assert letters.area_to_words("0.02", "gen") == "ديسيمترين مربعين"
    assert letters.area_to_words("2", "gen") == "مترين مربعين"
    assert letters.area_to_words("3") == "ثلاثة أمتار مربعة"
    assert letters.area_to_words("٠٫٥٠") == "خمسون ديسيمتر مربع"
    assert letters.area_to_words("132.46", with_numbers=True) == "مائة واثنان وثلاثون متر مربع وستة وأربعون ديسيمتر مربع (132.46 م²)"
    assert letters.area_to_words("2", "gen", with_numbers=True) == "مترين مربعين (2 م²)"
    assert letters.number_to_words(30, "gen") == "ثلاثين"
    assert letters.number_to_words(2212, "gen") == "ألفين ومائتين واثني عشر"
    assert letters.amount_to_words("2.02", grammatical_case="gen") == "دينارين جزائريين وسنتيمين"
    for invalid in ("-1", "1.001", "abc"):
        with pytest.raises(ValueError):
            letters.area_to_words(invalid)
    with pytest.raises(ValueError):
        letters.area_to_words("1", "invalid")

import pytest
from decimal import Decimal
from ce import authoring, arabic_linguist, tokens, editor_ops


@pytest.mark.parametrize("value,expected", [
    ("0", "صفر دينار جزائري"),
    ("1", "دينار جزائري واحد"),
    ("2", "ديناران جزائريان"),
    ("3", "ثلاثة دنانير جزائرية"),
    ("11", "أحد عشر دينار جزائري"),
    ("1000", "ألف دينار جزائري"),
    ("1000.01", "ألف دينار جزائري وسنتيم واحد"),
    ("1000.50", "ألف دينار جزائري وخمسون سنتيم"),
    ("1000.75", "ألف دينار جزائري وخمسة وسبعون سنتيم"),
    ("12500000.00", "اثنا عشر مليون وخمسمائة ألف دينار جزائري"),
    ("12500000.50", "اثنا عشر مليون وخمسمائة ألف دينار جزائري وخمسون سنتيم"),
    ("0.01", "سنتيم واحد"),
    ("0.50", "خمسون سنتيم"),
    ("1.01", "دينار جزائري واحد وسنتيم واحد"),
    ("1.50", "دينار جزائري واحد وخمسون سنتيم"),
    ("1000000000", "مليار دينار جزائري"),
    ("999999999999999.99", "تسعمائة وتسعة وتسعون تريليون وتسعمائة وتسعة وتسعون مليار وتسعمائة وتسعة وتسعون مليون وتسعمائة وتسعة وتسعون ألف وتسعمائة وتسعة وتسعون دينار جزائري وتسعة وتسعون سنتيم"),
])
def test_exact_money_words(value, expected):
    assert letters.amount_to_words(value) == expected


@pytest.mark.parametrize("value,expected", [
    ("1,5", "1.50"), ("2,000", "2000.00"),
    ("2.000.000,50", "2000000.50"), ("2,000,000.50", "2000000.50"),
    ("٢٬٠٠٠٬٠٠٠٫٥٠", "2000000.50"), ("۲٬۰۰۰٬۰۰۰٫۵۰", "2000000.50"),
    ("2\u00a0000\u202f000,50", "2000000.50"), ("1.5000", "1.50"),
])
def test_money_normalization(value, expected):
    assert letters.parse_amount(value) == Decimal(expected)
    assert authoring.parse_number(value) == Decimal(expected)
    assert arabic_linguist.tafqeet("amount", value).startswith(letters.amount_to_words(value))


@pytest.mark.parametrize("value", ["abc", "-1", "0.001", "1.2345", "1000000000000000", "1,2,3"])
def test_money_errors(value):
    with pytest.raises(ValueError):
        letters.amount_to_words(value)


def test_filter_and_authoring_share_one_variable():
    md = "# بند\n[الثمن] [الثمن|amount_letters] [الثمن|amount_words_with_digits] [الثمن]"
    parsed = authoring.parse(md)
    assert [(v.name, v.occurrences) for v in parsed.variables] == [("الثمن", 4)]
    result = authoring.preview_markdown(md, {"الثمن": "1.50"})
    assert result.count("1.50") == 2  # the two bare [الثمن] occurrences
    assert result.count("(1.5 دج)") == 2  # every tafqeet filter renders words + digits
    assert result.count("دينار جزائري واحد وخمسون سنتيم (1.5 دج)") == 2
    assert not authoring.unresolved_in(md, {"الثمن": "1.50"})
    assert tokens.apply_filter("1,5", "amount_letters") == "دينار جزائري واحد وخمسون سنتيم (1.5 دج)"
    assert tokens.apply_filter("1,5", "amount_letters") == tokens.apply_filter("1,5", "amount_words_with_digits")
    assert arabic_linguist.tafqeet("amount", "1,5").endswith("(1.5 دج)")

    renamed, count = editor_ops.rename_variable(md, "الثمن", "المبلغ")
    assert count == 4 and "[المبلغ|amount_letters]" in renamed
    assert len(editor_ops.variable_occurrences(renamed, "المبلغ")) == 4
    assert editor_ops.remove_variable(renamed, "المبلغ")[1] == 4
    assert editor_ops.evaluate_rule({"var": "الثمن", "op": "gt", "value": "1,4"}, {"الثمن": "1,5"})


@pytest.mark.parametrize("spec,value,expected", [
    ("letters", "1,5", "دينار جزائري واحد وخمسون سنتيم (1.5 دج)"),
    ("amount_letters", "1000.75", "ألف دينار جزائري وخمسة وسبعون سنتيم (1,000.75 دج)"),
    ("amount_words_with_digits", "2 000 000,00", "مليونان دينار جزائري (2,000,000 دج)"),
    ("date_letters", "1998-12-12", "الثاني عشر ديسمبر عام ألف وتسعمائة وثمانية وتسعون (1998-12-12)"),
    ("date_ar", "04/03/2026", "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)"),
    ("date_words_with_digits", "٢٠٢٦/١٢/٢٢", "الثاني والعشرون ديسمبر عام ألفان وستة وعشرون (2026-12-22)"),
    ("year_letters", "2026-03-04", "ألفان وستة وعشرون (2026)"),
    ("area_letters", "132.46", "مائة واثنان وثلاثون متر مربع وستة وأربعون ديسيمتر مربع (132.46 م²)"),
    ("area_words_with_digits", "0.01", "ديسيمتر مربع واحد (0.01 م²)"),
    ("number_letters", "125", "مائة وخمسة وعشرون (125)"),
    ("number_words_with_digits", "1,250", "ألف ومائتان وخمسون (1,250)"),
])
def test_every_tafqeet_filter_in_body_has_words_and_digits(spec, value, expected):
    assert tokens.apply_filter(value, spec) == expected


def test_tafqeet_filter_case_and_invalid_values():
    assert tokens.apply_filter("2.02", "amount_letters=gen") == "دينارين جزائريين وسنتيمين (2.02 دج)"
    assert tokens.apply_filter("2", "area_letters=gen") == "مترين مربعين (2 م²)"
    for spec, value in (("amount_letters", "0.001"), ("date_letters", "abc"),
                        ("area_letters", "-1"), ("area_letters", "1.001"),
                        ("number_letters", "1.5"), ("year_letters", "2026-13-01")):
        with pytest.raises(ValueError):
            tokens.apply_filter(value, spec)


def test_body_rendering_always_uses_words_with_digits():
    md = ("# بند\nالمبلغ [الثمن|amount_letters] بتاريخ [التاريخ|date_letters] "
          "بمساحة [المساحة|area_letters] وعدد [العدد|number_letters] وخامس [الثمن|amount_letters=gen].")
    out = authoring.preview_markdown(md, {
        "الثمن": "1,5", "التاريخ": "04/03/2026", "المساحة": "132.46", "العدد": "125",
    })
    assert "دينار جزائري واحد وخمسون سنتيم (1.5 دج)" in out
    assert "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)" in out
    assert "مائة واثنان وثلاثون متر مربع وستة وأربعون ديسيمتر مربع (132.46 م²)" in out
    assert "مائة وخمسة وعشرون (125)" in out
    assert out.count("(1.5 دج)") == 2
