"""Job 상세 화면 개편 — Job 개요 시각과 목적지, 단계별 시간, 파일 단위 산출물."""

from __future__ import annotations

from datetime import datetime

import pytest
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")
RELATION = ("ardp-domain-context-relation", "relation_analysis")
BUNDLING = ("ardp-packager", "bundling")
PUBLISHING = ("ardp-packager", "publishing")


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소가 자기 연결을 열므로 씨앗을 커밋해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


@pytest.fixture()
def link(db):
    """두 run 의 1번 시도 사이에 간선 하나를 놓는다."""

    def _link(job_id: int, parent: str, child: str) -> None:
        db.execute(
            "INSERT INTO ardp.orc_run_edge"
            " (job_id, parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq,"
            "  input_uri)"
            " VALUES (%s, %s, 1, %s, 1, %s)",
            (job_id, parent, child, f"s3://ardp/job/{job_id}/{parent}"),
        )

    return _link


def _at(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


# ── GET /jobs/{job_id} ───────────────────────────────────────────────


def test_a_running_job_has_a_start_but_no_finish(db, client, make_job, make_runs) -> None:
    """실행 시간은 1단계 run 을 처음 보낸 시각이고, 진행 중이면 종료 시간이 없다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", requested_at="2026-09-17T09:00:00+00:00")
    make_runs(job_id, *CONNECTOR, status="RUNNING", requested_at="2026-09-17T09:05:00+00:00")
    make_runs(job_id, *EXTRACTOR, status="RUNNING", requested_at="2026-09-17T08:00:00+00:00")
    db.commit()

    body = client.get(f"/jobs/{job_id}").json()

    assert body["created_at"] is not None
    assert _at(body["started_at"]) == _at("2026-09-17T09:00:00+00:00"), "1단계가 아닌 run 을 셌다"
    assert body["finished_at"] is None


def test_a_closed_job_finishes_when_its_status_changed(db, client, make_job, make_runs) -> None:
    """끝난 Job 의 종료 시간은 상태가 바뀐 시각이다."""
    job_id = make_job("고객 지원 지식베이스 동기화", status="DONE")
    db.execute(
        "UPDATE ardp.orc_job SET status_changed_at = '2026-09-17T10:30:00+00:00' WHERE job_id = %s",
        (job_id,),
    )
    make_runs(job_id, *CONNECTOR, status="COMPLETED", requested_at="2026-09-17T09:00:00+00:00")
    db.commit()

    assert _at(client.get(f"/jobs/{job_id}").json()["finished_at"]) == _at(
        "2026-09-17T10:30:00+00:00"
    )


def test_a_job_without_runs_has_no_start(db, client, make_job) -> None:
    job_id = make_job("고객 지원 지식베이스 동기화", status="DRAFT")
    db.commit()

    body = client.get(f"/jobs/{job_id}").json()

    assert (body["started_at"], body["finished_at"]) == (None, None)


def test_the_destination_comes_without_the_secret(db, client, make_job, make_connection) -> None:
    """목적지 사본은 config 를 그대로 내고 비밀번호는 내지 않는다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_connection(job_id, nm="상담 NAS")
    dest = make_connection(
        job_id,
        nm="지식 DB",
        connection_type="postgres",
        config={"host": "knowledge-db.internal", "port": 5432, "database": "support_knowledge"},
        direction_type="destination",
    )
    db.commit()

    response = client.get(f"/jobs/{job_id}")

    assert response.json()["destination"] == {
        "job_connection_id": dest,
        "connection_nm": "지식 DB",
        "connection_type": "postgres",
        "config": {"host": "knowledge-db.internal", "port": 5432, "database": "support_knowledge"},
    }
    assert "비밀번호" not in response.text


def test_a_job_without_a_destination_says_null(db, client, make_job, make_connection) -> None:
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_connection(job_id, nm="상담 NAS")
    db.commit()

    assert client.get(f"/jobs/{job_id}").json()["destination"] is None


# ── GET /jobs/{job_id}/details ───────────────────────────────────────


def _cells(client: TestClient, job_id: int) -> dict[str, dict]:
    return {s["id"]: s for s in client.get(f"/jobs/{job_id}/details").json()["stages"]}


def test_a_settled_stage_ends_at_its_last_completion(db, client, make_job, make_runs) -> None:
    """모든 run 이 끝난 단계는 첫 요청부터 마지막 완료까지가 경과 시간이다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        requested_at="2026-09-17T09:00:00+00:00",
        completed_at="2026-09-17T09:01:00+00:00",
    )
    make_runs(
        job_id,
        *CONNECTOR,
        status="FAILED",
        requested_at="2026-09-17T09:00:30+00:00",
        completed_at="2026-09-17T09:02:10+00:00",
    )
    db.commit()

    ingest = _cells(client, job_id)["ingest"]

    assert _at(ingest["started_at"]) == _at("2026-09-17T09:00:00+00:00")
    assert _at(ingest["finished_at"]) == _at("2026-09-17T09:02:10+00:00")
    assert ingest["elapsed_seconds"] == 130


def test_a_stage_with_an_open_run_runs_until_now(db, client, make_job, make_runs) -> None:
    """열린 run 이 있으면 종료 시각은 조회 시각이고 경과 시간이 계속 늘어난다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        requested_at="2026-09-17T09:00:00+00:00",
        completed_at="2026-09-17T09:01:00+00:00",
    )
    make_runs(job_id, *CONNECTOR, status="RUNNING", requested_at="2026-09-17T09:00:10+00:00")
    db.commit()

    ingest = _cells(client, job_id)["ingest"]

    assert _at(ingest["finished_at"]) > _at("2026-09-17T09:01:00+00:00"), "열린 run 을 무시했다"
    assert ingest["elapsed_seconds"] > 60


