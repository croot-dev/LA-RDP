"""`ardp-connector` — **인터페이스 계약의 단위 검사** (규칙 11).

`contracts/interface.md` §3~§5 가 정본이고, 이 파일은 그 정본을 파이썬으로 옮긴 것이다.
**테스트 이름에 기능 ID(`CN-IF-00x`)를 담는다** — `cn_if_003` 으로 grep 하면
계약 → 지시서 → `plan.md` → `result.md` → 이 파일까지 한 번에 따라갈 수 있다.
`tests/architecture/test_18_interface_unit_coverage.py` 가 그것을 집행한다.

── 왜 xfail 이 많은가 ────────────────────────────────────────────────
**계약이 아직 구현되지 않았다.** `docs/components/ardp-connector/result.md` 가
「미착수」라고 적은 것과 같은 사실이고, 여기서는 그것이 `xfail` 로 나타난다.

`skip` 이 아니라 `xfail(strict=True)` 인 이유:

| | |
|---|---|
| `skip` | 「안 돈다」 — 구현이 끝나도 **영원히 조용하다.** 조용한 실패다 |
| 그냥 실패 | `make check` 가 상시 빨갛다. 그러면 아무도 `make check` 를 안 본다 |
| **`xfail(strict=True)`** | 지금은 「예상된 실패」로 보이고, **구현되는 순간 «예상 밖 통과»로 CI 가 빨개진다.** 그때 이 데코레이터를 지우는 것이 구현의 마지막 한 줄이다 |

**그러므로 `xfail` 을 지우지 않고 통과시키는 길은 없다.** 그것이 이 장치의 값이다.

── 대역 ─────────────────────────────────────────────────────────────
`InMemorySpecStore`(`tests/support`) + 진짜 `FilesystemScanner`(`tmp_path`).
저장소를 대역으로 두는 것이 정당한 이유는 `tests/contract/test_spec_store.py` 가
**같은 검사를 Postgres 구현에도 돌려** 둘이 같은 계약을 지킴을 보이기 때문이다.
그 계약 검사가 없으면 이 파일의 초록은 「대역이 그렇게 행동한다」밖에 뜻하지 않는다.
"""

from __future__ import annotations

import pytest
from ardp.connector.adapters.filesystem import FilesystemScanner
from ardp.connector.api import create_app
from ardp.connector.service import DataConnectorService
from ardp.connector.settings import ConnectorSettings
from fastapi.testclient import TestClient

from tests.support.spec_store import InMemorySpecStore

CONNECTIONS = "/data-connector/connections"


# ── 대역 조립 ────────────────────────────────────────────────────────
@pytest.fixture()
def root(tmp_path):
    """허용 루트 하나. 원천은 «진짜» 파일시스템이다 — 스캐너는 대역이 아니다."""
    (tmp_path / "a.pdf").write_bytes(b"pdf")
    return tmp_path


@pytest.fixture()
def client(root) -> TestClient:
    service = DataConnectorService(
        store=InMemorySpecStore(),
        scanner=FilesystemScanner(ConnectorSettings(connector_allowed_roots=str(root))),
    )
    return TestClient(create_app(service), raise_server_exceptions=False)


@pytest.fixture()
def locked_client(tmp_path) -> TestClient:
    """허용 루트가 **비어 있는** 커넥터. 「전부 허용」이 아니라 「전부 거절」이다."""
    service = DataConnectorService(
        store=InMemorySpecStore(),
        scanner=FilesystemScanner(ConnectorSettings(connector_allowed_roots="")),
    )
    return TestClient(create_app(service), raise_server_exceptions=False)


def contract_body(root, **over) -> dict:
    """`contracts/interface.md` §4 가 정한 «요청 본문». 현행 구현의 모양이 아니다."""
    body = {
        "name": "본사 NAS",
        "conn_type": "filesystem",
        "direction": "inbound",
        "config": {"root_path": str(root)},
    }
    body.update(over)
    return body


