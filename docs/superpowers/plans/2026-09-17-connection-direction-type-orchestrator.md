# Connection direction_type — ardp-app-orchestrator 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `orc_job_connection.role`을 `direction_type`으로 리네임하고, `POST /jobs`의 `destination`
인라인 객체를 저장된 Connection 참조(`destination_connection_id`)로 바꾼다. 원천 측도 같은
방식으로 검증해 비대칭을 없앤다.

**Architecture:** `2026-09-17-connection-direction-type-connector.md` 계획이 먼저 배포돼
`con_connections.direction_type`이 있어야 이 계획이 동작한다. 오케스트레이터는 그 컬럼을
직접 SQL로 조인해서 읽는다(같은 DB, 다른 스키마 프리픽스 — 새 경계가 아니라 기존 방식 그대로).

**Tech Stack:** FastAPI(python) · psycopg · Postgres 16 · pytest

**Spec:** `docs/superpowers/specs/2026-09-17-connection-direction-type-design.md` §4

**⚠️ 선행 조건:** 커넥터 계획(`2026-09-17-connection-direction-type-connector.md`)의 Task 1
(마이그레이션)이 개발 DB에 먼저 적용돼 있어야 이 계획의 통합 테스트가 돈다. 로컬 테스트는
`integration-tests/conftest.py`가 두 컴포넌트의 `schema/*.sql`을 전부 적용하므로 커넥터
저장소의 `005_direction_type.sql`이 그 폴더에 있기만 하면 자동으로 반영된다.

## Global Constraints

- 설정은 `pydantic-settings`로만 읽는다. `os.getenv` 금지.
- `ardp-app-orchestrator`는 루트 저장소 규칙을 따른다(자체 `CLAUDE.md` 없음). 커밋 전 반드시
  `commit-style` 스킬을 불러 형식(이모지+type, `Co-Authored-By` 금지)을 맞춘다.
- 마이그레이션은 append-only 다. `001~011`은 이미 적용된 파일이라 고치지 않고 `012`부터
  새로 추가한다.
- 통합 테스트는 `integration-tests/conftest.py`의 `db`/`postgres_dsn` 픽스처로 실제 Postgres
  위에서 돈다.
- `ardp-app-orchestrator`가 커넥터 테이블(`con_connections`)을 직접 SQL로 읽는 것은 기존
  관행이다(같은 DB, `orc_`/`con_` 프리픽스로만 소유를 구분). 새 코드도 같은 방식을 따르고,
  형제 컴포넌트를 `import`하지 않는다.

---

## Task 1: `role` → `direction_type` 컬럼 리네임

**Files:**
- Create: `backend/ardp-app-orchestrator/schema/ddl/012_direction_type.sql`
- Modify: `backend/ardp-app-orchestrator/integration-tests/conftest.py`
- Modify: `backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py`
- Modify: `backend/ardp-app-orchestrator/integration-tests/test_job_registration.py`

**Interfaces:** 없음(컬럼 이름만 바뀐다. 값도 API 도 안 바뀐다).

이 Task 는 새 동작이 없는 순수 리네임이라 TDD의 "실패하는 테스트를 먼저 쓴다"가 아니라
"지금 통과하는 테스트가 리네임 뒤에도 통과하는가"를 확인하는 순서로 간다.

- [ ] **Step 1: 지금 테스트가 통과하는지 기준선을 확인한다**

Run: `pytest integration-tests/test_job_registration.py integration-tests/test_job_detail_api.py -v`
Expected: 전부 PASS (지금 상태 기준선).

- [ ] **Step 2: 마이그레이션을 추가한다**

```sql
-- schema/ddl/012_direction_type.sql
-- orc_job_connection.role 을 con_connections.direction_type 과 같은 이름으로 맞춘다.
-- role 이라는 이름이 프론트 lib/auth.ts 의 로그인 사용자 권한 role 과 겹쳐서 헷갈린다.

ALTER TABLE ardp.orc_job_connection RENAME COLUMN role TO direction_type;
```

이 한 줄로 끝난다. `orc_job_connection_source_idx`·`orc_job_connection_destination_idx`(006 이
이미 이 이름으로 바꿔 둠)는 `WHERE role = 'source'` 처럼 컬럼을 참조하는 부분 유니크
인덱스인데, PostgreSQL 은 컬럼을 내부적으로 attnum 으로 추적하므로 `RENAME COLUMN` 한 번으로
그 조건식도 `WHERE direction_type = 'source'`로 자동 갱신된다. 인덱스를 다시 만들 필요가 없다.

