#!/usr/bin/env python3
import json
import os
import pathlib
import subprocess, time, hashlib, zipfile

# ملفات الجلسة تبقى خارج المستودع دائمًا: المسار يُقرأ من البيئة،
# والافتراضي مجلد المستخدم — وليس داخل هذا المستودع.
SESSION_PATH = os.environ.get(
    "CE_LNAUTH", os.path.expanduser("~/lnauth/session.json"))
if pathlib.Path(SESSION_PATH).resolve().is_relative_to(pathlib.Path(__file__).resolve().parents[1]):
    raise SystemExit("رفض: ملف الجلسة لا يجوز أن يكون داخل المستودع")
ST = json.load(open(SESSION_PATH))
COOK = "; ".join(f"{c['name']}={c['value']}" for c in ST["cookies"])
OUT = pathlib.Path("/home/user/contract-engine/assets/templates/source")
OUT.mkdir(parents=True, exist_ok=True)

ITEMS = [
 ("acte",             "أصل العقد",            "outputpdf/act_templates/acte.docx"),
 ("copie_acte",       "نسخة العقد",           "outputpdf/act_templates/copieActe.docx"),
 ("extrait",          "المستخرج",             "outputpdf/act_templates/extrait.docx"),
 ("attistation",      "شهادة البيع",          "outputpdf/act_templates/attistation.docx"),
 ("publication",      "إجراء الشهر",          "outputpdf/act_templates/publication.docx"),
 ("fiscale",          "الوضعية الجبائية",     "outputpdf/act_templates/fiscale.docx"),
 ("hypoth",           "قيد الرهن",            "outputpdf/act_templates/hypoth.docx"),
 ("boal",             "BOAL",                 "outputpdf/act_templates/BOAL.docx"),
 ("proce_verbal",     "الصيغة التنفيذية",     "outputpdf/act_templates/proce_verbal.docx"),
 ("extrait_donation", "مستخرج الهبات",        "outputpdf/act_templates/extrait_donation.docx"),
 ("extrait_location", "مستخرج الإيجارات",     "outputpdf/act_templates/extrait_location.docx"),
 ("recu_depot",       "وصل إستلام الوديعة",   "outputpdf/act_templates/recu_depot.docx"),
 ("recu_compta",      "وصل حساب العقد",       "outputpdf/act_templates/recu_compta.docx"),
 ("br4bis",           "طلب PR4BIS",           "outputpdf/act_templates/br4bis.docx"),
 ("fiche_versement_ar","بطاقة الدفع بالعربية","outputpdf/act_templates/fiche_versement_ar.docx"),
 ("fiche_versement",  "بطاقة الدفع بالفرنسية","outputpdf/act_templates/fiche_versement.docx"),
 ("bulletin_versement","قسيمة الإيداع",       "outputpdf/act_templates/BULLETIN_VERSEMENT.docx"),
]

manifest = []
for key, label, url in ITEMS:
    dst = OUT / f"{key}.docx"
    if dst.exists():
        print("skip (exists)", key)
    else:
        subprocess.run(["curl", "-s", "-L", "--max-time", "60", "-b", COOK,
                        "-o", str(dst), f"https://app.localnotaire.com/{url}"], capture_output=True)
        time.sleep(1.6)          # وتيرة هادئة على المرجع
    raw = dst.read_bytes()
    ok = raw[:2] == b"PK"
    sha = hashlib.sha256(raw).hexdigest()
    parts = zipfile.ZipFile(dst).namelist() if ok else []
    print(f"{key:20s} {len(raw):7d}B zip={ok} parts={len(parts)}")
    manifest.append({"key": key, "label": label, "reference_path": url, "file": dst.name,
                     "bytes": len(raw), "sha256": sha, "is_docx_zip": ok})

(OUT.parent / "manifest_source.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print("manifest written:", len(manifest))
