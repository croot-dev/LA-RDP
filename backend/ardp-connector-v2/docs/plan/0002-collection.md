# 마일스톤 2 수집 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 원천의 파일과 테이블을 오브젝트 스토리지로 옮기고, 파일마다 결과를 알려주는 기능을 만듭니다.

**Architecture:** `collection_items` 테이블이 큐입니다. 디스패처 하나가 큐를 보고 커넥션마다 전송 워커를 띄우고, 워커는 접속을 유지한 채 파일을 하나씩 옮깁니다. 선점은 `FOR UPDATE SKIP LOCKED` 로 하고 집자마자 커밋합니다. 전송은 임시 파일을 거쳐 오브젝트 스토리지로 올립니다. 완료는 콜백으로 보내고 폴링으로도 조회할 수 있습니다.

**Tech Stack:** Python 3.11, FastAPI, asyncpg, boto3, pydantic-settings. 테스트는 pytest, pyftpdlib, moto, testcontainers.

**Spec:** [`../design/0002-collection.md`](../design/0002-collection.md)

## Global Constraints

- 설정은 이 폴더의 `.env` 하나만 읽습니다. `os.getenv` 와 `os.environ` 을 쓰지 않습니다. 새 키는 `.env.example` 에도 적습니다.
- DDL 은 `migrations/NNN_*.sql` 에만 둡니다. 파이썬 문자열에 `CREATE TABLE` 을 넣지 않습니다.
- 이미 적용한 마이그레이션 파일을 고치지 않습니다. 새 번호를 더합니다.
- SQL 은 `repositories/` 안에 상수로 모읍니다. `services/` 와 `api/` 에 SQL 을 두지 않습니다.
- 값은 언제나 `$1` 파라미터입니다. 문자열 조립으로 SQL 을 만들지 않습니다.
- 유형별 분기(`if connection_type ==`)는 `drivers/` 안에서 끝냅니다.
- 응답 모델에 `secret` 필드를 두지 않습니다.
- 모르는 값을 `0` 이나 오늘 날짜로 채우지 않습니다. `None` 으로 둡니다.
- 경로에 `/v1/` 같은 버전을 붙이지 않습니다.
- 상한을 넘겼을 때 조용히 자르지 않습니다. 거절하거나 실패로 끝냅니다.
- 문서와 라우트 docstring 은 `합니다` 체로 씁니다. `«»` 와 `「」` 를 쓰지 않습니다.
- 커밋 메시지는 제목 한 줄과 명사형 불릿 목록입니다. 산문 단락을 쓰지 않습니다.
- DB 스키마 이름은 `ardp`, 파이썬 패키지 이름은 `connector` 입니다.

**이번 마일스톤에서 커넥션 정보는 커넥터 자신의 `ardp.connections` 에서 읽습니다.**
오케스트레이터의 job 테이블은 아직 없습니다. 설계문서 13장에 따라 조회 함수 하나만
나중에 바꿉니다.

---

## 파일 구조

| 파일 | 책임 |
|---|---|
| `migrations/007_create_collections.sql` | 새 테이블 두 개의 DDL |
| `src/connector/enums.py` (수정) | `CollectionStatus`, `ItemStatus`, `CollectErrorCode` |
| `src/connector/domain.py` (수정) | `Collection`, `CollectionItem` 데이터클래스 |
| `src/connector/config.py` (수정) | 설정 18개와 관계 검증 |
| `src/connector/errors.py` (수정) | `CollectFailure` 예외 |
| `src/connector/repositories/collections.py` | 수집 관련 SQL 전부 |
| `src/connector/storage.py` | 오브젝트 스토리지 어댑터 |
| `src/connector/drivers/base.py` (수정) | `Session` 프로토콜, `Driver.open_session` |
| `src/connector/drivers/ftp.py` (수정) | `FtpSession` |
| `src/connector/drivers/postgres.py` (수정) | `PostgresSession` |
| `src/connector/services/collections.py` | 전송, 디스패처, 워커, 보고 |
| `src/connector/schemas.py` (수정) | 요청·응답 모델 |
| `src/connector/api/collections.py` | 라우트 5개 |
| `src/connector/api/app.py` (수정) | 라우터 등록, 생명주기 |
| `src/connector/__main__.py` (수정) | `doctor` 에 세 항목 추가 |

---

## Task 1: 마이그레이션과 열거형

**Files:**
- Create: `migrations/007_create_collections.sql`
- Modify: `src/connector/enums.py`
- Modify: `tests/integration/test_migrate.py`
- Modify: `tests/architecture/test_rules.py`

**Interfaces:**
- Consumes: 없음
- Produces: `ardp.collections`, `ardp.collection_items` 테이블. `CollectionStatus`, `ItemStatus`, `CollectErrorCode` 열거형

- [ ] **Step 1: 마이그레이션 파일을 만든다**

`migrations/007_create_collections.sql` 을 만듭니다. 설계문서 5장의 DDL 을 그대로 옮깁니다.

```sql
-- 수집 요청과 그 안의 파일 항목입니다.
-- collection_items 가 곧 큐입니다. 별도 메시지 브로커를 두지 않습니다.

CREATE TABLE ardp.collections (
    collection_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_connection_ref text        NOT NULL,
    source_path        text        NOT NULL,
    callback_url       text,
    status             text        NOT NULL DEFAULT 'running',
    item_count         integer     NOT NULL DEFAULT 0,
    succeeded_count    integer     NOT NULL DEFAULT 0,
    failed_count       integer     NOT NULL DEFAULT 0,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX collections_by_created ON ardp.collections (created_at DESC);

CREATE TABLE ardp.collection_items (
    ticket_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection_id    bigint      NOT NULL,
    file_ref         text        NOT NULL,
    source_path      text        NOT NULL,
    output_uri       text        NOT NULL,
    status           text        NOT NULL DEFAULT 'queued',
    retry_count      integer     NOT NULL DEFAULT 0,
    next_attempt_at  timestamptz NOT NULL DEFAULT now(),
    claimed_at       timestamptz,
    claimed_by       text,
    size_bytes       bigint,
    source_hash      text,
    error_code       text,
    error            text,
    reported_at      timestamptz,
    started_at       timestamptz,
    finished_at      timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX collection_items_file_ref_key
    ON ardp.collection_items (collection_id, file_ref);
CREATE INDEX collection_items_claimable
    ON ardp.collection_items (next_attempt_at)
    WHERE status = 'queued';
CREATE INDEX collection_items_running
    ON ardp.collection_items (claimed_at)
    WHERE status = 'running';
CREATE INDEX collection_items_unreported
    ON ardp.collection_items (collection_id)
    WHERE reported_at IS NULL AND status IN ('succeeded', 'failed', 'cancelled');
CREATE INDEX collection_items_by_file_ref
    ON ardp.collection_items (file_ref);
```

- [ ] **Step 2: 설계문서 대조 검사가 새 문서도 보게 한다**

`tests/architecture/test_rules.py` 의 `test_the_design_document_has_a_ddl_block` 을
고칩니다. 지금은 `0001-connection-management.md` 만 읽습니다.

```python
def test_the_design_document_has_a_ddl_block():
    """설계서에서 DDL 이 통째로 사라지는 것을 막습니다.

    맞는지는 통합 테스트가 봅니다. 여기서는 있는지만 봅니다.
    """
    design_dir = Path(__file__).resolve().parents[2] / "docs" / "design"
    tables: list[str] = []
    for path in sorted(design_dir.glob("*.md")):
        tables += re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?ardp\.(\w+)", path.read_text(encoding="utf-8"))

    assert tables, "설계서에 DDL 블록이 없다 — 통합 테스트가 대조할 대상을 잃는다"
    assert set(tables) >= {
        "connections",
        "scans",
        "scan_items",
        "collections",
        "collection_items",
    }, f"설계서 DDL 에 핵심 테이블이 빠졌다: {sorted(tables)}"
```