`001~011`은 이미 적용된 파일이라 고치지 않는다.

- [ ] **Step 3: `conftest.py`의 `make_connection` 픽스처를 고친다**

`integration-tests/conftest.py:253~269`:

```python
    def _make(
        job_id: int,
        *,
        nm: str,
        connection_type: str = "ftp",
        config: dict | None = None,
        direction_type: str = "source",
    ) -> int:
        from psycopg.types.json import Json

        row = db.execute(
            "INSERT INTO ardp.orc_job_connection"
            " (job_id, direction_type, connection_nm, connection_type, config, secret)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING job_connection_id",
            (job_id, direction_type, nm, connection_type, Json(config or {}), "비밀번호"),
        ).fetchone()
        return int(row["job_connection_id"])
```

- [ ] **Step 4: 호출부를 고친다**

`test_job_detail_api.py:152~156` 부근에서 `role="source"`/`role="destination"`으로 부르는
자리를 `direction_type="source"`/`direction_type="destination"`으로 바꾼다 (`grep -n
"role=" integration-tests/test_job_detail_api.py`로 정확한 위치를 다시 확인한다 — 이 계획을
쓴 시점 이후 파일이 바뀌었을 수 있다).

`test_job_registration.py`의 순수 컬럼 참조 3곳(184~202행, 208~224행, 227~244행의 원천
검사들, 즉 `test_each_run_points_at_the_snapshot_of_its_own_source`·
`test_two_scans_on_one_connection_share_one_snapshot`·`test_the_snapshot_does_not_follow_the_original`)
의 `role = 'source'`를 `direction_type = 'source'`로 바꾼다. **`test_the_destination_comes_from_
the_request`(247~260행)는 여기서 건드리지 않는다** — 그 테스트는 컬럼명뿐 아니라 의미 자체가
Task 2 에서 바뀌므로 거기서 통째로 다시 쓴다.

- [ ] **Step 5: 테스트를 돌려 통과를 확인한다**

Run: `pytest integration-tests/test_job_registration.py integration-tests/test_job_detail_api.py -v`
Expected: 전부 PASS. `test_the_destination_comes_from_the_request`만 여전히 옛 컬럼명(`role`)을
쓰고 있어 실패한다 — Task 2 에서 고칠 때까지는 실패 상태로 둔다(아래 "완료 기준" 참고, 이
Task 단독으로는 그 한 테스트가 빨간 채로 커밋한다는 뜻이 아니라, Task 2 커밋까지 묶어서 하나의
작업 단위로 본다면 이 Task 뒤에 바로 Task 2 를 이어서 진행한다).

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-app-orchestrator/schema/ddl/012_direction_type.sql \
        backend/ardp-app-orchestrator/integration-tests/conftest.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_registration.py
git commit -m "♻️ refactor : orc_job_connection.role을 direction_type으로 리네임

- role 컬럼명을 direction_type으로 변경(값은 그대로)
- make_connection 픽스처와 호출부 갱신
- 원천 측 컬럼 참조 갱신, 목적지 측은 다음 커밋에서 함께 처리"
```

---

## Task 2: `POST /jobs`의 `destination` → `destination_connection_id` 참조 전환

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/ardp_app_orchestrator/api.py`
- Modify: `backend/ardp-app-orchestrator/src/ardp_app_orchestrator/adapters/transitions.py`
- Modify: `backend/ardp-app-orchestrator/integration-tests/test_job_registration.py`
- Modify: `backend/ardp-app-orchestrator/integration-tests/test_job_version_chain.py`
- Modify: `backend/ardp-app-orchestrator/integration-tests/conftest.py`

**Interfaces:**
- Produces: `Transitions.connection_for_destination(connection_id: int) -> ConnectionRef | None`.
  `Transitions.snapshot_destination(job_id: int, destination_connection_id: int) -> int`
  (시그니처가 바뀐다 — 예전엔 `connection_nm`·`connection_type`·`config`·`secret`을 받았다).
  `_check_destination_connection(repo, connection_id) -> JSONResponse | None`.
  `JobIn.destination_connection_id: int` (예전 `destination: DestinationIn` 대체).

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

