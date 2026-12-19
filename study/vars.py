import re, json, pathlib
from playwright.sync_api import sync_playwright

OUT = pathlib.Path("/home/user/study/evidence")
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = b.new_context(storage_state="/home/user/lnauth/session.json",
                        viewport={"width": 1500, "height": 950}, locale="ar-DZ")
    pg = ctx.new_page()
    pg.goto("https://app.localnotaire.com/lafiche?page=detail_depot&id=346",
            wait_until="load", timeout=60000)
    pg.wait_for_timeout(3500)
    # find toolbar buttons
    btns = pg.evaluate("""()=>[...document.querySelectorAll('button,a,li')].map(e=>({
        tag:e.tagName, id:e.id, cls:(e.className||'').toString().slice(0,70),
        t:(e.innerText||'').trim().replace(/\\s+/g,' ').slice(0,40),
        dt:e.getAttribute('data-toggle'), dtg:e.getAttribute('data-target')||e.getAttribute('href')
      })).filter(x=>x.t && (x.t.includes('استمارة')||x.t.includes('متغير')||x.t.includes('حفظ')||x.t.includes('فتح')||x.t.includes('مساعد')))""")
    print(json.dumps(btns, ensure_ascii=False, indent=1))
    # click variables form
    try:
        pg.get_by_text("استمارة المتغيرات", exact=False).first.click(timeout=8000)
        pg.wait_for_timeout(3000)
        pg.screenshot(path=str(OUT / "shots/vars_form.png"), full_page=True)
        print("\n=== AFTER CLICK: modal text ===")
        print(pg.evaluate("""()=>{const m=[...document.querySelectorAll('.modal')].filter(e=>e.offsetParent!==null||getComputedStyle(e).display!=='none');
          return m.map(e=>e.innerText.slice(0,1500)).join('\\n---\\n')}"""))
        print("\n=== modal inputs ===")
        print(pg.evaluate("""()=>JSON.stringify([...document.querySelectorAll('.modal input,.modal select,.modal textarea')].map(e=>({n:e.name,id:e.id,t:e.type,ph:e.placeholder,v:(e.value||'').slice(0,40)})),null,1)""")[:4000])
    except Exception as e:
        print("click failed:", e)
    # dump editor JS hints
    html = pg.content()
    (OUT / "html/editor346_full.html").write_text(html, encoding="utf-8")
    print("\n=== endpoints in editor page ===")
    for m in sorted(set(re.findall(r'["\']((?:ajax|/ajax|outputpdf|/file_elkatib)[^"\']{2,70})["\']', html))):
        print(m)
    ctx.storage_state(path="/home/user/lnauth/session.json")
    b.close()
