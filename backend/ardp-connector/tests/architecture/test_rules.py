"""`CLAUDE.md` 의 절대 규칙을 기계로 집행한다.

사람이 읽는 규칙은 잊힌다. 이 파일은 안 잊는다.

**빈 집합 위에서 통과하는 검사를 만들지 않는다.** 각 검사는 볼 파일이 하나
이상 있는지를 함께 확인한다. 소스가 없어서 통과하는 것은 통과가 아니다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
#: DDL 은 패키지 «밖»의 `schema/` 다. migrate.py 가 자기 옆에서 찾는 그 폴더다.
MIGRATIONS = SRC.parent / "schema"


def python_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def code_without_prose(path: Path) -> str:
    """주석과 독스트링을 걷어낸 소스.

    **산문은 규칙의 대상이 아니다.** `scan_items` 의 컬럼 이름이라고 설명한
    독스트링은 `scan_items` 를 조회하지 않는다. 소스를 문자열로 훑으면 그 둘이
    같아 보이고, 그러면 문서를 검사에 맞춰 흐리게 고치게 된다. 검사가 문서를
    갉아먹는 것이다.

    반대 방향의 사고가 더 알아차리기 어렵다. 독스트링이 설정 이름을 언급했다는
    이유로 그 설정이 읽히고 있는 것으로 보이는 경우다. `os.getenv` 검사를 AST 로
    옮긴 것과 같은 이유다.

    `ast.unparse` 는 주석을 애초에 싣지 않으므로, 독스트링만 떼면 나머지는 따라온다.
    """
    tree = ast.parse(read(path))
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            body.pop(0)
            if not body:
                body.append(ast.Pass())
    return ast.unparse(tree)


def test_there_is_something_to_check():
    """이 파일의 나머지 검사가 빈 집합 위에서 통과하지 않게 한다."""
    assert len(python_files()) >= 3


# ── 규칙 2: 설정은 이 폴더의 .env 하나 ────────────────────────────────
def test_nobody_reads_the_environment_directly():
    """`os.getenv` 가 흩어지면 어느 값이 실제로 쓰이는지 코드를 다 읽어야 안다.

    **실제 호출과 접근만 확인한다.** AST 로 `os.getenv`/`os.environ` 을 찾는다. 원문을
    긁으면 이 규칙을 설명하는 주석·독스트링까지 걸린다.
    """
    offenders = []
    for path in python_files():
        for node in ast.walk(ast.parse(read(path))):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "os"
                and node.attr in {"getenv", "environ"}
            ):
                offenders.append(path.name)
                break

    assert offenders == [], f"pydantic-settings 로만 읽는다: {offenders}"


#: 루트 `.env` 와 이름을 같이 쓰는 공용 인프라 키다. 이 밖의 키는 ARDP_CONNECTOR_ 접두사다.
SHARED_ENV_KEYS = frozenset(
    {
        "ARDP_PG_DSN",
        "ARDP_S3_ENDPOINT",
        "ARDP_S3_BUCKET",
        "ARDP_S3_ACCESS_KEY",
        "ARDP_S3_SECRET_KEY",
        "ARDP_S3_REGION",
    }
)


def test_shared_infra_keys_use_the_root_names_and_nothing_else_does():
    """공용 인프라(DB · 오브젝트 스토리지)만 컴포넌트 이름 없는 `ARDP_` 이름을 쓴다.

    커넥터 고유 키는 `ARDP_CONNECTOR_` 로 둔다. 루트 `.env` 에서 어느 컴포넌트의 값인지
    보이고, 다른 컴포넌트의 `ARDP_` 키와 같은 형식이 된다 (2026-10-14 결정). 공용 키를
    커넥터 이름으로 두면 같은 값을 두 이름으로 적게 되고 한쪽만 고쳐진다.
    """
    config = read(SRC / "config.py")

    assert 'env_prefix="ARDP_CONNECTOR_"' in config
    aliases = set(re.findall(r'validation_alias="([A-Z0-9_]+)"', config))
    assert aliases == SHARED_ENV_KEYS, (
        f"ARDP_ 별칭이 목록과 다르다. 실제={sorted(aliases)} 목록={sorted(SHARED_ENV_KEYS)}"
    )


# ── 규칙 3: DDL 은 .sql 파일 ──────────────────────────────────────────
def test_no_ddl_hides_in_python():
    """스키마 변경이 diff 로 보이려면 DDL 이 파일이어야 한다."""
    offenders = [
        path.name
        for path in python_files()
        if re.search(
            r"\bCREATE\s+(?:UNIQUE\s+)?(TABLE|INDEX)\b", code_without_prose(path), re.IGNORECASE
        )
        and path.name != "migrate.py"  # 부트스트랩 두 줄만 예외다
    ]

    assert offenders == [], f"DDL 은 schema/*.sql 에 둔다: {offenders}"


def test_migration_numbers_are_unique_and_gapless():
    """번호가 겹치면 어느 것이 먼저인지 모른다."""
    numbers = sorted(int(p.name.split("_", 1)[0]) for p in MIGRATIONS.glob("*.sql"))

    assert numbers, "마이그레이션이 하나도 없다"
    assert len(numbers) == len(set(numbers)), f"번호가 겹친다: {numbers}"
    assert numbers == list(range(1, len(numbers) + 1)), f"번호가 비었다: {numbers}"


# ── 규칙 4: SQL 은 repositories/ 안에만 ───────────────────────────────
#: 이 서비스가 소유하는 테이블이다. 마이그레이션이 만드는 것 전부다.
#:
#: 접두사 con_ 은 ardp 스키마를 오케스트레이터와 나눠 쓰기 때문이다 (003 참고).
#: 덤으로 이 검사가 정확해졌다 — 옛 이름 scans 는 드라이버의 지역변수와 같은
#: 낱말이라 위양성 표본을 따로 두어야 했는데, con_scans 는 겹칠 일이 없다.
OUR_TABLES = {
    "con_connections",
    "con_scans",
    "con_scan_items",
    "con_collect_runs",
    "con_migrations",
}


def our_tables_named_in(source: str) -> set[str]:
    """소스의 문자열 리터럴에서 우리 테이블 이름을 찾습니다.

    **소스 전체를 문자열로 훑지 않습니다.** 그러면 우리 테이블과 이름만 같은
    파이썬 식별자에 걸립니다. 드라이버는 원천의 스캔 결과를 다루므로 `scans`
    같은 지역변수가 자연스럽게 생기고, 그때마다 잡히면 사람들은 검사를 끄지
    이름을 고치지 않습니다.

    쿼리는 언제나 문자열 안에 있습니다. 거기만 봅니다.

    **여전히 싼 tripwire 입니다.** 이름을 조각내 이어 붙이면 못 잡습니다. 구조적인
    보장은 짝을 이루는 `test_drivers_cannot_reach_our_pool` 이 합니다. 이름을 쓰지 않고
    우리 DB 에 닿는 길 자체를 막습니다.
    """
    named: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        text: str | None = None
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        elif isinstance(node, ast.JoinedStr):
            text = "".join(part.value for part in node.values if isinstance(part, ast.Constant))
        if text is None:
            continue
        named |= {table for table in OUR_TABLES if re.search(rf"\b{table}\b", text)}
    return named


def test_sql_lives_only_in_repositories():
    """흩어지면 어떤 쿼리가 도는지 코드를 다 읽어야 안다.

    `drivers/` 는 예외다. 거기 SQL 은 우리 테이블이 아니라 원천의 카탈로그를
    읽는다 (`postgres.py` 의 `information_schema` 조회). 다른 계층이고, 규칙 4 가
    막으려던 것은 앞의 경우다. 그 예외의 범위는 아래 두 검사가 지킨다.
    """
    allowed = {"repositories", "migrate.py", "drivers"}
    pattern = re.compile(r"\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\b")

    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if path.parent.name not in allowed
        and path.name not in allowed
        and pattern.search(code_without_prose(path))
    ]

    assert offenders == [], f"SQL 은 repositories/ 안 상수로 모은다: {offenders}"


#: **위양성 표본이다.** 잡히면 안 되는 것으로, 우리 테이블과 이름만 같은 파이썬 식별자다.
#: 드라이버는 원천의 스캔 결과를 다루므로 `scans` 라는 지역변수가 자연스럽게 생긴다.
_TABLE_NAMES_THAT_ARE_NOT_QUERIES = [
    """
