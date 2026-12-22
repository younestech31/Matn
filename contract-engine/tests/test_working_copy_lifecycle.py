"""Tests for the redesigned local working copy lifecycle."""
from __future__ import annotations

import pathlib
from unittest import mock

import pytest

from ce import working_copies
from ce.db import sha256_hex
from ce.services.common import EngineError
from ce.services.draft_service import DraftServiceMixin


def test_atomic_write_and_sha256(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "working"
    rel = working_copies.build_rel_path(2026, 125, "acte")
    payload = b"PK\x03\x04dummy-docx-v1"
    res = working_copies.atomic_write(root, rel, payload)
    assert res.abs_path.is_file()
    assert res.abs_path.read_bytes() == payload
    assert res.sha256 == sha256_hex(payload)
    # No leftover temp files
    assert list(res.abs_path.parent.glob("*.tmp")) == []


def test_external_modification_blocks_silent_overwrite(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "working"
    rel = working_copies.build_rel_path(2026, 126, "acte")
    v1 = b"PK\x03\x04engine-v1"
    res = working_copies.atomic_write(root, rel, v1)
    # Simulate user editing the file in Microsoft Word outside Matn
    res.abs_path.write_bytes(b"PK\x03\x04user-word-edit")
    with pytest.raises(working_copies.WorkingCopyExternallyModifiedError):
        working_copies.atomic_write(
            root, rel, b"PK\x03\x04engine-v2", expected_existing_sha256=res.sha256
        )
    # User's external edit must be preserved intact
    assert res.abs_path.read_bytes() == b"PK\x03\x04user-word-edit"

    # Explicit backup_external=True saves a single backup and updates the file
    res2 = working_copies.atomic_write(
        root,
        rel,
        b"PK\x03\x04engine-v2",
        expected_existing_sha256=res.sha256,
        backup_external=True,
    )
    assert res2.backup_path
    first_backup = pathlib.Path(res2.backup_path)
    assert first_backup.read_bytes() == b"PK\x03\x04user-word-edit"
    assert res2.abs_path.read_bytes() == b"PK\x03\x04engine-v2"

    # A second accepted external edit must never overwrite the first backup,
    # even when both saves happen within the same timestamp second.
    res2.abs_path.write_bytes(b"PK\x03\x04user-word-edit-v2")
    res3 = working_copies.atomic_write(
        root,
        rel,
        b"PK\x03\x04engine-v3",
        expected_existing_sha256=res2.sha256,
        backup_external=True,
    )
    second_backup = pathlib.Path(res3.backup_path)
    assert second_backup != first_backup
    assert first_backup.read_bytes() == b"PK\x03\x04user-word-edit"
    assert second_backup.read_bytes() == b"PK\x03\x04user-word-edit-v2"
    assert res3.abs_path.read_bytes() == b"PK\x03\x04engine-v3"


def test_locked_file_preserves_existing_copy(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "working"
    rel = working_copies.build_rel_path(2026, 127, "acte")
    v1 = b"PK\x03\x04valid-copy"
    res = working_copies.atomic_write(root, rel, v1)
    with mock.patch("os.replace", side_effect=PermissionError("locked by Word")):
        with pytest.raises(working_copies.WorkingCopyLockedError):
            working_copies.atomic_write(
                root, rel, b"PK\x03\x04new-copy", expected_existing_sha256=res.sha256
            )
    assert res.abs_path.read_bytes() == v1
    assert list(res.abs_path.parent.glob("*.tmp")) == []


def test_path_traversal_and_symlink_escape_rejected(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "working"
    root.mkdir()
    outside = tmp_path / "outside.docx"
    outside.write_bytes(b"secret")
    with pytest.raises(working_copies.WorkingCopyPathError):
        working_copies.resolve_safe_path(root, "../outside.docx")
    with pytest.raises(working_copies.WorkingCopyPathError):
        working_copies.resolve_safe_path(root, "/etc/passwd")
    link = root / "escape.docx"
    link.symlink_to(outside)
    with pytest.raises(working_copies.WorkingCopyPathError):
        working_copies.resolve_safe_path(root, "escape.docx")

    class CleanupProbe(DraftServiceMixin):
        def inventory_legacy_working_files(self) -> dict:
            return {"duplicates": [], "reclaimable_bytes": 0, "cleanup_supported": False}

    with pytest.raises(EngineError, match="معطّل"):
        CleanupProbe().cleanup_legacy_working_files(dry_run=False, confirmed=True)


def test_orphan_file_without_record_is_never_silently_overwritten(tmp_path: pathlib.Path) -> None:
    """A file at the expected path with NO engine record must be preserved.

    Covers the review finding: expected_existing_sha256="" (no DB record)
    previously skipped the external-edit check entirely, so an orphan file
    could be replaced without any decision.
    """
    root = tmp_path / "working"
    rel = working_copies.build_rel_path(2026, 128, "acte")
    target = working_copies.resolve_safe_path(root, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    orphan_bytes = b"PK\x03\x04orphan-from-previous-install"
    target.write_bytes(orphan_bytes)

    with pytest.raises(working_copies.WorkingCopyOrphanedError) as excinfo:
        working_copies.atomic_write(root, rel, b"PK\x03\x04engine-new")
    assert excinfo.value.disk_sha256 == sha256_hex(orphan_bytes)
    assert excinfo.value.expected_sha256 == ""
    # Orphan file preserved byte-for-byte, and no backup was forced either.
    assert target.read_bytes() == orphan_bytes
    assert list(target.parent.glob("*نسخة_خارجية*")) == []

    # The explicit preservation decision keeps a durable backup, then writes.
    res = working_copies.atomic_write(
        root, rel, b"PK\x03\x04engine-new", backup_external=True
    )
    assert res.backup_path
    assert pathlib.Path(res.backup_path).read_bytes() == orphan_bytes
    assert target.read_bytes() == b"PK\x03\x04engine-new"


def test_engine_refuses_orphan_working_copy_then_preserves_it(tmp_path: pathlib.Path, demo) -> None:
    """End-to-end: orphan at the computed path blocks first generation."""
    engine, depot_id, _acte = demo
    engine.start_draft(depot_id, markdown="# بند\nالمبلغ [المبلغ].")
    engine.set_variable(depot_id, "المبلغ", "100")
    engine.settings.set("working_copy.root_dir", str(tmp_path / "wc-root"))
    root = engine.working_copy_root()
    rel = engine._working_copy_rel_path(engine.depot(depot_id), "acte")
    target = working_copies.resolve_safe_path(root, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"PK\x03\x04orphan-bytes")

    status = engine.working_copy_status(depot_id)
    assert status["status"] == "orphaned"
    assert status["orphaned"] is True
    assert status["exists_on_disk"] is True
    assert status["up_to_date"] is False

    with pytest.raises(EngineError, match="يتيم"):
        engine.download_working_copy(depot_id)
    assert target.read_bytes() == b"PK\x03\x04orphan-bytes"

    res = engine.download_working_copy(depot_id, backup_external=True)
    assert res["backup_path"]
    assert pathlib.Path(res["backup_path"]).read_bytes() == b"PK\x03\x04orphan-bytes"
    assert target.is_file() and target.read_bytes() != b"PK\x03\x04orphan-bytes"
    assert engine.working_copy_status(depot_id)["up_to_date"] is True
