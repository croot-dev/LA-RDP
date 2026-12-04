"""PostgreSQL 원천의 연결 테스트, 테이블 탐색, CSV 수집을 구현한다.

수집 항목은 테이블이다. DB 에는 테이블의 마지막 변경 시각이 없어 스캔 목록에 수정일 열을 두지
않는다.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
from pydantic import BaseModel, ConfigDict, Field

from src.drivers.base import (
    Column,
    ConnectionInfo,
    Option,
    ProbeResult,
    ScannedItem,
    Session,
    Sink,
    SinkFactory,
)
from src.enums import CollectErrorCode, ProbeCode
from src.errors import CollectFailure, ScanSourceLost, ScanTargetUnreadable

#: 스키마가 있는지와 읽을 권한이 있는지를 한 번에 조회한다.
#:
#: `information_schema.schemata` 는 권한이 있는 스키마만 보여 주므로, 스키마가 없는 경우와
#: 권한이 없는 경우를 구분할 수 없어 쓰지 않는다. `to_regnamespace` 는 권한과 관계없이 찾고
#: 없으면 NULL 을 반환한다. `has_schema_privilege` 에 이름 문자열을 넘기면 없는 스키마에서
#: 예외가 나므로 oid 를 넘기고, NULL 은 false 로 바꾼다.
_VERIFY_SCHEMA_ACCESS = """
SELECT n.oid IS NOT NULL                                AS schema_exists,
       COALESCE(has_schema_privilege(n.oid, 'USAGE'), false) AS can_read
FROM (SELECT to_regnamespace($1) AS oid) AS n
"""

#: 수집 항목으로 보는 관계 종류다. `r`(테이블), `p`(파티션 부모), `v`(뷰), `m`(구체화 뷰),
#: `f`(외부 테이블)이다. 목록 조회와 수집 전 존재 확인이 같은 값을 쓴다.
_ITEM_RELKINDS = ["r", "p", "v", "m", "f"]

#: 스캔 항목 목록을 `pg_class` 에서 조회한다. 파티션 자식과 SELECT 권한이 없는 관계는 제외한다.
#: 크기는 저장 공간이 있는 종류(r, p, m)에만 계산하고 뷰와 외부 테이블은 NULL 이다.
_LIST_TABLES = """
SELECT n.nspname AS table_schema,
       c.relname AS table_name,
       c.relkind::text AS relkind,
       CASE WHEN c.relkind IN ('r', 'p', 'm')
            THEN pg_total_relation_size(
                     to_regclass(format('%I.%I', n.nspname, c.relname))
                 )
       END AS size_bytes
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = $1
  AND c.relkind = ANY($2::text[])
  AND NOT c.relispartition
  AND has_table_privilege(c.oid, 'SELECT')
ORDER BY c.relname
"""

#: `relkind` 값을 화면에 표시할 `item_type` 으로 바꾸는 표다.
_ITEM_TYPE_BY_RELKIND = {
    "r": "table",
    "p": "table",
    "v": "view",
    "m": "materialized_view",
    "f": "foreign_table",
}


#: 관계가 있는지 확인하고 인용한 이름을 반환한다. 목록 조회와 달리 권한으로 거르지 않는다.
#: 관계가 없는 경우와 읽을 권한이 없는 경우는 조치할 곳이 다르기 때문이다. 권한이 없으면 COPY 가
#: 권한 오류를 내고 SOURCE_UNREADABLE 로 분류된다.
_FIND_RELATION = """
SELECT format('%I.%I', n.nspname, c.relname)
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = $1
  AND c.relname = $2
  AND c.relkind = ANY($3::text[])
