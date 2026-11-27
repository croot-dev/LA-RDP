"""PostgreSQL 드라이버.

**여기에는 파일이라는 개념이 없다.** 화면의 File 선택 표에 대응하는 것이
테이블이고, 그래서 목록 컬럼이 테이블명 · 스키마.테이블 · 종류 · 크기다.
**수정일은 아예 보여주지 않는다.** DB 에는 테이블의 마지막 변경 시각이 없고,
그 열을 남기면 화면에 영원히 빈 칸이 하나 선다.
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

#: 스키마가 있는지와 읽을 수 있는지를 한 번에 본다.
#:
#: **`information_schema.schemata` 를 쓰지 않는다.** 그것은 권한이 있는 스키마만
#: 보여줘서 없는 것과 못 보는 것이 같아진다. `to_regnamespace` 는 권한과 무관하게
#: 찾고, 없으면 NULL 이다. `has_schema_privilege` 에 이름 문자열을 그대로 주면
#: 없는 스키마에서 예외가 나므로 oid 를 넘기고 NULL 은 거짓으로 접는다.
_VERIFY_SCHEMA_ACCESS = """
SELECT n.oid IS NOT NULL                                AS schema_exists,
       COALESCE(has_schema_privilege(n.oid, 'USAGE'), false) AS can_read
FROM (SELECT to_regnamespace($1) AS oid) AS n
"""

#: 항목으로 인정하는 관계 종류. `r`(테이블)·`p`(파티션 부모)·`v`(뷰)·`m`(matview)·
#: `f`(foreign table). 목록과 존재 확인이 둘 다 이것을 받는다 (설계 ③ §7).
_ITEM_RELKINDS = ["r", "p", "v", "m", "f"]

#: 스캔 항목 목록. `pg_class` 를 보고, 파티션 자식과 권한 없는 관계를 거른다.
#: 크기는 저장 공간이 있는 종류에만 매기고 나머지는 NULL 이다.
#: 그렇게 정한 근거는 설계 ③ §7.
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

#: `relkind` 한 글자 → 화면이 보는 `item_type`.
_ITEM_TYPE_BY_RELKIND = {
    "r": "table",
    "p": "table",
    "v": "view",
    "m": "materialized_view",
    "f": "foreign_table",
}


#: 관계가 있는지 확인하고 인용된 이름을 돌려준다. 목록과 달리 권한으로 거르지
#: 않는다. 없는 것과 못 읽는 것은 고칠 곳이 다르기 때문이다 (설계 ③ §7).
_FIND_RELATION = """
SELECT format('%I.%I', n.nspname, c.relname)
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = $1
  AND c.relname = $2
  AND c.relkind = ANY($3::text[])
