#!/usr/bin/env python3
"""توليد لقطات الواجهة آليًا (headless) — تُستخدم كأدلة في docs/screenshots."""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
MAIN = ROOT / "apps" / "desktop" / "main.py"

SHOTS = [
    ("01-dashboard.png", ["--screenshot-tab", "0"]),
    ("02-deposits.png", ["--screenshot-tab", "1"]),
    ("03-file-documents.png", ["--screenshot-tab", "2", "--screenshot-file", "1"]),
    ("04-authoring.png", ["--screenshot-tab", "2", "--screenshot-file", "1",
                          "--screenshot-subtab", "2"]),
    ("05-preview.png", ["--screenshot-tab", "2", "--screenshot-file", "1",
                        "--screenshot-subtab", "3"]),
    ("06-library.png", ["--screenshot-tab", "4"]),
    ("07-settings.png", ["--screenshot-tab", "5"]),
    ("08-review.png", ["--screenshot-tab", "3"]),
    ("09-timeline.png", ["--screenshot-tab", "2", "--screenshot-file", "1",
                         "--screenshot-subtab", "5"]),
]


def prepare(data_dir: str) -> None:
    """تهيئة بيانات وهمية مرة واحدة، وإضافة ملف ناقص الوثائق ليُظهر لقط 02 متابعة النواقص."""
    sys.path.insert(0, str(ROOT / "core"))
    from ce.service import Engine

    engine = Engine(data_dir)
    if not engine.depots.all():
        engine.seed_demo_full()
    if len(engine.depots.all()) < 3:
        depot_id = engine.create_depot(
            party1="سعاد بن عمر", party2="كريم حداد", type_label="بيع عقار",
            declared_value=12500000, note="ملف قيد الاستقبال — ينقصه 6 وثائق")
        missing = engine.missing_documents(depot_id)
        print(f"ok  ملف ناقص #{depot_id} ينقصه {len(missing)} وثائق")
    # تواريخ استلام متباعدة كي تُظهر اللقطات عمود «أيام» وتنبيه التأخّر
    for depot_id, received_at in ((1, "2026-11-10"), (2, "2026-11-02"), (3, "2026-12-16")):
        if engine.depots.get(depot_id):
            engine.depots.update(depot_id, received_at=received_at)
    # متابعة مسجّلة + موعد حان: تُظهر بطاقة «تذكيرات اليوم» وسجل المتابعة
    if not engine.followup_history(1):
        engine.log_followup(1, kind="call", contact="سعاد بن عمر", outcome="answered",
                            note="وعدت بإحضار بطاقة التعريف خلال أسبوع")
    # ملف في المراجعة يُظهر طابور المراجعة بحالته الحقيقية
    engine.install_library()          # بوابة المراجعة تُصيِّر القالب، فهو مطلوب
    review_depot = engine.create_depot(party1="ليلى مرابط", party2="ياسين بلقاسم",
                                       type_label="بيع عقار", received_at="2026-12-14")
    for label in engine.missing_documents(review_depot):
        engine.attach_document(review_depot, label, "piece.pdf", b"%PDF-1.4 demo")
    from ce import lifecycle as _lc
    if engine.depot(review_depot)["state"] == _lc.DEPOSIT:
        engine.advance(review_depot, _lc.READY)
    engine.index_acte(review_depot, act_date="2026-12-14")
    engine.start_draft(review_depot, markdown=(
        "# موضوع العقد\nبيع العقار [موضوع العقد] بثمن [الثمن] دج.\n\n"
        "# التزامات الأطراف\nيلتزم الطرف الأول [الطرف الأول] بأداء المبلغ.\n"))
    engine.set_variable(review_depot, "موضوع العقد", "بيع عقار محبوس مخصص للسكن", vtype="text")
    engine.set_variable(review_depot, "الثمن", "٣٬٥٠٠٬٠٠٠٫٠٠", vtype="amount")
    if engine.find_person_by_full_name("ليلى مرابط") is None:
        engine.create_person(kind="natural", first_name="ليلى", last_name="مرابط",
                             father_name="عمر", mother_name="نادية",
                             birth_date="1987-04-21", birth_place="وهران")
    engine.set_variable(review_depot, "الطرف الأول", "ليلى مرابط", vtype="person")
    if engine.depot(review_depot)["state"] == _lc.DRAFTED:
        engine.advance(review_depot, _lc.REVIEW)

    # مسوّدة محرَّرة مع لقطات نصّ: تُظهر بطاقة «لقطات النصّ» وجاهزية المسوّدة
    acte = engine.actes.by_depot(1)
    if acte and engine.brouillons.by_acte(acte["id"]):
        engine.save_draft(1, engine.brouillon_view(1)["draft"]["markdown"]
                          + "\n# بند إضافي\nحُرِّر بعد مراجعة أولى.\n",
                          reason="تعديل بعد ملاحظة المراجع")
    if not engine.followup_history(2):
        engine.log_followup(2, kind="call", contact="كريم حداد", outcome="no_answer",
                            note="الهاتف مغلق — يُعاد الاتصال", next_action_at="2026-11-20")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="/tmp/ce-shots")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    prepare(args.data_dir)
    env = {"QT_QPA_PLATFORM": "offscreen", "PATH": "/usr/bin:/bin:/usr/local/bin",
           "HOME": str(pathlib.Path.home())}
    for name, extra in SHOTS:
        target = OUT / name
        cmd = [sys.executable, str(MAIN), "--data-dir", args.data_dir,
               "--screenshot", str(target)] + extra
        if name == "01-dashboard.png":
            cmd.insert(-len(extra) - 2, "--demo")
        subprocess.run(cmd, cwd=str(MAIN.parent), env=env, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(("ok  " if target.exists() else "FAIL") + f" {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
