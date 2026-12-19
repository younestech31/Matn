"""Authoring rules of the reference system (study §2.4)."""
from ce import authoring


MD = """# حضر
حضر السيد [البائع] و السيد [المشتري]، بموجب [نوع العقد].
# التصريح
يصرح الطرفان أن الثمن [الثمن] دج، وقد قبض [البائع] الثمن.
# إثباتا لما ذكر
"""


def test_clause_split_on_hash():
    doc = authoring.parse(MD)
    assert [c.title for c in doc.clauses] == ["حضر", "التصريح", "إثباتا لما ذكر"]


def test_repeated_variable_counts_once():
    doc = authoring.parse(MD)
    names = [v.name for v in doc.variables]
    assert names.count("البائع") == 1
    var = doc.variable_index["البائع"]
    assert var.occurrences == 2 and var.clauses == [0, 1]


def test_type_guessing_and_override():
    doc = authoring.parse(MD)
    assert doc.variable_index["الثمن"].vtype == "amount"
    assert doc.variable_index["البائع"].vtype == "person"


def test_preamble_and_closing_warnings():
    doc = authoring.parse("نص قبل البند\n# حضر\nحضر [س]\n")
    assert any(w.startswith("PREAMBLE_PRESENT") for w in doc.warnings)
    doc2 = authoring.parse(MD)
    assert any(w.startswith("CLOSING_PRESENT") for w in doc2.warnings)


def test_fill_once_semantics():
    md = "# أ\n[الاسم] ثم [الاسم]\n"
    out = authoring.to_clauses(md, {"الاسم": "أحمد"})
    assert out[0]["body"] == "أحمد ثم أحمد"


def test_unfilled_stays_visible_for_gate():
    md = "# أ\n[الاسم] و [آخر]\n"
    out = authoring.to_clauses(md, {"الاسم": "أحمد"})
    assert "[آخر]" in out[0]["body"]
    assert authoring.unresolved_in(out[0]["body"], {"الاسم": "أحمد"}) == ["آخر"]
