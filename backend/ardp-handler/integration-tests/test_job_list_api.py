"""Job 목록·상세 — 라우트 둘

계산 규칙은 `test_job_progress.py` 가 덮는다. 여기서 보는 것은 그 위에 얹힌
필터·페이지·건수와 응답 모양이다.
"""

from __future__ import annotations

import pytest
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")

STAGE_IDS = ["ingest", "extract", "semantic", "relation", "package"]


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소가 자기 연결을 여므로 씨앗을 **커밋**해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


def test_a_row_carries_five_cells(db, client, make_job, make_runs) -> None:
    """목록 행의 단계는 이름 · 상태 · 실패 수 셋이다.

    상태별 run 수 전부는 `GET /jobs/{job_id}/details` 가 낸다 — 한 쪽이 20건이면
    안 쓰는 수가 700개 실려 나간다.
    """
    job_id = make_job("계약서 조항 의미분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=8)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=2)
    make_runs(job_id, *SEMANTIC, status="RUNNING", run_type="n-file")
    db.commit()

    item = client.get("/jobs").json()["items"][0]

    assert item["job_id"] == job_id
    assert item["title"] == "계약서 조항 의미분석"
    assert item["status"] == "RUNNING"
    #: 1단계 run 수 = 대상 파일 수다.
    assert item["file_count"] == 10
    assert [s["id"] for s in item["stages"]] == STAGE_IDS
    #: 8 완료 + 2 실패 = 10/10 이고 성공이 있으므로 `DONE` 이다. 실패 수는 `failed` 가 낸다.
    assert item["stages"][1] == {
        "id": "extract",
        "status": "DONE",
        "failed": 2,
    }
    assert "counts" not in item["stages"][0], "목록에 상세 카운트가 실렸다"
    #: 수집 100% · 추출 100%(8완료+2실패=10) · 의미분석 0 · 나머지 0 → 40
    assert item["progress"]["percent"] == 40
    assert item["progress"]["at"] is not None


def test_the_filters_narrow_the_page(db, client, make_job) -> None:
    make_job("계약서 분석", status="RUNNING")
    make_job("계약 데이터 정리", status="DONE")
    make_job("회의록 색인", status="DONE")
    db.commit()

    assert client.get("/jobs", params={"q": "계약"}).json()["total"] == 2
    assert client.get("/jobs", params={"state": "DONE"}).json()["total"] == 2
    assert client.get("/jobs", params={"q": "계약", "state": "DONE"}).json()["total"] == 1


def test_the_state_filter_takes_a_comma_separated_list(db, client, make_job) -> None:
    """`state=DRAFT,RUNNING` 은 둘 중 하나인 Job 을 낸다.

    값은 `orc_job.status` 그대로다 — 대소문자를 가리고, 모르는 값은 아무것도
    안 맞춘다. 조각은 바인딩되므로 SQL 에 이어 붙지 않는다.
    """
    make_job("초안", status="DRAFT")
    make_job("도는 중", status="RUNNING")
    make_job("끝남", status="DONE")
    db.commit()

    def total(state: str) -> int:
        return client.get("/jobs", params={"state": state}).json()["total"]

    assert total("DRAFT") == 1
    assert total("DRAFT,RUNNING") == 2
    assert total("DRAFT,RUNNING,DONE") == 3
    assert total(" DRAFT , DONE ") == 2, "공백이 붙은 조각을 못 잘랐다"
    assert total("draft") == 0, "소문자가 맞았다 — 값은 대문자 그대로다"
    assert total("NOPE") == 0
    assert total("NOPE,DONE") == 1


def test_the_counts_ignore_the_filter(db, client, make_job) -> None:
    """상단 칩의 건수는 필터를 걸어도 안 변해야 다른 상태로 옮겨 갈 수 있다."""
    make_job("가", status="RUNNING")
    make_job("나", status="DONE")
    make_job("다", status="FAILED")
    db.commit()

    body = client.get("/jobs", params={"state": "DONE"}).json()

    assert body["total"] == 1
    assert body["counts"] == {
        "total": 3,
        "draft": 0,
        "running": 1,
        "standby": 0,
        "done": 1,
        "failed": 1,
    }


def test_every_counted_status_is_a_key_even_at_zero(db, client, make_job) -> None:
    """키가 빠지면 화면의 칩이 사라지고, 사람은 그 상태의 Job 이 없는 것이
    아니라 기능이 없다고 읽는다.

    `CANCELED` 는 세는 대상이 아니다 (`COUNTED_STATUSES`).
    """
    make_job("하나뿐", status="RUNNING")
    db.commit()

    assert set(client.get("/jobs").json()["counts"]) == {
        "total",
        "draft",
        "running",
        "standby",
        "done",
        "failed",
    }


def test_the_page_is_cut_by_the_server(db, client, make_job) -> None:
    for index in range(5):
        make_job(f"Job {index}")
    db.commit()

    first = client.get("/jobs", params={"page": 1, "size": 2}).json()
    second = client.get("/jobs", params={"page": 2, "size": 2}).json()

    assert len(first["items"]) == 2
    assert len(second["items"]) == 2
    assert first["total"] == 5
    assert not {j["job_id"] for j in first["items"]} & {j["job_id"] for j in second["items"]}
    #: 쪽 형식은 커넥터 `ConnectionPage` · `OR-IF-013` · `OR-IF-014` 와 같다 —
    #: 목록마다 모양이 다르면 화면이 쪽 계산을 여러 벌 쓴다.
    assert (first["page"], first["size"], first["total_pages"]) == (1, 2, 3)
    assert (second["page"], second["total_pages"]) == (2, 3)


def test_the_default_page_is_ten(db, client, make_job) -> None:
    """화면이 `size=10` 으로 부른다. 기본값이 그것과 달라야 할 이유가 없다."""
    for index in range(12):
        make_job(f"Job {index}")
    db.commit()

    assert len(client.get("/jobs").json()["items"]) == 10


def test_the_row_carries_exactly_these_fields(db, client, make_job) -> None:
    """목록 행이 내보내는 필드는 아홉이다. 늘거나 줄면 화면이 조용히 깨진다.

    `priority` · `held` 는 012(docs/design/0003)가 더한 것 — 카드의 우선순위 · 보류 배지.
    """
    make_job("닫힌 Job", status="FAILED", msg="ardp-extractor/main 의 run 이 전부 실패했다")
    db.commit()

    item = client.get("/jobs").json()["items"][0]

    assert set(item) == {
        "job_id",
        "title",
        "status",
        "created_at",
        "file_count",
        "progress",
        "stages",
        "priority",
        "held",
    }


def test_the_newest_job_comes_first(db, client, make_job) -> None:
    older = make_job("먼저 만든 것")
    newer = make_job("나중에 만든 것")
    db.commit()

    ids = [item["job_id"] for item in client.get("/jobs").json()["items"]]

    assert ids.index(newer) < ids.index(older)


def test_details_answers_the_same_five_cells(db, client, make_job, make_runs) -> None:
    job_id = make_job("펼친 Job")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    db.commit()

    body = client.get(f"/jobs/{job_id}/details").json()

    assert body["job_id"] == job_id
    assert [s["id"] for s in body["stages"]] == STAGE_IDS
    assert body["stages"][0]["counts"]["completed"] == 3


def test_details_and_the_list_row_agree(db, client, make_job, make_runs) -> None:
    """두 응답이 어긋나면 화면이 어느 쪽을 믿을지 알 수 없다."""
    job_id = make_job("두 곳에서 보는 Job")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=4)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=1)
    db.commit()

    item = client.get("/jobs").json()["items"][0]
    body = client.get(f"/jobs/{job_id}/details").json()

    #: 상세는 `counts` 까지 내고 목록은 안 낸다. 겹치는 셋은 언제나 같아야 한다.
    assert [(s["id"], s["status"]) for s in body["stages"]] == [
        (s["id"], s["status"]) for s in item["stages"]
    ]
    assert [s["counts"]["failed"] for s in body["stages"]] == [s["failed"] for s in item["stages"]]
    assert set(body) == {"job_id", "stages"}


