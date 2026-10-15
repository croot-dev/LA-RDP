"""`GET /jobs/{job_id}/errors` — Job 의 실패 run 과 그 실패 사유."""

from __future__ import annotations

import pytest
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소가 자기 연결을 열므로 씨앗을 커밋해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


@pytest.fixture()
def link(db):
    """부모 run 의 1번 시도에서 자식 run 의 시도 하나로 간선을 놓는다."""

    def _link(job_id: int, parent: str, child: str, child_attempt_seq: int = 1) -> None:
        db.execute(
            "INSERT INTO ardp.orc_run_edge"
            " (job_id, parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq,"
            "  input_uri)"
            " VALUES (%s, %s, 1, %s, %s, %s)",
            (job_id, parent, child, child_attempt_seq, f"s3://ardp/job/{job_id}/{parent}"),
        )

    return _link


def _error(code: str, message: str) -> str:
    """컴포넌트가 계약대로 보내는 실패 `status_msg`."""
    return f'{{"error_code": "{code}", "error": "{message}"}}'


def test_an_ingest_failure_shows_its_own_file_and_error(db, client, make_job, make_runs) -> None:
    """수집 run 이 실패하면 자기 파일명과 `error` 값을 낸다."""
    job_id = make_job("실패 조회")
    run_id = make_runs(
        job_id,
        *CONNECTOR,
        status="FAILED",
        input_name="XCAL5.docx",
        status_msg=_error("source_not_found", "원천에 없다"),
        completed_at="2026-10-07T09:00:00+00:00",
    )
    db.commit()

    body = client.get(f"/jobs/{job_id}/errors").json()

    assert body["items"] == [
        {
            "run_id": run_id,
            "stage_id": "ingest",
            "retry_count": 0,
            "file_name": "XCAL5.docx",
            "error_msg": "원천에 없다",
            "completed_at": "2026-10-07T09:00:00Z",
        }
    ]
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["size"] == 10
    assert body["total_pages"] == 1


def test_a_later_stage_finds_the_file_name_through_edges(
    db, client, make_job, make_runs, link
) -> None:
    """extract 실패의 파일명은 간선을 거슬러 만난 수집 run 의 이름이다."""
    job_id = make_job("실패 조회")
    ingest = make_runs(job_id, *CONNECTOR, status="COMPLETED", input_name="보고서.pdf")
    extract = make_runs(job_id, *EXTRACTOR, status="FAILED", status_msg=_error("x", "못 읽음"))
    link(job_id, ingest, extract)
    db.commit()

    (row,) = client.get(f"/jobs/{job_id}/errors").json()["items"]

    assert row["stage_id"] == "extract"
    assert row["file_name"] == "보고서.pdf"


def test_the_file_name_falls_back_to_the_last_segment_of_input_uri(
    db, client, make_job, make_runs
) -> None:
    """`input_name` 이 없으면 `input_uri` 의 마지막 조각이다."""
    job_id = make_job("실패 조회")
    make_runs(job_id, *CONNECTOR, status="FAILED", input_uri="ftp://src/upload/약관.pdf")
    db.commit()

    (row,) = client.get(f"/jobs/{job_id}/errors").json()["items"]

    assert row["file_name"] == "약관.pdf"


def test_a_run_with_several_source_files_has_an_empty_file_name(
    db, client, make_job, make_runs, link
) -> None:
    """수집 run 이 여럿으로 거슬러 올라가면 파일 하나를 고를 수 없어 `""` 이다."""
    job_id = make_job("실패 조회")
    semantic = make_runs(job_id, *SEMANTIC, status="FAILED", run_type="n-file")
    for name in ("a.pdf", "b.pdf"):
        ingest = make_runs(job_id, *CONNECTOR, status="COMPLETED", input_name=name)
        extract = make_runs(job_id, *EXTRACTOR, status="COMPLETED")
        link(job_id, ingest, extract)
        link(job_id, extract, semantic)
    db.commit()

    (row,) = client.get(f"/jobs/{job_id}/errors").json()["items"]

    assert row["stage_id"] == "semantic"
    assert row["file_name"] == ""


