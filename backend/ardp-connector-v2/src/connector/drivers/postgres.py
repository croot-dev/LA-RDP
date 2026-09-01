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

from connector.drivers.base import Column, ConnectionInfo, ProbeResult, ScannedItem, Session, Sink
from connector.enums import CollectErrorCode, ProbeCode
from connector.errors import CollectFailure, ScanSourceLost, ScanTargetUnreadable

#: `pg_class` 에서 «항목»으로 인정하는 관계 종류. `r`(테이블)·`p`(파티션 부모)·
#: `v`(뷰)·`m`(matview)·`f`(foreign table).
#:
#: **목록(`_LIST_TABLES`)과 존재 확인(`_FIND_RELATION`)이 둘 다 이것을 «$n 으로 받는다».**
#: 두 곳에 따로 적으면 갈리는 순간 스캔이 내놓은 항목을 수집이 거절하고, 그 항목은
#: 영구히 source_not_found 로 죽는다 — 아무도 왜인지 모른 채.
_ITEM_RELKINDS = ["r", "p", "v", "m", "f"]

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


#: 「그 관계가 정말 있는가」와 「그 이름을 SQL 에 어떻게 넣는가」에 한 번에 답한다.
#:
#: **`information_schema.tables` 를 안 쓰는 이유는 `_LIST_TABLES` 와 같다** — 거기엔
#: matview 가 없다. 목록은 pg_class 로 만들고 존재 확인만 그 뷰로 하면, 스캔이 내놓은
#: matview 를 수집이 「테이블을 찾지 못했다」로 영구히 거절한다.
#:
#: **`has_table_privilege` 로 «거르지 않는다».** 목록과 다른 점이다. 권한이 없는 것을
#: 여기서 지워 버리면 「없다」와 「못 읽는다」가 같아진다 — 앞엣것은 경로 오타이고
#: 뒤엣것은 계정 권한이라 고칠 곳이 다르다. 권한이 없으면 COPY 가
#: InsufficientPrivilegeError 를 내고 그것이 source_unreadable 로 나간다.
#:
#: **`format('%I.%I')` 로 «인용된» 이름을 돌려준다.** 테이블 이름은 값이 아니라
#: 식별자라 $n 으로 못 넘기고, SQL 문자열에 넣는 수밖에 없다. 그 문자열이 카탈로그가
#: 스스로 인용해 돌려준 것이면 우리가 만든 것이 아니다.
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

    `ftp.py` 에 같은 이름의 함수가 있지만 «다른» 모듈의 것이다. 판별이 드라이버
    밖으로 나가면 서비스 층에 유형별 분기가 생긴다.
    """
    if isinstance(exc, TimeoutError):
        return CollectErrorCode.TIMEOUT
    # ftp.py 와 같은 이유로 errno 28 을 OSError 검사보다 «먼저» 본다.
    # 순서가 바뀌면 디스크 부족이 UNREACHABLE 로 분류되어 엉뚱한 안내가 나간다.
    if isinstance(exc, OSError) and exc.errno == 28:
        return CollectErrorCode.DISK_FULL
    if isinstance(exc, asyncpg.InsufficientPrivilegeError):
        # 권한은 다시 해도 없다 — 재시도 대상이 아니다.
        return CollectErrorCode.SOURCE_UNREADABLE
    if isinstance(exc, asyncpg.TooManyConnectionsError):
        # 다른 전송이 끝나면 자리가 난다 — 재시도 대상이다.
        return CollectErrorCode.SOURCE_BUSY
    if isinstance(exc, asyncpg.InvalidAuthorizationSpecificationError):
        # probe 와 «같은» 판단이다. 여기서 UNKNOWN 으로 두면 화면이 detail 을
        # 그대로 보여주고, 비밀번호가 틀렸다는 것을 사람이 문장에서 읽어야 한다.
        return CollectErrorCode.AUTH_FAILED
    if isinstance(exc, OSError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN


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

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        assert isinstance(config, PostgresConfig)
        return path or _DEFAULT_SCHEMA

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
            rows = await conn.fetch(_LIST_TABLES, target, _ITEM_RELKINDS, timeout=timeout_seconds)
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

    @contextlib.asynccontextmanager
    async def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[Session]:
        """접속 하나를 열어 두고 테이블 여러 개를 내보내게 한다.

        **`timeout_seconds` 는 여기서만 쓴다** — 접속을 세우는 데까지다.
        전송에 벽시계를 걸지 않는 이유는 `PostgresSession.copy_to` 에 적었다.
        """
        assert isinstance(config, PostgresConfig)

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # probe·walk 와 같다 — `None` 은 「되면 쓴다」라서 is_ssl=False 인데도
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
            # ftp.py 의 `_close_quietly` 와 같다 — 닫기가 실패했다는 사실로
            # 이미 올라가던 진짜 예외를 덮지 않는다.
            with contextlib.suppress(Exception):
                await conn.close(timeout=timeout_seconds)


class PostgresSession:
    """접속 하나. `PostgresDriver.open_session` 이 만들고 테이블을 차례로 내보낸다.

    **받는 쪽이 죽으면 이 세션은 «끝난다».** 그 사정은 `copy_to` 와
    `_MarkingSink` 에 적었다. 그 뒤의 호출은 이유가 붙은 실패로 거절한다 —
    끊긴 접속으로 다음 항목을 시도해 「알 수 없는 이유로 죽었다」를 만들지 않는다.
    """

    def __init__(self, conn: asyncpg.Connection, timeout_seconds: int) -> None:
        self._conn = conn
        self._timeout_seconds = timeout_seconds
        #: 끊은 «이유». None 이면 살아 있다. 이유를 담는 이유 — 다음 항목의
        #: 실패 메시지에 「무엇 때문에 이 접속이 없어졌나」가 있어야 한다.
        self._dead: str | None = None

    async def copy_to(self, source_path: str, sink: Sink) -> None:
        """테이블 하나를 CSV 로 sink 에 밀어 넣는다.

        **테이블 이름을 문자열로 SQL 에 넣어야 하는 유일한 자리다.** 값이 아니라
        식별자라서 $1 로 넘길 수 없다. 그래서 넣기 전에 카탈로그에서 실제로
        존재하는 관계인지 확인하고, 카탈로그가 `format('%I.%I')` 로 인용해
        돌려준 이름만 넣는다.

        **타임아웃을 «조회에는 걸고 전송에는 안 건다».** 카탈로그 조회는 짧은
        질문이고, 안 걸면 락 뒤에 걸린 원천에서 이 `fetchval` 이 무한정 매달린다 —
        `walk` 이 같은 종류의 조회에 같은 이유로 거는 것과 같다. 반대로 COPY 는
        얼마나 걸릴지 알 수 없다. `copy_from_query` 의 `timeout` 은 전송 «전체»의
        벽시계라서(실측: 2초 설정에서 52MB 를 2.12초에 옮기다 실패), 기본 10초면
        10초 넘는 테이블이 전부 실패하고 그것이 재시도 대상이라 같은 실패를 세 번
        반복하고 끝난다. ftplib 은 같은 인자를 소켓 연산 «하나마다» 써서
        「멈춰 있으면 끊는다」가 되지만 asyncpg 에는 그에 해당하는 인자가 없다.
        멈춘 전송은 워커의 클레임 만료가 회수한다.

        **`except` 가 카탈로그 조회와 COPY 를 «둘 다» 덮는다.** 전송이 중간에
        끊어진 뒤의 `asyncpg.InternalClientError` 는 `PostgresError` 도 `OSError`
        도 아닌 맨 `Exception` 하위다 — 좁게 잡으면 그것이 분류 없이 빠져나간다.

        **받는 쪽이 실패했으면 그것이 원인이다.** asyncpg 가 그 위에 자기 예외를
        덧씌워 나올 수 있는데, 그것으로 분류하면 디스크 부족이 `unknown` 이 된다.
        `_MarkingSink` 가 잡아 둔 것을 먼저 본다.
        """
        if self._dead is not None:
            # **끊긴 접속으로 시도하지 않는다.** 재시도 가능한 코드인 이유 —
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
                # 카탈로그가 인용해 돌려준 이름이다 — 우리가 만든 문자열이 아니다.
                # 이 자리의 «면제 등록»과 사유는 tests/architecture 의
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
        """받는 쪽이 죽은 접속을 «끊는다». 기다리지 않는다.

        `terminate()` 는 소켓을 그 자리에서 끊고 asyncpg 가 걸어 둔 취소 대기
        (`cancel_waiter`)를 정리한다. 그것을 안 하면 이 접속은 다음 호출에서도
        `close()` 에서도 영원히 매달린다 — 실측으로 그랬다.
        """
        self._dead = reason
        with contextlib.suppress(Exception):
            self._conn.terminate()


class _MarkingSink:
    """받는 쪽의 실패를 «표시만» 하고 그대로 올린다.

    **가두지 않는 이유 — 드레인 비용에 상한이 없다.** 예외를 삼키고 남은
    바이트를 받아 버리면 COPY 는 깨끗이 끝나지만 그 비용이 테이블 크기에
    정비례한다. 실측(460MB · 200만 행): 삼키면 7.13초에 `write` 23305회,
    그대로 올리면 0.00초에 1회다. `DISK_FULL` 은 재시도 대상이라(enums.py)
    같은 항목을 세 번 시도하면 그 비용도 세 번이고, 전송에 벽시계를 안 걸므로
    그 드레인에도 상한이 없다.

    그래서 **`ftp.py` 와 같은 선택을 한다** — 거기 `_copy_blocking` 은 sink 가
    죽으면 데이터 소켓을 즉시 닫고 `voidresp` 만 받는다. 남은 것을 받지 않는다.
    두 드라이버의 실패 비용이 O(1) 로 같아진다.

    **대가는 접속 하나다.** asyncpg 는 sink 예외를 보면 COPY 취소를 «새 접속»으로
    보내고(`protocol.pyx` 의 `copy_out` → `_request_cancel`) 그 취소가 끝나기를
    `cancel_waiter` 로 기다리는데 **거기에 타임아웃이 없다.** 실측으로 그 자리에서
    접속이 영구히 멈췄고 그다음 `fetchval` 도 `close(timeout=10)` 도 같이 멈췄다.
    그래서 `PostgresSession._kill` 이 그 접속을 `terminate()` 로 끊고, 세션은
    그 뒤의 항목을 이유와 함께 거절한다. FTP 는 접속을 살려 두고 우리는 못
    살리는데, 차이는 「제어 채널이 따로 있는가」다 — ftplib 은 데이터 소켓만
    닫고 제어 채널로 `voidresp` 를 받아 정리하지만, PostgreSQL 의 COPY 는 그
    접속 «자체»의 상태라 그런 정리 경로가 없다.

    표시가 필요한 이유 — asyncpg 가 sink 의 예외 위에 자기 예외를 덧씌워 낼 수
    있고, 그것으로 분류하면 디스크 부족이 `unknown` 이 된다.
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