# ══════════════════════════════════════════════════════════════════════
# CN-IF-003 — 커넥션 등록  POST /connections
# ══════════════════════════════════════════════════════════════════════


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-003 미구현 — 현행 요청은 name/root_path/kind 다. "
    "계약은 conn_type·direction·config. plan.md CN-03",
)
def test_cn_if_003_registering_accepts_the_contract_body(client, root):
    """계약이 정한 본문으로 등록하면 `201` 과 `connection_id` 가 온다."""
    r = client.post(CONNECTIONS, json=contract_body(root))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["connection_id"]
    assert body["conn_type"] == "filesystem"
    assert body["direction"] == "inbound"


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-003 미구현 — 이름 중복 검사가 없다 (service.register_connection). plan.md CN-03",
)
def test_cn_if_003_a_duplicate_name_is_a_409(client, root):
    """**같은 `direction` 안에서 이름은 유일하다.** 두 번째는 `409`."""
    client.post(CONNECTIONS, json=contract_body(root))
    again = client.post(CONNECTIONS, json=contract_body(root))
    assert again.status_code == 409
    assert again.json()["error"] == "duplicate_name"


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-003 미구현 — 지금은 ConnectorError → 400 이다. 계약은 403. plan.md CN-03",
)
def test_cn_if_003_a_path_outside_the_whitelist_is_a_403(client, tmp_path):
    """허용 루트 «밖»은 `403 path_not_allowed` — **등록 시점에** 막는다."""
    outside = tmp_path.parent / "outside"
    outside.mkdir(exist_ok=True)
    r = client.post(CONNECTIONS, json=contract_body(outside))
    assert r.status_code == 403
    assert r.json()["error"] == "path_not_allowed"


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-003 미구현 — 응답에 config 자체가 없다(현행 모델). "
    "계약 모양이 서면 secret 부재를 여기서 지킨다. plan.md CN-03",
)
def test_cn_if_003_the_secret_never_comes_back(client, root):
    """`config.secret` 은 **마스킹이 아니라 부재**다. 응답 어디에도 없다."""
    r = client.post(
        CONNECTIONS,
        json=contract_body(root, config={"root_path": str(root), "secret": "hunter2"}),
    )
    assert "hunter2" not in r.text


def test_cn_if_003_an_empty_whitelist_refuses_everything(locked_client, tmp_path):
    """**빈 허용 목록은 「전부 허용」이 아니라 「전부 거절」이다** (CLAUDE.md 5장).

    이것은 «지금» 지켜지고 있다. 계약 모양으로 바뀌어도 **깨지면 안 되는 것**이라
    다른 검사보다 먼저 선다 — 고객이 경로를 정하는 구조에서 화이트리스트가
    없으면 임의 경로 열람과 같은 말이다.
    """
    r = locked_client.post(
        CONNECTIONS,
        json={"name": "n", "root_path": str(tmp_path), "kind": "filesystem"},
    )
    assert r.status_code >= 400, "빈 허용 목록인데 등록이 통과했다 — 보안 경계가 없다"


def test_cn_if_003_a_registration_failure_leaves_nothing_behind(
    locked_client, tmp_path
):
    """거절된 등록은 **저장되지 않는다.** 목록에 남으면 화면에는 등록된 것으로 보인다."""
    locked_client.post(
        CONNECTIONS,
        json={"name": "n", "root_path": str(tmp_path), "kind": "filesystem"},
    )
    listed = locked_client.get(CONNECTIONS)
    assert listed.json() in ([], {"items": [], "next_cursor": None})


# ══════════════════════════════════════════════════════════════════════
# CN-IF-001 — 커넥션 목록 조회  GET /connections
# ══════════════════════════════════════════════════════════════════════


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-001 미구현 — 지금은 평평한 배열이다. 계약은 items/next_cursor 봉투. plan.md CN-04",
)
def test_cn_if_001_the_list_is_an_envelope_with_a_cursor(client, root):
    """목록은 **`items` + `next_cursor`** 다. 평평한 배열이면 페이지네이션이 못 붙는다."""
    client.post(CONNECTIONS, json=contract_body(root))
    body = client.get(CONNECTIONS).json()
    assert isinstance(body, dict)
    assert "items" in body and "next_cursor" in body