def test_details_of_an_unknown_job_is_404(client) -> None:
    assert client.get("/jobs/999999/details").status_code == 404


def test_a_job_without_runs_still_has_a_progress_time(db, client, make_job) -> None:
    """run 이 없으면 기준 시각이 Job 생성 시각이다. `null` 이면 화면이 빈칸을 그린다."""
    make_job("아직 아무것도 없는 Job", status="DRAFT")
    db.commit()

    item = client.get("/jobs").json()["items"][0]

    assert item["progress"]["at"] is not None
    assert item["progress"]["percent"] == 0


def test_the_envelope_carries_the_page_numbers_the_screen_draws(db, client, make_job) -> None:
    """**목록 봉투는 커넥터와 같은 다섯 필드다** (contracts/interface.md 공통 페이지네이션).

    `page` · `size` 를 돌려주지 않으면 서버가 상한으로 깎았을 때 화면이 그 사실을
    모른다. `total_pages` 가 없으면 페이지 번호 목록을 화면이 직접 계산하게 되고,
    그 계산이 커넥터 목록과 두 벌이 된다.
    """
    for index in range(12):
        make_job(f"Job {index:02d}")
    db.commit()

    body = client.get("/jobs", params={"page": 2, "size": 10}).json()

    assert body["total"] == 12
    assert body["page"] == 2
    assert body["size"] == 10
    assert body["total_pages"] == 2


def test_an_empty_list_is_still_one_page(db, client) -> None:
    """0 페이지짜리 화면은 없다. 커넥터와 같은 규칙이다."""
    db.commit()

    body = client.get("/jobs").json()

    assert body["total"] == 0
    assert body["total_pages"] == 1
