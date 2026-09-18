# Connection direction_type — ardp-connector 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `ardp-connector` 의 `con_connections` 에 `direction_type`(source/destination) 을 추가하고,
등록 시점에 그 방향으로 실제 쓸 수 있는지(읽기/쓰기 권한) 검증하는 기능을 만든다.

**Architecture:** DB 컬럼 하나(`direction_type`) + 드라이버 프로토콜에 메서드 둘(`supported_directions`
속성, `verify_direction` 메서드)을 더한다. 유형별 분기는 전부 `drivers/ftp.py`·`drivers/postgres.py`
안에서 끝나고, `services/connections.py`는 드라이버를 부르기만 한다.

**Tech Stack:** FastAPI · Pydantic v2 · asyncpg · Postgres 16 · ftplib(표준 라이브러리) · pytest ·
testcontainers(또는 로컬 Postgres)

**Spec:** `docs/superpowers/specs/2026-09-17-connection-direction-type-design.md` §3, §5

## Global Constraints

- 설정은 `pydantic-settings`로만 읽는다. `os.getenv` 금지 (루트 CLAUDE.md 규칙 1).
- 유형별 분기(`if connection_type == ...`)는 `drivers/` 밖에 만들지 않는다 (루트 CLAUDE.md 규칙 5).
- 커밋은 루트 `commit-style` 스킬을 따른다 — `<이모지> <type> : <명사형 제목>` 에 명사형
  불릿, 구분자는 가운뎃점(`·`), `Co-Authored-By`·`Claude-Session` 꼬리말 금지.
  `backend/ardp-connector/CLAUDE.md` 의 "커밋 메시지" 절은 제목·본문 형식만 정하고
  이모지는 언급하지 않으므로, 둘은 어긋나지 않는다. 범위 접두사(`(connector)`)는 경로가
  이미 말해 주므로 붙이지 않는다. **아래 각 Task 에 적힌 커밋 명령은 이모지가 빠져 있다 —
  그대로 쓰지 말고 스킬을 불러 형식을 맞춘다.**
- 문장·주석은 이 컴포넌트 `CLAUDE.md`의 문체 규칙(서술어로 끝내기, `«»`/`「」` 대신 백틱, 줄표
  대신 문장 분리, 비유어휘 금지)을 따른다.
- 통합 테스트는 실제 Postgres 위에서 돈다(`CONNECTOR_TEST_PG_DSN` 또는 testcontainers). 매 테스트가
  `DROP SCHEMA ardp CASCADE` 뒤 마이그레이션을 다시 적용한다.
- 마이그레이션은 append-only 다. `001~004`(그리고 이 계획이 추가하는 `005`)는 한 번 머지되면
  다시 고치지 않는다.

---

## Task 1: `direction_type` 마이그레이션과 저장소 계층

**Files:**
- Create: `backend/ardp-connector/schema/005_direction_type.sql`
- Modify: `backend/ardp-connector/src/domain.py`
- Modify: `backend/ardp-connector/src/repositories/connections.py`
- Test: `backend/ardp-connector/tests/integration/test_create_connection.py`

**Interfaces:**
- Produces: `Connection.direction_type: str` (도메인 객체 필드). `ConnectionRepository.insert(...,
  direction_type: str)`. `ConnectionRepository.list_page(..., direction_type: str = "")`.

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

`test_create_connection.py`의 `body()`를 고치고, 새 테스트를 더한다.

```python
def body(**over) -> dict:
    payload = {
        "name": "고객상담 NAS",
        "connection_type": "ftp",
        "direction_type": "source",
        "config": {
            "host": "ftp.company.internal",
            "port": 21,
            "base_path": "/incoming/data",
            "username": "data_user",
        },
        "secret": "hunter2",
    }
    payload.update(over)
    return payload


@pytest.mark.asyncio
async def test_direction_type_is_stored(client: TestClient, pool: asyncpg.Pool):
    created = client.post("/connections", json=body()).json()

    stored = await pool.fetchval(
        "SELECT direction_type FROM ardp.con_connections WHERE connection_id = $1::bigint",
        created["connection_id"],
    )

    assert stored == "source"
```

- [ ] **Step 2: 테스트가 실패하는지 확인한다**

Run: `pytest tests/integration/test_create_connection.py -v` (연결된 DB 필요)
Expected: `test_direction_type_is_stored`가 `KeyError`나 컬럼 없음으로 실패한다. 기존 테스트들은
`body()`가 이미 고쳐졌으므로 이 시점엔 여전히 통과해야 한다(마이그레이션·API 양쪽 다 아직
`direction_type`을 모르므로 낯선 키는 `ConnectionCreate`가 `extra` 기본 설정에 따라 무시되거나
아직 검증되지 않는다 — Task 2에서 필수 필드로 만들기 전까지는 낯선 키가 있어도 201이 나온다).

- [ ] **Step 3: 마이그레이션을 추가한다**

```sql
-- schema/005_direction_type.sql
-- 이 커넥션이 원천(source)용인지 목적지(destination)용인지 나타낸다.
-- 기존 행은 전부 수집 원천으로만 쓰였으므로 DEFAULT 'source' 로 백필한다.

ALTER TABLE ardp.con_connections
    ADD COLUMN direction_type text NOT NULL DEFAULT 'source'
        CHECK (direction_type IN ('source', 'destination'));

CREATE INDEX IF NOT EXISTS con_connections_by_direction
    ON ardp.con_connections (direction_type);
```

- [ ] **Step 4: `domain.Connection`에 필드를 더한다**

`src/domain.py`의 `Connection` 데이터클래스에 한 줄 추가한다 (`connection_type` 바로 아래):

