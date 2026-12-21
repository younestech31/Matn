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

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re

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


def _under_1000(n: int, grammatical_case: str = "nom") -> str:
    """Number to Arabic words for 1..999."""
    parts: list[str] = []
    hundreds = (n // 100) * 100
    if hundreds:
        parts.append("مائتين" if hundreds == 200 and grammatical_case == "gen" else HUNDREDS[hundreds])
    rest = n % 100
    if rest:
        if rest in TEENS:
            parts.append("اثني عشر" if rest == 12 and grammatical_case == "gen" else TEENS[rest])
        else:
            unit = rest % 10
            tens = (rest // 10) * 10
            words = []
            if unit:
                words.append("اثنين" if unit == 2 and grammatical_case == "gen" else ONES[unit])
            if tens:
                words.append(TENS[tens][:-2] + "ين" if grammatical_case == "gen" else TENS[tens])
            parts.append(" و".join(words) if len(words) > 1 else words[0])
    return " و".join(parts)


MAX_NUMBER = 999_999_999_999_999
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def parse_decimal(value) -> Decimal:
    """Read localized numeric input using the project's separator conventions."""
    text = re.sub(r"\s+", "", str(value).translate(_DIGITS))
    # Preserve the unambiguous Arabic decimal separator during classification.
    text = text.replace("٬", ",").replace("٫", ".")
    if not re.fullmatch(r"[+-]?[0-9][0-9.,]*", text):
        raise ValueError("ليست قيمة رقمية صالحة")
    sign = ""
    if text[0] in "+-":
        sign, text = text[0], text[1:]
    if "," in text and "." in text:
        dec = "," if text.rfind(",") > text.rfind(".") else "."
        group = "." if dec == "," else ","
        integer, fraction = text.rsplit(dec, 1)
        groups = integer.split(group)
        if (dec in integer or not fraction.isdigit() or not groups[0].isdigit()
                or not 1 <= len(groups[0]) <= 3
                or any(len(g) != 3 or not g.isdigit() for g in groups[1:])):
            raise ValueError("فواصل الرقم غير صالحة")
        text = "".join(groups) + "." + fraction
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and 0 < len(parts[1]) <= 2 and all(p.isdigit() for p in parts):
            text = ".".join(parts)
        elif (parts[0].isdigit() and 1 <= len(parts[0]) <= 3 and
              all(len(p) == 3 and p.isdigit() for p in parts[1:])):
            text = "".join(parts)
        else:
            raise ValueError("فواصل الرقم غير صالحة")
    elif text.count(".") > 1:
        parts = text.split(".")
        if not (parts[0].isdigit() and 1 <= len(parts[0]) <= 3 and
                all(len(p) == 3 and p.isdigit() for p in parts[1:])):
            raise ValueError("فواصل الرقم غير صالحة")
        text = "".join(parts)
    try:
        return Decimal(sign + text)
    except InvalidOperation as exc:
        raise ValueError("ليست قيمة رقمية صالحة") from exc


def parse_amount(value) -> Decimal:
    number = parse_decimal(value)
    if number < 0:
        raise ValueError("المبلغ لا يكون سالبًا")
    if number > Decimal(MAX_NUMBER) + Decimal("0.99"):
        raise ValueError("المبلغ يتجاوز الحد المدعوم للتفقيط")
    if number != number.quantize(Decimal("0.01")):
        raise ValueError("المبلغ يتجاوز خانتين عشريتين")
    return number.quantize(Decimal("0.01"))


def number_to_words(n: int, grammatical_case: str = "nom", with_numbers: bool = False) -> str:
    """Arabic cardinal numbers, through 999 trillion.

    ``with_numbers`` appends the digits in parentheses (``مائة وخمسة وعشرون (125)``).
    """
    if grammatical_case not in {"nom", "gen"}:
        raise ValueError("حالة الإعراب غير مدعومة")
    original = int(n)
    if abs(original) > MAX_NUMBER:
        raise ValueError("العدد يتجاوز الحد المدعوم للتفقيط")
    if original < 0:
        text = "سالب " + number_to_words(-original, grammatical_case)
    elif not original:
        text = "صفر"
    else:
        rest = original
        chunks = []
        for scale, singular, dual, plural in (
            (10**12, "تريليون", "تريليونان", "تريليونات"),
            (10**9, "مليار", "ملياران", "مليارات"),
            (10**6, "مليون", "مليونان", "ملايين"),
            (1000, "ألف", "ألفان", "آلاف"),
        ):
            count, rest = divmod(rest, scale)
            if count == 1:
                chunks.append(singular)
            elif count == 2:
                chunks.append(dual[:-2] + "ين" if grammatical_case == "gen" else dual)
            elif count:
                chunks.append(_under_1000(count, grammatical_case) + " " + (plural if count <= 10 else singular))
        if rest:
            chunks.append(_under_1000(rest, grammatical_case))
        text = " و".join(chunks)
    if with_numbers:
        text += f" ({original:,})"
    return text


def _currency_part(n: int, singular: str, dual: str, plural: str, grammatical_case: str = "nom", dual_gen: str | None = None) -> str:
    if n == 1:
        return singular + " واحد"
    if n == 2:
        return dual_gen if grammatical_case == "gen" and dual_gen else dual
    return number_to_words(n, grammatical_case) + " " + (plural if 3 <= n <= 10 else singular)


def amount_to_words(value, currency: str = "دينار جزائري", with_numbers: bool = False,
                    grammatical_case: str = "nom") -> str:
    if grammatical_case not in {"nom", "gen"}:
        raise ValueError("حالة الإعراب غير مدعومة")
    amount = parse_amount(value)
    dinars = int(amount)
    cents = int((amount - dinars) * 100)
    if currency == "دينار جزائري":
        main = _currency_part(dinars, "دينار جزائري", "ديناران جزائريان", "دنانير جزائرية", grammatical_case, "دينارين جزائريين")
    else:
        # Preserve the historical customization API; grammatical forms require
        # explicit currency rules and are not inferred for unknown currencies.
        main = number_to_words(dinars, grammatical_case) + " " + currency
    parts = [main] if dinars or not cents else []
    if cents:
        parts.append(_currency_part(cents, "سنتيم", "سنتيمان", "سنتيمات", grammatical_case, "سنتيمين"))
    text = " و".join(parts)
    if with_numbers:
        currency_label = "دج" if currency == "دينار جزائري" else currency
        text += f" ({_fmt_amount(amount)} {currency_label})"
    return text



def area_to_words(value, grammatical_case: str = "nom", with_numbers: bool = False) -> str:
    """Square metres with hundredths expressed as square decimetres (1 m² = 100 dm²).

    ``with_numbers`` appends the digits in parentheses (``(132.46 م²)``).
    """
    if grammatical_case not in {"nom", "gen"}:
        raise ValueError("حالة الإعراب غير مدعومة")
    try:
        area = parse_amount(value)
    except ValueError as exc:
        raise ValueError(str(exc).replace("المبلغ", "المساحة")) from exc
    metres = int(area)
    decimetres = int((area - metres) * 100)
    parts = []
    if metres or not decimetres:
        parts.append(_currency_part(metres, "متر مربع", "متران مربعان", "أمتار مربعة",
                                    grammatical_case, "مترين مربعين"))
    if decimetres:
        parts.append(_currency_part(decimetres, "ديسيمتر مربع", "ديسيمتران مربعان", "ديسيمترات مربعة",
                                    grammatical_case, "ديسيمترين مربعين"))
    text = " و".join(parts)
    if with_numbers:
        text += f" ({_fmt_area(area)} م²)"
    return text

def _fmt_amount(value) -> str:
    return f"{parse_amount(value):,.2f}".rstrip("0").rstrip(".")


def _fmt_area(value) -> str:
    return _fmt_amount(value)


def date_to_words(value: date | str, day_ordinal: bool = True, grammatical_case: str = "nom",
                  with_numbers: bool = False) -> str:
    """``2026-12-18`` → ``الثامن عشر ديسمبر عام ألفان وستة وعشرون``.

    ``with_numbers`` appends the ISO date in parentheses
    (``الثامن عشر ديسمبر عام ألفان وستة وعشرون (2026-12-18)``).
    """
    d = _as_date(value)
    if grammatical_case not in {"nom", "gen"}:
        raise ValueError("حالة الإعراب غير مدعومة")
    day = DAYS_ORDINAL[d.day] if day_ordinal else number_to_words(d.day, grammatical_case)
    if day_ordinal and grammatical_case == "gen":
        for nominative, genitive in (("العشرون", "العشرين"), ("الثلاثون", "الثلاثين")):
            day = day.replace(nominative, genitive)
    year_words = number_to_words(d.year, grammatical_case)
    text = f"{day} {MONTHS[d.month - 1]} عام {year_words}"
    if with_numbers:
        text += f" ({d.isoformat()})"
    return text


def year_to_words(value: date | str, with_numbers: bool = False) -> str:
    d = _as_date(value)
    text = number_to_words(d.year)
    if with_numbers:
        text += f" ({d.year})"
    return text


def day_month_to_words(value: date | str) -> str:
    d = _as_date(value)
    return f"{DAYS_ORDINAL[d.day]} {MONTHS[d.month - 1]}"


def day_month_year_with_digits(value: date | str) -> str:
    """``الثامن عشر ديسمبر عام ألفان وستة وعشرون (2026-12-18)``."""
    d = _as_date(value)
    return f"{date_to_words(d)} ({d.isoformat()})"


def _as_date(value: date | str) -> date:
    if isinstance(value, date):
        return value
    text = re.sub(r"\s+", "", normalize_digits(str(value)))
    if len(text) > 10 and text[10] in "T ":
        text = text[:10]  # ISO timestamp → date part
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("تاريخ غير صالح — استعمل YYYY-MM-DD أو DD/MM/YYYY")


def normalize_digits(text: str) -> str:
    """Arabic-Indic / Persian digits → Western digits (for numeric parsing)."""
    return str(text).translate(_DIGITS)


# --------------------------------------------------------------------------- #
# Arabic feminine ordinal pagination (الصفحة الأولى / الثانية / الحادية عشرة…)
# --------------------------------------------------------------------------- #
_FEM_ORD_UNITS = {
    1: "الأولى",
    2: "الثانية",
    3: "الثالثة",
    4: "الرابعة",
    5: "الخامسة",
    6: "السادسة",
    7: "السابعة",
    8: "الثامنة",
    9: "التاسعة",
}

_FEM_ORD_UNITS_COMPOUND = {
    1: "الحادية",
    2: "الثانية",
    3: "الثالثة",
    4: "الرابعة",
    5: "الخامسة",
    6: "السادسة",
    7: "السابعة",
    8: "الثامنة",
    9: "التاسعة",
}

_FEM_ORD_TENS = {
    20: "العشرون",
    30: "الثلاثون",
    40: "الأربعون",
    50: "الخمسون",
    60: "الستون",
    70: "السبعون",
    80: "الثمانون",
    90: "التسعون",
}

_FEM_ORD_HUNDREDS = {
    100: "المائة",
    200: "المائتان",
    300: "الثلاثمائة",
    400: "الأربعمائة",
    500: "الخمسمائة",
    600: "الستمائة",
    700: "السبعمائة",
    800: "الثمانمائة",
    900: "التسعمائة",
}


def page_ordinal_feminine(number: int, *, max_supported: int = 999) -> str:
    """Convert a 1-based page number to a Modern Standard Arabic feminine ordinal with «ال».

    Examples:
      1 -> الأولى, 2 -> الثانية, 10 -> العاشرة,
      11 -> الحادية عشرة, 12 -> الثانية عشرة, 13 -> الثالثة عشرة,
      20 -> العشرون, 21 -> الحادية والعشرون, 30 -> الثلاثون,
      100 -> المائة, 101 -> المائة والأولى, 111 -> المائة والحادية عشرة,
      200 -> المائتان, 999 -> التسعمائة والتاسعة والتسعون.
    """
    if not isinstance(number, int) or isinstance(number, bool):
        raise ValueError("رقم الصفحة يجب أن يكون عددًا صحيحًا موجبًا")
    if number < 1:
        raise ValueError("رقم الصفحة يجب أن يكون 1 على الأقل")
    limit = min(999, max(1, int(max_supported)))
    if number > limit:
        raise ValueError(f"رقم الصفحة {number} يتجاوز الحد المدعوم ({limit})")

    hundreds = (number // 100) * 100
    rest = number % 100
    parts: list[str] = []
    if hundreds:
        parts.append(_FEM_ORD_HUNDREDS[hundreds])
    if rest:
        if rest <= 9:
            parts.append(_FEM_ORD_UNITS[rest])
        elif rest == 10:
            parts.append("العاشرة")
        elif 11 <= rest <= 19:
            unit = rest - 10
            parts.append(f"{_FEM_ORD_UNITS_COMPOUND[unit]} عشرة")
        else:
            unit = rest % 10
            tens = (rest // 10) * 10
            if unit == 0:
                parts.append(_FEM_ORD_TENS[tens])
            else:
                parts.append(f"{_FEM_ORD_UNITS_COMPOUND[unit]} و{_FEM_ORD_TENS[tens]}")
    return " و".join(parts)


def format_page_label(current_page: int, total_pages: int) -> str:
    """Format the mandatory Matn Arabic pagination wording for ``(current_page, total_pages)``.

    - 1 page : «الصفحة الأولى والأخيرة»
    - Page < N: «الصفحة <ordinal> ../..»
    - Page == N: «الصفحة <ordinal> والأخيرة»
    """
    if not isinstance(total_pages, int) or isinstance(total_pages, bool) or total_pages < 1:
        raise ValueError("إجمالي الصفحات يجب أن يكون عددًا صحيحًا موجبًا")
    if not isinstance(current_page, int) or isinstance(current_page, bool) or current_page < 1:
        raise ValueError("رقم الصفحة الحالية يجب أن يكون عددًا صحيحًا موجبًا")
    if current_page > total_pages:
        raise ValueError("رقم الصفحة الحالية لا يتجاوز إجمالي الصفحات")
    ordinal = page_ordinal_feminine(current_page) if current_page <= 999 else str(current_page)
    suffix = "والأخيرة" if current_page == total_pages else "../.."
    return f"الصفحة {ordinal} {suffix}"

