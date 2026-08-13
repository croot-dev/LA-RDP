"""계약 — 봉투 보관소가 `dagster` DB 에서 약속을 지키는가.

봉투는 자산·op 사이를 건너는 «운반 수단»이다. 여기서 지키는 것은 넷.

  (a) 바이트가 그대로 돌아온다 — 매니페스트가 왕복에서 변하면 계보가 갈린다
  (b) 없는 봉투는 «빈 값»이 아니라 오류다 — 뒤 단계가 조용히 아무것도 안 하는 것을 막는다
  (c) 같은 자리에 두 번 쓰는 것은 «재시도»다 — 실패가 아니다
  (d) 오래된 것은 지워진다 — 안 지우면 테이블이 런 수만큼 는다

Postgres 가 없으면 **건너뛴다** — 인프라 없이 작업하는 사람이 이 파일을 지우지 않게.
"""

from __future__ import annotations

import uuid

import pytest
from ardp.app.orchestrator.handoff import HandoffMissing, HandoffSettings


@pytest.fixture(scope="session")
def store():
    """짧은 타임아웃으로 먼저 찔러 본다 — 풀은 기본 30초를 기다린다."""
    import psycopg

    dsn = HandoffSettings().dagster_pg_dsn
    try:
        psycopg.connect(dsn, connect_timeout=2).close()
    except Exception as exc:  # noqa: BLE001 — 어떤 연결 실패든 «없는 것»으로 본다
        pytest.skip(f"dagster DB 에 닿지 못했다 ({type(exc).__name__}) — make infra-up")

    from ardp.app.orchestrator.handoff import HandoffStore

    subject = HandoffStore(dsn)
    yield subject
    subject.close()


@pytest.fixture
def run_id() -> str:
    return f"run-{uuid.uuid4().hex[:12]}"


def test_bytes_come_back_exactly(store, run_id) -> None:
    body = '{"step":"collect","레코드":237}'.encode()
    store.put(run_id, "raw_documents.result", body)
    assert store.get(run_id, "raw_documents.result") == body


def test_a_missing_envelope_is_an_error_not_an_empty_value(store, run_id) -> None:
    """**빈 값으로 돌려주면 뒤 단계가 조용히 아무것도 안 한 채 성공한다.**"""
    with pytest.raises(HandoffMissing):
        store.get(run_id, "없는자리")


def test_writing_twice_is_a_retry_not_a_failure(store, run_id) -> None:
    store.put(run_id, "slot", b"first")
    store.put(run_id, "slot", b"second")
    assert store.get(run_id, "slot") == b"second"


def test_slots_do_not_collide_across_runs(store) -> None:
    """`graph_asset` 안의 op 도 같은 이름을 쓴다. 런이 다르면 다른 봉투다."""
    a, b = f"run-{uuid.uuid4().hex[:8]}", f"run-{uuid.uuid4().hex[:8]}"
    store.put(a, "chunk_documents.result", b"A")
    store.put(b, "chunk_documents.result", b"B")
    assert store.get(a, "chunk_documents.result") == b"A"
    assert store.get(b, "chunk_documents.result") == b"B"


def test_forget_removes_one_runs_envelopes(store, run_id) -> None:
    store.put(run_id, "one", b"1")
    store.put(run_id, "two", b"2")
    assert store.forget(run_id) == 2
    with pytest.raises(HandoffMissing):
        store.get(run_id, "one")


def test_prune_keeps_what_is_still_fresh(store, run_id) -> None:
    """**지우지 않으면 테이블이 런 수만큼 는다.** 다만 방금 것은 남아야 한다."""
    store.put(run_id, "fresh", b"x")
    store.prune(older_than_hours=24)
    assert store.get(run_id, "fresh") == b"x"

    store.prune(older_than_hours=0)  # 전부 오래된 것으로 친다
    with pytest.raises(HandoffMissing):
        store.get(run_id, "fresh")
