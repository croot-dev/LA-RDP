"""처리 시간 분석 — 실제 Postgres 위에서 (`GET /kpis/step-timings[/jobs]`).

질의가 `PIPELINE` 표를 배열로 받아 칸을 붙이고, 계보 JSON 은 step 을 남기는 칸의 성공
시도에서만 읽는다. 가짜 저장소로는 그 조인과 `IS JSON OBJECT` 분기가 맞는지 볼 수 없다.

    ① 기간 안에 시도가 끝난 Job 만 목록에 나온다
    ② 단계 처리 시간은 처리 구간의 합집합이다. 병렬 run 의 합이 아니다
    ③ 보내지 않고 닫힌 시도(패스)는 시간도 step 기록도 없다
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")

BASE = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2)


def _at(minutes: float) -> str:
    return (BASE + timedelta(minutes=minutes)).isoformat()


def _client(postgres_dsn: str) -> TestClient:
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://handler.test:3071",
        callback_secret="s",
        _env_file=None,
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


def _semantic(*chunks: int) -> str:
    return json.dumps(
        {
            "steps": [
                {
                    "name": "chunks",
                    "chunks": [
                        {
                            "chunk": no,
                            "sec_id": f"sec-{no}",
                            "steps": [{"name": "analyze", "duration_ms": 1000 * no}],
                        }
                        for no in chunks
                    ],
                }
            ]
        }
    )


def test_stage_processing_and_points(db, postgres_dsn, make_job, make_runs) -> None:
    job_id = make_job("처리 시간")
    db.execute("UPDATE ardp.orc_job SET status = 'DONE' WHERE job_id = %s", (job_id,))
    root = make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        requested_at=_at(0),
        completed_at=_at(1),
        input_name="원본.pdf",
    )
    for start, end in ((1, 5), (2, 6)):
        make_runs(
            job_id,
            *EXTRACTOR,
            status="COMPLETED",
            created_at=_at(start),
            requested_at=_at(start),
            completed_at=_at(end),
            status_msg=json.dumps({"steps": [{"name": "parse", "duration_ms": 500}]}),
            input_name="a.pdf",
        )
    semantic = make_runs(
        job_id,
        *SEMANTIC,
        status="COMPLETED",
        created_at=_at(6),
        requested_at=_at(6),
        completed_at=_at(9),
        status_msg=_semantic(1, 2),
        input_name="document.json",
    )
    # 뒤 단계 run 은 문서의 뿌리 run 을 doc_id 로 가리킨다.
    db.execute("UPDATE ardp.orc_run SET doc_id = %s WHERE run_id = %s", (root, semantic))
    db.commit()
    client = _client(postgres_dsn)

    listed = client.get("/kpis/step-timings/jobs")
    assert listed.status_code == 200, listed.text
    assert job_id in [job["job_id"] for job in listed.json()["jobs"]]

    other = make_job("다른 작업")
    make_runs(other, *CONNECTOR, status="COMPLETED", requested_at=_at(0), completed_at=_at(3))
    db.commit()

    body = client.get("/kpis/step-timings", params={"job_ids": [other, job_id, 999_999]}).json()
    assert [job["job_id"] for job in body["jobs"]] == sorted([job_id, other]), "없는 Job 이 섞였다"
    mine = next(job for job in body["jobs"] if job["job_id"] == job_id)
    stages = {stage["stage_id"]: stage for stage in mine["stages"]}
    assert stages["ingest"]["processing_ms"] == 1 * 60_000, "다른 Job 의 시도가 섞였다"
    assert stages["extract"]["processing_ms"] == 5 * 60_000, "병렬 run 의 합으로 쟀다"
    assert stages["semantic"]["chunk_count"] == 2
    assert stages["relation"]["status"] == "not_run"
    assert sorted((p["stage"], p["step"]) for p in body["points"]) == [
        ("extract", "parse"),
        ("extract", "parse"),
        ("semantic", "analyze"),
        ("semantic", "analyze"),
    ]
    names = {p["doc_name"] for p in body["points"] if p["stage"] == "semantic"}
    assert names == {"원본.pdf"}, "뒤 단계 run 의 입력 파일명을 문서 이름으로 썼다"
    paged = []
    offset = 0
    while True:
        page = client.get(
            "/kpis/step-timings", params={"job_ids": [job_id], "offset": offset, "limit": 1}
        ).json()
        paged.extend(page["points"])
        if page["next_offset"] is None:
            break
        assert page["next_offset"] > offset
        offset = page["next_offset"]
    assert paged == [p for p in body["points"] if p["job_id"] == job_id]
    summary = client.get(
        "/kpis/step-timings", params={"job_ids": [job_id], "include_points": False}
    ).json()
    assert summary["jobs"] == [mine]
    assert (
        client.get(
            "/kpis/step-timings", params={"job_ids": [job_id], "include_points": False}
        ).json()["points"]
        == []
    )
    assert client.get("/kpis/step-timings").status_code == 422
    assert client.get("/kpis/step-timings", params={"job_ids": [0]}).status_code == 422


def test_adopted_attempt_has_no_time(db, postgres_dsn, make_job, make_runs) -> None:
    job_id = make_job("패스")
    # 패스는 컴포넌트를 부르지 않고 닫혀 requested_at 이 없다.
    make_runs(
        job_id,
        *EXTRACTOR,
        status="COMPLETED",
        created_at=_at(0),
        completed_at=_at(0),
        status_msg=json.dumps({"steps": [{"name": "parse", "duration_ms": 500}]}),
    )
    make_runs(job_id, *SEMANTIC, status="RUNNING", created_at=_at(1), requested_at=_at(2))
    db.commit()

    body = _client(postgres_dsn).get("/kpis/step-timings", params={"job_ids": [job_id]}).json()
    stages = {stage["stage_id"]: stage for stage in body["jobs"][0]["stages"]}
    assert stages["extract"]["status"] == "adopted"
    assert stages["extract"]["processing_ms"] is None
    assert stages["semantic"]["status"] == "running"
    assert body["points"] == [], "패스한 시도의 계보를 처리 시간으로 셌다"


def test_list_status_and_half_open_start_period(db, postgres_dsn, make_job, make_runs) -> None:
    ids = {}
    for status in ("DONE", "FAILED", "STANDBY", "CANCELED", "RUNNING"):
        job_id = make_job(status)
        ids[status] = job_id
        db.execute("UPDATE ardp.orc_job SET status = %s WHERE job_id = %s", (status, job_id))
        make_runs(
            job_id,
            *CONNECTOR,
            status="COMPLETED",
            requested_at="2026-11-20T00:00:00+09:00",
            completed_at="2026-11-20T00:01:00+09:00",
        )
    unstarted = make_job("unstarted")
    db.execute("UPDATE ardp.orc_job SET status = 'STANDBY' WHERE job_id = %s", (unstarted,))
    db.commit()
    client = _client(postgres_dsn)

    def listed(start, end):
        response = client.get(
            "/kpis/step-timings/jobs", params={"date_from": start, "date_to": end}
        )
        assert response.status_code == 200, response.text
        return {job["job_id"] for job in response.json()["jobs"]}

    assert listed("2026-11-20", "2026-11-21") == {
        ids[s] for s in ("DONE", "FAILED", "STANDBY", "CANCELED")
    }
    assert not listed("2026-11-19", "2026-11-20")
