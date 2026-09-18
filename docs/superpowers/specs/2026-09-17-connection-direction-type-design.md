# Connection 의 source/destination 구분 — 설계

작성 2026-09-17 · 대상 `ardp-connector` · `ardp-app-orchestrator` · `contracts/interface.md`

**프론트엔드는 범위 밖이다.** 화면(`frontend/`)은 이 스펙에서 안 건드린다. 아래 계약 변경 중
`POST /jobs` 는 기존 프론트의 Job 생성 흐름을 깨뜨린다. 화면 쪽 대응은 별도 작업이다.

---

## 1. 무엇을 만드나

1. `ardp-connector` 의 `con_connections` 에 이 커넥션이 원천(source)용인지 목적지(destination)용인지
   나타내는 컬럼을 추가한다.
2. `ardp-app-orchestrator` 의 `orc_job_connection.role` 을 `direction_type` 으로 이름을 바꾼다.
3. `POST /jobs` 의 `destination` 을 인라인 접속정보 대신 저장된 Connection 참조
   (`destination_connection_id`) 로 바꾼다. 원천(`scan_ids`)이 이미 그렇게 하고 있는 것과 같은 모양이다.
4. `POST /connections` 등록 시점에 `direction_type` 에 맞는 읽기/쓰기 권한을 실제로 확인한다
   (5절). PostgreSQL 은 `schema_name` 을 새로 필수로 받는다.

## 2. 왜 이렇게 되나 — 앞선 대화에서 확정한 것들

- `con_connections.direction_type` 은 `'source'` · `'destination'` 두 값만 쓴다. `'both'` 는
  이번 범위에서 뺀다. 한 접속처를 양쪽으로 같이 쓰고 싶으면 **Connection 을 두 번 등록**한다.
  (트레이드오프를 알고 결정했다.)
- `orc_job_connection` 쪽 컬럼도 같은 이름 `direction_type` 으로 맞춘다. `role` 이라는 이름은
  버린다. 프론트 `lib/auth.ts` 의 로그인 사용자 권한 `role` 과 같은 리포 안에서 겹쳐서 읽는 사람이
  헷갈린다.
- `POST /jobs` 의 `destination` 인라인 객체는 없앤다. `destination_connection_id` 하나만 받는다.
  이건 `contracts/interface.md:188` 의 기존 결정("미리 등록해 두는 것이 아니라 Job 마다 정한다")을
  **뒤집는다.** 프론트를 이번에 안 고치므로 기존 "새 Job 만들기" 화면은 이 변경 이후 깨진다.
  알고 진행하기로 했다.

## 3. `ardp-connector` 변경

### 3.1 스키마 — 새 마이그레이션 `schema/005_direction_type.sql`

```sql
ALTER TABLE ardp.con_connections
    ADD COLUMN direction_type text NOT NULL DEFAULT 'source'
        CHECK (direction_type IN ('source', 'destination'));

-- 기존 행은 전부 수집 원천으로만 쓰였으므로 DEFAULT 'source' 로 충분하다.
-- 새로 만드는 커넥션은 API 가 항상 명시적으로 값을 받는다 (3.2).

CREATE INDEX IF NOT EXISTS con_connections_by_direction
    ON ardp.con_connections (direction_type);
```

001~004 는 이미 적용된 파일이라 고치지 않는다 (CLAUDE.md 규칙 9).

### 3.2 도메인·API

| 파일 | 변경 |
|---|---|
| `src/domain.py` | `Connection` 데이터클래스에 `direction_type: str` 추가 |
| `src/repositories/connections.py` | `_INSERT` 컬럼 목록에 추가, `_connection_of` 매핑에 추가, `insert()` 에 `direction_type` 파라미터 추가, `_filters`/`list_page` 에 `direction_type` 필터 추가 (`connection_type` 필터와 같은 모양) |
| `src/schemas.py` | `ConnectionCreate.direction_type: str` (필수, 기본값 없음. 등록마다 명시적으로 고른다), `ConnectionOut.direction_type: str` 추가. `ConnectionUpdate` 에는 **안 넣는다.** 나중에 방향을 바꾸는 요구가 나오면 그때 별도로 다룬다 |
| `src/services/connections.py` | `create()` 시그니처에 `direction_type` 추가해서 그대로 저장소로 전달 |
| `src/api/connections.py` | `create_connection` 이 `payload.direction_type` 을 넘긴다. `list_connections` 에 `direction_type: str = ""` 쿼리 파라미터 추가 |