```python
@dataclass(frozen=True)
class Connection:
    connection_id: int
    name: str
    connection_type: str
    direction_type: str
    config: dict[str, Any]
    description: str
    status: ConnectionStatus
    last_tested_at: datetime | None
    last_latency_ms: int | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
```

- [ ] **Step 5: 저장소 계층을 고친다**

`src/repositories/connections.py`를 고친다. `_INSERT`:

```python
_INSERT = """
INSERT INTO ardp.con_connections
    (name, connection_type, direction_type, config, secret, description, status)
VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7)
RETURNING *
"""
```

`insert()`:

```python
async def insert(
    self,
    *,
    name: str,
    connection_type: str,
    direction_type: str,
    config: dict[str, Any],
    secret: str | None,
    description: str,
) -> Connection:
    try:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                _INSERT,
                name,
                connection_type,
                direction_type,
                json.dumps(config),
                secret,
                description,
                str(ConnectionStatus.UNVERIFIED),
            )
    except asyncpg.UniqueViolationError as exc:
        raise DuplicateName(f"이미 같은 이름의 커넥션이 있다: {name}") from exc

    assert row is not None
    return _connection_of(row)
```

`_connection_of()`에 매핑 한 줄 추가:

```python
def _connection_of(row: asyncpg.Record) -> Connection:
    return Connection(
        connection_id=row["connection_id"],
        name=row["name"],
        connection_type=row["connection_type"],
        direction_type=row["direction_type"],
        config=json.loads(row["config"]) if isinstance(row["config"], str) else row["config"],
        description=row["description"],
        status=ConnectionStatus(row["status"]),
        last_tested_at=row["last_tested_at"],
        last_latency_ms=row["last_latency_ms"],
        last_error=row["last_error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
```

`_filters()`와 `list_page()`에 `direction_type` 필터를 더한다 (`connection_type` 필터와 같은 모양):

```python
def _filters(
    q: str, connection_type: str, direction_type: str, status: str
) -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if q:
        params.append(f"%{like_safe(q)}%")
        clauses.append(f"(name ILIKE ${len(params)} OR config::text ILIKE ${len(params)})")
    if connection_type:
        params.append(connection_type)
        clauses.append(f"connection_type = ${len(params)}")
    if direction_type:
        params.append(direction_type)
        clauses.append(f"direction_type = ${len(params)}")
    if status:
        params.append(status)
        clauses.append(f"status = ${len(params)}")

    return clauses, params
```

`list_page()` 시그니처와 `_filters()` 호출부에 `direction_type: str = ""` 를 더한다.

- [ ] **Step 6: 기존 테스트 fixture를 전부 고친다**

`insert()`가 이제 `direction_type` 키워드 인자를 요구하므로, 이걸 직접 호출하는 자리를 고친다.

`tests/integration/test_scan_repository.py`(18~30행)의 `scan` fixture:

```python
await connections.insert(
    name="고객상담 NAS",
    connection_type="ftp",
    direction_type="source",
    config={...},
    secret=None,
    description="",
)
```

`POST /connections`로 커넥션을 만드는 다른 파일들은 Task 2에서 `direction_type` 이 API 레벨에서
필수가 되면서 같이 고친다 (지금 이 Task 는 DB·저장소 계층만 바꾸고, API 스키마는 아직 손대지
않았으므로 `POST /connections` 경로의 테스트는 이 Task 시점엔 계속 통과한다).

- [ ] **Step 7: 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/integration/test_create_connection.py tests/integration/test_scan_repository.py -v`
Expected: 전부 PASS.

- [ ] **Step 8: 커밋**

`commit-style` 스킬을 먼저 부른 뒤:

```bash
git add backend/ardp-connector/schema/005_direction_type.sql \
        backend/ardp-connector/src/domain.py \
        backend/ardp-connector/src/repositories/connections.py \
        backend/ardp-connector/tests/integration/test_create_connection.py \
        backend/ardp-connector/tests/integration/test_scan_repository.py
git commit -m "feat : con_connections direction_type 컬럼 추가"
```

---

## Task 2: `direction_type` API 필수화 + 기존 테스트 전부 수정

**Files:**
- Modify: `backend/ardp-connector/src/schemas.py`
- Modify: `backend/ardp-connector/src/services/connections.py`
- Modify: `backend/ardp-connector/src/api/connections.py`
- Modify (fixture만, `direction_type` 추가): `tests/integration/test_update_connection.py`,
  `tests/integration/test_list_connections.py`, `tests/integration/test_create_scan.py`,
  `tests/integration/test_scan_items.py`, `tests/integration/test_run_scan.py`,
  `tests/integration/test_rerun_scan.py`, `tests/integration/test_cancel_scan.py`,
  `tests/integration/test_probe.py`(실제 `/connections` 등록 호출 3곳만)
- Test: `backend/ardp-connector/tests/integration/test_create_connection.py` (필수 필드 테스트 추가)

**Interfaces:**
- Consumes: Task 1의 `ConnectionRepository.insert(..., direction_type: str)`.
- Produces: `ConnectionCreate.direction_type: str`(필수). `ConnectionOut.direction_type: str`.
  `ConnectionService.create(..., direction_type: str)`. `GET /connections?direction_type=`.

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

```python
def test_direction_type_is_required(client: TestClient):
    payload = body()
    del payload["direction_type"]

    response = client.post("/connections", json=payload)

    assert response.status_code == 422


def test_direction_type_comes_back_in_the_response(client: TestClient):
    created = client.post("/connections", json=body()).json()

    assert created["direction_type"] == "source"