"""


def collect_error_of(exc: BaseException) -> CollectErrorCode:
    """예외를 우리 분류로 옮긴다. **유형별 판별은 여기서 끝난다.**

    `ftp.py` 에 같은 이름의 함수가 있지만 다른 모듈의 것이다. 판별이 드라이버
    밖으로 나가면 서비스 층에 유형별 분기가 생긴다.
    """
    if isinstance(exc, TimeoutError):
        return CollectErrorCode.TIMEOUT
    # ftp.py 와 같은 이유로 errno 28 을 OSError 검사보다 먼저 확인한다.
    # 순서가 바뀌면 디스크 부족이 UNREACHABLE 로 분류되어 엉뚱한 안내가 나간다.
    if isinstance(exc, OSError) and exc.errno == 28:
        return CollectErrorCode.DISK_FULL
    if isinstance(exc, asyncpg.InsufficientPrivilegeError):
        # 권한은 다시 시도해도 생기지 않으므로 재시도 대상이 아니다.
        return CollectErrorCode.SOURCE_UNREADABLE
    if isinstance(exc, asyncpg.TooManyConnectionsError):
        # 다른 전송이 끝나면 자리가 나므로 재시도 대상이다.
        return CollectErrorCode.SOURCE_BUSY
    if isinstance(exc, asyncpg.InvalidAuthorizationSpecificationError):
        # probe 와 같은 판단이다. 여기서 UNKNOWN 으로 두면 화면이 detail 을
        # 그대로 보여주고, 비밀번호가 틀렸다는 것을 사람이 문장에서 읽어야 한다.
        return CollectErrorCode.AUTH_FAILED
    if isinstance(exc, OSError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN


def _connect_failure_code(exc: BaseException) -> ProbeCode:
    """접속 자체가 실패한 이유를 사용자가 무엇을 고쳐야 하는지로 나눈다.

    **순서가 규칙이다.** TimeoutError 는 OSError 의 하위라 먼저 봐야 하고,
    asyncpg 예외는 OSError 가 아니라 PostgresError 계열이라 서로 안 겹친다.
    """
    if isinstance(exc, TimeoutError):
        return ProbeCode.TIMEOUT
    if isinstance(exc, asyncpg.exceptions.InvalidAuthorizationSpecificationError):
        # InvalidPasswordError 가 이것의 하위 클래스다. 비밀번호가 틀린 경우와 계정이 없는 경우가
        # 여기서 합쳐진다. 고칠 곳이 같고, 원천도 그 둘을 구분해 알려주지 않는다.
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

    #: FtpConfig 와 같은 이유로 모르는 필드를 거절한다 (Task 3 리뷰 H-1).
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: db.company.internal")
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, description="예: customer_db")
    #: 필수로 두지 않는 이유 — 스키마 하나당 커넥션을 하나씩 등록하게 되고, 같은 DB 를
    #: 가리키는 커넥션이 여럿 생기면 비밀번호가 바뀔 때 몇 개를 고쳐야 하는지 아무도
    #: 모른다. 필드를 두는 이유는 등록 시점의 권한 검증이 어느 스키마를 볼지
    #: 알아야 하기 때문이다.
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
        """`schema.table` 에 `.csv` 를 붙인다. 스키마 이름을 남겨야 다른 스키마의 같은
        이름 테이블이 같은 자리에 덮어쓰지 않는다 (루트 설계문서 0001 5장).
        """
        return f"{source_path}.csv"

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """`database.schema.table` 이다. 같은 호스트의 다른 DB 와 구분하려고 DB 이름을 붙인다."""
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
        """목록에서 고를 값이 없다. 빈 목록은 직접 입력한다는 뜻이다."""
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
        """`supported_directions` 가 source 하나뿐이라 여기 오는 요청은 언제나 읽기 검증이다."""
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
                # probe() 와 같은 이유로 "disable" 을 명시한다.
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
            # probe() 와 같은 이유다. 접속한 뒤의 실패도 결과로 돌려준다.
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
        """asyncpg 는 async 라서 to_thread 가 필요 없다. 이벤트 루프를 막지 않는다.

        `timeout_seconds` 에 기본값을 두는 이유는 `base.py` 와 같다. 테스트가 드라이버를
        직접 부를 때 매번 적지 않아도 되게 하기 위해서다. 서비스는 항상 명시적으로 넘긴다.
        """
        assert isinstance(config, PostgresConfig)

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `None` 이 아니라 `"disable"` 을 쓰는 이유는, asyncpg 의 기본값이
                # 가능하면 쓰는 것이라
                # is_ssl=False 인데도 조용히 SSL 로 붙을 수 있다. 그러면 설정이 또 거짓말이 된다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # TimeoutError 는 Python 3.11 부터 OSError 의 하위라 사실 없어도 잡힌다.
            # 그래도 명시하는 이유는, 타임아웃이 어디서 잡히는지에 답하려면
            # 그 사실을 코드에 드러내야 하기 때문이다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                code=_connect_failure_code(exc),
            )

        try:
            # **`timeout` 을 지정한다.** asyncpg 의 connect(timeout=...) 는 연결 수립까지만
            # 막고, 그 뒤의 쿼리는 이것을 안 주면 무한정 매달린다.
            if path is None:
                # **스키마를 안 받았으면 스키마를 보지 않는다.** 커넥션에는 스키마가
                # 없고, 여기서 `public` 을 대신 확인하면 public 이 없는 DB 가
                # 접속 실패로 보고된다. 접속하는 데 아무 문제가 없는데도 그렇다.
                #
                # 그래도 쿼리를 한 번은 실행한다. 접속만 되고 아무것도 하지 못하는
                # 계정을 정상이라고 보고하면, 스캔을 눌러 봐야 그 사실을 알게 된다.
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
                            # 없는 것과 있는데 이 계정에 보이지 않는 것을 구분할 수 없다.
                            # information_schema.schemata 는 권한 있는 것만 보여준다.
                            # 구분할 수 없는 것을 구분한 척하지 않는다.
                            detail=f"스키마를 찾지 못했습니다(없거나 권한이 없습니다): {path}",
                            path_checked=True,
                            code=ProbeCode.PATH_NOT_FOUND,
                        )
                detail = f"{path} 스키마에서 테이블 {count}개를 읽었습니다."
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # **접속한 뒤에 실패하는 것도 결과다.** 여기 except 가 없으면 권한 거부나
            # 중간에 끊긴 연결이 그대로 500 이 되어 나가고, 접속하지 못해도 200 이라고
            # 적어 둔 계약을 정면으로 어긴다. ftp.py 는 ftplib.all_errors 가 nlst() 까지
            # 덮어서 이 문제가 없었다. 둘을 맞춘다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                # **모르는 것을 안다고 하지 않는다.** 붙은 뒤 깨진 것은 접속 정보
                # 문제가 아니다. 억지로 auth_failed 로 분류하면 화면이 비밀번호를
                # 확인하라고 안내하고, 사용자는 멀쩡한 값을 다시 입력하게 된다.
                #
                # 다만 느린 것은 판별할 수 있다. 락 뒤에 걸린 원천은 접속은 되고
                # 조회에서 멈춘다. 연결이 안 되는 것과는 다른 사건이고 볼 곳도 다르다.
                code=ProbeCode.TIMEOUT if isinstance(exc, TimeoutError) else ProbeCode.UNKNOWN,
            )
        finally:
            # **여기서는 넓게 삼킨다.** 이 시점에 ProbeResult 는 이미 정해졌고,
            # 닫기가 실패했다는 사실은 부르는 쪽이 할 수 있는 것이 없다.
            # 좁게 잡으면 덮이지 않는 것이 남는다. `InterfaceError` 는
            # `OSError` 도 `PostgresError` 도 아니고, asyncpg 자신의 close() 는
            # `except (Exception, asyncio.CancelledError)` 로 감싸 두었다.
            # `CancelledError` 는 BaseException 이라 여기서도 그대로 지나간다.
            # 취소를 정상 결과로 바꾸면 안 된다.
            # 닫기도 멈출 수 있으므로 여기에도 timeout 을 지정한다.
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
        """**여기서 다루는 항목은 파일이 아니라 테이블이다.**

        source_path 는 schema.table 이고 스캔 안에서 유일하다.
        modified_at 은 **언제나 None** 이다. DB 에는 그런 값이 없기 때문이다.
        max_depth 는 여기서 의미가 없다. 스키마 아래에 계층이 없기 때문이다.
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
                # probe 와 같다. `None` 은 가능하면 쓴다는 뜻이라 is_ssl=False 인데도
                # 조용히 SSL 로 붙을 수 있다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # FTP 와 같은 형식으로 반환한다. asyncpg 예외를 그대로 흘리면
            # problem.py 가 형식을 못 입히고 맨 500 이 된다 (Task 10 과 같은 구멍).
            raise ScanTargetUnreadable(f"{config.database} 에 닿지 못했다: {exc}") from exc

        try:
            # probe 와 같은 이유로 timeout 을 지정한다. 지정하지 않으면 락 뒤에 걸린 원천에
            # 이 fetch 가 무한정 매달린다.
            rows = await conn.fetch(_LIST_TABLES, target, _ITEM_RELKINDS, timeout=timeout_seconds)
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # 접속한 뒤에 실패하는 것도 결과다. 여기서는 목록을 만들지 못한 것이므로
            # 실패로 처리하는 것이 맞다. 다만 응답 형식은 갖춰야 한다.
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
                # 모르는 것을 오늘로 채우지 않는다.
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
        """접속 하나를 열어 두고 테이블 여러 개를 내보내게 한다.

        **`timeout_seconds` 는 여기서만 쓰며** 접속을 세우는 데까지만 적용된다.
        전송에 제한 시간을 걸지 않는 이유는 `PostgresSession.copy_all` 에 적었다.
        """
        assert isinstance(config, PostgresConfig)

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # probe 및 walk 와 같다. `None` 은 가능하면 쓴다는 뜻이라 is_ssl=False 인데도
                # 조용히 SSL 로 붙을 수 있다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except Exception as exc:
            # **넓게 잡는다.** 분류가 안 붙은 예외가 드라이버를 빠져나가면 워커가
            # 그것을 unknown 으로도 못 적는다. `collect_error_of` 에 UNKNOWN 이
            # 있으므로 넓게 잡아도 조용해지지 않는다.
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc

        try:
            yield PostgresSession(conn, timeout_seconds)
        finally:
            # ftp.py 의 `_close_quietly` 와 같다. 닫기가 실패했다는 사실로
            # 이미 올라가던 진짜 예외를 덮지 않는다.
            with contextlib.suppress(Exception):
                await conn.close(timeout=timeout_seconds)