값 검증(`'source'`/`'destination'` 외의 문자열 거절)은 Pydantic 쪽엔 안 두고 **DB 의 CHECK 제약이 최종
방어선**이다. API 레이어에서도 막고 싶으면 `Literal["source", "destination"]` 으로 타입을 좁히는 걸
구현 단계에서 정한다.

### 3.3 `contracts/interface.md` / `docs/contract/api.md`

`connections` API 문서에 `direction_type` 필드 추가. 커넥터 CLAUDE.md 규칙대로 라우트 docstring 을
고치면 `docs/contract/api.md` 도 같은 커밋에서 갱신한다.

## 4. `ardp-app-orchestrator` 변경

### 4.1 스키마 — 새 마이그레이션 `schema/ddl/012_direction_type.sql`

```sql
ALTER TABLE ardp.orc_job_connection RENAME COLUMN role TO direction_type;
```

이 한 줄로 끝난다. `orc_job_connection_source_idx` · `orc_job_connection_destination_idx`
(006 에서 이미 이 이름으로 바뀌어 있다)는 `WHERE role = 'source'` 처럼 컬럼을 참조하는 부분
유니크 인덱스인데, PostgreSQL 은 컬럼을 내부적으로 attnum 으로 추적하기 때문에 `RENAME COLUMN`
한 번으로 그 조건식도 `WHERE direction_type = 'source'` 로 자동 갱신된다. 인덱스를 다시 만들
필요가 없다.

006(`orc_prefix.sql`)이 이미 적용된 파일이라 그걸 고치지 않고 새 파일로 추가한다 (같은 리포의 규칙 9).

### 4.2 `src/api.py`

| 대상 | 변경 |
|---|---|
| `DestinationIn` 모델 (191~220행) | 삭제 |
| `JobIn.destination` (240행) | `destination_connection_id: int` 로 교체 |
| `create_job` (962~1011행) | `repo.snapshot_destination(job_id, body.destination_connection_id)` 로 호출부 축소. 등록 전 검사에 `_check_destination_connection` 추가 (아래 4.4) |
| `_destination_nm` (2192행) | 삭제. 표시 이름은 이제 `con_connections.name` 을 그대로 쓴다 (원천과 동일하게) |

### 4.3 `src/adapters/transitions.py` — `snapshot_destination`

원천(`snapshot_sources`, 1300행)과 같은 모양으로 바꾼다. 요청 본문에서 값을 받는 대신
`con_connections` 를 직접 조인해서 사본을 만든다 (오케스트레이터가 커넥터 테이블을 같은 DB 안에서
직접 읽는 기존 방식 그대로, `003_job_connection.sql` 의 "커넥터가 읽는 표면" 절 참고):

```sql
INSERT INTO ardp.orc_job_connection
    (job_id, direction_type, origin_connection_id, connection_nm, connection_type, config, secret)
SELECT %(job_id)s, 'destination', c.connection_id, c.name, c.connection_type, c.config, c.secret
  FROM ardp.con_connections c
 WHERE c.connection_id = %(destination_connection_id)s
   AND c.direction_type = 'destination'
RETURNING job_connection_id
```

`origin_connection_id` 는 지금 "source 일 때만 채운다"는 전제였는데 (`003_job_connection.sql:31`
주석), 이번에 그 전제가 깨진다. destination 도 채운다. 그 주석은 이번 마이그레이션 파일에서
갱신한다.

