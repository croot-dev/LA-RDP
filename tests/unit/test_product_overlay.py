"""제품 정의 병합 — 열린 항목은 «병합»되고 고정 항목은 «덮이지 않는다»."""

from __future__ import annotations

import pytest
import yaml

from ardp.autoconfigure.product import ProductDefinitionError, load_product


@pytest.fixture
def product_dir(tmp_path):
    root = tmp_path / "product"
    (root / "governance").mkdir(parents=True)
    (root / "manifest.yaml").write_text(
        yaml.safe_dump(
            {
                "name": "ardp",
                "version": "1.0",
                "envelope": {"version": "1", "sections": ["data", "lineage"]},
                "embedding": {"dimension": 384, "normalization": "l2"},
                "terms": {"document": "문서", "source": "원천"},
                "features": {"lineage_explorer": True, "customer_branding": False},
            }
        ),
        encoding="utf-8",
    )
    (root / "governance" / "policy.yaml").write_text(
        yaml.safe_dump({"version": "1.0", "rules": [{"id": "r1"}]}), encoding="utf-8"
    )
    return root


def write_overlay(tmp_path, payload: dict) -> "object":
    root = tmp_path / "customer" / "acme"
    root.mkdir(parents=True)
    (root / "overlay.yaml").write_text(yaml.safe_dump(payload), encoding="utf-8")
    return tmp_path / "customer"


def test_product_alone_is_complete(product_dir) -> None:
    definition = load_product(product_dir)
    assert definition.term("document") == "문서"
    assert definition.feature("lineage_explorer")


def test_overlay_merges_rather_than_replaces(product_dir, tmp_path) -> None:
    customer = write_overlay(tmp_path, {"terms": {"document": "도면"}})
    merged = load_product(product_dir, customer, "acme")

    assert merged.term("document") == "도면"
    assert merged.term("source") == "원천", "병합이 아니라 «덮어쓰기»가 일어났다"


def test_overlay_cannot_change_the_envelope(product_dir, tmp_path) -> None:
    customer = write_overlay(tmp_path, {"envelope": {"sections": ["data"]}})
    with pytest.raises(ProductDefinitionError):
        load_product(product_dir, customer, "acme")


def test_missing_product_definition_fails_loudly(tmp_path) -> None:
    with pytest.raises(ProductDefinitionError):
        load_product(tmp_path / "nowhere")