```

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest tests/integration/test_create_connection.py::test_direction_type_is_required -v`
Expected: FAIL (지금은 필수가 아니라서 201이 난다).

- [ ] **Step 3: `schemas.py`를 고친다**

`ConnectionCreate`에 필드 추가 (`connection_type` 바로 아래):

```python
class ConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    connection_type: str
    direction_type: str
    config: dict[str, Any] = Field(default_factory=dict)
    secret: str | None = None
    description: str = ""
```

`ConnectionOut`에 필드와 매핑 추가:

```python
class ConnectionOut(BaseModel):
    connection_id: int
    name: str
    connection_type: str
    direction_type: str
    config: dict[str, Any]
    description: str
    status: str
    info_primary: str
    info_secondary: str
    last_tested_at: datetime | None
    last_latency_ms: int | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, connection: Connection, info: ConnectionInfo) -> ConnectionOut:
        return cls(
            connection_id=connection.connection_id,
            name=connection.name,
            connection_type=connection.connection_type,
            direction_type=connection.direction_type,
            config=connection.config,
            description=connection.description,
            status=str(connection.status),
            info_primary=info.primary,
            info_secondary=info.secondary,
            last_tested_at=connection.last_tested_at,
            last_latency_ms=connection.last_latency_ms,
            last_error=connection.last_error,
            created_at=connection.created_at,
            updated_at=connection.updated_at,
        )
```

- [ ] **Step 4: `services/connections.py`의 `create()`를 고친다**

```python
async def create(
    self,
    *,
    name: str,
    connection_type: str,
    direction_type: str,
    config: dict[str, Any],
    secret: str | None,
    description: str,
) -> Connection:
    driver = get_driver(connection_type)
    validated = self._validate(driver, config)

    return await self._repository.insert(
        name=name,
        connection_type=connection_type,
        direction_type=direction_type,
        config=validated.model_dump(mode="json"),
        secret=secret,
        description=description,
    )
```

`list_page()` 시그니처에 `direction_type: str = ""` 를 더하고 그대로 저장소로 넘긴다.

- [ ] **Step 5: `api/connections.py`를 고친다**

`create_connection`:

```python
connection = await service.create(
    name=payload.name,
    connection_type=payload.connection_type,
    direction_type=payload.direction_type,
    config=payload.config,
    secret=payload.secret,
    description=payload.description,
)
```

`list_connections`에 쿼리 파라미터 추가:

```python
async def list_connections(
    q: str = "",
    connection_type: str = "",
    direction_type: str = "",
    status_filter: str = Query(default="", alias="status"),
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ConnectionService = Depends(get_connection_service),
    settings: Settings = Depends(get_settings_dep),
) -> ConnectionPage:
    ...
    found = await service.list_page(
        q=q,
        connection_type=connection_type,
        direction_type=direction_type,
        status=status_filter,
        page=page,
        size=resolved_size,
    )
```

- [ ] **Step 6: 실패했던 테스트가 통과하는지 확인한다**

Run: `pytest tests/integration/test_create_connection.py -v`
Expected: PASS. 이 시점부터는 `direction_type` 없이 `POST /connections`를 부르는 다른 테스트
파일이 전부 422로 깨진다 — 다음 스텝에서 고친다.

- [ ] **Step 7: 나머지 테스트 fixture를 고친다**

아래 파일 각각에서 `POST /connections`(또는 그 안의 커넥션 생성 payload)에 `"direction_type":
"source"`를 추가한다.

`tests/integration/test_update_connection.py` — `make()`(23~39행)와 137~149행의 인라인 payload
둘 다:

```python
def make(**over) -> dict:
    payload = {
        "name": "고객상담 NAS",
        "connection_type": "ftp",
        "direction_type": "source",
        "config": {"host": "ftp.company.internal", "port": 21,
                    "base_path": "/incoming/data", "username": "data_user"},
        "secret": "hunter2",
    }
    payload.update(over)
    return payload
```

`tests/integration/test_list_connections.py` — 같은 모양의 `make()`(23~39행)에 동일하게 추가.

`tests/integration/test_create_scan.py` — `connection_id` fixture(24~41행)와 인라인 중복
2곳(67~80행, 103~116행) 전부에 `"direction_type": "source"` 추가.

`tests/integration/test_scan_items.py` — 49행 부근과 283행, 두 인라인 딕셔너리에
`"direction_type": "source"` 추가.

`tests/integration/test_run_scan.py` — `make_connection()`(44행부터)의 payload에 추가.

`tests/integration/test_rerun_scan.py` — `connection_id` fixture(40행부터)의 payload에 추가.

`tests/integration/test_cancel_scan.py` — `make_scan()`(35행부터)의 payload에 추가.

`tests/integration/test_probe.py` — 실제로 `POST /connections`를 부르는 3곳(215~221행,
238~244행, 295~301행)에만 추가한다. `POST /connections/test`를 부르는 나머지 호출(약 9곳)은
`ProbeRequest` 스키마라 이 변경과 무관하니 손대지 않는다.