def test_a_stage_without_runs_has_no_times(db, client, make_job, make_runs) -> None:
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *CONNECTOR, status="REGISTERED")
    db.commit()

    for cell in _cells(client, job_id).values():
        assert (cell["started_at"], cell["finished_at"], cell["elapsed_seconds"]) == (
            None,
            None,
            None,
        ), f"{cell['id']} 칸에 시간이 생겼다"


def test_the_package_cell_spans_bundling_and_publishing(db, client, make_job, make_runs) -> None:
    """패키징 칸은 봉인 run 생성부터 발행 종료까지다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *BUNDLING,
        status="COMPLETED",
        run_type="n-file",
        created_at="2026-09-17T10:00:00+00:00",
        requested_at="2026-09-17T10:00:05+00:00",
        completed_at="2026-09-17T10:00:20+00:00",
    )
    make_runs(
        job_id,
        *PUBLISHING,
        status="COMPLETED",
        run_type="n-file",
        created_at="2026-09-17T10:00:20+00:00",
        requested_at="2026-09-17T10:00:30+00:00",
        completed_at="2026-09-17T10:01:00+00:00",
    )
    db.commit()

    package = _cells(client, job_id)["package"]

    assert _at(package["started_at"]) == _at("2026-09-17T10:00:00+00:00")
    assert _at(package["finished_at"]) == _at("2026-09-17T10:01:00+00:00")
    assert package["elapsed_seconds"] == 60


def _hold(db, job_id: int, held_at: str, module: tuple[str, str] | None = None) -> None:
    db.execute(
        "INSERT INTO ardp.orc_job_hold (job_id, module_id, held_at)"
        " SELECT %s, (SELECT m.module_id FROM ardp.orc_component_module m"
        "               JOIN ardp.orc_component c ON c.component_id = m.component_id"
        "              WHERE c.component_nm = %s AND m.module_nm = %s), %s",
        (job_id, *(module or (None, None)), held_at),
    )


def test_a_later_stage_starts_when_its_run_is_created(db, client, make_job, make_runs) -> None:
    """2단계부터는 run 생성 시각이 시작이다. 요청 대기 시간도 단계 시간에 들어간다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *EXTRACTOR,
        status="COMPLETED",
        created_at="2026-09-17T09:00:00+00:00",
        requested_at="2026-09-17T09:05:00+00:00",
        completed_at="2026-09-17T09:06:00+00:00",
    )
    db.commit()

    extract = _cells(client, job_id)["extract"]

    assert _at(extract["started_at"]) == _at("2026-09-17T09:00:00+00:00")
    assert extract["elapsed_seconds"] == 360


