"""계약 — **`SpecStorePort` 의 두 구현이 같은 약속을 지키는가.**

인메모리 대역과 Postgres 어댑터에 «같은 테스트»를 돌린다. 서비스는 포트만 보므로,
둘이 다르게 행동하는 순간 「로컬에서는 되는데 서버에서 안 된다」가 생긴다.
그 차이는 대부분 여기 있는 것들에서 나온다.

    검색이 대소문자를 가리는가        ILIKE vs `in`
    마지막 페이지 «뒤»가 총계를 아는가  윈도우 함수는 행이 0개면 답하지 못한다
    통째 교체가 원자적인가             지우고 넣는 사이에 목록을 열면 무엇이 보이나

Postgres 가 없으면 그 쪽만 **건너뛴다** — 인메모리 검사는 계속 돈다.
"""

from __future__ import annotations

import uuid

import pytest
from ardp.connector.domain import (
    Connection,
    ConnectionKind,
    ConnectionState,
    ScannedFile,
    Spec,
    SpecFile,
    SpecOptions,
)
from ardp.connector.settings import DatabaseSettings

from tests.support.spec_store import InMemorySpecStore


@pytest.fixture(scope="session")
def postgres_store():
    """풀은 **한 번만** 만든다. 테스트마다 만들면 연결이 테스트 수만큼 열린다.

    닿지 않을 때를 위해 «짧은 타임아웃으로 먼저 찔러 본다» — 풀은 기본 30초를
    기다리므로, 인프라가 없는 곳에서 검사 전체가 몇 분씩 늘어진다.
    """
    import psycopg

    dsn = DatabaseSettings().pg_dsn
    try:
        psycopg.connect(dsn, connect_timeout=2).close()
    except Exception as exc:  # noqa: BLE001 — 어떤 연결 실패든 «없는 것»으로 본다
        pytest.skip(f"Postgres 에 닿지 못했다 ({type(exc).__name__}) — make infra-up")

    from ardp.connector.adapters.postgres import PostgresSpecStore

    store = PostgresSpecStore(dsn)
    store.ensure_schema()
    yield store
    store.close()


@pytest.fixture(params=["memory", "postgres"])
def store(request):
    if request.param == "memory":
        return InMemorySpecStore()
    return request.getfixturevalue("postgres_store")


@pytest.fixture
def spec(store) -> Spec:
    """실행마다 새 id — 같은 DB 를 여러 실행이 공유한다.

    **끝나면 치운다.** 이 검사는 개발용 DB 를 그대로 쓰므로, 안 치우면 화면의
    Job 목록이 「계약 정의 (draft)」로 덮인다. 실제로 그렇게 됐었다 —
    검사가 남긴 것이 제품 화면에 보이면 그것은 검사의 버그다.
    """
    suffix = uuid.uuid4().hex[:10]
    connection = store.put_connection(
        Connection(
            id=f"conn-{suffix}",
            name="계약 원천",
            kind=ConnectionKind.FILESYSTEM,
            root_path="/data",
            state=ConnectionState.OK,
        )
    )
    created = store.put_spec(
        Spec(id=f"spec-{suffix}", name="계약 정의", connection_id=connection.id)
    )
    yield created
    # 연결을 지우면 정의·파일이 «같이» 사라진다 (CASCADE).
    store.delete_connection(connection.id)


def files_for(spec_id: str, *names: str) -> list[SpecFile]:
    return [
        SpecFile(
            id=f"f-{spec_id}-{i}",
            spec_id=spec_id,
            file=ScannedFile(
                path=name,
                name=name.rsplit("/", 1)[-1],
                ext=name.rsplit(".", 1)[-1],
                size_bytes=(i + 1) * 100,
                modified_at="2026-08-13T00:00:00+00:00",
            ),
        )
        for i, name in enumerate(names)
    ]


# ── 왕복 ─────────────────────────────────────────────────────────────
def test_connection_and_spec_round_trip(store, spec) -> None:
    assert store.get_spec(spec.id).name == "계약 정의"
    connection = store.get_connection(spec.connection_id)
    assert connection.kind is ConnectionKind.FILESYSTEM
    assert connection.state is ConnectionState.OK
    assert spec.id in {s.id for s in [store.get_spec(spec.id)]}


def test_spec_options_survive(store, spec) -> None:
    """옵션이 왕복에서 사라지면 «압축 포함»이 조용히 꺼진다."""
    store.put_spec(
        Spec(
            id=spec.id,
            name=spec.name,
            connection_id=spec.connection_id,
            options=SpecOptions(include_archives=True),
        )
    )
    assert store.get_spec(spec.id).options.include_archives is True


