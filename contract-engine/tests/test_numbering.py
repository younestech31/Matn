"""Numbering engine (REQ-NUM-01)."""
import pytest

from ce import numbering


def test_patterns_and_padding():
    n = numbering.Numbering(pattern="{num}/{letters}/{year}", pad=4,
                            letters_ar="ج م ص", letters_fr="J M S")
    assert n.format(764, 2026) == "0764/ج م ص/2026"
    assert n.format(764, 2026, french=True) == "0764/J M S/2026"


@pytest.mark.parametrize("pattern", list(numbering.PATTERNS.values()))
def test_all_documented_patterns_are_valid(pattern):
    numbering.Numbering(pattern=pattern).validate()


def test_bis_suffix_only_touches_the_number():
    n = numbering.Numbering(pattern="{num}/{year}")
    assert n.format(764, 2026, bis=1) == "764 مكرر/2026"


def test_unknown_placeholder_rejected():
    with pytest.raises(numbering.NumberingError):
        numbering.Numbering(pattern="{num}/{month}").validate()


def test_duplicate_prevention_and_bis_assignment():
    taken = {(2026, 10, 0)}
    exists = lambda y, n, b: (y, n, b) in taken
    n = numbering.Numbering()
    with pytest.raises(numbering.NumberingError):
        numbering.assign(exists, 2026, n, requested=10)
    n2 = numbering.Numbering(allow_duplicate=True)
    assert numbering.assign(exists, 2026, n2, requested=10) == (10, 1)
    assert numbering.assign(exists, 2026, n) == (1, 0)


def test_next_free_number():
    used = {1, 2, 3}
    assert numbering.next_number(lambda n: n in used) == 4
