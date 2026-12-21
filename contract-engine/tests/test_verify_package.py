"""اختبارات هجومية لمستخرج الحزم: المسار المطلق و`..` ومحاولات الخروج.

كل اختبار هنا يفشل على النسخة السابقة من `installer/verify_package.py`، لأنها كانت
ترفض `..` فقط وتقبل `/etc/x` أو `C:\\x`، ثم تكتب خارج مجلد الاستخراج.
"""
from __future__ import annotations

import io
import os
import pathlib
import sys
import tarfile
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

import verify_package as vp  # noqa: E402


def _assert_executable(path: pathlib.Path, archive_mode: int) -> None:
    assert archive_mode & 0o111, f"{path} lacks executable mode in the archive"
    if os.name != "nt":
        assert path.stat().st_mode & 0o111


def _assert_mode_unchanged(path: pathlib.Path, before: int) -> None:
    assert path.stat().st_mode == before, f"permissions changed for {path}"


def _assert_windows_mode_repair_is_refused(report: dict) -> None:
    assert report["ok"] is False
    assert report["restored"] == []
    assert {item["reason"] for item in report["refused"]} == {
        "mode-repair-unsupported"}


HOSTILE = [
    "/tmp/ce-absolute-escape.txt",
    "../ce-traversal-escape.txt",
    "root/../../ce-deep-escape.txt",
    "C:/ce-drive-escape.txt",
    "..\\ce-backslash-escape.txt",
]


def _zip(path: pathlib.Path, names: list[str]) -> pathlib.Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name in names:
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o100644 << 16
            zf.writestr(info, b"payload")
    return path


def _tar_gz(path: pathlib.Path, names: list[str], symlink: bool = False) -> pathlib.Path:
    with tarfile.open(path, "w:gz") as tar:
        for name in names:
            payload = b"payload"
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(payload))
        if symlink:
            link = tarfile.TarInfo("root/etc-link")
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tar.addfile(link)
    return path


@pytest.mark.parametrize("hostile", HOSTILE)
def test_zip_hostile_path_is_refused_before_any_write(tmp_path, hostile):
    archive = _zip(tmp_path / "evil.zip", ["root/ok.txt", hostile])
    target = tmp_path / "out"
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, target)
    # لا يُكتب أي شيء — ولا حتى العنصر السليم الذي سبق العنصر الخبيث
    assert not target.exists() or not list(target.rglob("*"))


@pytest.mark.parametrize("hostile", HOSTILE)
def test_tar_hostile_path_is_refused_before_any_write(tmp_path, hostile):
    archive = _tar_gz(tmp_path / "evil.tar.gz", ["root/ok.txt", hostile])
    target = tmp_path / "out"
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, target)
    assert not target.exists() or not list(target.rglob("*"))


def test_nothing_is_written_outside_the_target_directory(tmp_path):
    marker = tmp_path / "ce-escape-marker.txt"
    archive = _zip(tmp_path / "evil.zip", [f"../{marker.name}", "/tmp/ce-absolute.txt"])
    target = tmp_path / "deep" / "out"
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, target)
    assert not marker.exists(), "كُتب ملف خارج مجلد الاستخراج"
    assert not pathlib.Path("/tmp/ce-absolute.txt").exists()


def test_tar_symlink_member_is_refused(tmp_path):
    archive = _tar_gz(tmp_path / "link.tar.gz", ["root/ok.txt"], symlink=True)
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_cli_refuses_and_reports_the_reason(tmp_path):
    archive = _zip(tmp_path / "evil.zip", ["/etc/ce-evil.txt"])
    with pytest.raises(SystemExit) as excinfo:
        vp.main([str(archive), "--extract", str(tmp_path / "out")])
    assert "absolute" in str(excinfo.value)
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").rglob("*"))


def test_inspect_flags_hostile_archives(tmp_path):
    archive = _zip(tmp_path / "evil.zip", ["root/ok.txt", "/etc/passwd"])
    report = vp.inspect(archive)
    assert report["ok"] is False
    assert any(item["reason"] == "absolute" for item in report["unsafe_entries"])


def test_honest_archive_still_extracts_with_modes(tmp_path):
    archive = tmp_path / "good.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for name, mode in (("root/run.sh", 0o755), ("root/readme.txt", 0o644)):
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            zf.writestr(info, b"payload")
    report = vp.extract(archive, tmp_path / "out")
    assert report["files"] == 2
    with zipfile.ZipFile(archive) as zf:
        run_mode = zf.getinfo("root/run.sh").external_attr >> 16
    _assert_executable(tmp_path / "out" / "root" / "run.sh", run_mode)
    assert (tmp_path / "out" / "root" / "readme.txt").read_bytes() == b"payload"