scans = []
for scan in scans:
    connections = scan.count
""",
    """def summarize(self, connections: int) -> str:
    return f"연결 {connections}개" """,
]

#: **위음성 표본이다.** 반드시 잡혀야 하는 것으로, 문자열 안에 우리 테이블이 있다.
_QUERIES_AGAINST_OUR_STORE = [
    """await conn.fetch("SELECT * FROM ardp.con_connections")""",
    """_SQL = "DELETE FROM ardp.con_scan_items WHERE scan_id = $1" """,
]


def test_the_driver_check_ignores_identifiers_that_merely_share_a_name():
    """**소스를 문자열로 훑으면 지역변수 이름에 걸린다.**

    전에는 코드 전체에서 낱말을 찾았다. 드라이버는 원천의 스캔 결과를 다루므로
    `scans` 같은 이름이 자연스럽게 생기는데, 그때마다 우리 테이블을 조회하는 것으로
    잡혔다. 사람들은 그러면 검사를 끄지 이름을 고치지 않는다.
    """
    assert _TABLE_NAMES_THAT_ARE_NOT_QUERIES, "표본이 비어 있다"

    flagged = [
        sample for sample in _TABLE_NAMES_THAT_ARE_NOT_QUERIES if our_tables_named_in(sample)
    ]

    assert flagged == [], f"쿼리가 아닌 식별자를 잡았다: {flagged}"


def test_the_driver_check_still_catches_a_query_against_our_store():
    """느슨해지기만 하면 검사가 죽는다. 진짜는 여전히 잡아야 한다."""
    assert _QUERIES_AGAINST_OUR_STORE, "표본이 비어 있다"

    missed = [sample for sample in _QUERIES_AGAINST_OUR_STORE if not our_tables_named_in(sample)]

    assert missed == [], f"우리 테이블을 부르는 코드를 놓쳤다: {missed}"


def test_drivers_never_query_our_own_store():
    """**드라이버가 SQL 을 써도 되는 범위는 원천의 카탈로그까지다.**

    폴더 단위로 예외를 주면 drivers/ 안에서는 무엇이든 허용된다. 그러면 누가
    거기서 `SELECT ... FROM ardp.con_connections` 를 써도 아무도 잡지 못하는데,
    그것이야말로 규칙 4 가 잡으려던 것이다. 예외를 어느 폴더인가가 아니라
    **무엇을 만지는가**로 좁힌다.
    """
    drivers = sorted((SRC / "drivers").glob("*.py"))
    assert drivers, "드라이버가 하나도 없다"

    for path in drivers:
        named = our_tables_named_in(code_without_prose(path))
        assert not named, (
            f"{path.name}: 드라이버는 원천만 읽는다. 우리 테이블을 조회하고 있다: "
            f"{sorted(named)}. 그 쿼리는 repositories/ 의 일이다"
        )


def test_drivers_cannot_reach_our_pool():
    """앞 검사와 짝을 이루는 구조적 검사다. 이름을 쓰지 않고 우리 DB 에 닿는 길도 막는다.

    우리 저장소에 닿으려면 우리 풀이 필요하고, 우리 풀은 `src.db` 에서 온다.
    드라이버가 그것을 import 하지 않으면 이름을 어떻게 쓰든 닿을 수가 없다.
    드라이버가 받는 것은 고객이 준 접속 정보뿐이다.
    """
    drivers = sorted((SRC / "drivers").glob("*.py"))
    assert drivers, "드라이버가 하나도 없다"

    forbidden = re.compile(r"^\s*(from|import)\s+src\.(db|repositories)\b", re.MULTILINE)

    offenders = [path.name for path in drivers if forbidden.search(read(path))]

    assert offenders == [], (
        f"드라이버는 우리 풀을 모른다. 받는 것은 고객이 준 접속 정보뿐이다: {offenders}"
    )


#: DB 로 문자열을 넘기는 자리. 첫 번째 위치 인자가 곧 실행될 SQL 이다.
_DATABASE_CALLS = frozenset(
    {"fetch", "fetchrow", "fetchval", "execute", "executemany", "copy_from_query"}
)

#: 재귀가 순환 대입에서 안 멈추는 것을 막는다. 실제 깊이는 서너 단계면 충분하다.
_MAX_DEPTH = 12


def _bindings(tree: ast.AST) -> tuple[dict[str, list[ast.expr]], dict[str, list[ast.expr]]]:
    """이름 -> 대입된 식, 그리고 리스트 이름 -> append 된 식.

    함수 경계를 무시하고 모듈 전체에서 모은다. **의도적으로 넓게 본다.** 같은
    이름이 여러 곳에서 다르게 대입되면 전부 안전해야 통과한다. 좁게 보면
    검사를 피하는 길이 생긴다.
    """
    assigned: dict[str, list[ast.expr]] = {}
    appended: dict[str, list[ast.expr]] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assigned.setdefault(target.id, []).append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                assigned.setdefault(node.target.id, []).append(node.value)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "append"
            and isinstance(node.func.value, ast.Name)
            and node.args
        ):
            appended.setdefault(node.func.value.id, []).append(node.args[0])

    return assigned, appended


def _is_placeholder_index(node: ast.expr) -> bool:
    """`$n` 의 n 을 만드는 식인가. 정수는 SQL 문법을 못 바꾼다."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, int) and not isinstance(node.value, bool)
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Name) and node.func.id == "len"
    if isinstance(node, ast.BinOp):
        return _is_placeholder_index(node.left) and _is_placeholder_index(node.right)
    return False


