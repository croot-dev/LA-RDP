"""도메인 API와 코드 계층을 검증한다."""

import hashlib
import re
from collections import Counter
from pathlib import Path
from unittest.mock import Mock

import pytest
from ardp_governance import repository
from ardp_governance.api.terms import get_service, router
from ardp_governance.domain_scope import build_hierarchy, parent_of
from ardp_governance.industry_parents import IND_DIVISION_PARENT
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_domain_list_exposes_parent():
    rows = [
        {"code": "IND-A", "name": "Industry", "description": "", "parent_cd": None},
        {"code": "CUSTOM-1", "name": "Custom", "description": "", "parent_cd": None},
        {"code": "LEGACY", "name": "Legacy", "description": "", "parent_cd": None},
        {
            "code": "IND-01",
            "name": "Child",
            "description": "",
            "parent_cd": "IND-A",
        },
    ]
    service = Mock()
    service.domains.return_value = rows
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: service

    with TestClient(app) as client:
        response = client.get("/domains")

    assert response.status_code == 200
    assert response.json() == rows


def test_domain_schema_exposes_reference_code_name_description_and_parent():
    app = FastAPI()
    app.include_router(router)
    schema = app.openapi()["components"]["schemas"]["DomainOut"]
    fields = {"code", "name", "description", "parent_cd"}
    assert set(schema["properties"]) == fields
    assert set(schema["required"]) == fields
    assert schema["properties"]["parent_cd"]["anyOf"] == [{"type": "string"}, {"type": "null"}]


def test_repository_computes_parents_before_filtering_disabled_codes():
    conn = Mock()
    conn.execute.return_value.fetchall.return_value = [
        {"code": code, "name": code, "description": "", "is_enabled": enabled}
        for code, enabled in [
            ("IND-A", True),
            ("IND-01", False),
            ("IND-011", True),
            ("CUSTOM-1", True),
            ("BFN-010101", True),
        ]
    ]
    rows = repository.domains(conn)
    assert {row["code"]: row["parent_cd"] for row in rows} == {
        "IND-A": None,
        "IND-011": "IND-01",
        "CUSTOM-1": None,
        "BFN-010101": None,
    }
    assert all(set(row) == {"code", "name", "description", "parent_cd"} for row in rows)


@pytest.mark.parametrize(
    ("code", "parent"),
    [
        ("IND-A", None),
        ("IND-01", "IND-A"),
        ("IND-05", "IND-B"),
        ("IND-99", "IND-U"),
        ("IND-011", "IND-01"),
        ("IND-0111", "IND-011"),
        ("IND-01110", "IND-0111"),
        ("TEC-1", None),
        ("TEC-1004", "TEC-1"),
        ("TEC-100410", "TEC-1004"),
        ("BFN-01", None),
        ("BFN-0101", "BFN-01"),
        ("BFN-010101", "BFN-0101"),
    ],
)
def test_parent_rules(code, parent):
    assert parent_of(code) == parent


@pytest.mark.parametrize(
    "code",
    [
        "",
        "COMMON",
        "CUSTOM-0101",
        "IND-04",
        "IND-arbitrary",
        "IND-1",
        "IND-011100",
        "IND-01x",
        "IND-０１",
        "IND-01\n",
        "IND-01-extra",
        "TEC-10",
        "TEC-100",
        "TEC-10041",
        "BFN-1",
        "BFN-010",
        "ind-01",
    ],
)
def test_unknown_and_malformed_codes_are_roots(code):
    assert parent_of(code) is None


def test_only_registered_direct_parents_are_linked():
    tree = build_hierarchy(["IND-01110", "IND-A", "IND-01", "IND-011", "CUSTOM-01"])
    assert tree.parents["IND-01110"] is None  # missing IND-0111; do not skip a level
    assert tree.subtree_codes("IND-A") == ["IND-01", "IND-011", "IND-A"]
    assert tree.subtree_codes("CUSTOM-01") == ["CUSTOM-01"]
    assert tree.subtree_codes("unknown") == ["unknown"]


def test_complete_classification_matches_original_parents():
    sql = (Path(__file__).resolve().parents[1] / "schema/010_domain_classification.sql").read_text(
        encoding="utf-8"
    )
    codes = re.findall(r"^    \(E'([^']+)',", sql, re.M)
    assert len(codes) == 3123
    assert len(IND_DIVISION_PARENT) == 77
    tree = build_hierarchy(codes)
    assert Counter(
        code.split("-")[0] for code, parent in tree.parents.items() if parent is None
    ) == {
        "IND": 21,
        "TEC": 8,
        "BFN": 24,
    }
    assert all(tree.parents[code] == parent_of(code) for code in codes)
    # 전환 전 분류표의 3,123개 (code, parent) 쌍을 정렬한 UTF-8 원문의 SHA-256.
    canonical = "".join(f"{code}\t{parent or ''}\n" for code, parent in tree.parents.items())
    assert hashlib.sha256(canonical.encode()).hexdigest() == (
        "d4d295e80df7f5da7877b65e8c2a776a983f76252af0f04f434eb20a5ec714da"
    )
