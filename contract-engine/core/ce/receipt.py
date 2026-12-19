"""وصل تسليم قابل للطبع — DOCX يُبنى من الصفر بلا قالب خارجي.

لماذا builder صغير هنا؟ لأن الوصل وثيقة داخلية للتحرير (ورقة يستلمها الطرف)،
لا وثيقة رسمية تُصيَّر من قالب المكتب. لذلك لا يعتمد على مكتبة القوالب: يُبنى
من مقاطع نصّية، ويُختم ببصمة الطرف والتاريخ، ويُخزَّن في الخزنة كأي ملف مولَّد.

البناء **ثابت زمنيًا** (تاريخ ZIP مثبَّت) حتى تكون إعادة البناء بنفس المدخلات
بنفس البصمة — وهو نفس الشرط المطبَّق على حزمة الإصدار.
"""
from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
    'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.'
    'openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
)

_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
    'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
    'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '</Relationships>'
)


def _paragraph(text: str, *, bold: bool = False, size: int = 24, align: str = "right") -> str:
    """فقرة RTL بخطّ عربي افتراضي — بلا أنماط خارجية."""
    props = ['<w:bidi/>', f'<w:jc w:val="{align}"/>']
    run_props = [f'<w:sz w:val="{size}"/>', '<w:rtl/>']
    if bold:
        run_props.append("<w:b/>")
    return (
        f"<w:p><w:pPr>{''.join(props)}</w:pPr>"
        f"<w:r><w:rPr>{''.join(run_props)}</w:rPr>"
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    )


def build_receipt(title: str, lines: list[str], footer: str = "") -> bytes:
    """يبني DOCX من عنوان وأسطر، ويعيد البايتات (PK…)."""
    body = [_paragraph(title, bold=True, size=32, align="center")]
    body += [_paragraph(line) for line in lines]
    if footer:
        body.append(_paragraph(footer, size=20))
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}"><w:body>'
        + "".join(body)
        + '<w:sectPr><w:bidi/></w:sectPr></w:body></w:document>'
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in (("[Content_Types].xml", _CONTENT_TYPES),
                              ("_rels/.rels", _RELS),
                              ("word/document.xml", document)):
            info = zipfile.ZipInfo(name, date_time=_FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, payload.encode("utf-8"))
    return buffer.getvalue()


def extract_text(payload: bytes) -> str:
    """نصّ الوثيقة كما هو داخلها — يُستخدم للتحقق لا للعرض."""
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    paragraphs = re.findall(r"<w:p\b.*?</w:p>", xml, flags=re.S)
    lines = []
    for paragraph in paragraphs:
        runs = re.findall(r"<w:t\b[^>]*>(.*?)</w:t>", paragraph, flags=re.S)
        text = "".join(runs)
        lines.append(text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
    return "\n".join(lines)