class PostgresSession:
    """접속 하나. `PostgresDriver.open_session` 이 만들고 테이블을 차례로 내보낸다.

    **받는 쪽이 죽으면 이 세션도 끝난다.** 그 사정은 `_copy_one` 과 `_MarkingSink` 에
    적었다. 그 뒤의 호출은 이유를 붙인 실패로 거절한다. 끊긴 접속으로 다음 항목을
    시도해서 알 수 없는 이유로 실패했다는 결과를 만들지 않기 위해서다.
    """

    def __init__(self, conn: asyncpg.Connection, timeout_seconds: int) -> None:
        self._conn = conn
        self._timeout_seconds = timeout_seconds
        #: 접속을 끊은 이유다. None 이면 살아 있다. 이유를 담아 두는 것은, 다음 항목의
        #: 실패 메시지에 이 접속이 왜 없어졌는지가 들어 있어야 하기 때문이다.
        self._dead: str | None = None

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """테이블 하나를 CSV 로 낸다. 팩토리를 한 번만 부른다."""
        async with open_sink(f"{source_path}.csv", role="primary") as sink:
            await self._copy_one(source_path, sink)
        return {}

    async def _copy_one(self, source_path: str, sink: Sink) -> None:
        """테이블 하나를 CSV 로 sink 에 밀어 넣는다.

        테이블 이름은 식별자라 $1 로 넘길 수 없다. 카탈로그에서 존재를 확인하고
        인용해서 돌려준 이름만 SQL 에 넣는다 (설계 ③ §7).

        조회에는 제한 시간을 걸고 전송에는 걸지 않는다 (설계 ③ §4). `except` 가
        둘을 함께 덮는 이유는 `InternalClientError` 가 `Exception` 하위라서다.
        받는 쪽이 실패했으면 `_MarkingSink` 가 잡아 둔 것을 원인으로 본다.
        """
        if self._dead is not None:
            # **끊긴 접속으로 시도하지 않는다.** 재시도 가능한 코드로 두는 이유는,
            # 이 항목 자체는 아무 문제가 없다. 새 세션에서 그대로 된다.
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
                # 카탈로그가 인용해서 반환한 이름이라 우리가 만든 문자열이 아니다.
                # 이 자리의 면제 등록과 사유는 tests/architecture 의
                # _SQL_SAFE_BY_REVIEW 에 있다. ruff 는 그 등록부를 모른다.
                f"SELECT * FROM {quoted_name}",  # noqa: S608
                output=marking,
                format="csv",
                header=True,
            )
        except CollectFailure:
            # 이미 분류가 붙었다. 아래로 흘리면 UNKNOWN 으로 덮인다.
            raise
        except Exception as exc:
            if marking.error is not None:
                self._kill(str(marking.error))
                raise CollectFailure(
                    collect_error_of(marking.error), str(marking.error)
                ) from marking.error
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc

    def _kill(self, reason: str) -> None:
        """받는 쪽이 죽은 접속을 끊는다. 기다리지 않는다.

        `terminate()` 는 소켓을 그 자리에서 끊고 asyncpg 가 걸어 둔 취소 대기
        (`cancel_waiter`)를 정리한다. 그것을 안 하면 이 접속은 다음 호출에서도
        `close()` 에서도 영원히 멈춘다. 실제로 측정해서 확인했다.
        """
        self._dead = reason
        with contextlib.suppress(Exception):
            self._conn.terminate()


class _MarkingSink:
    """받는 쪽의 실패를 표시만 하고 그대로 올린다.

    예외를 가두지 않고 그대로 올린다. 삼키면 남은 바이트를 받아 내는 비용이
    테이블 크기에 비례하고, 그 대가로 접속 하나를 버리게 된다 (설계 ③ §5).

    표시가 필요한 이유는 asyncpg 가 sink 의 예외 위에 자기 예외를 덧씌워 낼 수
    있어서다. 그것으로 분류하면 디스크 부족이 `unknown` 이 된다.
    """

    def __init__(self, inner: Sink) -> None:
        self._inner = inner
        #: 첫 실패만 기억한다. 뒤엣것은 앞엣것의 결과다.
        self.error: Exception | None = None

    def write(self, data: bytes) -> object:
        try:
            return self._inner.write(data)
        except Exception as exc:
            if self.error is None:
                self.error = exc
            raise
