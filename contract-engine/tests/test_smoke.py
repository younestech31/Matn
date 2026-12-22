"""المسار الأساسي: تثبيت المكتبة الرسمية ثم دورة العقد حتى الفهرسة."""


def test_library_install_parity(engine):
    p = engine.parity()
    assert p["official_files"] == 17
    assert p["installed"] == 17
    assert p["observed_rows"] == 26
    assert p["no_file_in_reference"] == 8
    assert p["broken_path"] == ["reference"]
    assert p["all_identical"] is True, "المثبَّت يجب أن يطابق القوالب الرسمية بايتًا ببايت"


def test_demo_flow_until_index(engine):
    depot = engine.seed_demo()
    assert engine.depot(depot)["state"] == "DEPOSIT"
    engine.start_draft(depot, markdown="# حضر\nحضر السيد [الطرف الأول].\n")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار")
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    assert engine.depot(depot)["is_approved"] == 1
    acte = engine.index_acte(depot, act_date="2026-03-04", pages=7)
    assert acte["repertoire"]
    assert engine.depot(depot)["state"] == "INDEXED"
    assert engine.depot(depot)["is_indexed"] == 1