def test_cn_if_001_an_empty_list_is_not_a_404(client):
    """**빈 목록과 「없다」는 다른 사건이다.** 화면이 둘을 다르게 보여줘야 한다."""
    r = client.get(CONNECTIONS)
    assert r.status_code == 200
    body = r.json()
    assert body == [] or body.get("items") == []


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-001 미구현 — limit/cursor 쿼리가 없다. plan.md CN-04",
)
def test_cn_if_001_limit_is_bounded(client):
    """`limit` 최대 200. 상한이 없으면 목록 하나가 메모리를 정한다."""
    assert client.get(CONNECTIONS, params={"limit": 100_000}).status_code == 422


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-001 미구현 — 응답 모델에 component_version 이 없다. interface.md §2.2",
)
def test_cn_if_001_the_response_carries_the_component_version(client, root):
    """`component_version` 이 없으면 계보가 「기록」이 아니라 「사후 추정」이 된다."""
    client.post(CONNECTIONS, json=contract_body(root))
    assert "component_version" in client.get(CONNECTIONS).json()


# ══════════════════════════════════════════════════════════════════════
# CN-IF-002 — 연결 테스트  POST /connections/test
# ══════════════════════════════════════════════════════════════════════


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-002 미구현 — 현행은 POST /connections/{id}/test (등록된 것만). "
    "계약은 본문으로 시험하고 저장하지 않는다. plan.md CN-02",
)
def test_cn_if_002_testing_does_not_need_a_saved_connection(client, root):
    """**저장하지 않는다.** 등록 «전»에 눌러 보는 버튼이다."""
    r = client.post(f"{CONNECTIONS}/test", json=contract_body(root))
    assert r.status_code == 200
    assert r.json()["reachable"] is True
    assert client.get(CONNECTIONS).json() in ([], {"items": [], "next_cursor": None})


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-002 미구현 — 경로가 없다. plan.md CN-02",
)
def test_cn_if_002_being_unreachable_is_a_200_not_an_error(client, tmp_path):
    """**「테스트해 봤더니 안 되더라」는 정상 응답이다.**

    5xx 로 만들면 화면이 「우리가 깨졌다」로 보여준다 — 고객의 설정 문제인데.
    """
    r = client.post(f"{CONNECTIONS}/test", json=contract_body(tmp_path / "없는폴더"))
    assert r.status_code == 200
    assert r.json()["reachable"] is False
    assert r.json()["detail"]


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-002 미구현 — probe(direction) 자체가 없다. ADR 0014 §1 · plan.md CN-02",
)
def test_cn_if_002_outbound_is_tested_for_writing_not_reading(client, root):
    """`inbound` 는 읽기, **`outbound` 는 쓰기**를 확인한다.

    읽기만 보고 통과시키면 읽기 전용 계정의 `outbound` 가 등록 화면에서 초록이고
    **배포 당일에 죽는다.** 조용한 실패다.
    """
    ro = root / "readonly"
    ro.mkdir()
    ro.chmod(0o500)
    try:
        r = client.post(
            f"{CONNECTIONS}/test", json=contract_body(ro, direction="outbound")
        )
        assert r.json()["reachable"] is False
    finally:
        ro.chmod(0o700)


# ══════════════════════════════════════════════════════════════════════
# CN-IF-004 — 커넥션 단건 조회  GET /connections/{connection_id}
# ══════════════════════════════════════════════════════════════════════


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-004 미구현 — 단건 조회 경로가 없다. plan.md CN-05",
)
def test_cn_if_004_a_single_connection_has_the_same_shape_as_a_list_row(client, root):
    """단건은 목록 한 줄과 **같은 모양**이다. 다르면 화면이 타입을 두 벌 갖는다."""
    created = client.post(CONNECTIONS, json=contract_body(root)).json()
    one = client.get(f"{CONNECTIONS}/{created['connection_id']}")
    assert one.status_code == 200
    assert one.json()["connection_id"] == created["connection_id"]


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-004 미구현 — 단건 조회 경로가 없다. plan.md CN-05",
)
def test_cn_if_004_a_missing_connection_is_a_404(client):
    """없으면 `404`. `200 + null` 로 답하면 화면이 「없음」을 상태로 다루지 못한다.

    **경로가 «선언»되어 있는지를 먼저 본다.** 없는 경로도 404 를 내므로,
    그것만 보면 「단건 조회가 없다」와 「없는 커넥션이다」가 같은 초록이 된다 —
    빈 집합 위에서 통과하는 검사다 (CLAUDE.md 9장).
    """
    declared = {getattr(r, "path", "") for r in client.app.routes}
    assert f"{CONNECTIONS}/{{connection_id}}" in declared, (
        "단건 조회 경로가 선언되지 않았다"
    )
    assert client.get(f"{CONNECTIONS}/cn_없는것").status_code == 404


