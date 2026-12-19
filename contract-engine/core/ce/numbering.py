"""Numbering engine (REQ-NUM-01).

Reproduces the reference patterns documented in evidence E17:

    {num}/{year}                    980/2026
    {num}/{letters}/{year}          980/ج م ص/2026
    {num} - {letters} - {year}      980 - ج م ص - 2026
    {year}/{letters}/{num}          2026/ج م ص/980
    custom                          any combination of the placeholders

plus zero padding, the "Bis" (duplicate) form and the
"منع تكرار الفهرس" guard.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS = {
    "standard": "{num}/{year}",
    "triple": "{num}/{letters}/{year}",
    "dashed": "{num} - {letters} - {year}",
    "reversed": "{year}/{letters}/{num}",
}
PLACEHOLDERS = {"num", "year", "letters", "letters_fr"}
BIS_SUFFIX = " مكرر"


class NumberingError(ValueError):
    pass


@dataclass
class Numbering:
    pattern: str = PATTERNS["standard"]
    pad: int = 0
    letters_ar: str = ""
    letters_fr: str = ""
    allow_duplicate: bool = False

    def validate(self) -> None:
        found = set(re.findall(r"\{(\w+)\}", self.pattern))
        unknown = found - PLACEHOLDERS
        if unknown:
            raise NumberingError(f"unknown placeholders: {sorted(unknown)}")
        if "num" not in found:
            raise NumberingError("pattern must contain {num}")
        if self.pad < 0 or self.pad > 6:
            raise NumberingError("pad must be within 0..6")

    def format(self, num: int, year: int, bis: int = 0, french: bool = False) -> str:
        self.validate()
        letters = self.letters_fr if french else self.letters_ar
        number = str(num).zfill(self.pad) if self.pad else str(num)
        text = self.pattern.format(num=number, year=year, letters=letters,
                                   letters_fr=self.letters_fr or letters)
        text = re.sub(r"\s{2,}", " ", text).strip()
        if bis:
            # "764 مكرر/2026" — the suffix is attached to the number part only
            text = text.replace(number, f"{number}{BIS_SUFFIX}", 1)
        return text

    def preview(self, num: int, year: int) -> dict:
        return {
            "ar": self.format(num, year),
            "fr": self.format(num, year, french=True),
            "bis": self.format(num, year, bis=1),
        }


def next_number(exists) -> int:
    """``exists(year, num, bis)`` callable → next free yearly number."""
    num = 1
    while exists(num):
        num += 1
    return num


def assign(repo_exists, year: int, number: Numbering, requested: int | None = None,
           bis: int = 0) -> tuple[int, int]:
    """Return (num, bis) honouring the duplicate policy (REQ-NUM-01)."""
    if requested is None:
        num = next_number(lambda n: repo_exists(year, n, 0))
        return num, 0
    if repo_exists(year, requested, bis):
        if not number.allow_duplicate:
            raise NumberingError(
                f"الفهرس {number.format(requested, year, bis)} مستعمل — "
                "منع التكرار مفعّل")
        # duplicate allowed → return the next free Bis level
        level = 0
        while repo_exists(year, requested, level):
            level += 1
        return requested, level
    return requested, bis
