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


MATN_TEMPLATES_SUBDIR = "matn"
MATN_MANIFEST_NAME = "manifest_matn.json"


def _read_manifest_entries(manifest_path: pathlib.Path) -> dict[str, dict]:
    if not manifest_path.exists():
        return {}
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = raw.get("files", []) if isinstance(raw, dict) else list(raw)
    out: dict[str, dict] = {}
    for row in rows:
        key = row.get("key") or pathlib.Path(row.get("file", "")).stem
        if key:
            out[key] = row
    return out


def load_source_manifest(source_dir: pathlib.Path) -> dict:
    manifest_path = pathlib.Path(source_dir).parent / "manifest_source.json"
    return _read_manifest_entries(manifest_path)


def load_matn_manifest(matn_dir: pathlib.Path) -> dict:
    """Load Matn-owned template manifest (version, sha256, origin, recipe_key)."""
    manifest_path = pathlib.Path(matn_dir).parent / MATN_MANIFEST_NAME
    return _read_manifest_entries(manifest_path)


def install(db, source_dir: pathlib.Path, lib_dir: pathlib.Path,
            template_repo, *, matn_dir: pathlib.Path | None = None,
            allow_legacy_reference: bool = False) -> InstallResult:
    """Install Matn-owned templates into ``lib_dir`` (no silent legacy fallback).

    By default ``allow_legacy_reference=False`` so legacy reference-extracted
    files under ``assets/templates/source/`` are NEVER installed silently.
    Callers running legacy-parity diagnostics must opt in explicitly.
    Never fabricates missing templates and verifies SHA-256 against the active manifest.
    """
    source_dir = pathlib.Path(source_dir)
    lib_dir = pathlib.Path(lib_dir)
    lib_dir.mkdir(parents=True, exist_ok=True)
    resolved_matn_dir = pathlib.Path(matn_dir) if matn_dir is not None else source_dir.parent / MATN_TEMPLATES_SUBDIR
    matn_manifest = load_matn_manifest(resolved_matn_dir)
    source_manifest = load_source_manifest(source_dir)
    result = InstallResult()

    for dt in DOC_TYPES:
        row = template_repo.by_key(dt.key)
        matn_src = resolved_matn_dir / f"{dt.key}.docx"
        legacy_src = source_dir / f"{dt.key}.docx"
        src: pathlib.Path | None = None
        expected: str | None = None
        origin = "missing"

        if matn_src.exists():
            src = matn_src
            expected = matn_manifest.get(dt.key, {}).get("sha256")
            origin = "matn_owned"
        elif allow_legacy_reference and legacy_src.exists():
            src = legacy_src
            expected = source_manifest.get(dt.key, {}).get("sha256")
            origin = "legacy_reference"

        status = "MISSING_IN_REFERENCE"
        dest = lib_dir / f"{dt.key}.docx"

        if src is not None:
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
            origin = "broken_path"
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
        # Record origin metadata only when column exists in legacy/new schema
        if hasattr(template_repo, "db"):
            cols = {r[1] for r in template_repo.db.execute("PRAGMA table_info(template_registry)")}
            if "origin" in cols:
                payload["origin"] = origin
        if row:
            template_repo.update(row["id"], **payload)
        else:
            template_repo.create(**payload)
    return result


def pending_install(lib_dir: pathlib.Path, *, matn_dir: pathlib.Path) -> list[str]:
    """أي قوالب مَتْن المملوكة غير المثبَّتة أو المختلفة في المكتبة المثبَّتة.

    الأساس الوحيد لقرار إعادة التثبيت عند الإقلاع: حالة القوالب المملوكة،
    لا عدد الملفات المرجعية التاريخية (راجع ADR-018).
    """
    matn_dir = pathlib.Path(matn_dir)
    lib_dir = pathlib.Path(lib_dir)
    if not matn_dir.is_dir():
        return []
    pending: list[str] = []
    for src in sorted(matn_dir.glob("*.docx")):
        dest = lib_dir / src.name
        if not dest.exists() or sha256_hex(dest.read_bytes()) != sha256_hex(src.read_bytes()):
            pending.append(src.stem)
    return pending


def registry_report(source_dir: pathlib.Path, *, matn_dir: pathlib.Path | None = None) -> dict:
    """Return a clean template independence & production-recipe report without inventing files."""
    from . import recipes

    source_dir = pathlib.Path(source_dir)
    resolved_matn_dir = pathlib.Path(matn_dir) if matn_dir is not None else source_dir.parent / MATN_TEMPLATES_SUBDIR
    matn_manifest = load_matn_manifest(resolved_matn_dir)
    rows = []
    counts = {"matn_owned": 0, "legacy_reference": 0, "broken_path": 0, "missing": 0}
    for dt in DOC_TYPES:
        recipe = recipes.get_recipe(dt.key)
        matn_file = resolved_matn_dir / f"{dt.key}.docx"
        legacy_file = source_dir / f"{dt.key}.docx"
        if matn_file.exists():
            origin = "matn_owned"
            version = str(matn_manifest.get(dt.key, {}).get("version", recipe.template_version))
        elif legacy_file.exists():
            origin = "legacy_reference"
            version = "legacy-ref"
        elif dt.key == "reference":
            origin = "broken_path"
            version = ""
        else:
            origin = "missing"
            version = ""
        counts[origin] += 1
        rows.append({
            "key": dt.key,
            "label": dt.label,
            "group": dt.group,
            "doc_type": dt.doc_type,
            "origin": origin,
            "version": version,
            "include_clauses": recipe.include_clauses,
            "clause_mode": recipe.clause_mode,
            "pagination_policy": recipe.pagination_policy,
        })
    missing_matn_keys = [r["key"] for r in rows if r["origin"] != "matn_owned"]
    return {
        "total_doc_types": len(DOC_TYPES),
        "counts": counts,
        "matn_templates_present": counts["matn_owned"] > 0,
        "commercial_package_ready": counts["legacy_reference"] == 0 and counts["matn_owned"] > 0,
        "independence_complete": counts["matn_owned"] == len(DOC_TYPES) and counts["legacy_reference"] == 0,
        "missing_matn_keys": missing_matn_keys,
        "rows": rows,
    }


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
