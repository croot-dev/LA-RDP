"""GD LanceDB 표 조회 라우트. 전체는 `/gd_tables`, 그룹별은 `gd_groups` 의 하위 리소스."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from ..settings import GovernanceSettings

router = APIRouter(prefix="/gd_tables", tags=["gd_tables"])

#: GDB 가 쓰는 Lance 표. S3 경로에 따라 `list_tables()` 가 빈 목록을 돌려주므로
#: 이름으로 직접 열어 확인 필요.
GD_TABLES = ("domain_knowledge", "domain_term", "knowledge_source", "term_source")

#: 표마다 ID 검색에 쓰는 컬럼.
_ID_COLUMN = {
    "domain_knowledge": "knowledge_id",
    "domain_term": "term_id",
    "knowledge_source": "knowledge_id",
    "term_source": "term_id",
}

#: 표마다 내용 검색에 쓰는 컬럼. 해시 · ETag 같은 컬럼까지 훑지 않도록 한정.
_TEXT_COLUMNS = {
    "domain_knowledge": ("content",),
    "domain_term": ("term", "definition", "aliases"),
    "knowledge_source": ("document", "quote"),
    "term_source": ("document", "record"),
}

#: ID 검색어 형식. 조건식에 그대로 이어 붙이므로 영숫자 · `_` · `-` 만 허용.
ID_PATTERN = r"^[A-Za-z0-9_-]+$"


def _vector_or_binary(field_type) -> bool:
    """표 미리보기에 부적합한 타입 여부.

    숫자 list(임베딩)와 binary 만 해당하고 문자열 list 는 제외.
    """
    name = str(field_type)
    if name.startswith(("binary", "large_binary")):
        return True
    if name.startswith(("fixed_size_list", "list", "large_list")):
        value_type = str(getattr(field_type, "value_type", ""))
        return value_type.startswith(("float", "double", "halffloat", "int", "uint"))
    return False


def database():
    """`ARDP_DCE_GOVERNANCE_PATH` 의 LanceDB 연결.

    Raises:
        HTTPException: 경로 미설정(503).
    """
    import lancedb

    settings = GovernanceSettings()
    if not settings.dce_governance_path:
        raise HTTPException(503, "ARDP_DCE_GOVERNANCE_PATH is not configured")
    options = {
        "aws_access_key_id": settings.s3_access_key,
        "aws_secret_access_key": settings.s3_secret_key,
        "aws_region": settings.s3_region,
    }
    if settings.s3_endpoint:
        options["aws_endpoint"] = settings.s3_endpoint
        if settings.s3_endpoint.startswith("http://"):
            options["aws_allow_http"] = "true"
    return lancedb.connect(settings.dce_governance_path, storage_options=options)


def lance_tables(db) -> list[str]:
    """저장소에 있는 Lance 표 이름. 목록 조회 결과에 `GD_TABLES` 중 열리는 표를 더한 것."""
    listed = db.list_tables()
    names = set(getattr(listed, "tables", listed) or [])
    for name in GD_TABLES:
        if name in names:
            continue
        try:
            db.open_table(name)
        except Exception:  # noqa: S112 — 없는 표는 건너뜀
            continue
        names.add(name)
    return sorted(names)


def _text_filter(table, columns: list[str], keyword: str) -> str:
    """`columns` 중 하나라도 `keyword` 를 포함하는 조건. 대소문자 무시.

    문자열 list 컬럼(`aliases`)은 원소를 이어 붙여 찾는다. 작은따옴표는 두 번 써서
    문자열 밖으로 나가지 못하게 하고, LIKE 와일드카드(`%` · `_`)와 `\\` 는
    글자 그대로 찾도록 이스케이프한다.
    """
    escaped = (
        keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("'", "''")
    )
    targets = [
        f"array_to_string({column}, ' ')"
        if str(table.schema.field(column).type).startswith(("list", "large_list"))
        else column
        for column in columns
    ]
    return "(" + " OR ".join(f"{target} ILIKE '%{escaped}%'" for target in targets) + ")"


def table_rows(
    name: str,
    offset: int,
    limit: int,
    id: str | None = None,
    job_id: UUID | None = None,
    q: str | None = None,
) -> dict:
    """Lance 표 한 쪽. 임베딩 · binary 컬럼은 제외.

    Args:
        name: 표 이름.
        offset: 건너뛸 행 수.
        limit: 쪽 크기.
        id: ID 컬럼 앞부분 검색어. `ID_PATTERN` 으로 검증된 값만 전달.
        job_id: 지정 시 그 GD 그룹(GDB 빌드)의 행만.
        q: 내용 검색어. `_TEXT_COLUMNS` 의 컬럼을 표 전체에서 찾는다.

    Raises:
        HTTPException: 표 없음(404), ID · 내용 검색 미지원 표(400), `job_id` 컬럼 없음(409),
            저장소 읽기 실패(502).
    """
    try:
        db = database()
        if name not in lance_tables(db):
            raise HTTPException(404, "Lance 테이블을 찾을 수 없습니다")
        table = db.open_table(name)
        columns = [
            field.name
            for field in table.schema
            if field.name.lower() not in {"vector", "embedding", "embeddings"}
            and not _vector_or_binary(field.type)
        ]
        id_column = _ID_COLUMN.get(name)
        if id and (not id_column or id_column not in table.schema.names):
            raise HTTPException(400, "이 테이블에서는 ID 검색을 지원하지 않습니다")
        # 표에 없는 컬럼은 제외. 하나도 없으면 미지원.
        text_columns = [
            column for column in _TEXT_COLUMNS.get(name, ()) if column in table.schema.names
        ]
        if q and not text_columns:
            raise HTTPException(400, "이 테이블에서는 내용 검색을 지원하지 않습니다")
        if job_id and "job_id" not in table.schema.names:
            raise HTTPException(
                409, f"{name} 표에 job_id 컬럼이 없어 지식 그룹별로 조회할 수 없습니다"
            )
        # id 는 패턴으로 검증된 영숫자, job_id 는 UUID 라 이어 붙여도 주입 경로 없음.
        filters = [
            f"{id_column} LIKE '{id}%'" if id else "",
            f"job_id = '{job_id.hex}'" if job_id else "",
            _text_filter(table, text_columns, q) if q else "",
        ]
        condition = " AND ".join(part for part in filters if part) or None
        query = table.search()
        if condition:
            query = query.where(condition)
        query = query.select(columns).limit(limit).offset(offset)
        return {
            "table": name,
            "columns": columns,
            "rows": query.to_list(),
            "total": table.count_rows(condition),
            "offset": offset,
            "limit": limit,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "Lance 테이블을 읽을 수 없습니다") from exc


@router.get("")
def list_tables():
    """GD LanceDB 의 표 이름과 저장 경로를 반환합니다."""
    try:
        db = database()
        return {"path": GovernanceSettings().dce_governance_path, "tables": lance_tables(db)}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "Lance 저장소를 읽을 수 없습니다") from exc


@router.get("/{name}")
def rows(
    name: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    id: str | None = Query(None, min_length=1, max_length=128, pattern=ID_PATTERN),
    q: str | None = Query(None, min_length=1, max_length=200),
):
    """모든 GD 그룹을 합친 Lance 표의 행을 쪽 단위로 반환합니다.

    `q` 는 표마다 정한 내용 컬럼을 표 전체에서 찾습니다(대소문자 무시).
    그룹 하나의 행은 `GET /gd_groups/{id}/tables/{name}` 으로 조회합니다.
    """
    return table_rows(name, offset, limit, id, q=q)
