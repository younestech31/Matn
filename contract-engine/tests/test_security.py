"""Security controls adapted to the desktop (REQ-SEC-01 … SEC-05)."""
import pathlib

import pytest

from ce.export import generated_name_is_opaque
from ce.security import (CSP_POLICY, AppLock, hash_password, redact, verify_password)


def test_password_is_hashed_with_salt():
    a = hash_password("s3cret-pass")
    b = hash_password("s3cret-pass")
    assert a != b and a.startswith("pbkdf2_sha256$")
    assert verify_password("s3cret-pass", a)
    assert not verify_password("wrong", a)
    assert "s3cret-pass" not in a


def test_app_lock_cycle(engine):
    lock = AppLock(engine.settings)
    assert not lock.enabled
    with pytest.raises(ValueError):
        lock.set_password("123")
    lock.set_password("motdepasse")
    assert lock.unlock("motdepasse")
    assert not lock.unlock("faux")
    assert lock.state().failures == 1


def test_vault_names_are_opaque_and_inside_the_vault(engine):
    stored = engine.vault.store(b"payload", "docx")
    assert generated_name_is_opaque(stored.rel_path)
    assert not any("\u0600" <= ch <= "\u06FF" for ch in stored.rel_path)
    with pytest.raises(PermissionError):
        engine.vault.path("../../etc/passwd")


def test_document_never_carries_the_party_name_on_disk(engine):
    from test_flow import MD, VALUES, prepare
    depot, _ = prepare(engine)
    from ce import lifecycle
    engine.advance(depot, lifecycle.REVIEW)
    engine.approve(depot)
    row = engine.export_document(depot, "acte")
    assert generated_name_is_opaque(row["rel_path"])
    real_name = engine.files.get(row["id"])["original_name"]
    assert "الاختبار" in real_name          # human name kept in the DB only


def test_csp_policy_is_restrictive():
    assert "script-src 'none'" in CSP_POLICY
    assert "frame-ancestors 'none'" in CSP_POLICY


def test_redaction_keeps_only_a_prefix():
    assert redact("1234567890").startswith("1234")
    assert "567890" not in redact("1234567890")


def test_repository_ignores_session_files():
    ignore = (pathlib.Path(__file__).resolve().parents[1] / ".gitignore").read_text()
    assert "lnauth" in ignore


def test_extractor_keeps_session_files_outside_the_repository():
    source = (pathlib.Path(__file__).resolve().parents[1]
              / "tools" / "extract_library.py").read_text()
    assert "/home/user/lnauth" not in source
    assert "CE_LNAUTH" in source
    assert "is_relative_to" in source          # refuses an in-repo path
