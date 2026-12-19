"""Arabic number/date → words.

The As-Is system exposes ten+ "…2lettre…" tokens plus a standalone converter
tool, which shows that writing amounts and dates in words is a legal
requirement of the Algerian notarial act, not a cosmetic feature.

The exact wording of the reference implementation is **not documented**, so the
output here is marked *inferred* (see docs/ADR/ADR-004-token-engine.md and the
study's "مستنتج/غامض" scale). Tests pin the current wording; changing it is a
deliberate, versioned decision.
"""
from __future__ import annotations

from datetime import date

ONES = ["صفر", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
TEENS = {10: "عشرة", 11: "أحد عشر", 12: "اثنا عشر", 13: "ثلاثة عشر", 14: "أربعة عشر",
         15: "خمسة عشر", 16: "ستة عشر", 17: "سبعة عشر", 18: "ثمانية عشر", 19: "تسعة عشر"}
TENS = {20: "عشرون", 30: "ثلاثون", 40: "أربعون", 50: "خمسون",
        60: "ستون", 70: "سبعون", 80: "ثمانون", 90: "تسعون"}
HUNDREDS = {100: "مائة", 200: "مائتان", 300: "ثلاثمائة", 400: "أربعمائة",
            500: "خمسمائة", 600: "ستمائة", 700: "سبعمائة", 800: "ثمانمائة", 900: "تسعمائة"}

MONTHS = ["جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان",
          "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

DAYS_ORDINAL = {
    1: "الأول", 2: "الثاني", 3: "الثالث", 4: "الرابع", 5: "الخامس", 6: "السادس",
    7: "السابع", 8: "الثامن", 9: "التاسع", 10: "العاشر", 11: "الحادي عشر",
    12: "الثاني عشر", 13: "الثالث عشر", 14: "الرابع عشر", 15: "الخامس عشر",
    16: "السادس عشر", 17: "السابع عشر", 18: "الثامن عشر", 19: "التاسع عشر",
    20: "العشرون", 21: "الحادي والعشرون", 22: "الثاني والعشرون", 23: "الثالث والعشرون",
    24: "الرابع والعشرون", 25: "الخامس والعشرون", 26: "السادس والعشرون",
    27: "السابع والعشرون", 28: "الثامن والعشرون", 29: "التاسع والعشرون",
    30: "الثلاثون", 31: "الحادي والثلاثون",
}


def _under_1000(n: int) -> str:
    """Number to Arabic words for 1..999."""
    parts: list[str] = []
    hundreds = (n // 100) * 100
    if hundreds:
        parts.append(HUNDREDS[hundreds])
    rest = n % 100
    if rest:
        if rest in TEENS:
            parts.append(TEENS[rest])
        else:
            unit = rest % 10
            tens = (rest // 10) * 10
            words = []
            if unit:
                words.append(ONES[unit])
            if tens:
                words.append(TENS[tens])
            parts.append(" و".join(words) if len(words) > 1 else words[0])
    return " و".join(parts)


def number_to_words(n: int) -> str:
    """0..999_999_999 to Arabic words (masculine, simplified grammar)."""
    n = int(n)
    if n < 0:
        return "سالب " + number_to_words(-n)
    if n == 0:
        return ONES[0]
    if n < 1000:
        return _under_1000(n)

    chunks: list[str] = []
    millions, remainder = divmod(n, 1_000_000)
    thousands, units = divmod(remainder, 1000)

    if millions:
        if millions == 1:
            chunks.append("مليون")
        elif millions == 2:
            chunks.append("مليونان")
        elif 3 <= millions <= 10:
            chunks.append(_under_1000(millions) + " ملايين")
        else:
            chunks.append(_under_1000(millions) + " مليون")
    if thousands:
        if thousands == 1:
            chunks.append("ألف")
        elif thousands == 2:
            chunks.append("ألفان")
        elif 3 <= thousands <= 10:
            chunks.append(_under_1000(thousands) + " آلاف")
        else:
            chunks.append(_under_1000(thousands) + " ألف")
    if units:
        chunks.append(_under_1000(units))
    return " و".join(chunks)


def amount_to_words(value: float, currency: str = "دينار جزائري",
                    with_numbers: bool = False) -> str:
    """Amount in words, e.g. ``فقط مليون وستمائة ألف دينار جزائري``."""
    dinars = int(round(float(value)))
    text = f"فقط {number_to_words(dinars)} {currency}"
    if with_numbers:
        text += f" ({_fmt_amount(value)} {currency})"
    return text


def _fmt_amount(value: float) -> str:
    """1,600,000.00 → ``1,600,000`` (Arabic thousand separator per office settings)."""
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def date_to_words(value: date | str, day_ordinal: bool = True) -> str:
    """``2026-12-18`` → ``الثامن عشر من شهر ديسمبر سنة ألفان وستة وعشرون``."""
    d = _as_date(value)
    day = DAYS_ORDINAL[d.day] if day_ordinal else number_to_words(d.day)
    year_words = number_to_words(d.year)
    return f"{day} من شهر {MONTHS[d.month - 1]} سنة {year_words}"


def year_to_words(value: date | str) -> str:
    return number_to_words(_as_date(value).year)


def day_month_to_words(value: date | str) -> str:
    d = _as_date(value)
    return f"{DAYS_ORDINAL[d.day]} من شهر {MONTHS[d.month - 1]}"


def day_month_year_with_digits(value: date | str) -> str:
    """``الثامن عشر من شهر ديسمبر سنة ألفان وستة وعشرون (2026-12-18)``."""
    d = _as_date(value)
    return f"{date_to_words(d)} ({d.isoformat()})"


def _as_date(value: date | str) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])
