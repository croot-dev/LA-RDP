"""PostgreSQL 드라이버.

**「파일」이 없다.** 화면의 File 선택 표에 대응하는 것이 테이블이고,
그래서 목록 컬럼이 「테이블명 · 스키마.테이블 · 종류 · 크기」다 —
**「수정일」은 아예 안 보여준다.** DB 에는 테이블의 마지막 변경 시각이 없고,
그 열을 남기면 화면에 영원히 빈 칸이 하나 선다.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator

import asyncpg
from pydantic import BaseModel, ConfigDict, Field

from connector.drivers.base import Column, ConnectionInfo, ProbeResult, ScannedItem
from connector.enums import ProbeCode
from connector.errors import ScanSourceLost, ScanTargetUnreadable

#: **`information_schema.tables` 대신 `pg_class`·`pg_namespace` 를 본다** —
#: 그 뷰에는 materialized view 가 없다. matview 를 쓰는 DB 를 스캔하면 목록이
#: 조용히 짧아지고 스캔은 `done` 으로 끝난다.
#:
#: `relkind` 로 종류를 가른다: `r`(테이블)·`p`(파티션 부모)·`v`(뷰)·`m`(matview)·
#: `f`(foreign table). **파티션 자식(`relispartition`)은 뺀다** — 부모 하나가
#: 항목 하나이고, 자식까지 넣으면 같은 데이터가 두 번 세어진다.
#:
#: **`has_table_privilege` 로 거른다** — `information_schema.tables` 는 보이는
#: 것만 보여주지만 `pg_class` 는 전부 보여준다. 안 거르면 목록에는 있는데
#: 수집 단계에서 권한 오류로 실패하는 항목이 생긴다.
#:
#: 크기는 `pg_total_relation_size` 다. **저장 공간이 있는 종류(`r`·`p`·`m`)에만**
#: 적용한다 — 뷰와 foreign table 은 NULL 이다. 모르는 것을 0 으로 채우지 않는다.
#:
#: **`::regclass` 가 아니라 `to_regclass()` 인 이유** — 캐스트는 없는 객체에
#: «에러»를 내고, 그 에러가 쿼리 전체를 죽인다. 목록을 만든 «뒤» 그 테이블이
#: 지워지는 것은 바쁜 DB 에서 일상이다(임시 테이블 정리 · 파티션 회전 · 다른 잡의 DDL).
#: 무관한 테이블 하나로 20만 개를 날리지 않는다. to_regclass 는 NULL 을 주고,
#: NULL 은 「모른다」다.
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
  AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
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


#: 스캔 요청이 `source_path` 를 안 주면 이 스키마를 본다.
#:
#: **스키마는 커넥션의 정보가 아니다.** 커넥션은 「이 DB 에 이 계정으로 붙는다」까지고,
#: 「그 안의 어느 스키마를 볼 것인가」는 스캔할 때마다 달라지는 값이다. 커넥션에
#: 넣어 두면 스키마 하나당 커넥션을 하나씩 등록해야 하고, 같은 DB 를 가리키는
#: 커넥션이 여럿 생기면 비밀번호가 바뀔 때 몇 개를 고쳐야 하는지 아무도 모른다.
_DEFAULT_SCHEMA = "public"


def _connect_failure_code(exc: BaseException) -> ProbeCode:
    """접속 «자체»가 실패한 이유를 「사용자가 무엇을 고쳐야 하나」로 가른다.

    **순서가 규칙이다.** TimeoutError 는 OSError 의 하위라 먼저 봐야 하고,
    asyncpg 예외는 OSError 가 아니라 PostgresError 계열이라 서로 안 겹친다.
    """
    if isinstance(exc, TimeoutError):
        return ProbeCode.TIMEOUT
    if isinstance(exc, asyncpg.exceptions.InvalidAuthorizationSpecificationError):
        # InvalidPasswordError 가 이것의 하위다 — 「비밀번호 틀림」과 「계정 없음」이
        # 여기서 합쳐진다. 고칠 곳이 같고, 원천도 그 둘을 구분해 알려주지 않는다.
        return ProbeCode.AUTH_FAILED
    if isinstance(exc, asyncpg.exceptions.InvalidCatalogNameError):
        return ProbeCode.DATABASE_NOT_FOUND
    if isinstance(exc, OSError):
        return ProbeCode.UNREACHABLE
    return ProbeCode.UNKNOWN


class PostgresConfig(BaseModel):
    """PostgreSQL 원천에 붙는 데 필요한 접속 정보입니다.

    스키마는 여기 없습니다. 스캔을 요청할 때 `source_path` 로 지정하며,
    생략하면 `public` 을 봅니다.
    """

    #: FtpConfig 와 같은 이유로 모르는 필드를 거절한다 (Task 3 리뷰 H-1).
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: db.company.internal")
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, description="예: customer_db")
    username: str = Field(min_length=1, description="예: readonly_user")
    is_ssl: bool = Field(default=True, description="암호화된 연결을 사용합니다")


class PostgresDriver:
    connection_type: str = "postgres"
    label: str = "PostgreSQL"
    config_model: type[BaseModel] = PostgresConfig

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

    def default_path(self, config: BaseModel) -> str:
        assert isinstance(config, PostgresConfig)
        return _DEFAULT_SCHEMA

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """asyncpg 는 async 라 to_thread 가 필요 없다 — 이벤트 루프를 안 막는다.

        `timeout_seconds` 에 기본값을 두는 이유는 `base.py` 와 같다 — 드라이버를
        테스트에서 «직접» 부를 때 매번 적지 않아도 되게. 서비스는 항상 명시적으로 넘긴다.
        """
        assert isinstance(config, PostgresConfig)

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `None` 이 아니라 `"disable"` 인 이유 — asyncpg 의 기본은 「되면 쓴다」라서
                # is_ssl=False 인데도 조용히 SSL 로 붙을 수 있다. 그러면 설정이 또 거짓말이 된다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # TimeoutError 는 Python 3.11 부터 OSError 의 하위라 사실 없어도 잡힌다.
            # 명시하는 이유 — 「타임아웃은 어디서 잡히나」에 답하려고 그 사실을
            # 알아야 하는 코드는 답을 «안» 하고 있는 것이다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                code=_connect_failure_code(exc),
            )

        try:
            # **`timeout` 을 준다** — asyncpg 의 connect(timeout=...) 는 연결 수립까지만
            # 막고, 그 뒤의 쿼리는 이것을 안 주면 무한정 매달린다.
            if path is None:
                # **스키마를 안 받았으면 스키마를 보지 않는다.** 커넥션에는 스키마가
                # 없고, 여기서 `public` 을 대신 확인하면 public 이 없는 DB 가
                # 「못 닿는다」로 보고된다 — 붙는 데 아무 문제가 없는데도.
                #
                # 그래도 쿼리를 «한 번은» 돌린다. 붙기만 하고 아무것도 못 하는
                # 계정을 「닿았다」고 말하면, 스캔을 눌러 봐야 그것을 알게 된다.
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
                            # 「없다」와 「있는데 이 계정에 안 보인다」를 구분할 수 없다 —
                            # information_schema.schemata 는 권한 있는 것만 보여준다.
                            # 구분할 수 없는 것을 구분한 척하지 않는다.
                            detail=f"스키마를 찾지 못했습니다(없거나 권한이 없습니다): {path}",
                            path_checked=True,
                            code=ProbeCode.PATH_NOT_FOUND,
                        )
                detail = f"{path} 스키마에서 테이블 {count}개를 읽었습니다."
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # **붙은 «뒤»에 깨지는 것도 「결과」다.** 여기 except 가 없으면 권한 거부나
            # 중간에 끊긴 연결이 맨 500 이 되어 나간다 — 라우트가 「못 닿아도 200」이라고
            # 적어 둔 계약을 정면으로 어긴다. ftp.py 는 ftplib.all_errors 가 nlst() 까지
            # 덮어서 이 문제가 없었다. 둘을 맞춘다.
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                # **모르는 것을 안다고 하지 않는다.** 붙은 뒤 깨진 것은 접속 정보
                # 문제가 아니다. 억지로 auth_failed 로 몰면 화면이 「비밀번호를
                # 확인하세요」라고 안내하고, 사용자는 멀쩡한 값을 다시 넣는다.
                #
                # 다만 «느린 것»은 안다. 락 뒤에 걸린 원천은 붙기는 붙고 조회에서
                # 매달린다 — 「연결이 안 된다」와 다른 사건이고 볼 곳도 다르다.
                code=ProbeCode.TIMEOUT if isinstance(exc, TimeoutError) else ProbeCode.UNKNOWN,
            )
        finally:
            # **여기서는 넓게 삼킨다.** 이 시점에 ProbeResult 는 이미 정해졌고,
            # 닫기가 실패했다는 사실은 부르는 쪽이 할 수 있는 것이 없다.
            # 좁게 잡으면 «안 덮이는 것»이 남는다 — `InterfaceError` 는
            # `OSError` 도 `PostgresError` 도 아니고, asyncpg 자신의 close() 는
            # `except (Exception, asyncio.CancelledError)` 로 감싸 두었다.
            # `CancelledError` 는 BaseException 이라 여기서도 그대로 지나간다 —
            # 취소를 정상 결과로 바꾸면 안 된다.
            # 닫기도 매달릴 수 있다 — 여기도 timeout 을 준다.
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
        """**「파일」이 아니라 테이블이다.**

        source_path 는 schema.table 이고 스캔 안에서 유일하다.
        modified_at 은 **언제나 None** 이다 — DB 에는 그런 것이 없다.
        max_depth 는 여기서 뜻이 없다 — 스키마 아래가 평평하다.
        """
        assert isinstance(config, PostgresConfig)
        target = path or _DEFAULT_SCHEMA

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # probe 와 같다 — `None` 은 「되면 쓴다」라서 is_ssl=False 인데도
                # 조용히 SSL 로 붙을 수 있다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # FTP 와 «같은 모양»으로 낸다. 날것의 asyncpg 예외를 흘리면
            # problem.py 가 형식을 못 입히고 맨 500 이 된다 (Task 10 과 같은 구멍).
            raise ScanTargetUnreadable(f"{config.database} 에 닿지 못했다: {exc}") from exc

        try:
            # probe 와 같은 이유로 timeout 을 준다 — 안 주면 락 뒤에 걸린 원천에
            # 이 fetch 가 무한정 매달린다.
            rows = await conn.fetch(_LIST_TABLES, target, timeout=timeout_seconds)
        except (TimeoutError, OSError, asyncpg.PostgresError) as exc:
            # 붙은 «뒤»에 깨지는 것도 결과다 — 여기서는 「목록을 못 만들었다」이므로
            # 실패가 맞다. 다만 «모양»이 있어야 한다.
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
