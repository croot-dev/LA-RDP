"""Job 등록 — 사본을 굳히고 대상을 펼친다.

`POST /jobs` 는 `scan_ids` 를 받아 세 가지를 **한 트랜잭션**에서 만든다.

    ardp.orc_job              지시서 1행
    ardp.orc_job_connection   접속 정보 사본 (원천 커넥션마다 하나 + 목적지 하나)
    ardp.orc_run              선택된 항목마다 1행, REGISTERED

여기서 지키려는 것은 넷이다.

    ① 선택된 항목만, 정확히 그만큼 run 이 된다
    ② 서로 다른 커넥션의 같은 경로는 **다른 run** 이다
    ③ 사본은 등록 시점에 굳고 원본을 따라가지 않는다
    ④ `source_path` 는 한 글자도 안 바뀌고 들어간다

②가 이 설계에서 제일 조용한 사고를 막는다. `input_uri` 에 원천 경로가 그대로
들어가므로, 커넥션이 신원 재료가 아니면 두 서버의 같은 경로가 한 run 으로 접히고
파일 하나가 실패도 로그도 없이 사라진다.
"""

from __future__ import annotations

from typing import Any

import pytest
from ardp_app_orchestrator import identity
from ardp_app_orchestrator.adapters.transitions import Transitions
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages.table import first_stage
from fastapi.testclient import TestClient
from psycopg.types.json import Json

_FTP = {"host": "10.253.9.190", "port": 15002, "base_path": "/upload", "username": "ardp"}
#: 비밀번호를 «눈에 띄는» 값으로 둔다. `ardp` 같은 흔한 문자열이면 응답 어디에나
#: 있어서 「안 샌다」를 확인하는 검사가 의미를 잃는다.
_SECRET = "s3cr3t-절대-안-나가야-한다"
_DESTINATION = {
    "connection_type": "ftp",
    "config": {"host": "10.253.9.190", "port": 15002, "base_path": "/AAA", "username": "ardp"},
    "secret": _SECRET,
}


# ── 커넥터 쪽 데이터를 놓는다 ────────────────────────────────────────
# 남의 테이블이라 우리 어댑터를 안 쓴다. 여기서만 SQL 을 직접 쓴다.


def _connection(
    db,
    name: str,
    *,
    kind: str = "ftp",
    config: dict | None = None,
    direction_type: str = "source",
    secret: str | None = None,
) -> int:
    row = db.execute(
        "INSERT INTO ardp.con_connections"
        " (name, connection_type, direction_type, config, secret)"
        " VALUES (%s, %s, %s, %s, %s) RETURNING connection_id",
        (name, kind, direction_type, Json(config or _FTP), secret or "pw-" + name),
    ).fetchone()
    return int(row["connection_id"])


def _destination(db) -> int:
    """목적지로 쓸 Connection 하나. 등록 요청은 이제 이 번호만 준다."""
    return _connection(
        db, "목적지", config=_DESTINATION["config"], direction_type="destination", secret=_SECRET
    )


def _scan(db, connection_id: int, *, status: str = "done", source_path: str = "/upload") -> int:
    row = db.execute(
        "INSERT INTO ardp.con_scans (connection_id, source_path, status)"
        " VALUES (%s, %s, %s) RETURNING scan_id",
        (connection_id, source_path, status),
    ).fetchone()
    return int(row["scan_id"])


def _items(
    db,
    scan_id: int,
    paths: list[str],
    *,
    selected: bool = True,
    names: list[str] | None = None,
) -> None:
    """`names` 를 안 주면 경로의 마지막 조각이 이름이다. FTP 와 PostgreSQL 이 그렇다."""
    for index, path in enumerate(paths):
        name = names[index] if names else path.rsplit("/", 1)[-1]
        db.execute(
            "INSERT INTO ardp.con_scan_items (scan_id, source_path, name, is_selected)"
            " VALUES (%s, %s, %s, %s)",
            (scan_id, path, name, selected),
        )


