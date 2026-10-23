import re

import pytest
from ardp_governance import domain_scope
from ardp_governance.domain_scope import descendant_pattern


@pytest.mark.parametrize(
    ("root", "child", "other"),
    [
        ("IND-A", "IND-01110", "IND-05100"),
        ("IND-A", "IND-01", "IND-04"),
        ("IND-A", "IND-03", "IND-010000"),
        ("IND-C", "IND-34000", "IND-35000"),
        ("IND-U", "IND-99009", "IND-98100"),
        ("IND-01", "IND-01110", "IND-02000"),
        ("IND-011", "IND-0111", "IND-0121"),
        ("IND-0111", "IND-01110", "IND-011100"),
        ("TEC-1", "TEC-100410", "TEC-200410"),
        ("TEC-1", "TEC-1004", "TEC-10"),
        ("TEC-1004", "TEC-100410", "TEC-10041"),
        ("BFN-01", "BFN-010101", "BFN-020101"),
        ("BFN-01", "BFN-0101", "BFN-010"),
        ("BFN-0101", "BFN-010101", "BFN-010201"),
    ],
)
def test_descendants_respect_classification_boundaries(root, child, other):
    pattern = descendant_pattern(root)
    assert pattern is not None
    assert re.fullmatch(pattern, child)
    assert not re.fullmatch(pattern, other)


@pytest.mark.parametrize(
    "code", ["IND-01110", "TEC-100410", "BFN-010101", "COMMON", "IND-.*", "IND-A'", "IND-Z"]
)
def test_leaf_and_unknown_codes_do_not_expand(code):
    assert descendant_pattern(code) is None


@pytest.mark.parametrize(
    "code",
    ["", "IND", "IND-", "IND-1", "TEC-10", "TEC-100", "BFN-010", "IND-０１", "IND-01\n"],
)
def test_invalid_codes_do_not_expand(code):
    assert descendant_pattern(code) is None


def test_new_classification_only_requires_a_hierarchy_definition(monkeypatch):
    monkeypatch.setitem(
        domain_scope._HIERARCHIES,
        "CUSTOM",
        domain_scope._Hierarchy(levels=(2, 5, 7), root_ranges={"ROOT": (1, 2)}),
    )

    root_pattern = descendant_pattern("CUSTOM-ROOT")
    numeric_pattern = descendant_pattern("CUSTOM-01")
    assert root_pattern is not None
    assert numeric_pattern is not None
    for code in ("CUSTOM-01", "CUSTOM-02", "CUSTOM-01000", "CUSTOM-0200000"):
        assert re.fullmatch(root_pattern, code)
    for code in ("CUSTOM-01000", "CUSTOM-0100000"):
        assert re.fullmatch(numeric_pattern, code)
    for code in ("CUSTOM-00", "CUSTOM-03", "CUSTOM-010", "CUSTOM-010000"):
        assert not re.fullmatch(root_pattern, code)
        assert not re.fullmatch(numeric_pattern, code)
    assert not re.fullmatch(numeric_pattern, "CUSTOM-01")
    assert not re.fullmatch(numeric_pattern, "CUSTOM-02000")
    assert descendant_pattern("CUSTOM-0100000") is None


def test_registered_prefix_is_matched_literally(monkeypatch):
    monkeypatch.setitem(domain_scope._HIERARCHIES, "X.Y", domain_scope._Hierarchy(levels=(1, 2)))

    pattern = descendant_pattern("X.Y-1")
    assert pattern is not None
    assert re.fullmatch(pattern, "X.Y-12")
    assert not re.fullmatch(pattern, "XaY-12")