행이 0건이면(모르는 `connection_id` 이거나 `direction_type != 'destination'`) 예외를 내고, `api.py`
쪽에서 이미 사전 검사(4.4)로 걸러졌어야 정상이므로 여기서는 방어적으로만 다룬다.

### 4.4 새 사전 검사 — `_check_destination_connection`

`_check_scans` (`api.py:2170`) 와 같은 자리, 같은 모양으로 추가한다:

```python
def _check_destination_connection(repo: Any, connection_id: int) -> JSONResponse | None:
    found = repo.connection_for_destination(connection_id)
    if found is None:
        return _refuse(404, f"모르는 destination_connection_id: {connection_id}")
    if found.direction_type != "destination":
        return _refuse(400, f"destination 용으로 등록된 커넥션이 아니다: {connection_id}")
    return None
```

### 4.5 source 쪽도 같은 방식으로 검증한다 — 지금은 비대칭이다

`_check_destination_connection` 만 만들고 끝내면 검증이 한쪽만 강제된다. `direction_type=
'destination'` 으로 등록한 커넥션도 지금 그대로 스캔해서 Job 의 원천으로 쓸 수 있다.
`_check_scans`(`api.py:2170`)와 `snapshot_sources`(`transitions.py:1300`) 둘 다 `con_connections`
의 `direction_type` 을 안 보기 때문이다.

**대칭을 맞춘다.** 두 자리를 고친다:

1. `ScanRef`(`transitions.py:128`)에 필드 추가: `connection_direction_type: str`
2. `scans_for_registration`(`transitions.py:1273`)의 SQL 에 `ardp.con_connections` 조인 추가:

```sql
SELECT s.scan_id, s.status, s.connection_id, c.direction_type AS connection_direction_type,
       count(*) FILTER (WHERE i.is_selected) AS selected_count
  FROM ardp.con_scans s
  JOIN ardp.con_connections c ON c.connection_id = s.connection_id
  LEFT JOIN ardp.con_scan_items i ON i.scan_id = s.scan_id
 WHERE s.scan_id = ANY(%(scan_ids)s)
 GROUP BY s.scan_id, s.status, s.connection_id, c.direction_type
```

3. `_check_scans` 에 검사 추가 (기존의 "모르는 스캔"·"안 끝난 스캔"·"선택 0건" 검사와 같은 자리):

```python
wrong_direction = sorted(
    s.scan_id for s in found.values() if s.connection_direction_type != "source"
)
if wrong_direction:
    return _refuse(400, f"source 용으로 등록된 커넥션이 아닌 스캔: {wrong_direction}")
```

SQL 조인에서 조용히 거르지 않고 명시적으로 거절하는 이유는 이렇다. `snapshot_sources` 의
`WHERE` 절에 `AND c.direction_type = 'source'` 를 추가해서 걸러지게만 두는 방법도 있지만,
그러면 그 스캔의 사본이 조용히 하나 빠지고 `register_targets` 가 그 대상의 `job_connection_id`
를 못 찾는 상태로 넘어간다. **조용히 자르지 않는다** (루트 CLAUDE.md 규칙 10)는 원칙과 같은
이유로, 등록 자체를 400 으로 미리 거절하는 쪽을 택한다.

`repo.connection_for_destination` 은 `con_connections` 를 `connection_id` 로 조회하는 새
리포지토리 메서드다 (직접 SQL, 4.3 과 같은 방식).

### 4.6 `contracts/interface.md`

- OR-IF-003 (142행, 표는 188~191행): `destination` 관련 행을 `destination_connection_id` 로 교체하고,
  "미리 등록해 두는 것이 아니라 Job 마다 정한다" 문장을 지운다. 방향이 반대로 바뀌었기 때문이다.
- 284행: `role = 'destination'` → `direction_type = 'destination'`.
- OR-IF-012 설명(152행)의 `role = 'source'` 도 같이 갱신.