- [ ] **Step 3: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/architecture/test_rules.py::test_the_design_document_has_a_ddl_block -v`
Expected: FAIL. `collections` 와 `collection_items` 가 없다고 나옵니다. 설계문서에는
있지만 검사가 `0001` 만 읽고 있어서입니다. Step 2 를 적용한 뒤에는 PASS 합니다.

- [ ] **Step 4: 통합 테스트의 스키마 대조도 새 문서를 읽게 한다**

`tests/integration/test_migrate.py` 의 `test_the_design_document_matches_the_real_schema`
가 `0001` 만 읽고 있습니다. `docs/design/*.md` 전부를 읽어 합치도록 고칩니다.
DDL 블록을 찾는 정규식(`_TABLE_RE`)은 그대로 두고, 읽는 파일 목록만 넓힙니다.

- [ ] **Step 5: 열거형을 더한다**

`src/connector/enums.py` 끝에 추가합니다.

```python
class CollectionStatus(StrEnum):
    """수집 요청 하나의 상태입니다. 실패한 항목이 있어도 done 입니다."""

    RUNNING = "running"
    DONE = "done"
    CANCELLED = "cancelled"


class ItemStatus(StrEnum):
    """파일 하나의 상태입니다. 오케스트레이터에 보고하는 값과 같습니다."""

    QUEUED = "queued"  # 재시도 대기도 여기다
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


#: 더 이상 바뀌지 않는 상태. 보고 대상이자 요청 완료 판정의 근거다.
TERMINAL_ITEM_STATUS = frozenset(
    {ItemStatus.SUCCEEDED, ItemStatus.FAILED, ItemStatus.CANCELLED}
)


class CollectErrorCode(StrEnum):
    """수집이 왜 실패했는가. 화면과 오케스트레이터가 분기하는 안정적인 키다.

    ProbeCode 와 나누는 기준이 같다 — 무엇을 고쳐야 하는가. 다만 이름공간이
    다르다. ProbeCode 는 연결 테스트의 것이고 이것은 전송의 것이다.
    """

    SOURCE_BUSY = "source_busy"  # 원천이 접속 수를 초과했다
    UNREACHABLE = "unreachable"
    TIMEOUT = "timeout"
    DISK_FULL = "disk_full"  # 임시 파일을 쓸 공간이 없다
    AUTH_FAILED = "auth_failed"
    SOURCE_NOT_FOUND = "source_not_found"
    SOURCE_UNREADABLE = "source_unreadable"
    STORAGE_FAILED = "storage_failed"
    CONNECTION_NOT_FOUND = "connection_not_found"
    UNKNOWN = "unknown"


#: 다시 시도해 볼 만한 것. 나머지는 다시 해도 같은 결과다.
#: 이 집합이 틀리면 영구 오류를 세 번 반복하거나 일시적 오류를 한 번에 포기한다.
RETRYABLE_ERROR_CODES = frozenset(
    {
        CollectErrorCode.SOURCE_BUSY,
        CollectErrorCode.UNREACHABLE,
        CollectErrorCode.TIMEOUT,
        CollectErrorCode.DISK_FULL,
    }
)
```

- [ ] **Step 6: 열거형 단위 테스트를 쓴다**

`tests/unit/test_collect_enums.py` 를 만듭니다.

```python
"""열거형과 분류 집합이 서로 어긋나지 않는지 봅니다."""

from connector.enums import (
    RETRYABLE_ERROR_CODES,
    TERMINAL_ITEM_STATUS,
    CollectErrorCode,
    ItemStatus,
)


def test_retryable_codes_are_real_codes():
    """오타로 만든 집합이 조용히 비어 있지 않게 합니다."""
    assert RETRYABLE_ERROR_CODES
    assert RETRYABLE_ERROR_CODES <= set(CollectErrorCode)


def test_permanent_codes_are_not_retried():
    """다시 해도 같은 결과인 것을 재시도 목록에 넣지 않습니다."""
    for code in (
        CollectErrorCode.AUTH_FAILED,
        CollectErrorCode.SOURCE_NOT_FOUND,
        CollectErrorCode.SOURCE_UNREADABLE,
        CollectErrorCode.STORAGE_FAILED,
        CollectErrorCode.CONNECTION_NOT_FOUND,
        CollectErrorCode.UNKNOWN,
    ):
        assert code not in RETRYABLE_ERROR_CODES


def test_terminal_statuses_do_not_include_queued_or_running():
    """대기와 진행 중을 종료로 다루면 보고가 두 번 나갑니다."""
    assert ItemStatus.QUEUED not in TERMINAL_ITEM_STATUS
    assert ItemStatus.RUNNING not in TERMINAL_ITEM_STATUS
    assert len(TERMINAL_ITEM_STATUS) == 3
```

- [ ] **Step 7: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/unit/test_collect_enums.py tests/architecture/test_rules.py -v`
Expected: PASS

- [ ] **Step 8: 마이그레이션을 실제로 적용해 본다**

```bash
docker compose up -d postgres
uv run --extra dev pytest tests/integration/test_migrate.py -v
```

Expected: PASS. 새 테이블 두 개가 만들어지고 설계문서와 대조됩니다.

- [ ] **Step 9: 커밋**

```bash
git add migrations/007_create_collections.sql src/connector/enums.py \
        tests/unit/test_collect_enums.py tests/architecture/test_rules.py \
        tests/integration/test_migrate.py
git commit -m "feat : 수집 테이블과 열거형 추가

- collections·collection_items 마이그레이션 007
- CollectionStatus·ItemStatus·CollectErrorCode 열거형
- 재시도 가능 코드와 종료 상태 집합
- 설계문서 DDL 검사를 docs/design 전체로 확대"
```

---

## Task 2: 설정

**Files:**
- Modify: `src/connector/config.py`
- Modify: `.env.example`
- Modify: `tests/unit/test_config.py`

**Interfaces:**
- Consumes: 없음
- Produces: `Settings` 에 필드 18개. `collect_max_items_per_request`, `collect_max_concurrent_transfers`, `collect_max_transfers_per_connection`, `collect_max_retries`, `collect_retry_delay_seconds`, `collect_queue_poll_seconds`, `collect_claim_refresh_seconds`, `collect_requeue_after_minutes`, `collect_temp_dir`, `collect_report_interval_seconds`, `collect_report_batch_size`, `collect_max_tickets_per_query`, `collect_shutdown_grace_seconds`, `s3_endpoint`, `s3_access_key`, `s3_secret_key`, `s3_region`, `orchestrator_pg_dsn`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`tests/unit/test_config.py` 에 추가합니다.

```python
def test_per_connection_limit_cannot_exceed_the_global_one(monkeypatch):
    """커넥션당 상한이 전체보다 크면 그 값이 아무 일도 하지 않습니다.

    선언은 됐는데 바꿔도 변화가 없는 설정이 됩니다. 그런 설정은 운영자가
    자기가 아무것도 안 바꿨다는 것을 모르게 만듭니다.
    """
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")
    monkeypatch.setenv("CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS", "4")
    monkeypatch.setenv("CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION", "8")

    with pytest.raises(ValidationError, match="MAX_TRANSFERS_PER_CONNECTION"):
        Settings()


def test_claim_refresh_must_be_shorter_than_requeue(monkeypatch):
    """갱신 주기가 회수 시간보다 길면 살아 있는 워커가 회수됩니다.

    그러면 오래 걸리는 파일이 전부 중복 전송됩니다.
    """
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")
    monkeypatch.setenv("CONNECTOR_COLLECT_CLAIM_REFRESH_SECONDS", "600")
    monkeypatch.setenv("CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES", "5")

    with pytest.raises(ValidationError, match="CLAIM_REFRESH_SECONDS"):
        Settings()


def test_report_batch_cannot_exceed_query_limit(monkeypatch):
    """콜백으로 보낸 것을 폴링으로 되물을 수 없는 상황을 막습니다."""
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")
    monkeypatch.setenv("CONNECTOR_COLLECT_REPORT_BATCH_SIZE", "1000")
    monkeypatch.setenv("CONNECTOR_COLLECT_MAX_TICKETS_PER_QUERY", "500")

    with pytest.raises(ValidationError, match="REPORT_BATCH_SIZE"):
        Settings()


def test_collect_defaults_match_the_design(monkeypatch):
    """기본값이 설계문서 11장과 같은지 봅니다."""
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")

    s = Settings()

    assert s.collect_max_items_per_request == 1000
    assert s.collect_max_concurrent_transfers == 8
    assert s.collect_max_transfers_per_connection == 2
    assert s.collect_max_retries == 2
    assert s.collect_retry_delay_seconds == 5
    assert s.collect_requeue_after_minutes == 5
    assert s.collect_claim_refresh_seconds == 60
    assert s.s3_region == "us-east-1"
    assert s.orchestrator_pg_dsn is None
```

기존 테스트 파일 상단에 `from pydantic import ValidationError` 가 없으면 더합니다.

- [ ] **Step 2: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/unit/test_config.py -v -k collect or per_connection or claim_refresh or report_batch`
Expected: FAIL. `Settings` 에 그런 필드가 없습니다.

- [ ] **Step 3: 설정 필드를 더한다**

`src/connector/config.py` 의 `Settings` 안, 기존 페이지네이션 필드 앞에 넣습니다.

```python
    # ── 수집 ────────────────────────────────────────────────────────
    #: 한 요청에 받는 파일 수 상한. 넘으면 400 이고 조용히 자르지 않는다.
    #: 1000 인 근거는 본문이 300KB 내외가 되어 일반 요청과 다르지 않은 크기다.
    collect_max_items_per_request: int = Field(default=1000, ge=1)

    #: 프로세스 전체의 동시 전송 수. 우리 프로세스를 보호하는 값이다.
    collect_max_concurrent_transfers: int = Field(default=8, ge=1)

    #: 원천 하나에 대한 동시 전송 수. 고객 원천을 보호하는 값이다.
    #: 전역만 있으면 10만 건이 한 FTP 로 몰린다.
    collect_max_transfers_per_connection: int = Field(default=2, ge=1)

    #: 일시적 오류를 몇 «번 더» 시도할지. 2 면 최초 포함 총 3회다.
    collect_max_retries: int = Field(default=2, ge=0)

    #: 첫 재시도까지의 대기. 이후 3배씩 늘어난다.
    collect_retry_delay_seconds: int = Field(default=5, ge=1)

    #: 디스패처가 큐를 확인하는 주기.
    collect_queue_poll_seconds: int = Field(default=1, ge=1)

    #: 진행 중인 항목의 claimed_at 을 갱신하는 주기.
    collect_claim_refresh_seconds: int = Field(default=60, ge=1)

    #: 갱신이 이 시간 동안 없으면 대기로 되돌린다. 워커가 죽었다는 뜻이다.
    collect_requeue_after_minutes: int = Field(default=5, ge=1)

    #: 전송 중인 파일이 잠시 놓이는 곳. 비우면 시스템 임시 디렉터리를 쓴다.
    collect_temp_dir: str = ""

    #: 콜백 보고 주기.
    collect_report_interval_seconds: int = Field(default=5, ge=1)

    #: 한 번에 보고하는 항목 수. 파일마다 보내면 10만 건에 10만 요청이다.
    collect_report_batch_size: int = Field(default=200, ge=1)

    #: 상태 조회 한 번에 물을 수 있는 티켓 수.
    collect_max_tickets_per_query: int = Field(default=500, ge=1)

    #: 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간.
    collect_shutdown_grace_seconds: int = Field(default=30, ge=1)

    # ── 오브젝트 스토리지 ───────────────────────────────────────────
    #: 비우면 수집 API 가 503 을 낸다. 서비스는 뜨고 스캔은 동작한다.
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    # ── 오케스트레이터 DB ───────────────────────────────────────────
    #: 커넥션 정보를 조회할 곳. 이번 마일스톤에서는 비워 두고 우리 테이블을
    #: 읽는다 (설계문서 0002 13장). 비어 있어도 서비스는 뜬다.
    orchestrator_pg_dsn: str | None = None
```

`collect_temp_dir` 를 `str` 로 두고 빈 문자열을 기본값으로 삼는 이유는 `Path` 기본값을
설정에 두면 그것이 코드에 박힌 경로가 되기 때문입니다. 실제 경로 결정은 Task 8 에서
합니다.

- [ ] **Step 4: 관계 검증을 더한다**

`_bounds_make_sense_together` 안, 기존 검사 뒤에 이어 붙입니다.

```python
        if self.collect_max_transfers_per_connection > self.collect_max_concurrent_transfers:
            raise ValueError(
                f"MAX_TRANSFERS_PER_CONNECTION({self.collect_max_transfers_per_connection}) 은 "
                f"MAX_CONCURRENT_TRANSFERS({self.collect_max_concurrent_transfers}) 보다 "
                "클 수 없다 — 크면 그 값이 아무 일도 하지 않는다"
            )
        if self.collect_claim_refresh_seconds >= self.collect_requeue_after_minutes * 60:
            raise ValueError(
                f"CLAIM_REFRESH_SECONDS({self.collect_claim_refresh_seconds}) 는 "
                f"REQUEUE_AFTER_MINUTES({self.collect_requeue_after_minutes}분) 보다 "
                "짧아야 한다 — 아니면 살아 있는 워커가 회수된다"
            )
        if self.collect_report_batch_size > self.collect_max_tickets_per_query:
            raise ValueError(
                f"REPORT_BATCH_SIZE({self.collect_report_batch_size}) 는 "
                f"MAX_TICKETS_PER_QUERY({self.collect_max_tickets_per_query}) 보다 "
                "클 수 없다 — 보낸 것을 되물을 수 없게 된다"
            )
```

- [ ] **Step 5: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/unit/test_config.py -v`
Expected: PASS

- [ ] **Step 6: `.env.example` 에 18개를 적는다**

기존 파일 끝에 두 절을 더합니다. 기존 절과 같은 형태로 각 값에 왜 그 값인지를 적습니다.
파일 첫머리의 `여기 있는 15개 중` 문장을 `여기 있는 33개 중`으로 고치고,
`나머지 14개는` 을 `나머지 27개는`으로 고칩니다. 반드시 채워야 하는 것은
`CONNECTOR_PG_DSN` 과 오브젝트 스토리지 네 개, 합쳐 다섯 개라고 적습니다.

```ini
# ══════════════════════════════════════════════════════════════════════
#  수집 — POST /collections 로 등록된 전송 작업
# ══════════════════════════════════════════════════════════════════════

# 한 요청에 받을 수 있는 파일 수입니다. 넘으면 400 이고 조용히 자르지 않습니다.
# 이 값이면 요청 본문이 300KB 내외가 되어 일반적인 요청과 다르지 않습니다.
# 파일 10만 개는 부르는 쪽이 100 번 나누어 보내게 됩니다.
CONNECTOR_COLLECT_MAX_ITEMS_PER_REQUEST=1000

# 프로세스 전체에서 동시에 옮기는 파일 수입니다. 우리 프로세스를 보호합니다.
CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS=8

# 원천 하나에 대해 동시에 옮기는 파일 수입니다. 고객 원천을 보호합니다.
# **이 값이 없으면 파일 10만 개가 전부 같은 FTP 로 몰립니다.** 요청이 100 건으로
# 나뉘어 와도 원천은 하나이기 때문입니다.
# FTP 는 전송 하나에 제어 커넥션과 데이터 커넥션을 함께 쓰므로, 2 여도 서버
# 입장에서는 4 개로 보일 수 있습니다.
CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION=2

# 일시적 오류를 몇 «번 더» 시도할지입니다. 2 면 최초 시도를 포함해 총 3 회입니다.
# 여기서 실패하면 오케스트레이터에 보고하고, 다시 할지는 그쪽이 정합니다.
CONNECTOR_COLLECT_MAX_RETRIES=2

# 첫 재시도까지 기다리는 시간(초)입니다. 재시도마다 3 배씩 늘어납니다.
# 기본값이면 5 초, 15 초입니다.
CONNECTOR_COLLECT_RETRY_DELAY_SECONDS=5

# 디스패처가 큐를 확인하는 주기(초)입니다. 새 요청이 접수되면 즉시 깨우므로
# 이 주기 때문에 늦어지지 않습니다. 신호가 유실됐을 때의 안전망입니다.
CONNECTOR_COLLECT_QUEUE_POLL_SECONDS=1

# 전송 중인 항목이 살아 있음을 알리는 주기(초)입니다.
# **REQUEUE_AFTER_MINUTES 보다 짧아야 서비스가 뜹니다.**
CONNECTOR_COLLECT_CLAIM_REFRESH_SECONDS=60

# 위 갱신이 이 시간(분) 동안 없으면 대기로 되돌립니다. 워커가 죽었다는 뜻입니다.
# 전송이 오래 걸려도 갱신이 계속되므로 3 시간짜리 파일도 회수되지 않습니다.
CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES=5

# 전송 중인 파일이 잠시 놓이는 곳입니다. 비우면 시스템 임시 디렉터리를 씁니다.
# **필요한 공간은 MAX_CONCURRENT_TRANSFERS 곱하기 가장 큰 파일 크기입니다.**
CONNECTOR_COLLECT_TEMP_DIR=

# 완료를 콜백으로 보내는 주기(초)와 한 번에 보내는 개수입니다.
# 파일마다 보내면 10만 건에 요청이 10만 번입니다.
CONNECTOR_COLLECT_REPORT_INTERVAL_SECONDS=5
CONNECTOR_COLLECT_REPORT_BATCH_SIZE=200

# 상태 조회 한 번에 물을 수 있는 티켓 수입니다.
# **REPORT_BATCH_SIZE 보다 크거나 같아야 서비스가 뜹니다** — 작으면 콜백으로
# 보낸 것을 폴링으로 되물을 수 없습니다.
CONNECTOR_COLLECT_MAX_TICKETS_PER_QUERY=500

# 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간(초)입니다.
CONNECTOR_COLLECT_SHUTDOWN_GRACE_SECONDS=30


# ══════════════════════════════════════════════════════════════════════
#  오브젝트 스토리지 — 수집한 파일이 놓이는 곳
# ══════════════════════════════════════════════════════════════════════

# **비우면 수집 API 가 503 을 냅니다.** 서비스는 뜨고 커넥션 관리와 스캔은
# 정상 동작합니다.
#
# 버킷 이름은 여기 없습니다. output_uri 가 s3://버킷/키 형태로 오므로 그 안에
# 이미 들어 있습니다. 설정에 또 두면 둘이 어긋났을 때 어느 쪽이 이기는지
# 실행해 봐야 알게 됩니다.
CONNECTOR_S3_ENDPOINT=
CONNECTOR_S3_ACCESS_KEY=
CONNECTOR_S3_SECRET_KEY=
CONNECTOR_S3_REGION=us-east-1


# ══════════════════════════════════════════════════════════════════════
#  오케스트레이터 DB — 커넥션 정보를 조회할 곳
# ══════════════════════════════════════════════════════════════════════

# **이번 마일스톤에서는 비워 둡니다.** 오케스트레이터의 job 테이블이 아직
# 만들어지지 않아서, 커넥터가 자기 connections 테이블을 읽습니다.
# 자세한 것은 docs/design/0002-collection.md 13장에 있습니다.
#
# 그쪽 설계가 나오면 읽기 전용 계정으로 이 값을 채웁니다.
CONNECTOR_ORCHESTRATOR_PG_DSN=
```

- [ ] **Step 7: 설정 검사를 돌린다**

`tests/architecture/test_rules.py::test_no_setting_is_declared_and_then_ignored` 가
선언만 하고 안 읽는 설정을 잡습니다. 이 시점에는 새 설정을 읽는 코드가 없으므로
실패합니다. 그 검사가 어떤 형태로 예외를 허용하는지 확인하고, 허용 목록이 있으면
Task 9 까지 임시로 등록합니다. 없으면 이 Task 를 Task 9 뒤로 미룹니다.

Run: `uv run --extra dev pytest tests/architecture/test_rules.py -v`

- [ ] **Step 8: 커밋**

```bash
git add src/connector/config.py .env.example tests/unit/test_config.py
git commit -m "feat : 수집 설정 18개 추가

- 전송 상한·재시도·갱신 주기 등 수집 설정 13개
- 오브젝트 스토리지 설정 4개
- 오케스트레이터 DSN 1개
- 상한 관계 검증 3건 (전역·커넥션당, 갱신·회수, 보고·조회)
- .env.example 에 근거와 함께 기재"
```

---

## Task 3: 저장소

**Files:**
- Create: `src/connector/repositories/collections.py`
- Modify: `src/connector/domain.py`
- Create: `tests/integration/test_collection_repository.py`

**Interfaces:**
- Consumes: Task 1 의 테이블과 열거형
- Produces:
  - `Collection`, `CollectionItem`, `ItemReport` 데이터클래스
  - `class CollectionRepository`:
    - `async def create(self, *, job_connection_ref: str, source_path: str, callback_url: str | None, items: list[NewItem]) -> tuple[int, int, int]` — `(collection_id, accepted_count, duplicate_count)`
    - `async def claim_one(self, *, job_connection_ref: str, worker_id: str) -> CollectionItem | None`
    - `async def mark_succeeded(self, ticket_id: int, *, output_uri: str, size_bytes: int, source_hash: str) -> None`
    - `async def mark_failed(self, ticket_id: int, *, code: CollectErrorCode, message: str) -> None`
    - `async def defer(self, ticket_id: int, *, delay_seconds: int) -> None`
    - `async def refresh_claims(self, ticket_ids: list[int]) -> None`
    - `async def requeue_stale(self, *, older_than_minutes: int) -> int`
    - `async def waiting_by_connection(self) -> dict[str, int]`
    - `async def cancel(self, collection_id: int) -> int`
    - `async def unreported(self, collection_id: int, *, limit: int) -> list[ItemReport]`
    - `async def mark_reported(self, ticket_ids: list[int]) -> None`
    - `async def reports_by_file_ref(self, file_refs: list[str]) -> list[ItemReport]`
    - `async def reports_by_ticket_id(self, ticket_ids: list[int]) -> list[ItemReport]`
    - `async def get(self, collection_id: int) -> Collection | None`
    - `async def fetch_connection(self, job_connection_ref: str) -> tuple[str, dict, str | None] | None` — `(connection_type, config, secret)`

- [ ] **Step 1: 도메인 데이터클래스를 더한다**

`src/connector/domain.py` 에 추가합니다.

```python
@dataclass(frozen=True, slots=True)
class NewItem:
    """접수할 때 받는 파일 하나. 아직 티켓이 없다."""

    file_ref: str
    source_path: str
    output_uri: str


@dataclass(frozen=True, slots=True)
class Collection:
    collection_id: int
    job_connection_ref: str
    source_path: str
    callback_url: str | None
    status: CollectionStatus
    item_count: int
    succeeded_count: int
    failed_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CollectionItem:
    """워커가 집어 온 항목. 옮기는 데 필요한 것만 담는다."""

    ticket_id: int
    collection_id: int
    file_ref: str
    source_path: str
    output_uri: str
    retry_count: int


@dataclass(frozen=True, slots=True)
class ItemReport:
    """밖으로 나가는 결과 하나. 콜백과 폴링이 같은 것을 쓴다.

    size_bytes 와 source_hash 가 None 인 것은 아직 안 옮겼다는 뜻이다.
    0 으로 채우면 0 바이트 파일과 구분되지 않는다.
    """

    ticket_id: int
    file_ref: str
    state: ItemStatus
    output_uri: str | None
    size_bytes: int | None
    source_hash: str | None
    error_code: str | None
    error: str | None
```

- [ ] **Step 2: 접수와 선점 테스트를 쓴다**

`tests/integration/test_collection_repository.py` 를 만듭니다.

```python
"""수집 저장소. 선점과 회수를 실제 Postgres 로 확인합니다.

FOR UPDATE SKIP LOCKED 를 이 서비스에서 처음 씁니다. 워커 여러 개가 같은
파일을 두 번 집지 않는다는 것은 실제로 동시에 돌려 봐야 알 수 있습니다.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from connector.domain import NewItem
from connector.enums import CollectErrorCode, ItemStatus
from connector.repositories.collections import CollectionRepository

pytestmark = pytest.mark.asyncio


async def test_accepting_the_same_request_twice_does_not_double_the_tickets(pool):
    """중복 제출이 티켓을 두 벌 만들지 않습니다.

    응답이 중간에 끊겨서 부르는 쪽이 다시 보내는 일이 실제로 생깁니다.
    """
    repo = CollectionRepository(pool)
    items = [NewItem("f-1", "/a.csv", "s3://b/a.csv")]

    cid, accepted, dup = await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None, items=items
    )
    assert (accepted, dup) == (1, 0)

    # 같은 collection 에 같은 file_ref 를 다시 넣는다
    accepted2, dup2 = await repo.add_items(cid, items)
    assert (accepted2, dup2) == (0, 1)


async def test_two_workers_never_claim_the_same_ticket(pool):
    """동시에 집어도 같은 티켓이 두 워커에 가지 않습니다."""
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem(f"f-{i}", f"/{i}.csv", f"s3://b/{i}.csv") for i in range(20)],
    )

    claimed = await asyncio.gather(
        *[repo.claim_one(job_connection_ref="jc-1", worker_id=f"w{i}") for i in range(20)]
    )
    ids = [c.ticket_id for c in claimed if c is not None]

    assert len(ids) == 20
    assert len(set(ids)) == 20, "같은 티켓을 두 워커가 집었다"


async def test_claiming_never_returns_another_connections_item(pool):
    """워커는 자기 커넥션의 항목만 집습니다."""
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    await repo.create(
        job_connection_ref="jc-2", source_path="/", callback_url=None,
        items=[NewItem("f-2", "/b.csv", "s3://b/b.csv")],
    )

    got = await repo.claim_one(job_connection_ref="jc-2", worker_id="w1")

    assert got is not None
    assert got.file_ref == "f-2"
```

- [ ] **Step 3: 회수와 갱신 테스트를 쓴다**

같은 파일에 이어서 씁니다.

```python
async def test_a_stale_claim_goes_back_to_the_queue(pool):
    """워커가 죽으면 그 항목이 영원히 running 으로 남지 않습니다.

    이것이 없으면 오케스트레이터가 영원히 기다리고 아무도 그 사실을 모릅니다.
    """
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="dead")
    assert item is not None

    # 워커가 죽은 상황을 만든다
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.collection_items SET claimed_at = $1 WHERE ticket_id = $2",
            datetime.now(UTC) - timedelta(minutes=30),
            item.ticket_id,
        )

    assert await repo.requeue_stale(older_than_minutes=5) == 1
    again = await repo.claim_one(job_connection_ref="jc-1", worker_id="alive")
    assert again is not None and again.ticket_id == item.ticket_id


async def test_a_refreshed_claim_is_not_requeued(pool):
    """살아 있는 워커의 항목은 회수되지 않습니다.

    3 시간짜리 파일이 중복 전송되지 않는 근거입니다.
    """
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="alive")
    assert item is not None

    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.collection_items SET claimed_at = $1 WHERE ticket_id = $2",
            datetime.now(UTC) - timedelta(minutes=30),
            item.ticket_id,
        )
    await repo.refresh_claims([item.ticket_id])

    assert await repo.requeue_stale(older_than_minutes=5) == 0
```

- [ ] **Step 4: 재시도와 취소 테스트를 쓴다**

```python
async def test_deferring_puts_the_item_back_with_a_delay(pool):
    """일시적 오류는 실패가 아니라 나중에 다시 하는 것입니다."""
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert item is not None

    await repo.defer(item.ticket_id, delay_seconds=300)

    assert await repo.claim_one(job_connection_ref="jc-1", worker_id="w2") is None


async def test_cancel_leaves_running_items_alone(pool):
    """전송 중인 것을 끊으면 스토리지에 잘린 파일이 남습니다."""
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None,
        items=[NewItem(f"f-{i}", f"/{i}.csv", f"s3://b/{i}.csv") for i in range(3)],
    )
    running = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert running is not None

    cancelled = await repo.cancel(cid)

    assert cancelled == 2
    async with pool.acquire() as conn:
        state = await conn.fetchval(
            "SELECT status FROM ardp.collection_items WHERE ticket_id = $1",
            running.ticket_id,
        )
    assert state == ItemStatus.RUNNING


async def test_a_reported_item_is_not_reported_again(pool):
    """같은 완료를 두 번 보내지 않습니다."""
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert item is not None
    await repo.mark_succeeded(
        item.ticket_id, output_uri="s3://b/a.csv", size_bytes=10, source_hash="sha256:x"
    )

    first = await repo.unreported(cid, limit=100)
    assert len(first) == 1
    await repo.mark_reported([r.ticket_id for r in first])

    assert await repo.unreported(cid, limit=100) == []
```

- [ ] **Step 5: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/integration/test_collection_repository.py -v`
Expected: FAIL. `connector.repositories.collections` 모듈이 없습니다.

- [ ] **Step 6: 저장소를 구현한다**

`src/connector/repositories/collections.py` 를 만듭니다. SQL 은 전부 모듈 상수로
두고 값은 `$1` 파라미터로만 넘깁니다. 기존 `repositories/scans.py` 의 형태를
따릅니다.

접수는 `UNNEST` 로 배열 세 개를 펼쳐 한 번에 넣습니다. 상한이 1000 이라 COPY 가
필요 없습니다.

```python
_INSERT_ITEMS = """
INSERT INTO ardp.collection_items (collection_id, file_ref, source_path, output_uri)
SELECT $1, f, s, o
  FROM unnest($2::text[], $3::text[], $4::text[]) AS t(f, s, o)
ON CONFLICT (collection_id, file_ref) DO NOTHING
RETURNING ticket_id
"""
```

선점은 두 문장을 한 트랜잭션에 넣고 곧바로 커밋합니다.

```python
_CLAIM_ONE = """
WITH picked AS (
    SELECT i.ticket_id
      FROM ardp.collection_items i
      JOIN ardp.collections c USING (collection_id)
     WHERE c.job_connection_ref = $1
       AND i.status = 'queued'
       AND i.next_attempt_at <= now()
     ORDER BY i.ticket_id
     LIMIT 1
     FOR UPDATE OF i SKIP LOCKED
)
UPDATE ardp.collection_items i
   SET status = 'running',
       claimed_at = now(),
       claimed_by = $2,
       started_at = coalesce(i.started_at, now())
  FROM picked p
 WHERE i.ticket_id = p.ticket_id
RETURNING i.ticket_id, i.collection_id, i.file_ref, i.source_path,
          i.output_uri, i.retry_count
"""
```

회수는 갱신 시각만 봅니다.

```python
_REQUEUE_STALE = """
UPDATE ardp.collection_items
   SET status = 'queued', claimed_at = NULL, claimed_by = NULL
 WHERE status = 'running'
   AND claimed_at < now() - make_interval(mins => $1)
RETURNING ticket_id
"""
```

`fetch_connection` 은 이번 마일스톤에서 커넥터 자신의 `connections` 를 읽습니다.
`job_connection_ref` 를 `connection_id` 로 해석합니다.

```python
#: 이번 마일스톤에서는 우리 테이블을 읽는다. 오케스트레이터의 job 테이블이
#: 아직 없기 때문이다 (설계문서 0002 13장). 그쪽 설계가 나오면 이 상수와
#: fetch_connection 의 파라미터 해석만 바꾼다. 다른 곳은 안 바뀐다.
_FETCH_CONNECTION = """
SELECT connection_type, config, secret
  FROM ardp.connections
 WHERE connection_id = $1
"""
```

`mark_succeeded` 와 `mark_failed` 는 `collections` 의 집계 컬럼도 같이 올립니다.
한 트랜잭션 안에서 처리합니다.

- [ ] **Step 7: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/integration/test_collection_repository.py -v`
Expected: PASS

- [ ] **Step 8: 아키텍처 검사를 돌린다**

Run: `uv run --extra dev pytest tests/architecture/test_rules.py -v`
Expected: PASS. SQL 이 `repositories/` 안에 있고 값이 전부 파라미터인지 확인합니다.

- [ ] **Step 9: 커밋**

```bash
git add src/connector/repositories/collections.py src/connector/domain.py \
        tests/integration/test_collection_repository.py
git commit -m "feat : 수집 저장소 구현

- UNNEST 배열로 항목 일괄 접수, ON CONFLICT 로 중복 무시
- FOR UPDATE SKIP LOCKED 선점, 집은 뒤 즉시 커밋
- claimed_at 갱신과 만료 회수
- 일시적 오류 지연 재시도
- 취소는 대기 항목만, 진행 중은 유지
- 보고 대상 조회와 reported_at 기록
- 커넥션 조회는 우리 connections 테이블 (0002 13장)"
```

---

## Task 4: 오브젝트 스토리지 어댑터

**Files:**
- Create: `src/connector/storage.py`
- Create: `tests/unit/test_storage.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: Task 2 의 `s3_*` 설정
- Produces:
  - `def parse_s3_uri(uri: str) -> tuple[str, str]` — `(bucket, key)`. 형식이 아니면 `ValueError`
  - `class ObjectStore`:
    - `def __init__(self, settings: Settings) -> None`
    - `async def upload(self, local_path: Path, output_uri: str) -> None`
    - `def is_configured(self) -> bool`

- [ ] **Step 1: 의존성을 더한다**

`pyproject.toml` 의 `dependencies` 에 `"boto3>=1.35"` 를, `dev` 에 `"moto[s3]>=5.0"` 을
더합니다.

```bash
uv sync --extra dev
```

- [ ] **Step 2: 실패하는 테스트를 쓴다**

`tests/unit/test_storage.py` 를 만듭니다.

```python
"""오브젝트 스토리지 어댑터. moto 로 인프로세스 S3 를 씁니다.

pyftpdlib 를 쓴 이유와 같습니다. 순수 파이썬이라 컨테이너보다 가볍고
이 폴더 안에서 테스트가 완결됩니다.
"""

from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from connector.config import Settings
from connector.storage import ObjectStore, parse_s3_uri


def test_parsing_an_s3_uri():
    assert parse_s3_uri("s3://ardp/jobs/8/a.csv") == ("ardp", "jobs/8/a.csv")


@pytest.mark.parametrize("bad", ["", "http://x/y", "s3://", "s3://bucket", "/jobs/a.csv"])
def test_a_uri_we_cannot_write_to_is_rejected(bad: str):
    """조용히 엉뚱한 곳에 쓰지 않습니다. 버킷이나 키가 없으면 거절합니다."""
    with pytest.raises(ValueError):
        parse_s3_uri(bad)


def test_an_unconfigured_store_says_so():
    """설정이 없으면 수집 API 가 503 을 내야 합니다. 그 판단의 근거입니다."""
    s = Settings(pg_dsn="postgresql://x:y@127.0.0.1:5432/z")
    assert ObjectStore(s).is_configured() is False


@pytest.mark.asyncio
@mock_aws
async def test_uploading_a_file(tmp_path: Path):
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
    src = tmp_path / "a.csv"
    src.write_bytes(b"id,name\n1,kim\n")

    s = Settings(
        pg_dsn="postgresql://x:y@127.0.0.1:5432/z",
        s3_endpoint="http://127.0.0.1:5000",
        s3_access_key="k",
        s3_secret_key="v",
    )
    await ObjectStore(s).upload(src, "s3://ardp/jobs/8/a.csv")

    body = boto3.client("s3", region_name="us-east-1").get_object(
        Bucket="ardp", Key="jobs/8/a.csv"
    )["Body"].read()
    assert body == b"id,name\n1,kim\n"
```

- [ ] **Step 3: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/unit/test_storage.py -v`
Expected: FAIL. `connector.storage` 모듈이 없습니다.

- [ ] **Step 4: 어댑터를 구현한다**

`src/connector/storage.py` 를 만듭니다.

```python
"""오브젝트 스토리지에 파일을 올립니다.

boto3 는 blocking 이라 asyncio.to_thread 로 감쌉니다. FTP 드라이버가
ftplib 을 그렇게 다루는 것과 같습니다.

버킷 이름을 설정에 두지 않습니다. output_uri 가 s3://버킷/키 형태로 오므로
그 안에 이미 있습니다. 설정에 또 두면 둘이 어긋났을 때 어느 쪽이 이기는지
실행해 봐야 알게 됩니다.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import boto3
from botocore.client import Config

from connector.config import Settings

SCHEME = "s3://"


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """`s3://버킷/키` 를 둘로 나눕니다.

    형식이 아니면 ValueError 를 냅니다. 조용히 기본 버킷으로 넘어가면
    다른 실행의 산출물 자리에 쓰고도 성공한 것처럼 보입니다.
    """
    if not uri.startswith(SCHEME):
        raise ValueError(f"{uri!r}: s3:// 로 시작해야 한다")
    bucket, _, key = uri[len(SCHEME) :].partition("/")
    if not bucket or not key:
        raise ValueError(f"{uri!r}: 버킷과 키가 모두 있어야 한다")
    return bucket, key


class ObjectStore:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = None

    def is_configured(self) -> bool:
        return bool(self._settings.s3_endpoint)

    def _ensure_client(self):
        """path-style 을 강제한다.

        boto3 기본값은 virtual-host 스타일(http://버킷.호스트/)이다.
        SeaweedFS 도 사내 MinIO 도 그 이름을 DNS 로 풀지 못한다. 기본값
        그대로 두면 연결은 되는데 버킷을 못 찾는 형태로 실패하고, 그
        메시지는 자격증명 문제처럼 보인다.
        """
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self._settings.s3_endpoint,
                aws_access_key_id=self._settings.s3_access_key or None,
                aws_secret_access_key=self._settings.s3_secret_key or None,
                region_name=self._settings.s3_region,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            )
        return self._client

    async def upload(self, local_path: Path, output_uri: str) -> None:
        """파일 하나를 올립니다.

        upload_fileobj 가 큰 파일을 알아서 멀티파트로 나눠 올립니다.
        읽어서 put_object 로 넘기면 파일이 통째로 메모리에 올라갑니다.
        """
        bucket, key = parse_s3_uri(output_uri)
        client = self._ensure_client()

        def _put() -> None:
            with local_path.open("rb") as fh:
                client.upload_fileobj(fh, bucket, key)

        await asyncio.to_thread(_put)
```

- [ ] **Step 5: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/unit/test_storage.py -v`
Expected: PASS

- [ ] **Step 6: 커밋**

```bash
git add src/connector/storage.py tests/unit/test_storage.py pyproject.toml uv.lock
git commit -m "feat : 오브젝트 스토리지 어댑터 추가

- boto3 를 to_thread 로 감싼 업로드
- upload_fileobj 로 큰 파일 멀티파트 처리
- path-style 주소 강제
- s3:// URI 파싱, 버킷이나 키가 없으면 거절
- 설정 미구성 여부 확인 (수집 API 503 판단 근거)
- moto 로 인프로세스 S3 테스트"
```

---

## Task 5: 드라이버 세션과 FTP 전송

**Files:**
- Modify: `src/connector/drivers/base.py`
- Modify: `src/connector/drivers/ftp.py`
- Modify: `src/connector/errors.py`
- Create: `tests/integration/test_ftp_session.py`
- Create: `tests/unit/test_collect_error_mapping.py`

**Interfaces:**
- Consumes: Task 1 의 `CollectErrorCode`
- Produces:
  - `class CollectFailure(Exception)` — `code: CollectErrorCode`, `message: str`
  - `class Sink(Protocol)` — `def write(self, data: bytes) -> object`
  - `class Session(Protocol)` — `async def copy_to(self, source_path: str, sink: Sink) -> None`
  - `Driver.open_session(config, secret, *, timeout_seconds) -> AsyncContextManager[Session]`
  - `FtpDriver.open_session` 구현

- [ ] **Step 1: 예외를 더한다**

`src/connector/errors.py` 에 추가합니다.

```python
class CollectFailure(Exception):
    """전송이 실패했다. **왜 실패했는지가 코드로 붙어 있다.**

    스캔은 예외 클래스 이름이 붙은 문자열만 남겨서, 화면이 사유를 알려면
    그 문자열을 파싱해야 한다. 수집은 처음부터 코드를 갖는다.
    """

    def __init__(self, code: CollectErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
```

- [ ] **Step 2: 오류 분류 단위 테스트를 쓴다**

`tests/unit/test_collect_error_mapping.py` 를 만듭니다.

```python
"""FTP 응답 코드를 우리 분류로 옮기는 부분입니다.

이것이 틀리면 영구 오류를 세 번 반복하거나 일시적 오류를 한 번에 포기합니다.
유형별 판별은 드라이버 안에서 끝나야 하므로 테스트도 드라이버 함수를 봅니다.
"""

import ftplib

import pytest

from connector.drivers.ftp import collect_error_of
from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("421 Too many connections", CollectErrorCode.SOURCE_BUSY),
        ("530 Not logged in", CollectErrorCode.AUTH_FAILED),
        ("550 No such file or directory", CollectErrorCode.SOURCE_NOT_FOUND),
        ("550 Permission denied", CollectErrorCode.SOURCE_UNREADABLE),
    ],
)
def test_ftp_replies_map_to_our_codes(raw: str, expected: CollectErrorCode):
    assert collect_error_of(ftplib.error_perm(raw)) is expected


def test_a_refused_connection_is_temporary():
    """원천이 잠깐 없는 것과 고장난 것은 다른 사건입니다."""
    code = collect_error_of(ConnectionRefusedError())
    assert code in RETRYABLE_ERROR_CODES


def test_a_timeout_is_temporary():
    assert collect_error_of(TimeoutError()) in RETRYABLE_ERROR_CODES


def test_no_space_left_is_temporary():
    """다른 전송이 끝나면 공간이 생깁니다."""
    err = OSError(28, "No space left on device")
    assert collect_error_of(err) is CollectErrorCode.DISK_FULL


def test_an_unclassified_error_is_not_silently_a_success():
    """분류를 못 붙인 것이 조용히 성공처럼 보이지 않게 합니다."""
    assert collect_error_of(RuntimeError("뭔가 이상함")) is CollectErrorCode.UNKNOWN
```

`550` 이 둘로 갈리는 것은 메시지 문자열을 봐야 합니다. `permission` 또는 `denied` 가
들어 있으면 `SOURCE_UNREADABLE`, 아니면 `SOURCE_NOT_FOUND` 로 둡니다.

- [ ] **Step 3: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/unit/test_collect_error_mapping.py -v`
Expected: FAIL. `collect_error_of` 가 없습니다.

- [ ] **Step 4: `Session` 프로토콜을 더한다**

`src/connector/drivers/base.py` 에 추가합니다.

```python
@runtime_checkable
class Sink(Protocol):
    """바이트를 받는 곳. 파일 객체가 그대로 맞는다."""

    def write(self, data: bytes) -> object: ...


@runtime_checkable
class Session(Protocol):
    """접속 하나. 열려 있는 동안 항목 여러 개를 옮긴다.

    **파일마다 접속을 새로 열지 않기 위해 있다.** 10만 개를 옮길 때
    파일마다 로그인하면 왕복이 10만 번이고, 작은 파일이 많은 원천에서는
    그 시간이 전송 시간보다 커진다.
    """

    async def copy_to(self, source_path: str, sink: Sink) -> None:
        """항목 하나를 sink 에 밀어 넣는다. **스토리지를 모른다.**

        `Sink` 가 요구하는 것은 `write` 하나뿐이라 드라이버가 받는 것은
        임시 파일이지 스토리지가 아니다. 드라이버가 업로드까지 하면
        유형이 늘 때마다 그 코드가 복제된다.

        **끌어오지 않고 밀어내는 이유는 설계문서 0002 7장에 있다** —
        `asyncpg` 의 COPY 가 밀어내는 API 라서, 반복자로 뒤집으면 큐와
        생산자 태스크와 예외 전달 배관이 붙는다.
        """
        ...
```

`Driver` 프로토콜에 추가합니다.

```python
    def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AbstractAsyncContextManager[Session]:
        """전송용 접속을 연다. probe·walk 와 달리 여러 번 읽는다."""
        ...
```

- [ ] **Step 5: `FtpSession` 을 구현한다**

`src/connector/drivers/ftp.py` 에 추가합니다. `ftplib` 이 blocking 이므로 기존
`walk` 과 같이 `asyncio.to_thread` 로 감쌉니다.

`copy_to` 는 `transfercmd("RETR ...")` 로 소켓을 얻어 청크 단위로 읽고, 받은
청크마다 `sink.write(chunk)` 를 부릅니다. 소켓이 닫히면 `voidresp()` 로 응답을
받습니다. `recv` 와 `write` 는 모두 blocking 이므로 `asyncio.to_thread` 로 감싼
루프 하나 안에서 끝냅니다 — 청크마다 스레드를 오가면 왕복이 청크 수만큼 늘어납니다.

```python
#: 한 번에 읽는 크기. 너무 작으면 왕복이 늘고, 너무 크면 진행 표시가 뜸해진다.
_CHUNK = 1 << 20  # 1MB


def collect_error_of(exc: BaseException) -> CollectErrorCode:
    """예외를 우리 분류로 옮긴다. **유형별 판별은 여기서 끝난다.**

    이 판별이 서비스 층으로 나가면 거기 유형별 분기가 생긴다.
    """
    if isinstance(exc, TimeoutError):
        return CollectErrorCode.TIMEOUT
    if isinstance(exc, ConnectionRefusedError | OSError) and getattr(exc, "errno", None) == 28:
        return CollectErrorCode.DISK_FULL
    if isinstance(exc, ConnectionRefusedError | ConnectionResetError):
        return CollectErrorCode.UNREACHABLE
    if isinstance(exc, ftplib.error_temp | ftplib.error_perm):
        return _of_reply(str(exc))
    if isinstance(exc, OSError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN
```

`_of_reply` 는 앞 세 자리로 나눕니다. `421` 은 `SOURCE_BUSY`, `530` 은
`AUTH_FAILED`, `550` 은 메시지에 `permission` 이나 `denied` 가 있으면
`SOURCE_UNREADABLE` 아니면 `SOURCE_NOT_FOUND` 입니다. 나머지는 `UNKNOWN` 입니다.

`errno == 28` 검사를 `ConnectionRefusedError` 검사보다 앞에 두는 것이 중요합니다.
순서가 바뀌면 디스크 부족이 `UNREACHABLE` 로 분류되어 엉뚱한 안내가 나갑니다.

- [ ] **Step 6: FTP 세션 통합 테스트를 쓴다**

`tests/integration/test_ftp_session.py` 를 만듭니다. 기존 `ftp_server` 픽스처를
씁니다.

```python
"""FTP 세션. 실제로 파일을 옮겨 오는지 봅니다."""

import io

import pytest

from connector.drivers.ftp import FtpConfig, FtpDriver
from connector.enums import CollectErrorCode
from connector.errors import CollectFailure

pytestmark = pytest.mark.asyncio


async def test_copying_a_file_through_a_session(ftp_server):
    (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")
    driver = FtpDriver()
    config = FtpConfig(host="127.0.0.1", port=ftp_server.port, username=ftp_server.user)
    sink = io.BytesIO()

    async with driver.open_session(config, ftp_server.password) as session:
        await session.copy_to("/a.csv", sink)

    assert sink.getvalue() == b"id,name\n1,kim\n"


async def test_one_session_copies_several_files(ftp_server):
    """접속을 유지한 채 여러 개를 옮깁니다. 이것이 세션을 둔 이유입니다."""
    for i in range(3):
        (ftp_server.root / f"{i}.csv").write_bytes(f"{i}".encode())
    driver = FtpDriver()
    config = FtpConfig(host="127.0.0.1", port=ftp_server.port, username=ftp_server.user)
    sinks = [io.BytesIO() for _ in range(3)]

    async with driver.open_session(config, ftp_server.password) as session:
        for i, sink in enumerate(sinks):
            await session.copy_to(f"/{i}.csv", sink)

    assert [sink.getvalue() for sink in sinks] == [b"0", b"1", b"2"]


async def test_a_missing_file_fails_with_a_code(ftp_server):
    """화면이 문자열을 파싱하지 않아도 되게 합니다."""
    driver = FtpDriver()
    config = FtpConfig(host="127.0.0.1", port=ftp_server.port, username=ftp_server.user)

    async with driver.open_session(config, ftp_server.password) as session:
        with pytest.raises(CollectFailure) as caught:
            await session.copy_to("/nope.csv", io.BytesIO())

    assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND


async def test_the_session_still_works_after_a_failed_copy(ftp_server):
    """실패한 뒤에도 같은 접속으로 다음 항목을 옮깁니다.

    워커가 항목마다 CollectFailure 를 잡고 세션을 계속 씁니다. 실패가
    제어 채널을 어긋나게 하면 그다음 항목이 알 수 없는 이유로 죽습니다.
    """
    (ftp_server.root / "b.csv").write_bytes(b"ok")
    driver = FtpDriver()
    config = FtpConfig(host="127.0.0.1", port=ftp_server.port, username=ftp_server.user)
    sink = io.BytesIO()

    async with driver.open_session(config, ftp_server.password) as session:
        with pytest.raises(CollectFailure):
            await session.copy_to("/nope.csv", io.BytesIO())
        await session.copy_to("/b.csv", sink)

    assert sink.getvalue() == b"ok"
```

마지막 테스트는 Task 5 리뷰가 Task 8 로 넘겼던 걱정을 여기서 닫습니다. 계약이
push 로 바뀌어 전송을 중간에 끊을 자리가 없어졌으므로, 남는 위험은 실패한 전송
뒤의 제어 채널뿐이고 그것은 드라이버 안에서 확인할 수 있습니다.
    assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND
```

기존 `ftp_server` 픽스처가 `root`, `port`, `user`, `password` 를 내놓는지
`tests/integration/conftest.py` 에서 확인하고, 이름이 다르면 맞춥니다.

- [ ] **Step 7: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/unit/test_collect_error_mapping.py tests/integration/test_ftp_session.py -v`
Expected: PASS

- [ ] **Step 8: 아키텍처 검사를 돌린다**

Run: `uv run --extra dev pytest tests/architecture/test_rules.py -v`
Expected: PASS. 유형별 분기가 `drivers/` 밖으로 나가지 않았는지 봅니다.

- [ ] **Step 9: 커밋**

```bash
git add src/connector/drivers/base.py src/connector/drivers/ftp.py \
        src/connector/errors.py tests/unit/test_collect_error_mapping.py \
        tests/integration/test_ftp_session.py
git commit -m "feat : 드라이버 세션 계약과 FTP 전송 구현

- Sink 와 Session 프로토콜, Driver.open_session 추가
- FtpSession.copy_to 가 transfercmd 로 받아 sink 에 기록
- 접속 하나로 파일 여러 개 전송
- CollectFailure 예외에 실패 코드 부착
- FTP 응답 코드를 CollectErrorCode 로 분류"
```

---

## Task 6: PostgreSQL 테이블 내보내기

**Files:**
- Modify: `src/connector/drivers/postgres.py`
- Modify: `tests/architecture/test_rules.py`
- Create: `tests/integration/test_postgres_session.py`
- Create: `tests/unit/test_postgres_error_mapping.py`

**Interfaces:**
- Consumes: Task 5 의 `Sink`·`Session` 프로토콜, `CollectFailure`
- Produces: `PostgresDriver.open_session` 구현

**이 Task 는 한 번 구현했다가 되돌린 자리입니다.** 계약이 pull(`read` 가 반복자를
내놓는 형태)이던 시절의 구현이 큐와 생산자 태스크를 필요로 했고, 리뷰가 거기서
결함 넷을 찾았습니다. 계약이 push 로 바뀌어 그중 하나는 없어졌고, 나머지 셋은
아래 Step 에 들어 있습니다. 되돌린 구현을 참고하지 말고 새로 씁니다.

- [ ] **Step 1: 오류 분류 단위 테스트를 쓴다**

`tests/unit/test_postgres_error_mapping.py` 를 만듭니다. FTP 쪽
(`test_collect_error_mapping.py`)과 같은 목적이고, PostgreSQL 예외를 봅니다.

```python
"""asyncpg 예외를 우리 분류로 옮기는 부분입니다.

이것이 틀리면 영구 오류를 세 번 반복하거나 일시적 오류를 한 번에 포기합니다.
유형별 판별은 드라이버 안에서 끝나야 하므로 테스트도 드라이버 함수를 봅니다.
"""

import asyncpg

from connector.drivers.postgres import collect_error_of
from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode


def test_no_permission_is_permanent():
    """권한이 없는 것은 다시 해도 없습니다."""
    code = collect_error_of(asyncpg.InsufficientPrivilegeError("permission denied"))
    assert code is CollectErrorCode.SOURCE_UNREADABLE
    assert code not in RETRYABLE_ERROR_CODES


def test_too_many_connections_is_temporary():
    """다른 전송이 끝나면 자리가 납니다."""
    code = collect_error_of(asyncpg.TooManyConnectionsError("too many clients"))
    assert code is CollectErrorCode.SOURCE_BUSY
    assert code in RETRYABLE_ERROR_CODES


def test_a_refused_connection_is_temporary():
    assert collect_error_of(ConnectionRefusedError()) in RETRYABLE_ERROR_CODES


def test_an_unclassified_error_is_not_silently_a_success():
    assert collect_error_of(RuntimeError("뭔가 이상함")) is CollectErrorCode.UNKNOWN
```

`asyncpg.InsufficientPrivilegeError` 와 `TooManyConnectionsError` 를 인자 하나로
만들 수 없으면 그 예외 클래스의 실제 생성 방식을 확인해 맞춥니다. **이 두 매핑에
테스트가 없던 것이 앞선 리뷰의 지적입니다** — 매핑을 지우고 돌려서 실제로
빨개지는지 확인합니다.

- [ ] **Step 2: 통합 테스트를 쓴다**

`tests/integration/test_postgres_session.py` 를 만듭니다. 기존 Postgres 픽스처를
원천으로도 씁니다.

```python
"""PostgreSQL 테이블을 CSV 로 내보냅니다.

테이블 하나가 CSV 파일 하나입니다. 분할하지 않습니다. 스캔이 이미
테이블 하나를 항목 하나로 조회했고, 분할하면 티켓 수가 요청 시점에
확정되지 않습니다.
"""

import io

import pytest

from connector.drivers.postgres import PostgresConfig, PostgresDriver
from connector.enums import CollectErrorCode
from connector.errors import CollectFailure

pytestmark = pytest.mark.asyncio


async def test_exporting_a_table_as_csv_with_a_header(pool, postgres_dsn):
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")
        await conn.execute("TRUNCATE ardp.people")
        await conn.execute("INSERT INTO ardp.people VALUES (1, 'kim'), (2, 'lee')")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    sink = io.BytesIO()

    async with driver.open_session(config, _password_from(postgres_dsn)) as session:
        await session.copy_to("ardp.people", sink)

    got = sink.getvalue()
    assert got.startswith(b"id,name\n")
    assert b"1,kim\n" in got
    assert b"2,lee\n" in got


async def test_a_missing_table_fails_with_a_code(pool, postgres_dsn):
    driver = PostgresDriver()
    config = _config_from(postgres_dsn)

    async with driver.open_session(config, _password_from(postgres_dsn)) as session:
        with pytest.raises(CollectFailure) as caught:
            await session.copy_to("ardp.nope", io.BytesIO())

    assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND


async def test_a_materialized_view_can_be_collected(pool, postgres_dsn):
    """스캔이 내놓는 것을 수집도 받아야 합니다.

    walk 은 pg_class 를 보므로 구체화 뷰를 항목으로 내놓습니다.
    존재 확인이 information_schema.tables 를 쓰면 그 항목이 영구히
    source_not_found 로 죽고, 메시지는 테이블을 찾지 못했다고 말합니다.
    """
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")
        await conn.execute("DROP MATERIALIZED VIEW IF EXISTS ardp.people_mv")
        await conn.execute(
            "CREATE MATERIALIZED VIEW ardp.people_mv AS SELECT * FROM ardp.people"
        )

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    sink = io.BytesIO()

    async with driver.open_session(config, _password_from(postgres_dsn)) as session:
        await session.copy_to("ardp.people_mv", sink)

    assert sink.getvalue().startswith(b"id,name\n")


async def test_a_failing_sink_surfaces_as_a_collect_failure(pool, postgres_dsn):
    """전송 도중 받는 쪽이 죽어도 CollectFailure 로 나옵니다.

    디스크가 차면 실제로 일어납니다. 여기서 분류가 안 붙은 예외가
    드라이버를 빠져나가면 워커가 그것을 unknown 으로도 못 적습니다.
    """

    class _Breaks:
        def write(self, data: bytes) -> object:
            raise OSError(28, "No space left on device")

    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)

    async with driver.open_session(config, _password_from(postgres_dsn)) as session:
        with pytest.raises(CollectFailure) as caught:
            await session.copy_to("ardp.people", _Breaks())

    assert caught.value.code is CollectErrorCode.DISK_FULL


async def test_the_session_still_works_after_a_failed_copy(pool, postgres_dsn):
    """실패한 뒤에도 같은 접속으로 다음 항목을 옮깁니다.

    워커가 항목마다 CollectFailure 를 잡고 세션을 계속 씁니다.
    """
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    sink = io.BytesIO()

    async with driver.open_session(config, _password_from(postgres_dsn)) as session:
        with pytest.raises(CollectFailure):
            await session.copy_to("ardp.nope", io.BytesIO())
        await session.copy_to("ardp.people", sink)

    assert sink.getvalue().startswith(b"id,name\n")
```

`_config_from` 과 `_password_from` 은 DSN 을 `PostgresConfig` 로 옮기는 도우미입니다.
같은 파일 안에 씁니다. 기존 `tests/integration/test_postgres_probe.py` 에 같은
도우미가 있으면 그것을 옮겨 씁니다.

**마지막 두 테스트는 앞선 구현이 실제로 실패한 자리입니다.** 전송이 중간에
끊어진 뒤 다음 호출이 `asyncpg.InternalClientError` 를 냈고, 그것이 plain
`Exception` 하위라 카탈로그 경로의 `except` 가 못 잡아 분류 없는 예외가
드라이버를 빠져나갔습니다.

- [ ] **Step 3: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/unit/test_postgres_error_mapping.py tests/integration/test_postgres_session.py -v`
Expected: FAIL. `PostgresDriver` 에 `open_session` 이 없습니다.

- [ ] **Step 4: `PostgresSession` 을 구현한다**

`asyncpg` 의 `copy_from_query` 는 `output=` 으로 **밀어냅니다.** 계약이 push 라
그대로 맞습니다.

```python
async def copy_to(self, source_path: str, sink: Sink) -> None:
    """테이블 하나를 CSV 로 sink 에 밀어 넣는다.

    **테이블 이름을 문자열로 SQL 에 넣어야 하는 유일한 자리다.**
    값이 아니라 식별자라서 $1 로 넘길 수 없다. 그래서 넣기 전에
    카탈로그에서 실제로 존재하는 관계인지 확인하고, 확인된 이름을
    식별자 인용으로 감싼다.
    """
```

절차는 이렇습니다.

1. `source_path` 를 `스키마.테이블` 로 나눕니다. 점이 없거나 둘이 넘으면
   `CollectFailure(SOURCE_NOT_FOUND, ...)` 를 냅니다.
2. **존재 확인은 `pg_class` 로 합니다.** `information_schema.tables` 는
   구체화 뷰(`relkind` 가 `m`)를 내놓지 않습니다. 같은 모듈의 `_LIST_TABLES` 가
   이미 그 이유로 `pg_class` 를 쓰고 docstring 에 근거가 적혀 있는데, 존재
   확인만 그 경고한 뷰를 쓰면 스캔이 내놓은 항목을 수집이 거절합니다.
   `_LIST_TABLES` 가 받는 `relkind` 집합과 **같은 집합**을 씁니다. 두 곳이
   갈리면 스캔과 수집의 대상이 조용히 달라집니다.
3. 확인된 이름을 `asyncpg` 의 식별자 인용으로 감싸 `COPY (SELECT * FROM ...) TO
   STDOUT WITH (FORMAT csv, HEADER true)` 를 만듭니다.
4. `await conn.copy_from_query(query, output=sink)` 한 줄입니다. 큐도 태스크도
   없습니다.
5. 예외는 `collect_error_of` 로 분류합니다. `asyncpg.InsufficientPrivilegeError` 는
   `SOURCE_UNREADABLE`, `asyncpg.TooManyConnectionsError` 는 `SOURCE_BUSY` 입니다.
   **`except` 가 카탈로그 조회와 COPY 를 둘 다 덮어야 합니다.** 앞선 구현은
   COPY 쪽 예외가 그 밖으로 빠져나갔습니다.

`postgres.py` 에도 `collect_error_of` 를 둡니다. FTP 것과 이름이 같지만 다른
모듈의 함수이고, 유형별 판별이 각자 드라이버 안에 있어야 하기 때문입니다.

**`copy_from_query` 에 `timeout` 을 넘기지 않습니다.** asyncpg 는 그 인자를
COPY 전체의 벽시계로 씁니다. 실측으로 2초 설정에서 52MB 를 2.12초에 옮기다가
timeout 으로 실패했고, 기본 10초라면 10초 넘게 걸리는 테이블은 전부 실패합니다.
그것이 재시도 대상이라 같은 실패를 세 번 반복하고 끝납니다. FTP 는 같은 인자를
소켓 연산 하나마다 쓰므로 「멈춰 있으면 끊는다」가 되는데, asyncpg 에는 그에
해당하는 인자가 없습니다. **`timeout_seconds` 는 접속을 세우는 데만 씁니다**
(`asyncpg.connect(..., timeout=timeout_seconds)`). 이 결정을 코드 주석에 한 줄로
적습니다. 「전송이 얼마나 걸려도 놔둔다」의 반대편은 워커의 클레임 만료이고,
그것이 이미 죽은 전송을 회수합니다.

- [ ] **Step 5: SQL 안전 검사의 범위를 넓힌다**

`tests/architecture/test_rules.py` 의 `test_no_unsafe_sql_reaches_the_database` 가
지금 두 군데를 못 봅니다.

| 구멍 | 무엇을 놓치나 |
|---|---|
| 폴더 범위가 `repositories/` 뿐 | `drivers/postgres.py` 의 SQL 조립을 아예 안 봅니다 |
| `_DATABASE_CALLS` 에 `copy_from_query` 가 없다 | 폴더를 넓혀도 이 호출은 여전히 안 보입니다 |

둘 다 고칩니다. 폴더 범위를 `src/connector` 전체로 넓히고 `_DATABASE_CALLS` 에
`copy_from_query` 를 더합니다. **검사를 느슨하게 고치지 않습니다.**

넓힌 검사가 `copy_to` 의 조립을 잡습니다. 그것은 검사가 옳게 동작한 것이므로
`noqa` 로 덮지 말고, **그 자리를 명시적으로 등록하고 등록 사유를 적습니다.**
검사에 이미 예외 목록이 있으면 그 형태를 따르고, 없으면 자리 이름과 사유를 담은
목록을 하나 만듭니다. 사유는 「카탈로그 확인이 모든 경로에서 불가피하고, 확인된
이름을 식별자 인용으로 감싼다」입니다.

- [ ] **Step 6: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/unit/test_postgres_error_mapping.py tests/integration/test_postgres_session.py tests/architecture -v`
Expected: PASS

- [ ] **Step 7: 전체 스위트를 돌린다**

Run: `uv run --extra dev pytest`
Expected: PASS. **커밋 하나가 통과해야 합니다.** Task 5 에서 프로토콜만 먼저
바꿔 커밋이 빨개진 적이 있습니다.

- [ ] **Step 8: 커밋**

```bash
git add src/connector/drivers/postgres.py tests/architecture/test_rules.py \
        tests/integration/test_postgres_session.py \
        tests/unit/test_postgres_error_mapping.py
git commit -m "feat : PostgreSQL 테이블 CSV 내보내기 구현

- PostgresSession.copy_to 가 COPY TO STDOUT 을 sink 로 직접 출력
- 헤더 포함, UTF-8, 테이블 하나가 파일 하나
- 존재 확인을 pg_class 로 변경, 구체화 뷰 포함
- 전송에 벽시계 타임아웃 없음, timeout_seconds 는 접속에만 적용
- asyncpg 예외를 CollectErrorCode 로 분류
- SQL 안전 검사 범위를 드라이버까지 확대"
```

---

## Task 7: 전송 한 건

**Files:**
- Create: `src/connector/services/collections.py`
- Create: `tests/integration/test_transfer.py`

**Interfaces:**
- Consumes: Task 3 의 저장소, Task 4 의 `ObjectStore`, Task 5·6 의 세션
- Produces:
  - `class _Hashing` — 파일 객체를 감싸 쓰면서 해시와 크기를 함께 세는 sink
  - `async def transfer_one(session: Session, store: ObjectStore, item: CollectionItem, *, temp_dir: Path) -> tuple[int, str]` — `(size_bytes, source_hash)`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`tests/integration/test_transfer.py` 를 만듭니다.

```python
"""전송 한 건. 원천이 임시 파일로 밀어낸 것을 스토리지에 올립니다."""

from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from connector.config import Settings
from connector.domain import CollectionItem
from connector.drivers.ftp import FtpConfig, FtpDriver
from connector.services.collections import transfer_one
from connector.storage import ObjectStore

pytestmark = pytest.mark.asyncio


@mock_aws
async def test_a_transferred_file_lands_in_storage_with_its_hash(ftp_server, tmp_path: Path):
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
    (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")

    store = ObjectStore(
        Settings(
            pg_dsn="postgresql://x:y@127.0.0.1:5432/z",
            s3_endpoint="http://127.0.0.1:5000",
            s3_access_key="k",
            s3_secret_key="v",
        )
    )
    item = CollectionItem(
        ticket_id=1, collection_id=1, file_ref="f-1",
        source_path="/a.csv", output_uri="s3://ardp/jobs/8/a.csv", retry_count=0,
    )
    driver = FtpDriver()
    config = FtpConfig(host="127.0.0.1", port=ftp_server.port, username=ftp_server.user)

    async with driver.open_session(config, ftp_server.password) as session:
        size, digest = await transfer_one(session, store, item, temp_dir=tmp_path)

    assert size == 14
    assert digest == "sha256:" + hashlib.sha256(b"id,name\n1,kim\n").hexdigest()
    body = boto3.client("s3", region_name="us-east-1").get_object(
        Bucket="ardp", Key="jobs/8/a.csv"
    )["Body"].read()
    assert body == b"id,name\n1,kim\n"


@mock_aws
async def test_the_temp_file_is_gone_afterwards(ftp_server, tmp_path: Path):
    """임시 파일이 남으면 디스크가 조용히 찹니다."""
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
    (ftp_server.root / "a.csv").write_bytes(b"x")
    ...  # 위와 같은 준비
    assert list(tmp_path.iterdir()) == []


@mock_aws
async def test_the_temp_file_is_gone_after_a_failure(ftp_server, tmp_path: Path):
    """실패했을 때도 지웁니다. 실패가 반복되면 그만큼 쌓입니다."""
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
    ...  # 없는 파일을 가리켜 CollectFailure 를 낸다
    assert list(tmp_path.iterdir()) == []
```

`...` 로 둔 두 곳은 첫 테스트의 준비 코드를 그대로 반복해 채웁니다. 도우미 함수로
묶어도 됩니다.

- [ ] **Step 2: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/integration/test_transfer.py -v`
Expected: FAIL. `transfer_one` 이 없습니다.

- [ ] **Step 3: `transfer_one` 을 구현한다**

```python
async def transfer_one(
    session: Session,
    store: ObjectStore,
    item: CollectionItem,
    *,
    temp_dir: Path,
) -> tuple[int, str]:
    """항목 하나를 원천에서 스토리지로 옮긴다. 크기와 해시를 돌려준다.

    ── 해시를 «여기서» 계산하는 이유 ──────────────────────────────
    올린 뒤에 다시 읽어서 계산하면, 그 사이에 원천이 바뀐 경우 해시가
    «올린 것»이 아니라 «그다음 것»을 가리킨다. 계보의 뿌리가 되는 값이라
    원본을 손에 쥔 이 순간에만 정직하게 계산할 수 있다.

    ── 임시 파일을 거치는 이유 ────────────────────────────────────
    스트리밍으로 바로 올리는 것보다 디스크를 쓰지만, 어느 단계에서
    실패했는지가 명확하고 큰 파일의 멀티파트 업로드를 라이브러리가 처리한다.
    """
    tmp = temp_dir / f"collect-{item.ticket_id}.tmp"
    try:
        with tmp.open("wb") as fh:
            sink = _Hashing(fh)
            await session.copy_to(item.source_path, sink)
        await store.upload(tmp, item.output_uri)
    finally:
        tmp.unlink(missing_ok=True)
    return sink.size, f"sha256:{sink.hexdigest()}"
```

sink 는 이렇습니다.

```python
class _Hashing:
    """파일에 쓰면서 같은 바이트로 해시와 크기를 센다.

    드라이버가 요구하는 것은 `write` 하나뿐이라 여기 끼워 넣을 수 있다.
    기존 `ardp-connector` 의 `service.py` 에 같은 것이 있고 근거도 같다.
    """

    def __init__(self, fh: IO[bytes]) -> None:
        self._fh = fh
        self._digest = hashlib.sha256()
        self.size = 0

    def write(self, data: bytes) -> int:
        self._fh.write(data)
        self._digest.update(data)
        self.size += len(data)
        return len(data)

    def hexdigest(self) -> str:
        return self._digest.hexdigest()
```

`write` 가 쓴 바이트 수를 돌려주는 것은 파일 객체의 관례를 따르는 것입니다.
`asyncpg` 는 반환값을 보지 않지만, 이 객체가 파일처럼 보이는 편이 나중에 다른
자리에 끼울 때 놀랄 일이 적습니다.

업로드 실패는 `CollectFailure(STORAGE_FAILED, ...)` 로 감쌉니다. 원천 읽기 실패는
세션이 이미 `CollectFailure` 를 내므로 그대로 올라갑니다.

- [ ] **Step 4: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/integration/test_transfer.py -v`
Expected: PASS

- [ ] **Step 5: 커밋**

```bash
git add src/connector/services/collections.py tests/integration/test_transfer.py
git commit -m "feat : 전송 한 건 구현

- _Hashing sink 가 임시 파일에 쓰면서 해시와 크기를 동시 계산
- 임시 파일을 스토리지에 업로드
- 성공·실패 모두 임시 파일 정리
- 업로드 실패를 storage_failed 로 분류"
```

---

## Task 8: 워커와 디스패처

**Files:**
- Modify: `src/connector/services/collections.py`
- Create: `tests/integration/test_collect_runner.py`

**Interfaces:**
- Consumes: Task 3, 4, 5, 6, 7
- Produces:
  - `class CollectRunner`:
    - `def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None`
    - `async def start(self) -> None` — 디스패처 루프 시작
    - `async def stop(self) -> None` — 종료 대기
    - `def wake(self) -> None` — 새 요청 접수 시 즉시 깨움
    - `async def tick_once(self) -> None` — 테스트가 한 주기만 돌릴 때

- [ ] **Step 1: 워커 동시 제한 테스트를 쓴다**

`tests/integration/test_collect_runner.py` 를 만듭니다.

```python
"""디스패처와 워커. 상한이 실제로 걸리는지 봅니다."""


async def test_a_single_source_never_gets_more_workers_than_the_per_connection_limit(
    pool, ftp_server
):
    """전역 상한이 8 이어도 원천 하나에는 2 개까지만 붙습니다.

    이것이 없으면 파일 10만 개가 전부 같은 FTP 로 몰립니다.
    고객이 IP 당 접속을 3 개로 제한해 두었으면 그 자체로 실패합니다.
    """


async def test_a_second_source_gets_workers_while_the_first_is_busy(pool, ftp_server):
    """원천 하나가 상한에 닿아도 다른 원천은 시작합니다.

    상한을 «집은 뒤» 세마포어로 걸면 이것이 깨집니다. 같은 커넥션 항목을
    집은 워커가 슬롯을 점유한 채 대기하기 때문입니다.
    """


async def test_every_queued_item_ends_up_transferred(pool, ftp_server):
    """파일 20 개를 넣으면 20 개가 succeeded 가 됩니다."""


async def test_a_temporary_failure_is_retried_and_then_reported_as_failed(pool):
    """일시적 오류를 두 번 더 시도하고, 그래도 안 되면 실패로 보고합니다."""


async def test_a_permanent_failure_is_not_retried(pool, ftp_server):
    """없는 파일을 세 번 찾지 않습니다."""


async def test_a_stale_worker_item_is_picked_up_by_another(pool, ftp_server):
    """죽은 워커가 물고 있던 항목을 다른 워커가 집습니다."""
```

각 테스트의 본문은 이 구조로 씁니다. 항목을 넣고, `runner.tick_once()` 를 필요한
횟수만큼 돌리고, DB 상태를 조회해서 확인합니다. 루프를 백그라운드로 띄우고
`sleep` 으로 기다리지 않습니다. 그렇게 하면 느리고 간헐적으로 실패합니다.

- [ ] **Step 2: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/integration/test_collect_runner.py -v`
Expected: FAIL. `CollectRunner` 가 없습니다.

- [ ] **Step 3: 워커를 구현한다**

워커 하나는 이렇게 돕니다.

```python
async def _worker(self, job_connection_ref: str) -> None:
    """커넥션 하나에 붙어서 자기 몫을 다 옮기고 끝난다.

    **접속을 유지한 채 반복한다.** 파일마다 접속을 새로 열면 10만 개를
    옮길 때 로그인이 10만 번이고, 작은 파일이 많은 원천에서는 그 시간이
    전송 시간보다 커진다.

    **일이 없으면 종료한다.** FTP 접속을 놀려 두면 서버가 시간 초과로
    끊는다. 끊긴 접속을 들고 있다가 새 파일이 오면 그때 실패한다.
    """
```

절차는 이렇습니다.

1. `fetch_connection` 으로 커넥션 정보를 조회합니다. 없으면 그 커넥션의 대기
   항목을 전부 `CONNECTION_NOT_FOUND` 로 실패 처리하고 끝냅니다. 조용히 넘어가면
   그 항목들이 영원히 대기합니다.
2. 드라이버를 레지스트리에서 찾고 `open_session` 을 엽니다. 여기서 실패하면
   `collect_error_of` 로 분류해서 대기 항목을 지연시키거나 실패시킵니다.
3. 반복해서 `claim_one` 합니다. `None` 이면 종료합니다.
4. `transfer_one` 을 부릅니다. 성공하면 `mark_succeeded` 입니다.
5. `CollectFailure` 면 코드를 봅니다. 재시도 가능하고 `retry_count` 가 상한
   미만이면 `defer`, 아니면 `mark_failed` 입니다.
6. 청크를 읽을 때마다 `self._progress[ticket_id] = time.monotonic()` 을 기록합니다.
   디스패처가 이 값을 보고 갱신 대상을 고릅니다.

- [ ] **Step 4: 디스패처를 구현한다**

```python
async def tick_once(self) -> None:
    """한 주기. 테스트가 이것을 직접 부른다.

    루프를 띄우고 sleep 으로 기다리는 테스트는 느리고 간헐적으로 실패한다.
    """
```

절차는 이렇습니다.

1. `requeue_stale(older_than_minutes=...)` 로 죽은 워커의 항목을 회수합니다.
2. 마지막 갱신으로부터 `claim_refresh_seconds` 가 지났으면, **최근에 진행이
   있었던** 티켓만 모아 `refresh_claims` 를 부릅니다.
3. `waiting_by_connection()` 으로 대기 항목이 있는 커넥션을 조회합니다.
4. 커넥션마다 현재 워커 수를 보고, 커넥션당 상한과 전역 상한 안에서 부족한
   만큼 `_worker` 태스크를 띄웁니다.

전역 상한은 워커 수가 아니라 **동시 전송 수** 입니다. 워커 하나가 한 번에 파일
하나를 옮기므로 이번 구조에서는 둘이 같습니다. 주석에 그 사실을 적습니다.

- [ ] **Step 5: 종료 처리를 구현한다**

`stop()` 은 새 워커를 안 띄우고 진행 중인 것이 끝나기를 `shutdown_grace_seconds`
까지 기다립니다. 넘겨도 강제로 끊지 않습니다. 남은 행은 갱신이 멈추므로 다음
기동에서 회수됩니다.

- [ ] **Step 6: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/integration/test_collect_runner.py -v`
Expected: PASS

- [ ] **Step 7: 커밋**

```bash
git add src/connector/services/collections.py tests/integration/test_collect_runner.py
git commit -m "feat : 수집 디스패처와 전송 워커 구현

- 디스패처가 커넥션별로 워커 수를 맞춤
- 워커가 접속을 유지한 채 파일 연속 처리
- 전역·커넥션당 상한을 집는 조건으로 적용
- 진행 중인 항목만 claimed_at 갱신
- 일시적 오류 지연 재시도, 상한 초과 시 실패
- 커넥션 조회 실패 시 대기 항목 일괄 실패 처리
- SIGTERM 후 진행 중 전송 대기"
```

---

## Task 9: 완료 보고

**Files:**
- Modify: `src/connector/services/collections.py`
- Modify: `pyproject.toml`
- Create: `tests/integration/test_collect_report.py`

**Interfaces:**
- Consumes: Task 3 의 `unreported`, `mark_reported`
- Produces: `CollectRunner` 에 `async def report_once(self) -> int` — 보낸 항목 수

- [ ] **Step 1: 의존성을 더한다**

콜백을 보내려면 HTTP 클라이언트가 필요합니다. `httpx` 가 이미 개발 의존성에 있으니
운영 의존성으로 올립니다. `dependencies` 에 `"httpx>=0.27"` 을 더합니다.

- [ ] **Step 2: 실패하는 테스트를 쓴다**

```python
"""완료 보고. 콜백이 실패해도 묻히지 않는지 봅니다."""


async def test_a_finished_item_is_sent_to_the_callback(pool, monkeypatch):
    """종료된 항목이 콜백으로 나갑니다."""


async def test_a_failed_callback_is_retried_next_time(pool, monkeypatch):
    """2xx 를 못 받으면 reported_at 을 안 채웁니다.

    콜백이 유실돼도 다음 주기에 다시 잡힙니다. 영구히 묻히지 않습니다.
    """


async def test_polling_does_not_stop_the_callback(pool):
    """폴링은 조회일 뿐입니다.

    폴링했다고 reported_at 을 채우면 콜백 경로가 조용히 죽습니다.
    """


async def test_a_collection_without_a_callback_url_is_skipped(pool):
    """콜백 주소가 없으면 폴링으로만 알립니다. 수집 자체는 정상입니다."""


async def test_items_are_reported_in_batches(pool, monkeypatch):
    """파일마다 보내지 않습니다. 10만 건이면 요청이 10만 번입니다."""
```

콜백 서버는 `httpx.MockTransport` 로 인프로세스에서 만듭니다. 컨테이너를 늘리지
않습니다.

- [ ] **Step 3: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/integration/test_collect_report.py -v`
Expected: FAIL. `report_once` 가 없습니다.

- [ ] **Step 4: 보고 루프를 구현한다**

```python
async def report_once(self) -> int:
    """아직 알리지 않은 종료 항목을 모아서 보낸다.

    2xx 를 받은 것만 reported_at 을 채운다. 실패하면 안 채우므로 다음
    주기에 그대로 다시 잡힌다. **콜백이 유실돼도 영구히 묻히지 않는다.**

    같은 항목을 두 번 보내도 안전하다. 받는 쪽이 조건부 UPDATE 로 상태를
    바꾸므로 이미 반영된 보고는 아무 행도 안 바꾼다.
    """
```

`component_version` 은 `importlib.metadata.version("ardp-connector-v2")` 로 얻습니다.
없으면 `"unknown"` 입니다. 실제 배포명은 `pyproject.toml` 의 `name` 을 확인해서
맞춥니다.

- [ ] **Step 5: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/integration/test_collect_report.py -v`
Expected: PASS

- [ ] **Step 6: 커밋**

```bash
git add src/connector/services/collections.py pyproject.toml uv.lock \
        tests/integration/test_collect_report.py
git commit -m "feat : 완료 콜백 보고 구현

- 미보고 종료 항목을 배치로 전송
- 2xx 응답에만 reported_at 기록, 실패는 다음 주기 재전송
- 콜백 주소 없으면 폴링 전용
- component_version 을 보고에 포함
- httpx 를 운영 의존성으로 승격"
```

---

## Task 10: API

**Files:**
- Create: `src/connector/api/collections.py`
- Modify: `src/connector/schemas.py`
- Modify: `src/connector/api/app.py`
- Modify: `src/connector/api/deps.py`
- Create: `tests/integration/test_collections_api.py`
- Modify: `docs/contract/openapi.json`
- Modify: `docs/contract/api.md`

**Interfaces:**
- Consumes: Task 3 의 저장소, Task 8 의 `CollectRunner`
- Produces: 라우트 5개

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
"""수집 API."""


async def test_accepting_a_request_returns_the_collection_id(client):
    """접수 응답에 티켓 목록을 싣지 않습니다.

    티켓은 콜백과 조회 응답에 file_ref 와 나란히 실려 갑니다. 응답에 전부
    실으면 끊겼을 때 부르는 쪽이 티켓을 모르는 상태가 됩니다.
    """


async def test_too_many_items_is_rejected(client):
    """상한을 넘기면 400 입니다. 조용히 자르지 않습니다."""


async def test_an_empty_item_list_is_rejected(client):
    """0 개를 수집하는 것은 대부분 실수입니다."""


async def test_an_unknown_connection_is_rejected(client):
    """없는 커넥션으로 접수하면 400 입니다."""


async def test_resubmitting_the_same_request_reports_duplicates(client):
    """두 번 보내도 티켓이 두 벌 생기지 않습니다."""


async def test_status_can_be_asked_by_file_ref_or_ticket_id(client):
    """부르는 쪽이 자기 키로 되짚을 수 있습니다."""


async def test_asking_for_too_many_tickets_is_rejected(client):
    """조회 상한을 넘기면 400 입니다."""


async def test_cancelling_marks_queued_items(client):
    """취소는 대기 항목만 바꿉니다."""


async def test_collection_api_is_503_without_storage(client_without_storage):
    """오브젝트 스토리지 설정이 없으면 수집만 503 입니다.

    서비스는 뜨고 커넥션 관리와 스캔은 정상 동작합니다.
    """


async def test_connections_still_work_without_storage(client_without_storage):
    """위 검사의 짝입니다. 503 이 다른 기능까지 막지 않는지 봅니다."""
```

- [ ] **Step 2: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/integration/test_collections_api.py -v`
Expected: FAIL. 라우트가 없습니다.

- [ ] **Step 3: 요청·응답 모델을 더한다**

`src/connector/schemas.py` 에 추가합니다. `secret` 필드를 두지 않습니다.

```python
class CollectItemIn(BaseModel):
    """수집할 파일 하나입니다.

    `output_uri` 를 부르는 쪽이 정해서 넘깁니다. 중복 제출이 생겨도 같은
    자리에 같은 결과가 쓰이므로 멱등키를 따로 요구하지 않아도 됩니다.
    """

    model_config = ConfigDict(extra="forbid")

    file_ref: str = Field(min_length=1, description="부르는 쪽의 식별자입니다. 해석하지 않고 그대로 돌려줍니다")
    source_path: str = Field(min_length=1, description="원천 안에서의 주소입니다. 파일이면 경로, 테이블이면 schema.table 입니다")
    output_uri: str = Field(min_length=1, description="적재할 위치입니다. s3://버킷/키 형태여야 합니다")
```

`CollectRequestIn`, `CollectAcceptedOut`, `ItemReportOut`, `StatusQueryIn`,
`CollectionOut` 도 같은 방식으로 씁니다. `description` 을 빠뜨리지 않습니다.
`test_every_driver_config_field_is_documented_by_type` 과 같은 성격의 검사가
있는지 확인하고, 있으면 그 규칙을 따릅니다.

- [ ] **Step 4: 라우트를 구현한다**

`src/connector/api/collections.py` 를 만듭니다. docstring 이 그대로 OpenAPI
설명이 되므로 `합니다` 체로 쓰고 `«»`, `「」` 를 쓰지 않습니다.

라우트는 다섯입니다.

| 메서드 | 경로 | 하는 일 |
|---|---|---|
| `POST` | `/collections` | 접수. 티켓 발행 후 디스패처를 깨웁니다 |
| `POST` | `/collections/status` | 벌크 상태 조회 |
| `GET` | `/collections/{collection_id}` | 요청 하나의 진행 상황 |
| `GET` | `/collections/{collection_id}/items` | 항목 목록. 페이지 조회 |
| `POST` | `/collections/{collection_id}/cancel` | 취소 |

- [ ] **Step 5: 의존성과 생명주기를 잇는다**

`api/deps.py` 에 `ObjectStore` 와 `CollectionRepository`, `CollectRunner` 를
가져오는 의존성을 더합니다. `api/app.py` 의 lifespan 에서 `CollectRunner` 를
시작하고 종료합니다. 기존 `ScanRunner` 를 다루는 방식을 그대로 따릅니다.

스토리지가 설정되지 않았으면 수집 라우트가 503 을 냅니다. 라우트마다 `if` 를
쓰지 않고 의존성 하나에서 판단합니다.

- [ ] **Step 6: 테스트를 돌린다**

Run: `uv run --extra dev pytest tests/integration/test_collections_api.py -v`
Expected: PASS

- [ ] **Step 7: 계약 산출물을 갱신한다**

```bash
uv run python scripts/export_openapi.py
uv run --extra dev pytest tests/contract -v
```

`docs/contract/api.md` 에 수집 절을 더합니다. 이 파일은 문체 기계 검사 대상이므로
`«»` 와 `「」` 를 쓰지 않습니다.

- [ ] **Step 8: 전체 검사를 돌린다**

Run: `make check`
Expected: 전부 통과

- [ ] **Step 9: 커밋**

```bash
git add src/connector/api/collections.py src/connector/api/app.py \
        src/connector/api/deps.py src/connector/schemas.py \
        docs/contract/openapi.json docs/contract/api.md \
        tests/integration/test_collections_api.py
git commit -m "feat : 수집 API 5개 추가

- POST /collections 접수, 상한 초과와 빈 목록 거절
- POST /collections/status 벌크 조회 (file_ref·ticket_id)
- GET /collections/{id} 진행 상황
- GET /collections/{id}/items 항목 목록
- POST /collections/{id}/cancel 취소
- 스토리지 미설정 시 수집만 503
- OpenAPI 와 contract/api.md 갱신"
```

---

## Task 11: doctor 와 실행 문서

**Files:**
- Modify: `src/connector/__main__.py`
- Modify: `README.md`
- Modify: `docs/STATUS.md`
- Modify: `tests/unit/test_command_tag.py`

**Interfaces:**
- Consumes: Task 4 의 `ObjectStore`, Task 2 의 설정
- Produces: `doctor` 출력에 항목 세 개 추가

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`doctor` 가 세 항목을 각각 표시하는지 확인합니다.

```python
def test_doctor_reports_each_new_dependency_separately(capsys):
    """연결 실패 한 줄로 끝내면 셋 중 무엇이 문제인지 알 수 없습니다.

    그러면 설정을 세 번 고치게 됩니다.
    """
    ...
    out = capsys.readouterr().out
    assert "오브젝트 스토리지" in out
    assert "오케스트레이터 DB" in out
    assert "임시 디렉터리" in out


def test_doctor_does_not_fail_when_collection_is_not_configured():
    """수집 설정이 없어도 doctor 가 빨개지지 않습니다.

    형제 컴포넌트가 없어도 혼자 뜬다는 것이 이 저장소의 대전제입니다.
    커넥션 관리와 스캔은 그대로 동작합니다.
    """
```

- [ ] **Step 2: 실행해서 실패를 확인한다**

Run: `uv run --extra dev pytest tests/unit/test_command_tag.py -v`
Expected: FAIL

- [ ] **Step 3: `doctor` 를 확장한다**

세 항목을 더합니다.

| 항목 | 확인하는 것 | 설정이 없으면 |
|---|---|---|
| 오브젝트 스토리지 | 엔드포인트에 닿는지 | `미설정 — 수집 API 가 503 을 냅니다` |
| 오케스트레이터 DB | DSN 이 있으면 연결하는지 | `미설정 — 커넥터 connections 를 읽습니다` |
| 임시 디렉터리 | 쓸 수 있는지, 남은 공간이 얼마인지 | 시스템 임시 디렉터리를 확인합니다 |

- [ ] **Step 4: `demo` 를 확장한다**

수집 한 건을 눈으로 볼 수 있게 합니다. 스토리지가 설정돼 있으면 스캔한 항목 중
하나를 실제로 옮기고 결과를 보여줍니다. 없으면 그 이유를 한 줄로 말하고 넘어갑니다.

- [ ] **Step 5: `README.md` 를 고친다**

띄우는 법에 오브젝트 스토리지 설정을 더합니다. 디스크 공간 계산식을 적습니다.

```
필요한 임시 디스크 = CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS × 가장 큰 파일 크기
```

이 파일은 문체 기계 검사 대상입니다. `«»` 와 `「」` 를 쓰지 않습니다.

- [ ] **Step 6: `docs/STATUS.md` 를 고친다**

한 줄 요약, 상태 표, 정해진 것 표를 마일스톤 2 결과로 갱신합니다. 다음에 할 것에
설계문서 0002 의 13장(입구)과 15장(미정)을 적습니다.

- [ ] **Step 7: 전체 검사를 돌린다**

Run: `make check`
Expected: 전부 통과

- [ ] **Step 8: 실제로 띄워 본다**

```bash
docker compose up -d postgres
uv run python -m connector migrate
uv run python -m connector doctor
uv run python -m connector demo
```

세 항목이 각각 표시되는지 눈으로 확인합니다.

- [ ] **Step 9: 커밋**

```bash
git add src/connector/__main__.py README.md docs/STATUS.md \
        tests/unit/test_command_tag.py
git commit -m "docs : 수집 doctor 항목과 실행 문서 갱신

- doctor 에 스토리지·오케스트레이터 DB·임시 디렉터리 항목 추가
- 미설정을 실패가 아닌 상태로 표시
- demo 에 수집 한 건 시연 추가
- README 에 스토리지 설정과 디스크 계산식 기재
- STATUS.md 를 마일스톤 2 상태로 갱신"
```

---

## 자체 검토

**설계문서 대비 빠진 것**

| 설계문서 | 계획의 위치 |
|---|---|
| 5장 데이터 모델 | Task 1, 3 |
| 6장 큐와 워커 | Task 3, 8 |
| 7장 드라이버와 전송 | Task 5, 6, 7 |
| 8장 API | Task 10 |
| 9장 완료 보고 | Task 9 |
| 10장 에러와 상태 | Task 1, 5, 6 |
| 11장 설정 | Task 2 |
| 12장 검사 | 각 Task 에 분산 |
| 4장 doctor 세 항목 | Task 11 |

**계약 테스트가 계획에 없습니다.** 설계문서 12장이 오케스트레이터 테이블의 컬럼
존재를 확인하는 계약 테스트를 요구하는데, 이번 마일스톤에서는 그 테이블을 읽지
않으므로(13장) 만들 대상이 없습니다. **오케스트레이터 설계가 나온 뒤 별도 작업으로
만듭니다.** 지금 만들면 빈 집합 위에서 통과하는 검사가 됩니다.

**남은 위험**

| 위험 | 드러나는 지점 |
|---|---|
| `test_no_setting_is_declared_and_then_ignored` 가 Task 2 에서 실패할 수 있습니다 | Task 2 Step 7. 그 검사의 형태를 보고 대응합니다 |
| `test_no_unsafe_sql_reaches_the_database` 가 Task 6 의 `COPY` 조립을 잡을 수 있습니다 | Task 6 Step 4. 검사를 느슨하게 고치지 않습니다 |
| `ftp_server` 픽스처의 필드 이름이 계획과 다를 수 있습니다 | Task 5 Step 6 |
| `asyncpg` 의 `copy_from_query` 를 `AsyncIterator` 로 뒤집는 방식 | Task 6 Step 3. 큐를 쓰는 방식이 실제로 도는지 확인합니다 |