def _module_id(db) -> int:
    stage = first_stage()
    row = db.execute(
        "SELECT m.module_id FROM ardp.orc_component_module m"
        "  JOIN ardp.orc_component c ON c.component_id = m.component_id"
        " WHERE c.component_nm = %s AND m.module_nm = %s",
        (stage.component_nm, stage.module_nm),
    ).fetchone()
    return int(row["module_id"])


def _register(
    db,
    scan_ids: list[int],
    *,
    title: str = "테스트",
    destination_connection_id: int | None = None,
) -> int:
    """`create_job` 이 하는 순서 그대로. 사본을 먼저 굳히고 대상을 펼친다."""
    repo = Transitions(db)
    job_id = repo.create_job(title=title, parameters={})
    repo.snapshot_sources(job_id, scan_ids)
    repo.snapshot_destination(job_id, destination_connection_id or _destination(db))
    repo.register_targets(
        job_id=job_id,
        module_id=_module_id(db),
        run_type=first_stage().run_type,
        scan_ids=scan_ids,
        namespace=str(identity.NAMESPACE),
    )
    return job_id


def _runs(db, job_id: int) -> list[dict[str, Any]]:
    return db.execute(
        "SELECT input_uri, input_name, job_connection_id, run_id, status, run_type"
        "  FROM ardp.orc_run WHERE job_id = %s ORDER BY input_uri",
        (job_id,),
    ).fetchall()


# ── ① 선택된 항목만, 정확히 그만큼 ──────────────────────────────────


def test_every_selected_item_becomes_one_registered_run(db) -> None:
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf", "/upload/b.jpg", "/upload/c.txt"])

    job_id = _register(db, [scan_id])

    made = _runs(db, job_id)
    assert [r["input_uri"] for r in made] == ["/upload/a.pdf", "/upload/b.jpg", "/upload/c.txt"]
    assert {r["status"] for r in made} == {"REGISTERED"}
    assert {r["run_type"] for r in made} == {first_stage().run_type}


def test_unselected_items_do_not_become_runs(db) -> None:
    """화면에서 뺀 것은 대상이 아니다. 선택의 정본은 커넥터의 `is_selected` 다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/keep.pdf"])
    _items(db, scan_id, ["/upload/drop.pdf"], selected=False)

    made = _runs(db, _register(db, [scan_id]))
    assert [r["input_uri"] for r in made] == ["/upload/keep.pdf"]


def test_the_item_name_is_copied_into_the_run(db) -> None:
    """화면이 표시할 이름을 등록 시점에 복사한다. 재스캔이 원본을 지우므로 조인할 수 없다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/2026/보고서.pdf"])

    made = _runs(db, _register(db, [scan_id]))
    assert [r["input_name"] for r in made] == ["보고서.pdf"]


def test_a_name_the_path_does_not_contain_survives(db) -> None:
    """Jira 는 source_path 가 이슈 키라 제목이 경로 어디에도 없다. 이 검사가 이번 변경의 이유다."""
    scan_id = _scan(db, _connection(db, "jira-dev"), source_path="XM")
    _items(db, scan_id, ["XM-1452"], names=["로그인 실패 시 재시도 정책"])

    made = _runs(db, _register(db, [scan_id]))
    assert [(r["input_uri"], r["input_name"]) for r in made] == [
        ("XM-1452", "로그인 실패 시 재시도 정책")
    ]


def test_two_scans_with_different_names_stay_one_run(db) -> None:
    """두 스캔 사이에 원천에서 제목이 바뀐 경우다. run 은 1건이고 나중 스캔의 이름이 남는다.

    이름을 SELECT 목록에 넣으면 DISTINCT 가 안 접어 행이 2개가 되고, 어느 쪽이
    남는지가 실행마다 달라진다. DISTINCT ON 이 그것을 막는다 (설계서 4.1).
    """
    connection_id = _connection(db, "jira-dev")
    first = _scan(db, connection_id, source_path="XM")
    second = _scan(db, connection_id, source_path="XM")
    _items(db, first, ["XM-1452"], names=["옛 제목"])
    _items(db, second, ["XM-1452"], names=["새 제목"])

    made = _runs(db, _register(db, [first, second]))
    assert len(made) == 1, "같은 커넥션의 같은 대상이 두 run 으로 갈라졌다"
    assert made[0]["input_name"] == "새 제목"


