"""Persons / vehicles registry → entity tags.

Implements variable type ③ of the study: the same ``[…]`` syntax, but resolved
automatically from the registry instead of being typed by the user.

The tag vocabulary is the one exposed by the reference system
(«نمذجة فقرة الأطراف», evidence E17):

    [تشريف] [اللقب] [الاسم] [إبن] [الابن] [الام] [المزداد] [تاريخ] [مكان]
    [الوطني_حامل] [الهوية] [الهوية_مفصلة] [الاصدار] [الاصدار_مفصل] [مهنة]
    [جنسية] [جنسية_كاملة] [القاطن] [العنوان]
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import letters

NATURAL_TAGS = [
    "تشريف", "اللقب", "الاسم", "إبن", "الابن", "الام", "المزداد", "تاريخ", "مكان",
    "الوطني_حامل", "الهوية", "الهوية_مفصلة", "الاصدار", "الاصدار_مفصل", "مهنة",
    "جنسية", "جنسية_كاملة", "القاطن", "العنوان", "اللاتينية",
]
LEGAL_TAGS = [
    "الشكل", "الشكل_مختصر", "التسمية", "التسمية_فر", "المدة", "المقر", "رأس_المال",
    "رأس_المال_رقم", "السجل_مركز", "السجل_تاريخ", "السجل_رقم", "التعريف_الجبائي",
    "المادة", "التعريف_الاحصائي", "الأنشطة_الاقتصادية",
]
VEHICLE_TAGS = [
    "رقم_التسجيل", "النوع", "الصنف", "الطراز", "الرقم_التسلسلي", "الحمولة_المقيدة",
    "عدد_المقاعد", "القوة", "الطاقة", "الهيكل", "سنة_اول_استعمال",
]

#: default paragraph models used when the office has not customised them
DEFAULT_NATURAL_TEMPLATE = (
    "السيد [تشريف] [الاسم] [اللقب] ابن [إبن] و [الام]، المزداد بتاريخ [تاريخ] "
    "بـ[مكان]، الحامل لبطاقة التعريف الوطنية رقم [الهوية]، مهنته [مهنة]، "
    "الجنسية [جنسية]، القاطن بـ[العنوان]"
)
DEFAULT_LEGAL_TEMPLATE = (
    "الشركة المسماة [التسمية]، [الشكل]، مقرها [المقر]، رأسمالها [رأس_المال] "
    "المقيد بالسجل التجاري تحت رقم [السجل_رقم] بتاريخ [السجل_تاريخ]، "
    "الرقم الجبائي [التعريف_الجبائي]"
)


@dataclass
class Person:
    id: int
    kind: str = "natural"
    first_name: str = ""
    last_name: str = ""
    father_name: str = ""
    mother_name: str = ""
    birth_date: str = ""
    birth_place: str = ""
    id_number: str = ""
    id_issued_at: str = ""
    job: str = ""
    nationality: str = "جزائرية"
    address: str = ""
    legal_form: str = ""
    legal_name: str = ""
    legal_address: str = ""
    rc_number: str = ""
    rc_date: str = ""
    nif: str = ""
    capital: float = 0.0
    nae: str = ""
    extra: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ tags
    def tags(self) -> dict[str, str]:
        if self.kind == "legal":
            return {
                "الشكل": self.legal_form,
                "الشكل_مختصر": self.legal_form,
                "التسمية": self.legal_name,
                "التسمية_فر": self.legal_name,
                "المقر": self.legal_address,
                "رأس_المال": letters.amount_to_words(self.capital, with_numbers=True),
                "رأس_المال_رقم": f"{self.capital:,.2f}",
                "السجل_رقم": self.rc_number,
                "السجل_تاريخ": self.rc_date,
                "التعريف_الجبائي": self.nif,
                "الأنشطة_الاقتصادية": self.nae,
                "السجل_مركز": "",
                "المادة": "",
                "التعريف_الاحصائي": "",
                "المدة": "",
            }
        birth_words = (letters.date_to_words(self.birth_date, with_numbers=True)
                       if self.birth_date else "")
        return {
            "تشريف": "السيد" if self.first_name else "",
            "اللقب": self.last_name,
            "الاسم": self.first_name,
            "إبن": self.father_name,
            "الابن": self.father_name,
            "الام": self.mother_name,
            "المزداد": birth_words,
            "تاريخ": self.birth_date,
            "مكان": self.birth_place,
            "الوطني_حامل": "الحامل لبطاقة التعريف الوطنية",
            "الهوية": self.id_number,
            "الهوية_مفصلة": f"بطاقة التعريف الوطنية رقم {self.id_number}",
            "الاصدار": self.id_issued_at,
            "الاصدار_مفصل": f"الصادرة بتاريخ {self.id_issued_at}" if self.id_issued_at else "",
            "مهنة": self.job,
            "جنسية": self.nationality,
            "جنسية_كاملة": f"الجنسية {self.nationality}",
            "القاطن": "القاطن بـ",
            "العنوان": self.address,
            "اللاتينية": _latin(self.first_name, self.last_name),
        }

    def paragraph(self, template: str | None = None) -> str:
        """Render the party paragraph model with this person's tags."""
        tpl = template or (DEFAULT_LEGAL_TEMPLATE if self.kind == "legal"
                           else DEFAULT_NATURAL_TEMPLATE)
        tags = self.tags()
        out = tpl
        for name, value in tags.items():
            out = out.replace(f"[{name}]", value)
        return " ".join(out.split())


def _latin(first: str, last: str) -> str:
    return f"{first} {last}".strip()


def from_row(row: dict) -> Person:
    known = {k: row.get(k, "") for k in Person.__dataclass_fields__ if k in row}
    return Person(**known)  # type: ignore[arg-type]


def entity_tags(person: Person, prefix: str = "") -> dict[str, str]:
    """Tags exposed to the merge context, optionally namespaced (``party1.``)."""
    tags = person.tags()
    if not prefix:
        return tags
    return {f"{prefix}{k}": v for k, v in tags.items()}
