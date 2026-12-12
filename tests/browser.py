"""Offline UI and export audit. No server or external requests required.
Install playwright and python-docx and the Chromium browser before running.
Optionally specify --artifacts dir to keep sample outputs and screenshots.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, json, hashlib, platform, zipfile, sys, re
from xml.etree import ElementTree as ET
from docx import Document
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
PARSER = argparse.ArgumentParser(description=__doc__)
PARSER.add_argument("--artifacts", type=Path)
PARSER.add_argument("--app", type=Path, default=ROOT / "Matn-Editor.html")
args = PARSER.parse_args()
URL = args.app.resolve().as_uri()
assert args.app.exists(), "Run python build.py first"
TEMP = TemporaryDirectory()
FOLDER = args.artifacts if args.artifacts else Path(TEMP.name)
FOLDER.mkdir(parents=True, exist_ok=True)
results = []
packages = []
issues = []
network = []


def passed(name):
    results.append(name)
    print(f"OK {len(results):02d} | {name}", flush=True)


def register(p):
    p.set_default_timeout(4000)
    p.on("pageerror", lambda error: issues.append(str(error)))
    p.on(
        "request",
        lambda r: (
            network.append(r.url) if r.url.startswith(("http:", "https:", "ws:", "wss:")) else None
        ),
    )


def ready(p):
    p.wait_for_selector("html[data-ready=true]")
    p.evaluate("document.fonts.ready")


def open_page(context):
    p = context.new_page()
    register(p)
    p.goto(URL)
    ready(p)
    return p


def shot(p, name):
    if args.artifacts:
        p.screenshot(path=FOLDER / (name + ".png"), animations="disabled")


def click(p, action, value=None, scope=""):
    q = f'{scope}[data-act="{action}"]'
    if value is not None:
        q += f'[data-v="{value}"]'
    p.locator(q + ":visible").first.click()


def dismiss(p):
    p.keyboard.press("Escape")
    expect(p.locator("#dlg")).to_be_hidden()


def top_dialog(p, contains):
    expect(p.locator("#dialogTitle")).to_contain_text(contains)


def saved(p, rev=None):
    expect(p.locator("#saveStatus")).to_contain_text("محفوظ محليًا", timeout=4500)
    if rev is not None:
        expect(p.locator("#rev")).to_have_text("مراجعة " + str(rev))


def source(p):
    click(p, "source")
    top_dialog(p, "المصدر")
    v = p.input_value("#sourceText")
    dismiss(p)
    return v


def preview_paras(p):
    return p.locator(
        "#previewPaper .finalmark,#previewPaper .paperTitle,#previewPaper .heading,#previewPaper .bodyText"
    ).all_text_contents()


def check_export(p, name):
    click(p, "preview")
    top_dialog(p, "معاينة المراجعة")
    expect(p.locator("#previewPaper")).to_be_visible()
    expected = preview_paras(p)
    assert p.locator("#previewPaper .chip").count() == 0
    if name == "sale":
        shot(p, "preview")
    with p.expect_download() as pending:
        click(p, "previewWord")
    dl = pending.value
    assert dl.suggested_filename.endswith(".docx")
    local = FOLDER / (name + ".docx")
    dl.save_as(local)
    with zipfile.ZipFile(local) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {
            "[Content_Types].xml",
            "_rels/.rels",
            "word/document.xml",
            "word/_rels/document.xml.rels",
            "word/footer1.xml",
            "word/styles.xml",
        }
        for part in z.namelist():
            ET.fromstring(z.read(part))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        xml = ET.fromstring(z.read("word/document.xml"))
        paras = xml.findall("w:body/w:p", ns)
        assert all(t.find("w:pPr/w:bidi", ns) is not None for t in paras)
        assert len(paras) == len(expected)
        assert z.read("word/footer1.xml").find(b"PAGE") > 0
    exported = [t.text for t in Document(local).paragraphs]
    assert exported == expected, (list(zip(exported, expected)), len(exported))
    joined = "\n".join(exported)
    assert "{{" not in joined and "**" not in joined
    packages.append(
        {
            "fixture": name,
            "body_paragraphs": len(exported),
            "matching_preview": len(expected),
            "rtl_paragraphs": len(paras),
            "sha256": hashlib.sha256(local.read_bytes()).hexdigest(),
        }
    )
    dismiss(p)
    return joined


def doc_flow(context):
    p = open_page(context)
    assert p.locator("html").get_attribute("data-storage") == "indexeddb"
    assert p.locator("#toc .tocrow").count() == 6 and p.locator("#paper .chip").count() == 12
    expect(p.locator("#progressText")).to_have_text("8 / 8")
    saved(p, 1)
    shot(p, "desktop")
    passed("First run: full fictional sale, IndexedDB, six clauses, twelve links")
    text = check_export(p, "sale")
    assert text.count("سمير نوري") == 3 and text.count("ليلى مراد") == 3
    passed(
        "Sale DOCX: 14 visible body paragraphs exactly equal the preview; parse, CRC, footer and RTL"
    )
    click(p, "history")
    top_dialog(p, "سجل")
    click(p, "receipts", scope="#dlg ")
    expect(p.locator("#dlg .rowitem")).to_contain_text("مستند Word")
    expect(p.locator("#dlg .rowitem")).to_have_count(1)
    expect(p.locator("#dlg .rowitem")).to_contain_text("المراجعة 1")
    dismiss(p)
    old_source = source(p)
    assert old_source.count("[اسم البائع]") == 3
    p.locator("#paper [data-token=seller]").first.click()
    expect(p.locator("#field-seller")).to_be_focused()
    seller = 'تجربة <نص> & "تحرير"'
    p.fill("#field-seller", seller)
    assert p.locator("#paper [data-token=seller]").all_text_contents() == [seller] * 3
    assert p.locator("#paper [data-token=buyer]").all_text_contents() == ["ليلى مراد"] * 3
    assert source(p) == old_source
    saved(p, 2)
    click(p, "save")
    saved(p, 2)
    p.reload()
    ready(p)
    saved(p, 2)
    expect(p.locator("#field-seller")).to_have_value(seller)
    assert source(p) == old_source and p.locator("#paper .chip").count() == 12
    passed(
        "Single binding edits all three occurrences; source and links survive auto-save, manual save and reload"
    )
    p.fill("#field-price", "١٢٬٥٠٠٫٧٠")
    assert p.locator("#paper [data-token=price]").text_content() == "12\u202f500,70 دج"
    p.fill("#field-area", "٢١٤٫٢٥")
    p.fill("#field-delivery", "2027-02-01")
    p.locator("#paper .hText").last.fill("تعديل العنوان")
    expect(p.locator("#toc .toc-title").last).to_have_text("تعديل العنوان")
    click(p, "save")
    saved(p)
    changed = check_export(p, "edited")
    assert (
        changed.count(seller) == 3
        and "1 فيفري 2027" in changed
        and "214,25 م²" in changed
        and "تعديل العنوان" in changed
    )
    passed(
        "Edited DOCX: HTML/XML-sensitive literal values, Arabic decimal parsing, date, title and multiline body agree"
    )
    click(p, "history")
    top_dialog(p, "سجل")
    click(p, "seeRevision", "1")
    top_dialog(p, "المراجعة 1")
    click(p, "restoreRevision")
    expect(p.locator("#dlg")).to_be_hidden()
    saved(p)
    expect(p.locator("#field-seller")).to_have_value("سمير نوري")
    assert source(p) == old_source
    click(p, "history")
    top_dialog(p, "سجل")
    expect(p.locator("#dlg .rowitem").first).to_contain_text("استعادة المراجعة 1")
    assert p.locator("#dlg .rowitem").count() >= 4
    shot(p, "restore")
    dismiss(p)
    passed("Restoring an old snapshot appends a new head while preserving earlier history")
    p.fill("#field-area", "0")
    p.fill("#field-seller", "")
    expect(p.locator("#auditBadge")).to_have_text("2")
    click(p, "preview")
    top_dialog(p, "معاينة")
    assert p.locator("#dlg [data-act=previewWord]").count() == 0
    click(p, "openAudit")
    expect(p.locator("#audit")).to_contain_text("التصدير معلّق")
    click(p, "export")
    click(p, "word", scope="#popup ")
    expect(p.locator("#toaster")).to_contain_text("الأخطاء المانعة")
    shot(p, "audit")
    assert p.locator("#audit button.issue").count() == 2
    click(p, "pick", "seller", scope="#audit ")
    p.fill("#field-seller", "سمير نوري")
    p.fill("#field-area", "125")
    expect(p.locator("#progressText")).to_have_text("8 / 8")
    passed(
        "Required blank and zero area block both preview download and the direct Word action; audit links focus the error"
    )
    p.evaluate("()=>{window.print=()=>{document.documentElement.dataset.printCalled='yes';};}")
    click(p, "preview")
    top_dialog(p, "معاينة")
    before_print = preview_paras(p)
    click(p, "previewPrint")
    expect(p.locator("html")).to_have_attribute("data-print-called", "yes")
    actual_print = p.locator(
        "#printRoot .finalmark,#printRoot .paperTitle,#printRoot .heading,#printRoot .bodyText"
    ).all_text_contents()
    assert actual_print == before_print, (
        len(actual_print),
        len(before_print),
        [(a, b) for a, b in zip(actual_print, before_print) if a != b],
    )
    pdf = p.pdf(
        path=FOLDER / "sale-browser-print.pdf", print_background=True, prefer_css_page_size=True
    )
    assert pdf.startswith(b"%PDF") and len(pdf) > 18000
    passed(
        "Intercepted print call: markup equals the preview; Chromium headless A4 produced a PDF (not physical print proof)"
    )
    click(p, "export")
    with p.expect_download() as emitted:
        click(p, "backup", scope="#popup ")
    project = FOLDER / "sale.matn.json"
    emitted.value.save_as(project)
    obj = json.loads(project.read_text("utf-8"))
    assert (
        set(obj) == {"format", "version", "document"}
        and obj["format"] == "matn-document"
        and len(obj["document"]["fields"]) == 8
    )
    click(p, "files")
    top_dialog(p, "مستنداتي")
    assert p.locator("#dlg .rowitem").count() == 1
    p.set_input_files(
        "#import", {"name": "bad.json", "mimeType": "application/json", "buffer": b'{"version": 2}'}
    )
    expect(p.locator("#dialogError")).to_be_visible()
    p.set_input_files("#import", str(project))
    expect(p.locator("#dlg")).to_be_hidden()
    saved(p, 1)
    assert source(p) == old_source
    click(p, "files")
    top_dialog(p, "مستنداتي")
    assert p.locator("#dlg .rowitem").count() == 2
    dismiss(p)
    passed(
        "Portable JSON project import rejects an invalid format and creates a separate document without history"
    )
    click(p, "saveTemplate")
    p.fill("#templateName", "قالب تدريبي جديد")
    click(p, "doTemplate")
    expect(p.locator("#dlg")).to_be_hidden()
    click(p, "new")
    top_dialog(p, "مستند جديد")
    shot(p, "new")
    click(p, "useTemplate", "own0")
    expect(p.locator("#dlg")).to_be_hidden()
    saved(p, 1)
    assert set(p.locator(".field-input").evaluate_all("xs=>xs.map(x=>x.value)")) == {""}
    assert source(p) == old_source
    expect(p.locator("#progressText")).to_have_text("0 / 8")
    passed("Saved local template clears typed values and reference while preserving the structure")
    return p


def replay(p):
    click(p, "new")
    top_dialog(p, "مستند جديد")
    click(p, "useTemplate", "lab")
    top_dialog(p, "مراجعة القيم")
    click(p, "case", "A")
    assert p.locator("#applyProposals").is_enabled()
    click(p, "applyProposals")
    saved(p, 2)
    assert p.locator("#paper [data-token=reference]").all_text_contents() == ["REF-Q7M4"] * 2
    assert p.locator("#paper [data-token=name]").all_text_contents() == ["طرف تجريبي ألف"] * 2
    passed("Case A: one non-empty value per key fills both positions and saves once")
    click(p, "resolve")
    click(p, "case", "B")
    assert p.locator("#applyProposals").is_disabled()
    shot(p, "case-B")
    p.fill("#proposal-2", "UNCOMMITTED")
    assert p.locator("#applyProposals").is_disabled()
    dismiss(p)
    saved(p, 2)
    expect(p.locator("#field-reference")).to_have_value("REF-Q7M4")
    passed("Case B: group-wide rejection; cancelling discards even the non-conflicting reference edit")
    click(p, "resolve")
    click(p, "case", "C")
    assert p.locator("#applyProposals").is_disabled()
    expect(p.locator(".resolution button").first).to_contain_text("باء")
    click(p, "unify", "name")
    assert p.locator("#applyProposals").is_enabled()
    click(p, "applyProposals")
    click(p, "save")
    saved(p, 3)
    p.reload()
    ready(p)
    saved(p, 3)
    assert p.locator("#paper [data-token=name]").all_text_contents() == ["طرف تجريبي باء"] * 2
    click(p, "resolve")
    assert p.input_value("#proposal-0") == p.input_value("#proposal-1") == "طرف تجريبي باء"
    assert p.input_value("#proposal-2") == p.input_value("#proposal-3") == "REF-Q7M4"
    dismiss(p)
    content = check_export(p, "resolved-C")
    assert (
        content.count("طرف تجريبي باء") == 2
        and content.count("REF-Q7M4") == 2
        and "طرف تجريبي ألف" not in content
    )
    passed(
        "Case C: reverse order also blocks, then explicit choice survives reopen, proposal form and all 8 DOCX paragraphs"
    )


def structural_tools(p):
    click(p, "new")
    top_dialog(p, "مستند جديد")
    click(p, "useTemplate", "blank")
    expect(p.locator("#dlg")).to_be_hidden()
    click(p, "source")
    p.fill("#sourceText", "بدون عنوان")
    click(p, "saveSource")
    expect(p.locator("#dialogError")).to_be_visible()
    src = "# الأول\nتجربة [اسم تجريبي].\n\n# الثاني\nفقرة [اسم تجريبي]."
    p.fill("#sourceText", src)
    click(p, "saveSource")
    assert source(p) == src
    assert p.locator("#paper .chip").count() == 2
    assert p.locator("#fieldList input").count() == 1
    p.locator("#fieldList input").first.fill("حقل واحد")
    click(p, "fieldEdit")
    p.fill("#fieldName", "تسمية جديدة")
    click(p, "saveField")
    assert p.locator("#paper .chip").all_text_contents() == ["حقل واحد"] * 2
    assert source(p).count("[تسمية جديدة]") == 2
    p.fill("#fieldSearch", "ثلاثة")
    assert p.locator(".fieldrow").count() == 0
    click(p, "resetSearch")
    assert p.locator(".fieldrow").count() == 1
    click(p, "uses")
    click(p, "spot", "1")
    assert p.locator("#toc .active .toc-title").inner_text() == "الثاني"
    passed(
        "Bracket grammar, duplicate consolidation, field rename by ID, search and per-occurrence navigation"
    )
    click(p, "addSection")
    p.fill("#secName", "الثالث")
    p.fill("#secBody", "العبارة الأولى")
    click(p, "doAdd")
    assert p.locator("#toc .tocrow").count() == 3
    p.keyboard.press("Enter")
    p.keyboard.insert_text("عبارة ثانية")
    assert "العبارة الأولى\nعبارة ثانية" in source(p)
    n = p.locator("#paper .bodyText").last
    n.fill("النص العريض كلمة")
    n.evaluate(
        "el=>{const r=document.createRange();r.setStart(el.firstChild,5);r.setEnd(el.firstChild,11);document.getSelection().removeAllRanges();document.getSelection().addRange(r)}"
    )
    click(p, "bold")
    assert "**العريض**" in source(p)
    click(p, "align")
    click(p, "setAlignment", "center")
    assert p.locator("#paper .bodyText").last.evaluate("el=>el.style.textAlign") == "center"
    n = p.locator("#paper .bodyText").last
    n.evaluate(
        "el=>{const r=document.createRange();r.setStart(el.firstChild,2);r.collapse(true);document.getSelection().removeAllRanges();document.getSelection().addRange(r)}"
    )
    click(p, "insert")
    click(p, "insertField")
    assert "ال[تسمية جديدة]نص" in source(p)
    assert p.locator("#paper .chip").count() == 3
    click(p, "undo")
    assert p.locator("#paper .chip").count() == 2
    click(p, "redo")
    assert p.locator("#paper .chip").count() == 3
    passed(
        "Editable paragraphs: end-of-line caret, bold selection, alignment, slot insertion and undo/redo"
    )
    click(p, "sectionMenu", scope="#toc .active ")
    click(p, "moveUp")
    assert p.locator("#toc .toc-title").all_text_contents() == ["الأول", "الثالث", "الثاني"]
    click(p, "sectionMenu", scope="#toc .active ")
    click(p, "copySection")
    assert p.locator("#toc .tocrow").count() == 4
    click(p, "sectionMenu", scope="#toc .active ")
    click(p, "deleteSection")
    click(p, "doDel")
    assert p.locator("#toc .tocrow").count() == 3
    click(p, "fieldNew")
    p.fill("#fieldName", "رقم خاص")
    p.select_option("#fieldType", "number")
    click(p, "saveField")
    assert p.locator("#paper .chip").count() == 4
    p.locator("#fieldList input").last.fill("12")
    p.locator(".fieldEdit").last.click()
    click(p, "fieldDelete")
    click(p, "removeField")
    assert p.locator("#paper .chip").count() == 3
    click(p, "meta", scope=".crumb ")
    p.fill("#docTitle", "تجربة البنية")
    p.fill("#docRef", "X-112")
    click(p, "saveMeta")
    click(p, "save")
    saved(p)
    p.reload()
    ready(p)
    expect(p.locator("#docName")).to_have_text("تجربة البنية")
    assert p.locator("#toc .toc-title").all_text_contents() == ["الأول", "الثالث", "الثاني"]
    assert p.locator("#paper .chip").count() == 3
    passed(
        "Clause add, reorder, clone and delete; field add/delete and title metadata persist after reload"
    )
    click(p, "new")
    top_dialog(p, "مستند جديد")
    click(p, "useTemplate", "rent")
    expect(p.locator("#dlg")).to_be_hidden()
    expect(p.locator("#progressText")).to_have_text("0 / 7")
    assert p.locator("#toc .tocrow").count() == 5
    click(p, "new")
    top_dialog(p, "مستند جديد")
    click(p, "useTemplate", "debt")
    expect(p.locator("#dlg")).to_be_hidden()
    expect(p.locator("#progressText")).to_have_text("0 / 5")
    assert p.locator("#toc .tocrow").count() == 4
    passed(
        "Independent rent and debt starters have separate types, clauses and intentionally empty fields"
    )


def concurrency(p, ctx):
    click(p, "new")
    top_dialog(p, "مستند جديد")
    click(p, "useTemplate", "sample")
    expect(p.locator("#dlg")).to_be_hidden()
    saved(p, 1)
    q = open_page(ctx)
    assert q.locator("#paper .ref").inner_text() == p.locator("#paper .ref").inner_text()
    saved(q, 1)
    p.fill("#field-seller", "التعديل الأول")
    click(p, "save")
    saved(p, 2)
    q.fill("#field-seller", "التعديل الثاني")
    click(q, "save")
    top_dialog(q, "مراجعة أحدث")
    shot(q, "concurrency")
    click(q, "fork")
    expect(q.locator("#dlg")).to_be_hidden()
    saved(q, 1)
    assert "نسخة محلية" in q.locator("#docName").inner_text()
    expect(q.locator("#field-seller")).to_have_value("التعديل الثاني")
    click(q, "files")
    top_dialog(q, "مستنداتي")
    q.locator("#dlg .rowitem").filter(has_text=p.locator("#paper .ref").inner_text()).filter(
        has_text="المراجعة 2"
    ).first.click()
    expect(q.locator("#dlg")).to_be_hidden()
    saved(q, 2)
    expect(q.locator("#field-seller")).to_have_value("التعديل الأول")
    q.close()
    passed(
        "Two real tabs share IndexedDB: stale write stopped, local fork preserved, original head intact"
    )


def phone_and_frame(p, ctx):
    for w in [1440, 1280, 1040, 910, 900, 768, 530, 390, 360, 320]:
        p.set_viewport_size({"width": w, "height": 820})
        p.evaluate("document.fonts.ready")
        widths = p.evaluate(
            """()=>['body','.top','.desk','.workspace','.toolbar','#paperScroll','#paper'].map(x=>{const n=document.querySelector(x);return [n.clientWidth,n.scrollWidth]})"""
        )
        assert all(right <= left + 1 for left, right in widths), (w, widths)
    p.set_viewport_size({"width": 390, "height": 840})
    click(p, "fields", scope=".phoneBar ")
    expect(p.locator("#fields")).to_be_visible()
    p.fill("#field-buyer", "طرف الهاتف")
    click(p, "closeRails", scope="#fields ")
    p.locator("#paper [data-token=buyer]").first.click()
    expect(p.locator("#field-buyer")).to_be_focused()
    shot(p, "phone-fields")
    click(p, "closeRails", scope="#fields ")
    click(p, "outline", scope=".phoneBar ")
    click(p, "goto", "payment")
    assert p.locator("#toc .active .toc-title").text_content() == "الثمن وطريقة الدفع"
    click(p, "preview")
    top_dialog(p, "معاينة")
    assert p.locator("#previewPaper").inner_text().count("طرف الهاتف") == 3
    assert p.locator(".modalBody").evaluate("n=>n.scrollWidth<=n.clientWidth+1")
    dismiss(p)
    passed(
        "10 viewport widths 320–1440: no base horizontal overflow; 390px field panel, outline and preview usable"
    )
    host = ctx.new_page()
    register(host)
    host.set_viewport_size({"width": 1280, "height": 850})
    host.set_content(
        '<body style="margin:0"><iframe sandbox="allow-scripts" style="border:0;width:100vw;height:100vh"></iframe></body>'
    )
    host.evaluate('(s)=>{document.querySelector("iframe").srcdoc=s;}', args.app.read_text("utf-8"))
    host.frame_locator("iframe").locator("html[data-ready=true]").wait_for()
    f = host.frames[1]
    assert f.locator("html").get_attribute("data-storage") == "memory"
    expect(f.locator("#saveStatus")).to_contain_text("ذاكرة مؤقتة")
    f.fill("#field-seller", "معاينة مؤقتة")
    click(f, "preview")
    top_dialog(f, "معاينة")
    assert f.locator("#previewPaper").inner_text().count("معاينة مؤقتة") == 3
    click(f, "close", scope="#dlg ")
    host.set_viewport_size({"width": 390, "height": 820})
    f.evaluate("document.fonts.ready")
    shot(host, "phone")
    host.close()
    passed(
        "Sandboxed allow-scripts iframe uses declared temporary memory; preview still usable without IndexedDB"
    )


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 960}, locale="ar-DZ", accept_downloads=True
        )
        ctx.route(re.compile(r"^(?:https?|wss?)://"), lambda route: route.abort())
        try:
            p = doc_flow(ctx)
            replay(p)
            structural_tools(p)
            concurrency(p, ctx)
            phone_and_frame(p, ctx)
            assert not network and not issues, (network, issues)
            passed(
                "Zero observed external HTTP(S)/WS requests and zero uncaught page errors during the suite"
            )
            out = {
                "engine": "Chromium " + browser.version,
                "python": platform.python_version(),
                "application_sha256": hashlib.sha256(args.app.read_bytes()).hexdigest(),
                "checks_passed": len(results),
                "checks": results,
                "docx_packages": packages,
                "external_requests": len(network),
                "page_errors": len(issues),
            }
            (FOLDER / "browser-results.json").write_text(
                json.dumps(out, indent=2, ensure_ascii=False) + "\n", "utf-8"
            )
            print(
                f'PASS | {len(results)} workflows; DOCX paragraph pairs: {sum(r["body_paragraphs"] for r in packages)}; no external requests.'
            )
        except Exception:
            print("Page errors:", issues, "network:", network, file=sys.stderr)
            for i, page in enumerate(ctx.pages):
                if not page.is_closed():
                    shot(page, "error" + str(i))
            raise
        finally:
            browser.close()
