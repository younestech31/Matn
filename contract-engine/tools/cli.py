#!/usr/bin/env python3
"""Headless CLI for the contract engine (the same façade the desktop uses).

Examples
    python3 tools/cli.py library            # install + verify the 26 document types
    python3 tools/cli.py parity             # reconciliation report
    python3 tools/cli.py demo               # create a fictional demo act
    python3 tools/cli.py render 1 acte out.docx
    python3 tools/cli.py flow 1             # walk the whole lifecycle head-less
    python3 tools/cli.py audit              # verify the append-only hash chain
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from ce import lifecycle  # noqa: E402
from ce.crypto import CryptoError, LockedError  # noqa: E402
from ce import limits
from ce.service import Engine, EngineError  # noqa: E402


def build(args) -> Engine:
    engine = Engine(data_dir=args.data_dir,
                    source_dir=ROOT / "assets" / "templates" / "source")
    engine.install_library()
    passphrase = os.environ.get("CE_PASSPHRASE")
    if passphrase and engine.locked:
        engine.unlock_encryption(passphrase)
    return engine


def cmd_crypto(engine: Engine, args) -> int:
    """Operational check for REQ-SEC-06: enable / unlock / report."""
    if args.setup:
        info = engine.setup_encryption(args.setup)
        print(json.dumps(info, ensure_ascii=False, indent=2))
    elif args.rotate:
        try:
            info = engine.rotate_passphrase(args.rotate[0], args.rotate[1])
        except EngineError as exc:
            print(f"FAIL {exc}")
            return 2
        print("تم تغيير عبارة المرور — الملفات لم تُمَسّ")
        print(json.dumps(info, ensure_ascii=False, indent=2))
    elif args.unlock:
        try:
            engine.unlock_encryption(args.unlock)
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL {exc}")
            return 3      # رمز =3 لكل فشل خزنة (مقفلة/عبارة خاطئة)
    status = engine.encryption_status()
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


def cmd_check(engine: Engine, args) -> int:
    """Selftest تشغيلي: الحكم يأتي من المحرّك وحده (Engine.health_check)."""
    report = engine.health_check(allow_unencrypted=bool(args.allow_unencrypted))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Contract Engine CLI")
    parser.add_argument("--data-dir", default="/tmp/ce-cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("library")
    sub.add_parser("parity")
    sub.add_parser("demo")
    sub.add_parser("audit")
    sub.add_parser("info")
    check = sub.add_parser("check")
    check.add_argument("--allow-unencrypted", action="store_true",
                       help="لبيانات العرض فقط: لا تُعدّ قاعدة غير مشفّرة فشلًا")

    today_cmd = sub.add_parser("today", help="ما العمل الآن (قائمة عمل مرتّبة)".split(" (")[0])
    today_cmd.add_argument("--limit", type=int, default=8)

    limits_cmd = sub.add_parser("limits", help="حدود النظام المعلنة (ما لا يفعله)")
    limits_cmd.add_argument("--markdown", action="store_true",
                            help="إخراج ملف الوثائق بدل JSON")
    limits_cmd.add_argument("--out", default=None)

    crypto = sub.add_parser("crypto")
    crypto.add_argument("--setup", metavar="PASSPHRASE", default=None)
    crypto.add_argument("--unlock", metavar="PASSPHRASE", default=None)
    crypto.add_argument("--rotate", nargs=2, metavar=("OLD", "NEW"), default=None,
                        help="تغيير عبارة المرور بعد التحقق من القديمة")

    chain = sub.add_parser("chain")

    tpl = sub.add_parser("template-check")
    tpl.add_argument("path")

    render = sub.add_parser("render")
    render.add_argument("depot_id", type=int)
    render.add_argument("template", default="acte", nargs="?")
    render.add_argument("out", nargs="?")
    render.add_argument("--strict", action="store_true")

    reminders = sub.add_parser("reminders", help="تذكيرات النواقص المستحقة")
    reminders.add_argument("--as-of", default=None, help="تاريخ الحساب (YYYY-MM-DD)")

    follow = sub.add_parser("followup", help="سجل متابعة النواقص لكل ملف")
    follow.add_argument("depot_id", type=int, nargs="?")
    follow.add_argument("--kind", default="call",
                        choices=["call", "sms", "letter", "visit", "note"])
    follow.add_argument("--outcome", default="",
                        choices=["", "answered", "no_answer", "promised", "sent", "other"])
    follow.add_argument("--contact", default="")
    follow.add_argument("--note", default="")
    follow.add_argument("--next", dest="next_action_at", default="")
    follow.add_argument("--policy", nargs=2, metavar=("STALE_DAYS", "REMINDER_DAYS"),
                        help="ضبط سياسة المتابعة للمكتب")

    backup = sub.add_parser("backup", help="نسخة احتياطية موثّقة")
    backup.add_argument("--out", required=True)
    backup.add_argument("--zip", action="store_true",
                        help="حاوية ZIP صريحة (مرفوضة إن كان التشفير مفعّلًا)")

    restore = sub.add_parser("restore", help="استعادة مع تحقّق كامل من البصمات")
    restore.add_argument("--from", dest="source", required=True)
    restore.add_argument("--to", dest="target", required=True)
    restore.add_argument("--passphrase", default=None)

    review = sub.add_parser("review", help="طابور المراجعة: الاعتماد أو الإعادة بسبب")
    review.add_argument("--queue", action="store_true")
    review.add_argument("--submit", type=int, default=None, metavar="DEPOT",
                        help="إحالة المسوّدة إلى المراجعة")
    review.add_argument("--approve", type=int, default=None, metavar="DEPOT")
    review.add_argument("--return", dest="return_depot", type=int, default=None,
                        metavar="DEPOT")
    review.add_argument("--reason", default="")
    review.add_argument("--signer", default="local")

    draft = sub.add_parser("draft", help="المسوّدة: الجاهزية، اللقطات، الاستعادة")
    draft.add_argument("depot_id", type=int)
    draft.add_argument("--check", action="store_true", help="جاهزية المسوّدة (نصّ عربي)")
    draft.add_argument("--history", action="store_true", help="لقطات النصّ")
    draft.add_argument("--show", type=int, metavar="N", default=None,
                       help="نصّ اللقطة N وفرقها")
    draft.add_argument("--restore", type=int, metavar="N", default=None,
                       help="استعادة اللقطة N كلقطة جديدة")
    draft.add_argument("--set", nargs=2, metavar=("NAME", "VALUE"), default=None,
                       help="تعبئة متغير")
    draft.add_argument("--type", dest="vtype", default=None)

    receipt_cmd = sub.add_parser("receipt", help="وصل تسليم قابل للطبع (DOCX)")
    receipt_cmd.add_argument("depot_id", type=int)
    receipt_cmd.add_argument("--delivery", type=int, required=True)
    receipt_cmd.add_argument("--out", default=None)
    receipt_cmd.add_argument("--pdf", action="store_true",
                             help="طبع الوصل A4 كـPDF (لا يزيد رقم الطبعة)")
    receipt_cmd.add_argument("--history", action="store_true",
                             help="سجل طبعات هذا الوصل (لا يطبع نسخة جديدة)")

    flow = sub.add_parser("flow")
    flow.add_argument("depot_id", type=int)
    flow.add_argument("--out-dir", default=None)

    args = parser.parse_args(argv)
    try:
        return _dispatch(parser, args)
    except LockedError as exc:
        print(f"LOCKED {exc}\n"
              "       استخدم CE_PASSPHRASE=<عبارة المرور> أو: cli.py crypto --unlock …")
        return 3
    except CryptoError as exc:
        print(f"CRYPTO {exc}")
        return 3
    except EngineError as exc:
        print(f"ERROR {exc}")
        return 2


def _dispatch(parser, args) -> int:
    engine = build(args)

    if args.cmd == "library":
        result = engine.install_library()
        print(json.dumps(result.__dict__, ensure_ascii=False, indent=2))
    elif args.cmd == "parity":
        print(json.dumps(engine.parity(), ensure_ascii=False, indent=2))
    elif args.cmd == "demo":
        depot = engine.seed_demo_full()
        print(f"demo depot={depot} state={engine.depot(depot)['state']}")
    elif args.cmd == "info":
        print(json.dumps(engine.system_info(), ensure_ascii=False, indent=2))
    elif args.cmd == "check":
        return cmd_check(engine, args)
    elif args.cmd == "today":
        print(json.dumps(engine.work_queue(limit=args.limit),
                         ensure_ascii=False, indent=2))
        return 0
    elif args.cmd == "limits":
        if args.markdown:
            body = limits.as_markdown()
            if args.out:
                pathlib.Path(args.out).write_text(body, encoding="utf-8")
                print(json.dumps({"written": args.out, "bytes": len(body)},
                                 ensure_ascii=False, indent=2))
            else:
                print(body, end="")
            return 0
        print(json.dumps(engine.limits(), ensure_ascii=False, indent=2))
        return 0
    elif args.cmd == "crypto":
        return cmd_crypto(engine, args)
    elif args.cmd == "template-check":
        report = engine.check_template_bytes(pathlib.Path(args.path).read_bytes(),
                                             pathlib.Path(args.path).name)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 2
    elif args.cmd == "chain":
        result = engine.verify_numbering_chain()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    elif args.cmd == "audit":
        ok, message = engine.verify_audit()
        print(("OK " if ok else "BROKEN ") + message)
        return 0 if ok else 2
    elif args.cmd == "render":
        payload, report = engine.render_preview(args.depot_id, args.template)
        out = pathlib.Path(args.out or f"/tmp/{args.template}.docx")
        out.write_bytes(payload)
        print(json.dumps(report.summary(), ensure_ascii=False, indent=2))
        print(f"written: {out} ({len(payload):,} bytes)")
    elif args.cmd == "reminders":
        data = engine.reminders(as_of=args.as_of)
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return 0
    elif args.cmd == "followup":
        if args.policy:
            print(json.dumps(engine.set_followup_settings(
                stale_days=int(args.policy[0]), reminder_days=int(args.policy[1])),
                ensure_ascii=False, indent=2))
            return 0
        if args.depot_id is None:
            print(json.dumps(engine.reminders(), ensure_ascii=False, indent=2, default=str))
            return 0
        if args.note or args.contact or args.outcome or args.kind != "call" or args.next_action_at:
            follow_id = engine.log_followup(
                args.depot_id, kind=args.kind, outcome=args.outcome,
                contact=args.contact, note=args.note, next_action_at=args.next_action_at)
            print(f"سُجّلت المتابعة #{follow_id} على الملف {args.depot_id}")
        history = engine.followup_history(args.depot_id)
        print(json.dumps({"depot_id": args.depot_id, "policy": engine.followup_settings(),
                          "history": history, "missing": engine.missing_documents(args.depot_id)},
                         ensure_ascii=False, indent=2))
        return 0
    elif args.cmd == "backup":
        result = engine.backup(args.out, dest_is_zip=bool(args.zip))
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    elif args.cmd == "restore":
        result = Engine.restore_backup(args.source, args.target,
                                       passphrase=args.passphrase)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    elif args.cmd == "review":
        if args.submit is not None:
            engine.advance(args.submit, lifecycle.REVIEW)
            print(f"أُحيل الملف {args.submit} إلى المراجعة", file=sys.stderr)
        if args.return_depot is not None:
            engine.return_to_author(args.return_depot, reason=args.reason)
            print(f"أُعيد الملف {args.return_depot} إلى المحرّر", file=sys.stderr)
        if args.approve is not None:
            result = engine.approve_from_queue(args.approve, signer=args.signer)
            print(json.dumps({"attestation": result["attestation"]},
                             ensure_ascii=False, indent=2))
            return 0
        print(json.dumps(engine.review_queue(), ensure_ascii=False, indent=2))
        return 0
    elif args.cmd == "draft":
        # الرسائل على stderr، وثمرة واحدة JSON على stdout — كي يقرأها البرنامج
        if args.set:
            engine.set_variable(args.depot_id, args.set[0], args.set[1], vtype=args.vtype)
            print(f"عُبِّئ المتغير «{args.set[0]}»", file=sys.stderr)
        if args.restore is not None:
            engine.restore_snapshot(args.depot_id, args.restore)
            print(f"استُعيدت اللقطة {args.restore} كلقطة جديدة", file=sys.stderr)
        payload = {"readiness": engine.draft_readiness(args.depot_id),
                   "history": engine.snapshot_history(args.depot_id)}
        if args.show is not None:
            payload["snapshot"] = engine.snapshot_view(args.depot_id, args.show)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    elif args.cmd == "receipt":
        if args.history:
            print(json.dumps(engine.receipt_history(args.depot_id, args.delivery),
                             ensure_ascii=False, indent=2))
            return 0
        row = engine.delivery_receipt(args.depot_id, args.delivery,
                                      as_pdf=bool(args.pdf))
        payload = row.get("render") or engine.open_file_bytes(row["id"])
        out = pathlib.Path(args.out or f"/tmp/{row['filename']}")
        out.write_bytes(payload)
        report = {"delivery": args.delivery, "sha256": row["sha256"],
                  "bytes": row["bytes"], "print_no": row["print_no"],
                  "reprint": row["reprint"], "written": str(out)}
        if args.pdf:
            report.update({"renderer": row["renderer"], "faithful": row["faithful"],
                           "pdf_bytes": row["pdf_bytes"], "note": row["note"]})
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    elif args.cmd == "flow":
        depot = args.depot_id
        engine.advance(depot, lifecycle.REVIEW)
        result = engine.approve(depot, signer="cli")
        print("attestation:", result["attestation"]["number"])
        for key in ("acte", "extrait", "publication"):
            row = engine.export_document(depot, key)
            print(f"exported {key}: {row['bytes']:,} bytes sha256={row['sha256'][:16]}…")
        engine.record_registration(depot, "REG-CLI", "2026-03-10", "محافظة وهران", 12000)
        engine.record_publication(depot, "PUB-CLI", "2026-03-20", "محافظة وهران", 3000)
        engine.deliver(depot, "acte", "الطرف الأول")
        engine.archive_package(depot)
        print("state:", engine.depot(depot)["state"])
        if args.out_dir:
            out = pathlib.Path(args.out_dir)
            out.mkdir(parents=True, exist_ok=True)
            acte = engine.actes.by_depot(depot)
            for row in engine.files.for_acte(acte["id"]):
                (out / f"{row['doc_type']}_{row['uuid'][:8]}.docx").write_bytes(
                    engine.open_file_bytes(row["id"]))
            print("copies in:", out)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except EngineError as exc:
        print("error:", exc, file=sys.stderr)
        raise SystemExit(1)