def _is_safe_sql(
    node: ast.expr,
    assigned: dict[str, list[ast.expr]],
    appended: dict[str, list[ast.expr]],
    depth: int = 0,
) -> bool:
    """이 식이 SQL 이 될 때 값이 문자열로 섞이지 않는지 확인한다.

    **모르면 안전하지 않다고 본다.** 반대로 두면 새로운 모양이 생길 때마다
    검사가 조용히 통과시킨다. 이전 검사가 정확히 그렇게 무력해졌다.
    """
    if depth > _MAX_DEPTH:
        return False

    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)

    if isinstance(node, ast.JoinedStr):
        return all(
            _is_safe_sql(part.value, assigned, appended, depth + 1)
            or _is_placeholder_index(part.value)
            for part in node.values
            if isinstance(part, ast.FormattedValue)
        )

    if isinstance(node, ast.IfExp):
        return _is_safe_sql(node.body, assigned, appended, depth + 1) and _is_safe_sql(
            node.orelse, assigned, appended, depth + 1
        )

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_safe_sql(node.left, assigned, appended, depth + 1) and _is_safe_sql(
            node.right, assigned, appended, depth + 1
        )

    if isinstance(node, ast.Name):
        values = assigned.get(node.id)
        if not values:
            # 어디서 왔는지 모르는 이름. 요청에서 왔을 수도 있다.
            return False
        return all(_is_safe_sql(value, assigned, appended, depth + 1) for value in values)

    if isinstance(node, ast.Call):
        # `' AND '.join(clauses)` 처럼 조각을 잇는 경우다. 조각이 전부 안전해야 안전하다.
        func = node.func
        joined_by_literal = (
            isinstance(func, ast.Attribute)
            and func.attr == "join"
            and isinstance(func.value, ast.Constant)
            and isinstance(func.value.value, str)
        )
        if joined_by_literal and node.args:
            return _is_safe_fragments(node.args[0], assigned, appended, depth + 1)
        return False

    return False


