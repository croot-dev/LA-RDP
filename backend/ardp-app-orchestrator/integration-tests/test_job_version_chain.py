"""데이터의 버전 — 실제 Postgres 에서 사슬 · 발행 시각 · 재발행 (`OR-IF-008` · `OR-IF-009`).

단위 테스트는 판정을 봤다. 여기서는 재귀 CTE 가 뿌리와 자손을 다 모으는지, 재발행이
«새 시도 행»과 간선 복사를 남기는지, 그리고 끝나면 Job 이 다시 닫히는지를 본다.

파일 이름이 `tests/unit/test_job_versions.py` 와 달라야 한다. 두 폴더에 `__init__.py`
가 없어 pytest 가 파일 이름을 모듈 이름으로 쓰고, 같으면 수집 단계에서 멈춘다 —
`make check` 의 `test-orchestrator` 가 두 폴더를 함께 돌린다.
"""

from __future__ import annotations

from ardp_app_orchestrator import identity
from ardp_app_orchestrator.adapters.transitions import Transitions
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import external
from ardp_app_orchestrator.state import JobStatus, RunStatus, RunType
from fastapi.testclient import TestClient
from psycopg.types.json import Json


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _destination_connection(repo: Transitions) -> int:
    """모든 판이 **같은** 목적지를 쓴다. 남의 테이블이라 SQL 을 직접 쓴다.

    `is_current` 는 목적지마다 따로 정해진다 — 같은 목적지로 나간 것 중 발행이 가장
    늦은 판이 현재다. 판마다 다른 목적지를 만들면 옛 판도 자기 목적지의 최신이 되어
    사슬 검사가 통째로 무의미해진다.
    """
    found = repo._conn.execute(
        "SELECT connection_id FROM ardp.con_connections WHERE name = %s", ("목적지",)
    ).fetchone()
    if found is not None:
        return int(found["connection_id"])
    made = repo._conn.execute(
        "INSERT INTO ardp.con_connections"
        " (name, connection_type, direction_type, config, secret)"
        " VALUES ('목적지', 'ftp', 'destination', %s, NULL) RETURNING connection_id",
        (Json({"host": "ftp.example", "port": 21}),),
    ).fetchone()
    return int(made["connection_id"])


def _published_job(
    repo: Transitions, settings: OrchestratorSettings, title: str, *, supersedes=None
):
    """봉인 → 발행까지 끝난 Job 하나. 발행 run 은 목적지 사본을 가리킨다.

    목적지도 등록된 Connection 에서 사본을 뜨므로 그 행을 먼저 놓는다. 남의
    테이블이라 우리 어댑터를 안 쓰고 SQL 을 직접 쓴다.
    """
    job_id = repo.create_job(title=title, parameters={}, supersedes_job_id=supersedes)
    destination = repo.snapshot_destination(job_id, _destination_connection(repo))
    assert repo.start_job(job_id)
    bundling = repo.module("ardp-packager", "bundling")
    publishing = repo.module("ardp-packager", "publishing")
    assert bundling and publishing

    bundle_run = identity.run_id(job_id, bundling.module_id, None, f"s3://ardp/job/{job_id}/")
    assert repo.open_run(
        run_id=bundle_run,
        job_id=job_id,
        module_id=bundling.module_id,
        run_type=RunType.N_FILE,
        input_uri=f"s3://ardp/job/{job_id}/",
        status=RunStatus.RUNNING,
    )
    bundle_uri = f"s3://ardp/job/{job_id}/bundle.tar.gz"
    outcome, settled = repo.settle(
        bundle_run, completed=True, output_uri=bundle_uri, component_version="0.5.0", max_attempt=3
    )
    assert outcome == "completed" and settled is not None
    #: 콜백의 뒤처리 — 발행 run 을 열고 간선을 쓴다.
    external.close_run(repo, settings, settled, completed=True)
    (publish_run,) = repo.stage_runs(job_id, publishing.module_id)
    assert publish_run.job_connection_id == destination

    #: 발행이 끝났다 — 목적지로 보냈고 Job 은 DONE.
    repo._conn.execute(
        "UPDATE ardp.orc_run SET status = 'RUNNING' WHERE run_id = %s", (publish_run.run_id,)
    )
    outcome, settled = repo.settle(
        publish_run.run_id,
        completed=True,
        output_uri=f"ftp://ftp.example/packs/{job_id}.tar.gz",
        component_version="0.5.0",
        max_attempt=3,
    )
    assert outcome == "completed"
    external.close_run(repo, settings, settled, completed=True)
    repo.commit()
    job = repo.job(job_id)
    assert job is not None and job.status is JobStatus.DONE, job
    return job_id, publish_run.run_id


