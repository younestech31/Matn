import sys, re, pathlib
from playwright.sync_api import sync_playwright

# usage: text.py URL outname [selector]
url, name = sys.argv[1], sys.argv[2]
sel = sys.argv[3] if len(sys.argv) > 3 else "body"
out = pathlib.Path("/home/user/study/evidence/txt")
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    ctx = b.new_context(storage_state="/home/user/lnauth/session.json",
                        viewport={"width": 1440, "height": 900}, locale="ar-DZ")
    pg = ctx.new_page()
    pg.goto(url if url.startswith("http") else "https://app.localnotaire.com" + url,
            wait_until="load", timeout=60000)
    pg.wait_for_timeout(2500)
    txt = pg.inner_text(sel)
    txt = re.sub(r'\n{3,}', '\n\n', txt)
    (out / (name + ".txt")).write_text(txt, encoding="utf-8")
    print(f"[saved {name}.txt  {len(txt)} chars]")
    b.close()