def test_repair_is_idempotent_and_does_not_fail_on_correct_modes(tmp_path):
    root = tmp_path / "pkg"
    for rel in vp.ENTRY_POINTS:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
    first = vp.repair(root)
    if not hasattr(os, "fchmod"):
        _assert_windows_mode_repair_is_refused(first)
        assert {item["path"] for item in first["refused"]} == set(vp.ENTRY_POINTS)
        return
    assert first["ok"] is True, "الإصلاح كان يعتبر الملفات الصحيحة فشلًا"
    assert first["restored"] == []
    assert set(first["already_ok"]) == set(vp.ENTRY_POINTS)

    (root / "tools" / "run_tests.py").chmod(0o644)
    second = vp.repair(root)
    assert second["ok"] is True
    assert second["restored"] == ["tools/run_tests.py"]
    assert (root / "tools" / "run_tests.py").stat().st_mode & 0o111


def test_repair_reports_missing_entry_points(tmp_path):
    report = vp.repair(tmp_path / "empty")
    assert report["ok"] is False
    assert report["missing"], "نقطة دخول غائبة يجب أن تُعلن"


def test_entry_points_include_the_suite_runner():
    assert "tools/run_tests.py" in vp.ENTRY_POINTS


# --------------------------------------------------------------------------- #
# الجولة السادسة: inspect() يجب أن يطابق extract()، وrepair() لا يتبع الروابط
# --------------------------------------------------------------------------- #
def _good_tar_with_symlink(path: pathlib.Path) -> pathlib.Path:
    """أرشيف يبدو سليمًا (نقاط الدخول التسع) لكن فيه رابط رمزي إلى /etc/passwd."""
    with tarfile.open(path, "w:gz") as tar:
        for rel in vp.ENTRY_POINTS:
            payload = b"#!/bin/sh\n"
            info = tarfile.TarInfo(rel)
            info.size = len(payload)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(payload))
        link = tarfile.TarInfo("root/link")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tar.addfile(link)
    return path


def test_inspect_rejects_tar_symlink_like_extract(tmp_path):
    archive = _good_tar_with_symlink(tmp_path / "pkg.tar.gz")
    report = vp.inspect(archive)
    assert report["ok"] is False, "inspect() وافق على أرشيف يرفضه extract()"
    assert any(item["reason"] == "not-a-regular-file"
               for item in report["unsafe_entries"]), report["unsafe_entries"]
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_inspect_rejects_normalised_duplicates_like_extract(tmp_path):
    archive = _zip(tmp_path / "dup.zip", ["root/a.txt", "root/./a.txt"])
    report = vp.inspect(archive)
    assert report["ok"] is False, "inspect() لم يكتشف تكرارًا بعد التطبيع"
    assert any(item["reason"] == "duplicate-entry" for item in report["unsafe_entries"])
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_inspect_and_extract_agree_on_a_clean_archive(tmp_path):
    archive = tmp_path / "clean.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
    report = vp.inspect(archive)
    assert report["ok"] is True, report
    assert vp.extract(archive, tmp_path / "out")["files"] == len(vp.ENTRY_POINTS)


