import base64, io, pathlib, re
from PIL import Image

SEC = pathlib.Path("/home/user/study/sections")
SHOTS = pathlib.Path("/home/user/study/evidence/shots")
OUT = pathlib.Path("/home/user/دراسة-محرك-تحرير-العقود.html")

# image map: placeholder -> (file, max_width, crop_height or None)
IMAGES = {
    "detail346":  ("lafiche_page_detail_depot2_id_346.png", 1180, 1500),
    "editor346":  ("lafiche_page_detail_depot_id_346.png", 1180, 1500),
    "clause33":   ("elkatib_type_act_33_page_clause.png", 1180, 1400),
    "modele735":  ("elkatib_type_act_33_page_clause_modele_735.png", 1180, 1400),
    "templates":  ("templates_top.png", 1180, None),
    "download":   ("download_modal.png", 1100, None),
    "adv":        ("adv_numbering.png", 1180, None),
    "team":       ("team.png", 1180, 900),
}


def encode(name, max_w, crop_h):
    p = SHOTS / name
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB")
    if crop_h:
        im = im.crop((0, 0, im.width, min(crop_h, im.height)))
    if im.width > max_w:
        h = int(im.height * max_w / im.width)
        im = im.resize((max_w, h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=78, optimize=True, progressive=True)
    b = buf.getvalue()
    print(f"  {name}: {im.size} -> {len(b)//1024} KB")
    return "data:image/jpeg;base64," + base64.b64encode(b).decode()


html = "\n".join((SEC / f).read_text(encoding="utf-8") for f in sorted(p.name for p in SEC.glob("*.html")))
print("HTML parts joined:", len(html), "chars")

for key, (fname, mw, ch) in IMAGES.items():
    uri = encode(fname, mw, ch)
    ph = "{{IMG:%s}}" % key
    if uri is None:
        print("  !! missing", fname)
        html = html.replace(ph, "")
        continue
    html = html.replace(ph, uri)

left = re.findall(r"\{\{IMG:[^}]+\}\}", html)
if left:
    print("UNRESOLVED:", left)

OUT.write_text(html, encoding="utf-8")
print("WROTE", OUT, round(OUT.stat().st_size / 1024 / 1024, 2), "MB")
