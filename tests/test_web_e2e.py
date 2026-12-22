"""End-to-end verification for Matn's unified Web UI (web/dist/index.html) + server.js + ce_bridge.py.

Covers:
  1. First-run local passcode setup & authenticated Bearer session.
  2. Office identity save & vault security status inspection.
  3. Creating a depot + party binding.
  4. Draft authoring with variables & tafqeet for amount, date, area, number, and year_letters.
  5. Confirming tafqeet kinds come from Python segments, never a JS mapping.
  6. Working-copy DOCX export (valid OOXML zip), signing date, approval & draft freeze.
  7. Acte indexing and official DOCX export.
  8. Backup creation & restore verification into a separate temporary directory.
"""
from __future__ import annotations

import base64
import io
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB_DIST = ROOT / "web" / "dist" / "index.html"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_json(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict]:
    headers = {"Origin": base_url}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        return err.code, json.loads(raw) if raw.startswith("{") else {"raw": raw}


def _wait_ready(base_url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            code, body = _http_json(base_url, "/api/auth/status")
            if code == 200 and "needsSetup" in body:
                return
        except Exception:
            pass
        time.sleep(0.15)
    raise RuntimeError(f"server.js did not become ready at {base_url}")


def _assert_valid_docx(raw: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = set(zf.namelist())
        assert "[Content_Types].xml" in names, "missing [Content_Types].xml"
        assert "word/document.xml" in names, "missing word/document.xml"


class UnifiedWebE2ETest(unittest.TestCase):
    def test_web_dist_uses_python_tafqeet_kinds_not_js_mapping(self) -> None:
        html = WEB_DIST.read_text("utf-8")
        # The UI renders Python-supplied segment kinds verbatim...
        self.assertIn("seg.tafqeet_kind", html)
        # ...and contains no JS filter->kind classification of its own.
        self.assertNotIn("name === 'year_letters') return 'year'", html)
        self.assertNotIn("tafqeetKindForFilter", html)

    def test_full_single_office_workflow_over_http_bridge(self) -> None:
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"
        with tempfile.TemporaryDirectory() as td:
            data_dir = pathlib.Path(td) / "office"
            env = os.environ.copy()
            env["HOST"] = "127.0.0.1"
            env["PORT"] = str(port)
            env["CE_DATA_DIR"] = str(data_dir)
            env["MATN_DEMO_MODE"] = "0"
            # الاختبار يتحقق من مسار عمل موحّد بلا تشفير تلقائي؛ المخزن
            # الحقيقي (Credential Manager على Windows) يعطّل عبر هذا المفتاح.
            env["MATN_AUTO_VAULT"] = "0"
            env.setdefault("CE_ALLOW_FALLBACK_CRYPTO", "1")
            env["CE_KDF_ITERATIONS"] = "1200"
            env["MATN_WORKING_DIR"] = str(pathlib.Path(td) / "wc")

            proc = subprocess.Popen(
                ["node", "tests/web_e2e_server.js"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                _wait_ready(base_url)

                # Unauthenticated /api/ce must be rejected.
                code, _ = _http_json(base_url, "/api/ce", method="POST", payload={"method": "meta", "params": {}})
                self.assertEqual(code, 401)

                # 1. First-run setup.
                code, status = _http_json(base_url, "/api/auth/status")
                self.assertEqual(code, 200)
                self.assertTrue(status["needsSetup"])

                passcode = "MatnOffice#2026!"
                code, setup = _http_json(
                    base_url,
                    "/api/auth/setup",
                    method="POST",
                    payload={"passcode": passcode},
                )
                self.assertEqual(code, 200, setup)
                token = setup["token"]
                self.assertTrue(token)

                def rpc(method: str, **params) -> dict:
                    c, body = _http_json(
                        base_url,
                        "/api/ce",
                        method="POST",
                        payload={"method": method, "params": params},
                        token=token,
                    )
                    self.assertEqual(c, 200, f"{method} failed: {body}")
                    self.assertTrue(body.get("ok"), f"{method} returned error: {body}")
                    return body["result"]

                # 2. Office identity + vault security status.
                rpc(
                    "save_office_identity",
                    fields={
                        "name_ar": "مكتب التوثيق التجريبي",
                        "addr_ar": "شارع التجربة 12",
                        "wilaya": "الجزائر",
                        "baladia": "الجزائر الوسطى",
                    },
                )
                sec = rpc("security_status")
                self.assertIn(sec["automatic"], {"active", "unavailable", "not_configured", "locked"})

                # 3. Create depot & bind a party.
                depot = rpc(
                    "create_depot",
                    party1="كريم بن علي",
                    party2="سليم بن يوسف",
                    type_label="بيع عقار",
                    declared_value=2500000,
                )
                depot_id = int(depot["depot_id"])
                party = rpc(
                    "party_save",
                    payload={
                        "kind": "individual",
                        "name": "كريم بن علي",
                        "identifier": "100000000001",
                        "gender": "m",
                    },
                )
                self.assertIn("id", party["party"])

                # 4. Draft with all tafqeet filter types including year_letters.
                md = (
                    "# المادة الأولى: الثمن والمواصفات\n"
                    "الثمن: [الثمن|amount_letters].\n"
                    "المساحة: [المساحة|area_letters].\n"
                    "العدد: [العدد|number_letters].\n"
                    "التاريخ: [التاريخ|date_letters].\n"
                    "السنة: [السنة|year_letters].\n"
                )
                rpc("start_draft", depot_id=depot_id, markdown=md)
                rpc("set_variable", depot_id=depot_id, name="الثمن", value="250000")
                rpc("set_variable", depot_id=depot_id, name="المساحة", value="132.46")
                rpc("set_variable", depot_id=depot_id, name="العدد", value="125")
                rpc("set_variable", depot_id=depot_id, name="التاريخ", value="2026-03-04")
                rpc("set_variable", depot_id=depot_id, name="السنة", value="2026-03-04")

                self.assertEqual(
                    rpc("tafqeet", kind="year", value="2026-03-04")["text"],
                    "ألفان وستة وعشرون (2026)",
                )
                self.assertEqual(
                    rpc("tafqeet", kind="year", value="2026-03-04")["words"],
                    "ألفان وستة وعشرون (2026)",
                )
                self.assertIn("250,000", rpc("tafqeet", kind="amount", value="250000")["text"])
                self.assertIn("132.46", rpc("tafqeet", kind="area", value="132.46")["text"])
                self.assertEqual(rpc("tafqeet", kind="number", value="125")["text"], "مائة وخمسة وعشرون (125)")
                self.assertIn("2026-03-04", rpc("tafqeet", kind="date", value="2026-03-04")["text"])

                # Python segments classify every tafqeet filter for the UI.
                detail = rpc("depot_detail", depot_id=depot_id)
                seg_kinds = {
                    seg.get("tafqeet_kind")
                    for clause in detail["clauses"]
                    for seg in clause.get("segments", [])
                    if seg.get("type") == "variable"
                }
                self.assertTrue({"amount", "area", "number", "date", "year"} <= seg_kinds, seg_kinds)

                preview = rpc("preview_draft_text", depot_id=depot_id)
                self.assertIn("ألفان وستة وعشرون (2026)", json.dumps(preview, ensure_ascii=False))

                # 5. Signing date + working-copy DOCX export before approval (single local file, no browser Blob).
                rpc("set_signing_dates", depot_id=depot_id, items=[{"signed_at": "2026-03-04", "label": "التوقيع"}])
                wc = rpc("download_working_copy", depot_id=depot_id)
                self.assertIsNone(wc["download"])
                _assert_valid_docx(pathlib.Path(wc["file"]["abs_path"]).read_bytes())

                # 6. Approval + draft freeze.
                approved = rpc("approve", depot_id=depot_id, signer="الأستاذة نادية")
                self.assertTrue(approved["view"]["attestation"]["docx_sha"])

                c, blocked = _http_json(
                    base_url,
                    "/api/ce",
                    method="POST",
                    payload={
                        "method": "save_draft",
                        "params": {"depot_id": depot_id, "markdown": "تعديل غير مسموح", "reason": "test"},
                    },
                    token=token,
                )
                self.assertEqual(c, 200)
                self.assertFalse(blocked.get("ok"))
                self.assertTrue(blocked.get("error"))

                # 7. Index acte + official DOCX export.
                indexed = rpc("index_acte", depot_id=depot_id)
                self.assertGreaterEqual(indexed["acte"]["num"], 1)
                official = rpc("export_document", depot_id=depot_id, template_key="acte")
                downloaded = rpc("download_file", generated_id=official["file"]["id"])
                _assert_valid_docx(base64.b64decode(downloaded["content_b64"]))

                # 8. Backup & restore verification into a separate temp directory.
                backup = rpc("backup_create")
                self.assertNotIn("content_b64", backup)
                restored = rpc(
                    "backup_restore_check",
                    source_path=str(pathlib.Path(data_dir, backup["staged_rel"])),
                )
                self.assertTrue(restored["ok"], restored)
                report = restored["report"]
                counts = report.get("counts", {})
                self.assertEqual(counts.get("depot"), 1, report)
                self.assertEqual(counts.get("acte"), 1, report)
                self.assertEqual(counts.get("brouillon"), 1, report)
                self.assertEqual(counts.get("brouillon_variable"), 5, report)
                self.assertEqual(counts.get("attestation"), 1, report)
                self.assertEqual(counts.get("signing_date"), 1, report)
            finally:
                # Do not terminate Node abruptly: its Python bridge owns SQLite
                # connections in a child process. The harness closes the HTTP
                # listener, sends EOF to Python, and waits for Engine.close().
                try:
                    if proc.poll() is None and proc.stdin:
                        proc.stdin.write("MATN_TEST_SHUTDOWN\n")
                        proc.stdin.flush()
                        proc.stdin.close()
                    proc.wait(timeout=15)
                except (BrokenPipeError, OSError, subprocess.TimeoutExpired):
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait(timeout=5)
                finally:
                    if proc.stdout:
                        proc.stdout.close()
                    if proc.stderr:
                        proc.stderr.close()


if __name__ == "__main__":
    unittest.main()