`test_job_registration.py`의 헬퍼들을 고친다. `_connection()`(49~55행)에 `direction_type`과
`secret`을 명시적으로 받게 한다:

```python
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
        "INSERT INTO ardp.con_connections (name, connection_type, direction_type, config, secret)"
        " VALUES (%s, %s, %s, %s, %s) RETURNING connection_id",
        (name, kind, direction_type, Json(config or _FTP), secret or "pw-" + name),
    ).fetchone()
    return int(row["connection_id"])
```

`_register()`(87~106행)를 고친다:

```python
def _register(
    db, scan_ids: list[int], *, title: str = "테스트", destination_connection_id: int | None = None
) -> int:
    """`create_job` 이 하는 순서 그대로. 사본을 먼저 굳히고 대상을 펼친다."""
    repo = Transitions(db)
    job_id = repo.create_job(title=title, parameters={})
    repo.snapshot_sources(job_id, scan_ids)
    dest_id = destination_connection_id or _connection(
        db, "목적지", config=_DESTINATION["config"], direction_type="destination", secret=_SECRET
    )
    repo.snapshot_destination(job_id, dest_id)
    repo.register_targets(
        job_id=job_id,
        module_id=_module_id(db),
        run_type=first_stage().run_type,
        scan_ids=scan_ids,
        namespace=str(identity.NAMESPACE),
    )
    return job_id
```

`test_the_destination_comes_from_the_request`(247~260행)를 통째로 다시 쓴다:

```python
def test_the_destination_comes_from_the_registered_connection(db) -> None:
    """목적지도 원천처럼 등록된 Connection 에서 사본을 뜬다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    destination_id = _connection(
        db, "목적지", config=_DESTINATION["config"], direction_type="destination", secret=_SECRET
    )
    job_id = _register(db, [scan_id], destination_connection_id=destination_id)

    row = db.execute(
        "SELECT connection_nm, connection_type, config, secret, origin_connection_id"
        "  FROM ardp.orc_job_connection WHERE job_id = %s AND direction_type = 'destination'",
        (job_id,),
    ).fetchone()
    assert row["config"]["base_path"] == "/AAA"
    assert row["secret"] == _SECRET
    assert row["origin_connection_id"] == destination_id
```

`_body()`(317~323행)와 `client`를 쓰는 API 레벨 테스트들을 고친다:

```python
def _body(scan_ids: list[int], *, destination_connection_id: int = 1) -> dict:
    return {
        "job_name": "AAAAA",
        "scan_ids": scan_ids,
        "destination_connection_id": destination_connection_id,
        "parameters": {"domain_code": "insurance"},
    }
```

`destination_connection_id=1`(존재하지 않는 값)이 기본값인 이유는, `_check_scans`가
`_check_destination_connection`보다 먼저 돌아서 스캔이 이미 잘못된 요청(모르는 스캔·안 끝난
스캔·선택 0건)은 목적지 검증까지 안 가기 때문이다. `test_an_unknown_scan_is_refused`·
`test_an_unfinished_scan_is_refused`·`test_a_scan_with_nothing_selected_is_refused`는 이
기본값 그대로 둬도 된다.

성공까지 가야 하는 두 테스트는 실제 목적지를 만들어 넘긴다.
`test_registration_answers_with_the_number_of_targets`:

```python
def test_registration_answers_with_the_number_of_targets(db, client: TestClient) -> None:
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf", "/upload/b.pdf"])
    destination_id = _connection(
        db, "목적지", config=_DESTINATION["config"], direction_type="destination", secret=_SECRET
    )
    db.commit()

    answer = client.post(
        "/jobs", json=_body([scan_id], destination_connection_id=destination_id)
    )
    assert answer.status_code == 201, answer.text
    assert answer.json()["file_count"] == 2
    assert answer.json()["status"] == "DRAFT"
```