- [ ] **Step 8: 전체 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/ -v`
Expected: 전부 PASS. `test_list_snapshot.py`(24~31행, 원시 SQL로 `INSERT INTO con_connections`)
는 컬럼을 지정하지 않으므로 DB `DEFAULT 'source'`가 그대로 적용돼 손 안 대도 통과한다.
`test_connection_types.py`·`test_problem_shape.py`·`test_rules.py`·`test_drivers.py`는 이
변경과 무관하니 그대로 둔다.

- [ ] **Step 9: 커밋**

```bash
git add backend/ardp-connector/src/schemas.py \
        backend/ardp-connector/src/services/connections.py \
        backend/ardp-connector/src/api/connections.py \
        backend/ardp-connector/tests/integration/test_create_connection.py \
        backend/ardp-connector/tests/integration/test_update_connection.py \
        backend/ardp-connector/tests/integration/test_list_connections.py \
        backend/ardp-connector/tests/integration/test_create_scan.py \
        backend/ardp-connector/tests/integration/test_scan_items.py \
        backend/ardp-connector/tests/integration/test_run_scan.py \
        backend/ardp-connector/tests/integration/test_rerun_scan.py \
        backend/ardp-connector/tests/integration/test_cancel_scan.py \
        backend/ardp-connector/tests/integration/test_probe.py
git commit -m "feat : 커넥션 등록 API direction_type 필수 필드화"
```

---

## Task 3: `Driver` 프로토콜에 `supported_directions` 추가 — 유형별 방향 제한

**Files:**
- Modify: `backend/ardp-connector/src/drivers/base.py`
- Modify: `backend/ardp-connector/src/drivers/ftp.py`
- Modify: `backend/ardp-connector/src/drivers/postgres.py`
- Modify: `backend/ardp-connector/src/errors.py`
- Modify: `backend/ardp-connector/src/services/connections.py`
- Test: `backend/ardp-connector/tests/integration/test_create_connection.py`

**Interfaces:**
- Produces: `Driver.supported_directions: frozenset[str]`. 새 예외
  `UnsupportedDirection(ConnectorError)`, `code="unsupported_direction"`, `status=400`.

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

```python
def test_postgres_cannot_be_a_destination(client: TestClient):
    response = client.post(
        "/connections",
        json=body(
            connection_type="postgres",
            direction_type="destination",
            config={
                "host": "db.company.internal",
                "database": "customer_db",
                "schema_name": "public",
                "username": "readonly_user",
            },
        ),
    )

    assert response.status_code == 400
    assert response.json()["code"] == "unsupported_direction"
```

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest tests/integration/test_create_connection.py::test_postgres_cannot_be_a_destination -v`
Expected: FAIL (지금은 이 제약이 없어서 스키마 검증 단계에서 다른 이유로 실패하거나, 아직
`schema_name`이 없어서 422가 난다 — 어느 쪽이든 400/`unsupported_direction`은 아니다).

- [ ] **Step 3: 예외 클래스를 추가한다**

`src/errors.py`에 추가:

```python
class UnsupportedDirection(ConnectorError):
    """이 커넥션 유형은 그 방향(source/destination)으로 쓸 수 없다.

    예: PostgreSQL 은 destination 이 될 수 없다. 팩은 파일이고, 목적지로
    쓸 수 있는 것도 파일을 받는 유형뿐이기 때문이다.
    """

    code = "unsupported_direction"
    status = 400
```

- [ ] **Step 4: `Driver` 프로토콜에 속성을 추가한다**

`src/drivers/base.py`의 `Driver` 프로토콜에 클래스 속성 하나 추가:

```python
class Driver(Protocol):
    connection_type: str
    label: str
    config_model: type[BaseModel]
    #: 이 유형이 어느 방향(source/destination)으로 쓰일 수 있는지. PostgreSQL 처럼
    #: 파일을 받을 수 없는 유형은 destination 을 뺀다.
    supported_directions: frozenset[str]
```

`src/drivers/ftp.py`의 `FtpDriver`에 추가:

```python
class FtpDriver:
    connection_type: str = "ftp"
    label: str = "FTP"
    config_model: type[BaseModel] = FtpConfig
    supported_directions: frozenset[str] = frozenset({"source", "destination"})
```

`src/drivers/postgres.py`의 `PostgresDriver`에 추가:

```python
class PostgresDriver:
    connection_type: str = "postgres"
    label: str = "PostgreSQL"
    config_model: type[BaseModel] = PostgresConfig
    supported_directions: frozenset[str] = frozenset({"source"})
```

- [ ] **Step 5: `services/connections.py`의 `create()`에서 검사한다**

```python
async def create(
    self,
    *,
    name: str,
    connection_type: str,
    direction_type: str,
    config: dict[str, Any],
    secret: str | None,
    description: str,
) -> Connection:
    driver = get_driver(connection_type)
    if direction_type not in driver.supported_directions:
        allowed = ", ".join(sorted(driver.supported_directions))
        raise UnsupportedDirection(
            f"{connection_type} 은 {direction_type} 으로 쓸 수 없다 (지원: {allowed})"
        )
    validated = self._validate(driver, config)

    return await self._repository.insert(
        name=name,
        connection_type=connection_type,
        direction_type=direction_type,
        config=validated.model_dump(mode="json"),
        secret=secret,
        description=description,
    )
```

`from src.errors import ... UnsupportedDirection` import 추가.

- [ ] **Step 6: 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/integration/test_create_connection.py -v`
Expected: PASS.

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector/src/drivers/base.py \
        backend/ardp-connector/src/drivers/ftp.py \
        backend/ardp-connector/src/drivers/postgres.py \
        backend/ardp-connector/src/errors.py \
        backend/ardp-connector/src/services/connections.py \
        backend/ardp-connector/tests/integration/test_create_connection.py
git commit -m "feat : 커넥션 유형별 지원 direction_type 제한"
```

---

## Task 4: `PostgresConfig.schema_name` 신규 필수 필드

**Files:**
- Modify: `backend/ardp-connector/src/drivers/postgres.py`
- Modify: `backend/ardp-connector/tests/unit/test_postgres_driver.py`