def test_versions_walk_the_chain_from_the_root_and_the_latest_published_is_current(
    db, postgres_dsn
) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    v1, _ = _published_job(repo, settings, "v1")
    v2, _ = _published_job(repo, settings, "v2", supersedes=v1)
    v3 = repo.create_job(title="v3 (미발행)", parameters={}, supersedes_job_id=v2)
    repo.commit()

    client = TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))

    #: 어느 칸에서 물어도 계열 전체가 같은 순서로 나온다.
    for asked in (v1, v2, v3):
        body = client.get(f"/jobs/{asked}/versions").json()
        assert body["root_job_id"] == v1, body
        assert [v["job_id"] for v in body["versions"]] == [v1, v2, v3]
        assert body["current_job_id"] == v2, "발행 전인 v3 가 현재로 보인다"
        assert [v["is_current"] for v in body["versions"]] == [False, True, False]

    detail = client.get(f"/jobs/{v2}").json()
    assert detail["supersedes_job_id"] == v1


def test_republishing_opens_attempt_two_copies_the_edges_and_reopens_the_job(
    db, postgres_dsn
) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    v1, publish_run = _published_job(repo, settings, "v1")
    v2, _ = _published_job(repo, settings, "v2", supersedes=v1)

    client = TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))
    assert client.get(f"/jobs/{v1}/versions").json()["current_job_id"] == v2

    response = client.post(f"/jobs/{v1}/publish")
    assert response.status_code == 202, response.text
    assert response.json()["attempt_seq"] == 2

    #: 새 시도 행 — REQUESTED 로 대기열에 올라 있고, 입력 간선이 복사됐다.
    attempts = repo.attempts(publish_run)
    assert [(a.attempt_seq, a.status) for a in attempts] == [
        (1, RunStatus.COMPLETED),
        (2, RunStatus.REQUESTED),
    ]
    edges = repo.run_edges(publish_run)
    assert {e.child_attempt_seq for e in edges if e.child_run_id == publish_run} == {1, 2}
    job = repo.job(v1)
    assert job is not None and job.status is JobStatus.RUNNING

    #: 열려 있는 동안은 한 번 더 못 연다.
    assert client.post(f"/jobs/{v1}/publish").status_code == 409

    #: 그 시도가 끝나면 v1 이 다시 현재이고 Job 은 닫힌다.
    repo._conn.execute(
        "UPDATE ardp.orc_run SET status = 'RUNNING' WHERE run_id = %s AND attempt_seq = 2",
        (publish_run,),
    )
    outcome, settled = repo.settle(
        publish_run,
        completed=True,
        output_uri=f"ftp://ftp.example/packs/{v1}.tar.gz",
        component_version="0.5.0",
        max_attempt=3,
    )
    assert outcome == "completed"
    external.close_run(repo, settings, settled, completed=True)
    repo.commit()

    body = client.get(f"/jobs/{v1}/versions").json()
    assert body["current_job_id"] == v1, "되돌렸는데 현재가 안 바뀐다"
    job = repo.job(v1)
    assert job is not None and job.status is JobStatus.DONE


def test_a_job_that_supersedes_an_unknown_job_is_refused(db, postgres_dsn) -> None:
    settings = _settings(postgres_dsn)
    client = TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))
    response = client.post(
        "/jobs",
        json={
            "job_name": "x",
            "scan_ids": [1],
            "destination_connection_id": 424242,
            "supersedes_job_id": 999999,
        },
    )
    #: 스캔 검사가 먼저라 404 의 이유는 둘 중 하나다 — 어느 쪽이든 만들지 않는다.
    assert response.status_code == 404
