"""DataConnectorService — **화면의 3단계가 규칙으로 지켜지는가.**

    연결 → 선택 → 확정

여기서 검사하는 것은 저장소가 아니라 «규칙»이다. 그래서 인메모리 대역을 쓴다.
Postgres 를 띄워야만 도는 검사는 결국 «가끔 도는 것»이 되고, 그러면 회귀를 못 잡는다.
"""

from __future__ import annotations

import pytest
from ardp.connector.adapters.filesystem import FilesystemScanner
from ardp.connector.domain import ScanState, SpecOptions, SpecState
from ardp.connector.service import ConnectorError, DataConnectorService, NotFound
from ardp.connector.settings import ConnectorSettings

from tests.support.spec_store import InMemorySpecStore


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"a" * 10)
    (tmp_path / "b.txt").write_bytes(b"b" * 20)
    nested = tmp_path / "deep" / "deeper"
    nested.mkdir(parents=True)
    (nested / "c.pdf").write_bytes(b"c" * 30)
    return tmp_path


@pytest.fixture
def service(tree):
    scanner = FilesystemScanner(ConnectorSettings(connector_allowed_roots=str(tree)))
    return DataConnectorService(InMemorySpecStore(), scanner)


@pytest.fixture
def scanned(service, tree):
    """연결 → 정의 → 스캔까지 끝난 상태. 대부분의 검사가 여기서 시작한다."""
    connection = service.register_connection("샘플 NAS", str(tree))
    spec = service.create_spec("고객 상담 데이터 분석", connection.id)
    scan = service.run_scan(service.start_scan(spec.id).id)
    return spec, scan


# ── 연결 ─────────────────────────────────────────────────────────────
def test_registering_checks_the_source_first(service, tree) -> None:
    """**저장한 뒤에 검사하면 실패가 스캔에서야 나타난다.**

    그때는 「연결은 됐는데 스캔이 안 된다」로 읽혀 원인이 흐려진다.
    """
    # 허용 루트의 «위». 상위는 하위에 속하지 않으므로 거절되어야 한다.
    with pytest.raises(ConnectorError):
        service.register_connection("허용 밖", str(tree.parent))
    assert service.list_connections() == [], "실패한 연결이 저장됐다"


def test_registering_a_missing_path_is_refused(service, tree) -> None:
    with pytest.raises(ConnectorError):
        service.register_connection("없는 폴더", str(tree / "없는폴더"))
    assert service.list_connections() == []


def test_a_registered_connection_is_listed(service, tree) -> None:
    connection = service.register_connection("샘플 NAS", str(tree))
    assert [c.id for c in service.list_connections()] == [connection.id]
    assert service.check_connection(connection.id).ok


# ── 스캔 ─────────────────────────────────────────────────────────────
def test_scan_lists_everything_beneath_the_root(scanned, service) -> None:
    spec, scan = scanned
    assert scan.state is ScanState.DONE
    assert scan.summary.files == 3
    assert scan.summary.total_bytes == 60

    files, total = service.list_files(spec.id, limit=100)
    assert total == 3
    assert {f.file.path for f in files} == {"a.pdf", "b.txt", "deep/deeper/c.pdf"}


def test_search_and_pagination_answer_the_file_table(scanned, service) -> None:
    """화면이 «총 237개 · 12페이지 · 파일 검색» 을 그린다. 둘 다 저장소가 답해야 한다."""
    spec, _ = scanned

    page, total = service.list_files(spec.id, offset=0, limit=2)
    assert len(page) == 2 and total == 3

    found, matched = service.list_files(spec.id, query="pdf")
    assert matched == 2 and all(f.file.ext == "pdf" for f in found)


def test_rescanning_keeps_what_the_customer_chose(scanned, service, tree) -> None:
    """**237개 중 4개를 고른 뒤 재스캔했다고 선택이 풀리면 안 된다.**

    고객이 가장 먼저 신고하는 종류의 버그다. 파일 id 가 경로에서 결정적으로
    나오므로 같은 파일은 같은 id 로 돌아온다.
    """
    spec, _ = scanned
    files, _ = service.list_files(spec.id, limit=100)
    chosen = next(f for f in files if f.file.path == "a.pdf")
    service.set_selected(spec.id, [chosen.id], selected=True)

    (tree / "new.pdf").write_bytes(b"n")  # 원천이 늘었다
    service.run_scan(service.start_scan(spec.id).id)

    after, total = service.list_files(spec.id, limit=100)
    assert total == 4, "새 파일이 들어오지 않았다"
    assert next(f for f in after if f.file.path == "a.pdf").selected


