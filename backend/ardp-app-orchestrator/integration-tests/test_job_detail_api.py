"""Job 상세 화면의 세 판 — 라우트 셋.

계산 규칙은 `test_job_progress.py` 가 덮는다. 여기서 보는 것은 그 위에 얹힌
응답 모양과 단계 범위, 페이지다.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소가 자기 연결을 여므로 씨앗을 «커밋»해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


def test_the_pipeline_of_one_stage_is_the_details_cell(db, client, make_job, make_runs) -> None:
    """단계 한 칸의 상태별 run 수. `/details` 의 같은 칸과 값이 같아야 한다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=8)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/pipeline").json()

    assert body["job_id"] == job_id
    assert body["stage_id"] == "ingest"
    #: 8 완료 + 2 실패 = 10/10 이고 성공이 있으므로 `DONE` 이다. 실패 수는 `counts` 가 낸다.
    assert body["status"] == "DONE"
    assert body["percent"] == 100
    assert body["counts"] == {
        "total": 10,
        "registered": 0,
        "requested": 0,
        "running": 0,
        "completed": 8,
        "failed": 2,
        "aborted": 0,
    }

    cell = next(
        s for s in client.get(f"/jobs/{job_id}/details").json()["stages"] if s["id"] == "ingest"
    )
    assert body["counts"] == cell["counts"]
    assert body["status"] == cell["status"]
    assert body["percent"] == cell["percent"]


def test_a_stage_without_runs_says_total_is_null(db, client, make_job, make_runs) -> None:
    """run 이 하나도 없으면 `total` 은 `null` 이다.

    0 으로 내면 화면이 0% 로 그리고, 사람은 「돌았는데 하나도 안 됐다」로 읽는다.
    「없다」와 「0건이다」는 다른 사건이다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/semantic/pipeline").json()

    assert body["status"] == "DRAFT"
    assert body["percent"] == 0
    assert body["counts"]["total"] is None
    assert body["counts"]["completed"] == 0


def test_an_unknown_stage_id_is_404(db, client, make_job) -> None:
    """모르는 칸 이름은 404 다. 빈 값을 주면 오타가 조용히 0 으로 보인다."""
    job_id = make_job("고객 상담 데이터 분석")
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/ardp-connector_main/pipeline").status_code == 404
    assert client.get(f"/jobs/{job_id}/steps/collect/pipeline").status_code == 404


def test_an_unknown_job_is_404(db, client) -> None:
    assert client.get("/jobs/999999/steps/ingest/pipeline").status_code == 404


def test_connections_count_the_first_stage_runs(
    db, client, make_job, make_runs, make_connection
) -> None:
    """커넥션별 수집 결과. 1단계 run 을 `job_connection_id` 로 접는다."""
    job_id = make_job("고객 상담 데이터 분석")
    nas = make_connection(
        job_id,
        nm="상담 NAS",
        connection_type="ftp",
        config={"host": "nas.company.internal", "port": 21, "base_path": "/ardp"},
    )
    voc = make_connection(
        job_id,
        nm="VOC PostgreSQL",
        connection_type="postgres",
        config={"host": "10.240.1.10", "port": 5432, "database": "voc"},
    )
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=7, job_connection_id=nas)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2, job_connection_id=nas)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=4, job_connection_id=voc)
    db.commit()

    items = client.get(f"/jobs/{job_id}/connections").json()["items"]

    assert items == [
        {
            "job_connection_id": nas,
            "connection_nm": "상담 NAS",
            "connection_type": "ftp",
            "config": {"host": "nas.company.internal", "port": 21, "base_path": "/ardp"},
            "total": 9,
            "completed": 7,
            "failed": 2,
            "aborted": 0,
        },
        {
            "job_connection_id": voc,
            "connection_nm": "VOC PostgreSQL",
            "connection_type": "postgres",
            "config": {"host": "10.240.1.10", "port": 5432, "database": "voc"},
            "total": 4,
            "completed": 4,
            "failed": 0,
            "aborted": 0,
        },
    ]


def test_connections_never_carry_the_secret(db, client, make_job, make_connection) -> None:
    """비밀번호는 평문으로 저장돼 있다. 브라우저로 나가면 안 된다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_connection(job_id, nm="상담 NAS")
    db.commit()

    assert "비밀번호" not in client.get(f"/jobs/{job_id}/connections").text
    assert "secret" not in client.get(f"/jobs/{job_id}/connections").text


def test_connections_leave_out_the_destination(db, client, make_job, make_connection) -> None:
    """목적지 사본은 이 카드가 아니다. 원천만 낸다."""
    job_id = make_job("고객 상담 데이터 분석")
    source = make_connection(job_id, nm="상담 NAS", direction_type="source")
    make_connection(job_id, nm="배포 FTP", direction_type="destination")
    db.commit()

    items = client.get(f"/jobs/{job_id}/connections").json()["items"]

    assert [i["job_connection_id"] for i in items] == [source]


