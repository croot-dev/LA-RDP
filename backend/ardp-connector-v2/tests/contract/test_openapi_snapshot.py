"""계약이 조용히 바뀌면 깨진다.

openapi.json 은 코드에서 나오는 생성물이라 지금 이렇게 동작한다는 뜻이지
이렇게 약속했다는 뜻이 아니다. 이 테스트는 둘이 갈라졌을 때 그것을 알린다.
"""

from __future__ import annotations

import json
from pathlib import Path

from connector.api.app import create_app
from connector.config import Settings

SNAPSHOT = Path(__file__).resolve().parents[2] / "docs" / "contract" / "openapi.json"

#: 계약이 약속한 경로다. 지워지면 프론트엔드가 조용히 깨진다.
PROMISED_PATHS = {
    "/health",
    "/connection-types",
    "/connections",
    "/connections/test",
    "/connections/{connection_id}",
    "/connections/{connection_id}/test",
    "/scans",
    "/scans/{scan_id}",
    "/scans/{scan_id}/cancel",
    "/scans/{scan_id}/rerun",
    "/scans/{scan_id}/items",
    "/collections",
    "/collections/status",
    "/collections/{collection_id}",
    "/collections/{collection_id}/items",
    "/collections/{collection_id}/cancel",
}


def current_spec() -> dict:
    settings = Settings(pg_dsn="postgresql://u:p@localhost:5432/db")
    return create_app(settings).openapi()


def test_every_promised_path_is_still_there():
    """빈 집합 위에서 통과하는 검사를 만들지 않는다. 목록이 비어 있지 않은지 함께 확인한다."""
    assert PROMISED_PATHS
    assert PROMISED_PATHS <= set(current_spec()["paths"])


def test_no_path_carries_a_version_prefix():
    """경로에 버전을 붙이지 않는다 (spec 10장)."""
    assert not [path for path in current_spec()["paths"] if path.startswith("/v")]


def test_the_snapshot_on_disk_matches_the_code():
    """어긋나면 `make openapi` 를 안 돌린 것이다."""
    assert SNAPSHOT.exists(), "make openapi 를 돌린다"
    assert json.loads(SNAPSHOT.read_text(encoding="utf-8")) == current_spec()


def test_no_response_model_leaks_a_secret():
    """자격증명은 응답에 필드 자체가 없다 (spec 8장)."""
    schemas = current_spec()["components"]["schemas"]

    for name, schema in schemas.items():
        if name.endswith("Out") or name.endswith("Page"):
            assert "secret" not in schema.get("properties", {}), name


def test_the_contract_document_names_every_error_code():
    """**정본이라고 적어 둔 문서는 그 말을 지켜야 한다.**

    손으로 맞춘 표는 맞춘 그 순간부터 낡는다. 코드가 하나 늘 때 문서를 같이
    고치지 않으면 화면 개발자는 그런 코드가 없다고 믿고 분기를 만들지 않는다.
    그때 사용자가 보는 것은 처리되지 않은 오류 화면이다.
    """
    from connector.api.problem import _TITLES

    document = (Path(__file__).resolve().parents[2] / "docs" / "contract" / "api.md").read_text(
        encoding="utf-8"
    )

    missing = sorted(code for code in _TITLES if code not in document)

    assert missing == [], (
        f"api.md 가 정본이라면서 이 코드들을 적지 않았다: {missing}. "
        f"코드를 더했으면 문서도 같이 더한다"
    )


def test_the_contract_document_names_every_path():
    """빠진 경로는 없는 경로로 읽히고, 그래서 아무도 호출하지 않는다."""
    document = (Path(__file__).resolve().parents[2] / "docs" / "contract" / "api.md").read_text(
        encoding="utf-8"
    )

    missing = sorted(path for path in current_spec()["paths"] if path not in document)

    assert missing == [], f"api.md 에 없는 경로가 있다: {missing}"