def test_a_held_stage_stops_at_the_hold(db, client, make_job, make_runs) -> None:
    """보류로 요청이 멈춘 단계는 보류 시각에서 멈춘다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *EXTRACTOR,
        status="COMPLETED",
        created_at="2026-09-17T09:00:00+00:00",
        completed_at="2026-09-17T09:10:00+00:00",
    )
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", created_at="2026-09-17T09:00:05+00:00")
    _hold(db, job_id, "2026-09-17T09:30:00+00:00", EXTRACTOR)
    db.commit()

    extract = _cells(client, job_id)["extract"]

    assert _at(extract["finished_at"]) == _at("2026-09-17T09:30:00+00:00")
    assert extract["elapsed_seconds"] == 1800


def test_a_job_hold_stops_every_waiting_stage(db, client, make_job, make_runs) -> None:
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *SEMANTIC, status="REQUESTED", created_at="2026-09-17T09:00:00+00:00")
    _hold(db, job_id, "2026-09-17T09:20:00+00:00")
    db.commit()

    assert _cells(client, job_id)["semantic"]["elapsed_seconds"] == 1200


def test_a_held_stage_with_a_running_run_keeps_going(db, client, make_job, make_runs) -> None:
    """보류는 이미 보낸 run 을 세우지 않는다. 처리 중인 run 이 있으면 조회 시각까지다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *EXTRACTOR,
        status="RUNNING",
        created_at="2026-09-17T09:00:00+00:00",
        requested_at="2026-09-17T09:00:10+00:00",
    )
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", created_at="2026-09-17T09:00:05+00:00")
    _hold(db, job_id, "2026-09-17T09:30:00+00:00", EXTRACTOR)
    db.commit()

    extract = _cells(client, job_id)["extract"]

    assert _at(extract["finished_at"]) > _at("2026-09-17T09:30:00+00:00"), "보류 시각에서 멈췄다"


def test_a_standby_stage_stops_at_its_last_completion(db, client, make_job, make_runs) -> None:
    """검수 대기만 남은 단계는 사람의 승인을 기다리는 중이라 시간이 늘지 않는다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(
        job_id,
        *RELATION,
        status="STANDBY",
        run_type="n-file",
        created_at="2026-09-17T09:00:00+00:00",
    )
    db.commit()

    relation = _cells(client, job_id)["relation"]

    assert _at(relation["finished_at"]) == _at("2026-09-17T09:00:00+00:00")
    assert relation["elapsed_seconds"] == 0


# ── GET /jobs/{job_id}/outputs ───────────────────────────────────────


def _row(client: TestClient, job_id: int, **params) -> dict:
    return client.get(f"/jobs/{job_id}/outputs", params=params).json()


def _statuses(item: dict) -> list[str | None]:
    return [s["status"] for s in item["stages"]]


def test_a_file_follows_its_edges_to_the_end(
    db, client, make_job, make_runs, make_connection, link
) -> None:
    """수집 run 한 건이 한 줄이고, 간선을 따라 다섯 칸의 상태가 채워진다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    nas = make_connection(job_id, nm="상담 NAS")
    root = make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        job_connection_id=nas,
        input_uri="/support/guides/a.pdf",
        input_name="서비스 이용 가이드.pdf",
        requested_at="2026-09-17T09:00:00+00:00",
        completed_at="2026-09-17T09:00:04+00:00",
    )
    ext = make_runs(job_id, *EXTRACTOR, status="COMPLETED")
    sem = make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    rel = make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")
    bun = make_runs(job_id, *BUNDLING, status="COMPLETED", run_type="n-file")
    pub = make_runs(job_id, *PUBLISHING, status="RUNNING", run_type="n-file")
    for parent, child in [(root, ext), (ext, sem), (sem, rel), (rel, bun), (bun, pub)]:
        link(job_id, parent, child)
    db.commit()

    body = _row(client, job_id)

    assert body["total"] == 1
    item = body["items"][0]
    assert item["run_id"] == root
    assert item["input_name"] == "서비스 이용 가이드.pdf"
    assert item["connection_nm"] == "상담 NAS"
    assert [s["id"] for s in item["stages"]] == [
        "ingest",
        "extract",
        "semantic",
        "relation",
        "package",
    ]
    assert [s["run_id"] for s in item["stages"]] == [root, ext, sem, rel, pub], (
        "package 칸은 발행 run 을 가리켜야 한다"
    )
    assert _statuses(item) == ["COMPLETED", "COMPLETED", "COMPLETED", "COMPLETED", "RUNNING"]
    assert item["stages"][0]["elapsed_seconds"] == 4