**Interfaces:**
- Produces: `PostgresConfig.schema_name: str`(필수). `resolve_path(config, None)`이
  `config.schema_name`을 기본값으로 반환.

- [ ] **Step 1: 실패하는 테스트를 먼저 고친다**

`tests/unit/test_postgres_driver.py`의 `test_config_has_no_schema_field`(27~43행)는 전제
자체가 뒤집히므로 삭제하고, 같은 자리에 반대를 확인하는 테스트로 바꾼다:

```python
def test_config_requires_a_schema_name():
    with pytest.raises(ValidationError):
        PostgresConfig(host="h", database="d", username="u")


def test_config_accepts_a_schema_name():
    config = PostgresConfig(host="h", database="d", schema_name="sales", username="u")

    assert config.schema_name == "sales"
```

`test_default_scan_path_is_the_public_schema`(46~52행)를 고친다:

```python
def test_default_scan_path_is_the_connections_schema():
    config = PostgresConfig(host="h", database="d", schema_name="sales", username="u")
    driver = PostgresDriver()

    assert driver.resolve_path(config, None) == "sales"
```

`test_config_defaults_match_the_mockup`(17~25행)과
`test_summarize_shows_host_and_database`(60~69행)에 `schema_name="public"`을 더한다(다른
필드는 그대로).

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest tests/unit/test_postgres_driver.py -v`
Expected: 고친 테스트들이 `schema_name` 필드가 없어서 실패한다.

- [ ] **Step 3: `PostgresConfig`를 고친다**

```python
class PostgresConfig(BaseModel):
    """PostgreSQL 원천에 붙는 데 필요한 접속 정보입니다.

    스키마는 `schema_name` 으로 등록 시점에 받습니다. 생략하면 안 되고, 등록할 때
    실제로 존재하고 접근 가능한지 확인합니다 (설계문서 §5.5).
    """

    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: db.company.internal")
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, description="예: customer_db")
    schema_name: str = Field(min_length=1, description="예: sales")
    username: str = Field(min_length=1, description="예: readonly_user")
    is_ssl: bool = Field(default=True, description="암호화된 연결을 사용합니다")
```

- [ ] **Step 4: `resolve_path`를 고친다**

```python
def resolve_path(self, config: BaseModel, path: str | None) -> str:
    assert isinstance(config, PostgresConfig)
    return path or config.schema_name
```

`walk()` 안에서 `_DEFAULT_SCHEMA`를 쓰던 296행 부근도 같은 식으로 `path or
config.schema_name`으로 바꾼다. `_DEFAULT_SCHEMA = "public"` 상수는 더 이상 쓰는 곳이 없으면
지운다 — 다른 곳에서 참조하는지 `grep -rn "_DEFAULT_SCHEMA" src/` 로 먼저 확인한다.

- [ ] **Step 5: 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/unit/test_postgres_driver.py -v`
Expected: PASS.

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-connector/src/drivers/postgres.py \
        backend/ardp-connector/tests/unit/test_postgres_driver.py
git commit -m "feat : PostgresConfig schema_name 필수 필드 추가"
```

---

## Task 5: `verify_direction` — `Driver` 프로토콜 + PostgreSQL 구현

**Files:**
- Modify: `backend/ardp-connector/src/drivers/base.py`
- Modify: `backend/ardp-connector/src/drivers/postgres.py`
- Test: `backend/ardp-connector/tests/unit/test_postgres_driver.py`

**Interfaces:**
- Produces: `Driver.verify_direction(config, secret, *, direction_type, timeout_seconds=10) ->
  ProbeResult`. `PostgresDriver.verify_direction(...)`.

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

이 테스트는 실제 Postgres 접속이 필요하다. 기존 `tests/unit/test_postgres_driver.py`가 순수
단위 테스트였다면, 여기서는 `tests/integration/`에 새 파일을 만드는 게 맞다 — 접속을 실제로
연다.

이 테스트를 쓰려면 `postgres_dsn` 픽스처가 주는 DSN 문자열을 `PostgresConfig` 로 바꾸는
헬퍼가 필요하다. `tests/conftest.py`가 이미 `urlparse` 로 같은 일을 하고 있으니 그 방식을
그대로 따른다.

```python
# tests/integration/test_postgres_verify_direction.py
"""PostgresDriver.verify_direction 이 스키마 존재·읽기 권한을 실제로 확인하는지 본다."""

from __future__ import annotations

from urllib.parse import urlparse

import pytest

from src.drivers.postgres import PostgresConfig, PostgresDriver

pytestmark = pytest.mark.asyncio


def _config_of(dsn: str, *, schema_name: str) -> tuple[PostgresConfig, str | None]:
    parsed = urlparse(dsn)
    config = PostgresConfig(
        host=parsed.hostname or "localhost",
        port=parsed.port or 5432,
        database=(parsed.path or "/postgres").lstrip("/"),
        schema_name=schema_name,
        username=parsed.username or "postgres",
        is_ssl=False,
    )
    return config, parsed.password


async def test_an_existing_schema_with_usage_passes(postgres_dsn: str):
    config, secret = _config_of(postgres_dsn, schema_name="public")
    driver = PostgresDriver()

    result = await driver.verify_direction(config, secret, direction_type="source")

    assert result.connected is True


async def test_a_missing_schema_fails(postgres_dsn: str):
    config, secret = _config_of(postgres_dsn, schema_name="does_not_exist")
    driver = PostgresDriver()

    result = await driver.verify_direction(config, secret, direction_type="source")

    assert result.connected is False