def test_an_n_file_run_with_one_source_file_has_that_name(
    db, client, make_job, make_runs, link
) -> None:
    """n-file 단계라도 실제로 받은 파일이 하나면 그 이름이다."""
    job_id = make_job("실패 조회")
    ingest = make_runs(job_id, *CONNECTOR, status="COMPLETED", input_name="매뉴얼.pdf")
    extract = make_runs(job_id, *EXTRACTOR, status="COMPLETED")
    semantic = make_runs(job_id, *SEMANTIC, status="FAILED", run_type="n-file")
    link(job_id, ingest, extract)
    link(job_id, extract, semantic)
    db.commit()

    (row,) = client.get(f"/jobs/{job_id}/errors").json()["items"]

    assert row["file_name"] == "매뉴얼.pdf"


def test_only_runs_whose_latest_attempt_failed_are_listed(
    db, client, make_job, make_runs, link
) -> None:
    """재시도 끝에 성공한 run 은 빠지고, 계속 실패한 run 은 마지막 시도의 사유를 낸다."""
    job_id = make_job("실패 조회")
    ingest = make_runs(job_id, *CONNECTOR, status="COMPLETED", input_name="a.pdf")

    recovered = make_runs(job_id, *EXTRACTOR, status="FAILED", status_msg=_error("x", "일시"))
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", run_id=recovered, attempt_seq=2)

    stuck = make_runs(job_id, *EXTRACTOR, status="FAILED", status_msg=_error("x", "1차"))
    make_runs(
        job_id,
        *EXTRACTOR,
        status="FAILED",
        run_id=stuck,
        attempt_seq=2,
        status_msg=_error("x", "2차"),
    )
    make_runs(
        job_id,
        *EXTRACTOR,
        status="FAILED",
        run_id=stuck,
        attempt_seq=3,
        status_msg=_error("x", "3차"),
    )
    for attempt_seq in (1, 2, 3):
        link(job_id, ingest, stuck, attempt_seq)
    db.commit()

    (row,) = client.get(f"/jobs/{job_id}/errors").json()["items"]

    assert row["run_id"] == stuck
    assert row["retry_count"] == 2
    assert row["error_msg"] == "3차"
    assert row["file_name"] == "a.pdf"


@pytest.mark.parametrize(
    ("status_msg", "expected"),
    [
        ('{"error_code": "x", "error": "사유"}', "사유"),
        ('{"error_code": "timeout"}', '{"error_code": "timeout"}'),
        ("30분 동안 콜백 없음", "30분 동안 콜백 없음"),
        ("{'error': 'repr 로 저장된 dict'}", "{'error': 'repr 로 저장된 dict'}"),
        (None, ""),
    ],
)
def test_error_msg_is_the_error_key_or_the_raw_text(
    db, client, make_job, make_runs, status_msg, expected
) -> None:
    """`error` 키가 있는 JSON 이면 그 값, 아니면 `status_msg` 원문이다.

    오케스트레이터가 직접 쓴 실패(콜백 없음 등)는 평문이다. 그것도 실패이므로 뺀다면
    화면에서 사라진다.
    """
    job_id = make_job("실패 조회")
    make_runs(job_id, *CONNECTOR, status="FAILED", status_msg=status_msg)
    db.commit()

    (row,) = client.get(f"/jobs/{job_id}/errors").json()["items"]

    assert row["error_msg"] == expected


def test_stage_id_narrows_to_one_or_several_stages(db, client, make_job, make_runs, link) -> None:
    """`stage_id` 는 하나 또는 콤마로 여럿. 없으면 전체 단계다."""
    job_id = make_job("실패 조회")
    make_runs(job_id, *CONNECTOR, status="FAILED")
    make_runs(job_id, *EXTRACTOR, status="FAILED")
    make_runs(job_id, *SEMANTIC, status="FAILED", run_type="n-file")
    db.commit()

    def stages(query: str) -> list[str]:
        items = client.get(f"/jobs/{job_id}/errors{query}").json()["items"]
        return sorted(row["stage_id"] for row in items)

    assert stages("") == ["extract", "ingest", "semantic"]
    assert stages("?stage_id=extract") == ["extract"]
    assert stages("?stage_id=ingest,extract") == ["extract", "ingest"]


def test_an_unknown_stage_id_is_refused(db, client, make_job) -> None:
    """모르는 단계는 422 다. 빈 목록으로 내면 오타가 「실패 없음」으로 보인다."""
    job_id = make_job("실패 조회")
    db.commit()

    response = client.get(f"/jobs/{job_id}/errors?stage_id=ingest,parse")

    assert response.status_code == 422
    assert response.json() == {"ok": False, "error": "모르는 stage_id: 'parse'"}


