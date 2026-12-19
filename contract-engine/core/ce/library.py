"""Template library — 26 displayed document types, extracted literally.

Reconciliation of the "28 templates" figure:

The study's HTML document mentions **28** because it counted the page's section
headings. A row-by-row recount of the reference page (evidence E08) gives
**26 document types**, of which:

    17  have a downloadable DOCX that we could extract (our account only),
     1  has a declared path that returns 404  (`rendering/reference.docx`),
     8  are customisable in the UI but expose no static file at all.

That mismatch is not "fixed" by inventing templates: it is recorded in
docs/library-parity.md and ADR-006, and the registry keeps the true status of
every row. Extracted files are stored **byte-for-byte** (sha256 verified), and
their text is never rewritten.
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field
from typing import Iterable

from .db import sha256_hex, utcnow

MAIN = "الوثائق الرئيسية"
ADDITIONAL = "الوثائق الإضافية"
OTHERS = "باقي المستندات والوصولات"


@dataclass
class DocType:
    key: str
    label: str
    group: str
    reference_path: str | None = None
    doc_type: str = "acte"
    note: str = ""

    @property
    def downloadable(self) -> bool:
        return self.reference_path is not None


DOC_TYPES: list[DocType] = [
    # ---- main (7)
    DocType("acte", "أصل العقد", MAIN, "outputpdf/act_templates/acte.docx", "acte"),
    DocType("reference", "ملف العقد المرجعي", MAIN, "outputpdf/rendering/reference.docx",
            "reference", "المسار المعلن في المرجع يعيد 404 — موضع غامض في الدراسة (E25)"),
    DocType("copie_acte", "نسخة العقد", MAIN, "outputpdf/act_templates/copieActe.docx", "copie"),
    DocType("extrait", "المستخرج", MAIN, "outputpdf/act_templates/extrait.docx", "extrait"),
    DocType("attistation", "شهادة البيع", MAIN, "outputpdf/act_templates/attistation.docx",
            "attestation_vente"),
    DocType("publication", "إجراء الشهر", MAIN, "outputpdf/act_templates/publication.docx",
            "publication"),
    DocType("fiscale", "الوضعية الجبائية", MAIN, "outputpdf/act_templates/fiscale.docx", "fiscale"),
    # ---- additional (5)
    DocType("hypoth", "قيد الرهن", ADDITIONAL, "outputpdf/act_templates/hypoth.docx", "hypotheque"),
    DocType("boal", "BOAL", ADDITIONAL, "outputpdf/act_templates/BOAL.docx", "boal"),
    DocType("proces_verbal", "محضر إجتماع", ADDITIONAL, None, "proces_verbal",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("avis_mariage", "إخطار بالزواج", ADDITIONAL, None, "avis",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("proce_verbal", "الصيغة التنفيذية", ADDITIONAL,
            "outputpdf/act_templates/proce_verbal.docx", "executoire"),
    # ---- others (14)
    DocType("extrait_donation", "مستخرج الهبات", OTHERS,
            "outputpdf/act_templates/extrait_donation.docx", "extrait_donation"),
    DocType("extrait_location", "مستخرج الإيجارات", OTHERS,
            "outputpdf/act_templates/extrait_location.docx", "extrait_location"),
    DocType("certificat_achat", "شهادة الشراء", OTHERS, None, "certificat_achat",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("recu_acte", "وصل إستلام العقد", OTHERS, None, "recu_acte",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("recu_depot", "وصل إستلام الوديعة", OTHERS,
            "outputpdf/act_templates/recu_depot.docx", "recu_depot"),
    DocType("recu_compta", "وصل حساب العقد", OTHERS,
            "outputpdf/act_templates/recu_compta.docx", "recu_compta"),
    DocType("br4bis", "طلب PR4BIS", OTHERS, "outputpdf/act_templates/br4bis.docx", "br4bis"),
    DocType("bordereau", "جدول الإرسال", OTHERS, None, "bordereau",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("cheque_client", "صك زبائن", OTHERS, None, "cheque_client",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("cheque_office", "صك مكتب", OTHERS, None, "cheque_office",
            "بلا ملف قابل للتنزيل في المرجع"),
    DocType("fiche_versement_ar", "بطاقة الدفع بالعربية (حساب الزبائن/المكتب)", OTHERS,
            "outputpdf/act_templates/fiche_versement_ar.docx", "fiche_versement_ar"),
    DocType("fiche_versement", "بطاقة الدفع بالفرنسية (Fiche de Versement)", OTHERS,
            "outputpdf/act_templates/fiche_versement.docx", "fiche_versement"),
    DocType("bulletin_versement", "قسيمة الإيداع (BULLETIN DE VERSEMENT)", OTHERS,
            "outputpdf/act_templates/BULLETIN_VERSEMENT.docx", "bulletin_versement"),
    DocType("statistiques", "الإحصائيات الفصلية", OTHERS, None, "statistiques",
            "بلا ملف قابل للتنزيل في المرجع"),
]

BY_KEY = {d.key: d for d in DOC_TYPES}

#: keys whose extracted file is present in ``assets/templates/source``
EXTRACTED_KEYS = [
    "acte", "copie_acte", "extrait", "attistation", "publication", "fiscale", "hypoth",
    "boal", "proce_verbal", "extrait_donation", "extrait_location", "recu_depot",
    "recu_compta", "br4bis", "fiche_versement_ar", "fiche_versement", "bulletin_versement",
]

STUDY_CLAIMED_COUNT = 28   # figure stated in the study's HTML/PDF (headings count)


@dataclass
class InstallResult:
    installed: int = 0
    skipped: int = 0
    missing_in_reference: list[str] = field(default_factory=list)
    broken_paths: list[str] = field(default_factory=list)
    mismatched: list[str] = field(default_factory=list)


def load_source_manifest(source_dir: pathlib.Path) -> dict:
    manifest_path = pathlib.Path(source_dir).parent / "manifest_source.json"
    if not manifest_path.exists():
        return {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {row["key"]: row for row in data}


def install(db, source_dir: pathlib.Path, lib_dir: pathlib.Path,
            template_repo) -> InstallResult:
    """Copy extracted templates into the library dir, verifying sha256 literally."""
    source_dir = pathlib.Path(source_dir)
    lib_dir = pathlib.Path(lib_dir)
    lib_dir.mkdir(parents=True, exist_ok=True)
    manifest = load_source_manifest(source_dir)
    result = InstallResult()

    for dt in DOC_TYPES:
        row = template_repo.by_key(dt.key)
        src = source_dir / f"{dt.key}.docx"
        expected = manifest.get(dt.key, {}).get("sha256")
        status = "MISSING_IN_REFERENCE"
        dest = lib_dir / f"{dt.key}.docx"

        if src.exists():
            data = src.read_bytes()
            actual = sha256_hex(data)
            if expected and actual != expected:
                result.mismatched.append(dt.key)
                status = "MISMATCH"
            else:
                if not dest.exists() or sha256_hex(dest.read_bytes()) != actual:
                    dest.write_bytes(data)
                status = "INSTALLED"
                result.installed += 1
        elif dt.key == "reference":
            status = "BROKEN_PATH"
            result.broken_paths.append(dt.reference_path or dt.key)
        else:
            status = "MISSING_IN_REFERENCE"
            result.missing_in_reference.append(dt.key)

        payload = {
            "key": dt.key, "label": dt.label, "group_name": dt.group,
            "doc_type": dt.doc_type, "reference_path": dt.reference_path or "",
            "file_name": f"{dt.key}.docx" if status == "INSTALLED" else "",
            "bytes": dest.stat().st_size if status == "INSTALLED" and dest.exists() else 0,
            "file_sha256": sha256_hex(dest.read_bytes()) if status == "INSTALLED" and dest.exists() else "",
            "status": status, "installed_at": utcnow() if status == "INSTALLED" else None,
        }
        if row:
            template_repo.update(row["id"], **payload)
        else:
            template_repo.create(**payload)
    return result


def verify_literal(db, key: str, source_dir: pathlib.Path, lib_dir: pathlib.Path) -> dict:
    """Byte-for-byte equality between the extracted original and the stored copy."""
    src = pathlib.Path(source_dir) / f"{key}.docx"
    dst = pathlib.Path(lib_dir) / f"{key}.docx"
    if not src.exists():
        return {"key": key, "status": "NO_SOURCE"}
    if not dst.exists():
        return {"key": key, "status": "NOT_INSTALLED"}
    a, b = src.read_bytes(), dst.read_bytes()
    return {
        "key": key,
        "status": "IDENTICAL" if a == b else "DIFFERENT",
        "source_sha256": sha256_hex(a),
        "stored_sha256": sha256_hex(b),
        "bytes": len(a),
    }


def parity_report(template_repo, source_dir: pathlib.Path,
                  lib_dir: pathlib.Path) -> dict:
    rows = template_repo.all()
    installed = [r for r in rows if r["status"] == "INSTALLED"]
    by_group: dict[str, int] = {}
    for dt in DOC_TYPES:
        by_group[dt.group] = by_group.get(dt.group, 0) + 1
    literal = [verify_literal(None, key, source_dir, lib_dir) for key in EXTRACTED_KEYS]
    return {
        "study_claimed": STUDY_CLAIMED_COUNT,
        "observed_rows": len(DOC_TYPES),
        "downloadable_urls": sum(1 for d in DOC_TYPES if d.downloadable),
        "extracted_files": len(EXTRACTED_KEYS),
        "installed": len(installed),
        "no_file_in_reference": sum(1 for d in DOC_TYPES if not d.downloadable),
        "broken_path": [d.key for d in DOC_TYPES if d.key == "reference"],
        "by_group": by_group,
        "literal_checks": literal,
        "all_identical": all(x["status"] == "IDENTICAL" for x in literal),
        "reconciliation": (
            "الدراسة ذكرت 28 اعتمادًا على عدد عناوين الصفحة؛ العدّ الصفّي الحقيقي 26 نوعًا: "
            "17 ملفًا مستخرجًا، 1 مسار معطوب (404)، 8 صفوف بلا ملف في المرجع. "
            "لم تُختلق أي قوالب لسدّ الفرق."
        ),
    }
