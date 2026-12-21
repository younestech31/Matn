"""فحص البيئة وأداة البناء: إصدارات مثبتة، وبناء قابل لإعادة الإنتاج.

الجولة السادسة كشفت أن `check_env.py` كان يقبل أي إصدار ما دامت الحزمة موجودة,
وأن بناءين من الالتزام نفسه يخرجان ببصمتين مختلفتين. الاختبارات هنا تثبّت الشرطين.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "installer"))

import build_package as bp  # noqa: E402
import check_env  # noqa: E402


def test_requirements_file_pins_exact_versions():
    wanted = check_env.required_versions()
    assert wanted, "requirements-test.txt بلا سطور =="
    for name in ("pytest", "PySide6-Essentials", "cryptography"):
        assert name in wanted, f"{name} غير مثبّت بإصدار"
        assert wanted[name].count(".") >= 1


class _FakeMeta:
    """محاكاة `importlib.metadata` — الاختبار لا يقيس بيئة المضيف بل منطق الفحص."""

    def __init__(self, versions: dict[str, str]) -> None:
        self.versions = versions

    def version(self, name: str) -> str:
        try:
            return self.versions[name]
        except KeyError:
            raise check_env.PackageNotFoundError(name) from None


def _simulate(monkeypatch, versions: dict[str, str]) -> None:
    monkeypatch.setattr(check_env, "metadata", _FakeMeta(versions))


def test_env_probe_flags_version_mismatch(monkeypatch):
    _simulate(monkeypatch, {"pytest": "9.0.2", "PySide6-Essentials": "6.10.0",
                            "cryptography": "46.0.4"})
    report = check_env.probe({"pytest": "9.0.3", "PySide6-Essentials": "6.12.1",
                              "cryptography": "51.0.1"})
    assert report["ok"] is False
    assert {item["package"] for item in report["mismatched"]} == {
        "pytest", "PySide6-Essentials", "cryptography"}
    entry = next(i for i in report["mismatched"] if i["package"] == "pytest")
    assert entry["installed"] == "9.0.2" and entry["required"] == "9.0.3"


def test_env_probe_accepts_exact_versions(monkeypatch):
    _simulate(monkeypatch, {"pytest": "9.0.3", "PySide6-Essentials": "6.12.1",
                            "cryptography": "51.0.1"})
    report = check_env.probe({"pytest": "9.0.3", "PySide6-Essentials": "6.12.1",
                              "cryptography": "51.0.1"})
    assert report["ok"] is True, report


def test_env_probe_reports_missing_pyside_as_missing_not_mismatched(monkeypatch):
    """غياب PySide6-Essentials = `missing`، لا `mismatched` — ويتوقع الاختبار السلوك الفعلي."""
    _simulate(monkeypatch, {"pytest": "9.0.3", "cryptography": "51.0.1"})
    report = check_env.probe({"pytest": "9.0.3", "PySide6-Essentials": "6.12.1",
                              "cryptography": "51.0.1"})
    assert report["missing"] == ["PySide6-Essentials"]
    assert report["mismatched"] == []
    assert report["ok"] is False


def test_strict_fails_when_requirements_file_is_missing(tmp_path, capsys):
    code = check_env.main(["--strict", "--requirements", str(tmp_path / "nope.txt")])
    assert code == 1, "«لم أفحص شيئًا» لا يجوز أن يُعدّ بيئة مطابقة"
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert report["requirements_error"] == "missing-file"


def test_strict_fails_when_requirements_file_has_no_pins(tmp_path):
    empty = tmp_path / "requirements.txt"
    empty.write_text("# لا إصدارات هنا\n", encoding="utf-8")
    assert check_env.main(["--strict", "--requirements", str(empty)]) == 1
    report = check_env.probe(requirements_path=empty)
    assert report["requirements_error"] == "no-pins"
    assert report["ok"] is False


def test_repository_requirements_pass_strict_check(monkeypatch):
    """المتطلبات المثبتة في المستودع تُقبل عندما تكون الإصدارات مطابقة."""
    wanted = check_env.required_versions()
    assert wanted, "requirements-test.txt بلا سطور =="
    _simulate(monkeypatch, wanted)
    assert check_env.probe()["ok"] is True
    assert check_env.main(["--strict"]) == 0


def _stage(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "stage"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "cli.py").write_text("#!/bin/sh\n")
    (root / "tools" / "cli.py").chmod(0o755)
    (root / "README.md").write_text("مرحبا\n")
    return root


def test_tar_and_zip_builds_are_byte_identical_across_runs(tmp_path):
    stage = _stage(tmp_path)
    epoch = 1_700_000_000

    tar_a = tmp_path / "a.tar.gz"
    tar_b = tmp_path / "b.tar.gz"
    bp.make_tar_gz(stage, tar_a, epoch)
    bp.make_tar_gz(stage, tar_b, epoch)
    assert hashlib.sha256(tar_a.read_bytes()).hexdigest() == \
           hashlib.sha256(tar_b.read_bytes()).hexdigest(), "بناء TAR غير قابل لإعادة الإنتاج"

    zip_a = tmp_path / "a.zip"
    zip_b = tmp_path / "b.zip"
    bp.make_zip(stage, zip_a, epoch)
    bp.make_zip(stage, zip_b, epoch)
    assert hashlib.sha256(zip_a.read_bytes()).hexdigest() == \
           hashlib.sha256(zip_b.read_bytes()).hexdigest(), "بناء ZIP غير قابل لإعادة الإنتاج"


def test_builds_differ_when_epoch_differs(tmp_path):
    stage = _stage(tmp_path)
    first = tmp_path / "x.zip"
    second = tmp_path / "y.zip"
    # ZIP يخزّن الوقت بدقة ثانيتين (DOS time) — الفرق هنا يوم كامل
    bp.make_zip(stage, first, 1_700_000_000)
    bp.make_zip(stage, second, 1_700_086_400)
    assert first.read_bytes() != second.read_bytes()


def test_epoch_defaults_to_commit_time_not_wall_clock(monkeypatch):
    if not (ROOT / ".git").exists():
        pytest.skip("حزمة مستخرجة بلا Git: الطابع يُقرأ من البيان، والثبات مفحوص في المصدر")
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    first = bp.source_date_epoch()
    second = bp.source_date_epoch()
    assert first == second, "الطابع الزمني يتغير بين نداءين — البصمة لن تُعاد"
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1234567890")
    assert bp.source_date_epoch() == 1234567890


def test_manifest_has_no_wall_clock_field():
    source = (ROOT / "installer" / "build_package.py").read_text(encoding="utf-8")
    assert "created_at" not in source, "حقل زمني متغير يعيد كسر قابلية إعادة الإنتاج"
    assert "source_date_epoch" in source


def test_gzip_header_is_fixed_across_platforms():
    """ترويسة gzip لا تحمل توقيتًا حيًّا ولا بايت نظام تشغيل متغيرًا."""
    payload = b"hello world" * 100
    epoch = 1_700_000_000
    blob = bp.gzip_bytes(payload, epoch)
    assert blob[:3] == b"\x1f\x8b\x08"
    assert blob[3] == 0, "FLG يجب أن يكون 0 (بلا اسم ملف)"
    assert blob[4:8] == epoch.to_bytes(4, "little"), "mtime يجب أن يكون epoch"
    assert blob[8] == 0 and blob[9] == 0xFF, "XFL/OS مثبتان (لا os.name)"
    import gzip as gz
    assert gz.decompress(blob) == payload


def test_tar_gz_round_trips_with_modes(tmp_path):
    stage = _stage(tmp_path)
    archive = tmp_path / "pkg.tar.gz"
    # أنظمة ملفات Windows لا تخزّن بتّات تنفيذ Unix: نمرّر أوضاعًا صريحة
    # (كما تمرّرها الحزمة من فهرس Git) لاختبار حفظ الأوضاع فعليًا.
    modes = None
    if os.name == "nt":
        modes = {(stage / "tools" / "cli.py").resolve(): 0o755}
    bp.make_tar_gz(stage, archive, 1_700_000_000, modes)
    import tarfile

    with tarfile.open(archive) as tar:
        entry = tar.getmember("contract-engine/tools/cli.py")
        assert entry.mode & 0o111, "صلاحية التنفيذ لم تُحفظ"
        assert entry.mtime == 1_700_000_000
        assert entry.uid == entry.gid == 0 and entry.uname == ""