def test_a_file_in_two_scans_of_one_connection_becomes_one_run(db) -> None:
    """같은 커넥션의 두 스캔이 같은 파일을 담아도 한 번만 가져온다.

    `run_id` 가 같아지므로 `ON CONFLICT DO NOTHING` 이 접는다. 이것은 사고가
    아니라 의도다 — 같은 서버의 같은 경로는 같은 대상이다.
    """
    connection_id = _connection(db, "ftp-dev")
    first = _scan(db, connection_id, source_path="/upload")
    second = _scan(db, connection_id, source_path="/upload/sub")
    _items(db, first, ["/upload/shared.pdf", "/upload/only-a.pdf"])
    _items(db, second, ["/upload/shared.pdf", "/upload/only-b.pdf"])

    made = _runs(db, _register(db, [first, second]))
    assert [r["input_uri"] for r in made] == [
        "/upload/only-a.pdf",
        "/upload/only-b.pdf",
        "/upload/shared.pdf",
    ]


# ── ② 커넥션이 다르면 다른 run ──────────────────────────────────────


def test_the_same_path_on_two_connections_stays_two_runs(db) -> None:
    """**이 검사가 지키는 것이 이번 설계의 핵심이다.**

    `input_uri` 에 원천 경로가 그대로 들어가므로, 커넥션이 신원 재료가 아니면
    두 서버의 같은 경로가 한 run 으로 접힌다. 그러면 파일 하나가 실패도 로그도
    없이 사라지고, 화면은 정상 완료로 보인다.
    """
    dev = _scan(db, _connection(db, "ftp-dev"))
    prod = _scan(db, _connection(db, "ftp-prod"))
    _items(db, dev, ["/upload/report.pdf"])
    _items(db, prod, ["/upload/report.pdf"])

    made = _runs(db, _register(db, [dev, prod]))
    assert len(made) == 2, "같은 경로가 한 run 으로 접혔다 — 파일 하나가 사라진다"
    assert {r["input_uri"] for r in made} == {"/upload/report.pdf"}
    assert len({r["job_connection_id"] for r in made}) == 2
    assert len({r["run_id"] for r in made}) == 2


def test_each_run_points_at_the_snapshot_of_its_own_source(db) -> None:
    ftp = _scan(db, _connection(db, "ftp-dev"))
    postgres = _scan(db, _connection(db, "pg-dev", kind="postgres", config={"database": "ardp"}))
    _items(db, ftp, ["/upload/a.pdf"])
    _items(db, postgres, ["ardp.scan_items"])

    job_id = _register(db, [ftp, postgres])
    by_uri = {r["input_uri"]: r["job_connection_id"] for r in _runs(db, job_id)}

    kinds = {
        row["job_connection_id"]: row["connection_type"]
        for row in db.execute(
            "SELECT job_connection_id, connection_type FROM ardp.orc_job_connection"
            " WHERE job_id = %s AND direction_type = 'source'",
            (job_id,),
        ).fetchall()
    }
    assert kinds[by_uri["/upload/a.pdf"]] == "ftp"
    assert kinds[by_uri["ardp.scan_items"]] == "postgres"


# ── ③ 사본은 굳는다 ─────────────────────────────────────────────────


def test_two_scans_on_one_connection_share_one_snapshot(db) -> None:
    """커넥션당 한 행이다. 스캔마다 뜨면 같은 자격증명이 여러 벌이 되고,
    그중 하나만 고쳐지는 날이 온다.
    """
    connection_id = _connection(db, "ftp-dev")
    first = _scan(db, connection_id, source_path="/a")
    second = _scan(db, connection_id, source_path="/b")
    _items(db, first, ["/a/one.pdf"])
    _items(db, second, ["/b/two.pdf"])

    job_id = _register(db, [first, second])
    rows = db.execute(
        "SELECT job_connection_id FROM ardp.orc_job_connection"
        " WHERE job_id = %s AND direction_type = 'source'",
        (job_id,),
    ).fetchall()
    assert len(rows) == 1


