"""Job 재시작 — 실제 Postgres 에서 사본 · 대상 복사와 `run_id` 재계산.

`POST /jobs` 로 옛 Job 을 등록하고 끝난 상태로 둔 뒤 `POST /jobs/{id}/rerun` 을 부른다.
지키려는 것은 다섯이다.

    ① 새 Job 의 1단계 run 은 옛 Job 의 대상과 같고, `run_id` 는 새 `job_id` 로 다시 계산된다
    ② 접속 정보는 «옛 사본»에서 온다 — 그사이 Connection 을 고치거나 스캔을 지워도 같다
    ③ 새 Job 은 옛 Job 을 잇는다 (`supersedes_job_id`, `/versions` 사슬)
    ④ 옛 Job 의 행은 하나도 바뀌지 않는다
    ⑤ 새 Job 은 이미 `RUNNING` 이다 — run 을 대기열로 옮기는 것은 `activate_jobs` 센서
"""

from __future__ import annotations

from ardp_app_orchestrator import identity
from ardp_app_orchestrator.adapters.transitions import Transitions
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages.table import first_stage
from fastapi.testclient import TestClient
from psycopg.types.json import Json

_FTP = {"host": "ftp.example", "port": 21, "base_path": "/upload", "username": "ardp"}


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _connection(db, name: str, *, direction_type: str, secret: str) -> int:
    row = db.execute(
        "INSERT INTO ardp.con_connections (name, connection_type, direction_type, config, secret)"
        " VALUES (%s, 'ftp', %s, %s, %s) RETURNING connection_id",
        (name, direction_type, Json(_FTP), secret),
    ).fetchone()
    return int(row["connection_id"])