def test_repair_does_not_follow_symlink_or_touch_outside_file(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("لا تلمسني")
    outside.chmod(0o644)
    outside_mode = outside.stat().st_mode
    root = tmp_path / "pkg"
    for rel in vp.ENTRY_POINTS:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
    target = root / "apps" / "desktop" / "web_main.py"
    target.unlink()
    target.symlink_to(outside)

    report = vp.repair(root)
    assert report["ok"] is False, "الإصلاح ادّعى النجاح على رابط رمزي"
    refused_paths = {item["path"] for item in report["refused"]}
    assert "apps/desktop/web_main.py" in refused_paths
    if os.name != "nt":
        assert refused_paths == {"apps/desktop/web_main.py"}
    _assert_mode_unchanged(outside, outside_mode)
    assert target.is_symlink(), "استُبدل الرابط الرمزي"


def test_repair_refuses_symlinked_parent_directory(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    victim = elsewhere / "web_main.py"
    victim.write_text("#!/bin/sh\n")
    victim.chmod(0o644)
    victim_mode = victim.stat().st_mode
    root = tmp_path / "pkg"
    (root / "apps").mkdir(parents=True)
    (root / "apps" / "desktop").symlink_to(elsewhere, target_is_directory=True)

    report = vp.repair(root)
    assert report["ok"] is False
    assert any(item["reason"] == "symlink-parent" for item in report["refused"])
    _assert_mode_unchanged(victim, victim_mode)


def test_repair_refuses_symlinked_root(tmp_path):
    """جذر الحزمة نفسه رابط رمزي: كل «نقاط الدخول» في مكان آخر."""
    outside = tmp_path / "outside-pkg"
    modes_before = {}
    for rel in vp.ENTRY_POINTS:
        path = outside / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o644)
        modes_before[rel] = path.stat().st_mode
    root = tmp_path / "pkg"
    root.symlink_to(outside, target_is_directory=True)

    report = vp.repair(root)
    assert report["ok"] is False, "الإصلاح قبل جذرًا رمزيًا وادّعى النجاح"
    assert report["refused"] == [{"path": ".", "reason": "symlink-root"}]
    for rel in vp.ENTRY_POINTS:
        _assert_mode_unchanged(outside / rel, modes_before[rel])


def test_repair_reports_missing_root(tmp_path):
    report = vp.repair(tmp_path / "absent")
    assert report["ok"] is False
    assert report["missing"] == list(vp.ENTRY_POINTS)


def test_zip_symlink_entry_is_refused_by_inspect_and_extract(tmp_path):
    """عنصر ZIP مسجّل كرابط رمزي في external_attr يجب أن يُرفض."""
    archive = tmp_path / "sym.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
        link = zipfile.ZipInfo("root/link")
        link.external_attr = 0o120777 << 16          # S_IFLNK | 0777
        zf.writestr(link, b"/etc/passwd")
    report = vp.inspect(archive)
    assert report["ok"] is False
    assert any(item["reason"] == "not-a-regular-file" for item in report["unsafe_entries"])
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_zip_special_file_entry_is_refused(tmp_path):
    archive = tmp_path / "fifo.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        info = zipfile.ZipInfo("root/console")
        info.external_attr = 0o020644 << 16          # S_IFCHR
        zf.writestr(info, b"")
    assert vp.inspect(archive)["ok"] is False
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_zip_entry_without_type_bits_is_still_accepted(tmp_path):
    """كثير من أدوات ZIP لا تسجّل نوع العنصر (0) — تُقبل كملف عادي."""
    archive = tmp_path / "plain.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)
            info.external_attr = 0o755 << 16        # بلا بتّات نوع
            zf.writestr(info, b"#!/bin/sh\n")
    assert vp.inspect(archive)["ok"] is True
    assert vp.extract(archive, tmp_path / "out")["files"] == len(vp.ENTRY_POINTS)


def test_repair_refuses_symlinked_parent_directory_of_root(tmp_path):
    """`/x/alias/pkg`: alias رابط وpkg مجلد حقيقي — إعادة توجيه عبر الأب."""
    outside = tmp_path / "outside-root"
    modes_before = {}
    for rel in vp.ENTRY_POINTS:
        path = outside / "pkg" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o644)
        modes_before[rel] = path.stat().st_mode
    alias = tmp_path / "alias"
    alias.symlink_to(outside, target_is_directory=True)
    root = alias / "pkg"                                # مجلد حقيقي يصل إليه المسار عبر رابط أب
    assert not root.is_symlink() and root.is_dir()

    report = vp.repair(root)
    assert report["ok"] is False, "الإصلاح اتبع إعادة توجيه عبر مجلد أب"
    assert report["refused"] and report["refused"][0]["reason"].startswith("symlink-ancestor")
    for rel in vp.ENTRY_POINTS:
        target = outside / "pkg" / rel
        _assert_mode_unchanged(target, modes_before[rel])


def test_repair_can_opt_in_to_symlinked_ancestors(tmp_path, monkeypatch):
    """الاستثناء المعلن: أنظمة مجلدها المؤقت رابط (macOS) تفتحه صراحةً."""
    real = tmp_path / "real-pkg"
    for rel in vp.ENTRY_POINTS:
        path = real / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o644)
    alias = tmp_path / "alias-parent"
    alias.symlink_to(tmp_path, target_is_directory=True)     # الأب رابط، والمجلد حقيقي
    root = alias / "real-pkg"

    assert vp.repair(root)["ok"] is False
    monkeypatch.setenv("CE_ALLOW_SYMLINKED_ANCESTORS", "1")
    report = vp.repair(root)
    if not hasattr(os, "fchmod"):
        _assert_windows_mode_repair_is_refused(report)
        assert {item["path"] for item in report["refused"]} == set(vp.ENTRY_POINTS)
        return
    assert report["ok"] is True and len(report["restored"]) == len(vp.ENTRY_POINTS)


