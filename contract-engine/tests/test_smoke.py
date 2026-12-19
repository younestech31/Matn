def test_library_install_parity(engine):
    p = engine.parity()
    assert p["extracted_files"] == 17
    assert p["installed"] == 17
    assert p["all_identical"] is True
    assert p["observed_rows"] == 26


def test_demo_flow_until_index(engine):
    depot = engine.seed_demo()
    assert engine.depot(depot)["state"] == "READY"
    acte = engine.index_acte(depot, act_date="2026-03-04", pages=7)
    assert acte["repertoire"]
    assert engine.depot(depot)["state"] == "INDEXED"