def test_a_file_that_disappeared_leaves_the_list(scanned, service, tree) -> None:
    """**합치면 확정 목록이 «있지도 않은 것»을 가리킨다.**

    그 사실은 수집 단계에서야 드러난다 — 그래서 통째로 갈아끼운다.
    """
    spec, _ = scanned
    (tree / "b.txt").unlink()
    service.run_scan(service.start_scan(spec.id).id)

    files, total = service.list_files(spec.id, limit=100)
    assert total == 2
    assert "b.txt" not in {f.file.path for f in files}


def test_cancelling_before_the_result_lands_keeps_the_old_list(service, tree) -> None:
    """취소는 훑는 «동안»에도 들어온다. 결과를 쓰기 직전에 다시 확인해야 한다."""
    connection = service.register_connection("샘플 NAS", str(tree))
    spec = service.create_spec("job", connection.id)
    scan = service.start_scan(spec.id)
    service.cancel_scan(scan.id)

    finished = service.run_scan(scan.id)
    assert finished.state is ScanState.CANCELLED
    assert service.list_files(spec.id)[1] == 0, "취소했는데 목록이 갱신됐다"


def test_a_broken_source_is_recorded_as_a_failed_scan(service, tree) -> None:
    """스캔이 «예외로» 끝나면 화면은 영원히 «진행중» 을 보여준다."""
    connection = service.register_connection("샘플 NAS", str(tree))
    spec = service.create_spec("job", connection.id)
    for child in tree.iterdir():
        if child.is_file():
            child.unlink()
    (tree / "deep" / "deeper" / "c.pdf").unlink()
    (tree / "deep" / "deeper").rmdir()
    (tree / "deep").rmdir()
    tree.rmdir()

    scan = service.run_scan(service.start_scan(spec.id).id)
    assert scan.state is ScanState.FAILED and scan.error


# ── 선택과 제외 ──────────────────────────────────────────────────────
def test_excluding_is_not_the_same_as_unselecting(scanned, service) -> None:
    """선택을 풀면 「고른 적 없다」, 제외하면 「골랐지만 이번엔 뺀다」다.

    한 플래그로 합치면 재스캔 뒤에 그 구분이 사라진다.
    """
    spec, _ = scanned
    files, _ = service.list_files(spec.id, limit=100)
    ids = [f.id for f in files]

    service.set_selected(spec.id, ids, selected=True)
    service.set_excluded(spec.id, ids[:1], excluded=True)

    after, _ = service.list_files(spec.id, limit=100)
    excluded = next(f for f in after if f.id == ids[0])
    assert excluded.selected and excluded.excluded
    assert not excluded.is_target, "제외한 것이 수집 대상에 남았다"


# ── 확정 ─────────────────────────────────────────────────────────────
def test_applying_nothing_is_refused(scanned, service) -> None:
    """**0개 확정은 거의 언제나 실수다.**

    통과시키면 파이프라인이 돌고 「아무것도 안 나왔다」로 끝나며, 원인을
    수집 단계에서 찾게 된다.
    """
    spec, _ = scanned
    with pytest.raises(ConnectorError):
        service.apply(spec.id)


def test_applying_freezes_the_target_list(scanned, service) -> None:
    spec, _ = scanned
    files, _ = service.list_files(spec.id, limit=100)
    wanted = [f.id for f in files if f.file.ext == "pdf"]
    service.set_selected(spec.id, wanted, selected=True)

    applied = service.apply(spec.id)
    assert applied.state is SpecState.APPLIED
    assert {f.id for f in service.targets_of(spec.id)} == set(wanted)


def test_targets_are_refused_before_apply(scanned, service) -> None:
    """확정 전에 수집이 시작되면 «고르는 중»인 목록이 대상이 된다."""
    spec, _ = scanned
    with pytest.raises(ConnectorError):
        service.targets_of(spec.id)


def test_archives_follow_the_spec_option(service, tree) -> None:
    (tree / "bundle.zip").write_bytes(b"PK")
    connection = service.register_connection("샘플 NAS", str(tree))

    default_spec = service.create_spec("기본", connection.id)
    service.run_scan(service.start_scan(default_spec.id).id)
    assert "bundle.zip" not in {
        f.file.path for f in service.list_files(default_spec.id, limit=100)[0]
    }

    with_archives = service.create_spec(
        "압축 포함", connection.id, SpecOptions(include_archives=True)
    )
    service.run_scan(service.start_scan(with_archives.id).id)
    assert "bundle.zip" in {
        f.file.path for f in service.list_files(with_archives.id, limit=100)[0]
    }


# ── 없는 것 ──────────────────────────────────────────────────────────
def test_missing_things_are_not_found(service) -> None:
    with pytest.raises(NotFound):
        service.create_spec("job", "conn-없음")
    with pytest.raises(NotFound):
        service.start_scan("spec-없음")
    with pytest.raises(NotFound):
        service.get_scan("scan-없음")
