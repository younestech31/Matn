import os
import pathlib
import sys

# دورات KDF منخفضة في الاختبارات فقط (سرعة). الافتراضي الإنتاجي 600,000،
# ويتحقق منه test_production_kdf_default_is_strong_and_stored_value_wins.
os.environ.setdefault("CE_KDF_ITERATIONS", "1200")
# تاريخ ثابت لسياق المستندات: «golden» لا يجوز أن يتغيّر عند منتصف الليل
os.environ.setdefault("CE_TODAY", "2026-03-04")

import pytest  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))

from ce.service import Engine  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_working_root(tmp_path, monkeypatch):
    # Working copies default to ~/Documents/Matn/نسخ العمل — shared mutable
    # state across tests. Isolate per test so orphan-file protection (which
    # is correct product behavior) does not trip on other tests' files.
    monkeypatch.setenv("MATN_WORKING_DIR", str(tmp_path / "working-copies"))


@pytest.fixture()
def engine(tmp_path):
    eng = Engine(data_dir=tmp_path / "data")
    eng.install_library()
    yield eng
    eng.close()


@pytest.fixture()
def demo(engine):
    """A fictional depot ready to be drafted before approval and indexing (never real names)."""
    depot_id = engine.seed_demo()
    engine.set_signing_dates(depot_id, [{"signed_at": "2026-03-04", "is_designated": True}])
    return engine, depot_id, None