(줄 번호는 2026-09-17 오후 `contracts: extractor 인터페이스 정의서` 커밋 반영 기준이다. 구현
시점에 다시 어긋나 있으면 문자열 검색으로 찾는다. 줄 번호는 안내일 뿐 정본이 아니다.)

## 5. 커넥션 생성 시 direction_type 에 맞는 읽기/쓰기 권한 검증

`direction_type` 을 붙이는 것만으로는 그 커넥션을 실제로 그 방향으로 쓸 수 있는지 아무도
확인하지 않는다. 이 절은 `POST /connections` 시점에 `direction_type='source'` 면 읽기 권한을,
`direction_type='destination'` 이면 쓰기 권한을 실제로 확인하는 기능을 더한다.

이걸 뒤집는 결정이 하나 있다. 지금까지 "등록 시점에는 실제 연결을 시도하지 않는다"는 게
`create_connection` 라우트 docstring 에 명시된 원칙이었는데(`api/connections.py:37~46`,
`services/connections.py:33~52`), 이 검증을 등록 시점에 하려면 그 원칙을 깨야 한다. 앞서
PostgreSQL `schema_name` 필수 검증에서 이미 같은 방향으로 결정했으므로, 여기서도 같은 선을 탄다.

### 5.1 커넥션 유형별로 destination 가능 여부가 다르다

**PostgreSQL 은 destination 으로 등록할 수 없다.** 오케스트레이터가 다루는 팩은 파일(산출물
묶음)이고, 목적지로 쓸 수 있는 것도 파일을 받을 수 있는 유형(FTP, 나중에 NFS·S3 등)뿐이다.
데이터베이스에 팩을 보내는 경로는 지금도 앞으로도 없다. 이건 "지금 당장 안 만든다"는
우선순위 문제가 아니라, 이 조합 자체가 성립하지 않는다는 뜻이다. 그래서 검증 방법을 고민하기
전에, 커넥션 유형이 애초에 그 방향을 지원하는지부터 막는다.

각 드라이버가 `supported_directions` 를 선언한다:

```python
class FtpDriver:
    supported_directions: frozenset[str] = frozenset({"source", "destination"})

class PostgresDriver:
    supported_directions: frozenset[str] = frozenset({"source"})
```

`ConnectionService.create()` 가 `direction_type not in driver.supported_directions` 면
`verify_direction` 을 부르기도 전에 400 으로 거절한다 (5.7). PostgreSQL 커넥션으로
`direction_type='destination'` 을 보내면 카탈로그 조회 한 번 없이 바로 거절된다.

### 5.2 검증 방법 — 드라이버마다 다르다

`supported_directions` 를 통과한 조합만 실제로 권한을 확인한다.

| 드라이버 | 방향 | 방법 | 부작용 |
|---|---|---|---|
| PostgreSQL | source | `has_schema_privilege($1, 'USAGE')` | 없음, 카탈로그 조회만 |
| FTP | source | `CWD` 뒤에 `MLSD` 시도 | 없음, 목록만 조회 |
| FTP | destination | 임시 파일 `STOR` 뒤 즉시 `DELE` | 실제로 쓰고 지운다 |

PostgreSQL 은 카탈로그 조회만으로 답이 나오므로 실제로 아무것도 쓰지 않는다. FTP 는 `MLST`
의 `perm` 항목이 이론적으로 같은 역할을 할 수 있지만 서버마다 지원 여부가 달라 믿을 수 없다.
그래서 FTP 의 쓰기 검증만 실제로 파일을 하나 써 보고 지우는 방식을 쓴다. `POST /connections`
가 예외적으로 원천에 흔적을 남기는 유일한 경로가 이것이다.

### 5.3 `PostgresConfig.schema_name` — 신규 필수 필드

```python
class PostgresConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str = Field(min_length=1, ...)
    port: int = Field(default=5432, ...)
    database: str = Field(min_length=1, ...)
    schema_name: str = Field(min_length=1, description="예: sales")   # 신규
    username: str = Field(min_length=1, ...)
    is_ssl: bool = Field(default=True, ...)
```