def test_zip_symlink_with_trailing_slash_is_reported(tmp_path):
    """عنصر مسجّل كرابط واسمه ينتهي بـ`/` كان يُعدّ مجلدًا ويُتجاهل."""
    archive = tmp_path / "symdir.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
        link = zipfile.ZipInfo("root/link/")
        link.external_attr = 0o120777 << 16
        zf.writestr(link, b"")
    report = vp.inspect(archive)
    assert report["ok"] is False, "عنصر رابط باسم ينتهي بـ/ مرّ بلا تصنيف"
    assert any(item["reason"] == "not-a-regular-file" for item in report["unsafe_entries"])
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_zip_real_directory_entries_are_skipped_silently(tmp_path):
    archive = tmp_path / "dirs.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
        zf.writestr(zipfile.ZipInfo("root/"), b"")              # نوع 0 + اسم بـ/
        directory = zipfile.ZipInfo("root/sub/")
        directory.external_attr = (0o40755 << 16) | 0x10        # مجلد معلن
        zf.writestr(directory, b"")
        info = zipfile.ZipInfo("root/sub/cli.py")
        info.external_attr = 0o100755 << 16
        zf.writestr(info, b"#!/bin/sh\n")
    report = vp.inspect(archive)
    assert report["ok"] is True and report["unsafe_entries"] == []
    assert vp.extract(archive, tmp_path / "out")["files"] == len(vp.ENTRY_POINTS) + 1


# --------------------------------------------------------------------------- #
# الجولة التاسعة: تقرير الفحص يجب أن يكون مشتقًا من خطة الاستخراج نفسها
# --------------------------------------------------------------------------- #
def _zip_with_dir_typed_entrypoints(path: pathlib.Path) -> pathlib.Path:
    """نقاط الدخول التسع مسجّلة كمجلدات Unix (S_IFDIR) بلا شرطة في الاسم."""
    with zipfile.ZipFile(path, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)              # بلا "/" في النهاية
            info.external_attr = (0o040755 << 16) | 0x10
            zf.writestr(info, b"")
    return path


def test_entry_points_recorded_as_directories_are_not_accepted(tmp_path):
    archive = _zip_with_dir_typed_entrypoints(tmp_path / "dirs-as-files.zip")
    report = vp.inspect(archive)
    assert report["ok"] is False, "قُبل أرشيف لا يُستخرج منه أي ملف"
    assert report["files"] == 0, report
    assert set(report["missing_entry_points"]) == set(vp.ENTRY_POINTS)
    assert vp.extract(archive, tmp_path / "out")["files"] == 0


def test_clean_zip_with_real_dirs_is_accepted_and_fully_extracted(tmp_path):
    archive = tmp_path / "clean.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for name in ("root/", "root/tools/"):
            zf.writestr(zipfile.ZipInfo(name), b"")
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(f"root/{rel}")
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
        plain = zipfile.ZipInfo("root/tools/notes.txt")
        plain.external_attr = 0o100644 << 16
        zf.writestr(plain, b"notes")

    report = vp.inspect(archive)
    assert report["ok"] is True, report
    assert report["files"] == len(vp.ENTRY_POINTS) + 1
    result = vp.extract(archive, tmp_path / "out")
    assert result["files"] == report["files"], "عدد المستخرج لا يطابق ما أعلنه التقرير"
    for rel in vp.ENTRY_POINTS:
        extracted = tmp_path / "out" / "root" / rel
        assert extracted.is_file() and not extracted.is_symlink()
        _assert_executable(extracted, int(report["entry_points"][rel], 8))


@pytest.mark.parametrize("builder", ["zip", "tar"])
def test_every_archive_with_ok_true_really_contains_the_entry_points(tmp_path, builder):
    """الخاصية المطلوبة: `ok == true` ⇒ نقاط الدخول موجودة فعلًا بعد الاستخراج."""
    archive = tmp_path / f"pkg.{builder if builder == 'zip' else 'tar.gz'}"
    if builder == "zip":
        with zipfile.ZipFile(archive, "w") as zf:
            for rel in vp.ENTRY_POINTS:
                info = zipfile.ZipInfo(f"contract-engine/{rel}")
                info.external_attr = 0o100755 << 16
                zf.writestr(info, b"#!/bin/sh\n")
    else:
        with tarfile.open(archive, "w:gz") as tar:
            for rel in vp.ENTRY_POINTS:
                payload = b"#!/bin/sh\n"
                info = tarfile.TarInfo(f"contract-engine/{rel}")
                info.size = len(payload)
                info.mode = 0o755
                tar.addfile(info, io.BytesIO(payload))

    report = vp.inspect(archive)
    assert report["ok"] is True, report
    target = tmp_path / "out"
    vp.extract(archive, target)
    for rel in vp.ENTRY_POINTS:
        path = target / "contract-engine" / rel
        assert path.is_file(), f"{rel} غير موجود بعد استخراج أرشيف أعلن الفحص صحته"
        _assert_executable(path, int(report["entry_points"][rel], 8))