```

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest tests/integration/test_postgres_verify_direction.py -v`
Expected: FAIL (`AttributeError: 'PostgresDriver' object has no attribute 'verify_direction'`).

- [ ] **Step 3: `Driver` 프로토콜에 메서드를 추가한다**

`src/drivers/base.py`:

```python
    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """direction_type 에 맞는 권한이 있는지 확인한다. source 면 읽기, destination 이면 쓰기.

        `probe` 와 다르다. `probe` 는 접속과 경로 존재만 보고 사용자가 언제든
        `/connections/test` 로 부를 수 있다. 이건 등록(`POST /connections`) 시점에만
        불리고, `direction_type` 에 대응하는 실제 권한까지 확인한다.
        """
        ...
```

- [ ] **Step 4: PostgreSQL 구현을 쓴다**

`src/drivers/postgres.py`에 쿼리 상수와 메서드를 추가한다. 파일 위쪽 상수 영역에:

```python
#: 스키마 존재와 읽기 권한을 한 번의 조회로 같이 확인한다. 쓰기 권한은 안 본다 —
#: PostgresDriver.supported_directions 가 destination 을 아예 안 받으므로 여기 오는
#: 요청은 항상 source(읽기)다.
_VERIFY_SCHEMA_ACCESS = """
SELECT EXISTS (
           SELECT 1 FROM information_schema.schemata WHERE schema_name = $1
       ) AS schema_exists,
       has_schema_privilege($1, 'USAGE') AS can_read
"""
```

`PostgresDriver`에 메서드 추가 (`probe`와 나란히):

```python
    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """`supported_directions` 가 `source` 하나뿐이라 여기 오는 요청은 항상 읽기 검증이다."""
        assert isinstance(config, PostgresConfig)
        assert direction_type == "source"

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=True,
                code=_connect_failure_code(exc),
            )

        try:
            row = await conn.fetchrow(
                _VERIFY_SCHEMA_ACCESS, config.schema_name, timeout=timeout_seconds
            )
            assert row is not None
            if not row["schema_exists"]:
                return ProbeResult(
                    connected=False,
                    detail=f"스키마를 찾지 못했습니다: {config.schema_name}",
                    path_checked=True,
                    code=ProbeCode.PATH_NOT_FOUND,
                )
            if not row["can_read"]:
                return ProbeResult(
                    connected=False,
                    detail=f"{config.schema_name} 스키마를 읽을 권한이 없습니다",
                    path_checked=True,
                    code=ProbeCode.PATH_NOT_FOUND,
                )
            return ProbeResult(
                connected=True,
                detail=f"{config.schema_name} 스키마를 읽을 수 있습니다",
                path_checked=True,
                code=ProbeCode.OK,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=True,
                code=ProbeCode.TIMEOUT if isinstance(exc, TimeoutError) else ProbeCode.UNKNOWN,
            )
        finally:
            with contextlib.suppress(Exception, asyncio.CancelledError):
                await conn.close()
```

`_connect_failure_code`가 이미 `probe()`에서 쓰는 헬퍼인지 확인한다 (`grep -n
"_connect_failure_code" src/drivers/postgres.py`). 없으면 `probe()`의 접속 실패 분기와 같은
로직을 그대로 복사한다 — 새로 만들지 말고 기존 `probe()`가 쓰던 코드를 그대로 따른다.

- [ ] **Step 5: 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/integration/test_postgres_verify_direction.py -v`
Expected: PASS.

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-connector/src/drivers/base.py \
        backend/ardp-connector/src/drivers/postgres.py \
        backend/ardp-connector/tests/integration/test_postgres_verify_direction.py
git commit -m "feat : PostgreSQL verify_direction 카탈로그 기반 읽기 권한 확인"
```

---

## Task 6: `verify_direction` — FTP 구현

**Files:**
- Modify: `backend/ardp-connector/src/drivers/ftp.py`
- Test: `backend/ardp-connector/tests/integration/test_ftp_verify_direction.py` (신규)

**Interfaces:**
- Consumes: Task 5의 `Driver.verify_direction` 시그니처.
- Produces: `FtpDriver.verify_direction(...)`.

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

기존 `tests/integration/test_ftp_session.py`가 쓰는 `ftp_server` 픽스처(로컬 pyftpdlib)를
그대로 재사용한다.

```python
# tests/integration/test_ftp_verify_direction.py
"""FtpDriver.verify_direction 이 읽기(MLSD)·쓰기(STOR+DELE)를 실제로 확인하는지 본다."""

from __future__ import annotations

import pytest

from src.drivers.ftp import FtpConfig, FtpDriver

pytestmark = pytest.mark.asyncio


async def test_a_readable_directory_passes_source_check(ftp_server):
    (ftp_server.root / "a.csv").write_bytes(b"x")
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )

    result = await driver.verify_direction(config, ftp_server.password, direction_type="source")

    assert result.connected is True


async def test_a_writable_directory_passes_destination_check(ftp_server):
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )

    result = await driver.verify_direction(
        config, ftp_server.password, direction_type="destination"
    )

    assert result.connected is True
    # 검증용 임시 파일이 남지 않았어야 한다.
    assert list(ftp_server.root.iterdir()) == []


async def test_a_readonly_directory_fails_destination_check(single_connection_ftp_server):
    """`ftp_server` fixture 가 쓰기 거부를 흉내 못 내면, 존재하지 않는 base_path 로 대신
    확인한다 — STOR 자체가 550 으로 거절되는 걸 보는 것이 목적이다."""
    ftp_server = single_connection_ftp_server
    driver = FtpDriver()
    config = FtpConfig(
        host="127.0.0.1",
        port=ftp_server.port,
        base_path="/no-such-directory",
        username=ftp_server.user,
    )

    result = await driver.verify_direction(
        config, ftp_server.password, direction_type="destination"
    )

    assert result.connected is False
```