`test_the_secret_never_comes_back`도 같은 식으로 `destination_id`를 만들어 넘기게 고친다.

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest integration-tests/test_job_registration.py -v`
Expected: FAIL — `Transitions.snapshot_destination()`이 아직 옛 시그니처(`connection_nm=`
등 키워드 인자)라 `TypeError`가 나거나, `JobIn`에 아직 `destination_connection_id` 필드가
없어서 API 레벨 테스트가 422 로 실패한다.

- [ ] **Step 3: 리포지토리에 `connection_for_destination`을 추가한다**

`src/ardp_app_orchestrator/adapters/transitions.py`에 `snapshot_sources`(1300행)와 나란히
새 데이터클래스와 조회 메서드를 추가한다. 파일 위쪽, `ScanRef`(128~140행) 근처에:

```python
@dataclass(frozen=True, slots=True)
class ConnectionRef:
    """커넥터의 `ardp.con_connections` 한 줄 중 **목적지 검증이 실제로 읽는 것만**."""

    connection_id: int
    name: str
    connection_type: str
    direction_type: str
    config: dict
    secret: str | None
```

`Transitions` 클래스에 메서드 추가:

```python
    def connection_for_destination(self, connection_id: int) -> ConnectionRef | None:
        row = self._conn.execute(
            "SELECT connection_id, name, connection_type, direction_type, config, secret"
            "  FROM ardp.con_connections WHERE connection_id = %(connection_id)s",
            {"connection_id": connection_id},
        ).fetchone()
        if row is None:
            return None
        return ConnectionRef(
            connection_id=int(row["connection_id"]),
            name=row["name"],
            connection_type=row["connection_type"],
            direction_type=row["direction_type"],
            config=row["config"],
            secret=row["secret"],
        )
```

- [ ] **Step 4: `snapshot_destination`을 참조 기반으로 바꾼다**

`transitions.py:1324~1353`(옛 `snapshot_destination`)을 통째로 교체한다:

```python
    def snapshot_destination(self, job_id: int, destination_connection_id: int) -> int:
        """목적지 접속 정보를 Job 사본으로 굳힌다. `job_connection_id` 를 반환한다.

        원천(`snapshot_sources`)과 같은 모양이다. 등록 요청은 이제 `connection_id`
        하나만 주고, 실제 값은 `con_connections`에서 그대로 복사한다.
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_job_connection
                (job_id, direction_type, origin_connection_id, connection_nm,
                 connection_type, config, secret)
            SELECT %(job_id)s, 'destination', c.connection_id, c.name,
                   c.connection_type, c.config, c.secret
              FROM ardp.con_connections c
             WHERE c.connection_id = %(destination_connection_id)s
               AND c.direction_type = 'destination'
              RETURNING job_connection_id
            """,
            {"job_id": job_id, "destination_connection_id": destination_connection_id},
        ).fetchone()
        assert row is not None, (
            f"destination_connection_id={destination_connection_id} 가 없거나 destination "
            "방향이 아니다 — _check_destination_connection 이 먼저 걸렀어야 한다"
        )
        return int(row["job_connection_id"])
```

- [ ] **Step 5: `api.py`를 고친다**

`DestinationIn`(191~220행)을 삭제한다. `JobIn.destination`(240행)을 고친다:

```python
class JobIn(BaseModel):
    job_name: str = Field(description="화면에 보이는 Job 이름", examples=["2026-09 VOC 적재"])
    scan_ids: list[int] = Field(
        min_length=1,
        description="커넥터 `ardp.con_scans.scan_id` 목록. 훑기가 «끝난»(`done`) 스캔만 "
        "받는다 — 진행 중이면 400. 선택 항목이 0건이어도 400",
        examples=[[12, 13]],
    )
    destination_connection_id: int = Field(
        description="목적지로 쓸 Connection 의 번호. 커넥터의 `ardp.con_connections."
        "connection_id` 이고, `direction_type='destination'` 으로 등록된 것이어야 한다",
        examples=[7],
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="컴포넌트의 `parameters` 로 그대로 넘어가는 실행 옵션 (§2.2). "
        "`domain_code` 처럼 뒤쪽 컴포넌트만 아는 키가 담긴다. 오케스트레이터는 읽지 않는다",
        examples=[{"domain_code": "VOC", "ocr": True}],
    )
    # supersedes_job_id 등 나머지 필드는 그대로 둔다.
