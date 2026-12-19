import sys, json, re, pathlib
from playwright.sync_api import sync_playwright

SHOTS = pathlib.Path("/home/user/study/evidence/shots")
HTML = pathlib.Path("/home/user/study/evidence/html")
SHOTS.mkdir(parents=True, exist_ok=True)
HTML.mkdir(parents=True, exist_ok=True)


def slug(u):
    s = re.sub(r'[^a-zA-Z0-9]+', '_', u.replace('https://app.localnotaire.com', '')).strip('_')
    return s[:80] or 'root'


urls = sys.argv[1:]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = b.new_context(storage_state="/home/user/lnauth/session.json",
                        viewport={"width": 1440, "height": 900}, locale="ar-DZ", timezone_id="Africa/Algiers")
    pg = ctx.new_page()
    for u in urls:
        if not u.startswith('http'):
            u = "https://app.localnotaire.com" + u
        s = slug(u)
        try:
            pg.goto(u, wait_until="load", timeout=60000)
            pg.wait_for_timeout(2500)
            title = pg.title()
            pg.screenshot(path=str(SHOTS / (s + ".png")), full_page=True)
            (HTML / (s + ".html")).write_text(pg.content(), encoding="utf-8")
            info = pg.evaluate("""()=>{
              const q=s=>[...document.querySelectorAll(s)];
              return {
                h: q('h1,h2,h3,h4').map(e=>e.innerText.trim().replace(/\\s+/g,' ')).filter(Boolean).slice(0,30),
                forms: q('form').map(f=>({a:f.getAttribute('action'),m:f.method,
                   els:[...f.elements].map(e=>({t:e.tagName,ty:e.type,n:e.name,i:e.id,ph:e.placeholder}))})),
                btns: q('button,.btn,input[type=submit]').map(e=>e.innerText||e.value).map(t=>t.trim().replace(/\\s+/g,' ')).filter(Boolean).slice(0,40),
                tables: q('table').map(t=>({id:t.id,cls:t.className,ncols:t.rows[0]?t.rows[0].cells.length:0,nrows:t.rows.length,
                   head:t.rows[0]?[...t.rows[0].cells].map(c=>(c.innerText||'').trim().slice(0,25)):[]})).slice(0,6),
                iframes: q('iframe').map(e=>e.src),
                scripts: q('script[src]').map(e=>e.getAttribute('src')).slice(0,25),
                canvases: q('canvas').length
              }}""")
            print("=" * 100)
            print("URL:", u, "| TITLE:", title, "| FINAL:", pg.url)
            print("H:", info["h"])
            print("TABLES:", json.dumps(info["tables"], ensure_ascii=False))
            print("SCRIPTS:", info["scripts"])
            if info["forms"]:
                print("FORMS:", json.dumps(info["forms"], ensure_ascii=False)[:1500])
            print("BTNS:", info["btns"][:25])
            print("BODY:", re.sub(r'\s+', ' ', pg.inner_text("body"))[:900])
        except Exception as e:
            print("!! ERROR", u, e)
    ctx.storage_state(path="/home/user/lnauth/session.json")
    b.close()