# ══════════════════════════════════════════════════════════════════════
# CN-IF-005 — 헬스 체크  GET /health
# ══════════════════════════════════════════════════════════════════════


def test_cn_if_005_health_says_only_which_component_it_is(client):
    """**자기 자신만 말한다.** 뒤쪽을 모으면 자기 건강이 남의 건강에 묶인다."""
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert "connector" in body["component"]


@pytest.mark.xfail(
    strict=True,
    reason="CN-IF-005 미구현 — /health 응답에 component_version 이 없다. interface.md §2.1",
)
def test_cn_if_005_health_carries_the_component_version(client):
    """오케스트레이터가 「어느 버전이 이 판정을 했나」를 적으려면 필요하다."""
    assert client.get("/health").json()["component_version"]


# ══════════════════════════════════════════════════════════════════════
# 현행 동작 — **계약과 다르지만 «지금» 이렇게 돈다**
#
# 위쪽 xfail 이 「계약대로면 이래야 한다」이고, 여기는 「지금은 이렇다」다.
# 둘을 같은 파일에 두는 이유: 같은 엔드포인트에 대한 진실이 두 파일에 있으면
# 계약이 서는 날 한쪽만 고쳐지고, 어느 쪽이 옳은지는 실행해 봐야 알게 된다.
#
# **계약이 서면 이 절은 사라진다.** 위쪽 xfail 을 지우는 커밋이 여기도 지운다.
# ══════════════════════════════════════════════════════════════════════


def test_cn_if_003_currently_registers_with_name_and_root_path(client, root):
    """현행 요청은 `name`·`root_path`·`kind` 다 (계약은 `conn_type`·`direction`·`config`)."""
    created = client.post(
        CONNECTIONS, json={"name": "고객상담 NAS", "root_path": str(root)}
    )
    assert created.status_code == 201
    assert created.json()["state"] == "ok"


def test_cn_if_003_currently_answers_400_outside_the_whitelist(client, root):
    """**고객 입력이 틀린 것과 우리가 깨진 것은 다른 코드다.**

    지금은 `400`(`ConnectorError`), 계약은 `403 path_not_allowed` —
    둘 다 「우리가 깨졌다」가 아니라는 점에서는 같고, 그 성질이 더 중요하다.
    """
    outside = client.post(
        CONNECTIONS, json={"name": "허용 밖", "root_path": str(root.parent)}
    )
    assert outside.status_code == 400
    assert outside.json()["detail"]


def test_cn_if_001_currently_returns_a_bare_array(client, root):
    """현행 목록은 봉투 없는 배열이다. 계약(`items`/`next_cursor`)이 서면 바뀐다."""
    client.post(CONNECTIONS, json={"name": "고객상담 NAS", "root_path": str(root)})
    listed = client.get(CONNECTIONS)
    assert listed.status_code == 200
    assert [c["name"] for c in listed.json()] == ["고객상담 NAS"]


def test_cn_if_002_currently_tests_by_id_and_404s_when_missing(client):
    """현행 연결 테스트는 `POST /connections/{id}/test` — **등록된 것만** 시험한다."""
    assert client.post(f"{CONNECTIONS}/없음/test").status_code == 404


def test_cn_if_002_currently_rechecks_a_registered_connection(client, root):
    """**등록된 뒤에도 원천은 사라진다.** 화면의 「연결 오류」 배지가 이 경로를 쓴다."""
    created = client.post(
        CONNECTIONS, json={"name": "샘플 NAS", "root_path": str(root)}
    ).json()
    again = client.post(f"{CONNECTIONS}/{created['id']}/test")
    assert again.status_code == 200
    assert again.json()["ok"] is True
