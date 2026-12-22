"""The official template library: 26 document types, 17 official DOCX files.

Matn has one official template library. The 17 official DOCX templates in
``assets/templates/matn`` are the production source, stored **byte for byte** and
described by ``assets/templates/manifest_matn.json``. Nothing generates or
rewrites them, and there is no second place to install from.

A row-by-row count of the reference page (evidence E08) gives **26 document
types** (the study's 28 counted section headings), of which:

    17  have an official DOCX,
     1  has a declared path that returns 404  (``rendering/reference.docx``),
     8  are listed in the UI but were never given a file.

Those nine are not filled with invented templates: the registry keeps their true
status (docs/library-parity.md, ADR-006).
"""
from __future__ import annotations

import json
import os
import pathlib
from dataclasses import dataclass, field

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
            "بلا قالب رسمي متوفر"),
    DocType("avis_mariage", "إخطار بالزواج", ADDITIONAL, None, "avis",
            "بلا قالب رسمي متوفر"),
    DocType("proce_verbal", "الصيغة التنفيذية", ADDITIONAL,
            "outputpdf/act_templates/proce_verbal.docx", "executoire"),
    # ---- others (14)
    DocType("extrait_donation", "مستخرج الهبات", OTHERS,
            "outputpdf/act_templates/extrait_donation.docx", "extrait_donation"),
    DocType("extrait_location", "مستخرج الإيجارات", OTHERS,
            "outputpdf/act_templates/extrait_location.docx", "extrait_location"),
    DocType("certificat_achat", "شهادة الشراء", OTHERS, None, "certificat_achat",
            "بلا قالب رسمي متوفر"),
    DocType("recu_acte", "وصل إستلام العقد", OTHERS, None, "recu_acte",
            "بلا قالب رسمي متوفر"),
    DocType("recu_depot", "وصل إستلام الوديعة", OTHERS,
            "outputpdf/act_templates/recu_depot.docx", "recu_depot"),
    DocType("recu_compta", "وصل حساب العقد", OTHERS,
            "outputpdf/act_templates/recu_compta.docx", "recu_compta"),
    DocType("br4bis", "طلب PR4BIS", OTHERS, "outputpdf/act_templates/br4bis.docx", "br4bis"),
    DocType("bordereau", "جدول الإرسال", OTHERS, None, "bordereau",
            "بلا قالب رسمي متوفر"),
    DocType("cheque_client", "صك زبائن", OTHERS, None, "cheque_client",
            "بلا قالب رسمي متوفر"),
    DocType("cheque_office", "صك مكتب", OTHERS, None, "cheque_office",
            "بلا قالب رسمي متوفر"),
    DocType("fiche_versement_ar", "بطاقة الدفع بالعربية (حساب الزبائن/المكتب)", OTHERS,
            "outputpdf/act_templates/fiche_versement_ar.docx", "fiche_versement_ar"),
    DocType("fiche_versement", "بطاقة الدفع بالفرنسية (Fiche de Versement)", OTHERS,
            "outputpdf/act_templates/fiche_versement.docx", "fiche_versement"),
    DocType("bulletin_versement", "قسيمة الإيداع (BULLETIN DE VERSEMENT)", OTHERS,
            "outputpdf/act_templates/BULLETIN_VERSEMENT.docx", "bulletin_versement"),
    DocType("statistiques", "الإحصائيات الفصلية", OTHERS, None, "statistiques",
            "بلا قالب رسمي متوفر"),
]

BY_KEY = {d.key: d for d in DOC_TYPES}

#: document types that have an official DOCX
OFFICIAL_KEYS = [
    "acte", "copie_acte", "extrait", "attistation", "publication", "fiscale", "hypoth",
    "boal", "proce_verbal", "extrait_donation", "extrait_location", "recu_depot",
    "recu_compta", "br4bis", "fiche_versement_ar", "fiche_versement", "bulletin_versement",
]

STUDY_CLAIMED_COUNT = 28   # figure stated in the study's HTML/PDF (headings count)


MANIFEST_NAME = "manifest_matn.json"


@dataclass
class InstallResult:
    installed: int = 0
    missing_in_reference: list[str] = field(default_factory=list)
    broken_paths: list[str] = field(default_factory=list)
    #: official files refused before installation: key -> reason
    problems: dict[str, str] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return self.installed == len(OFFICIAL_KEYS) and not self.problems


