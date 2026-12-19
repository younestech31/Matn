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


@pytest.fixture()
def engine(tmp_path):
    eng = Engine(data_dir=tmp_path / "data", source_dir=ROOT / "assets" / "templates" / "source")
    eng.install_library()
    yield eng
    eng.close()


@pytest.fixture()
def demo(engine):
    """A fictional act ready to be drafted (never real names)."""
    depot_id = engine.seed_demo()
    acte = engine.index_acte(depot_id, act_date="2026-03-04", pages=7)
    return engine, depot_id, acte
