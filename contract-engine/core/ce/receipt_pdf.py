"""وصل التسليم على A4: تصميم مطبعي لا «نصّ بديل».

المراجعة قالت إن ملف PDF «سليم بصريًا لكن تنسيقه بسيط ويحتاج إلى تطوير حتى
يصبح وثيقة مهنية». هذا الملف هو ذلك التطوير: ترويسة المكتب، شريط عنوان، جدول
حقول بخطوط منقّطة، خانة توقيع، وتذييل يحمل رقم الطبعة والبصمة.

القاعدة التي لا تُخالف: كل نص يُشكَّل ويُقلَب للعرض (arabic_reshaper + bidi)
قبل الرسم، وإلا خرجت العربية مفكّكة.
"""
from __future__ import annotations

import datetime as _dt
import os
import pathlib
import re

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)

INK = (26, 26, 26)
ACCENT = (15, 61, 51)
RULE = (170, 170, 170)
SOFT = (120, 120, 120)


_LATIN_RUN = re.compile(r"[0-9A-Za-z][0-9A-Za-z .:/\\-]*")


def _isolate(text: str) -> str:
    """يُحيط المقاطع اللاتينية/الرقمية بعلامتي LRE/PDF حتى لا يُقلب ترتيبها."""
    return _LATIN_RUN.sub(lambda m: "\u202a" + m.group(0).rstrip() + "\u202c"
                          + " " * (len(m.group(0)) - len(m.group(0).rstrip())), text)


def _shape(text: str) -> str:
    """تشكيل عربي + ترتيب ثنائي الاتجاه، مع عزل الأرقام عن النص العربي.

    بلا العزل يخرج «041 00 00 00» معكوسًا (‏«00 00 00 041») لأن الأرقام تُعامل
    كمقطع محايد داخل جملة عربية.
    """
    if not text:
        return ""
    isolated = _isolate(text)
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError:  # pragma: no cover
        return isolated
    return get_display(arabic_reshaper.reshape(isolated))


def _wrap(value: str, width: int) -> list[str]:
    """تقسيم طويل على حدود الكلمات — يُختبر بلا PDF."""
    words, lines, current = (value or "").split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _pick_font() -> str:
    for path in FONT_CANDIDATES:
        if pathlib.Path(path).is_file():
            return path
    windows_fonts = os.environ.get("WINDIR")
    if windows_fonts:
        for name in ("arial.ttf", "arialbd.ttf"):
            path = pathlib.Path(windows_fonts) / "Fonts" / name
            if path.is_file():
                return str(path)
    raise RuntimeError("لا يوجد خط عربي متاح لتصميم الوصل")