def test_file_name_is_a_case_insensitive_partial_match(db, client, make_job, make_runs) -> None:
    """`file_name` 은 부분 일치이고 대소문자를 안 가린다. `%` · `_` 는 글자 그대로다."""
    job_id = make_job("실패 조회")
    make_runs(job_id, *CONNECTOR, status="FAILED", input_name="Report_2026.PDF")
    make_runs(job_id, *CONNECTOR, status="FAILED", input_name="Report-2026.pdf")
    make_runs(job_id, *CONNECTOR, status="FAILED", input_name="manual.hwp")
    db.commit()

    def names(query: str) -> list[str]:
        items = client.get(f"/jobs/{job_id}/errors?file_name={query}").json()["items"]
        return sorted(row["file_name"] for row in items)

    assert names("pdf") == ["Report-2026.pdf", "Report_2026.PDF"]
    assert names("report_") == ["Report_2026.PDF"]
    assert names("%25") == []


def test_items_are_ordered_by_completed_at_ascending_and_paged(
    db, client, make_job, make_runs
) -> None:
    """오래된 실패가 먼저다. 쪽을 넘겨도 `total` 은 전체 건수다."""
    job_id = make_job("실패 조회")
    for name, at in [("c", "09:03"), ("a", "09:01"), ("b", "09:02")]:
        make_runs(
            job_id,
            *CONNECTOR,
            status="FAILED",
            input_name=name,
            completed_at=f"2026-10-07T{at}:00+00:00",
        )
    db.commit()

    first = client.get(f"/jobs/{job_id}/errors?size=2").json()
    second = client.get(f"/jobs/{job_id}/errors?size=2&page=2").json()
    beyond = client.get(f"/jobs/{job_id}/errors?size=2&page=3").json()

    assert [row["file_name"] for row in first["items"]] == ["a", "b"]
    assert [row["file_name"] for row in second["items"]] == ["c"]
    assert first["total"] == second["total"] == beyond["total"] == 3
    assert first["total_pages"] == 2
    assert beyond["items"] == []


def test_a_job_without_failures_has_an_empty_list(db, client, make_job, make_runs) -> None:
    """실패가 없으면 빈 목록과 200 이다."""
    job_id = make_job("실패 조회")
    make_runs(job_id, *CONNECTOR, status="COMPLETED")
    db.commit()

    body = client.get(f"/jobs/{job_id}/errors").json()

    assert body["items"] == []
    assert body["total"] == 0


def test_an_unknown_job_is_404(client) -> None:
    response = client.get("/jobs/999999/errors")

    assert response.status_code == 404
    assert response.json() == {"ok": False, "error": "존재하지 않는 job 입니다"}


def test_run_id_is_exact_scoped_to_job_and_combined_with_other_filters(
    db, client, make_job, make_runs
) -> None:
    job_id = make_job("Run 필터")
    other_job = make_job("다른 Job")
    target = make_runs(job_id, *CONNECTOR, status="FAILED", input_name="report.pdf")
    make_runs(job_id, *CONNECTOR, status="FAILED", input_name="report.pdf")
    foreign = make_runs(other_job, *CONNECTOR, status="FAILED")
    db.commit()

    def read(**filters):
        response = client.get(f"/jobs/{job_id}/errors", params=filters)
        assert response.status_code == 200
        return response.json()

    result = read(run_id=target, stage_id="ingest", file_name="REPORT")
    assert [row["run_id"] for row in result["items"]] == [target]
    assert result["total"] == result["total_pages"] == 1
    for filters in [
        {"run_id": target[:-1]},
        {"run_id": foreign},
        {"run_id": target, "stage_id": "extract"},
        {"run_id": target, "file_name": "missing"},
    ]:
        assert read(**filters)["items"] == []
        assert read(**filters)["total"] == 0
    beyond = read(run_id=target, page=2, size=1)
    assert beyond["items"] == []
    assert beyond["total"] == beyond["total_pages"] == 1


def test_run_filter_still_excludes_a_successful_latest_attempt(
    db, client, make_job, make_runs
) -> None:
    job_id = make_job("복구된 Run")
    run_id = make_runs(job_id, *CONNECTOR, status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", run_id=run_id, attempt_seq=2)
    db.commit()
    body = client.get(f"/jobs/{job_id}/errors", params={"run_id": run_id}).json()
    assert body["items"] == []
    assert body["total"] == 0
