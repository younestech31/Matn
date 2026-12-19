import re, json, pathlib
from playwright.sync_api import sync_playwright

OUT = pathlib.Path("/home/user/study/evidence")
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = b.new_context(storage_state="/home/user/lnauth/session.json",
                        viewport={"width": 1500, "height": 950}, locale="ar-DZ")
    pg = ctx.new_page()
    pg.goto("https://app.localnotaire.com/lafiche?page=detail_depot&id=346", wait_until="load", timeout=60000)
    pg.wait_for_timeout(3500)

    # 1) variables form modal
    pg.get_by_text("استمارة المتغيرات", exact=False).first.click()
    pg.wait_for_timeout(2500)
    pg.screenshot(path=str(OUT / "shots/vars_form.png"), full_page=False)
    info = pg.evaluate("""()=>{
       const m=[...document.querySelectorAll('.modal')].find(e=>getComputedStyle(e).display!=='none');
       if(!m) return null;
       return {title:(m.querySelector('.modal-title')||{}).innerText,
         inputs:[...m.querySelectorAll('input,select,textarea')].slice(0,25).map(e=>({n:e.name,id:e.id,t:e.type,cls:(e.className||'').slice(0,40)})),
         rows:[...m.querySelectorAll('tr')].slice(0,4).map(r=>[...r.cells].map(c=>(c.innerText||'').trim().slice(0,30))),
         head:(m.querySelector('thead')||{}).innerText,
         selects:[...m.querySelectorAll('select')].slice(0,3).map(s=>({n:s.name,opts:[...s.options].map(o=>o.text.trim()).slice(0,15)})),
         buttons:[...m.querySelectorAll('button')].map(e=>(e.innerText||'').trim()).filter(Boolean)
       }}""")
    print("=== VARIABLES MODAL ===")
    print(json.dumps(info, ensure_ascii=False, indent=1)[:3500])
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(1200)

    # 2) download/open modal
    try:
        pg.click("button[data-target='#download_elkatib_v4']")
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(OUT / "shots/download_modal.png"), full_page=False)
        print("\n=== DOWNLOAD MODAL ===")
        print(pg.evaluate("""()=>{const m=[...document.querySelectorAll('.modal')].find(e=>e.id==='download_elkatib_v4');
            return m? m.innerText.slice(0,2500):'none'}"""))
        print(pg.evaluate("""()=>{const m=[...document.querySelectorAll('.modal')].find(e=>e.id==='download_elkatib_v4');
            return m? JSON.stringify([...m.querySelectorAll('a,button')].map(e=>({t:(e.innerText||'').trim().slice(0,40), h:e.getAttribute('href'), cls:(e.className||'').toString().slice(0,50)})),null,1).slice(0,3000):''}"""))
    except Exception as e:
        print("download modal err", e)

    # 3) open file modal
    try:
        pg.keyboard.press("Escape"); pg.wait_for_timeout(800)
        pg.click("button[data-target='#open_elkatib_v4']")
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(OUT / "shots/open_modal.png"), full_page=False)
        print("\n=== OPEN MODAL ===")
        print(pg.evaluate("""()=>{const m=[...document.querySelectorAll('.modal')].find(e=>e.id==='open_elkatib_v4');
            return m? m.innerText.slice(0,2000):'none'}"""))
    except Exception as e:
        print("open modal err", e)
    ctx.storage_state(path="/home/user/lnauth/session.json")
    b.close()