"""


def collect_error_of(exc: BaseException) -> CollectErrorCode:
    """PostgreSQL 수집 중 발생한 예외를 수집 오류 코드로 변환한다.

    `ftp.py` 에도 같은 이름의 함수가 있지만 별개 함수다. 판별을 드라이버 밖에서 하면 서비스
    계층에 유형별 분기가 생기기 때문에 드라이버마다 따로 둔다.
    """
    if isinstance(exc, TimeoutError):
        return CollectErrorCode.TIMEOUT
    # `ftp.py` 와 같은 이유로 errno 28 을 OSError 검사보다 먼저 확인한다. 순서가 바뀌면
    # 디스크 부족이 UNREACHABLE 로 분류되어 잘못된 안내가 나간다.
    if isinstance(exc, OSError) and exc.errno == 28:
        return CollectErrorCode.DISK_FULL
    if isinstance(exc, asyncpg.InsufficientPrivilegeError):
        # 다시 시도해도 권한은 생기지 않으므로 재시도 대상이 아니다.
        return CollectErrorCode.SOURCE_UNREADABLE
    if isinstance(exc, asyncpg.TooManyConnectionsError):
        # 다른 접속이 끝나면 접속 슬롯이 생기므로 재시도 대상이다.
        return CollectErrorCode.SOURCE_BUSY
    if isinstance(exc, asyncpg.InvalidAuthorizationSpecificationError):
        # `probe` 와 같은 판단이다. UNKNOWN 으로 두면 화면이 오류 문장을 그대로 보여 주고,
        # 사용자가 그 문장을 읽어야 비밀번호 오류임을 알 수 있다.
        return CollectErrorCode.AUTH_FAILED
    if isinstance(exc, OSError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN


def _connect_failure_code(exc: BaseException) -> ProbeCode:
    """접속 실패 예외를 사용자가 조치할 대상에 맞는 연결 테스트 코드로 변환한다.

    검사 순서를 바꾸면 안 된다. TimeoutError 는 OSError 의 하위 클래스라 먼저 확인해야 한다.
    asyncpg 예외는 OSError 가 아니라 PostgresError 계열이라 OSError 검사와 겹치지 않는다.
    """
    if isinstance(exc, TimeoutError):
        return ProbeCode.TIMEOUT
    if isinstance(exc, asyncpg.exceptions.InvalidAuthorizationSpecificationError):
        # InvalidPasswordError 가 이 예외의 하위 클래스라 비밀번호 오류와 계정 없음이 함께
        # 분류된다. 조치할 곳이 같고, 원천도 두 경우를 구분해 알려 주지 않는다.
        return ProbeCode.AUTH_FAILED
    if isinstance(exc, asyncpg.exceptions.InvalidCatalogNameError):
        return ProbeCode.DATABASE_NOT_FOUND
    if isinstance(exc, OSError):
        return ProbeCode.UNREACHABLE
    return ProbeCode.UNKNOWN


class PostgresConfig(BaseModel):
    """PostgreSQL 원천에 붙는 데 필요한 접속 정보입니다.

    스키마는 `schema_name` 으로 받되 선택입니다. 생략하면 `public` 입니다.
    스캔을 요청할 때 `source_path` 로 다른 스키마를 지정하면 그쪽이 우선합니다.
    """

    #: `FtpConfig` 와 같은 이유로 정의하지 않은 필드는 거절한다.
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: db.company.internal")
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, description="예: customer_db")
    #: 필수로 두지 않는다. 필수이면 스키마마다 커넥션을 따로 등록하게 되고, 같은 DB 를 가리키는
    #: 커넥션이 여러 개 생겨 비밀번호가 바뀔 때 고칠 대상을 파악하기 어렵기 때문이다. 필드 자체는
    #: 등록 시점의 권한 검증이 확인할 스키마를 알아야 해서 둔다.
    schema_name: str = Field(default="public", min_length=1, description="예: sales")
    username: str = Field(min_length=1, description="예: readonly_user")
    is_ssl: bool = Field(default=True, description="암호화된 연결을 사용합니다")


class PostgresDriver:
    connection_type: str = "postgres"
    label: str = "PostgreSQL"
    config_model: type[BaseModel] = PostgresConfig
    probe_config_model: type[BaseModel] = PostgresConfig
    supported_directions: frozenset[str] = frozenset({"source"})

    def list_columns(self) -> list[Column]:
        return [
            Column("name", "테이블명", "text"),
            Column("source_path", "스키마.테이블", "text"),
            Column("item_type", "종류", "text"),
            Column("size_bytes", "크기", "bytes"),
        ]

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        assert isinstance(config, PostgresConfig)
        return ConnectionInfo(
            primary=f"{config.host}:{config.port}",
            secondary=f"Database: {config.database}",
        )

    def output_name(self, source_path: str) -> str:
        """`schema.table` 에 `.csv` 를 붙인 산출물 이름을 반환한다.

        스키마 이름을 남겨야 다른 스키마의 같은 이름 테이블이 같은 위치에 덮어쓰지 않는다.
        """
        return f"{source_path}.csv"

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """`database.schema.table` 을 반환한다. 같은 호스트의 다른 DB 와 구분하기 위해서다."""
        assert isinstance(config, PostgresConfig)
        return f"{config.database}.{source_path}"

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        assert isinstance(config, PostgresConfig)
        return path or config.schema_name

    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        field_name: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """빈 목록을 반환한다. 등록 폼에 목록에서 고르는 필드가 없어 값을 직접 입력한다."""
        return []

    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """스키마를 읽을 수 있는지 확인한다.

        `supported_directions` 가 source 뿐이므로 이 메서드는 항상 읽기 권한만 확인한다.
        """
        assert isinstance(config, PostgresConfig)
        assert direction_type == "source"
        target = path or config.schema_name

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `probe()` 와 같은 이유로 "disable" 을 명시한다.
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
            row = await conn.fetchrow(_VERIFY_SCHEMA_ACCESS, target, timeout=timeout_seconds)
            assert row is not None
            if not row["schema_exists"]:
                return ProbeResult(
                    connected=False,
                    detail=f"스키마를 찾지 못했습니다: {target}",
                    path_checked=True,
                    code=ProbeCode.PATH_NOT_FOUND,
                )
            if not row["can_read"]:
                return ProbeResult(
                    connected=False,
                    detail=f"{target} 스키마를 읽을 권한이 없습니다",
                    path_checked=True,
                    code=ProbeCode.PATH_NOT_FOUND,
                )
            return ProbeResult(
                connected=True,
                detail=f"{target} 스키마를 읽을 수 있습니다",
                path_checked=True,
                code=ProbeCode.OK,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # `probe()` 와 같은 이유로 접속한 뒤의 실패도 예외가 아니라 결과로 반환한다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=True,
                code=ProbeCode.TIMEOUT if isinstance(exc, TimeoutError) else ProbeCode.UNKNOWN,
            )
        finally:
            with contextlib.suppress(Exception):
                await conn.close(timeout=timeout_seconds)

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """PostgreSQL 에 접속할 수 있는지 확인한다. `path` 가 있으면 그 스키마까지 확인한다.

        asyncpg 는 비동기라 `to_thread` 없이 호출한다. `timeout_seconds` 기본값은 테스트용이고,
        서비스는 항상 값을 넘긴다.
        """
        assert isinstance(config, PostgresConfig)

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `None` 이 아니라 `"disable"` 을 쓴다. asyncpg 의 기본값은 가능하면 SSL 을 쓰는
                # 방식이라 `is_ssl=False` 여도 SSL 로 접속할 수 있고, 그러면 설정과 실제 동작이
                # 달라지기 때문이다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # TimeoutError 는 OSError 의 하위 클래스라 명시하지 않아도 잡히지만, 제한 시간 초과를
            # 처리하는 위치를 드러내기 위해 명시한다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                code=_connect_failure_code(exc),
            )

        try:
            # 쿼리마다 `timeout` 을 지정한다. asyncpg 의 `connect(timeout=...)` 는 접속할 때까지만
            # 적용되므로, 지정하지 않으면 이후 쿼리가 제한 없이 대기한다.
            if path is None:
                # `path` 가 없으면 스키마를 확인하지 않는다. 기본값 `public` 을 확인하면 public 이
                # 없는 DB 가 접속 실패로 보고되기 때문이다. 대신 쿼리를 한 번 실행해, 접속만 되고
                # 쿼리를 실행할 수 없는 계정을 정상으로 보고하지 않는다.
                await conn.fetchval("SELECT 1", timeout=timeout_seconds)
                detail = f"{config.database} 에 접속했습니다."
            else:
                count = await conn.fetchval(
                    "SELECT count(*) FROM information_schema.tables WHERE table_schema = $1",
                    path,
                    timeout=timeout_seconds,
                )
                if count == 0:
                    exists = await conn.fetchval(
                        "SELECT 1 FROM information_schema.schemata WHERE schema_name = $1",
                        path,
                        timeout=timeout_seconds,
                    )
                    if not exists:
                        return ProbeResult(
                            connected=False,
                            # `information_schema.schemata` 는 권한이 있는 스키마만 보여 주므로
                            # 스키마가 없는 경우와 권한이 없는 경우를 구분할 수 없다. 그래서
                            # 메시지에 두 가능성을 함께 적는다.
                            detail=f"스키마를 찾지 못했습니다(없거나 권한이 없습니다): {path}",
                            path_checked=True,
                            code=ProbeCode.PATH_NOT_FOUND,
                        )
                detail = f"{path} 스키마에서 테이블 {count}개를 읽었습니다."
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # 접속한 뒤의 실패도 결과로 반환한다. 이 except 가 없으면 권한 거부나 중간에 끊긴 연결이
            # 500 응답이 되어, 연결 테스트는 실패해도 200 을 반환한다는 계약과 어긋난다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                # 접속한 뒤의 실패는 접속 정보 문제가 아니므로 AUTH_FAILED 가 아니라 UNKNOWN 이다.
                # 제한 시간 초과만 TIMEOUT 으로 구분한다. 락에 걸린 원천은 연결은 성공했지만
                # 조회에서 응답하지 않으므로 접속 불가와 확인할 곳이 다르다.
                code=ProbeCode.TIMEOUT if isinstance(exc, TimeoutError) else ProbeCode.UNKNOWN,
            )
        finally:
            # 닫기 예외는 결과에 영향이 없어 모두 무시한다. `InterfaceError` 는 OSError 도
            # PostgresError 도 아니라 `Exception` 으로 잡는다. `CancelledError` 는 잡히지 않아
            # 취소는 그대로 전달된다. 닫기도 응답하지 않을 수 있어 timeout 을 지정한다.
            with contextlib.suppress(Exception):
                await conn.close(timeout=timeout_seconds)

        return ProbeResult(
            connected=True,
            detail=detail,
            path_checked=path is not None,
            code=ProbeCode.OK,
        )

    async def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """스키마 하나의 테이블 목록을 스캔 항목으로 반환한다.

        `source_path` 는 `schema.table` 이고 스캔 안에서 유일하다. `modified_at` 은 DB 에 해당
        값이 없어 항상 `None` 이다. 스키마 아래에는 계층이 없어 `max_depth` 는 쓰지 않는다.
        """
        assert isinstance(config, PostgresConfig)
        target = path or config.schema_name

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `probe` 와 같은 이유로 "disable" 을 명시한다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # FTP 드라이버와 같은 커넥터 예외로 바꾼다. 스캔 실패 사유(`scans.error`)가 원천 유형과
            # 관계없이 같은 예외 이름으로 기록되게 하기 위해서다.
            raise ScanTargetUnreadable(f"{config.database} 에 닿지 못했다: {exc}") from exc

        try:
            # `probe` 와 같은 이유로 timeout 을 지정한다. 지정하지 않으면 락에 걸린 원천에서
            # 이 조회가 제한 없이 대기한다.
            rows = await conn.fetch(_LIST_TABLES, target, _ITEM_RELKINDS, timeout=timeout_seconds)
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # 목록을 만들지 못했으므로 커넥터 예외로 바꿔 스캔을 실패로 끝낸다.
            raise ScanSourceLost(f"{target} 의 목록을 만들다 실패했다: {exc}") from exc
        finally:
            with contextlib.suppress(Exception):
                await conn.close(timeout=timeout_seconds)

        for row in rows:
            yield ScannedItem(
                source_path=f"{row['table_schema']}.{row['table_name']}",
                name=row["table_name"],
                item_type=_ITEM_TYPE_BY_RELKIND[row["relkind"]],
                size_bytes=row["size_bytes"],
                # 수정일을 알 수 없으므로 오늘 날짜로 채우지 않는다.
                modified_at=None,
                is_archive=False,
            )

    @contextlib.asynccontextmanager
    async def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[Session]:
        """접속 하나를 열어 여러 테이블 전송에 재사용하는 세션을 반환한다.

        `timeout_seconds` 는 접속, 테이블 존재 확인, 닫기에만 적용하고 COPY 전송에는 적용하지
        않는다. 전송 시간은 테이블 크기에 비례해 고정된 제한 시간을 둘 수 없기 때문이다.
        """
        assert isinstance(config, PostgresConfig)

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `probe`, `walk` 와 같은 이유로 "disable" 을 명시한다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except Exception as exc:
            # 모든 예외를 `CollectFailure` 로 바꾼다. 다른 예외가 나가면 워커가 대기 run 에 결과를
            # 기록하지 못하고 끝난다. 모르는 예외는 UNKNOWN 으로 분류되고 메시지는 유지된다.
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc

        try:
            yield PostgresSession(conn, timeout_seconds)
        finally:
            # `ftp.py` 의 `_close_quietly` 와 같은 이유로, 닫기 실패가 이미 전달 중인 원래
            # 예외를 덮지 않게 한다.
            with contextlib.suppress(Exception):
                await conn.close(timeout=timeout_seconds)


class PostgresSession:
    """`PostgresDriver.open_session` 이 만드는 PostgreSQL 세션이다. 테이블을 차례로 전송한다.

    출력 대상(`Sink`) 쓰기가 실패하면 접속을 끊고, 이후 호출은 끊긴 이유를 담은 UNREACHABLE 로
    거절한다. 끊긴 접속으로 다음 테이블을 시도해 원인을 알 수 없는 실패를 만들지 않기 위해서다.
    """

    def __init__(self, conn: asyncpg.Connection, timeout_seconds: int) -> None:
        self._conn = conn
        self._timeout_seconds = timeout_seconds
        #: 접속을 끊은 이유다. None 이면 접속이 유지되고 있다. 다음 항목의 실패 메시지에 접속이
        #: 끊긴 이유를 넣기 위해 보관한다.
        self._dead: str | None = None

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """테이블 하나를 `schema.table.csv` 이름의 `primary` 산출물로 쓴다.

        `open_sink` 는 한 번만 호출한다.
        """
        async with open_sink(f"{source_path}.csv", role="primary") as sink:
            await self._copy_one(source_path, sink)
        return {}

    async def _copy_one(self, source_path: str, sink: Sink) -> None:
        """테이블 하나를 헤더가 있는 CSV 로 `sink` 에 쓴다.

        테이블 이름은 파라미터로 넘길 수 없어 카탈로그가 인용해 반환한 이름만 SQL 에 넣는다. `sink`
        쓰기가 실패하면 기록된 예외로 분류하고 접속을 끊는다.
        """
        if self._dead is not None:
            # 끊긴 접속으로는 시도하지 않는다. 이 테이블은 새 세션에서 성공할 수 있으므로 재시도
            # 대상인 UNREACHABLE 로 실패를 낸다. 워커는 이 오류로 현재 세션을 닫는다.
            raise CollectFailure(
                CollectErrorCode.UNREACHABLE,
                f"이 접속은 앞 항목에서 끊겼다({self._dead}). {source_path} 는 시도하지 않았다",
            )

        schema, _, table = source_path.partition(".")
        if not schema or not table or "." in table:
            raise CollectFailure(
                CollectErrorCode.SOURCE_NOT_FOUND,
                f"스키마.테이블 형태가 아니다: {source_path}",
            )

        marking = _MarkingSink(sink)
        try:
            quoted_name = await self._conn.fetchval(
                _FIND_RELATION, schema, table, _ITEM_RELKINDS, timeout=self._timeout_seconds
            )
            if quoted_name is None:
                raise CollectFailure(
                    CollectErrorCode.SOURCE_NOT_FOUND,
                    f"그런 테이블이 없다: {source_path}",
                )
            await self._conn.copy_from_query(
                # 카탈로그가 인용해 반환한 이름이라 입력 문자열을 그대로 넣지 않는다. 이 위치는
                # `tests/architecture` 의 `_SQL_SAFE_BY_REVIEW` 에 등록되어 있고, ruff 는 그 목록을
                # 모르므로 noqa 를 함께 둔다.
                f"SELECT * FROM {quoted_name}",  # noqa: S608
                output=marking,
                format="csv",
                header=True,
            )
        except CollectFailure:
            # 이미 분류된 실패다. 아래 except 로 넘기면 UNKNOWN 으로 다시 분류된다.
            raise
        except Exception as exc:
            if marking.error is not None:
                self._kill(str(marking.error))
                raise CollectFailure(
                    collect_error_of(marking.error), str(marking.error)
                ) from marking.error
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc

    def _kill(self, reason: str) -> None:
        """출력 쓰기가 실패한 접속을 즉시 끊고, 끊은 이유를 기록한다.

        `terminate()` 는 소켓을 바로 닫고 asyncpg 의 취소 대기(`cancel_waiter`)를 정리한다.
        정리하지 않으면 이 접속은 다음 호출과 `close()` 에서 응답 없이 멈춘다. 실측으로 확인했다.
        """
        self._dead = reason
        with contextlib.suppress(Exception):
            self._conn.terminate()


class _MarkingSink:
    """출력 대상의 첫 쓰기 예외를 기록하고 그대로 다시 내는 래퍼다.

    예외를 무시하면 남은 바이트를 계속 받아야 하므로 다시 내고 접속을 끊는다. asyncpg 가 자체 예외로
    바꿔 낼 수 있어, 기록하지 않으면 디스크 부족이 UNKNOWN 이 된다.
    """

    def __init__(self, inner: Sink) -> None:
        self._inner = inner
        #: 첫 번째 쓰기 예외만 기록한다. 이후 예외는 첫 실패의 결과이기 때문이다.
        self.error: Exception | None = None

    def write(self, data: bytes) -> object:
        try:
            return self._inner.write(data)
        except Exception as exc:
            if self.error is None:
                self.error = exc
            raise