def load_manifest(templates_dir: pathlib.Path) -> dict[str, dict]:
    """Manifest rows by key; ``{}`` when the manifest is absent or unreadable."""
    path = pathlib.Path(templates_dir).parent / MANIFEST_NAME
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))["files"]
        return {row["key"]: row for row in rows}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _file_problem(key: str, row: dict | None, data: bytes | None) -> str:
    """Why an official file must be refused, or ``""``."""
    if row is None or not row.get("sha256") or row.get("file") != f"{key}.docx":
        return "not-in-manifest"
    if data is None:
        return "missing-file"
    if len(data) != row.get("bytes"):
        return "size-mismatch"
    if sha256_hex(data) != row["sha256"]:
        return "hash-mismatch"
    if row["sha256"] != row.get("original_sha256") and not row.get("transformations"):
        return "undocumented-change"
    return ""


def _read(path: pathlib.Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


def check_library(templates_dir: pathlib.Path) -> dict:
    """Check the shipped library against its manifest, file by file.

    Complete means exactly the 17 official files: each listed with its original
    fingerprint, none missing, none altered without a recorded transformation,
    and no DOCX beside them.
    """
    templates_dir = pathlib.Path(templates_dir)
    manifest = load_manifest(templates_dir)
    problems: dict[str, str] = {}
    files: dict[str, dict] = {}
    for key in OFFICIAL_KEYS:
        data = _read(templates_dir / f"{key}.docx")
        problem = _file_problem(key, manifest.get(key), data)
        if problem:
            problems[key] = problem
        if data is not None:
            files[f"{key}.docx"] = {"sha256": sha256_hex(data), "bytes": len(data)}
    for key in sorted(set(manifest) - set(OFFICIAL_KEYS)):
        problems[key] = "unknown-key"
    root = templates_dir.parent
    for path in sorted(root.rglob("*.docx")) if root.is_dir() else []:
        rel = path.relative_to(root).as_posix()
        if path.parent != templates_dir or path.name not in {f"{k}.docx" for k in OFFICIAL_KEYS}:
            problems[rel] = "unlisted-file"
    return {"expected": len(OFFICIAL_KEYS),
            "verified": len(OFFICIAL_KEYS) - len(set(problems) & set(OFFICIAL_KEYS)),
            "files": files, "problems": problems, "complete": not problems}


def verified_original(templates_dir: pathlib.Path, key: str) -> bytes:
    """Bytes of the official file for ``key``, verified against the manifest.

    The shipped file is never written by this function; it is the source of the
    \"القالب الافتراضي\" that office customisation is compared against and can be
    downloaded from. Raises ``ValueError`` with the refusal reason otherwise.
    """
    if key not in OFFICIAL_KEYS:
        raise ValueError("no-official-template")
    templates_dir = pathlib.Path(templates_dir)
    data = _read(templates_dir / f"{key}.docx")
    problem = _file_problem(key, load_manifest(templates_dir).get(key), data)
    if problem:
        raise ValueError(problem)
    return data


def _is_current(installed: pathlib.Path, row: dict | None) -> bool:
    data = _read(installed)
    return bool(row and data is not None and sha256_hex(data) == row.get("sha256"))


def install(templates_dir: pathlib.Path, lib_dir: pathlib.Path,
            template_repo) -> InstallResult:
    """Install the official templates into ``lib_dir`` and record every status.

    Each file is verified against the manifest before it is copied; a missing or
    altered one is refused and never replaced by anything else. Only template
    files that differ are written, so re-running it repairs the library without
    touching any other office data.
    """
    templates_dir = pathlib.Path(templates_dir)
    lib_dir = pathlib.Path(lib_dir)
    lib_dir.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(templates_dir)
    result = InstallResult()

    for dt in DOC_TYPES:
        row = manifest.get(dt.key)
        dest = lib_dir / f"{dt.key}.docx"
        if dt.key in OFFICIAL_KEYS:
            data = _read(templates_dir / f"{dt.key}.docx")
            problem = _file_problem(dt.key, row, data)
            if problem:
                result.problems[dt.key] = problem
            elif not _is_current(dest, row):
                partial = dest.with_suffix(".docx.tmp")
                partial.write_bytes(data)
                os.replace(partial, dest)
            status = "INSTALLED" if _is_current(dest, row) else "MISMATCH"
            result.installed += status == "INSTALLED"
        elif dt.key == "reference":
            status = "BROKEN_PATH"
            result.broken_paths.append(dt.reference_path or dt.key)
        else:
            status = "MISSING_IN_REFERENCE"
            result.missing_in_reference.append(dt.key)

        installed = status == "INSTALLED"
        payload = {
            "key": dt.key, "label": dt.label, "group_name": dt.group,
            "doc_type": dt.doc_type, "reference_path": dt.reference_path or "",
            "file_name": dest.name if installed else "",
            "bytes": row["bytes"] if installed else 0,
            "file_sha256": row["sha256"] if installed else "",
            "status": status, "installed_at": utcnow() if installed else None,
        }
        known = template_repo.by_key(dt.key)
        if known:
            template_repo.update(known["id"], **payload)
        else:
            template_repo.create(**payload)
    return result


def pending_install(templates_dir: pathlib.Path, lib_dir: pathlib.Path) -> list[str]:
    """Official keys whose installed copy is absent or differs from the manifest."""
    manifest = load_manifest(templates_dir)
    lib_dir = pathlib.Path(lib_dir)
    return [key for key in OFFICIAL_KEYS
            if not _is_current(lib_dir / f"{key}.docx", manifest.get(key))]


def registry_report(templates_dir: pathlib.Path) -> dict:
    """Every document type with its library status and production recipe."""
    from . import recipes

    check = check_library(templates_dir)
    rows = []
    counts = {"official": 0, "broken_path": 0, "missing": 0}
    for dt in DOC_TYPES:
        recipe = recipes.get_recipe(dt.key)
        if dt.key == "reference":
            status = "broken_path"
        elif dt.key in OFFICIAL_KEYS and dt.key not in check["problems"]:
            status = "official"
        else:
            status = "missing"
        counts[status] += 1
        rows.append({
            "key": dt.key,
            "label": dt.label,
            "group": dt.group,
            "doc_type": dt.doc_type,
            "status": status,
            "include_clauses": recipe.include_clauses,
            "clause_mode": recipe.clause_mode,
            "pagination_policy": recipe.pagination_policy,
        })
    return {
        "total_doc_types": len(DOC_TYPES),
        "counts": counts,
        "library_complete": check["complete"],
        "problems": check["problems"],
        "rows": rows,
    }


def verify_literal(key: str, templates_dir: pathlib.Path, lib_dir: pathlib.Path) -> dict:
    """Byte-for-byte equality between the official file and the installed copy."""
    official = _read(pathlib.Path(templates_dir) / f"{key}.docx")
    installed = _read(pathlib.Path(lib_dir) / f"{key}.docx")
    if official is None:
        return {"key": key, "status": "NO_SOURCE"}
    if installed is None:
        return {"key": key, "status": "NOT_INSTALLED"}
    return {
        "key": key,
        "status": "IDENTICAL" if official == installed else "DIFFERENT",
        "source_sha256": sha256_hex(official),
        "stored_sha256": sha256_hex(installed),
        "bytes": len(official),
    }


def parity_report(template_repo, templates_dir: pathlib.Path,
                  lib_dir: pathlib.Path) -> dict:
    rows = template_repo.all()
    installed = [r for r in rows if r["status"] == "INSTALLED"]
    by_group: dict[str, int] = {}
    for dt in DOC_TYPES:
        by_group[dt.group] = by_group.get(dt.group, 0) + 1
    literal = [verify_literal(key, templates_dir, lib_dir) for key in OFFICIAL_KEYS]
    return {
        "study_claimed": STUDY_CLAIMED_COUNT,
        "observed_rows": len(DOC_TYPES),
        "downloadable_urls": sum(1 for d in DOC_TYPES if d.downloadable),
        "official_files": len(OFFICIAL_KEYS),
        "installed": len(installed),
        "no_file_in_reference": sum(1 for d in DOC_TYPES if not d.downloadable),
        "broken_path": [d.key for d in DOC_TYPES if d.key == "reference"],
        "by_group": by_group,
        "literal_checks": literal,
        "all_identical": all(x["status"] == "IDENTICAL" for x in literal),
        "reconciliation": (
            "الدراسة ذكرت 28 اعتمادًا على عدد عناوين الصفحة؛ العدّ الصفّي الحقيقي 26 نوعًا: "
            "17 قالبًا رسميًا، 1 مسار معطوب (404)، 8 أنواع بلا قالب رسمي. "
            "لم تُختلق أي قوالب لسدّ الفرق."
        ),
    }