def test_stages_after_a_failure_are_null(db, client, make_job, make_runs, link) -> None:
    """실패한 단계 뒤로는 간선이 없으므로 상태가 없다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    root = make_runs(job_id, *CONNECTOR, status="COMPLETED")
    ext = make_runs(job_id, *EXTRACTOR, status="FAILED")
    link(job_id, root, ext)
    db.commit()

    item = _row(client, job_id)["items"][0]

    assert _statuses(item) == ["COMPLETED", "FAILED", None, None, None]
    assert item["stages"][2] == {
        "id": "semantic",
        "status": None,
        "run_id": None,
        "started_at": None,
        "finished_at": None,
        "elapsed_seconds": None,
    }


def test_a_barrier_run_is_shared_by_its_files(db, client, make_job, make_runs, link) -> None:
    """n-file run 하나를 여러 파일이 공유한다. 각 줄에 같은 run 이 나온다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    roots = [make_runs(job_id, *CONNECTOR, status="COMPLETED") for _ in range(2)]
    exts = [make_runs(job_id, *EXTRACTOR, status="COMPLETED") for _ in range(2)]
    sem = make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    for root, ext in zip(roots, exts, strict=True):
        link(job_id, root, ext)
        link(job_id, ext, sem)
    db.commit()

    items = _row(client, job_id)["items"]

    assert [i["stages"][2]["run_id"] for i in items] == [sem, sem]


def test_a_stage_shows_its_latest_attempt(db, client, make_job, make_runs, link) -> None:
    """간선이 옛 시도를 가리켜도 상태는 그 run 의 최신 시도다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    root = make_runs(job_id, *CONNECTOR, status="COMPLETED")
    ext = make_runs(job_id, *EXTRACTOR, status="FAILED", attempt_seq=1)
    make_runs(job_id, *EXTRACTOR, status="RUNNING", attempt_seq=2, run_id=ext)
    link(job_id, root, ext)
    db.commit()

    assert _statuses(_row(client, job_id)["items"][0])[1] == "RUNNING"


def test_a_registered_file_has_no_times(db, client, make_job, make_runs) -> None:
    """아직 보내지 않은 run 은 상태만 있고 시간은 없다."""
    job_id = make_job("고객 지원 지식베이스 동기화", status="DRAFT")
    make_runs(job_id, *CONNECTOR, status="REGISTERED")
    db.commit()

    ingest = _row(client, job_id)["items"][0]["stages"][0]

    assert ingest["status"] == "REGISTERED"
    assert (ingest["started_at"], ingest["finished_at"], ingest["elapsed_seconds"]) == (
        None,
        None,
        None,
    )


def test_an_open_stage_runs_until_now(db, client, make_job, make_runs) -> None:
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *CONNECTOR, status="RUNNING", requested_at="2026-09-17T09:00:00+00:00")
    db.commit()

    ingest = _row(client, job_id)["items"][0]["stages"][0]

    assert ingest["finished_at"] is not None
    assert ingest["elapsed_seconds"] > 0


def test_the_name_falls_back_to_the_last_segment(db, client, make_job, make_runs) -> None:
    """013 이전에 등록된 run 은 이름이 없어 경로의 마지막 조각을 쓴다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", input_uri="/products/manuals/제품 매뉴얼.pdf")
    db.commit()

    assert _row(client, job_id)["items"][0]["input_name"] == "제품 매뉴얼.pdf"


def test_outputs_search_by_name_and_page(db, client, make_job, make_runs) -> None:
    """`q` 는 이름 부분일치이고 `total` 은 검색 뒤의 건수다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    for i in range(7):
        make_runs(job_id, *CONNECTOR, status="COMPLETED", input_name=f"가이드 {i}.pdf")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", input_name="고객 지원 FAQ.csv")
    db.commit()

    page1 = _row(client, job_id, page=1, size=5)
    page2 = _row(client, job_id, page=2, size=5)
    found = _row(client, job_id, q="faq")

    assert (page1["total"], len(page1["items"]), page1["total_pages"]) == (8, 5, 2)
    assert len(page2["items"]) == 3
    assert {i["run_id"] for i in page1["items"]}.isdisjoint(i["run_id"] for i in page2["items"])
    assert [i["input_name"] for i in found["items"]] == ["고객 지원 FAQ.csv"]
    assert found["total"] == 1


def test_a_page_past_the_end_still_reports_the_total(db, client, make_job, make_runs) -> None:
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    db.commit()

    body = _row(client, job_id, page=9, size=5)

    assert (body["items"], body["total"], body["page"]) == ([], 3, 9)


def test_only_first_stage_runs_are_rows(db, client, make_job, make_runs) -> None:
    """간선이 없는 뒤 단계 run 은 줄이 되지 않는다."""
    job_id = make_job("고객 지원 지식베이스 동기화")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=5)
    db.commit()

    assert _row(client, job_id)["total"] == 2


def test_outputs_of_an_unknown_job_is_404(db, client) -> None:
    assert client.get("/jobs/999999/outputs").status_code == 404
