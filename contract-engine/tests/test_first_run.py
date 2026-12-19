"""التشغيل الأول: المكتب يعرّف نفسه قبل أن يُنتج وثيقة.

العطل قبل: تثبيت جديد بلا بيانات عرض يُنتج وثائق بترويسة فارغة، ولا شيء يمنع
الموظّف من المضي. الهوية الآن تُدقَّق وتُدقَّق في السجل، والفحص الصحي يقولها.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

from ce.service import Engine, EngineError
from ce.service import IDENTITY_LABELS, IDENTITY_REQUIRED

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fresh(tmp_path) -> Engine:
    engine = Engine(data_dir=tmp_path / "data", source_dir=ROOT / "assets" / "templates" / "source")
    engine.install_library()
    return engine


def test_a_fresh_install_has_no_identity(tmp_path):
    engine = fresh(tmp_path)
    status = engine.identity_status()
    assert status["complete"] is False
    assert len(status["missing"]) == len(IDENTITY_REQUIRED)
    assert all(label.strip() for label in status["missing"])


def test_saving_the_identity_completes_it_and_is_audited(tmp_path):
    engine = fresh(tmp_path)
    status = engine.save_office_identity({
        "name_ar": "مكتب التوثيق — وهران", "name_fr": "Etude Oran",
        "addr_ar": "5 شارع المقاومة، وهران", "addr_fr": "5 rue de la Resistance",
        "wilaya": "وهران", "baladia": "وهران",
        "tasjil_office": "المحافظة العقارية — وهران",
        "tel": "041 00 00 00", "fax": "", "mail": "etude@example.dz"})
    assert status["complete"] is True
    assert status["missing"] == []
    assert engine.office.get_office()["name_ar"] == "مكتب التوثيق — وهران"
    actions = [e["action"] for e in engine.audit_entries(40)]
    assert "office.identity_saved" in actions
    assert engine.verify_audit()[0] is True


def test_the_identity_cannot_be_saved_without_a_name(tmp_path):
    engine = fresh(tmp_path)
    with pytest.raises(EngineError) as excinfo:
        engine.save_office_identity({"name_ar": "  ", "addr_ar": "عنوان", "wilaya": "وهران"})
    assert IDENTITY_LABELS["name_ar"] in str(excinfo.value)


def test_every_required_field_is_named_in_the_refusal(tmp_path):
    engine = fresh(tmp_path)
    with pytest.raises(EngineError) as excinfo:
        engine.save_office_identity({"name_ar": "مكتب"})
    message = str(excinfo.value)
    assert IDENTITY_LABELS["addr_ar"] in message
    assert IDENTITY_LABELS["wilaya"] in message


def test_a_bad_email_address_is_refused(tmp_path):
    engine = fresh(tmp_path)
    with pytest.raises(EngineError) as excinfo:
        engine.save_office_identity({"name_ar": "مكتب", "addr_ar": "عنوان",
                                     "wilaya": "وهران", "mail": "etude.example.dz"})
    assert "البريد" in str(excinfo.value)


def test_a_phone_number_with_letters_is_refused(tmp_path):
    engine = fresh(tmp_path)
    with pytest.raises(EngineError) as excinfo:
        engine.save_office_identity({"name_ar": "مكتب", "addr_ar": "عنوان",
                                     "wilaya": "وهران", "tel": "041-ABC"})
    assert "الهاتف" in str(excinfo.value)


def test_a_partial_save_is_refused_and_changes_nothing(tmp_path):
    """لا هوية نصف محفوظة: الرفض يترك المكتب على حاله، والرسالة تسمّي الناقص."""
    engine = fresh(tmp_path)
    with pytest.raises(EngineError):
        engine.save_office_identity({"name_ar": "مكتب جديد", "addr_ar": "عنوان"})
    status = engine.identity_status()
    assert status["complete"] is False
    assert status["name_ar"] == ""
    assert status["missing"] == [IDENTITY_LABELS["name_ar"],
                                 IDENTITY_LABELS["addr_ar"],
                                 IDENTITY_LABELS["wilaya"]]
    assert [e["action"] for e in engine.audit_entries(20)].count(
        "office.identity_saved") == 0


def test_the_health_check_names_a_missing_identity(tmp_path):
    engine = fresh(tmp_path)
    report = engine.health_check(allow_unencrypted=True)
    identity = [c for c in report["checks"] if c["name"] == "identity"][0]
    assert identity["status"] == "error"
    assert "هوية" in identity["detail"] or "اسم المكتب" in identity["detail"]
    engine.save_office_identity({"name_ar": "مكتب", "addr_ar": "عنوان", "wilaya": "وهران"})
    report = engine.health_check(allow_unencrypted=True)
    identity = [c for c in report["checks"] if c["name"] == "identity"][0]
    assert identity["status"] == "ok"


# --------------------------------------------------------------------------- #
# متى يُعرض المعالج؟ منطق بلا واجهة، فيعمل في البيئتين
# --------------------------------------------------------------------------- #
def test_the_wizard_is_offered_only_on_an_unidentified_install(tmp_path):
    sys.path.insert(0, str(ROOT / "apps" / "desktop"))
    import startup

    engine = fresh(tmp_path)
    assert startup.should_offer_wizard(engine) is True
    engine.save_office_identity({"name_ar": "مكتب", "addr_ar": "عنوان", "wilaya": "وهران"})
    assert startup.should_offer_wizard(engine) is False


def test_the_wizard_can_be_skipped_by_environment(tmp_path):
    sys.path.insert(0, str(ROOT / "apps" / "desktop"))
    import startup

    engine = fresh(tmp_path)
    assert startup.should_offer_wizard(engine, {"CE_SKIP_WIZARD": "1"}) is False
    assert startup.should_offer_wizard(engine, {}) is True