def test_the_snapshot_does_not_follow_the_original(db) -> None:
    """**이 표가 사는 이유다.** 등록 뒤 커넥션을 고쳐도 진행 중인 Job 은 그대로다."""
    connection_id = _connection(db, "ftp-dev")
    scan_id = _scan(db, connection_id)
    _items(db, scan_id, ["/upload/a.pdf"])
    job_id = _register(db, [scan_id])

    db.execute(
        "UPDATE ardp.con_connections SET config = %s, secret = %s WHERE connection_id = %s",
        (Json({"host": "somewhere-else", "port": 21}), "바뀐 비밀번호", connection_id),
    )

    kept = db.execute(
        "SELECT config, secret FROM ardp.orc_job_connection"
        " WHERE job_id = %s AND direction_type = 'source'",
        (job_id,),
    ).fetchone()
    assert kept["config"]["host"] == _FTP["host"]
    assert kept["secret"] == "pw-ftp-dev"


def test_the_destination_comes_from_the_registered_connection(db) -> None:
    """**목적지도 원천처럼 등록된 Connection 에서 사본을 뜬다.**

    전에는 등록 요청 본문이 곧 원본이었다. 그러면 같은 목적지를 Job 마다 다시
    입력해야 하고, 그 값이 실제로 쓸 수 있는지는 아무도 확인하지 않는다.
    """
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    destination_id = _destination(db)

    job_id = _register(db, [scan_id], destination_connection_id=destination_id)

    row = db.execute(
        "SELECT connection_nm, connection_type, config, secret, origin_connection_id"
        "  FROM ardp.orc_job_connection WHERE job_id = %s AND direction_type = 'destination'",
        (job_id,),
    ).fetchone()
    assert row["connection_nm"] == "목적지"
    assert row["config"]["base_path"] == "/AAA"
    assert row["secret"] == _SECRET
    assert row["origin_connection_id"] == destination_id


# ── ④ 경로는 그대로 ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "source_path",
    [
        "/upload/version20260901073044.txt",
        "/upload/SFTP-SFTP.jpg",
        "ardp.scan_items",
        "/보관함/약관 2026.pdf",
    ],
)
def test_the_source_path_goes_in_unchanged(db, source_path: str) -> None:
    """유형마다 모양이 다르다 — FTP 는 경로, PostgreSQL 은 `schema.table` 이다.

    URI 로 감쌌다 벗기면 유형별 변환이 하나 생기고, 그 변환이 틀리면 커넥터가
    없는 경로를 읽으려 한다.
    """
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, [source_path])

    made = _runs(db, _register(db, [scan_id]))
    assert [r["input_uri"] for r in made] == [source_path]


def test_the_run_id_matches_what_python_computes(db) -> None:
    """DB 가 만든 `run_id` 를 파이썬이 다시 계산해도 같아야 한다.

    갈리면 콜백 주소와 산출물 자리가 실제와 어긋난다.
    """
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    job_id = _register(db, [scan_id])

    made = _runs(db, job_id)[0]
    assert str(made["run_id"]) == identity.run_id(
        job_id, _module_id(db), made["job_connection_id"], "/upload/a.pdf"
    )


# ── 입구 — 거절해야 하는 것 ─────────────────────────────────────────


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소는 자기 연결을 여므로 씨앗을 **커밋**해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


def _body(scan_ids: list[int], *, destination_connection_id: int = 424242) -> dict:
    """기본 목적지 번호가 «없는» 값인 이유 — 스캔 검사가 목적지 검사보다 먼저 돈다.

    스캔이 이미 잘못된 요청은 목적지까지 가지 않으므로, 그 테스트들은 실재하는
    목적지를 만들 필요가 없다. 성공까지 가야 하는 테스트만 실제로 만들어 넘긴다.
    """
    return {
        "job_name": "AAAAA",
        "scan_ids": scan_ids,
        "destination_connection_id": destination_connection_id,
        "parameters": {"domain_code": "insurance"},
    }