def _is_safe_fragments(
    node: ast.expr,
    assigned: dict[str, list[ast.expr]],
    appended: dict[str, list[ast.expr]],
    depth: int,
) -> bool:
    """join 에 들어가는 목록의 원소가 전부 안전한지 확인한다."""
    if depth > _MAX_DEPTH:
        return False

    if isinstance(node, ast.List | ast.Tuple):
        return all(_is_safe_sql(item, assigned, appended, depth + 1) for item in node.elts)

    if isinstance(node, ast.Name):
        pieces = [*assigned.get(node.id, []), *appended.get(node.id, [])]
        if not pieces:
            return False
        return all(
            _is_safe_fragments(piece, assigned, appended, depth + 1)
            if isinstance(piece, ast.List | ast.Tuple)
            else _is_safe_sql(piece, assigned, appended, depth + 1)
            for piece in pieces
        )

    return False


def _database_calls(source: str) -> list[ast.Call]:
    """DB 로 SQL 을 넘기는 호출."""
    return [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _DATABASE_CALLS
        and node.args
    ]


def _database_call_count(source: str) -> int:
    return len(_database_calls(source))


def unsafe_sql_sites(source: str) -> list[str]:
    """안전하다고 증명하지 못한 SQL 자리를 모은다.

    f-string 을 훑는 대신 **DB 로 실제 가는 첫 인자**에서 출발한다. SQL 본문이
    모듈 상수 안에 있어도 놓치지 않는다. 이전 검사가 그래서 22개를 전부 놓쳤다.
    """
    tree = ast.parse(source)
    assigned, appended = _bindings(tree)

    return [
        f"line {call.lineno}: {ast.unparse(call.args[0])}"
        for call in _database_calls(source)
        if not _is_safe_sql(call.args[0], assigned, appended)
    ]


#: **거절되지 않으면 이 검사는 무력해진 것이다.**
#:
#: 이전 검사는 f-string 의 리터럴에서 SELECT 를 찾았다. 그런데 우리 코드는 SQL 본문을
#: 모듈 상수에 두고 f-string 으로는 조각만 잇는다. 그래서 검사가 동적 SQL 을 만드는
#: 자리를 통째로 건너뛰었고, 저장소의 SQL f-string 22개 중 하나도 보지 못했다.
#:
#: 조용히 그렇게 되지 않도록, 검사가 무엇을 잡아야 하는지를 여기에 코드로 적어 둔다.
_MUST_BE_REJECTED = [
    # 값이 SQL 문자열에 섞이는 고전적인 주입이다
    """await conn.fetch(f"SELECT * FROM ardp.con_scans WHERE name = '{q}'")""",
    # 지역변수를 한 번 거쳐도 마찬가지다
    """
_BASE = "SELECT * FROM ardp.con_scans"
sql = f"{_BASE} WHERE name = '{q}'"
await conn.fetch(sql)
""",
    # 정렬 컬럼도 값이다. 데이터를 직접 빼지는 못해도 보여주면 안 되는 컬럼을 노출한다
    """
_BASE = "SELECT * FROM ardp.con_scans"
await conn.fetch(f"{_BASE} ORDER BY {order_by}")
""",
    # 테이블 이름을 받아 끼우는 것
    """await conn.execute(f"DELETE FROM {table}")""",
    # 조각 목록에 값이 섞여 들어가는 경우다. 한 단계 건너뛴다고 안전해지지 않는다
    """
_BASE = "SELECT * FROM ardp.con_scans"
clauses = []
clauses.append(f"name = '{q}'")
await conn.fetch(f"{_BASE} WHERE {' AND '.join(clauses)}")
""",
]

#: **전부 거절하는 검사도 죽은 검사다.** 지금 저장소가 실제로 쓰는 모양이며,
#: 이것들이 걸리기 시작하면 사람들은 검사를 끄지 코드를 고치지 않는다.
_MUST_BE_ACCEPTED = [
    # 상수 하나를 그대로
    """
_GET = "SELECT * FROM ardp.con_connections WHERE connection_id = $1"
await conn.fetchrow(_GET, connection_id)
""",
    # 리터럴을 그 자리에서
    """await conn.fetch("SELECT * FROM ardp.con_scans WHERE scan_id = $1", scan_id)""",
    # 상수와 조건 조각과 자리 번호를 합친 형태다. list_page 가 쓰는 모양 그대로다
    """
_BASE = "SELECT * FROM ardp.con_connections"
clauses = []
clauses.append(f"status = ${len(params)}")
where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
sql = f"{_BASE}{where} OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
await conn.fetch(sql, *params)
""",
    # 조건이 하나도 없으면 빈 문자열이 된다. 삼항의 양쪽이 다 안전해야 한다
    """
_COUNT = "SELECT count(*) FROM ardp.con_connections"
clauses = []
clauses.append(f"connection_type = ${len(params)}")
where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
await conn.fetchval(f"{_COUNT}{where}", *params)
""",
    # 조각에 들어가는 것이 자리번호뿐이면 안전하다
    """
_BASE = "SELECT * FROM ardp.con_scans"
clauses = []
clauses.append(f"status = ${len(params)}")
await conn.fetch(f"{_BASE} WHERE {' AND '.join(clauses)}", *params)
""",
]


