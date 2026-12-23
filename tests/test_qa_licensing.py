"""Tests for QA license issuance, activation request export, and strict Production/QA isolation."""
from __future__ import annotations

import builtins
import datetime as dt
import io
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import types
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


def _fake_qa_channel_import(qa_pub_b64: str):
    real_import = builtins.__import__
    mod = types.ModuleType(licensing._FROZEN_CHANNEL_MODULE)
    mod.BUILD_CHANNEL = "qa"
    mod.QA_PUBLIC_KEY_B64 = qa_pub_b64

    def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: ANN001
        if name == licensing._FROZEN_CHANNEL_MODULE:
            return mod
        return real_import(name, globals, locals, fromlist, level)

    return _guarded_import


class QaLicensingWorkflowTest(unittest.TestCase):
    def test_activation_request_export_works_when_locked_and_staged(self) -> None:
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
                    "name_ar": "مكتب التوثيق التجريبي",
                    "addr_ar": "الجزائر",
                    "wilaya": "الجزائر",
                })
                # 1. Staged HTTP download path (dest_path omitted)
                staged = bridge.dispatch("export_activation_request", {})
                self.assertTrue(staged["ok"], staged)
                req = staged["result"]["request"]
                self.assertEqual(req["type"], licensing.ACTIVATION_REQUEST_TYPE)
                self.assertEqual(req["device_id"], fp["device_id"])
                self.assertEqual(req["device_code"], fp["device_code"])
                self.assertEqual(req["office_name"], "مكتب التوثيق التجريبي")
                self.assertEqual(len(req["device_id"]), 64)
                staged_rel = staged["result"]["request_file"]["staged_rel"]
                self.assertTrue(staged_rel.startswith("downloads/"))
                parsed = licensing.parse_activation_request((office_dir / staged_rel).read_text("utf-8"))
                self.assertEqual(parsed["device_id"], fp["device_id"])

                # 2. Works even when database vault is locked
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

            # 4. Integrity check rejects tampered SHA-256 and truncated device_code
            tampered = dict(req)
            tampered["office_name"] = "مكتب مزور"
            with self.assertRaises(ValueError):
                licensing.parse_activation_request(json.dumps(tampered))
            with self.assertRaises(ValueError):
                licensing.normalize_device_id(fp["device_code"])

    def test_offline_issuer_cli_keygen_issue_verify_and_activate_qa_build(self) -> None:
        if not licensing.HAVE_ED25519:
            self.skipTest("Ed25519 backend unavailable")

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            keys_dir = base / "offline-keys"
            req_path = base / "qa-request.json"
            lic_path = base / "qa-device.lic"

            # 1. Generate dedicated QA keypair via CLI
            kg = subprocess.run(
                [sys.executable, str(ISSUER_TOOL), "keygen", "--out-dir", str(keys_dir), "--json"],
                capture_output=True, text=True, check=True,
            )
            kg_data = json.loads(kg.stdout)
            priv_file = pathlib.Path(kg_data["private_key_saved"])
            pub_file = pathlib.Path(kg_data["public_key_saved"])
            self.assertTrue(priv_file.is_file() and pub_file.is_file())
            qa_pub = kg_data["public_key_b64"]
            self.assertNotEqual(qa_pub, licensing.DEFAULT_PUBLIC_KEY_B64)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(priv_file.stat().st_mode), 0o600)

            # 2. Export QA activation request cleanly
            with mock.patch.dict(os.environ, {"MATN_BUILD_CHANNEL": "qa", "MATN_QA_PUBLIC_KEY_B64": qa_pub}, clear=False):
                req_obj = licensing.build_activation_request(office_name="مكتب اختبار الجودة QA")
            req_path.write_text(json.dumps(req_obj, ensure_ascii=False, indent=2), encoding="utf-8")

            # 3. Inspect request & refuse truncated MATN-XXXX codes
            insp = subprocess.run(
                [sys.executable, str(ISSUER_TOOL), "inspect-request", "--request", str(req_path), "--json"],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(insp.stdout)["device_id"], req_obj["device_id"])

            short_code_err = subprocess.run(
                [
                    sys.executable, str(ISSUER_TOOL), "issue",
                    "--device-id", req_obj["device_code"],
                    "--private-key-file", str(priv_file),
                    "--office-name", "مكتب اختبار",
                    "--edition", "qa",
                    "--out", str(base / "bad.lic"),
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(short_code_err.returncode, 0)
            self.assertIn("64", short_code_err.stderr)

            # 4. Issue QA license offline from request (defaults to 30 days)
            iss = subprocess.run(
                [
                    sys.executable, str(ISSUER_TOOL), "issue",
                    "--request", str(req_path),
                    "--private-key-file", str(priv_file),
                    "--out", str(lic_path),
                    "--json",
                ],
                capture_output=True, text=True, check=True,
            )
            iss_data = json.loads(iss.stdout)
            self.assertEqual(iss_data["channel"], "qa")
            self.assertEqual(iss_data["edition"], "qa")
            self.assertTrue(iss_data["expires_at"])

            # 5. CLI verify passes for matching QA key/request and fails for wrong device/key
            vf_ok = subprocess.run(
                [
                    sys.executable, str(ISSUER_TOOL), "verify",
                    "--license", str(lic_path),
                    "--public-key-file", str(pub_file),
                    "--request", str(req_path),
                    "--channel", "qa",
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(vf_ok.returncode, 0, vf_ok.stderr + vf_ok.stdout)

            vf_wrong_dev = subprocess.run(
                [
                    sys.executable, str(ISSUER_TOOL), "verify",
                    "--license", str(lic_path),
                    "--public-key-file", str(pub_file),
                    "--device-id", "f" * 64,
                    "--channel", "qa",
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(vf_wrong_dev.returncode, 2)

            # 6. Simulate frozen QA build activating & exercising gated operations
            qa_token = lic_path.read_text("utf-8")
            office_dir = base / "qa_frozen" / "OfficeData" / "ce"
            os.environ["MATN_WORKING_DIR"] = str(base / "wc-qa")
            with mock.patch.dict(
                os.environ,
                {"MATN_ENFORCE_LICENSE": "0", "MATN_LICENSE_PUBLIC_KEY": licensing.DEFAULT_PUBLIC_KEY_B64},
                clear=False,
            ), mock.patch.object(licensing, "is_frozen_build", return_value=True), \
                 mock.patch.object(builtins, "__import__", side_effect=_fake_qa_channel_import(qa_pub)):
                self.assertEqual(licensing.build_channel(), "qa")
                self.assertEqual(licensing.active_pinned_public_key(), qa_pub)
                self.assertTrue(licensing.license_enforcement_enabled(explicit=False))

                eng = Engine(office_dir / "engine.db", auto_vault=False, enforce_license=False)
                try:
                    eng.seed_baseline()
                    eng.install_library()
                    eng.save_office_identity({"name_ar": "مكتب QA", "addr_ar": "الجزائر", "wilaya": "الجزائر"})
                    did = eng.create_depot("أحمد", "بدر", "بيع عقار")
                    eng.start_draft(did, markdown="# البند\n[أ] و[ب].")
                    eng.set_variable(did, "أ", "أحمد")
                    eng.set_variable(did, "ب", "بدر")
                    eng.set_signing_dates(did, [{"signed_at": "2026-12-01", "party_label": "الطرفان"}])
                    eng.download_working_copy(did)
                    eng.approve(did, signer="موثق")
                    eng.index_acte(did, pages=1, copies=1)

                    # Blocked before activation even with MATN_ENFORCE_LICENSE=0
                    with self.assertRaises(EngineError):
                        eng.export_document(did, "acte")

                    # External caller or env key override must still be rejected in frozen QA builds
                    with self.assertRaises(EngineError):
                        eng.activate_license(qa_token, public_key_b64=licensing.DEFAULT_PUBLIC_KEY_B64)
                    with self.assertRaises(EngineError):
                        eng.activate_license(qa_token)

                    # Activate via BridgeDispatcher file path flow (without poisoned MATN_LICENSE_PUBLIC_KEY)
                    os.environ.pop("MATN_LICENSE_PUBLIC_KEY", None)
                    bridge = BridgeDispatcher(office_dir, demo_mode=False, auto_vault=False)
                    try:
                        act = bridge.dispatch("activate_license_file", {"source_path": str(lic_path)})
                        self.assertTrue(act["ok"], act)
                        self.assertTrue(act["result"]["licensed"])
                        self.assertEqual(act["result"]["channel"], "qa")
                        self.assertEqual(act["result"]["edition"], "qa")
                    finally:
                        bridge.close()

                    exported = eng.export_document(did, "acte")
                    self.assertTrue(exported["id"])
                    self.assertTrue(eng.require_active_license("export_pdf")["licensed"])
                    import importlib.util
                    if importlib.util.find_spec("fpdf") is not None:
                        pdf_res = eng.export_pdf(did, exported["id"])
                        self.assertTrue(pdf_res["id"])
                    eng.deliver(did, "نسخة أصلية", "أحمد")
                    deliv_id = eng.depot_view(did)["deliveries"][0]["id"]
                    rc = eng.delivery_receipt(did, deliv_id, as_pdf=False)
                    self.assertEqual(rc["print_no"], 1)
                    arch = eng.archive_package(did)
                    self.assertIn("manifest_sha256", arch)

                    # Deactivating re-locks gates & blocks replay
                    deact = eng.deactivate_license()
                    self.assertFalse(deact["license"]["licensed"])
                    with self.assertRaises(EngineError):
                        eng.export_document(did, "acte")
                    with self.assertRaises(EngineError):
                        eng.activate_license(qa_token)
                finally:
                    eng.close()

            # 7. Strict Production Isolation: Production build MUST reject QA token unconditionally
            with mock.patch.object(licensing, "is_frozen_build", return_value=True):
                self.assertEqual(licensing.build_channel(), "production")
                self.assertEqual(licensing.active_pinned_public_key(), licensing.DEFAULT_PUBLIC_KEY_B64)
                prod_ver = licensing.verify_license_token(qa_token, current_device_id=req_obj["device_id"])
                self.assertFalse(prod_ver["licensed"])

            # Even if someone mocked/supplied qa_pub in non-frozen dev mode, channel="production" rejects edition="qa"
            dev_prod = licensing.verify_license_token(
                qa_token,
                current_device_id=req_obj["device_id"],
                public_key_b64=qa_pub,
                expected_channel="production",
            )
            self.assertFalse(dev_prod["licensed"])
            self.assertEqual(dev_prod["status"], "channel_mismatch")

            # 8. Expired QA license is rejected cleanly
            priv_b64 = priv_file.read_text("utf-8").strip()
            past_exp = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            expired_tok = licensing.issue_license(
                priv_b64,
                device_id=req_obj["device_id"],
                office_name="مكتب منتهي",
                edition="qa",
                channel="qa",
                expires_at=past_exp,
            )
            exp_res = licensing.verify_license_token(
                expired_tok,
                current_device_id=req_obj["device_id"],
                public_key_b64=qa_pub,
                expected_channel="qa",
            )
            self.assertFalse(exp_res["licensed"])
            self.assertEqual(exp_res["status"], "expired")


if __name__ == "__main__":
    unittest.main()
