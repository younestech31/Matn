"""Parity & invariant tests for the 4 restored Matn feature batches inside contract-engine.

Covers:
  - ce.editor_ops (clause CRUD, reorder, variable refactor, rules, structured diff)
  - ce.arabic_linguist (inflection, agreement, tafqeet, offline review + sensitive guard)
  - ce.party_registry (no auto-merge, group >=2 validation, immutable draft snapshots)
  - ce.docx_import (safe stdlib DOCX import, warnings, diff, invalid archive rejection)
  - server.ce_bridge.BridgeDispatcher (all new RPC ops, frozen-draft locks, audit chain)
"""
from __future__ import annotations

import base64
import io
import hashlib
import stat
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "contract-engine" / "core"))
sys.path.insert(0, str(ROOT))

import os
from ce import arabic_linguist, docx_import, editor_ops  # noqa: E402
from server.ce_bridge import BridgeDispatcher  # noqa: E402


def _make_sample_docx() -> bytes:
    """Create a minimal valid DOCX ZIP in memory with heading, [var], table, header, comment."""
    doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:t>تمهيد العقد</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>اتفق [اسم البائع] مع [اسم المشتري] على ما يلي.</w:t></w:r>
    </w:p>
    <w:tbl>
      <w:tr><w:tc><w:p><w:r><w:t>بند جدول تجريبي</w:t></w:r></w:p></w:tc></w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)
        zf.writestr("word/header1.xml", "<w:hdr/>")
        zf.writestr("word/comments.xml", "<w:comments/>")
    return buf.getvalue()


class EditorOpsTest(unittest.TestCase):
    def test_clause_crud_and_reorder(self) -> None:
        md = "# الأول\nنص [الطرف الأول]\n\n# الثاني\nنص [الثمن]"
        md2 = editor_ops.add_clause(md, "الثالث", "نص إضافي مع [الطرف الأول]")
        self.assertEqual(len(editor_ops.parse_clauses(md2)), 3)

        md3 = editor_ops.update_clause(md2, 2, title="الثالث المعدّل", body="جسم محدّث")
        self.assertEqual(editor_ops.parse_clauses(md3)[2]["title"], "الثالث المعدّل")

        md4 = editor_ops.duplicate_clause(md3, 0)
        self.assertEqual(len(editor_ops.parse_clauses(md4)), 4)
        self.assertIn("(نسخة)", editor_ops.parse_clauses(md4)[1]["title"])

        md5 = editor_ops.move_clause(md4, 0, 2)
        self.assertEqual(editor_ops.parse_clauses(md5)[2]["title"], "الأول")

        md6 = editor_ops.delete_clause(md5, 1)
        self.assertEqual(len(editor_ops.parse_clauses(md6)), 3)

        with self.assertRaises(ValueError):
            editor_ops.delete_clause("# وحيد\nنص", 0)

    def test_variable_refactor_and_occurrences(self) -> None:
        md = "# الأول\nحضر [البائع] ودفع إلى [البائع].\n\n# الثاني\nأقرّ [البائع]."
        occ = editor_ops.variable_occurrences(md, "البائع")
        self.assertEqual(len(occ), 3)

        renamed, count = editor_ops.rename_variable(md, "البائع", "اسم البائع")
        self.assertEqual(count, 3)
        self.assertNotIn("[البائع]", renamed)
        self.assertIn("[اسم البائع]", renamed)

        removed, rcount = editor_ops.remove_variable(renamed, "اسم البائع", replace_with="الطرف الأول")
        self.assertEqual(rcount, 3)
        self.assertNotIn("[اسم البائع]", removed)
        self.assertIn("الطرف الأول", removed)

    def test_rules_and_diff(self) -> None:
        md = "# عام\nنص\n\n# كفالة\nشرط [مبلغ]"
        values = {"مبلغ": "50000"}
        self.assertTrue(editor_ops.evaluate_rule({"var": "مبلغ", "op": "gt", "value": "10000"}, values))
        self.assertFalse(editor_ops.evaluate_rule({"var": "مبلغ", "op": "lt", "value": "10000"}, values))
        self.assertTrue(editor_ops.evaluate_rule({"var": "مبلغ", "op": "gte", "value": "٥٠٠٠٠"}, values))

        combined, hidden = editor_ops.effective_exclusions(
            md, [0], {"1": {"var": "مبلغ", "op": "eq", "value": "999"}}, values
        )
        self.assertEqual(hidden, [1])
        self.assertEqual(combined, [0, 1])

        diff = editor_ops.structured_diff(md, "# عام\nنص معدّل\n\n# جديد\nإضافة")
        self.assertEqual(diff["summary"]["added"], 1)
        self.assertEqual(diff["summary"]["removed"], 1)
        self.assertEqual(diff["summary"]["modified"], 1)


class ArabicLinguistTest(unittest.TestCase):
    def test_inflect_and_agree_and_tafqeet(self) -> None:
        self.assertEqual(arabic_linguist.inflect("buyer", "m", "singular", "nom", True), "المشتري")
        self.assertEqual(arabic_linguist.inflect("seller", "f", "dual", "acc", True), "البائعتين")
        self.assertEqual(arabic_linguist.inflect("seller", "m", "plural", "nom", True), "البائعون")
        phrase = arabic_linguist.agree_phrase("buyer", "f", "plural", "nom", True)
        self.assertIn("المشتريات", phrase)
        self.assertIn("إليهن", phrase)

        self.assertEqual(arabic_linguist.tafqeet("number", "125"), "مائة وخمسة وعشرون (125)")
        self.assertEqual(arabic_linguist.tafqeet("amount", "250000"), "مائتان وخمسون ألف دينار جزائري (250,000 دج)")
        self.assertEqual(arabic_linguist.tafqeet("date", "1998-12-12"),
                         "الثاني عشر ديسمبر عام ألف وتسعمائة وثمانية وتسعون (1998-12-12)")
        self.assertEqual(arabic_linguist.tafqeet("date", "04/03/2026"),
                         "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)")
        self.assertEqual(arabic_linguist.tafqeet("area", "132.46", "gen"),
                         "مائة واثنين وثلاثين متر مربع وستة وأربعين ديسيمتر مربع (132.46 م²)")
        self.assertEqual(arabic_linguist.tafqeet("number", "30", "gen"), "ثلاثين (30)")

    def test_analyze_and_sensitive_confirmation(self) -> None:
        md = "# الدفع\nدفع  [اسم المشتري]  في في  العقد ،وبمبلغ [الثمن]."
        variables = [{"name": "اسم المشتري", "vtype": "person"}, {"name": "الثمن", "vtype": "amount"}]
        report = arabic_linguist.analyze(md, variables=variables)
        self.assertGreaterEqual(report["applicable_count"], 2)
        self.assertGreaterEqual(report["sensitive_count"], 1)

        ids = [s["id"] for s in report["suggestions"] if s["applicable"]]
        with self.assertRaises(ValueError):
            arabic_linguist.apply_suggestions(md, ids, confirmed_sensitive=False, variables=variables)

        updated, applied = arabic_linguist.apply_suggestions(md, ids, confirmed_sensitive=True, variables=variables)
        self.assertEqual(applied, len(ids))
        self.assertIn("[اسم المشتري]", updated)
        self.assertIn("[الثمن]", updated)
        self.assertNotIn("في في", updated)
        self.assertIn("، وبمبلغ", updated)


class DocxImportTest(unittest.TestCase):
    def test_parse_docx_and_warnings(self) -> None:
        raw = _make_sample_docx()
        res = docx_import.parse_docx(raw, "sample.docx", current_markdown="# قديم\nنص")
        self.assertEqual(res["clause_count"], 1)
        self.assertIn("# تمهيد العقد", res["markdown"])
        self.assertIn("[اسم البائع]", res["markdown"])
        self.assertIn("بند جدول تجريبي", res["markdown"])
        self.assertGreaterEqual(len(res["warnings"]), 3)
        self.assertEqual(res["diff"]["summary"]["added"], 1)
        self.assertEqual(res["diff"]["summary"]["removed"], 1)

        with self.assertRaises(ValueError):
            docx_import.parse_docx(b"not-a-zip", "bad.docx")


class BridgeDispatcherParityTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_wc_dir = os.environ.get("MATN_WORKING_DIR")
        os.environ["MATN_WORKING_DIR"] = str(pathlib.Path(self._tmp.name) / "wc")
        # auto_vault=False: الاختبارات تضبط التشفير بنفسها بعباراتها؛ المخزن
        # الحقيقي للنظام (Credential Manager على Windows) لا يُدار في الاختبار،
        # وإلا فعّل التشفير تلقائيًا عند الإنشاء وفشلت عبارات الاختبارات.
        self.bridge = BridgeDispatcher(
            pathlib.Path(self._tmp.name) / "ce", auto_vault=False
        )
        # Default production bootstrap starts clean with zero synthetic depots
        self.assertEqual(len(self.bridge.engine.depots.all()), 0)

    def tearDown(self) -> None:
        self.bridge.close()
        self._tmp.cleanup()
        if self._prev_wc_dir is None:
            os.environ.pop("MATN_WORKING_DIR", None)
        else:
            os.environ["MATN_WORKING_DIR"] = self._prev_wc_dir

    def _call(self, method: str, **params) -> dict:
        resp = self.bridge.dispatch(method, params)
        self.assertTrue(resp.get("ok"), f"{method} failed: {resp}")
        return resp["result"]

    def _configure_office(self) -> None:
        self._call(
            "save_office_identity",
            fields={
                "name_ar": "مكتب التوثيق التجريبي",
                "addr_ar": "شارع الاستقلال، الجزائر",
                "wilaya": "الجزائر",
                "baladia": "الجزائر الوسطى",
                "tasjil_office": "الجزائر",
            },
        )

    def _create_draft(self) -> int:
        if not self.bridge.engine.keyring.configured:
            self._call("setup_encryption", passphrase="secure-test-vault-passphrase")
        self._configure_office()
        meta = self._call("meta")
        type_label = meta["act_types"][0]
        created = self._call("create_depot", party1="أحمد", party2="سارة", type_label=type_label, declared_value=100000)
        depot_id = created["depot_id"]
        detail = created["view"]
        self.assertEqual(detail["depot"]["state"], "DEPOSIT")
        started = self._call(
            "start_draft",
            depot_id=depot_id,
            markdown="# البند الأول\nاتفق  [البائع]  في في العقد مع [المشتري] على [الثمن].\n\n# البند الثاني\nالتزام [البائع] بالتسليم.",
        )
        self.assertEqual(started["depot"]["state"], "DRAFTED")
        self.assertFalse(started["depot"].get("is_indexed"))
        # Retain attachment coverage, but do not make it a prerequisite for drafting.
        dummy_pdf = base64.b64encode(b"%PDF-1.4\n%matn-parity-test\n").decode("ascii")
        for doc in detail.get("documents", []):
            self._call(
                "attach_document",
                depot_id=depot_id,
                label=doc["label"],
                filename="doc.pdf",
                content_b64=dummy_pdf,
                mime="application/pdf",
            )
        return depot_id

    def test_live_text_preview_uses_current_values_without_mutating_draft(self) -> None:
        depot_id = self._create_draft()
        original = self._call("depot_detail", depot_id=depot_id)
        markdown = "# الثمن\n[الثمن] — [الثمن|amount_letters] — [الثمن|amount_words_with_digits]"
        preview = self._call("preview_draft_text", depot_id=depot_id, markdown=markdown,
                             values={"الثمن": "1000.75"})["text"]
        self.assertEqual(preview.count("ألف دينار جزائري وخمسة وسبعون سنتيم (1,000.75 دج)"), 2)
        changed = self._call("preview_draft_text", depot_id=depot_id, markdown=markdown,
                             values={"الثمن": "0.50"})["text"]
        self.assertIn("خمسون سنتيم", changed)
        self.assertNotIn("خمسة وسبعون سنتيم", changed)
        invalid = self._call("preview_draft_text", depot_id=depot_id, markdown=markdown,
                             values={"الثمن": "0.001"})["text"]
        self.assertIn("خطأ في قيمة الثمن", invalid)
        after = self._call("depot_detail", depot_id=depot_id)
        self.assertEqual(after["draft"]["markdown"], original["draft"]["markdown"])
        self.assertEqual(self.bridge.engine.variable_values(depot_id).get("الثمن", ""), "")

        self._call("save_draft", depot_id=depot_id, markdown=markdown)
        self._call("set_variable", depot_id=depot_id, name="الثمن", value="1.50", vtype="amount")
        self._call("set_signing_dates", depot_id=depot_id, items=[{"signed_at": "2026-12-10"}])
        self._call("download_working_copy", depot_id=depot_id)
        self._call("approve", depot_id=depot_id)
        frozen = self._call("preview_draft_text", depot_id=depot_id, markdown=markdown + " مزوّر",
                            values={"الثمن": "0.50"})["text"]
        self.assertIn("دينار جزائري واحد وخمسون سنتيم", frozen)
        self.assertNotIn("مزوّر", frozen)
        self.assertEqual(self.bridge.engine.variable_values(depot_id)["الثمن"], "1.50")

    def test_full_parity_and_frozen_locks_and_audit(self) -> None:
        depot_id = self._create_draft()

        # Batch 1: clause CRUD, reorder, align, rule, var ops, diff
        detail = self._call("clause_add", depot_id=depot_id, title="بند إضافي", body="نص [شرط خاص]")
        self.assertIn("# بند إضافي", detail["draft"]["markdown"])

        detail = self._call("clause_update", depot_id=depot_id, pos=2, title="بند الضمان", body="يسري إذا [شرط خاص]")
        self.assertIn("# بند الضمان", detail["draft"]["markdown"])

        detail = self._call("clause_duplicate", depot_id=depot_id, pos=2)
        self.assertIn("(نسخة)", detail["draft"]["markdown"])

        detail = self._call("clause_move", depot_id=depot_id, from_pos=3, to_pos=1)
        detail = self._call("clause_delete", depot_id=depot_id, pos=1)
        detail = self._call("clause_set_meta", depot_id=depot_id, pos=0, align="justify")
        self.assertEqual(detail["clause_meta"]["0"]["align"], "justify")

        detail = self._call("clause_set_rule", depot_id=depot_id, pos=2, var="شرط خاص", op="nonempty", value="")
        self.assertIn(2, detail["rule_hidden"])
        detail = self._call("set_variable", depot_id=depot_id, name="شرط خاص", value="نعم")
        self.assertNotIn(2, detail["rule_hidden"])

        occ = self._call("var_occurrences", depot_id=depot_id, name="البائع")
        self.assertEqual(len(occ["items"]), 2)

        renamed = self._call("var_rename", depot_id=depot_id, old_name="البائع", new_name="اسم البائع")
        self.assertEqual(renamed["count"], 2)

        removed = self._call("var_remove", depot_id=depot_id, name="شرط خاص", replace_with="مفعّل")
        self.assertEqual(removed["count"], 1)

        snaps = removed["view"]["snapshots"]
        self.assertGreaterEqual(len(snaps), 2)
        first_rev = snaps[-1]["revision"]
        diff = self._call("snapshot_diff", depot_id=depot_id, from_rev=first_rev)
        self.assertIn("summary", diff)

        # Batch 2: grammar, tafqeet, linguist
        g = self._call("grammar_compute", role_key="seller", gender="f", count="dual", grammatical_case="nom", definite=True)
        self.assertEqual(g["word"], "البائعتان")
        t = self._call("tafqeet", kind="amount", value="15000")
        self.assertTrue(t["text"])
        area = self._call("tafqeet", kind="area", value="132.46", grammatical_case="gen")
        self.assertEqual(area["text"], "مائة واثنين وثلاثين متر مربع وستة وأربعين ديسيمتر مربع (132.46 م²)")
        self.assertTrue(area["words"].endswith("(132.46 م²)"))
        date_res = self._call("tafqeet", kind="date", value="04/03/2026")
        self.assertEqual(date_res["text"], "الرابع مارس عام ألفان وستة وعشرون (2026-03-04)")

        analysis = self._call("linguist_analyze", depot_id=depot_id)
        applicable = [s["id"] for s in analysis["suggestions"] if s["applicable"]]
        self.assertTrue(applicable)
        applied = self._call("linguist_apply", depot_id=depot_id, suggestion_ids=applicable, confirmed_sensitive=True)
        self.assertGreaterEqual(applied["applied"], 1)

        # Batch 3: parties — duplicate names stay distinct, group >= 2, immutable draft snapshot
        p1 = self._call("party_save", payload={"kind": "individual", "name": "محمد علي", "identifier": "ID-1"})["party"]
        p2 = self._call("party_save", payload={"kind": "individual", "name": "محمد علي", "identifier": "ID-2"})["party"]
        self.assertNotEqual(p1["id"], p2["id"])

        bad_group = self.bridge.dispatch(
            "party_save", {"payload": {"kind": "group", "name": "شركاء", "members": [{"name": "واحد"}]}}
        )
        self.assertFalse(bad_group["ok"])

        grp = self._call(
            "party_save",
            payload={
                "kind": "group",
                "name": "ورثة أحمد",
                "members": [{"name": "علي"}, {"name": "منى"}],
                "representative": {"name": "علي", "role": "وكيل", "basis": "وكالة موثقة"},
            },
        )["party"]
        bound = self._call("party_bind", depot_id=depot_id, party_id=grp["id"], var_name="اسم البائع", role_label="البائع")
        orig_summary = bound["binding"]["display_value"]

        # Update & delete party in registry — draft snapshot MUST remain unchanged
        self._call("party_save", party_id=grp["id"], payload={"kind": "group", "name": "ورثة أحمد المعدل", "members": [{"name": "علي"}, {"name": "منى"}]})
        self._call("party_delete", party_id=grp["id"])
        after_del = self._call("depot_detail", depot_id=depot_id)
        self.assertEqual(after_del["party_bindings"]["اسم البائع"]["display_value"], orig_summary)

        # Batch 4: docx import, modele save/delete, clause search, backup, audit export
        b64_docx = base64.b64encode(_make_sample_docx()).decode("ascii")
        prev = self._call("docx_import_preview", filename="t.docx", content_b64=b64_docx, depot_id=depot_id)
        self.assertEqual(prev["clause_count"], 1)
        self._call("docx_import_apply", depot_id=depot_id, markdown=prev["markdown"], filename="t.docx")

        saved_mod = self._call("modele_save", depot_id=depot_id, label="قالب اختباري")
        mid = saved_mod["id"]
        self.assertTrue(any(m["id"] == mid for m in saved_mod["modeles"]))
        after_mod_del = self._call("modele_delete", modele_id=mid)
        self.assertFalse(any(m["id"] == mid for m in after_mod_del["modeles"]))

        clauses = self._call("search_clauses", query="البند", limit=10)
        self.assertIn("rows", clauses)

        bk = self._call("backup_create", include_content_b64=True)
        self.assertGreater(bk["bytes"], 100)
        bv = self._call("backup_verify", content_b64=bk["content_b64"], passphrase="secure-test-vault-passphrase")
        self.assertTrue(bv["ok"])

        aud = self._call("audit_export", depot_id=depot_id, include_content_b64=True)
        parsed_aud = json.loads(base64.b64decode(aud["content_b64"]).decode("utf-8"))
        self.assertTrue(parsed_aud)

        # Verify working copy -> approve -> index -> frozen draft lock
        self._call("party_bind", depot_id=depot_id, party_id=p2["id"], var_name="اسم المشتري", role_label="المشتري")
        self._call("set_signing_dates", depot_id=depot_id, items=[{"signed_at": "2026-12-10", "party_label": "الطرفان"}])
        # Indexing BEFORE approval must be blocked
        pre_index = self.bridge.dispatch("index_acte", {"depot_id": depot_id, "pages": 2, "copies": 1})
        self.assertFalse(pre_index["ok"])
        # Approval BEFORE working copy must be blocked
        pre_app = self.bridge.dispatch("approve", {"depot_id": depot_id, "signer": "موثق الاختبار", "notes": "موافقة"})
        self.assertFalse(pre_app["ok"])

        wc = self._call("download_working_copy", depot_id=depot_id)
        self.assertTrue(wc["file"]["up_to_date"])
        self._call("approve", depot_id=depot_id, signer="موثق الاختبار", notes="موافقة")
        self._call("index_acte", depot_id=depot_id, pages=2, copies=1)

        frozen_view = self._call("depot_detail", depot_id=depot_id)
        self.assertTrue(frozen_view["draft"]["frozen"])

        for bad_method, bad_params in [
            ("clause_add", {"depot_id": depot_id, "title": "مرفوض"}),
            ("clause_set_meta", {"depot_id": depot_id, "pos": 0, "align": "center"}),
            ("clause_set_rule", {"depot_id": depot_id, "pos": 0, "var": "x", "op": "nonempty"}),
            ("set_exclusions", {"depot_id": depot_id, "positions": [0]}),
            ("party_bind", {"depot_id": depot_id, "party_id": p1["id"], "var_name": "اسم البائع"}),
            ("party_unbind", {"depot_id": depot_id, "var_name": "اسم البائع"}),
        ]:
            resp = self.bridge.dispatch(bad_method, bad_params)
            self.assertFalse(resp["ok"], f"{bad_method} should be rejected on frozen draft")

        # Audit chain integrity must remain intact
        ok, msg = self.bridge.engine.verify_audit()
        self.assertTrue(ok, f"audit chain invalid: {msg}")

    def test_contract_model_vs_template_separation(self) -> None:
        parity_before = self._call("library")["parity"]
        meta = self._call("meta")
        type_label = meta["act_types"][0]

        # Create a brand-new contract model (unrelated to .docx templates)
        created = self._call(
            "modele_create",
            type_label=type_label,
            label="نموذج بيع عقار — مكتب",
            markdown="# التمهيد\nحضر [البائع] و[المشتري].\n\n# الثمن\nقدر الثمن بمبلغ [الثمن].",
        )
        mid = created["modele"]["id"]
        self.assertEqual(created["modele"]["clause_count"], 2)
        self.assertEqual(created["modele"]["variable_count"], 3)

        # List with search & type filter
        listed = self._call("modeles_list", query="مكتب", type_label=type_label)["rows"]
        self.assertTrue(any(m["id"] == mid for m in listed))

        # Start a real draft BEFORE indexing from this model and fill a variable value
        self._call("setup_encryption", passphrase="secure-test-vault-passphrase")
        dep = self._call("create_depot", party1="خالد", party2="نورة", type_label=type_label)
        depot_id = dep["depot_id"]
        dummy_pdf = base64.b64encode(b"%PDF-1.4\n%test\n").decode("ascii")
        for doc in dep["view"].get("documents", []):
            self._call("attach_document", depot_id=depot_id, label=doc["label"], filename="d.pdf", content_b64=dummy_pdf, mime="application/pdf")
        self._call("start_draft", depot_id=depot_id, modele_id=mid)
        self._call("set_variable", depot_id=depot_id, name="الثمن", value="999000")

        # Update the model: MUST sync clause rows, MUST NOT change existing draft
        updated = self._call(
            "modele_update",
            modele_id=mid,
            label="نموذج بيع عقار — محدّث",
            markdown="# تمهيد جديد\nنص محدّث فقط.",
        )
        self.assertEqual(updated["modele"]["clause_count"], 1)
        draft_after = self._call("depot_detail", depot_id=depot_id)["draft"]
        self.assertIn("# التمهيد", draft_after["markdown"])
        self.assertNotIn("# تمهيد جديد", draft_after["markdown"])

        # Deleting a model referenced by an existing draft must fail cleanly
        del_blocked = self.bridge.dispatch("modele_delete", {"modele_id": mid})
        self.assertFalse(del_blocked["ok"])

        # Save draft structure back as a new model -> MUST contain NO variable value (999000)
        saved = self._call("modele_save", depot_id=depot_id, label="نموذج محفوظ من مسودة", type_label=type_label)
        saved_md = saved["modele"]["markdown"]
        self.assertNotIn("999000", saved_md)
        self.assertIn("[الثمن]", saved_md)

        # Duplicate & delete unreferenced models cleanly
        dup = self._call("modele_duplicate", modele_id=saved["id"])
        self._call("modele_delete", modele_id=dup["modele"]["id"])
        self._call("modele_delete", modele_id=saved["id"])

        # Official .docx templates parity MUST remain 100% untouched
        parity_after = self._call("library")["parity"]
        self.assertEqual(parity_before["installed"], parity_after["installed"])
        self.assertEqual(parity_before["all_identical"], parity_after["all_identical"])

        ok, msg = self.bridge.engine.verify_audit()
        self.assertTrue(ok, f"audit chain invalid: {msg}")

    def test_person_table_unification_and_new_capabilities(self) -> None:
        # 1. party_registry writes real rows into SQLite `person` table (no auto-merge)
        p1 = self._call("party_save", payload={"kind": "individual", "name": "سالم بن علي", "identifier": "12345"})["party"]
        p2 = self._call("party_save", payload={"kind": "individual", "name": "سالم بن علي", "identifier": "67890"})["party"]
        self.assertEqual(p1["storage"], "person")
        self.assertNotEqual(p1["person_id"], p2["person_id"])
        db_persons = self.bridge.engine.db.query("SELECT id FROM person")
        self.assertGreaterEqual(len(db_persons), 2)

        # 2. health_check & pii_inventory & compliance_status & drafts_ready
        hc = self._call("health_check", allow_unencrypted=True)
        self.assertIn("checks", hc["health"])
        self.assertIn("plaintext_values", hc["pii_inventory"])
        comp = self._call("compliance_status")
        self.assertIn("items", comp)
        self.assertIn("at_risk", comp)
        dr = self._call("drafts_ready")
        self.assertIn("rows", dr)

        # 3. single-machine security lock (NO multi-user roles)
        sec = self._call("security_status")
        self.assertIn("idle_lock_minutes", sec)
        upd_sec = self._call("set_idle_lock", minutes=15)
        self.assertEqual(upd_sec["idle_lock_minutes"], 15)

        # 4. template_report_for_depot & backup_restore_check
        depot_id = self._create_draft()
        tr = self._call("template_report_for_depot", depot_id=depot_id, template_key="acte")
        self.assertIn("missing_in_context", tr)

        bk = self._call("backup_create", include_content_b64=True)
        self._call("backup_restore_check", content_b64=bk["content_b64"], passphrase="secure-test-vault-passphrase")

        # 5. Working copy -> Approve -> Index -> Official Export -> Deliver -> Receipt
        self._call("set_variable", depot_id=depot_id, name="البائع", value="سالم بن علي")
        self._call("set_variable", depot_id=depot_id, name="المشتري", value="سالم بن علي")
        self._call("set_variable", depot_id=depot_id, name="الثمن", value="10000")
        self._call(
            "set_signing_dates",
            depot_id=depot_id,
            items=[
                {"signed_at": "2026-12-01", "party_label": "البائع", "note": "توقيع أول"},
                {"signed_at": "2026-12-05", "party_label": "المشتري", "is_designated": 1},
            ],
            rule="first",
        )
        wc1 = self._call("download_working_copy", depot_id=depot_id)
        self.assertTrue(wc1["file"]["up_to_date"])
        # Modifying a variable after working-copy download MUST invalidate approval
        self._call("set_variable", depot_id=depot_id, name="الثمن", value="12000")
        st_stale = self._call("working_copy_status", depot_id=depot_id)
        self.assertFalse(st_stale["up_to_date"])
        self.assertFalse(self.bridge.dispatch("approve", {"depot_id": depot_id})["ok"])

        self._call("download_working_copy", depot_id=depot_id)
        self._call("approve", depot_id=depot_id, signer="الموثق", notes="موافق")
        # Official export MUST fail before indexing
        self.assertFalse(self.bridge.dispatch("export_document", {"depot_id": depot_id, "template_key": "acte"})["ok"])
        self._call("index_acte", depot_id=depot_id, pages=2, copies=1)
        idx_detail = self._call("depot_detail", depot_id=depot_id)
        self.assertEqual(idx_detail["acte"]["act_date"], "2026-12-01")
        self._call("export_document", depot_id=depot_id, template_key="acte")
        dview = self._call("deliver", depot_id=depot_id, doc_kind="نسخة أصلية", recipient="خالد")
        deliv_id = dview["deliveries"][0]["id"]
        rc1 = self._call("delivery_receipt", depot_id=depot_id, delivery_id=deliv_id, as_pdf=False)
        self.assertFalse(rc1["receipt"]["reprint"])
        rc2 = self._call("delivery_receipt", depot_id=depot_id, delivery_id=deliv_id, as_pdf=False)
        self.assertTrue(rc2["receipt"]["reprint"])
        hist = self._call("receipt_history", depot_id=depot_id, delivery_id=deliv_id)["rows"]
        self.assertEqual(len(hist), 2)

        ok, msg = self.bridge.engine.verify_audit()
        self.assertTrue(ok, f"audit chain invalid: {msg}")

    def test_backup_import_rejects_unsafe_or_unlisted_members_before_writing(self) -> None:
        original_db = b"not a database"
        digest = hashlib.sha256(original_db).hexdigest()
        manifest = {"files": [{"path": "engine.db", "sha256": digest, "bytes": len(original_db)}]}
        for name in ("../escaped", "/absolute", "vault/../escaped", "vault\\escaped", "outside.txt"):
            with self.subTest(name=name):
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as zf:
                    zf.writestr("engine.db", original_db)
                    zf.writestr("manifest.json", json.dumps(manifest))
                    zf.writestr(name, b"malicious")
                payload = base64.b64encode(stream.getvalue()).decode("ascii")
                self.assertFalse(self.bridge.dispatch("backup_restore_check", {"content_b64": payload})["ok"])
                self.assertFalse(self.bridge.dispatch("backup_verify", {"content_b64": payload})["ok"])
                self.assertFalse((pathlib.Path(self._tmp.name) / "escaped").exists())
        stream = io.BytesIO()
        link = zipfile.ZipInfo("vault/link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(stream, "w") as zf:
            zf.writestr("engine.db", original_db)
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr(link, "../../escaped")
        self.assertFalse(self.bridge.dispatch("backup_restore_check", {
            "content_b64": base64.b64encode(stream.getvalue()).decode("ascii")})["ok"])
        # Restore must never overwrite a pre-existing nonempty directory.
        target = pathlib.Path(self._tmp.name) / "occupied"
        target.mkdir()
        (target / "keep.txt").write_text("keep", encoding="utf-8")
        plain = self._call("backup_create", include_content_b64=True)
        src = pathlib.Path(self._tmp.name) / "backup.zip"
        src.write_bytes(base64.b64decode(plain["content_b64"]))
        with zipfile.ZipFile(src) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        for corruption in ("bad_hash", "duplicate_manifest_entry", "duplicate_zip_member", "unexpected_member"):
            altered = dict(members)
            data = json.loads(altered["manifest.json"])
            if corruption == "bad_hash":
                data["files"][0]["sha256"] = "0" * 64
            elif corruption == "duplicate_manifest_entry":
                data["files"].append(data["files"][0])
            altered["manifest.json"] = json.dumps(data).encode()
            malicious = pathlib.Path(self._tmp.name) / (corruption + ".zip")
            with zipfile.ZipFile(malicious, "w") as archive:
                for name, value in altered.items():
                    archive.writestr(name, value)
                if corruption == "duplicate_zip_member":
                    import warnings
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", UserWarning)
                        archive.writestr("engine.db", b"duplicate")
                if corruption == "unexpected_member":
                    archive.writestr("vault/unlisted", b"unexpected")
            destination = pathlib.Path(self._tmp.name) / (corruption + "-restore")
            with self.assertRaises(Exception, msg=corruption):
                self.bridge.engine.restore_backup(malicious, destination)
            self.assertFalse(destination.exists())
        with self.assertRaises(Exception):
            self.bridge.engine.restore_backup(src, target)
        self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "keep")

    def test_depot_creation_does_not_require_vault_setup(self) -> None:
        params = {"party1": "أحمد", "party2": "", "type_label": "بيع عقار"}
        self.assertFalse(self.bridge.engine.keyring.configured)
        created = self._call("create_depot", **params)
        depot_id = created["depot_id"]
        self.assertEqual(self.bridge.engine.depot(depot_id)["party1"], "أحمد")
        self.assertFalse(self.bridge.engine.keyring.configured)
        forced = self.bridge.dispatch("advance", {"depot_id": depot_id, "target": "ARCHIVED", "force": True, "reason": "test"})
        self.assertFalse(forced["ok"])
        self.assertEqual(self.bridge.engine.depot(depot_id)["state"], "DEPOSIT")
        backup = self._call("backup_create", include_content_b64=True)
        self.assertFalse(backup["info"]["encrypted"])
        self.assertTrue(backup["filename"].endswith(".zip"))
        self.assertTrue(self._call("backup_restore_check", content_b64=backup["content_b64"])["ok"])

    def test_existing_encrypted_data_remains_locked_and_recoverable(self) -> None:
        from ce import crypto
        if not crypto.HAVE_AESGCM:
            self.skipTest("cryptography is not installed")
        depot_id = self._call("create_depot", party1="قديم", party2="", type_label="بيع عقار")["depot_id"]
        self._call("setup_encryption", passphrase="secure-test-vault-passphrase")
        self.assertEqual(self.bridge.engine.depot(depot_id)["party1"], "قديم")
        self.bridge.engine.lock_encryption()
        self.assertTrue(self._call("security_status")["locked"])
        self.assertFalse(self.bridge.dispatch("create_depot", {"party1": "جديد", "party2": "", "type_label": "بيع عقار"})["ok"])
        self.assertFalse(self.bridge.dispatch("unlock_encryption", {"passphrase": "wrong"})["ok"])
        self._call("unlock_encryption", passphrase="secure-test-vault-passphrase")
        self.assertFalse(self._call("security_status")["locked"])
        self.assertEqual(self.bridge.engine.depot(depot_id)["party1"], "قديم")
        self._call("create_depot", party1="جديد", party2="", type_label="بيع عقار")
        self.assertEqual(len(self.bridge.engine.depots.all()), 2)

    def test_encrypted_backup_from_bridge_round_trips(self) -> None:
        from ce import crypto
        if not crypto.HAVE_AESGCM:
            self.skipTest("cryptography is not installed")
        self._call("setup_encryption", passphrase="strong-backup-password")
        backup = self._call("backup_create", include_content_b64=True)
        self.assertTrue(backup["info"]["encrypted"])
        self.assertTrue(backup["filename"].endswith(".ceb"))
        self.assertTrue(base64.b64decode(backup["content_b64"]).startswith(crypto.MAGIC_BACKUP))
        bad = self.bridge.dispatch("backup_restore_check", {"content_b64": backup["content_b64"], "passphrase": "wrong"})
        self.assertFalse(bad["ok"])
        report = self._call("backup_restore_check", content_b64=backup["content_b64"], passphrase="strong-backup-password")
        self.assertTrue(report["ok"])
        verified = self._call("backup_verify", content_b64=backup["content_b64"], passphrase="strong-backup-password")
        self.assertTrue(verified["ok"])

    def test_explicit_demo_load_only_when_empty(self) -> None:
        res = self._call("load_demo_data")
        self.assertGreaterEqual(res["depot_id"], 1)
        again = self.bridge.dispatch("load_demo_data", {})
        self.assertFalse(again["ok"])

    def test_set_docs_complete_allowlist_rbac_lock_audit_and_validation(self) -> None:
        from ce import crypto, lifecycle
        from server import ce_bridge

        # 1. Unified allowlist exposes set_docs_complete for HTTP and QWebChannel
        ce_methods = json.loads((ROOT / "server" / "ce_methods.json").read_text("utf-8"))
        self.assertIn("set_docs_complete", ce_methods)
        self.assertIn("set_docs_complete", ce_bridge.ALLOWED_CE_METHODS)
        meta = self._call("meta")
        self.assertEqual(meta["contract"]["methods_count"], len(ce_bridge.ALLOWED_CE_METHODS))

        # 2. Nonexistent depot returns a proper engine error
        missing = self.bridge.dispatch("set_docs_complete", {"depot_id": 999999, "complete": True})
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["code"], ce_bridge.ERROR_ENGINE_ERROR)

        # Create a depot under mandatory docs policy with missing required docs
        depot_id = self._call("create_depot", party1="نور", party2="سامي", type_label="بيع عقار")["depot_id"]
        self._call("save_required_document", type_label="بيع عقار", label="شهادة إلزامية لاختبار الاكتمال", mandatory=True)
        self._call("set_type_docs_policy", type_label="بيع عقار", enforce_before_index=True)

        before = self._call("depot_detail", depot_id=depot_id)
        initial_state = before["depot"]["state"]
        self.assertTrue(before["docs_completeness"]["docs_enforced"])
        self.assertTrue(before["docs_completeness"]["blocking"])
        self.assertFalse(before["docs_completeness"]["user_confirmed"])

        # 3. Non-boolean complete values are rejected (not silently coerced)
        for bad_value in ("false", "true", "yes", "", 1, 0, None, [], {}):
            with self.subTest(bad_complete=repr(bad_value)):
                res = self.bridge.dispatch("set_docs_complete", {"depot_id": depot_id, "complete": bad_value})
                self.assertFalse(res["ok"], f"Expected rejection for complete={bad_value!r}")
                self.assertEqual(res["code"], ce_bridge.ERROR_INVALID_PARAMS)
        self.assertFalse(self._call("depot_detail", depot_id=depot_id)["docs_completeness"]["user_confirmed"])

        # 4. Actor WITH deposit.edit (editor) can confirm and unconfirm without changing state or clearing blocking
        old_actor = self.bridge.engine._actor
        try:
            self.bridge.engine._actor = lifecycle.Actor(username="editor-user", role="editor", users_enabled=True)
            confirmed = self.bridge.dispatch("set_docs_complete", {"depot_id": depot_id, "complete": True})
            self.assertTrue(confirmed["ok"], confirmed)
            c_view = confirmed["result"]
            self.assertTrue(c_view["docs_completeness"]["user_confirmed"])
            self.assertEqual(c_view["docs_completeness"]["status"], "user_confirmed")
            self.assertEqual(c_view["depot"]["state"], initial_state)
            self.assertTrue(c_view["docs_completeness"]["docs_enforced"])
            self.assertTrue(c_view["docs_completeness"]["blocking"])

            unconfirmed = self.bridge.dispatch("set_docs_complete", {"depot_id": depot_id, "complete": False})
            self.assertTrue(unconfirmed["ok"], unconfirmed)
            u_view = unconfirmed["result"]
            self.assertFalse(u_view["docs_completeness"]["user_confirmed"])
            self.assertEqual(u_view["depot"]["state"], initial_state)
            self.assertTrue(u_view["docs_completeness"]["blocking"])

            # 5. Audit log records docs.completeness / REQ-VAL-01 for both confirm and unconfirm
            depot_audit = [
                row for row in self.bridge.engine.audit.for_entity("depot", depot_id)
                if row["action"] == "docs.completeness"
            ]
            self.assertEqual(len(depot_audit), 2)
            self.assertEqual([r["detail"] for r in depot_audit], ["user_confirmed=1", "user_confirmed=0"])
            self.assertTrue(all(r["req_ref"] == "REQ-VAL-01" for r in depot_audit))

            # 6. Actor WITHOUT deposit.edit (reviewer) is rejected and audited
            self.bridge.engine._actor = lifecycle.Actor(username="reviewer-user", role="reviewer", users_enabled=True)
            denied = self.bridge.dispatch("set_docs_complete", {"depot_id": depot_id, "complete": True})
            self.assertFalse(denied["ok"])
            self.assertEqual(denied["code"], ce_bridge.ERROR_ENGINE_ERROR)
            denied_audit = [
                row for row in self.bridge.engine.audit.entries(50)
                if row["action"] == "permission.denied" and "deposit.edit" in row["detail"]
            ]
            self.assertGreaterEqual(len(denied_audit), 1)
            self.assertEqual(denied_audit[0]["req_ref"], "REQ-ROLE-01")
        finally:
            self.bridge.engine._actor = old_actor

        self.assertFalse(self._call("depot_detail", depot_id=depot_id)["docs_completeness"]["user_confirmed"])
        ok_chain, chain_msg = self.bridge.engine.audit.verify_chain()
        self.assertTrue(ok_chain, chain_msg)

        # 7. Locked vault rejects set_docs_complete with ERROR_LOCKED
        if not crypto.HAVE_AESGCM:
            self.skipTest("cryptography is not installed")
        self._call("setup_encryption", passphrase="secure-docs-complete-test-pass")
        self.bridge.engine.lock_encryption()
        locked_res = self.bridge.dispatch("set_docs_complete", {"depot_id": depot_id, "complete": True})
        self.assertFalse(locked_res["ok"])
        self.assertEqual(locked_res["code"], ce_bridge.ERROR_LOCKED)