def test_the_sql_check_rejects_code_that_puts_values_into_sql():
    """**검사가 무엇을 잡는지를 다시 검사한다.**

    이전 검사는 초록이었지만 아무것도 안 잡고 있었다. 그 사실을 아무도 몰랐던 이유는
    검사가 통과한다는 것과 검사가 실제로 일한다는 것을 확인하는 자리가 없었기 때문이다.
    """
    assert _MUST_BE_REJECTED, "표본이 비어 있다"

    survived = [sample for sample in _MUST_BE_REJECTED if not unsafe_sql_sites(sample)]

    assert survived == [], f"주입 가능한 코드가 검사를 통과했다: {survived}"


def test_the_sql_check_accepts_the_shapes_we_actually_use():
    """전부 거절하는 검사는 꺼진다. 지금 쓰는 모양은 통과해야 한다."""
    assert _MUST_BE_ACCEPTED, "표본이 비어 있다"

    rejected = [(sample, unsafe_sql_sites(sample)) for sample in _MUST_BE_ACCEPTED]
    rejected = [(sample, found) for sample, found in rejected if found]

    assert rejected == [], f"안전한 모양을 거절했다: {rejected}"


#: **검사가 잡는 것이 옳지만 그렇게 쓸 수밖에 없는 자리다.**
#:
#: 자리 하나를 파일과 식에 그대로 적힌 형태로 등록한다. 폴더나 파일 단위로 면제하면
#: 그 안에 새로 생기는 조립을 아무도 확인하지 않는다. 그것이야말로 이 검사가 잡으려던 것이다.
#: `noqa` 로 소스에 덮지 않는 이유도 같다: 소스의 한 줄짜리 표시는 사유가 안 남고,
#: 여기 모아 두면 무엇이 몇 개 면제됐는지를 한눈에 셀 수 있다.
#:
#: **쓰이지 않는 면제는 아래 검사가 잡아낸다.** 코드가 바뀌어 더는 잡히지 않는 항목이
#: 남아 있으면 실패한다. 남겨 두면 다음 사람이 그 이름으로 새 조립을 슬쩍 넣는다.
_SQL_SAFE_BY_REVIEW = {
    (
        "drivers/postgres.py",
        "f'SELECT * FROM {quoted_name}'",
    ): "테이블 이름은 값이 아니라 식별자라 $n 으로 넘길 수 없다. 그래서 모든 경로에서 "
    "pg_class 로 실제 있는 관계인지 먼저 확인하고, 카탈로그가 format('%I.%I') 로 "
    "인용해 돌려준 이름만 넣는다 (PostgresSession._copy_one).",
    (
        "migrate.py",
        "sql",
    ): "우리 리포의 schema/*.sql 을 그대로 돌리는 자리다. 바깥에서 오는 값이 아니라 "
    "커밋된 파일이고, DDL 을 파이썬 문자열에 넣지 않는다는 결정의 뒷면이다.",
}


def test_no_unsafe_sql_reaches_the_database():
    """**DB 로 실제로 가는 자리에서 출발한다.**

    f-string 을 훑으면 SQL 본문이 상수 안에 있을 때 놓친다. 반대로 conn.fetch·execute 의
    첫 인자는 데이터베이스에 도달하는 것 그 자체라 놓칠 수가 없다.

    **범위는 `src` 전체다.** repositories/ 만 보던 때는 drivers/postgres.py 의
    COPY 조립을 아예 보지 않았다. 우리 저장소가 아니라고 해서 주입이 안전해지지
    않는다. 상대는 고객의 DB 다.
    """
    files = python_files()
    assert files, "볼 파일이 하나도 없다"

    offenders = []
    exempted = set()
    checked = 0
    for path in files:
        name = path.relative_to(SRC).as_posix()
        source = read(path)
        checked += _database_call_count(source)
        for site in unsafe_sql_sites(source):
            # site 는 "line 12: <식>" 이다. 줄 번호는 코드가 움직일 때마다 바뀌므로
            # 등록의 키로 쓰지 않는다. 식이 그 자리를 가리킨다.
            key = (name, site.split(": ", 1)[1])
            if key in _SQL_SAFE_BY_REVIEW:
                exempted.add(key)
                continue
            offenders.append(f"{name}: {site}")

    assert checked > 0, "DB 를 부르는 자리가 하나도 없다. 검사가 헛돌고 있다"
    assert offenders == [], f"SQL 에 값을 문자열로 넣지 않는다. $n 파라미터로 넘긴다: {offenders}"

    stale = sorted(set(_SQL_SAFE_BY_REVIEW) - exempted)
    assert stale == [], f"검사가 더는 잡지 않는 면제가 남아 있다. 지운다: {stale}"


# ── 규칙 5: 유형별 분기는 drivers/ 안에서 끝난다 ──────────────────────
def test_no_type_branching_outside_drivers():
    """서비스 층에 `if connection_type == ...` 나 `match connection_type: case ...` 이
    생기면 레지스트리를 둔 값이 사라진다.

    **`match` 문도 잡는다.** 3.12 에서 유형 분기에 실제로 쓰이는 관용구이기 때문이다.
    """
    watched = {"connection_type", "item_type"}
    equality_pattern = re.compile(r"connection_type\s*==|item_type\s*==")

    def subject_name(node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return None

    offenders = []
    for path in python_files():
        if path.parent.name == "drivers":
            continue
        text = code_without_prose(path)
        if equality_pattern.search(text):
            offenders.append(str(path.relative_to(SRC)))
            continue
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Match) and subject_name(node.subject) in watched:
                offenders.append(str(path.relative_to(SRC)))
                break

    assert offenders == [], f"유형별 분기는 드라이버 안에서 끝난다: {offenders}"