def test_registration_answers_with_the_number_of_targets(db, client: TestClient) -> None:
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf", "/upload/b.pdf"])
    destination_id = _destination(db)
    db.commit()

    answer = client.post("/jobs", json=_body([scan_id], destination_connection_id=destination_id))
    assert answer.status_code == 201, answer.text
    assert answer.json()["file_count"] == 2
    assert answer.json()["status"] == "DRAFT"


def test_an_unknown_scan_is_refused(db, client: TestClient) -> None:
    db.commit()
    answer = client.post("/jobs", json=_body([424242]))
    assert answer.status_code == 404


def test_an_unfinished_scan_is_refused(db, client: TestClient) -> None:
    """진행 중인 스캔의 목록은 아직 확정이 아니다.

    그대로 펼치면 그 뒤에 찾은 파일이 이 Job 에 안 들어가고 아무도 그것을 모른다.
    """
    scan_id = _scan(db, _connection(db, "ftp-dev"), status="running")
    _items(db, scan_id, ["/upload/a.pdf"])
    db.commit()

    answer = client.post("/jobs", json=_body([scan_id]))
    assert answer.status_code == 400


def test_a_scan_with_nothing_selected_is_refused(db, client: TestClient) -> None:
    """대상 0건짜리 Job 을 저장해 두면 시작한 뒤에 닫힌다 — 사용자가 이유를 두 번 찾는다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"], selected=False)
    db.commit()

    answer = client.post("/jobs", json=_body([scan_id]))
    assert answer.status_code == 400


def test_the_secret_never_comes_back(db, client: TestClient) -> None:
    """비밀번호는 `job_connection` 에만 있다. `job.parameters` 에 담으면 여기로 샌다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    destination_id = _destination(db)
    db.commit()

    job_id = client.post(
        "/jobs", json=_body([scan_id], destination_connection_id=destination_id)
    ).json()["job_id"]
    found = client.get(f"/jobs/{job_id}")
    assert found.status_code == 200
    assert _SECRET not in found.text


def test_a_scan_on_a_destination_only_connection_is_refused(db, client: TestClient) -> None:
    """**목적지로 등록한 커넥션을 원천으로 쓸 수 없다.**

    목적지는 입구에서 방향을 보는데 원천은 안 보면 검사가 한쪽만 있는 셈이고,
    적재용으로 등록한 곳을 훑어서 수집 대상으로 삼는 일이 통과한다.
    """
    wrong = _connection(db, "잘못된 원천", direction_type="destination")
    scan_id = _scan(db, wrong)
    _items(db, scan_id, ["/upload/a.pdf"])
    destination_id = _destination(db)
    db.commit()

    answer = client.post("/jobs", json=_body([scan_id], destination_connection_id=destination_id))

    assert answer.status_code == 400, answer.text


def test_an_unknown_destination_connection_is_refused(db, client: TestClient) -> None:
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    db.commit()

    answer = client.post("/jobs", json=_body([scan_id], destination_connection_id=424242))

    assert answer.status_code == 404, answer.text


def test_a_source_connection_cannot_be_the_destination(db, client: TestClient) -> None:
    """**앞 테스트의 거울이다.** 원천으로 등록한 곳에 팩을 보낼 수 없다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    source_only = _connection(db, "원천 전용", direction_type="source")
    db.commit()

    answer = client.post("/jobs", json=_body([scan_id], destination_connection_id=source_only))

    assert answer.status_code == 400, answer.text


def test_the_old_inline_destination_is_refused(db, client: TestClient) -> None:
    """옛 클라이언트가 조용히 통과하지 않는다.

    인라인 `destination` 만 보내면 `destination_connection_id` 가 없어서 422 다.
    거절하지 않으면 목적지 없는 Job 이 만들어지고, 그 사실은 발행 단계에서야 드러난다.
    """
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    db.commit()

    answer = client.post(
        "/jobs",
        json={
            "job_name": "AAAAA",
            "scan_ids": [scan_id],
            "destination": _DESTINATION,
            "parameters": {},
        },
    )

    assert answer.status_code == 422, answer.text
