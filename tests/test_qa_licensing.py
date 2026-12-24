"""Unified offline Ed25519 licensing, issuer CLI, and enforcement tests for Matn."""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
CE_CORE = ROOT / "contract-engine" / "core"
SERVER_DIR = ROOT / "server"
ISSUER_TOOL = ROOT / "contract-engine" / "tools" / "matn_license_issuer.py"

for path_entry in (str(CE_CORE), str(SERVER_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from ce import licensing  # noqa: E402
from ce.service import Engine, EngineError  # noqa: E402
from ce_bridge import BridgeDispatcher  # noqa: E402


def _load_issuer_module():
    spec = importlib.util.spec_from_file_location("matn_license_issuer", ISSUER_TOOL)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _build_legacy_request_with_channel(office_name: str = "مكتب قديم") -> dict:
    fp = licensing.machine_fingerprint()
    payload = {
        "type": licensing.ACTIVATION_REQUEST_TYPE,
        "v": licensing.FORMAT_VERSION,
        "channel": "qa",
        "edition_requested": "qa",
        "device_id": fp["device_id"],
        "device_code": fp["device_code"],
        "office_name": office_name,
        "platform": "Windows",
        "app_version": "0.3.0",
        "created_at": "2026-12-01T10:00:00Z",
    }
    payload["request_sha256"] = hashlib.sha256(licensing._canonical_json(payload)).hexdigest()
    return payload


def _issue_legacy_token_with_channel(priv_b64: str, *, device_id: str, edition: str = "qa") -> str:
    raw_priv = base64.b64decode(priv_b64)
    priv = licensing.Ed25519PrivateKey.from_private_bytes(raw_priv)
    payload = {
        "v": licensing.FORMAT_VERSION,
        "license_id": "LEGACYQA00112233",
        "office_name": "مكتب قديم",
        "device_id": device_id,
        "max_devices": 1,
        "channel": "qa",
        "edition": edition,
        "issued_at": "2026-12-01T10:00:00Z",
        "expires_at": "2099-12-31T23:59:59Z",
    }
    sig = priv.sign(licensing._canonical_json(payload))
    return json.dumps(
        {
            "alg": "ed25519",
            "payload": payload,
            "signature_b64": base64.b64encode(sig).decode("ascii"),
        },
        ensure_ascii=False,
        indent=2,
    )


class UnifiedLicensingWorkflowTest(unittest.TestCase):
    def test_activation_request_export_validation_and_legacy_compat(self) -> None:
        fp = licensing.machine_fingerprint()
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            office_dir = base / "OfficeData" / "ce"
            bridge = BridgeDispatcher(
                office_dir,
                demo_mode=False,
                auto_vault=False,
                file_roots=[office_dir / "uploads", office_dir / "downloads"],
            )
            try:
                bridge.engine.save_office_identity({
                    "name_ar": "مكتب التوثيق الموحد",
                    "addr_ar": "الجزائر",
                    "wilaya": "الجزائر",
                })
                # 1. Staged HTTP download path omits channel & edition_requested
                staged = bridge.dispatch("export_activation_request", {})
                self.assertTrue(staged["ok"], staged)
                req = staged["result"]["request"]
                self.assertEqual(req["type"], licensing.ACTIVATION_REQUEST_TYPE)
                self.assertNotIn("channel", req)
                self.assertNotIn("edition_requested", req)
                self.assertEqual(req["device_id"], fp["device_id"])
                self.assertEqual(req["device_code"], fp["device_code"])
                self.assertEqual(len(req["device_id"]), 64)
                self.assertRegex(req["request_sha256"], r"^[0-9a-f]{64}$")

                staged_rel = staged["result"]["request_file"]["staged_rel"]
                self.assertTrue(staged_rel.startswith("downloads/"))
                parsed = licensing.parse_activation_request((office_dir / staged_rel).read_text("utf-8"))
                self.assertEqual(parsed["device_id"], fp["device_id"])

                # 2. Works even when vault is locked
                bridge.engine.setup_encryption("very-strong-passphrase-2026")
                bridge.engine.lock_encryption()
                self.assertTrue(bridge.engine.locked)
                locked_req = bridge.dispatch("export_activation_request", {})
                self.assertTrue(locked_req["ok"], locked_req)
                self.assertEqual(locked_req["result"]["request"]["device_id"], fp["device_id"])
            finally:
                bridge.close()

            # 3. Desktop picked dest_path (unrestricted file_roots)
            desktop_bridge = BridgeDispatcher(base / "desktop_office", demo_mode=False, auto_vault=False)
            try:
                dest = base / "picked" / "req.json"
                exported = desktop_bridge.dispatch("export_activation_request", {"dest_path": str(dest)})
                self.assertTrue(exported["ok"], exported)
                self.assertTrue(exported["result"]["request_file"]["saved"])
                self.assertTrue(dest.is_file())
            finally:
                desktop_bridge.close()

            # 4. Strict request validation (missing sha256, wrong length, tampered, missing/mismatched device_code, truncated code)
            no_sha = {k: v for k, v in req.items() if k != "request_sha256"}
            with self.assertRaises(ValueError):
                licensing.parse_activation_request(json.dumps(no_sha))

            bad_sha_len = dict(req, request_sha256="abc123")
            with self.assertRaises(ValueError):
                licensing.parse_activation_request(json.dumps(bad_sha_len))

            tampered = dict(req, office_name="مكتب مزور")
            with self.assertRaises(ValueError):
                licensing.parse_activation_request(json.dumps(tampered))

            no_code = {k: v for k, v in req.items() if k not in ("device_code", "request_sha256")}
            no_code["request_sha256"] = hashlib.sha256(licensing._canonical_json(no_code)).hexdigest()
            with self.assertRaises(ValueError):
                licensing.parse_activation_request(json.dumps(no_code))

            wrong_code = {k: v for k, v in req.items() if k != "request_sha256"}
            wrong_code["device_code"] = "MATN-0000-0000-0000-0000"
            wrong_code["request_sha256"] = hashlib.sha256(licensing._canonical_json(wrong_code)).hexdigest()
            with self.assertRaises(ValueError):
                licensing.parse_activation_request(json.dumps(wrong_code))

            with self.assertRaises(ValueError):
                licensing.normalize_device_id(fp["device_code"])

            # 5. Legacy activation request with intact SHA-256 and "channel" is accepted and "channel" is stripped
            legacy_req = _build_legacy_request_with_channel()
            parsed_legacy = licensing.parse_activation_request(json.dumps(legacy_req))
            self.assertEqual(parsed_legacy["device_id"], fp["device_id"])
            self.assertNotIn("channel", parsed_legacy)
            self.assertNotIn("edition_requested", parsed_legacy)

    def test_issuer_cli_enforces_embedded_key_match_and_keeps_private_key_secret(self) -> None:
        if not licensing.HAVE_ED25519:
            self.skipTest("Ed25519 backend unavailable")

        issuer_mod = _load_issuer_module()
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            keys_dir = base / "offline-keys"
            req_path = base / "request.json"
            lic_path = base / "device.lic"

            # 1. keygen writes private key (0600) + public key to disk and NEVER prints private key
            kg = subprocess.run(
                [sys.executable, str(ISSUER_TOOL), "keygen", "--out-dir", str(keys_dir), "--json"],
                capture_output=True, text=True, check=True,
            )
            kg_data = json.loads(kg.stdout)
            priv_file = pathlib.Path(kg_data["private_key_saved"])
            pub_file = pathlib.Path(kg_data["public_key_saved"])
            self.assertTrue(priv_file.is_file() and pub_file.is_file())
            priv_b64 = priv_file.read_text("utf-8").strip()
            pub_b64 = pub_file.read_text("utf-8").strip()
            self.assertEqual(pub_b64, kg_data["public_key_b64"])
            self.assertNotIn(priv_b64, kg.stdout)
            self.assertNotIn(priv_b64, kg.stderr)
            self.assertNotIn("private_key_b64", kg_data)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(priv_file.stat().st_mode), 0o600)

            req_obj = licensing.build_activation_request(office_name="مكتب التوثيق النموذجي")
            req_path.write_text(json.dumps(req_obj, ensure_ascii=False, indent=2), encoding="utf-8")

            # 2. Mismatched key MUST fail check-key & issue BEFORE writing any .lic file
            chk_bad = subprocess.run(
                [sys.executable, str(ISSUER_TOOL), "check-key", "--private-key-file", str(priv_file), "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(chk_bad.returncode, 2)
            self.assertFalse(json.loads(chk_bad.stdout)["matches_embedded_public_key"])
            self.assertNotIn(priv_b64, chk_bad.stdout)
            self.assertNotIn(priv_b64, chk_bad.stderr)

            bad_out = base / "must-not-exist.lic"
            issue_bad = subprocess.run(
                [
                    sys.executable, str(ISSUER_TOOL), "issue",
                    "--request", str(req_path),
                    "--private-key-file", str(priv_file),
                    "--edition", "commercial",
                    "--perpetual",
                    "--out", str(bad_out),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(issue_bad.returncode, 2)
            self.assertIn("Private key mismatch", issue_bad.stderr)
            self.assertFalse(bad_out.exists(), "Mismatch key must abort before creating any .lic file")
            self.assertNotIn(priv_b64, issue_bad.stdout)
            self.assertNotIn(priv_b64, issue_bad.stderr)

            # 3. Matching key flow (with DEFAULT_PUBLIC_KEY_B64 mocked to pub_b64 in process)
            with mock.patch.object(licensing, "DEFAULT_PUBLIC_KEY_B64", pub_b64):
                out_buf = io.StringIO()
                err_buf = io.StringIO()
                with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                    rc_ok = issuer_mod.main(["check-key", "--private-key-file", str(priv_file), "--json"])
                self.assertEqual(rc_ok, 0)
                chk_data = json.loads(out_buf.getvalue())
                self.assertTrue(chk_data["matches_embedded_public_key"])
                self.assertNotIn(priv_b64, out_buf.getvalue())

                # Commercial requires explicit --days / --expires-at / --perpetual
                with self.assertRaises(ValueError):
                    issuer_mod.cmd_issue(argparse.Namespace(
                        request=str(req_path),
                        device_id=None,
                        private_key_file=str(priv_file),
                        private_key_env=None,
                        prompt_key=False,
                        office_name=None,
                        edition="commercial",
                        days=None,
                        expires_at=None,
                        perpetual=False,
                        max_devices=1,
                        license_id=None,
                        out=str(lic_path),
                        json=True,
                    ))
                self.assertFalse(lic_path.exists())

                out_buf = io.StringIO()
                err_buf = io.StringIO()
                with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                    rc_iss = issuer_mod.main([
                        "issue",
                        "--request", str(req_path),
                        "--private-key-file", str(priv_file),
                        "--edition", "trial",
                        "--out", str(lic_path),
                        "--json",
                    ])
                self.assertEqual(rc_iss, 0)
                self.assertTrue(lic_path.is_file())
                iss_summary = json.loads(out_buf.getvalue())
                self.assertEqual(iss_summary["edition"], "trial")
                self.assertTrue(iss_summary["expires_at"])
                self.assertNotIn("channel", iss_summary)
                self.assertNotIn(priv_b64, out_buf.getvalue())
                self.assertNotIn(priv_b64, err_buf.getvalue())

                out_buf = io.StringIO()
                with contextlib.redirect_stdout(out_buf):
                    rc_vf = issuer_mod.main([
                        "verify",
                        "--license", str(lic_path),
                        "--request", str(req_path),
                        "--json",
                    ])
                self.assertEqual(rc_vf, 0)
                vf_data = json.loads(out_buf.getvalue())
                self.assertTrue(vf_data["licensed"])
                self.assertEqual(vf_data["edition"], "trial")

                out_buf = io.StringIO()
                with contextlib.redirect_stdout(out_buf):
                    rc_wrong_dev = issuer_mod.main([
                        "verify",
                        "--license", str(lic_path),
                        "--device-id", "f" * 64,
                        "--json",
                    ])
                self.assertEqual(rc_wrong_dev, 2)
                self.assertEqual(json.loads(out_buf.getvalue())["status"], "device_mismatch")

    def test_all_three_editions_unlock_gates_and_frozen_hardening_holds(self) -> None:
        if not licensing.HAVE_ED25519:
            self.skipTest("Ed25519 backend unavailable")

        fp = licensing.machine_fingerprint()
        priv_b64, pub_b64 = licensing.generate_keypair()
        _, other_pub = licensing.generate_keypair()

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            office_dir = base / "frozen_app" / "OfficeData" / "ce"
            os.environ["MATN_WORKING_DIR"] = str(base / "wc")

            # Default temporary trial freeze lets frozen builds run all features without a license
            self.assertTrue(licensing.LICENSING_ENFORCEMENT_PAUSED)
            with mock.patch.dict(os.environ, {"MATN_WORKING_DIR": str(base / "wc-trial")}, clear=False), \
                 mock.patch.object(licensing, "is_frozen_build", return_value=True):
                free_eng = Engine(base / "trial_free" / "engine.db", auto_vault=False, enforce_license=True)
                try:
                    free_eng.seed_baseline()
                    free_eng.install_library()
                    free_eng.save_office_identity({"name_ar": "مكتب تجربة حرة", "addr_ar": "الجزائر", "wilaya": "الجزائر"})
                    free_did = free_eng.create_depot("أحمد", "بدر", "بيع عقار")
                    free_eng.start_draft(free_did, markdown="# البند\n[أ] و[ب].")
                    free_eng.set_variable(free_did, "أ", "أحمد")
                    free_eng.set_variable(free_did, "ب", "بدر")
                    free_eng.set_signing_dates(free_did, [{"signed_at": "2026-12-01", "party_label": "الطرفان"}])
                    free_eng.download_working_copy(free_did)
                    free_eng.approve(free_did, signer="موثق")
                    free_eng.index_acte(free_did, pages=1, copies=1)

                    st = free_eng.license_status()
                    self.assertTrue(st["enforcement_paused"])
                    self.assertFalse(st["enforced"])
                    exported_free = free_eng.export_document(free_did, "acte")
                    self.assertTrue(exported_free["id"])
                    if (
                        shutil.which("soffice")
                        or shutil.which("libreoffice")
                        or importlib.util.find_spec("fpdf") is not None
                    ):
                        pdf_res = free_eng.export_pdf(free_did, exported_free["id"])
                    else:
                        seen_docx: list[bytes] = []

                        def _spy_pdf(docx_bytes: bytes) -> tuple[bytes, str]:
                            seen_docx.append(docx_bytes)
                            return b"%PDF-1.4\n%paused-trial-smoke\n", "fallback-text-rtl"

                        with mock.patch("ce.services.export_service.to_pdf", side_effect=_spy_pdf):
                            pdf_res = free_eng.export_pdf(free_did, exported_free["id"])
                        self.assertEqual(len(seen_docx), 1)
                        self.assertTrue(seen_docx[0].startswith(b"PK"))
                    self.assertTrue(pdf_res["id"])
                    self.assertTrue(free_eng.vault.read(pdf_res["rel_path"]).startswith(b"%PDF"))
                    free_eng.deliver(free_did, "نسخة أصلية", "أحمد")
                    deliv_id = free_eng.depot_view(free_did)["deliveries"][0]["id"]
                    self.assertEqual(free_eng.delivery_receipt(free_did, deliv_id, as_pdf=False)["print_no"], 1)
                    self.assertIn("manifest_sha256", free_eng.archive_package(free_did))
                finally:
                    free_eng.close()

            with mock.patch.dict(
                os.environ,
                {"MATN_ENFORCE_LICENSE": "0", "MATN_LICENSE_PUBLIC_KEY": other_pub},
                clear=False,
            ), mock.patch.object(licensing, "LICENSING_ENFORCEMENT_PAUSED", False), \
                 mock.patch.object(licensing, "is_frozen_build", return_value=True), \
                 mock.patch.object(licensing, "DEFAULT_PUBLIC_KEY_B64", pub_b64):
                self.assertTrue(licensing.license_enforcement_enabled(explicit=False))
                with self.assertRaises(ValueError):
                    licensing.resolve_public_key()

                eng = Engine(office_dir / "engine.db", auto_vault=False, enforce_license=False)
                try:
                    eng.seed_baseline()
                    eng.install_library()
                    eng.save_office_identity({"name_ar": "مكتب موحد", "addr_ar": "الجزائر", "wilaya": "الجزائر"})
                    did = eng.create_depot("أحمد", "بدر", "بيع عقار")
                    eng.start_draft(did, markdown="# البند\n[أ] و[ب].")
                    eng.set_variable(did, "أ", "أحمد")
                    eng.set_variable(did, "ب", "بدر")
                    eng.set_signing_dates(did, [{"signed_at": "2026-12-01", "party_label": "الطرفان"}])
                    eng.download_working_copy(did)
                    eng.approve(did, signer="موثق")
                    eng.index_acte(did, pages=1, copies=1)

                    # Blocked before activation even with MATN_ENFORCE_LICENSE=0 & enforce_license=False
                    with self.assertRaises(EngineError):
                        eng.export_document(did, "acte")

                    # External caller key override rejected in frozen builds
                    valid_commercial = licensing.issue_license(
                        priv_b64,
                        device_id=fp["device_id"],
                        office_name="مكتب موحد",
                        edition="commercial",
                        expires_at=None,
                        require_embedded_key=True,
                    )
                    with self.assertRaises(EngineError):
                        eng.activate_license(valid_commercial, public_key_b64=other_pub)
                    with self.assertRaises(EngineError):
                        eng.activate_license(valid_commercial)

                    # Clean env without poisoned MATN_LICENSE_PUBLIC_KEY for normal frozen activation
                    os.environ.pop("MATN_LICENSE_PUBLIC_KEY", None)
                    self.assertEqual(licensing.resolve_public_key(), pub_b64)

                    for edition in ("qa", "trial", "commercial"):
                        exp = None if edition == "commercial" else "2099-12-31T23:59:59Z"
                        tok = licensing.issue_license(
                            priv_b64,
                            device_id=fp["device_id"],
                            office_name="مكتب موحد",
                            edition=edition,
                            expires_at=exp,
                            require_embedded_key=True,
                        )
                        act = eng.activate_license(tok)
                        self.assertTrue(act["licensed"])
                        self.assertEqual(act["edition"], edition)
                        self.assertNotIn("channel", act)
                        self.assertNotIn("token_" + "channel", act)

                        exported = eng.export_document(did, "acte")
                        self.assertTrue(exported["id"])
                        self.assertTrue(eng.require_active_license("export_pdf")["licensed"])

                        # Deactivating re-locks gate & blocks replay
                        deact = eng.deactivate_license()
                        self.assertFalse(deact["license"]["licensed"])
                        with self.assertRaises(EngineError):
                            eng.export_document(did, "acte")
                        with self.assertRaises(EngineError):
                            eng.activate_license(tok)

                    # Legacy signed token containing "channel": "qa" is verified & accepted
                    legacy_tok = _issue_legacy_token_with_channel(priv_b64, device_id=fp["device_id"], edition="qa")
                    legacy_act = eng.activate_license(legacy_tok)
                    self.assertTrue(legacy_act["licensed"])
                    self.assertEqual(legacy_act["edition"], "qa")
                    eng.deactivate_license()

                    # Wrong device rejected
                    other_dev_tok = licensing.issue_license(
                        priv_b64,
                        device_id="0" * 64,
                        office_name="مكتب آخر",
                        edition="trial",
                        require_embedded_key=True,
                    )
                    with self.assertRaises(EngineError):
                        eng.activate_license(other_dev_tok)

                    # Expired token rejected
                    past_exp = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    expired_tok = licensing.issue_license(
                        priv_b64,
                        device_id=fp["device_id"],
                        office_name="مكتب منتهي",
                        edition="trial",
                        expires_at=past_exp,
                        require_embedded_key=True,
                    )
                    exp_res = licensing.verify_license_token(expired_tok, current_device_id=fp["device_id"])
                    self.assertFalse(exp_res["licensed"])
                    self.assertEqual(exp_res["status"], "expired")

                    # Tampered signature/payload rejected
                    tampered = json.loads(valid_commercial)
                    tampered["payload"]["office_name"] = "مكتب مزور"
                    with self.assertRaises(EngineError):
                        eng.activate_license(json.dumps(tampered))
                finally:
                    eng.close()


if __name__ == "__main__":
    unittest.main()
