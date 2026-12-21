"""الإقلاع على قاعدة مشفّرة: المحاولات الفاشلة تُسجَّل، والأتمتة لا تُعلَّق.

ثلاثة أعطاب تشغيلية:

1. محاولة فتح فاشلة عند الإقلاع **لا تُسجَّل** في التدقيق: من جرّب عشر عبارات
   على جهاز المكتب لم يترك أثرًا.
2. `--screenshot`/أي تشغيل آلي على قاعدة مشفّرة كان يتوقّف على حوار لا يجيبه
   أحد: لا مسار لعبارة المرور من البيئة.
3. لا قفل تلقائي عند الترك: الجهاز يبقى مفتوحًا بعد أن ينسحب الموظّف.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

from ce.service import Engine, EngineError

PASS = "عبارة-إقلاع-قوية-123"


def _office(tmp_path) -> Engine:
    engine = Engine(data_dir=tmp_path / "data")
    engine.seed_demo_office()
    engine.setup_encryption(PASS)
    return engine


# --------------------------------------------------------------------------- #
# 1) تدقيق المحاولات الفاشلة
# --------------------------------------------------------------------------- #
def test_a_wrong_passphrase_is_audited_as_a_failed_attempt(tmp_path):
    engine = _office(tmp_path)
    engine.lock_encryption()
    with pytest.raises(Exception):
        engine.unlock_encryption("عبارة-خاطئة-000")
    entries = [e for e in engine.audit_entries(20) if e["action"] == "crypto.unlock_failed"]
    assert entries, "المحاولة الفاشلة لم تُسجَّل"
    assert "عبارة-خاطئة-000" not in entries[0]["detail"], "لا تُكتب العبارة في السجل"


def test_successful_unlock_is_still_audited_separately(tmp_path):
    engine = _office(tmp_path)
    engine.lock_encryption()
    engine.unlock_encryption(PASS)
    actions = {e["action"] for e in engine.audit_entries(20)}
    assert "crypto.unlock" in actions
    assert "crypto.unlock_failed" not in actions
    assert engine.verify_audit()[0] is True


def test_failed_attempts_do_not_break_the_audit_chain(tmp_path):
    engine = _office(tmp_path)
    engine.lock_encryption()
    for attempt in range(3):
        with pytest.raises(Exception):
            engine.unlock_encryption(f"خاطئة-{attempt}")
    engine.unlock_encryption(PASS)
    assert engine.verify_audit()[0] is True


# --------------------------------------------------------------------------- #
# 2) الإقلاع: بيئة ثم حوار، والأتمتة لا تُعلَّق
# --------------------------------------------------------------------------- #
@pytest.fixture()
def ui():
    """منطق الإقلاع وحده — بلا PySide6، فيعمل في بيئتكما."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "apps" / "desktop"))
    import startup
    yield startup


def test_launch_uses_the_passphrase_from_the_environment(tmp_path, ui):
    engine = _office(tmp_path)
    engine.lock_encryption()
    asked = []
    ok = ui.unlock_at_launch(engine, environ={"CE_PASSPHRASE": PASS},
                             prompt=lambda: asked.append(1) or "")
    assert ok is True
    assert asked == [], "وجود العبارة في البيئة يمنع الحوار"


def test_launch_falls_back_to_the_prompt_when_the_environment_is_empty(tmp_path, ui):
    engine = _office(tmp_path)
    engine.lock_encryption()
    ok = ui.unlock_at_launch(engine, environ={}, prompt=lambda: PASS)
    assert ok is True
    assert engine.locked is False


def test_launch_gives_up_when_the_prompt_is_cancelled(tmp_path, ui):
    engine = _office(tmp_path)
    engine.lock_encryption()
    ok = ui.unlock_at_launch(engine, environ={}, prompt=lambda: None)
    assert ok is False
    assert engine.locked is True


def test_launch_reports_a_bad_environment_passphrase_without_hanging(tmp_path, ui):
    engine = _office(tmp_path)
    engine.lock_encryption()
    attempts = []
    ok = ui.unlock_at_launch(engine, environ={"CE_PASSPHRASE": "غلط-غلط"},
                             prompt=lambda: attempts.append(1) or None)
    assert ok is False
    assert engine.locked is True
    assert attempts == [], "العبارة الخاطئة من البيئة لا تفتح حوارًا صامتًا"
    assert [e for e in engine.audit_entries(20) if e["action"] == "crypto.unlock_failed"]


def test_launch_does_nothing_when_the_vault_is_not_locked(tmp_path, ui):
    engine = Engine(data_dir=tmp_path / "data")          # بلا تشفير
    assert ui.unlock_at_launch(engine, environ={}, prompt=lambda: "") is True
    assert engine.locked is False


# --------------------------------------------------------------------------- #
# 3) القفل التلقائي عند الترك
# --------------------------------------------------------------------------- #
def test_idle_lock_is_off_by_default(tmp_path, ui):
    assert ui.idle_should_lock(last_activity=None, now=10_000.0, minutes=0) is False


def test_idle_lock_triggers_after_the_configured_minutes(tmp_path, ui):
    assert ui.idle_should_lock(last_activity=1_000.0, now=1_000.0 + 61 * 5, minutes=5) is True
    assert ui.idle_should_lock(last_activity=1_000.0, now=1_000.0 + 30, minutes=5) is False


def test_idle_lock_can_be_read_from_the_office_settings(tmp_path, ui):
    engine = _office(tmp_path)
    assert engine.idle_lock_minutes() == 15, "الافتراضي: 15 دقيقة لحماية الجلسة عند الترك"
    engine.set_idle_lock_minutes(0)
    assert engine.idle_lock_minutes() == 0
    engine.set_idle_lock_minutes(20)
    assert engine.idle_lock_minutes() == 20
    with pytest.raises(EngineError):
        engine.set_idle_lock_minutes(10_000)