> `single_connection_ftp_server`가 실제로 읽기 전용 디렉터리를 만들 수 있는지는
> `tests/conftest.py`(커넥터 쪽, `ftp_server` fixture 정의)를 먼저 읽고 판단한다. 권한을 직접
> 제어할 수 없는 테스트 서버라면, 위 예시처럼 "존재하지 않는 경로"로 STOR 자체가 실패하는
> 경로를 대신 검증한다 — 목적(쓰기 실패를 잡아낸다)은 같다.

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest tests/integration/test_ftp_verify_direction.py -v`
Expected: FAIL (`AttributeError`).

- [ ] **Step 3: FTP 구현을 쓴다**

`src/drivers/ftp.py`의 `FtpDriver`에 메서드 추가:

```python
    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        assert isinstance(config, FtpConfig)
        target = self.resolve_path(config, None)
        return await asyncio.to_thread(
            self._verify_direction_blocking, config, secret, target, direction_type, timeout_seconds
        )

    @staticmethod
    def _verify_direction_blocking(
        config: FtpConfig,
        secret: str | None,
        target: str,
        direction_type: str,
        timeout_seconds: int,
    ) -> ProbeResult:
        def failed(exc: BaseException) -> ProbeResult:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=True,
                code=ProbeCode.PATH_NOT_FOUND,
            )

        try:
            with ftplib.FTP() as ftp:  # noqa: S321 (고객이 지정한 원천이다)
                try:
                    ftp.connect(config.host, config.port, timeout=timeout_seconds)
                    ftp.login(config.username, secret or "")
                    ftp.set_pasv(config.is_passive)
                    ftp.cwd(target)
                except ftplib.all_errors as exc:
                    return failed(exc)

                if direction_type == "source":
                    try:
                        list(ftp.mlsd())
                    except ftplib.all_errors as exc:
                        return failed(exc)
                    return ProbeResult(
                        connected=True,
                        detail=f"{target} 를 읽을 수 있습니다.",
                        path_checked=True,
                        code=ProbeCode.OK,
                    )

                # destination: 임시 파일을 써 보고 지운다. FTP 에는 Postgres 의
                # has_schema_privilege 같은 권한 조회가 없어서 실제로 시도하는 것이
                # 유일하게 확실한 방법이다 (설계문서 §5.2).
                probe_name = f".ardp_write_probe_{uuid.uuid4().hex}"
                try:
                    ftp.voidcmd("TYPE I")
                    sock = ftp.transfercmd(f"STOR {probe_name}")
                    sock.close()
                    ftp.voidresp()
                except ftplib.all_errors as exc:
                    return failed(exc)

                try:
                    ftp.delete(probe_name)
                except ftplib.all_errors:
                    _log.warning("쓰기 검증용 임시 파일을 못 지웠다: %s", probe_name)

                return ProbeResult(
                    connected=True,
                    detail=f"{target} 에 쓸 수 있습니다.",
                    path_checked=True,
                    code=ProbeCode.OK,
                )
        except ftplib.all_errors as exc:
            return failed(exc)
```

파일 위쪽 import에 `uuid` 를 추가한다 (`import uuid`).

- [ ] **Step 4: 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/integration/test_ftp_verify_direction.py -v`
Expected: PASS.

- [ ] **Step 5: 커밋**

```bash
git add backend/ardp-connector/src/drivers/ftp.py \
        backend/ardp-connector/tests/integration/test_ftp_verify_direction.py
git commit -m "feat : FTP verify_direction MLSD·STOR/DELE 기반 권한 확인"
```

---

## Task 7: `ConnectionService.create()`에 `verify_direction` 연결

**Files:**
- Modify: `backend/ardp-connector/src/services/connections.py`
- Modify: `backend/ardp-connector/src/errors.py`
- Test: `backend/ardp-connector/tests/integration/test_create_connection.py`

**Interfaces:**
- Consumes: Task 5·6의 `Driver.verify_direction`.
- Produces: 등록 시 권한 검증 실패는 `DirectionUnverified` (422)로 응답.

- [ ] **Step 1: 실패하는 테스트를 먼저 쓴다**

```python
def test_an_unreachable_source_is_rejected_at_creation(client: TestClient):
    response = client.post(
        "/connections",
        json=body(config={"host": "no-such-host.invalid", "port": 21,
                            "base_path": "/", "username": "u"}),
    )

    assert response.status_code == 422
    assert response.json()["code"] == "direction_unverified"


@pytest.mark.asyncio
async def test_a_rejected_registration_leaves_nothing_behind(client: TestClient, pool: asyncpg.Pool):
    client.post(
        "/connections",
        json=body(config={"host": "no-such-host.invalid", "port": 21,
                            "base_path": "/", "username": "u"}),
    )

    stored = await pool.fetchval("SELECT count(*) FROM ardp.con_connections")

    assert stored == 0
```

- [ ] **Step 2: 실패를 확인한다**

Run: `pytest tests/integration/test_create_connection.py -v`
Expected: FAIL — 지금은 실제 접속을 시도하지 않으니 201이 그대로 난다.

- [ ] **Step 3: 예외 클래스를 추가한다**

`src/errors.py`:

```python
class DirectionUnverified(ConnectorError):
    """등록하려는 방향(source/destination)으로 실제 접속·권한 확인에 실패했다.

    422 인 이유는 값을 그대로 다시 보내도 원천 쪽 상태가 안 바뀌면 같은 결과이기
    때문이다.
    """

    code = "direction_unverified"
    status = 422
```