def test_a_connection_without_runs_is_all_zero(db, client, make_job, make_connection) -> None:
    """아직 안 돈 커넥션도 행으로 나온다. 빠지면 화면에서 사라진다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_connection(job_id, nm="상담 NAS")
    db.commit()

    item = client.get(f"/jobs/{job_id}/connections").json()["items"][0]

    assert (item["total"], item["completed"], item["failed"], item["aborted"]) == (0, 0, 0, 0)


def test_connections_of_an_unknown_job_is_404(db, client) -> None:
    assert client.get("/jobs/999999/connections").status_code == 404


def test_outputs_read_the_size_from_the_status_msg(db, client, make_job, make_runs) -> None:
    """산출물 한 줄. 크기는 커넥터가 콜백에 실어 준 값을 읽는다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        input_uri="/archive/2026/07/2146252.pdf",
        output_uri="s3://ardp/job/1/3/x/2146252.pdf",
        status_msg='{"size_bytes": 11310, "source_hash": "sha256:abc"}',
        completed_at="2026-07-28T21:41:58+09:00",
    )
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()

    assert body["total"] == 1
    assert body["page"] == 1
    item = body["items"][0]
    assert item["name"] == "2146252.pdf"
    assert item["input_uri"] == "/archive/2026/07/2146252.pdf"
    assert item["output_uri"] == "s3://ardp/job/1/3/x/2146252.pdf"
    assert item["status"] == "COMPLETED"
    assert item["size_text"] == "11 KB"
    assert item["attempt_seq"] == 1
    assert datetime.fromisoformat(item["completed_at"]) == datetime.fromisoformat(
        "2026-07-28T21:41:58+09:00"
    )


def test_a_plain_status_msg_leaves_the_size_null(db, client, make_job, make_runs) -> None:
    """`status_msg` 는 `text` 이고 JSON 이라는 보장이 없다.

    `COMPLETED` 여도 `status_msg` 가 평문이거나(사유 메시지가 남은 경로) `repr()` 이
    씌워진 작은따옴표 모양일 수 있다. SQL 에서 `::jsonb` 로 캐스팅하면 그 한 줄이
    조회 전체를 500 으로 만든다. 못 읽으면 `null` 이다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        status_msg="컴포넌트가 실패를 알림 (사유 없음)",
    )
    make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        status_msg="{'size_bytes': 11310}",
    )
    db.commit()

    items = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()["items"]

    assert [i["size_text"] for i in items] == [None, None]


def test_outputs_carry_every_status_unless_narrowed(db, client, make_job, make_runs) -> None:
    """기본은 전체 상태다. `status` 를 주면 그 상태만 내고 `total` 도 그 수다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=1)
    make_runs(job_id, *CONNECTOR, status="ABORTED", count=2)
    db.commit()

    every = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()
    done = client.get(f"/jobs/{job_id}/steps/ingest/outputs?status=COMPLETED").json()

    assert every["total"] == 6
    assert done["total"] == 3
    assert [i["status"] for i in done["items"]] == ["COMPLETED", "COMPLETED", "COMPLETED"]


def test_outputs_filter_after_picking_the_latest_attempt(db, client, make_job, make_runs) -> None:
    """거르는 자리는 `DISTINCT ON` «뒤»다.

    시도 1 이 `COMPLETED` 로 끝나고 시도 2 가 지금 `RUNNING` 이면(재발행 직후 실제로
    일어나는 모양), 그 run 의 «최신 시도»는 `RUNNING` 이라 `status=COMPLETED` 로 거르면
    목록에 없어야 한다.
    `latest` CTE «안»에서 걸렀다면 「COMPLETED 한 시도 중 가장 늦은 것」이 되어
    시도 1 이 다시 보인다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    rid = make_runs(job_id, *CONNECTOR, status="COMPLETED", attempt_seq=1)
    make_runs(job_id, *CONNECTOR, status="RUNNING", attempt_seq=2, run_id=rid)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs?status=COMPLETED").json()

    assert body["total"] == 0
    assert body["items"] == []


def test_outputs_stay_inside_the_stage(db, client, make_job, make_runs) -> None:
    """다른 단계의 run 이 섞이지 않는다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=5)
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()["total"] == 2
    assert client.get(f"/jobs/{job_id}/steps/extract/outputs").json()["total"] == 5