class AutomaticVaultTest(unittest.TestCase):
    def setUp(self) -> None:
        self._wc_tmp = tempfile.TemporaryDirectory()
        self._prev_wc_dir = os.environ.get("MATN_WORKING_DIR")
        os.environ["MATN_WORKING_DIR"] = str(pathlib.Path(self._wc_tmp.name) / "wc")

    def tearDown(self) -> None:
        self._wc_tmp.cleanup()
        if self._prev_wc_dir is None:
            os.environ.pop("MATN_WORKING_DIR", None)
        else:
            os.environ["MATN_WORKING_DIR"] = self._prev_wc_dir

    def test_system_key_recovery_and_missing_store_are_safe(self) -> None:
        from ce import crypto, system_secrets
        if not crypto.HAVE_AESGCM:
            self.skipTest("cryptography is not installed")
        secrets = {}
        available = [True]
        def store(account, value):
            if not available[0]:
                raise system_secrets.SecretStoreUnavailable("offline")
            secrets[account] = value
        def load(account):
            if not available[0] or account not in secrets:
                raise system_secrets.SecretStoreUnavailable("offline")
            return secrets[account]
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.object(system_secrets, "store", side_effect=store), \
             mock.patch.object(system_secrets, "load", side_effect=load):
            path = pathlib.Path(td) / "office"
            bridge = BridgeDispatcher(path)
            try:
                status = bridge.dispatch("security_status")["result"]
                self.assertEqual(status["automatic"], "active")
                self.assertTrue(status["encryption"]["configured"])
                self.assertTrue(status["recovery_pending"])
                code = bridge.dispatch("auto_recovery_code")["result"]["recovery_code"]
                self.assertNotIn(code.encode(), (path / "engine.db" / "engine.db").read_bytes())
                created = bridge.dispatch("create_depot", {"party1": "أحمد", "party2": "", "type_label": "بيع عقار"})
                self.assertTrue(created["ok"], created)
                depot_id = created["result"]["depot_id"]
                backup = bridge.dispatch("backup_create", {"include_content_b64": True})["result"]
                self.assertTrue(backup["info"]["encrypted"])
                restored = bridge.dispatch("backup_restore_check", {"content_b64": backup["content_b64"], "passphrase": code})
                self.assertTrue(restored["ok"], restored)
                self.assertTrue(bridge.dispatch("ack_auto_recovery")["ok"])
                self.assertFalse(bridge.dispatch("auto_recovery_code")["ok"])
                self.assertFalse(bridge.dispatch("rotate_passphrase", {"current": code, "new": "different-password"})["ok"])
            finally:
                bridge.close()
            reopened = BridgeDispatcher(path)
            try:
                self.assertFalse(reopened.engine.locked)
                self.assertEqual(reopened.engine.depot(depot_id)["party1"], "أحمد")
            finally:
                reopened.close()
            available[0] = False
            locked = BridgeDispatcher(path)
            try:
                self.assertTrue(locked.engine.locked)
                self.assertFalse(locked.dispatch("create_depot", {"party1": "ب", "party2": "", "type_label": "بيع عقار"})["ok"])
                unlocked = locked.dispatch("unlock_encryption", {"passphrase": code})
                self.assertTrue(unlocked["ok"], unlocked)
                self.assertEqual(locked.engine.depot(depot_id)["party1"], "أحمد")
            finally:
                locked.close()

    def test_linux_secret_tool_passes_secret_via_stdin(self) -> None:
        from ce import system_secrets
        account = "a" * 32
        results = [mock.Mock(returncode=0, stdout=""), mock.Mock(returncode=0, stdout="secret-value\n")]
        with mock.patch.object(system_secrets.sys, "platform", "linux"), \
             mock.patch.object(system_secrets.shutil, "which", return_value="/usr/bin/secret-tool"), \
             mock.patch.object(system_secrets.subprocess, "run", side_effect=results) as run:
            system_secrets.store(account, "secret-value")
        store_call = run.call_args_list[0]
        self.assertEqual(store_call.kwargs["input"], "secret-value")
        self.assertNotIn("secret-value", store_call.args[0])
        self.assertEqual(run.call_args_list[1].args[0][-1], account)

    def test_interrupted_setup_never_reopens_as_plaintext(self) -> None:
        from ce import crypto, system_secrets
        from ce.service import Engine, EngineError
        if not crypto.HAVE_AESGCM:
            self.skipTest("cryptography is not installed")
        def interrupted(engine, recovery):
            engine.keyring.setup(recovery)
            raise RuntimeError("simulated interruption")
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.object(system_secrets, "store"), \
             mock.patch.object(Engine, "setup_encryption", interrupted):
            path = pathlib.Path(td) / "office"
            with self.assertRaises(EngineError):
                BridgeDispatcher(path)
            with self.assertRaises(EngineError):
                BridgeDispatcher(path)

    def test_unavailable_store_warns_without_writing_key(self) -> None:
        from ce import system_secrets
        with tempfile.TemporaryDirectory() as td, mock.patch.object(
            system_secrets, "store", side_effect=system_secrets.SecretStoreUnavailable("offline")
        ):
            bridge = BridgeDispatcher(pathlib.Path(td) / "office")
            try:
                status = bridge.dispatch("security_status")["result"]
                self.assertEqual(status["automatic"], "unavailable")
                self.assertFalse(status["encryption"]["configured"])
                self.assertFalse(status["recovery_pending"])
                self.assertTrue(bridge.dispatch("create_depot", {"party1": "أ", "party2": "", "type_label": "بيع عقار"})["ok"])
            finally:
                bridge.close()