# ── 규칙 6: 자격증명은 응답에 필드 자체가 없다 ────────────────────────
def test_no_response_model_declares_a_secret():
    """마스킹하는 것이 아니라 아예 없다. 마스킹은 값이 있다는 사실을 알려준다."""
    tree = ast.parse(read(SRC / "schemas.py"))
    checked = 0

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if not (node.name.endswith("Out") or node.name.endswith("Page")):
            continue
        checked += 1
        fields = {
            stmt.target.id
            for stmt in node.body
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
        }
        assert not fields & {"secret", "password", "encrypted_secret"}, node.name

    assert checked >= 1, "응답 모델이 하나도 없다"


# ── 규칙 8: 경로에 버전을 안 붙인다 ───────────────────────────────────
def test_no_route_carries_a_version_prefix():
    """게이트웨이가 앞에 무엇을 붙이든 그것은 게이트웨이의 일이다."""
    api = sorted((SRC / "api").glob("*.py"))
    assert api, "API 모듈이 하나도 없다"

    offenders = [path.name for path in api if re.search(r'["\']/v\d', read(path))]

    assert offenders == [], f"경로에 버전을 붙이지 않는다: {offenders}"


# ── 규칙 1: 완전 독립 ─────────────────────────────────────────────────
def test_nothing_imports_a_sibling_component():
    """`ardp-core` 를 import 하면 그 순간 독립 배포가 아니다."""
    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if re.search(r"^\s*(from|import)\s+ardp\b", read(path), re.MULTILINE)
    ]

    assert offenders == [], f"형제 컴포넌트를 import 하지 않는다: {offenders}"


# ── 규칙 7: 모르는 값을 0 이나 오늘로 안 채운다 ───────────────────────
@pytest.mark.parametrize("field", ["size_bytes", "modified_at"])
def test_unknown_values_are_not_filled_in(field: str):
    """0 바이트와 알 수 없다는 것은 다른 사건이고, 채우면 합계가 조용히 틀어진다.

    **저장하는 자리만 본다.** `sum(item.size_bytes or 0 for ...)` 같은 합산은
    정당하다. None 을 0 으로 세는 것이지 0 을 저장하는 것이 아니기 때문이다.
    """
    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if re.search(rf"{field}=0\b", code_without_prose(path))
        or re.search(rf"{field}=datetime\.(now|today)", code_without_prose(path))
    ]

    assert offenders == [], f"{field} 를 0 으로 채우지 않는다: {offenders}"


# ── 선언만 되고 아무도 읽지 않는 설정 ─────────────────────────────────
#: Task 2 가 수집 설정 18개를 미리 선언했다. 배선은 각 담당 Task 가 한다.
#: 배선이 끝나는 순간 목록에서 지운다. 지우지 않으면 `==` 비교가 실패한다.
#:
#: `s3_endpoint` · `s3_access_key` · `s3_secret_key` · `s3_region` 은 여기 없다.
#: 이름에 숫자(`s3`)가 있어서 예전 정규식(`[a-z_]+`)은 이 네 개를 선언으로도
#: 잡지 못했다. Task 4 가 `[a-z0-9_]+` 로 넓히고 `storage.py` 에서 실제로 배선했다.
#: **지금은 비어 있다.** 마지막까지 남아 있던 `orchestrator_pg_dsn` 은 Task 11 의
#: `doctor` 가 읽는다. 값이 있으면 실제로 접속해 보고, 비어 있으면 미설정으로
#: 표시한다. 커넥션 조회 경로를 바꾸는 배선은 여전히 하지 않았지만(설계문서 0002
#: 13장), 이 검사가 묻는 것은 값을 바꾸면 무슨 일이 나는가이고 이제 doctor 의 한
#: 줄이 바뀐다. 조회 경로를 옮기는 것은 오케스트레이터 설계가 나온 뒤다.
PENDING_SETTINGS: dict[str, str] = {}


def test_no_setting_is_declared_and_then_ignored():
    """**선언했는데 아무도 안 읽는 설정은 거짓말이다.**

    `.env` 에 적혀 있고 문서에 있고 기본값까지 있는데 바꿔도 아무 일이 안 일어난다.
    그것을 발견하는 시점은 대개 왜 설정이 반영되지 않는지 한 시간을 헤맨 뒤다.

    `==` 로 비교하는 이유는, 배선이 끝났는데 목록에서 지우지 않으면 **여기서 실패하기 때문이다.**
    `<=` 였다면 조용히 낡는다.
    """
    config_source = read(SRC / "config.py")
    declared = set(re.findall(r"^    ([a-z0-9_]+):", config_source, re.MULTILINE))
    assert declared, "설정이 하나도 없다"

    elsewhere = "".join(
        code_without_prose(path) for path in python_files() if path.name != "config.py"
    )
    unread = {name for name in declared if name not in elsewhere}

    assert unread == set(PENDING_SETTINGS), (
        f"안 읽히는 설정이 목록과 다르다. 실제={sorted(unread)} "
        f"목록={sorted(PENDING_SETTINGS)}. 배선했으면 목록에서 지우고, "
        f"새로 생겼으면 배선하거나 설정을 지운다"
    )