# --------------------------------------------------------------------------- #
# الجولة العاشرة: الروابط الصلبة، وأسماء المجلدات غير الآمنة
# --------------------------------------------------------------------------- #
def test_repair_refuses_hardlink_and_leaves_outside_file_untouched(tmp_path):
    """رابط صلب إلى ملف خارجي: `chmod` هنا يغيّر inode مشتركًا خارج الحزمة."""
    outside = tmp_path / "outside.txt"
    outside.write_text("بيانات خارجية")
    outside.chmod(0o600)
    outside_mode = outside.stat().st_mode
    root = tmp_path / "pkg"
    for rel in vp.ENTRY_POINTS:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
    target = root / "apps" / "desktop" / "web_main.py"
    target.unlink()
    os.link(outside, target)

    report = vp.repair(root)
    assert report["ok"] is False, "الإصلاح قبل رابطًا صلبًا وادّعى النجاح"
    assert {"path": "apps/desktop/web_main.py", "reason": "hardlink"} in report["refused"]
    _assert_mode_unchanged(outside, outside_mode)
    assert outside.stat().st_nlink == 2
    # بقية نقاط الدخول السليمة لا تتأثر بالرفض
    if hasattr(os, "fchmod"):
        assert len(report["already_ok"]) == len(vp.ENTRY_POINTS) - 1
    else:
        assert {item["path"] for item in report["refused"]} == set(vp.ENTRY_POINTS)


def test_repair_still_fixes_a_regular_independent_file(tmp_path):
    root = tmp_path / "pkg"
    for rel in vp.ENTRY_POINTS:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o644)
    report = vp.repair(root)
    if not hasattr(os, "fchmod"):
        _assert_windows_mode_repair_is_refused(report)
        assert {item["path"] for item in report["refused"]} == set(vp.ENTRY_POINTS)
        return
    assert report["ok"] is True and len(report["restored"]) == len(vp.ENTRY_POINTS)
    for rel in vp.ENTRY_POINTS:
        assert (root / rel).stat().st_mode & 0o111


@pytest.mark.parametrize("hostile_dir", ["../outside-dir/", "/abs-dir/", "root/../../x/"])
def test_unsafe_directory_entry_name_is_reported(tmp_path, hostile_dir):
    archive = tmp_path / "direnv.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(rel)
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
        dirent = zipfile.ZipInfo(hostile_dir)
        dirent.external_attr = (0o40755 << 16) | 0x10
        zf.writestr(dirent, b"")
    report = vp.inspect(archive)
    assert report["ok"] is False, f"مجلد باسم {hostile_dir!r} مرّ بتقرير نظيف"
    assert report["unsafe_entries"], report
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")
    assert not (tmp_path / "outside-dir").exists()


def test_unsafe_directory_name_in_tar_is_reported(tmp_path):
    archive = tmp_path / "direnv.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for rel in vp.ENTRY_POINTS:
            payload = b"#!/bin/sh\n"
            info = tarfile.TarInfo(rel)
            info.size = len(payload)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(payload))
        bad = tarfile.TarInfo("../outside-dir")
        bad.type = tarfile.DIRTYPE
        bad.mode = 0o755
        tar.addfile(bad)
    report = vp.inspect(archive)
    assert report["ok"] is False
    assert any(item["reason"] == "traversal" for item in report["unsafe_entries"])
    with pytest.raises(vp.UnsafeArchive):
        vp.extract(archive, tmp_path / "out")


def test_legitimate_nested_directory_names_still_pass(tmp_path):
    archive = tmp_path / "nested.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(zipfile.ZipInfo("contract-engine/assets/templates/"), b"")
        for rel in vp.ENTRY_POINTS:
            info = zipfile.ZipInfo(f"contract-engine/{rel}")
            info.external_attr = 0o100755 << 16
            zf.writestr(info, b"#!/bin/sh\n")
    report = vp.inspect(archive)
    assert report["ok"] is True and report["unsafe_entries"] == []
    assert report["files"] == len(vp.ENTRY_POINTS)