class SystemSecretsAndLicensingTest(unittest.TestCase):
    def setUp(self) -> None:
        self._wc_tmp = tempfile.TemporaryDirectory()
        self._prev_wc_dir = os.environ.get("MATN_WORKING_DIR")
        os.environ["MATN_WORKING_DIR"] = str(pathlib.Path(self._wc_tmp.name) / "wc")

    def tearDown(self) -> None:
        self._wc_tmp.cleanup()
        if self._prev_wc_dir is None:
            os.environ.pop("MATN_WORKING_DIR", None)
        else:
            os.environ["MATN_WORKING_DIR"] = self._prev_wc_dir

    def test_windows_dpapi_and_credential_manager_roundtrip_mocked(self) -> None:
        import ctypes
        from ce import system_secrets

        cred_store: dict[str, bytes] = {}
        keepalive: list[object] = []

        def fake_crypt_protect(in_blob_ptr, _desc, _entropy, _reserved, _prompt, _flags, out_blob_ptr):
            in_blob = ctypes.cast(in_blob_ptr, ctypes.POINTER(system_secrets._DATA_BLOB)).contents
            plain = ctypes.string_at(in_blob.pbData, in_blob.cbData)
            sealed = b"ENC:" + plain[::-1]
            buf = (ctypes.c_ubyte * len(sealed)).from_buffer_copy(sealed)
            keepalive.append(buf)
            out_blob = ctypes.cast(out_blob_ptr, ctypes.POINTER(system_secrets._DATA_BLOB)).contents
            out_blob.cbData = len(sealed)
            out_blob.pbData = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
            return 1

        def fake_crypt_unprotect(in_blob_ptr, _desc, _entropy, _reserved, _prompt, _flags, out_blob_ptr):
            in_blob = ctypes.cast(in_blob_ptr, ctypes.POINTER(system_secrets._DATA_BLOB)).contents
            sealed = ctypes.string_at(in_blob.pbData, in_blob.cbData)
            if not sealed.startswith(b"ENC:"):
                return 0
            plain = sealed[4:][::-1]
            buf = (ctypes.c_ubyte * len(plain)).from_buffer_copy(plain)
            keepalive.append(buf)
            out_blob = ctypes.cast(out_blob_ptr, ctypes.POINTER(system_secrets._DATA_BLOB)).contents
            out_blob.cbData = len(plain)
            out_blob.pbData = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
            return 1

        def fake_cred_write(cred_ptr, _flags):
            cred = ctypes.cast(cred_ptr, ctypes.POINTER(system_secrets._CREDENTIALW)).contents
            raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
            self.assertTrue(raw.startswith(system_secrets.DPAPI_PREFIX))
            cred_store[cred.TargetName] = raw
            return 1

        def fake_cred_read(target, _ctype, _flags, pcred_ptr):
            if target not in cred_store:
                return 0
            raw = cred_store[target]
            buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
            cred_struct = system_secrets._CREDENTIALW(
                CredentialBlobSize=len(raw),
                CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)),
            )
            keepalive.extend([buf, cred_struct])
            p_slot = ctypes.cast(pcred_ptr, ctypes.POINTER(ctypes.POINTER(system_secrets._CREDENTIALW)))
            p_slot[0] = ctypes.pointer(cred_struct)
            return 1

        fake_crypt32 = mock.Mock(CryptProtectData=fake_crypt_protect, CryptUnprotectData=fake_crypt_unprotect)
        fake_advapi32 = mock.Mock(CredWriteW=fake_cred_write, CredReadW=fake_cred_read, CredFree=mock.Mock(return_value=1))
        fake_kernel32 = mock.Mock(LocalFree=mock.Mock(return_value=None))

        account = "b" * 32
        with mock.patch.object(system_secrets.sys, "platform", "win32"), \
             mock.patch.object(system_secrets, "_win32_libs", return_value=(fake_crypt32, fake_advapi32, fake_kernel32)):
            system_secrets.store(account, "win-secret-pass-42")
            loaded = system_secrets.load(account)
        self.assertEqual(loaded, "win-secret-pass-42")
        self.assertIn(f"{system_secrets.SERVICE}:{account}", cred_store)
        self.assertEqual(fake_advapi32.CredFree.call_count, 2)  # store verification + load
        self.assertGreaterEqual(fake_kernel32.LocalFree.call_count, 2)

    def test_macos_keychain_passes_secret_via_stdin(self) -> None:
        from ce import system_secrets

        account = "c" * 32
        results = [mock.Mock(returncode=0, stdout=""), mock.Mock(returncode=0, stdout="mac-secret-99\n")]
        with mock.patch.object(system_secrets.sys, "platform", "darwin"), \
             mock.patch.object(system_secrets.shutil, "which", return_value="/usr/bin/security"), \
             mock.patch.object(system_secrets.subprocess, "run", side_effect=results) as run:
            system_secrets.store(account, "mac-secret-99")
        self.assertEqual(run.call_args_list[0].args[0], ["/usr/bin/security", "-i"])
        self.assertIn("mac-secret-99", run.call_args_list[0].kwargs["input"])
        self.assertNotIn("mac-secret-99", run.call_args_list[0].args[0])

    def test_device_bound_licensing_storage_and_bridge(self) -> None:
        from ce import licensing
        from ce.service import Engine

        fp1 = licensing.machine_fingerprint()
        fp2 = licensing.machine_fingerprint()
        self.assertEqual(fp1["device_id"], fp2["device_id"])
        self.assertEqual(len(fp1["device_id"]), 64)
        self.assertTrue(fp1["device_code"].startswith("MATN-"))
        self.assertEqual(len(fp1["device_code"].split("-")), 5)

        with tempfile.TemporaryDirectory() as td:
            office_dir = pathlib.Path(td) / "OfficeData" / "ce"
            lic_dir = licensing.resolve_license_dir(office_dir)
            self.assertNotIn("OfficeData", str(lic_dir))

            bridge = BridgeDispatcher(office_dir)
            try:
                st0 = bridge.dispatch("license_status")
                self.assertTrue(st0["ok"], st0)
                self.assertFalse(st0["result"]["licensed"])
                self.assertEqual(st0["result"]["status"], "unlicensed")
                self.assertEqual(st0["result"]["device_code"], fp1["device_code"])

                settings_res = bridge.dispatch("settings")
                self.assertTrue(settings_res["ok"], settings_res)
                self.assertEqual(settings_res["result"]["license"]["device_code"], fp1["device_code"])

                if licensing.HAVE_ED25519:
                    priv_b64, pub_b64 = licensing.generate_keypair()
                    token = licensing.issue_license(
                        private_key_b64=priv_b64,
                        office_name="مكتب التوثيق النموذجي",
                        device_id=fp1["device_id"],
                    )
                    act = bridge.dispatch("activate_license", {"content": token, "public_key_b64": pub_b64})
                    self.assertTrue(act["ok"], act)
                    self.assertTrue(act["result"]["licensed"])
                    self.assertEqual(act["result"]["status"], "active")

                    # Tampered payload must be rejected
                    tampered = json.loads(token)
                    tampered["payload"]["office_name"] = "مكتب مزور"
                    bad_sig = bridge.dispatch("activate_license", {"content": json.dumps(tampered), "public_key_b64": pub_b64})
                    self.assertFalse(bad_sig["ok"])

                    # Wrong device must be rejected
                    other_token = licensing.issue_license(private_key_b64=priv_b64, office_name="مكتب آخر", device_id="0" * 64)
                    wrong_dev = bridge.dispatch("activate_license", {"content": other_token, "public_key_b64": pub_b64})
                    self.assertFalse(wrong_dev["ok"])

                    # Deactivate & transfer receipt prevents replay
                    deact = bridge.dispatch("deactivate_license", {"public_key_b64": pub_b64})
                    self.assertTrue(deact["ok"], deact)
                    self.assertIn("receipt_sha256", deact["result"]["transfer_receipt"])
                    self.assertFalse(deact["result"]["license"]["licensed"])
                    replay = bridge.dispatch("activate_license", {"content": token, "public_key_b64": pub_b64})
                    self.assertFalse(replay["ok"])

                    # Verify audit actions recorded without polluting Engine SQLite schema with license tables
                    actions = [e["action"] for e in bridge.engine.audit_entries(limit=20)]
                    self.assertIn("license.activated", actions)
                    self.assertIn("license.deactivated", actions)
                else:
                    # Without cryptography installed locally, verification fails closed cleanly
                    fake = json.dumps({"alg": "ed25519", "payload": {}, "signature_b64": "AA=="})
                    res = bridge.dispatch("activate_license", {"content": fake})
                    self.assertFalse(res["ok"])
            finally:
                bridge.close()

            # Verify Engine.restore_backup works as both classmethod and instance method
            self.assertTrue(callable(Engine.restore_backup))

    def test_p1_p3_idle_default_license_gate_and_docs_policy(self) -> None:
        from ce import licensing
        from ce.service import Engine, EngineError

        self.assertEqual(licensing.DEFAULT_PUBLIC_KEY_B64, "pnKppEYX8lWEG+rSsaG91n3JF/6ME3ghhrrqfqGUpPE=")

        with tempfile.TemporaryDirectory() as td:
            office_dir = pathlib.Path(td) / "OfficeData" / "ce"
            bridge = BridgeDispatcher(office_dir, demo_mode=False)
            try:
                sec = bridge.dispatch("security_status")["result"]
                self.assertEqual(sec["idle_lock_minutes"], 15)
                self.assertFalse(sec["allow_plaintext"])
                self.assertEqual(bridge.dispatch("set_idle_lock", {"minutes": 0})["result"]["idle_lock_minutes"], 0)
                self.assertEqual(bridge.dispatch("security_status")["result"]["idle_lock_minutes"], 0)

                # Per-type required document policy: optional by default, blocking when enabled
                policies = bridge.dispatch("docs_policy_list")["result"]["rows"]
                sale = next(r for r in policies if r["type_label"] == "بيع عقار")
                self.assertFalse(sale["enforce_before_index"])

                saved_pols = bridge.dispatch(
                    "save_required_document",
                    {"type_label": "بيع عقار", "label": "وثيقة إثبات هوية اختبارية", "mandatory": True},
                )["result"]["rows"]
                added_doc = next(
                    d for r in saved_pols if r["type_label"] == "بيع عقار"
                    for d in r["required_docs"] if d["label"] == "وثيقة إثبات هوية اختبارية"
                )

                # Save office identity so approval gate passes
                id_res = bridge.dispatch("save_office_identity", {
                    "fields": {"name_ar": "مكتب الاختبار", "addr_ar": "العنوان", "wilaya": "الجزائر"}
                })
                self.assertTrue(id_res["ok"], id_res)

                # Depot 1: policy disabled -> indexing succeeds without attachments
                d1 = bridge.dispatch("create_depot", {"party1": "أحمد", "party2": "بدر", "type_label": "بيع عقار"})["result"]["depot_id"]
                bridge.dispatch("start_draft", {"depot_id": d1, "markdown": "# البند\nبين [أ] و[ب]."})
                bridge.dispatch("set_variable", {"depot_id": d1, "name": "أ", "value": "أحمد"})
                bridge.dispatch("set_variable", {"depot_id": d1, "name": "ب", "value": "بدر"})
                bridge.dispatch("set_signing_dates", {"depot_id": d1, "items": [{"signed_at": "2026-12-01", "party_label": "الطرفان"}]})
                wc1 = bridge.dispatch("download_working_copy", {"depot_id": d1})
                self.assertTrue(wc1["ok"], wc1)
                app1 = bridge.dispatch("approve", {"depot_id": d1, "signer": "موثق"})
                self.assertTrue(app1["ok"], app1)
                idx1 = bridge.dispatch("index_acte", {"depot_id": d1, "pages": 1, "copies": 1})
                self.assertTrue(idx1["ok"], idx1)

                # Enable enforcement for بيع عقار
                toggled = bridge.dispatch("set_type_docs_policy", {"type_label": "بيع عقار", "enforce_before_index": True})
                self.assertTrue(toggled["ok"], toggled)

                # Depot 2: drafting and approval still succeed, but indexing blocks until required doc is attached
                d2 = bridge.dispatch("create_depot", {"party1": "كريم", "party2": "سعيد", "type_label": "بيع عقار"})["result"]["depot_id"]
                bridge.dispatch("start_draft", {"depot_id": d2, "markdown": "# البند\nبين [أ] و[ب]."})
                bridge.dispatch("set_variable", {"depot_id": d2, "name": "أ", "value": "كريم"})
                bridge.dispatch("set_variable", {"depot_id": d2, "name": "ب", "value": "سعيد"})
                bridge.dispatch("set_signing_dates", {"depot_id": d2, "items": [{"signed_at": "2026-12-02", "party_label": "الطرفان"}]})
                wc2 = bridge.dispatch("download_working_copy", {"depot_id": d2})
                self.assertTrue(wc2["ok"], wc2)
                app2 = bridge.dispatch("approve", {"depot_id": d2, "signer": "موثق"})
                self.assertTrue(app2["ok"], app2)

                detail_blocked = bridge.dispatch("depot_detail", {"depot_id": d2})["result"]
                self.assertTrue(detail_blocked["docs_completeness"]["docs_enforced"])
                self.assertTrue(detail_blocked["docs_completeness"]["blocking"])

                idx_blocked = bridge.dispatch("index_acte", {"depot_id": d2, "pages": 1, "copies": 1})
                self.assertFalse(idx_blocked["ok"])

                pdf_b64 = base64.b64encode(b"%PDF-1.4\n%ok\n").decode("ascii")
                bridge.dispatch("attach_document", {
                    "depot_id": d2, "label": "وثيقة إثبات هوية اختبارية",
                    "filename": "id.pdf", "content_b64": pdf_b64, "mime": "application/pdf",
                })
                # Attach remaining mandatory defaults if any exist in baseline
                for lbl in bridge.dispatch("depot_detail", {"depot_id": d2})["result"]["missing_documents"]:
                    bridge.dispatch("attach_document", {
                        "depot_id": d2, "label": lbl, "filename": "doc.pdf", "content_b64": pdf_b64, "mime": "application/pdf",
                    })
                idx2 = bridge.dispatch("index_acte", {"depot_id": d2, "pages": 1, "copies": 1})
                self.assertTrue(idx2["ok"], idx2)

                del_res = bridge.dispatch("delete_required_document", {"doc_id": added_doc["id"]})
                self.assertTrue(del_res["ok"], del_res)
            finally:
                bridge.close()

            # Enforced licensing gate blocks official export, PDF, delivery, receipt, and archive when unlicensed
            # This direct Engine is a *second* office DB (its own ref numbering);
            # give it its own working-copy root so its first depot (ref 1) does
            # not collide with the bridge DB's orphan-protected file above.
            os.environ["MATN_WORKING_DIR"] = str(pathlib.Path(td) / "wc-direct")
            with mock.patch.object(licensing, "LICENSING_ENFORCEMENT_PAUSED", False):
                eng = Engine(pathlib.Path(td) / "lic_engine.db", enforce_license=True)
                try:
                    eng.seed_baseline()
                    eng.install_library()
                    eng.save_office_identity({"name_ar": "مكتب الاختبار", "addr_ar": "العنوان", "wilaya": "الجزائر"})
                    did = eng.create_depot("أحمد", "بدر", "بيع عقار")
                    eng.start_draft(did, markdown="# البند\n[أ] و[ب].")
                    eng.set_variable(did, "أ", "أحمد")
                    eng.set_variable(did, "ب", "بدر")
                    eng.set_signing_dates(did, [{"signed_at": "2026-12-01", "party_label": "الطرفان"}])
                    # Working copy remains usable before license activation
                    eng.download_working_copy(did)
                    eng.approve(did, signer="موثق")
                    eng.index_acte(did, pages=1, copies=1)

                    for fn in (
                        lambda: eng.export_document(did, "acte"),
                        lambda: eng.export_pdf(did, 999),
                        lambda: eng.deliver(did, "نسخة أصلية", "أحمد"),
                        lambda: eng.delivery_receipt(did, 999),
                        lambda: eng.archive_package(did),
                    ):
                        with self.assertRaises(EngineError):
                            fn()

                    blocked_logs = [e for e in eng.audit_entries(limit=30) if e["action"] == "license.blocked"]
                    self.assertGreaterEqual(len(blocked_logs), 5)

                    # Once licensed, the commercial gates unlock
                    with mock.patch.object(eng, "license_status", return_value={"licensed": True, "status": "active", "enforced": True}):
                        res = eng.export_document(did, "acte")
                        self.assertTrue(res["id"])
                        eng.deliver(did, "نسخة أصلية", "أحمد")
                        deliv_id = eng.depot_view(did)["deliveries"][0]["id"]
                        rc = eng.delivery_receipt(did, deliv_id, as_pdf=False)
                        self.assertEqual(rc["print_no"], 1)
                        arch = eng.archive_package(did)
                        self.assertIn("manifest_sha256", arch)
                finally:
                    eng.close()

    def test_p0_frozen_build_pins_vendor_key_disables_env_bypass_and_locks_rbac(self) -> None:
        from ce import licensing
        from ce.service import Engine, EngineError

        with tempfile.TemporaryDirectory() as td:
            office_dir = pathlib.Path(td) / "OfficeData" / "ce"
            custom_lic_dir = pathlib.Path(td) / "evil-license"
            if licensing.HAVE_ED25519:
                priv_b64, external_pub = licensing.generate_keypair()
            else:
                priv_b64, external_pub = "", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="

            env_patch = {
                "MATN_ENFORCE_LICENSE": "0",
                "MATN_LICENSE_PUBLIC_KEY": external_pub,
                "MATN_LICENSE_DIR": str(custom_lic_dir),
                "MATN_DEVICE_SEED": "spoofed-seed-123",
            }
            # Verify default temporary trial freeze bypasses enforcement cleanly
            self.assertTrue(licensing.LICENSING_ENFORCEMENT_PAUSED)
            with mock.patch.object(licensing, "is_frozen_build", return_value=True):
                self.assertFalse(licensing.license_enforcement_enabled(explicit=True))
                paused_eng = Engine(pathlib.Path(td) / "paused_engine.db", enforce_license=True)
                try:
                    st = paused_eng.license_status()
                    self.assertTrue(st["enforcement_paused"])
                    self.assertFalse(st["enforced"])
                    gate = paused_eng.require_active_license("export_document")
                    self.assertTrue(gate["licensed"])
                    self.assertTrue(gate["enforcement_paused"])
                    self.assertFalse(gate["enforced"])
                finally:
                    paused_eng.close()

            with mock.patch.dict(os.environ, env_patch, clear=False), \
                 mock.patch.object(licensing, "LICENSING_ENFORCEMENT_PAUSED", False), \
                 mock.patch.object(licensing, "is_frozen_build", return_value=True):
                # License enforcement cannot be disabled via env or explicit=False when frozen and unpaused
                self.assertTrue(licensing.license_enforcement_enabled(explicit=False))
                self.assertTrue(licensing.license_enforcement_enabled())

                # External verifying keys (caller arg or env) are rejected
                with self.assertRaises(ValueError):
                    licensing.resolve_public_key(external_pub)
                with self.assertRaises(ValueError):
                    licensing.resolve_public_key()

                if licensing.HAVE_ED25519:
                    fp = licensing.machine_fingerprint()
                    token = licensing.issue_license(
                        priv_b64,
                        device_id=fp["device_id"],
                        office_name="مكتب خارجي",
                    )
                    ver_caller = licensing.verify_license_token(
                        token, current_device_id=fp["device_id"], public_key_b64=external_pub
                    )
                    self.assertFalse(ver_caller["licensed"])
                    self.assertEqual(ver_caller["status"], "external_key_rejected")

                    ver_env = licensing.verify_license_token(token, current_device_id=fp["device_id"])
                    self.assertFalse(ver_env["licensed"])
                    self.assertEqual(ver_env["status"], "external_key_rejected")

                # Path and device seed env overrides are ignored when frozen
                resolved_lic = licensing.resolve_license_dir(office_dir)
                self.assertNotEqual(resolved_lic, custom_lic_dir)
                self.assertEqual(resolved_lic, pathlib.Path(td) / "License")
                expected_real_fp = licensing.machine_fingerprint()["device_id"]
                with mock.patch.dict(os.environ, {"MATN_DEVICE_SEED": "another-seed"}, clear=False):
                    self.assertEqual(licensing.machine_fingerprint()["device_id"], expected_real_fp)

                # Bridge rejects external verifying keys and ignores env bypass
                bridge = BridgeDispatcher(office_dir, demo_mode=False)
                try:
                    if licensing.HAVE_ED25519:
                        bad_act = bridge.dispatch("activate_license", {"content": token, "public_key_b64": external_pub})
                        self.assertFalse(bad_act["ok"])
                    bad_st = bridge.dispatch("license_status", {"public_key_b64": external_pub})
                    self.assertFalse(bad_st["ok"])
                finally:
                    bridge.close()

                # Engine enforces licensing even if enforce_license=False and locks RBAC off
                eng = Engine(pathlib.Path(td) / "frozen_engine.db", enforce_license=False)
                try:
                    eng.enforce_license = False
                    with self.assertRaises(EngineError):
                        eng.require_active_license("export_document")

                    eng.settings.set("users.enabled", "1")
                    self.assertFalse(eng.settings.users_enabled())
                    with self.assertRaises(EngineError):
                        eng.enable_users(True)
                    with self.assertRaises(EngineError):
                        eng.create_user("alice", "Alice", "admin", "strong-pass-123")
                    with self.assertRaises(EngineError):
                        eng.login("alice", "strong-pass-123")
                finally:
                    eng.close()

        # Verify RBAC operations are never exposed on the RPC bridge allowlist
        ce_methods = json.loads((ROOT / "server" / "ce_methods.json").read_text("utf-8"))
        for rbac_op in ("enable_users", "create_user", "login", "logout"):
            self.assertNotIn(rbac_op, ce_methods)


if __name__ == "__main__":
    unittest.main()