def test_a_cell_of_two_modules_carries_both(db, client, make_job, make_runs) -> None:
    """`package` 한 칸은 봉인과 발행 둘이다. 둘 다 나온다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, "ardp-packager", "bundling", status="COMPLETED", run_type="n-file")
    make_runs(job_id, "ardp-packager", "publishing", status="COMPLETED", run_type="n-file")
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/package/outputs").json()["total"] == 2


def test_outputs_show_only_the_latest_attempt(db, client, make_job, make_runs) -> None:
    """한 run 의 시도가 여럿이어도 한 줄이다. 시도 이력은 `/runs/{run_id}` 가 낸다."""
    job_id = make_job("고객 상담 데이터 분석")
    rid = make_runs(job_id, *CONNECTOR, status="FAILED", attempt_seq=1)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", attempt_seq=2, run_id=rid)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()

    assert body["total"] == 1
    assert body["items"][0]["attempt_seq"] == 2
    assert body["items"][0]["status"] == "COMPLETED"


def test_outputs_filter_by_name_and_page(db, client, make_job, make_runs) -> None:
    """`q` 는 이름 부분일치, `total` 은 «거른 뒤»의 건수다."""
    job_id = make_job("고객 상담 데이터 분석")
    for i in range(1, 8):
        make_runs(job_id, *CONNECTOR, status="COMPLETED", input_uri=f"/archive/2146{250 + i}.pdf")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", input_uri="voc.consult_log")
    db.commit()

    page1 = client.get(f"/jobs/{job_id}/steps/ingest/outputs?page=1&size=5").json()
    assert page1["total"] == 8
    assert len(page1["items"]) == 5

    page2 = client.get(f"/jobs/{job_id}/steps/ingest/outputs?page=2&size=5").json()
    assert len(page2["items"]) == 3

    found = client.get(f"/jobs/{job_id}/steps/ingest/outputs?q=consult").json()
    assert found["total"] == 1
    #: 원천 «안»의 경로라 슬래시가 없다. 마지막 세그먼트가 통째로 이름이 된다.
    assert found["items"][0]["name"] == "voc.consult_log"


def test_a_page_past_the_end_still_reports_the_total(db, client, make_job, make_runs) -> None:
    """범위를 넘은 쪽도 `total` 은 실제 건수다.

    건수를 행에서 읽으므로 빈 쪽에서는 셀 것이 없다. 그때 0 을 내면 화면의 페이지가
    통째로 사라지고, 사람은 앞 쪽으로 돌아갈 길을 잃는다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=8)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs?page=9&size=5").json()

    assert body["items"] == []
    assert body["total"] == 8
    assert body["page"] == 9


def test_outputs_of_an_unknown_stage_is_404(db, client, make_job) -> None:
    job_id = make_job("고객 상담 데이터 분석")
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/collect/outputs").status_code == 404
    assert client.get("/jobs/999999/steps/ingest/outputs").status_code == 404


def test_outputs_carry_the_same_page_envelope(db, client, make_job, make_runs) -> None:
    """`outputs` 도 같은 다섯 필드를 낸다. `total_pages` 만 빠져 있었다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=12)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs", params={"page": 2, "size": 10}).json()

    assert body["total"] == 12
    assert body["page"] == 2
    assert body["size"] == 10
    assert body["total_pages"] == 2


def test_the_package_artifact_is_null_before_bundling(db, client, make_job, make_runs) -> None:
    """봉인이 성공하기 전에는 팩이 없다. 실패한 봉인 run 도 팩이 아니다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED")
    make_runs(
        job_id,
        "ardp-packager",
        "bundling",
        status="FAILED",
        run_type="n-file",
        output_uri="s3://ardp/job/1/7/b/1_b.tar.gz",
    )
    db.commit()

    assert client.get(f"/jobs/{job_id}").json()["package_artifact_uri"] is None


def test_the_package_artifact_is_the_bundling_output(db, client, make_job, make_runs) -> None:
    """팩 주소는 봉인 run 의 output_uri 다. 발행 run 의 기록 파일이 아니다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(
        job_id,
        "ardp-packager",
        "bundling",
        status="COMPLETED",
        run_type="n-file",
        output_uri="s3://ardp/job/1/7/b/1_b.tar.gz",
        completed_at="2026-10-14T10:00:00+09:00",
    )
    make_runs(
        job_id,
        "ardp-packager",
        "publishing",
        status="COMPLETED",
        run_type="n-file",
        output_uri="s3://ardp/job/1/7/p/published.json",
        completed_at="2026-10-14T10:05:00+09:00",
    )
    db.commit()

    body = client.get(f"/jobs/{job_id}").json()

    assert body["package_artifact_uri"] == "s3://ardp/job/1/7/b/1_b.tar.gz"
    assert body["delivered_uri"] == "s3://ardp/job/1/7/p/published.json"
