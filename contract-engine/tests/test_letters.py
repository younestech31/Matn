"""Arabic numbers/dates in words (flagged «مستنتج» in the study: wording not documented)."""
from ce import letters


def test_numbers():
    assert letters.number_to_words(0) == "صفر"
    assert letters.number_to_words(7) == "سبعة"
    assert letters.number_to_words(2026).startswith("ألفان")
    assert "مليون" in letters.number_to_words(2_000_000)


def test_amount_with_digits():
    out = letters.amount_to_words(2_000_000, with_numbers=True)
    assert "مليون" in out and "2" in out


def test_date_parts():
    assert letters.year_to_words("2026-03-04").startswith("ألفان")
    assert "مارس" in letters.day_month_to_words("2026-03-04")
    assert letters.date_to_words("2026-03-04").startswith("الرابع")