def render_pdf(meta: dict) -> bytes:
    """يرسم الوصل على صفحة A4 واحدة ويعيد بايتات PDF.

    ``meta`` يتوقّع: office_name, office_addr, document_title, subtitle,
    fields [(label, value)], note, signature_labels [..], footer, print_no,
    digest, issued_at
    """
    from fpdf import FPDF

    pdf = FPDF(format="A4", unit="mm")
    pdf.set_auto_page_break(False)
    pdf.set_margins(15, 12, 15)
    pdf.add_page()
    font = _pick_font()
    pdf.add_font("ce", "", font)
    pdf.add_font("ce", "B", font)

    def text(x: float, y: float, value: str, *, size: int = 10, bold: bool = False,
             align: str = "R", color: tuple[int, int, int] = INK,
             width: float = 180.0) -> None:
        pdf.set_font("ce", "B" if bold else "", size)
        pdf.set_text_color(*color)
        pdf.set_xy(x, y)
        pdf.cell(width, 6, _shape(value), align=align)

    # ------------------------------- إطار الصفحة
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.8)
    pdf.rect(8, 8, 194, 281)
    pdf.set_line_width(0.2)
    pdf.set_draw_color(*RULE)
    pdf.rect(10, 10, 190, 277)

    # ------------------------------- الترويسة
    text(15, 14, meta.get("office_name", ""), size=15, bold=True, color=ACCENT, width=180)
    line = meta.get("office_line", "")
    if line:
        text(15, 21, line, size=8.5, color=SOFT)
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.5)
    pdf.line(15, 27, 195, 27)

    # شريط العنوان
    pdf.set_fill_color(*ACCENT)
    pdf.rect(15, 31, 180, 11, style="F")
    pdf.set_font("ce", "B", 13)
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(15, 32)
    pdf.cell(180, 9, _shape(meta.get("document_title", "وصل تسليم")), align="C")
    subtitle = meta.get("subtitle", "")
    if subtitle:
        pdf.set_font("ce", "B", 9)
        pdf.set_text_color(*ACCENT)
        pdf.set_xy(15, 44)
        pdf.cell(180, 6, _shape(subtitle), align="C")
        top = 52
    else:
        top = 47

    # ------------------------------- جدول الحقول
    label_w, value_w = 52, 128
    y = top
    for label, value in meta.get("fields", []):
        pdf.set_draw_color(*RULE)
        pdf.set_line_width(0.15)
        pdf.line(15, y + 6.5, 195, y + 6.5)
        pdf.set_fill_color(247, 247, 244)
        pdf.rect(143, y, label_w, 6.5, style="F")   # عمود التسمية يمينًا
        text(143, y + 0.6, label, size=9, bold=True, color=ACCENT, width=label_w)
        chunks = _wrap(str(value), 68)
        text(15, y + 0.6, chunks[0], size=9.5, width=value_w)
        for extra in chunks[1:]:
            y += 5.6
            text(15, y + 0.6, extra, size=9.5, width=value_w)
        y += 6.5

    # ------------------------------- بيان الاستلام
    statement = meta.get("statement", "")
    if statement:
        y += 5
        pdf.set_draw_color(*ACCENT)
        pdf.set_line_width(0.3)
        pdf.set_fill_color(250, 250, 247)
        pdf.rect(15, y, 180, 14, style="DF")
        text(19, y + 2.4, statement, size=9.5, bold=True, width=172)
        y += 17

    # ------------------------------- ملاحظة
    note = meta.get("note", "")
    if note:
        y += 3
        pdf.set_draw_color(*RULE)
        pdf.rect(15, y, 180, 12)
        text(17, y + 1.2, "ملاحظة", size=8.5, bold=True, color=ACCENT, width=176)
        text(17, y + 5.6, note, size=8.5, width=176)
        y += 15

    # ------------------------------- خانة الملاحظات اليدوية
    # الفراغ بين الجدول والتوقيع ليس زخرفة: هو المكان الذي يكتب فيه الموظّف
    # ملاحظة التسليم بخط اليد، فيُرسم مُسطَّرًا بدل أن يبقى أبيض.
    box_top = y + 8
    box_bottom = 205
    if box_bottom - box_top >= 24:
        pdf.set_draw_color(*RULE)
        pdf.set_line_width(0.25)
        pdf.rect(15, box_top, 180, box_bottom - box_top)
        text(19, box_top + 1.5, "ملاحظات التسليم (تُكتب بخط اليد عند الحاجة)",
             size=8, color=SOFT, width=172)
        line_y = box_top + 10
        pdf.set_draw_color(222, 222, 218)
        while line_y <= box_bottom - 6:
            pdf.line(19, line_y, 191, line_y)
            line_y += 9

    # ------------------------------- التوقيعات
    y = 222
    for index, label in enumerate(meta.get("signature_labels", ["توقيع المستلم"])):
        x = 15 + index * 92
        pdf.set_draw_color(*RULE)
        pdf.line(x, y, x + 80, y)
        text(x, y + 1.5, label, size=8.5, color=SOFT, width=80, align="L")
        text(x, y + 7, "الاسم والتاريخ", size=7.5, color=SOFT, width=80, align="L")

    # ------------------------------- التذييل
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.3)
    pdf.line(15, 268, 195, 268)
    footer = meta.get("footer", "")
    text(15, 270, footer, size=7.5, color=SOFT)
    meta_line = (f"طبعة رقم {meta.get('print_no', 1)} · بصمة {meta.get('digest', '')[:32]} · "
                 f"{meta.get('issued_at', '')}")
    text(15, 274.5, meta_line, size=7, color=SOFT)

    out = pdf.output()
    return bytes(out)


def issued_stamp() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