`schema`(Pydantic 이 쓰는 이름과 겹친다) 대신 `schema_name` 을 쓴다. `config` 는 jsonb 라
DDL 변경은 없다. `resolve_path`(`postgres.py:166~168, 296`)의 스캔 기본값도 하드코딩된
`_DEFAULT_SCHEMA = "public"` 대신 `config.schema_name` 을 쓰도록 바꾼다. `source_path` 로
다른 스키마를 명시하면 여전히 그게 우선한다.

### 5.4 `Driver` 프로토콜에 `verify_direction` 추가

`base.py` 의 `Driver` 프로토콜에 메서드를 하나 더한다. `probe` 는 그대로 두고(순수한 접속 시험,
사용자가 `/test` 로 언제든 부를 수 있는 기존 계약을 안 깬다), 등록 시점 전용으로 따로 둔다.

```python
async def verify_direction(
    self,
    config: BaseModel,
    secret: str | None,
    *,
    direction_type: str,
    timeout_seconds: int = 10,
) -> ProbeResult:
    """direction_type 에 맞는 권한이 있는지 확인한다. source 면 읽기, destination 이면 쓰기."""
    ...
```

### 5.5 PostgreSQL 구현

`supported_directions` 가 `source` 하나뿐이라 여기 오는 요청은 항상 읽기 검증이다.
`schema_name` 의 존재와 읽기 권한을 한 번의 조회로 같이 확인한다:

```sql
SELECT EXISTS (
           SELECT 1 FROM information_schema.schemata WHERE schema_name = $1
       ) AS schema_exists,
       has_schema_privilege($1, 'USAGE') AS can_read
```

`schema_exists` 가 거짓이면 즉시 실패로 답한다. 참이면 `can_read` 를 본다. 접속·쿼리 실패
처리는 `probe()`(`postgres.py:170~260`)와 같은 패턴을 그대로 따른다.

### 5.6 FTP 구현

읽기(`source`)는 `resolve_path` 로 얻은 `base_path` 로 `CWD` 한 뒤 `MLSD` 를 한 번 시도한다.
목록이 비어 있어도 조회 자체가 성공하면 읽기 권한으로 본다.

쓰기(`destination`)는 이렇게 확인한다.

```python
probe_name = f".ardp_write_probe_{uuid4().hex}"
self._ftp.voidcmd("TYPE I")          # ftp.py 의 기존 바이너리 모드 수정과 같은 이유
sock = self._ftp.transfercmd(f"STOR {probe_name}")
sock.close()
self._ftp.voidresp()
# 여기까지 예외 없이 왔으면 쓰기 가능. 흔적을 지운다.
try:
    self._ftp.delete(probe_name)
except ftplib.all_errors:
    _log.warning("쓰기 검증용 임시 파일을 못 지웠다: %s", probe_name)
```

`DELE` 가 실패해도 결과를 뒤집지 않는다. `STOR` 가 이미 성공했으므로 쓰기 가능 여부는
확인이 끝났고, 못 지운 파일은 로그로만 남긴다.

### 5.7 `ConnectionService.create()` 변경

`_validate()` 뒤에 두 단계를 더한다.

1. `direction_type not in driver.supported_directions` 면 즉시 400 (5.1). 카탈로그 조회도
   FTP 접속도 안 한다.
2. 통과하면 `driver.verify_direction(...)` 을 부른다. `connected=False` 면 저장하지 않고
   실패를 올린다(400 또는 422, 정확한 코드는 구현 단계에서 `InvalidConfig` 류 기존 에러
   클래스에 맞춘다).

`_repository.insert()` 는 이 둘을 모두 통과해야 호출된다. **검증에 실패한 커넥션은 DB 에
아예 안 남는다.**

### 5.8 기존 PostgreSQL 커넥션과의 호환