```

`create_job`(962~1011행)을 고친다:

```python
    @app.post(
        "/jobs",
        status_code=201,
        tags=["job"],
        summary="Job 등록",
        response_model=JobCreatedOut,
        responses=_errors(
            (400, "아직 끝나지 않은 스캔이거나 선택 항목이 0건"),
            (404, "모르는 `scan_ids`, 모르는 `destination_connection_id`, 또는 모르는 "
                  "`supersedes_job_id`"),
            (400, "`destination_connection_id` 가 destination 방향으로 등록된 커넥션이 아니다"),
            (503, "모듈 카탈로그가 비었다 — `migrate` 가 안 돌았다"),
        ),
    )
    def create_job(body: JobIn) -> JobCreatedOut | JSONResponse:
        """Job 을 `DRAFT` 로 만들고 1단계 run 을 `REGISTERED` 로 등록합니다.

        접속 정보는 이때 `ardp.orc_job_connection` 에 사본으로 굳는다. 원천과 목적지
        둘 다 등록된 Connection 을 참조하며, 사용자가 나중에 그 Connection 을 고치거나
        지워도 이 Job 은 등록할 때의 그 정보로 끝까지 돈다.
        """
        stage = first_stage()
        with open_repo() as repo:
            module = repo.module(stage.component_nm, stage.module_nm)
            if module is None:
                return _refuse(
                    503,
                    f"카탈로그에 {stage.component_nm}/{stage.module_nm} 이 없다 — "
                    "migrate 가 안 돌았다",
                )
            refused = _check_scans(repo, body.scan_ids)
            if refused is not None:
                return refused
            refused = _check_destination_connection(repo, body.destination_connection_id)
            if refused is not None:
                return refused
            if body.supersedes_job_id is not None and repo.job(body.supersedes_job_id) is None:
                return _refuse(404, f"모르는 job: supersedes_job_id={body.supersedes_job_id}")

            job_id = repo.create_job(
                title=body.job_name,
                parameters=body.parameters,
                supersedes_job_id=body.supersedes_job_id,
            )
            repo.snapshot_sources(job_id, body.scan_ids)
            repo.snapshot_destination(job_id, body.destination_connection_id)
            made = repo.register_targets(
                job_id=job_id,
                module_id=module.module_id,
                run_type=stage.run_type,
                scan_ids=body.scan_ids,
                namespace=str(identity.NAMESPACE),
            )
            repo.commit()
        return JobCreatedOut(job_id=job_id, status=JobStatus.DRAFT, file_count=made)
```

`_destination_nm()`(2192~2200행)을 삭제한다. `_check_destination_connection`을 `_check_scans`
바로 뒤(2189행 다음)에 추가한다:

```python
def _check_destination_connection(repo: Any, connection_id: int) -> JSONResponse | None:
    """등록 «전» 거절할 것. 통과하면 `None`.

    `_check_scans` 와 같은 이유로 여기서 안 거르면 사용자가 이유를 두 번 찾는다.
    """
    found = repo.connection_for_destination(connection_id)
    if found is None:
        return _refuse(404, f"모르는 destination_connection_id: {connection_id}")
    if found.direction_type != "destination":
        return _refuse(
            400, f"destination 용으로 등록된 커넥션이 아니다: {connection_id}"
        )
    return None
```

- [ ] **Step 6: `test_job_version_chain.py`도 고친다**

`conftest.py`에 `connection` 픽스처를 새로 추가한다 (`make_connection` 픽스처 바로 아래,
271행 뒤):

```python
@pytest.fixture()
def connection(db):
    """커넥터의 `ardp.con_connections` 에 행 하나를 놓는다. 남의 테이블이라 SQL 을 직접 쓴다."""

    def _make(
        name: str,
        *,
        connection_type: str = "ftp",
        direction_type: str = "source",
        config: dict | None = None,
        secret: str | None = None,
    ) -> int:
        from psycopg.types.json import Json

        row = db.execute(
            "INSERT INTO ardp.con_connections"
            " (name, connection_type, direction_type, config, secret)"
            " VALUES (%s, %s, %s, %s, %s) RETURNING connection_id",
            (name, connection_type, direction_type, Json(config or {}), secret),
        ).fetchone()
        return int(row["connection_id"])

    return _make
```

`test_job_version_chain.py`의 `_published_job()`(31~79행)을 고친다. 시그니처에 `connection`
콜백을 받게 하고, 안에서 목적지 Connection 을 먼저 만든다:

```python
from collections.abc import Callable