# ── 규칙 6 (둘째 계층): 자격증명은 config_model 에도 필드 자체가 없다 ────
def test_no_driver_config_model_declares_a_credential():
    """`GET /connection-types` 는 `config_model.model_json_schema()` 를 그대로 내보낸다.

    그래서 config_model 에 자격증명 필드가 하나 생기는 순간 그것이 폼 스키마로,
    응답으로, 브라우저로 나간다. 막는 코드는 어디에도 없다. 지금까지 그것을
    지켜 온 것은 아무도 적지 않는다는 규율뿐이었다. 규율은 잊히지만 이 검사는 잊지 않는다.

    자격증명은 `secret` 컬럼에 따로 산다 (spec 8장).
    """
    from src.drivers.registry import REGISTRY

    assert REGISTRY, "드라이버가 하나도 없다"

    forbidden = {
        "secret",
        "password",
        "passwd",
        "pwd",
        "token",
        "api_key",
        "apikey",
        "private_key",
        "credential",
    }
    for connection_type, driver in REGISTRY.items():
        leaked = set(driver.config_model.model_fields) & forbidden
        assert not leaked, (
            f"{connection_type}: 자격증명은 config 가 아니라 secret 에 산다. "
            f"이 필드는 폼 스키마로 그대로 나간다: {sorted(leaked)}"
        )


# ── 설계서가 유형별 config 필드를 안다 ────────────────────────────────
def test_every_driver_config_field_is_documented_by_type():
    """`config` 는 유형마다 모양이 다른데, 설계서에 그 내용이 없으면 스키마를
    보는 사람이 무엇이 들어가는지 알 수 없다.

    타입·설명까지 대조하면 서식 차이로 깨지므로 **필드 이름만** 본다.
    각 유형의 표를 따로 떼어서 보는 이유는, 통째로 비교하면 다른 유형의
    표에 우연히 같은 이름이 있어도 통과해 버리기 때문이다.
    """
    from src.drivers.registry import REGISTRY

    assert REGISTRY, "드라이버가 하나도 없다"

    design_text = (
        Path(__file__).resolve().parents[2] / "docs" / "design" / "0001-connection-management.md"
    ).read_text(encoding="utf-8")

    for connection_type, driver in REGISTRY.items():
        heading = re.search(
            rf"#### `{connection_type}`.*?\n(.*?)(?=\n#### |\n### )", design_text, re.DOTALL
        )
        assert heading, f"{connection_type}: 설계서에 유형별 config 표가 없다 (§9)"
        section = heading.group(1)

        missing = [
            field for field in driver.config_model.model_fields if f"`{field}`" not in section
        ]
        assert not missing, (
            f"{connection_type}: 설계서 표에 없는 config 필드다: {missing}. "
            f"§9 의 유형별 config 필드 표에 추가한다"
        )


# ── connection-types 라우트는 저장소를 만지지 않는다 ──────────────────
def test_the_connection_types_route_never_touches_storage():
    """**유형 목록은 지금 이 서버가 무엇을 아는가에 대한 답이라 저장소에 물을 것이 없다.**

    레지스트리를 그대로 내보내는 라우트라서, DB 가 죽어도 화면의 등록 폼은 떠야 한다.
    예전에는 테스트가 `app.state.pool = None` 로 이것을 런타임에 증명했는데,
    그 방식은 운영 코드에 풀이 None 일 수 있다는 잘못된 전제를 심었다
    (`create_pool` 은 풀을 반환하거나 예외를 내며 None 을 반환하지 않는다).

    **읽어서 아는 것을 실행해서 증명하지 않는다.**
    """
    source = code_without_prose(SRC / "api" / "connection_types.py")

    for forbidden in ("pool", "Depends", "repositories", "app.state"):
        assert forbidden not in source, (
            f"connection-types 라우트가 {forbidden!r} 을 만진다. 이 라우트는 레지스트리만 읽는다"
        )


# ── 설계서에 DDL 블록이 있는지 확인한다 ───────────────────────────────
def test_the_design_document_has_a_ddl_block():
    """**여기서는 있는지만 봅니다. 맞는지는 통합 테스트가 봅니다.**

    설계서의 DDL 을 실제 스키마와 대조하는 것은
    `tests/integration/test_migrate.py::test_the_design_document_matches_the_real_schema`
    입니다. 진짜 Postgres 에 마이그레이션을 돌리고 `information_schema` 를 읽습니다.

    전에는 이 자리에서 마이그레이션 파일의 `CREATE TABLE` 과 글자 그대로 비교했습니다.
    그래서 `ALTER` 로 바뀐 것을 못 봤습니다. `encrypted_secret` 은 `005` 에서 지워지고
    `secret` 이 생겼는데, 검사는 지워진 컬럼이 있다고 믿으면서 초록이었습니다.

    그 검사를 옮기면 인프라 없는 환경에서는 skip 됩니다. 그때 **설계서에서 DDL 이
    통째로 사라져도 아무 소리가 안 납니다.** 비교할 대상이 없으면 대조 검사는 할 일이
    없어질 뿐 실패하지 않기 때문입니다. 그 구멍을 여기서 막습니다.
    """
    design_dir = Path(__file__).resolve().parents[2] / "docs" / "design"
    tables: list[str] = []
    for path in sorted(design_dir.glob("*.md")):
        tables += re.findall(
            r"CREATE TABLE (?:IF NOT EXISTS )?ardp\.(\w+)", path.read_text(encoding="utf-8")
        )

    assert tables, "설계서에 DDL 블록이 없다. 통합 테스트가 대조할 대상을 잃는다"
    assert set(tables) >= {
        "con_connections",
        "con_scans",
        "con_scan_items",
        "con_collect_runs",
    }, f"설계서 DDL 에 핵심 테이블이 빠졌다: {sorted(tables)}"