def _registered_job(db, client: TestClient) -> tuple[int, int, int]:
    """원천 둘 · 파일 셋 · 목적지 하나로 등록한 Job. `(job_id, 원천 커넥션, 스캔)`."""
    source = _connection(db, "원천", direction_type="source", secret="pw-old")
    other = _connection(db, "다른 원천", direction_type="source", secret="pw-other")
    destination = _connection(db, "목적지", direction_type="destination", secret="pw-dest")
    scans = []
    for connection_id, paths in (
        (source, ["/upload/a.pdf", "/upload/b.pdf"]),
        (other, ["/upload/a.pdf"]),
    ):
        scan = db.execute(
            "INSERT INTO ardp.con_scans (connection_id, source_path, status)"
            " VALUES (%s, '/upload', 'done') RETURNING scan_id",
            (connection_id,),
        ).fetchone()["scan_id"]
        for path in paths:
            db.execute(
                "INSERT INTO ardp.con_scan_items (scan_id, source_path, name, is_selected)"
                " VALUES (%s, %s, %s, true)",
                (scan, path, path.rsplit("/", 1)[-1]),
            )
        scans.append(int(scan))
    db.commit()

    response = client.post(
        "/jobs",
        json={
            "job_name": "v1",
            "scan_ids": scans,
            "destination_connection_id": destination,
            "parameters": {"domain_code": "VOC"},
            "priority": 4,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["job_id"], source, scans[0]


def _targets(db, job_id: int) -> list[dict]:
    return db.execute(
        "SELECT r.run_id::text AS run_id, r.status, r.input_uri, r.input_name,"
        "       jc.direction_type, jc.connection_nm, jc.secret, jc.job_id AS jc_job_id"
        "  FROM ardp.orc_run r"
        "  JOIN ardp.orc_job_connection jc ON jc.job_connection_id = r.job_connection_id"
        " WHERE r.job_id = %s ORDER BY jc.connection_nm, r.input_uri",
        (job_id,),
    ).fetchall()


def test_a_rerun_copies_the_targets_and_recomputes_their_ids(db, postgres_dsn) -> None:
    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )
    old_job, source, scan = _registered_job(db, client)
    db.execute("UPDATE ardp.orc_job SET status = 'DONE' WHERE job_id = %s", (old_job,))
    old_targets = _targets(db, old_job)

    #: ② 원본을 바꾸고 지운다 — 재실행은 이것을 보지 않는다.
    db.execute(
        "UPDATE ardp.con_connections SET secret = 'pw-new' WHERE connection_id = %s", (source,)
    )
    db.execute("DELETE FROM ardp.con_scan_items WHERE scan_id = %s", (scan,))
    db.commit()

    response = client.post(f"/jobs/{old_job}/rerun", json={"job_name": "v2"})
    assert response.status_code == 201, response.text
    body = response.json()
    new_job = body["job_id"]
    assert body == {
        "job_id": new_job,
        "status": "RUNNING",
        "file_count": 3,
        "supersedes_job_id": old_job,
    }
    #: ⑤ 응답만이 아니라 표도 RUNNING 이다. run 은 센서가 옮기기 전까지 REGISTERED.
    assert Transitions(db).job(new_job).status.value == "RUNNING"

    new_targets = _targets(db, new_job)
    #: ① 같은 대상 · 같은 이름 · 같은 원천, REGISTERED.
    assert [(t["connection_nm"], t["input_uri"], t["input_name"]) for t in new_targets] == [
        (t["connection_nm"], t["input_uri"], t["input_name"]) for t in old_targets
    ]
    assert {t["status"] for t in new_targets} == {"REGISTERED"}
    assert {t["jc_job_id"] for t in new_targets} == {new_job}, "옛 Job 의 사본을 가리킨다"
    #: ② 옛 사본의 비밀번호다. 지금의 Connection(pw-new)이 아니다.
    assert {t["secret"] for t in new_targets} == {"pw-old", "pw-other"}

    #: ① `run_id` 는 새 job_id 와 새 사본 번호로 다시 계산된다 — Python 계산과 같다.
    module_id = (
        Transitions(db).module(first_stage().component_nm, first_stage().module_nm).module_id
    )
    rows = db.execute(
        "SELECT run_id::text AS run_id, job_connection_id, input_uri"
        "  FROM ardp.orc_run WHERE job_id = %s",
        (new_job,),
    ).fetchall()
    for row in rows:
        expected = identity.run_id(new_job, module_id, row["job_connection_id"], row["input_uri"])
        assert row["run_id"] == expected
    assert not {r["run_id"] for r in rows} & {t["run_id"] for t in old_targets}

    #: 목적지 사본도 옮겨 왔다.
    destination = db.execute(
        "SELECT secret FROM ardp.orc_job_connection"
        " WHERE job_id = %s AND direction_type = 'destination'",
        (new_job,),
    ).fetchone()
    assert destination["secret"] == "pw-dest"

    #: ③ 옵션 · 우선순위는 옛 Job 것, 이름은 본문 것. 사슬에 이어진다.
    job = Transitions(db).job(new_job)
    assert (job.title, job.parameters, job.priority, job.supersedes_job_id) == (
        "v2",
        {"domain_code": "VOC"},
        4,
        old_job,
    )
    versions = client.get(f"/jobs/{new_job}/versions").json()
    assert [v["job_id"] for v in versions["versions"]] == [old_job, new_job]

    #: ④ 옛 Job 은 그대로다.
    assert _targets(db, old_job) == old_targets


def test_a_running_job_is_not_rerun(db, postgres_dsn) -> None:
    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )
    old_job, _, _ = _registered_job(db, client)
    db.execute("UPDATE ardp.orc_job SET status = 'RUNNING' WHERE job_id = %s", (old_job,))
    db.commit()

    assert client.post(f"/jobs/{old_job}/rerun").status_code == 409
    count = db.execute(
        "SELECT count(*) AS n FROM ardp.orc_job WHERE supersedes_job_id = %s", (old_job,)
    ).fetchone()["n"]
    assert count == 0