def _published_job(
    repo: Transitions,
    settings: OrchestratorSettings,
    title: str,
    connection: Callable[..., int],
    *,
    supersedes=None,
):
    """봉인 → 발행까지 끝난 Job 하나. 발행 run 은 목적지 사본을 가리킨다."""
    job_id = repo.create_job(title=title, parameters={}, supersedes_job_id=supersedes)
    destination_connection_id = connection(
        "목적지", direction_type="destination", config={"host": "ftp.example", "port": 21}
    )
    destination = repo.snapshot_destination(job_id, destination_connection_id)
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
```

이 함수 밑부분(`assert repo.start_job(job_id)` 이후)은 원래 코드(31~79행)와 완전히 같다 —
위에 바뀐 부분(목적지 Connection 을 먼저 만들고 `snapshot_destination`을 새 시그니처로
부르는 부분)만 실제 변경이다.

이 파일 안에서 `_published_job(repo, settings, ...)`를 부르는 모든 자리와, 그 자리를 감싼
테스트 함수의 인자 목록에 `connection` 픽스처를 추가한다. 정확한 호출부 전부를 찾으려면:

Run: `grep -n "_published_job(" backend/ardp-app-orchestrator/integration-tests/test_job_version_chain.py`

나오는 각 호출을 `_published_job(repo, settings, "v1", connection)` 형태로 고치고, 그 값을
쓰는 테스트 함수 시그니처(`def test_...(db, postgres_dsn) -> None:` 형태)에 `connection`을
추가한다(`def test_...(db, postgres_dsn, connection) -> None:`). pytest 가 같은 이름의
픽스처를 자동으로 주입하므로 import 는 따로 필요 없다.

`test_a_job_that_supersedes_an_unknown_job_is_refused`(165행 부근)의 인라인 페이로드도
고친다:

```python
    answer = client.post(
        "/jobs",
        json={
            "job_name": "x",
            "scan_ids": [scan_id],
            "destination_connection_id": 1,
            "supersedes_job_id": 424242,
            "parameters": {},
        },
    )
    assert answer.status_code == 404
```

(이 테스트는 `supersedes_job_id` 검사가 목적지 검사보다 늦게 도는지 먼저 확인해야 한다 —
Step 5 의 `create_job` 순서를 보면 `_check_destination_connection`이 `supersedes_job_id`
확인보다 먼저 돈다. 그래서 `destination_connection_id: 1`이 실제로 없는 값이면 404가 나긴
하지만 그 사유가 `supersedes_job_id` 때문인지 `destination_connection_id` 때문인지
애매해진다. 이 테스트가 원래 확인하려던 것(모르는 `supersedes_job_id`가 404)을 정확히
지키려면, 먼저 실제 목적지 Connection 을 하나 만들어 넘긴다:)

```python
def test_a_job_that_supersedes_an_unknown_job_is_refused(db, client, connection) -> None:
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/a.pdf"])
    destination_id = connection("목적지", direction_type="destination")
    db.commit()

    answer = client.post(
        "/jobs",
        json={
            "job_name": "x",
            "scan_ids": [scan_id],
            "destination_connection_id": destination_id,
            "supersedes_job_id": 424242,
            "parameters": {},
        },
    )
    assert answer.status_code == 404
```

> 이 테스트가 `test_job_registration.py`의 `_connection`·`_scan`·`_items` 헬퍼를 쓰는지,
> 아니면 이 파일 자체에 비슷한 헬퍼가 따로 있는지 구현 시점에 파일을 열어 확인한다. 없으면
> `test_job_registration.py`의 것을 `from test_job_registration import _connection, _scan,
> _items`로 재사용하거나, 이 파일에도 같은 모양으로 복제한다 — 두 파일 다 pytest 가 파일
> 이름으로 모듈을 구분하므로 이름 충돌은 없다(파일 헤더 docstring 참고).

- [ ] **Step 7: 테스트를 돌려 통과를 확인한다**

Run: `pytest integration-tests/test_job_registration.py integration-tests/test_job_version_chain.py -v`
Expected: 전부 PASS.

- [ ] **Step 8: 전체 스위트를 돌린다**

Run: `pytest integration-tests/ tests/ -v`
Expected: 전부 PASS. `tests/unit/test_job_versions.py`의 `_version(..., destination=
"ftp.example:21")`은 표시용 이름 문자열이라 이 변경과 무관하니 그대로 둔다 — 실패하면
그 가정이 틀렸다는 뜻이니 그 파일을 열어 실제로 무엇을 테스트하는지 다시 확인한다.

- [ ] **Step 9: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/ardp_app_orchestrator/api.py \
        backend/ardp-app-orchestrator/src/ardp_app_orchestrator/adapters/transitions.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_registration.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_version_chain.py \
        backend/ardp-app-orchestrator/integration-tests/conftest.py
git commit -m "✨ feat : POST /jobs의 destination을 저장된 Connection 참조로 전환

- DestinationIn 삭제, JobIn.destination_connection_id 로 교체
- snapshot_destination이 con_connections를 직접 조인해 사본을 뜨도록 변경
- _check_destination_connection 사전 검사 추가
- 관련 테스트 전부 참조 기반으로 재작성"
```