# ── 문체: 읽는 사람은 한국 개발자다 ──────────────────────────────────
#: 번역투 강조 기호. 국내 개발 문서에서 쓰지 않는다.
FOREIGN_QUOTES = "«»「」"

#: 검사에서 영구히 제외하는 파일이다. 자기가 금지한 문자를 본문에 담아야 한다.
#:   CLAUDE.md      금지 기호를 예시로 적는다
#:   test_rules.py  그 기호를 FOREIGN_QUOTES 상수로 정의한다
PROSE_EXEMPT = frozenset(
    {
        "CLAUDE.md",
        "tests/architecture/test_rules.py",
    }
)


def _prose_files() -> list[Path]:
    """저장소의 한국어 산문이 들어 있는 파일 전부. 생성물과 가상환경은 뺀다."""
    root = SRC.parent
    found = []
    for path in sorted(root.rglob("*")):
        if path.suffix not in {".py", ".md"} or not path.is_file():
            continue
        if {".venv", "__pycache__", ".git"} & set(path.parts):
            continue
        found.append(path)
    return found


#: 마크다운의 펜스 코드 블록과 백틱 구간.
_FENCED_BLOCK = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")


def prose_of(path: Path) -> str:
    """파일에서 산문만 남긴다. 코드는 이 규칙의 대상이 아니다.

    마크다운 문서는 두 가지를 함께 담는다. 하나는 사람이 읽는 산문이고 다른
    하나는 인용한 코드다. 계획 문서에는 그때 작성한 소스가 코드 블록으로
    그대로 들어 있고, 규칙 자체를 적은 줄은 금지 기호를 백틱 안에 예시로
    담는다. 둘 다 고치면 안 되는 것이다. 앞의 것은 기록이 사실과 달라지고,
    뒤의 것은 규칙을 설명할 방법이 없어진다.

    파이썬 파일은 그대로 본다. 거기서는 주석과 docstring 이 곧 산문이다.
    """
    text = read(path)
    if path.suffix != ".md":
        return text
    return _INLINE_CODE.sub("", _FENCED_BLOCK.sub("", text))


def _route_docstrings() -> list[tuple[str, str, str]]:
    """`@router.get` 류가 붙은 함수의 docstring 만 모은다.

    FastAPI 가 이것을 OpenAPI `description` 으로 넣는다. 예외 처리기나 의존성
    함수의 docstring 은 밖으로 안 나가므로 대상이 아니다.
    """
    found = []
    for path in sorted((SRC / "api").glob("*.py")):
        for node in ast.walk(ast.parse(read(path))):
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            on_a_route = any(
                isinstance(d, ast.Call)
                and isinstance(d.func, ast.Attribute)
                and isinstance(d.func.value, ast.Name)
                and d.func.value.id == "router"
                for d in node.decorator_list
            )
            doc = ast.get_docstring(node)
            if on_a_route and doc:
                found.append((path.name, node.name, doc))
    return found


def test_user_facing_prose_reads_like_korean():
    """**영어 원문을 번역한 듯한 문장을 밖으로 내보내지 않는다.**

    다른 개발자가 봐도 어색하지 않은 문장이어야 한다는 것이 이 저장소의 요구다
    (`CLAUDE.md` 참고). 문장 구조와 용어는 기계가 못 보지만, 번역투에서 딸려
    오는 강조 기호는 정확히 잡을 수 있다.

    사람이 매번 기억해야 하는 규칙은 잊힌다. 실제로 이 규칙을 정한 직후에
    같은 기호가 다시 들어온 적이 있다.
    """
    root = SRC.parent
    offenders = []
    checked = 0

    for path in _prose_files():
        name = path.relative_to(root).as_posix()
        if name in PROSE_EXEMPT:
            continue
        checked += 1
        hits = sorted({c for c in FOREIGN_QUOTES if c in prose_of(path)})
        if hits:
            offenders.append(f"{name}: {hits}")

    assert checked > 10, f"볼 파일이 {checked}개뿐이다. 검사가 헛돌고 있다"
    assert offenders == [], (
        f"번역투 강조 기호가 남아 있다: {offenders}. "
        f"백틱이나 평문으로 바꾼다 (CLAUDE.md 문서와 주석을 쓸 때)"
    )


def test_there_are_route_docstrings_to_check():
    """빈 집합 위에서 통과하지 않게 한다. 라우트를 못 찾으면 위 검사는 무의미하다."""
    assert len(_route_docstrings()) >= 10