def test_missing_things_are_none(store) -> None:
    assert store.get_spec("없음") is None
    assert store.get_connection("없음") is None
    assert store.get_scan("없음") is None


def test_deleting_a_connection_takes_its_specs_and_files(store, spec) -> None:
    """**남겨 두면 「어느 원천의 것인지 모르는 정의」가 목록에 쌓인다.**

    두 구현이 같은 결과여야 한다 — Postgres 는 `ON DELETE CASCADE`, 인메모리는 손으로.
    """
    store.replace_spec_files(spec.id, files_for(spec.id, "a.pdf"))
    assert store.delete_connection(spec.connection_id) == 1

    assert store.get_connection(spec.connection_id) is None
    assert store.get_spec(spec.id) is None
    assert store.list_spec_files(spec.id, limit=10)[1] == 0


def test_deleting_what_is_not_there_changes_nothing(store) -> None:
    assert store.delete_connection("conn-없음") == 0


# ── 목록 ─────────────────────────────────────────────────────────────
def test_listing_is_ordered_by_path(store, spec) -> None:
    """**순서가 흔들리면 2페이지에 1페이지의 행이 다시 나온다.**"""
    store.replace_spec_files(spec.id, files_for(spec.id, "c.pdf", "a.pdf", "b/x.pdf"))
    rows, total = store.list_spec_files(spec.id, limit=100)
    assert total == 3
    assert [r.file.path for r in rows] == sorted(r.file.path for r in rows)


def test_pagination_reports_the_full_count(store, spec) -> None:
    store.replace_spec_files(spec.id, files_for(spec.id, "a.pdf", "b.pdf", "c.pdf"))
    page, total = store.list_spec_files(spec.id, offset=0, limit=2)
    assert len(page) == 2 and total == 3


def test_the_page_after_the_last_still_knows_the_total(store, spec) -> None:
    """행이 0개인 페이지에서도 화면은 «총 3개»를 그려야 한다."""
    store.replace_spec_files(spec.id, files_for(spec.id, "a.pdf", "b.pdf", "c.pdf"))
    page, total = store.list_spec_files(spec.id, offset=99, limit=10)
    assert page == [] and total == 3


def test_search_matches_name_and_path_case_insensitively(store, spec) -> None:
    store.replace_spec_files(spec.id, files_for(spec.id, "Report.PDF", "deep/note.txt"))

    _, by_ext = store.list_spec_files(spec.id, query="pdf")
    assert by_ext == 1, "대소문자를 가리면 화면 검색이 구현마다 다르게 동작한다"

    _, by_path = store.list_spec_files(spec.id, query="deep/")
    assert by_path == 1


def test_replacing_removes_what_vanished(store, spec) -> None:
    store.replace_spec_files(spec.id, files_for(spec.id, "a.pdf", "b.pdf"))
    store.replace_spec_files(spec.id, files_for(spec.id, "a.pdf"))
    rows, total = store.list_spec_files(spec.id, limit=100)
    assert total == 1 and rows[0].file.path == "a.pdf"


# ── 선택 · 수집 ──────────────────────────────────────────────────────
def test_selection_and_exclusion_are_independent(store, spec) -> None:
    rows = files_for(spec.id, "a.pdf", "b.pdf")
    store.replace_spec_files(spec.id, rows)

    assert store.set_selection(spec.id, [rows[0].id], selected=True) == 1
    assert store.set_excluded(spec.id, [rows[0].id], excluded=True) == 1

    found = {r.id: r for r in store.list_spec_files(spec.id, limit=100)[0]}
    assert found[rows[0].id].selected and found[rows[0].id].excluded
    assert not found[rows[1].id].selected and not found[rows[1].id].excluded


def test_flagging_nothing_changes_nothing(store, spec) -> None:
    store.replace_spec_files(spec.id, files_for(spec.id, "a.pdf"))
    assert store.set_selection(spec.id, [], selected=True) == 0


def test_marking_collected_records_where_it_landed(store, spec) -> None:
    """**수집의 결과는 «어디에 놓였는가»와 «원본 해시»다.** 계보의 뿌리가 여기서 난다."""
    rows = files_for(spec.id, "a.pdf")
    store.replace_spec_files(spec.id, rows)
    store.mark_collected(
        rows[0].id,
        object_key="sources/spec/a.pdf",
        source_hash="sha256:abc",
        collected_at="2026-08-13T01:00:00+00:00",
    )
    found = store.list_spec_files(spec.id, limit=100)[0][0]
    assert found.object_key == "sources/spec/a.pdf"
    assert found.source_hash == "sha256:abc"
    assert str(found.collect_state) == "collected"
