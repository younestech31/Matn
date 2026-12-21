#!/usr/bin/env python3
"""مولّد مكتبة القوالب الأصلية لمَتْن — قوالب DOCX مملوكة، لا نسخ من أي مرجع.

السمات:
  * نصوص أصلية من إنتاج مَتْن (لا نسخ من assets/templates/source).
  * رموز التعبئة من KNOWN_EXPORT_TOKENS فقط، وبدون أقواس مربّعة في المخرجات.
  * كتابة حتمية (bypass timestamps) — إعادة التشغيل تُنتج البايت نفسه.
  * يكتب manifest_matn.json ببصمات SHA-256 لكل ملف.

الاستخدام:
  python3 tools/build_matn_templates.py            # توليد/تحديث المكتبة
  python3 tools/build_matn_templates.py --verify   # التحقق من البصمات فقط
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT / "assets" / "templates"
MATN_DIR = TEMPLATES_DIR / "matn"
MANIFEST_PATH = TEMPLATES_DIR / "manifest_matn.json"

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

MANIFEST_VERSION = "1.0"
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)


# --------------------------------------------------------------------------- XML
def esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def run(text: str, *, bold: bool = False, size: int = 24, rtl: bool = True) -> str:
    rpr = ["<w:rFonts w:ascii=\"Arial\" w:hAnsi=\"Arial\" w:cs=\"Arial\"/>"]
    if bold:
        rpr.append("<w:b/><w:bCs/>")
    if rtl:
        rpr.append("<w:rtl/>")
    rpr.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    return (
        f"<w:r><w:rPr>{''.join(rpr)}</w:rPr>"
        f'<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'
    )


def para(
    text: str,
    *,
    bold: bool = False,
    align: str = "right",
    size: int = 24,
    rtl: bool = True,
    after: int = 80,
) -> str:
    """Build one paragraph. ``text`` may contain ${tokens}; it stays one run."""
    ppr = []
    if rtl:
        ppr.append("<w:bidi/>")
    ppr.append(f'<w:spacing w:after="{after}"/>')
    ppr.append(f'<w:jc w:val="{align}"/>')
    return f"<w:p><w:pPr>{''.join(ppr)}</w:pPr>{run(text, bold=bold, size=size, rtl=rtl)}</w:p>"


def marker(name: str) -> str:
    """Pure control-marker paragraph (${block}, ${titre}, …) for the engine."""
    return f"<w:p><w:pPr><w:spacing w:after=\"0\"/></w:pPr>{run('${' + name + '}')}</w:p>"


def page_field_footer() -> str:
    """Footer whose paragraph carries real PAGE/NUMPAGES Word fields.

    The engine's dynamic Arabic pagination replaces exactly this paragraph
    (docx_pagination._replace_footer_pagination).
    """
    rpr = (
        '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
        '<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr>'
    )

    def field(instr: str, placeholder: str) -> str:
        return (
            f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r>{rpr}<w:instrText xml:space="preserve"> {instr} </w:instrText></w:r>'
            f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r>{rpr}<w:t xml:space="preserve">{placeholder}</w:t></w:r>'
            f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>'
        )

    body = (
        '<w:p><w:pPr><w:bidi/><w:jc w:val="center"/></w:pPr>'
        + field("PAGE", "1")
        + f'<w:r>{rpr}<w:t xml:space="preserve"> ../.. </w:t></w:r>'
        + field("NUMPAGES", "1")
        + "</w:p>"
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:ftr xmlns:w="{W_NS}">{body}</w:ftr>'
    )


def sect_pr(has_footer: bool) -> str:
    footer_ref = '<w:footerReference w:type="default" r:id="rIdF1"/>' if has_footer else ""
    return (
        "<w:sectPr>"
        f"{footer_ref}"
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
        'w:header="720" w:footer="720" w:gutter="0"/>'
        '<w:cols w:space="708"/><w:bidi/>'
        "</w:sectPr>"
    )


def styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:styles xmlns:w="{W_NS}">'
        "<w:docDefaults>"
        '<w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
        '<w:sz w:val="24"/><w:szCs w:val="24"/>'
        '<w:lang w:val="ar-DZ" w:bidi="ar-DZ"/>'
        "</w:rPr></w:rPrDefault>"
        '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/>'
        "</w:pPr></w:pPrDefault>"
        "</w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:qFormat/></w:style>'
        "</w:styles>"
    )


def settings_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:settings xmlns:w="{W_NS}"><w:updateFields w:val="true"/></w:settings>'
    )


def content_types(has_footer: bool) -> str:
    overrides = [
        '<Override PartName="/word/document.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>',
        '<Override PartName="/word/styles.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>',
        '<Override PartName="/word/settings.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>',
    ]
    if has_footer:
        overrides.append(
            '<Override PartName="/word/footer1.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{CT_NS}">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f"{''.join(overrides)}</Types>"
    )


def package_rels() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{PKG_REL_NS}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )


def document_rels(has_footer: bool) -> str:
    rels = [
        '<Relationship Id="rIdS1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/styles" Target="styles.xml"/>',
        '<Relationship Id="rIdT1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/settings" Target="settings.xml"/>',
    ]
    if has_footer:
        rels.append(
            '<Relationship Id="rIdF1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/footer" Target="footer1.xml"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{PKG_REL_NS}">{"".join(rels)}</Relationships>'
    )


def build_docx(paragraphs: list[str], *, with_footer: bool) -> bytes:
    body = "".join(paragraphs) + sect_pr(with_footer)
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}"><w:body>{body}</w:body></w:document>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name: str, data: str | bytes) -> None:
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)

        put("[Content_Types].xml", content_types(with_footer))
        put("_rels/.rels", package_rels())
        put("word/document.xml", document)
        put("word/_rels/document.xml.rels", document_rels(with_footer))
        put("word/styles.xml", styles_xml())
        put("word/settings.xml", settings_xml())
        if with_footer:
            put("word/footer1.xml", page_field_footer())
    return buf.getvalue()


# ------------------------------------------------------------------- content DSL
def h1(text: str) -> str:
    return para(text, bold=True, align="center", size=32, after=160)


def h2(text: str) -> str:
    return para(text, bold=True, align="center", size=28, after=120)


def center(text: str, *, bold: bool = False, size: int = 24) -> str:
    return para(text, bold=bold, align="center", size=size)


def line(text: str, *, bold: bool = False) -> str:
    return para(text, bold=bold, align="right")


def fr_line(text: str, *, bold: bool = False, size: int = 24) -> str:
    """French (LTR) paragraph."""
    return para(text, bold=bold, align="left", size=size, rtl=False)


def fr_center(text: str, *, bold: bool = False, size: int = 24) -> str:
    return para(text, bold=bold, align="center", size=size, rtl=False)


def clause_block() -> list[str]:
    return [marker("block"), marker("titre"), marker("clause"), marker("/block")]


def if_block(condition: str, inner: list[str]) -> list[str]:
    return [marker(f"if:{condition}"), *inner, marker("/if")]


# ------------------------------------------------------------------- 17 templates
def tpl_acte() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        center("رقم الفهرس: ${num_acte}", bold=True),
        center("بتاريخ: ${date_acte}"),
        h1("${type_acte}"),
        center("بسم الله الرحمن الرحيم"),
        line("لدى ${office_name} الكائن مقره ${office_addr}، حضر أمامنا ما يلي:"),
        line("${parties}، وذلك بخصوص ${type_acte} المرقّم ${num_acte} بتاريخ ${date_acte}."),
        *clause_block(),
        line("وإثباتاً لما ذُكر، ووقّع الطرفان هذا العقد بعد التلاوة حاضرين لدينا."),
        line("وصدر بمكتبنا في يوم ${jourmois2lettre_acte} من سنة ${anne2lettre_acte}."),
        line("وقيمة العقد ${act_value} دج، وقد أقرّ الطرف الثاني بقبضها كاملة."),
        center("${notaire_title}", bold=True),
        center("الموثق(ة)"),
    ]


def tpl_copie_acte() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        center("رقم الفهرس: ${num_acte}", bold=True),
        h1("نسخة ${type_acte}"),
        center("بتاريخ: ${date_acte}"),
        line("نسخة طبق الأصل من ${type_acte} رقم ${num_acte} بتاريخ ${date_acte}، "
             "بين ${parties}."),
        *clause_block(),
        line("طُبِّقت هذه النسخة عن الأصل المودع بمكتبنا، ولم يُمسّ نصّه."),
        center("${notaire_title}", bold=True),
        center("الموثق(ة)"),
    ]


def tpl_extrait() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("المستخرج"),
        center("رقم الفهرس: ${num_acte}", bold=True),
        center("بتاريخ: ${date_acte}"),
        line("يُستخرج هذا الوثيقة من سجلات ${office_name} بخصوص ${type_acte} "
             "المرقّم ${num_acte} بتاريخ ${date_acte}."),
        line("عدد صفحات العقد: ${pages_acte} — ${pages2lettre_acte}."),
        *clause_block(),
        line("أُصدر هذا المستخرج للاستعمال القانوني عند الحاجة."),
        center("${notaire_title}", bold=True),
    ]


def tpl_attistation() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("شهادة البيع"),
        center("بتاريخ: ${date_acte}"),
        line("نشهد نحن ${notaire_title} أن ${type_acte} بتاريخ ${date_acte} تمّ بين "
             "${parties} بجميع أركانه."),
        *clause_block(),
        line("أُصدرت هذه الشهادة للتقديم عند الحاجة ولا تخالف نصّ الأصل."),
        center("${notaire_title}", bold=True),
        center("الموثق(ة)"),
    ]


def tpl_publication() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("إجراء الشهر"),
        center("رقم الفهرس: ${num_acte}", bold=True),
        line("موضوع الإجراء: ${type_acte} رقم ${num_acte} بتاريخ ${date_acte} — "
             "${parties}."),
        *if_block(
            "pub_conserv",
            [line("المحافظة العقارية: ${pub_conserv} — رسم النشر: ${pub_tax} دج.")],
        ),
        *if_block("tasjil_acte", [line("التسجيل: ${tasjil_acte} — بتاريخ ${tasjil_date}.")]),
        *clause_block(),
        center("صادر في ${today_date}"),
        center("${notaire_title}", bold=True),
    ]


def tpl_fiscale() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("الوضعية الجبائية"),
        line("${fiscal_par1}"),
        line("${fiscal_par2}"),
        *if_block("fiscal_par3", [line("الطرف الأول: ${fiscal_par3}")]),
        *if_block("fiscal_par4", [line("الطرف الثاني: ${fiscal_par4}")]),
        line("قيمة العقد: ${act_value} دج — ${fiscal_par5}."),
        line("الطرف الأول: ${c_1} — الطرف الثاني: ${c_2}."),
        line("رقم الفهرس: ${num_acte} — بتاريخ ${today_date}."),
    ]


def tpl_hypoth() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("قيد الرهن"),
        line("رقم الفهرس: ${num_acte} — بتاريخ ${today_date}."),
        line("المدين (مُقرِض الرهن): ${c_1}."),
        line("الدائن: ${c_2}."),
        line("يُقيَّد هذا العقد في سجل الرهن لدى ${office_tasjil}."),
        center("${office_name} — ${today_date}"),
    ]


def tpl_boal() -> list[str]:
    return [
        h1("BOAL — إعلان"),
        h2("${office_name}"),
        *if_block("boal_text_ar", [line("${boal_text_ar}")]),
        *if_block("boal_text_fr", [fr_line("${boal_text_fr}")]),
        line("رقم الفهرس: ${num_acte} — ${today_date}."),
        center("${office_name_fr}"),
    ]


def tpl_proce_verbal() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("الصيغة التنفيذية"),
        line("بخصوص ${type_acte} رقم ${num_acte} بتاريخ ${date_acte} — ${parties}."),
        line("نفيد بأن العقد سالف الذكر حائز على الصيغة التنفيذية، طبقاً لأحكام "
             "المواد 601 و602 و603 من قانون الإجراءات المدنية والإدارية."),
        line("ولا تُقبل مخالفة هذه الصيغة إلا بحكم قضائي حائز على القوة التنفيذية."),
        center("${office_name} — ${today_date}"),
        center("${notaire_title}", bold=True),
    ]


def tpl_extrait_donation() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("مستخرج الهبات"),
        center("رقم الفهرس: ${num_acte}", bold=True),
        center("بتاريخ: ${date_acte}"),
        line("يُستخرج هذا الوثيقة من سجلات ${office_name} بخصوص ${type_acte} "
             "المرقّم ${num_acte} بتاريخ ${date_acte}."),
        *clause_block(),
        center("${notaire_title}", bold=True),
    ]


def tpl_extrait_location() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("مستخرج الإيجارات"),
        line("${type_acte} رقم ${num_acte} بتاريخ ${date_acte}."),
        line("${parties}."),
        line("رقم الفهرس: ${num_acte} — ${today_date}."),
        center("${notaire_title}", bold=True),
    ]


def tpl_recu_depot() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("وصل إستلام الوديعة"),
        line("الملف رقم: ${n_anne_year}."),
        line("تسلّم من السيد/ة: ${c_1}."),
        line("الوثائق الخاصة بـ${type_acte} للاحتفاظ بها بذمّة المكتب."),
        line("التاريخ: ${today_date}."),
        center("التوقيع والاستلام: ________________"),
        center("${office_name}"),
    ]


def tpl_recu_compta() -> list[str]:
    return [
        h2("${office_name}"),
        h1("وصل حساب العقد"),
        line("رقم الفهرس: ${num_acte} — ${today_date}."),
        line("قيمة العقد: ${act_value} دج."),
        line("المبلغ بالحروف: ${totalLettre}."),
        line("الطرف الأول: ${c_1} — الطرف الثاني: ${c_2}."),
        center("${office_name}"),
    ]


def tpl_br4bis() -> list[str]:
    return [
        h2("${office_name}"),
        center("${office_addr}"),
        h1("طلب PR4BIS"),
        line("يقدّم هذا الطلب من طرف ${c_1} بخصوص الملف رقم ${n_anne_year} "
             "في ${today_date}."),
        line("ملاحظات:"),
        line("(1) يُرفق مع الطلب نسخة من العقد ووثائق الهوية المطلوبة."),
        line("(2) تُسجَّل المعالجة في السجل الخاص بمكتب ${office_name}."),
        line("(3) لا تُقبل أي معالجة ناقصة من الوثائق الإلزامية."),
        line("(4) يحتفظ المكتب بحق استدعاء المعترض لاستكمال الملف."),
        center("${office_name} — ${today_date}"),
    ]


def tpl_fiche_versement_ar() -> list[str]:
    return [
        h2("${office_name}"),
        h1("بطاقة الدفع"),
        line("الطرف: ${c_1}."),
        line("رقم الفهرس: ${num_acte}."),
        line("المبلغ: ${act_value} دج — ${numtolettre}."),
        line("التاريخ: ${today_date}."),
        center("التوقيع: ________________"),
    ]


def tpl_fiche_versement() -> list[str]:
    return [
        fr_center("${office_name_fr}", bold=True, size=28),
        fr_center("Fiche de Versement", bold=True, size=32),
        fr_line("Client : ${client_name}"),
        fr_line("Montant : ${total}"),
        fr_line("Date : ${today_date}"),
        fr_line("Reference : ${num_acte}"),
        fr_center("Signature : __________________"),
    ]


def tpl_bulletin_versement() -> list[str]:
    return [
        fr_center("${office_name_fr}", bold=True, size=28),
        fr_center("Bulletin de Versement", bold=True, size=32),
        fr_line("Date : ${today_date}"),
        fr_line("Montant : ${total}"),
        fr_line("Montant en lettres : ${totalLettre}"),
        fr_line("Objet : ${type_acte}"),
        fr_line("Reference : ${num_acte}"),
        fr_center("${office_name_fr}"),
    ]


#: key -> (build function, pagination footer?, label_ar)
TEMPLATES: dict[str, tuple] = {
    "acte": (tpl_acte, True, "أصل العقد"),
    "copie_acte": (tpl_copie_acte, True, "نسخة العقد"),
    "extrait": (tpl_extrait, True, "المستخرج"),
    "attistation": (tpl_attistation, True, "شهادة البيع"),
    "publication": (tpl_publication, True, "إجراء الشهر"),
    "fiscale": (tpl_fiscale, False, "الوضعية الجبائية"),
    "hypoth": (tpl_hypoth, True, "قيد الرهن"),
    "boal": (tpl_boal, False, "BOAL"),
    "proce_verbal": (tpl_proce_verbal, False, "الصيغة التنفيذية"),
    "extrait_donation": (tpl_extrait_donation, True, "مستخرج الهبات"),
    "extrait_location": (tpl_extrait_location, False, "مستخرج الإيجارات"),
    "recu_depot": (tpl_recu_depot, False, "وصل إستلام الوديعة"),
    "recu_compta": (tpl_recu_compta, False, "وصل حساب العقد"),
    "br4bis": (tpl_br4bis, False, "طلب PR4BIS"),
    "fiche_versement_ar": (tpl_fiche_versement_ar, False, "بطاقة الدفع بالعربية"),
    "fiche_versement": (tpl_fiche_versement, False, "Fiche de Versement"),
    "bulletin_versement": (tpl_bulletin_versement, False, "Bulletin de Versement"),
}


def build_all() -> dict:
    MATN_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for key, (builder, with_footer, label) in TEMPLATES.items():
        payload = build_docx(builder(), with_footer=with_footer)
        (MATN_DIR / f"{key}.docx").write_bytes(payload)
        files.append(
            {
                "key": key,
                "file": f"{key}.docx",
                "label": label,
                "version": MANIFEST_VERSION,
                "recipe_key": key,
                "origin": "matn-authored",
                "sha256": hashlib.sha256(payload).hexdigest(),
                "bytes": len(payload),
            }
        )
    manifest = {
        "library": "matn",
        "policy": "matn-owned-originals",
        "version": MANIFEST_VERSION,
        "generated_by": "contract-engine/tools/build_matn_templates.py",
        "files": files,
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def verify() -> int:
    if not MANIFEST_PATH.is_file():
        print("فشل: manifest_matn.json غير موجود", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    problems = []
    for row in manifest.get("files", []):
        path = MATN_DIR / row["file"]
        if not path.is_file():
            problems.append(f"missing:{row['file']}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != row["sha256"]:
            problems.append(f"mismatch:{row['file']}")
    extra = sorted(p.name for p in MATN_DIR.glob("*.docx")
                   if p.name not in {r["file"] for r in manifest.get("files", [])})
    problems += [f"unlisted:{name}" for name in extra]
    if problems:
        print("فشل التحقق من مكتبة مَتْن: " + ", ".join(problems), file=sys.stderr)
        return 1
    print(f"مكتبة مَتْن سليمة: {len(manifest.get('files', []))} قالبًا بمطابقة SHA-256")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true",
                        help="التحقق من البصمات دون إعادة التوليد")
    args = parser.parse_args()
    if args.verify:
        return verify()
    manifest = build_all()
    print(f"تم توليد {len(manifest['files'])} قالبًا أصليًا في {MATN_DIR}")
    return verify()


if __name__ == "__main__":
    raise SystemExit(main())