- [ ] **Step 4: `create()`에 검증을 끼워 넣는다**

```python
async def create(
    self,
    *,
    name: str,
    connection_type: str,
    direction_type: str,
    config: dict[str, Any],
    secret: str | None,
    description: str,
) -> Connection:
    driver = get_driver(connection_type)
    if direction_type not in driver.supported_directions:
        allowed = ", ".join(sorted(driver.supported_directions))
        raise UnsupportedDirection(
            f"{connection_type} 은 {direction_type} 으로 쓸 수 없다 (지원: {allowed})"
        )
    validated = self._validate(driver, config)

    result = await driver.verify_direction(
        validated, secret, direction_type=direction_type, timeout_seconds=self._probe_timeout_seconds
    )
    if not result.connected:
        raise DirectionUnverified(result.detail)

    return await self._repository.insert(
        name=name,
        connection_type=connection_type,
        direction_type=direction_type,
        config=validated.model_dump(mode="json"),
        secret=secret,
        description=description,
    )
```

`from src.errors import ... DirectionUnverified` import 추가.

- [ ] **Step 5: 테스트를 돌려 통과를 확인한다**

Run: `pytest tests/integration/test_create_connection.py -v`
Expected: PASS. 이 시점부터 `POST /connections`가 실제로 원천에 접속을 시도하므로, 실제
FTP·Postgres에 못 붙는 값으로 만드는 다른 테스트들이 새로 깨질 수 있다 — 전체 스위트를
돌려서 확인한다.

- [ ] **Step 6: 전체 테스트를 돌린다**

Run: `pytest tests/ -v`
Expected: 전부 PASS. 실패하는 게 있으면, 그 테스트가 만드는 커넥션이 실제로 접속 가능한
값인지(FTP는 `ftp_server` 픽스처 주소, Postgres는 `postgres_dsn` 픽스처 주소) 확인한다.

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector/src/services/connections.py \
        backend/ardp-connector/src/errors.py \
        backend/ardp-connector/tests/integration/test_create_connection.py
git commit -m "feat : 커넥션 등록 시점 direction_type 권한 실검증 연결"
```

---

## Task 8: 계약 문서 갱신

**Files:**
- Modify: `backend/ardp-connector/docs/contract/api.md`
- Modify: `contracts/connector-openapi.yaml` (또는 이를 생성하는 스크립트 재실행)

**Interfaces:** 없음 (문서만).

- [ ] **Step 1: 라우트 docstring을 이 컴포넌트 CLAUDE.md 규칙대로 갱신한다**

`src/api/connections.py`의 `create_connection`·`list_connections` docstring에 `direction_type`
설명을 추가한다 (라우트 docstring은 존댓말, `- ` 불릿, `Args:` 없이 — 정본은 이 컴포넌트
CLAUDE.md와 `python-docstrings` 스킬의 FastAPI 라우트 절 참고).

```python
async def create_connection(...) -> ConnectionOut:
    """새 커넥션을 등록합니다.

    `config` 의 접속 정보는 `connection_type` 에 맞는 스키마로 검증됩니다.
    `direction_type` 은 `source` 또는 `destination` 이며, 등록 시점에 그 방향으로
    실제 접속·권한을 확인합니다. 확인에 실패하면 저장하지 않고 422 를 반환합니다.
    커넥션 유형이 그 방향을 지원하지 않으면(예: PostgreSQL + destination) 400 을
    반환합니다. `secret` 은 이후 어떤 응답에도 그대로 노출되지 않습니다.

    같은 이름의 커넥션이 이미 있으면 409를 반환합니다.
    """
```

- [ ] **Step 2: `docs/contract/api.md`를 같은 내용으로 갱신한다**

`connections` 절의 요청/응답 필드 표에 `direction_type` 행을 추가하고, 새 오류 코드
(`unsupported_direction` 400, `direction_unverified` 422)를 오류 표에 추가한다.

- [ ] **Step 3: `contracts/connector-openapi.yaml`을 재생성한다**

이 파일은 손으로 고치지 않는다. `build_spec.py`(정확한 위치는 리포에서 `find . -name
"build_spec.py"`로 확인 — 이 계획 작성 시점엔 `backend/ardp-connector/scripts/`가 비어 있어서
다른 위치일 수 있다)를 다시 돌려서 커넥터의 FastAPI `openapi.json`에서 재생성한다.

- [ ] **Step 4: 계약 검사를 돌린다**

Run: `make check` (루트에서) 또는 컴포넌트 안의 계약 테스트만 (있다면
`pytest tests/ -k contract`).
Expected: PASS. 실패하면 `docs/contract/api.md`와 실제 라우트가 어긋난 지점을 찾아 맞춘다.

- [ ] **Step 5: 커밋**

```bash
git add backend/ardp-connector/src/api/connections.py \
        backend/ardp-connector/docs/contract/api.md \
        contracts/connector-openapi.yaml
git commit -m "docs : direction_type 계약 문서 갱신"
```

---

## 완료 기준

- [ ] `pytest tests/` (ardp-connector) 전부 PASS.
- [ ] `make check` (루트) PASS.
- [ ] `POST /connections`에 `direction_type` 없이 보내면 422.
- [ ] PostgreSQL 커넥션에 `direction_type=destination`을 보내면 400.
- [ ] 접속 불가능한 값으로 등록을 시도하면 422이고 DB에 행이 안 남는다.
- [ ] `GET /connections?direction_type=destination`으로 필터링된다.