---

## Task 3: 원천 측 대칭 검증 — `direction_type` 이 `source` 인지 확인

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/ardp_app_orchestrator/adapters/transitions.py`
- Modify: `backend/ardp-app-orchestrator/src/ardp_app_orchestrator/api.py`
- Modify: `backend/ardp-app-orchestrator/integration-tests/test_job_registration.py`

**Interfaces:**
- Produces: `ScanRef.connection_direction_type: str` (신규 필드).

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

`test_job_registration.py`에 새 테스트를 추가한다:

```python
def test_a_scan_on_a_destination_only_connection_is_refused(db, client: TestClient) -> None:
    """direction_type='destination' 으로 등록한 커넥션은 원천으로 못 쓴다."""
    connection_id = _connection(db, "잘못된 원천", direction_type="destination")
    scan_id = _scan(db, connection_id)
    _items(db, scan_id, ["/upload/a.pdf"])
    destination_id = _connection(
        db, "목적지", config=_DESTINATION["config"], direction_type="destination", secret=_SECRET
    )
    db.commit()

    answer = client.post(
        "/jobs", json=_body([scan_id], destination_connection_id=destination_id)
    )
    assert answer.status_code == 400
```

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest integration-tests/test_job_registration.py::test_a_scan_on_a_destination_only_connection_is_refused -v`
Expected: FAIL — 지금은 이 검사가 없어서 201 이 난다.

- [ ] **Step 3: `ScanRef`에 필드를 추가한다**

`transitions.py:128~141`:

```python
@dataclass(frozen=True, slots=True)
class ScanRef:
    """커넥터의 `ardp.con_scans` 한 줄 중 **등록이 실제로 읽는 것만**."""

    scan_id: int
    status: str
    connection_id: int
    connection_direction_type: str
    selected_count: int
```

- [ ] **Step 4: `scans_for_registration`의 SQL 에 조인을 더한다**

`transitions.py:1273~1298`:

```python
    def scans_for_registration(self, scan_ids: Sequence[int]) -> list[ScanRef]:
        """등록 «전» 검증에 필요한 것만 — 상태와 선택 건수, 그리고 어느 커넥션인가.

        `con_connections` 를 조인해서 그 커넥션이 실제로 source 용인지도 같이 본다.
        여기서 안 거르면 destination 전용 커넥션도 스캔해서 원천으로 쓸 수 있다.
        """
        rows = self._conn.execute(
            """
            SELECT s.scan_id, s.status, s.connection_id, c.direction_type AS connection_direction_type,
                   count(*) FILTER (WHERE i.is_selected) AS selected_count
              FROM ardp.con_scans s
              JOIN ardp.con_connections c ON c.connection_id = s.connection_id
              LEFT JOIN ardp.con_scan_items i ON i.scan_id = s.scan_id
             WHERE s.scan_id = ANY(%(scan_ids)s)
             GROUP BY s.scan_id, s.status, s.connection_id, c.direction_type
            """,
            {"scan_ids": list(scan_ids)},
        ).fetchall()
        return [
            ScanRef(
                scan_id=int(r["scan_id"]),
                status=str(r["status"]),
                connection_id=int(r["connection_id"]),
                connection_direction_type=str(r["connection_direction_type"]),
                selected_count=int(r["selected_count"]),
            )
            for r in rows
        ]
```

- [ ] **Step 5: `_check_scans`에 검사를 추가한다**

`api.py:2170~2189`:

```python
def _check_scans(repo: Any, scan_ids: list[int]) -> JSONResponse | None:
    """등록 «전」 거절할 것. 통과하면 `None`."""
    found = {s.scan_id: s for s in repo.scans_for_registration(scan_ids)}
    missing = [i for i in scan_ids if i not in found]
    if missing:
        return _refuse(404, f"모르는 스캔: {missing}")

    unfinished = sorted(s.scan_id for s in found.values() if s.status != SCAN_DONE)
    if unfinished:
        return _refuse(400, f"아직 끝나지 않은 스캔: {unfinished}")

    wrong_direction = sorted(
        s.scan_id for s in found.values() if s.connection_direction_type != "source"
    )
    if wrong_direction:
        return _refuse(400, f"source 용으로 등록된 커넥션이 아닌 스캔: {wrong_direction}")

    if not sum(s.selected_count for s in found.values()):
        return _refuse(400, "선택된 항목이 0건 — 대상 없는 Job 은 만들지 않는다")
    return None
```

- [ ] **Step 6: 테스트를 돌려 통과를 확인한다**

Run: `pytest integration-tests/test_job_registration.py -v`
Expected: 전부 PASS.

- [ ] **Step 7: 전체 스위트를 돌린다**

Run: `pytest integration-tests/ tests/ -v`
Expected: 전부 PASS.

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/ardp_app_orchestrator/adapters/transitions.py \
        backend/ardp-app-orchestrator/src/ardp_app_orchestrator/api.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_registration.py
git commit -m "🐛 fix : 원천 커넥션도 direction_type='source' 인지 검증

- ScanRef에 connection_direction_type 추가
- scans_for_registration이 con_connections를 조인해 방향을 같이 조회
- _check_scans가 destination 전용 커넥션을 원천으로 쓰는 걸 거절"
```

---

## Task 4: 계약 문서 갱신

**Files:**
- Modify: `contracts/interface.md`

**Interfaces:** 없음(문서만).

- [ ] **Step 1: OR-IF-003 요청 필드 표를 고친다**

`contracts/interface.md`의 `destination`·`destination.connection_type`·`destination.config`·
`destination.secret` 네 행(구현 시점 기준 188~191행 부근, 정확한 줄은 `grep -n
"| \`destination"` 로 다시 찾는다)을 지우고 한 행으로 교체한다:

```markdown
| `destination_connection_id` | `integer` | ✅ | 목적지로 쓸 Connection 의 번호. 커넥터의 `ardp.con_connections.connection_id` 이고, `direction_type='destination'` 으로 등록된 것이어야 한다. 모르는 값이면 404, destination 방향이 아니면 400 |
```

`OR-IF-003` 요약 행(142행 부근)의 "접속 정보는 등록 시점에 사본으로 고정한다"는 그대로 두되,
바로 아래 §4 상세 설명에서 "미리 등록해 두는 것이 아니라 Job 마다 정한다" 문장이 있던 자리를
지운다. 그 반대(미리 등록해 둔 Connection 을 참조한다)가 됐기 때문이다.

- [ ] **Step 2: `role` 을 참조하는 나머지 설명을 고친다**

`grep -n "role = '" contracts/interface.md`로 남은 자리를 전부 찾아 `direction_type = '...'`
로 바꾼다. `OR-IF-012`(Job 커넥션 조회) 설명의 `role = 'source'`도 포함된다.

- [ ] **Step 3: 계약 검사를 돌린다**

Run: `make check` (루트에서, 계약 테스트가 있다면) 또는 관련 컴포넌트 테스트만.
Expected: PASS.

- [ ] **Step 4: 커밋**

```bash
git add contracts/interface.md
git commit -m "📝 docs : Job 등록 계약 문서에 destination_connection_id 반영

- OR-IF-003 destination 필드를 destination_connection_id로 교체
- role 참조를 direction_type으로 갱신"
```

---

## 완료 기준

- [ ] `pytest integration-tests/ tests/` (ardp-app-orchestrator) 전부 PASS.
- [ ] `make check` (루트) PASS.
- [ ] `POST /jobs`에 인라인 `destination`을 보내면 422(스키마에 그 필드가 없다).
- [ ] 모르는 `destination_connection_id`면 404, `direction_type='source'`인 커넥션을
      목적지로 보내면 400.
- [ ] `direction_type='destination'`인 커넥션을 `scan_ids`가 가리키면 400.
- [ ] 커넥터 계획(2026-09-17-connection-direction-type-connector.md)이 먼저 배포돼 있지 않으면
      이 계획의 통합 테스트가 `column "direction_type" does not exist`로 실패한다 — 이건
      배포 순서를 지키라는 신호이지 이 계획의 버그가 아니다.