이미 등록된 PostgreSQL 커넥션의 `config` 에는 `schema_name` 이 없다. `PostgresConfig` 가
`extra="forbid"` 이고 `schema_name` 이 필수라서, 이 변경 이후 그 행들은
`driver.config_model.model_validate(connection.config)` 에서 검증에 실패한다.

`services/connections.py` 의 `info_of()`(84~103행)는 이미 이 상황을 다루고 있다. 검증 실패를
잡아서 "접속 정보를 읽지 못했다"는 문구로 대체하고 목록에서 숨기지 않는다. 그래서 화면이
깨지지는 않지만, 기존 PostgreSQL 커넥션은 이 배포 이후 수정(`PATCH`)해서 `schema_name` 을
채우기 전까지 목록에서 그 문구로만 보인다. 백필 스크립트는 이번 스펙 밖이다.

## 6. 영향받지 않는 것

- `ardp-connector` 의 드라이버(`drivers/`)에서 실제로 목적지에 쓰는 실행 경로(`deliver`)는
  이번 스펙에도 없다. 5절이 더하는 것은 "쓸 수 있는지 확인"이지 "쓴다"가 아니다. `verify_direction`
  이 통과해도 그 커넥션에 실제로 산출물을 옮기는 코드가 생기는 건 별도 작업이다.
- 프론트엔드 전부.
- `ConnectionUpdate` 로 `direction_type` 을 바꾸는 기능.

## 7. 롤아웃 순서

1. `ardp-connector` 마이그레이션 배포 (컬럼 추가, 기존 행 전부 `source` 로 백필됨). 이 시점엔
   아직 아무도 `direction_type='destination'` 인 커넥션이 없다.
2. 목적지로 쓸 Connection 을 `direction_type='destination'` 으로 최소 1건 이상 등록 (운영자가 수동으로,
   또는 별도 백필 스크립트로. 기존에 Job 마다 입력하던 목적지 값들 중 재사용 빈도가 높은 것을
   골라 등록해 두는 걸 권한다. 이 범위는 이번 스펙 밖이다).
3. `ardp-app-orchestrator` 마이그레이션 + 코드 배포. **이 시점부터 기존 프론트의 "새 Job 만들기"
   가 깨진다.** 인라인 `destination` 전송이 400 을 받는다.
4. 프론트 대응은 후속 작업.

2·3 사이에 목적지 Connection 이 하나도 없으면 배포 직후 아무도 Job 을 못 만든다. 배포 전 최소
1건은 반드시 등록해 둔다.

기존 PostgreSQL 커넥션은 배포 직후부터 5.8 의 문구로 보인다. 운영자가 주요 커넥션 몇 개는
배포 전에 미리 `schema_name` 을 채워 두는 걸 권한다.

## 8. 미정

- `direction_type` 을 나중에 `'both'` 로 확장할지, 아니면 계속 두 값으로 갈지는 실사용 후 재검토.
- `_check_destination_connection` 의 정확한 리포지토리 메서드 이름·시그니처는 구현 단계에서
  기존 `connection_for_source`류 패턴이 있는지 확인 후 맞춘다 (지금 코드베이스에 아직 없다면
  새로 만든다).
- FTP 쓰기 검증의 `STOR` 임시 파일이 남았을 때 운영자에게 알릴 방법은 로그 말고는 아직 없다.
  빈도가 낮으면 이대로 두고, 실사용에서 자주 나오면 별도 정리 배치를 고려한다.
- PostgreSQL 의 `has_schema_privilege` 는 스키마 단위 권한만 본다. 스키마 사용 권한은 있는데
  특정 테이블만 읽기가 막힌 경우는 이 검증을 통과한 뒤에도 실제 스캔 단계에서 다시 실패할 수
  있다. 이건 `verify_direction` 의 한계로 남긴다.
- `supported_directions` 가 없는 미래 유형(NFS·S3 등)이 추가될 때는 그 드라이버가 명시적으로
  선언해야 한다. 기본값을 `{"source", "destination"}` 로 둘지 `{"source"}` 로 둘지는 새 드라이버를
  만들 때 정한다.
