"""GD 그룹 수명주기 라우트(`/gd_groups`)와 GDB 상태 확인 작업(`monitor`).

설계 정본은 `docs/design/governance-data-structure.md`.

GDB `job_id` 는 32자 hex 문자열이고 GDB 는 문자열 그대로 비교. DB 에는 UUID 로
저장하지만 GDB · Lance · 화면 · handler 와는 모두 `UUID.hex` 형식으로 주고받음.
대시 포함 형식을 보내면 GDB 가 `job_not_found` 로 응답하기 때문.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
import warnings
from datetime import UTC, timedelta
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from ..db import reading, writing
from ..settings import GovernanceSettings
from ..storage import create_s3_client, split
from .gd_tables import ID_PATTERN, database, lance_tables, table_rows
from .health import COMPONENT

router = APIRouter(prefix="/gd_groups", tags=["gd_groups"])
log = logging.getLogger(COMPONENT)

_FIELDS = (
    "id, gdb_job_id, name, status, input_uri, report_uri, status_msg,"
    " created_at, updated_at, deleted_at, last_status_checked_at"
)
#: `list_groups` 의 `status` 필터 허용값.
_STATUSES = {"CREATING", "CANCELLING", "READY", "FAILED", "DELETING", "DELETED"}

#: GDB 가 아직 빌드 중인 상태. 생성 슬롯을 점유하고 Lance 에 쓸 수 있음.
_BUILDING = ("CREATING", "CANCELLING")

#: GDB 상태 → GD 그룹 상태. 목록에 없는 값(`accepted` · `running`)은 현재 상태 유지.
#: 취소 요청 직후 GDB 가 잠시 `running` 으로 답해도 `CANCELLING` 이 `CREATING` 으로 돌아가지 않음.
_GDB_STATUS = {
    "completed": "READY",
    "failed": "FAILED",
    "cancelling": "CANCELLING",
    "cancelled": "FAILED",
}


def upload_rules(settings: GovernanceSettings) -> dict:
    """업로드 허용 확장자와 파일당 최대 크기. 화면도 `GET /gd_groups/upload_rules` 로 받음."""
    suffixes = [
        s if s.startswith(".") else f".{s}"
        for s in (part.strip().lower() for part in settings.gd_upload_suffixes.split(","))
        if s
    ]
    return {"suffixes": suffixes, "max_file_bytes": settings.gd_upload_max_mb * 1024 * 1024}


class CreateGroup(BaseModel):
    """GD 그룹 생성 요청."""

    name: str = Field(min_length=1, max_length=200)


def _out(row: dict) -> dict:
    """응답용 행. `gdb_job_id` 를 GDB 형식(hex)으로 변환."""
    job_id = row.get("gdb_job_id")
    return {**row, "gdb_job_id": job_id.hex if isinstance(job_id, UUID) else job_id}


def _message(exc: Exception) -> str:
    """`status_msg` 에 남길 오류 문구."""
    if isinstance(exc, HTTPException):
        detail = exc.detail
        return detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)
    return str(exc) or type(exc).__name__


def _row(request: Request, group_id: int) -> dict:
    """그룹 한 행. 없으면 404."""
    with reading(request.app.state.pool) as conn:
        row = conn.execute(
            f"SELECT {_FIELDS} FROM ardp.gov_gd_group WHERE id = %s", (group_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(404, "GD 그룹을 찾을 수 없습니다")
    return row


def _set_status(pool, group_id: int, status: str, message: str | None) -> None:
    """상태와 `status_msg` 기록. `message` 가 `None` 이면 기존 문구 유지."""
    with writing(pool) as conn:
        conn.execute(
            "UPDATE ardp.gov_gd_group SET status = %s, status_msg = COALESCE(%s, status_msg),"
            " updated_at = now() WHERE id = %s",
            (status, message, group_id),
        )


def _location(input_uri: str) -> tuple[str, str]:
    """`input_uri` → `(버킷, 키 접두사)`. 접두사 끝은 `/`.

    버킷은 설정이 아니라 URI 에서 읽음. `ARDP_S3_BUCKET` 을 바꿔도 이미 만든 그룹은
    만들 때의 버킷을 계속 가리키기 때문.
    """
    return split(input_uri.rstrip("/") + "/")


def _input_exists(input_uri: str) -> bool:
    """`input_uri` 밑에 업로드 파일이 하나라도 있는지 확인."""
    bucket, prefix = _location(input_uri)
    client = create_s3_client(GovernanceSettings())
    listed = client.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=1)
    return bool(listed.get("Contents"))


def _uploading(request: Request, group_id: int) -> dict:
    """파일을 받을 수 있는 그룹. 빌드를 요청하기 전의 `CREATING` 만 해당.

    Raises:
        HTTPException: 그룹이 없음(404), 업로드 단계가 아님(409).
    """
    row = _row(request, group_id)
    if row["status"] != "CREATING" or row["gdb_job_id"]:
        raise HTTPException(409, "파일을 올릴 수 있는 상태가 아닙니다")
    return row


def _touch(pool, group_id: int) -> None:
    """업로드 진행 표시. 상태 확인 작업이 진행 중인 업로드를 응답 유실로 오판하지 않게 함."""
    with writing(pool) as conn:
        conn.execute("UPDATE ardp.gov_gd_group SET updated_at = now() WHERE id = %s", (group_id,))


async def _gdb(method: str, path: str, **kwargs: Any) -> dict:
    """GDB 호출 후 JSON 본문 반환. 본문 `code` 판정은 호출부 담당.

    Raises:
        HTTPException: 주소 미설정(503), 연결 실패 · JSON 아닌 응답 · `code` 없는
            HTTP 오류 응답(502).
    """
    settings = GovernanceSettings()
    if not settings.gd_url:
        raise HTTPException(503, "ARDP_GD_URL 이 설정되지 않았습니다")
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.request(
                method, f"{settings.gd_url.rstrip('/')}/{path}", **kwargs
            )
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "GDB 에 연결할 수 없습니다") from exc
    if not isinstance(body, dict):
        raise HTTPException(502, "GDB 응답 형식이 잘못되었습니다")
    if response.is_error and body.get("code") in (None, "success"):
        raise HTTPException(502, f"GDB 가 {response.status_code} 로 응답했습니다")
    return body


def _gdb_data(body: dict) -> dict:
    """GDB 응답의 `data`. `code` 가 성공이 아니면 502."""
    if body.get("code") not in (None, "success"):
        raise HTTPException(502, body.get("message") or f"GDB 요청 실패 ({body.get('code')})")
    return body.get("data") or {}


async def _start(request: Request, group_id: int, input_uri: str) -> dict:
    """GDB 빌드 요청 후 `gdb_job_id` 저장. 실패하면 `FAILED` 로 기록하고 예외 전파."""
    pool = request.app.state.pool
    settings = GovernanceSettings()
    try:
        data = _gdb_data(
            await _gdb(
                "POST",
                "v1/knowledge_build/execute",
                json={
                    "input_uri": input_uri,
                    "output_uri": settings.dce_governance_path,
                    "mode": "upsert",
                    "thinking": True,
                    "embedding_model": settings.dce_llm_embedding_model or None,
                },
            )
        )
        try:
            job_id = UUID(str(data.get("job_id")))
        except ValueError as exc:
            raise HTTPException(502, "GDB job_id 가 UUID 형식이 아닙니다") from exc
    except Exception as exc:
        _set_status(pool, group_id, "FAILED", _message(exc))
        raise
    with writing(pool) as conn:
        conn.execute(
            "UPDATE ardp.gov_gd_group SET gdb_job_id = %s, updated_at = now() WHERE id = %s",
            (job_id, group_id),
        )
    return _out(_row(request, group_id))


def _delete_lance_rows(job_id: UUID) -> None:
    """GD LanceDB 의 각 표에서 `job_id` 행 삭제.

    `job_id` 컬럼이 없는 표가 하나라도 있으면 아무것도 지우지 않고 실패. 그 표에서
    이 그룹의 행을 가려낼 수 없어 일부만 지운 상태가 되기 때문.

    Raises:
        RuntimeError: `job_id` 컬럼이 없는 표가 있음.
    """
    db = database()
    tables = [db.open_table(name) for name in lance_tables(db)]
    missing = [table.name for table in tables if "job_id" not in table.schema.names]
    if missing:
        raise RuntimeError(
            f"Lance 표에 job_id 컬럼이 없어 GD 그룹의 행을 구분할 수 없습니다: {', '.join(missing)}"
        )
    for table in tables:
        table.delete(f"job_id = '{job_id.hex}'")
    for table in tables:
        _purge(table)


def _refuse_while_building(pool) -> None:
    """생성 · 취소 중인 그룹이 있으면 거절. Lance 정리가 GDB 빌드의 쓰기를 깨기 때문.

    Raises:
        HTTPException: 생성 · 취소 중인 그룹이 있음(409).
    """
    with reading(pool) as conn:
        building = conn.execute(
            "SELECT 1 FROM ardp.gov_gd_group WHERE status = ANY(%s) LIMIT 1", (list(_BUILDING),)
        ).fetchone()
    if building:
        raise HTTPException(409, "생성 중인 지식 그룹이 있어 끝난 뒤에 다시 시도해 주세요")


def _purge(table) -> None:
    """compaction 후 최신 버전만 남기고 이전 버전의 파일 삭제.

    `delete` 는 삭제 표시만 남기고 이전 버전이 파일을 계속 참조하므로, 이 단계를 거쳐야
    용량이 줄어듦. 이전 버전을 보존하지 않으므로 그 시점에 이전 버전을 읽는 중인 의미 분석이나
    쓰는 중인 GDB 빌드는 실패할 수 있음. 삭제는 이미 커밋됐으므로 실패해도 로그만 남김.
    """
    try:
        with warnings.catch_warnings():
            # cleanup_older_than=0 경고. 보존하지 않는 것이 의도.
            warnings.simplefilter("ignore", UserWarning)
            table.optimize(cleanup_older_than=timedelta(0))
    except Exception:
        log.exception("GD Lance 표 %s 정리 실패 — 삭제는 반영됨, 용량은 회수되지 않음", table.name)


async def _referencing_jobs(job_id: UUID) -> list:
    """이 그룹을 `gd_job_ids` 로 참조하는 작업 목록.

    handler(`GET /gd_groups/{id}/jobs`)가 작업 상태와 무관하게 응답(설계 §6).
    주소는 `ARDP_HANDLER_CALLBACK_URL`.

    Raises:
        RuntimeError: handler 주소 미설정.
        httpx.HTTPError: 연결 실패 또는 오류 응답.
        ValueError: 응답에 `jobs` 목록이 없을 때.
    """
    settings = GovernanceSettings()
    if not settings.handler_callback_url:
        raise RuntimeError("ARDP_HANDLER_CALLBACK_URL 이 설정되지 않았습니다")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            f"{settings.handler_callback_url.rstrip('/')}/gd_groups/{job_id.hex}/jobs"
        )
    response.raise_for_status()
    jobs = response.json().get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("handler 응답에 jobs 목록이 없습니다")
    return jobs


@router.post("", status_code=201)
def create_group(body: CreateGroup, request: Request):
    """GD 그룹을 만들고 업로드 위치를 정합니다.

    `input_uri` 는 `s3://{ARDP_S3_BUCKET}/{ARDP_GD_UPLOAD_ROOT}/{yyyyMMddHHmmss}_{id}`
    입니다. 이어서 `POST /gd_groups/{id}/files` 로 파일을 올리고 `POST /gd_groups/{id}/start`
    로 빌드를 시작합니다. 생성 중인 그룹이 있으면 409 입니다.
    """
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "지식 그룹 이름을 입력해 주세요")
    settings = GovernanceSettings()
    root = f"s3://{settings.s3_bucket}/{settings.gd_upload_root.strip('/')}"
    try:
        with writing(request.app.state.pool) as conn:
            # `input_uri` 는 id 가 있어야 정해지므로 임시값으로 넣고 같은 트랜잭션에서 교체.
            row = conn.execute(
                "INSERT INTO ardp.gov_gd_group (name, status, input_uri)"
                " VALUES (%s, 'CREATING', gen_random_uuid()::text) RETURNING id, created_at",
                (name,),
            ).fetchone()
            stamp = row["created_at"].astimezone(UTC).strftime("%Y%m%d%H%M%S")
            conn.execute(
                "UPDATE ardp.gov_gd_group SET input_uri = %s WHERE id = %s",
                (f"{root}/{stamp}_{row['id']}", row["id"]),
            )
    except UniqueViolation as exc:
        raise HTTPException(409, "생성 중인 지식 그룹이 있습니다") from exc
    return _out(_row(request, row["id"]))


@router.get("/upload_rules")
def get_upload_rules():
    """업로드 허용 확장자(`.md` 형식)와 파일당 최대 크기(바이트)를 반환합니다."""
    return upload_rules(GovernanceSettings())


@router.post("/{group_id}/files")
async def upload_file(
    group_id: int,
    request: Request,
    filename: str = Query(..., min_length=1, max_length=255),
):
    """요청 본문을 파일 하나로 그룹의 `input_uri` 밑에 저장합니다.

    빌드를 시작하기 전의 `CREATING` 그룹만 받습니다. 같은 이름이 이미 있으면 409,
    허용 확장자가 아니거나 비어 있으면 400, 최대 크기를 넘으면 413 입니다. 허용 확장자와
    최대 크기는 `GET /gd_groups/upload_rules` 로 조회합니다.
    """
    settings = GovernanceSettings()
    rules = upload_rules(settings)
    if "/" in filename or "\\" in filename or filename in {".", ".."}:
        raise HTTPException(400, "잘못된 파일 이름입니다")
    if not filename.lower().endswith(tuple(rules["suffixes"])):
        names = " · ".join(s.lstrip(".").upper() for s in rules["suffixes"])
        raise HTTPException(400, f"{names} 파일만 올릴 수 있습니다")
    pool = request.app.state.pool
    row = _uploading(request, group_id)
    _touch(pool, group_id)
    bucket, prefix = _location(row["input_uri"])
    key = prefix + filename
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as file:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > rules["max_file_bytes"]:
                raise HTTPException(413, f"파일당 최대 {settings.gd_upload_max_mb} MB 입니다")
            file.write(chunk)
        if not size:
            raise HTTPException(400, "빈 파일은 올릴 수 없습니다")
        file.seek(0)

        def store() -> None:
            client = create_s3_client(settings)
            listed = client.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=10)
            if any(item["Key"] == key for item in listed.get("Contents", [])):
                raise FileExistsError(filename)
            client.upload_fileobj(file, bucket, key)

        try:
            await run_in_threadpool(store)
        except FileExistsError as exc:
            raise HTTPException(409, "같은 이름의 파일이 이미 있습니다") from exc
        except Exception as exc:
            raise HTTPException(502, "S3 업로드에 실패했습니다") from exc
    _touch(pool, group_id)
    return {"filename": filename, "size": size}


def _list_files(input_uri: str) -> list[dict]:
    """`input_uri` 밑 업로드 파일 목록. 이름 순."""
    bucket, prefix = _location(input_uri)
    client = create_s3_client(GovernanceSettings())
    files = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            files.append(
                {
                    "name": item["Key"].removeprefix(prefix),
                    "size": item["Size"],
                    "uploaded_at": item["LastModified"],
                }
            )
    return sorted(files, key=lambda file: file["name"])


@router.get("/{group_id}/files")
async def list_group_files(group_id: int, request: Request):
    """그룹의 `input_uri` 밑에 올린 문서 목록을 이름 순으로 반환합니다.

    `name` 은 `input_uri` 기준 상대 키로, `report.json` 의 문서 `name` 과 같습니다.
    S3 를 읽지 못하면 502 입니다.
    """
    row = _row(request, group_id)
    try:
        files = await run_in_threadpool(_list_files, row["input_uri"])
    except Exception as exc:
        raise HTTPException(502, "업로드 문서 목록을 읽을 수 없습니다") from exc
    return {"files": files}


@router.post("/{group_id}/start")
async def start_group(group_id: int, request: Request):
    """올린 파일로 GDB 빌드를 요청합니다.

    파일이 없거나 이미 빌드를 요청했으면 409 입니다. GDB 요청이 실패하면 그룹은
    `FAILED` 로 남고 502 를 반환합니다.
    """
    row = _uploading(request, group_id)
    if not await run_in_threadpool(_input_exists, row["input_uri"]):
        raise HTTPException(409, "업로드 파일이 없습니다")
    return await _start(request, group_id, row["input_uri"])


@router.get("")
def list_groups(request: Request, status: str | None = None):
    """GD 그룹 목록을 최근 생성 순으로 반환합니다.

    `status` 미지정 시 `DELETED` 를 제외합니다. 작업 옵션은 `status=READY` 로 조회합니다.
    """
    if status and status not in _STATUSES:
        raise HTTPException(400, "잘못된 status")
    where = "status = %s" if status else "status <> 'DELETED'"
    with reading(request.app.state.pool) as conn:
        rows = conn.execute(
            f"SELECT {_FIELDS} FROM ardp.gov_gd_group WHERE {where} ORDER BY created_at DESC",
            (status,) if status else (),
        ).fetchall()
    return {"groups": [_out(row) for row in rows]}


@router.get("/{group_id}")
def get_group(group_id: int, request: Request):
    """GD 그룹의 저장된 상태를 반환합니다. GDB 를 직접 조회하지 않습니다."""
    return _out(_row(request, group_id))


@router.get("/{group_id}/tables/{name}")
def group_rows(
    group_id: int,
    name: str,
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    id: str | None = Query(None, min_length=1, max_length=128, pattern=ID_PATTERN),
    q: str | None = Query(None, min_length=1, max_length=200),
):
    """이 GD 그룹(GDB 빌드 `job_id`)이 만든 Lance 표의 행을 쪽 단위로 반환합니다.

    빌드를 시작하지 않아 `job_id` 가 없거나, 표에 `job_id` 컬럼이 없으면 409 입니다.
    표 이름은 `GET /gd_tables` 로 조회합니다.
    """
    job_id = _row(request, group_id)["gdb_job_id"]
    if not job_id:
        raise HTTPException(409, "빌드가 시작되지 않아 이 그룹에 속한 행이 없습니다")
    return table_rows(name, offset, limit, id, job_id, q)


@router.get("/{group_id}/report")
def get_report(group_id: int, request: Request):
    """GDB 가 남긴 `report.json` 내용을 반환합니다.

    `report_uri` 가 아직 없으면 404 입니다. 경로는 GDB 상태 응답의 값을 그대로 씁니다.
    """
    uri = _row(request, group_id)["report_uri"]
    if not uri:
        raise HTTPException(404, "생성 결과가 없습니다")
    match = re.fullmatch(r"s3://([^/]+)/(.+)", uri)
    if not match:
        raise HTTPException(502, "잘못된 report_uri")
    try:
        client = create_s3_client(GovernanceSettings())
        data = client.get_object(Bucket=match.group(1), Key=match.group(2))["Body"].read()
        return json.loads(data)
    except Exception as exc:
        raise HTTPException(502, "생성 결과를 읽을 수 없습니다") from exc


@router.post("/{group_id}/cancel", status_code=202)
async def cancel_group(group_id: int, request: Request):
    """생성 중인 GD 그룹의 GDB 빌드 취소를 요청합니다.

    `CREATING` 이고 `gdb_job_id` 가 있을 때만 가능하며, 아니면 409 입니다. GDB 가 요청을
    받으면 `CANCELLING` 이 되고, GDB 가 `cancelled` 를 알리면 `FAILED` 가 됩니다. 그 사이
    빌드가 먼저 끝나면 `READY` 입니다. `CANCELLING` 동안에도 생성 슬롯은 점유합니다.
    """
    row = _row(request, group_id)
    if row["status"] != "CREATING" or not row["gdb_job_id"]:
        raise HTTPException(409, "취소 가능한 생성 작업이 없습니다")
    _gdb_data(
        await _gdb("POST", "v1/knowledge_build/cancel", json={"job_id": row["gdb_job_id"].hex})
    )
    with writing(request.app.state.pool) as conn:
        # 그 사이 상태 확인이 READY · FAILED 로 바꿨으면 그대로 둔다.
        conn.execute(
            "UPDATE ardp.gov_gd_group SET status = 'CANCELLING', updated_at = now()"
            " WHERE id = %s AND gdb_job_id = %s AND status = 'CREATING'",
            (group_id, row["gdb_job_id"]),
        )
    return _out(_row(request, group_id))


@router.post("/{group_id}/rebuild")
async def rebuild_group(group_id: int, request: Request):
    """`FAILED` 그룹을 기존 업로드 파일로 다시 생성합니다.

    이전 빌드의 Lance 행을 먼저 지웁니다. 지우지 못하면 `FAILED` 로 남고 502 입니다.
    다른 그룹이 생성 중이면 409 입니다.
    """
    pool = request.app.state.pool
    row = _row(request, group_id)
    if row["status"] != "FAILED":
        raise HTTPException(409, "FAILED 그룹만 재생성할 수 있습니다")
    _refuse_while_building(pool)
    if not await run_in_threadpool(_input_exists, row["input_uri"]):
        raise HTTPException(409, "업로드 파일이 없어 재생성할 수 없습니다")
    if row["gdb_job_id"]:
        try:
            await run_in_threadpool(_delete_lance_rows, row["gdb_job_id"])
        except Exception as exc:
            _set_status(pool, group_id, "FAILED", f"이전 빌드 데이터 삭제 실패: {_message(exc)}")
            raise HTTPException(
                502, "이전 빌드 데이터를 지우지 못해 재생성하지 않았습니다"
            ) from exc
    try:
        with writing(pool) as conn:
            changed = conn.execute(
                "UPDATE ardp.gov_gd_group SET status = 'CREATING', gdb_job_id = NULL,"
                " report_uri = NULL, status_msg = NULL, updated_at = now()"
                " WHERE id = %s AND status = 'FAILED'",
                (group_id,),
            ).rowcount
    except Exception as exc:
        raise HTTPException(409, "다른 GD 그룹을 생성 중입니다") from exc
    if not changed:
        raise HTTPException(409, "GD 그룹 상태가 바뀌었습니다. 다시 조회해 주세요")
    return await _start(request, group_id, row["input_uri"])


@router.delete("/{group_id}")
async def delete_group(group_id: int, request: Request):
    """GD 그룹의 데이터를 삭제합니다.

    `READY` · `FAILED` · `DELETING` 만 가능합니다. 다른 그룹이 생성 중이면 409 입니다.
    이 그룹을 쓰는 작업이 있으면 409 와 함께 `detail.jobs` 로 작업 목록을 반환하고 원래
    상태로 복원합니다. 참조 조회나 Lance 삭제가 실패하면 502 입니다. Lance 삭제 실패 시
    `DELETING` 으로 남으며 다시 요청하면 남은 행을 지웁니다.
    """
    pool = request.app.state.pool
    row = _row(request, group_id)
    previous = row["status"]
    if previous not in {"READY", "FAILED", "DELETING"}:
        raise HTTPException(409, "삭제 가능한 상태가 아닙니다")
    if row["gdb_job_id"]:
        _refuse_while_building(pool)
    with writing(pool) as conn:
        changed = conn.execute(
            "UPDATE ardp.gov_gd_group SET status = 'DELETING', updated_at = now()"
            " WHERE id = %s AND status = %s",
            (group_id, previous),
        ).rowcount
    if not changed:
        raise HTTPException(409, "GD 그룹 상태가 바뀌었습니다. 다시 조회해 주세요")

    job_id = row["gdb_job_id"]
    if job_id:
        # 실패 시 이전 상태로 복원. 삭제 재시도 중이던 행은 부분 삭제 가능성이 있어
        # `DELETING` 그대로 유지(설계 §6).
        try:
            jobs = await _referencing_jobs(job_id)
        except Exception as exc:
            _set_status(pool, group_id, previous, f"참조 작업 조회 실패: {_message(exc)}")
            raise HTTPException(
                502, "이 그룹을 쓰는 작업을 확인하지 못해 삭제하지 않았습니다"
            ) from exc
        if jobs:
            _set_status(pool, group_id, previous, None)
            raise HTTPException(
                409, {"message": "이 GD 그룹을 쓰는 작업이 있어 삭제할 수 없습니다", "jobs": jobs}
            )
        try:
            await run_in_threadpool(_delete_lance_rows, job_id)
        except Exception as exc:
            _set_status(pool, group_id, "DELETING", f"데이터 삭제 실패: {_message(exc)}")
            raise HTTPException(
                502, "GD 데이터를 다 지우지 못했습니다. 다시 시도해 주세요"
            ) from exc

    with writing(pool) as conn:
        conn.execute(
            "UPDATE ardp.gov_gd_group SET status = 'DELETED', deleted_at = now(),"
            " updated_at = now(), status_msg = NULL WHERE id = %s",
            (group_id,),
        )
    return _out(_row(request, group_id))


async def poll_once(pool, orphan_minutes: int) -> None:
    """`CREATING` · `CANCELLING` 행의 GDB 상태를 한 번 확인해 반영.

    업로드가 멈췄거나 GDB 응답이 유실되어 `gdb_job_id` 없이 `orphan_minutes` 가 지난 행은
    `FAILED` 처리. GDB 에 작업 목록 조회가 없어 `input_uri` 로 복구 불가.
    `job_not_found` 는 GDB 재시작으로 작업이 사라진 것이므로 `FAILED`. 그 밖의 조회 오류는
    다음 주기에 재시도.
    """
    with writing(pool) as conn:
        orphans = conn.execute(
            "UPDATE ardp.gov_gd_group SET status = 'FAILED', status_msg = %s, updated_at = now()"
            " WHERE status = 'CREATING' AND gdb_job_id IS NULL"
            " AND updated_at < now() - make_interval(mins => %s::int) RETURNING id",
            ("업로드나 빌드 요청이 끝나지 않았습니다. 재생성하거나 삭제해 주세요", orphan_minutes),
        ).fetchall()
    for orphan in orphans:
        log.warning("GD 그룹 %s: 업로드 · 빌드 요청 미완료로 FAILED 처리", orphan["id"])

    with reading(pool) as conn:
        rows = conn.execute(
            "SELECT id, gdb_job_id, status FROM ardp.gov_gd_group"
            " WHERE status = ANY(%s) AND gdb_job_id IS NOT NULL",
            (list(_BUILDING),),
        ).fetchall()
    for row in rows:
        try:
            body = await _gdb(
                "GET", "v1/knowledge_build/status", params={"job_id": row["gdb_job_id"].hex}
            )
        except HTTPException as exc:
            log.warning("GD 그룹 %s: 상태 조회 실패 — %s", row["id"], exc.detail)
            continue
        code = body.get("code")
        if code == "job_not_found":
            status, report_uri = "FAILED", None
            message = "GDB 에 작업이 없습니다 (GDB 재시작 등). 재생성해 주세요"
        elif code not in (None, "success"):
            log.warning("GD 그룹 %s: 상태 조회 실패 — %s %s", row["id"], code, body.get("message"))
            continue
        else:
            data = body.get("data") or {}
            status = _GDB_STATUS.get(data.get("status"), row["status"])
            report_uri = data.get("report_uri")
            error = data.get("error")
            message = error.get("message") if isinstance(error, dict) else None
        with writing(pool) as conn:
            # 재생성으로 gdb_job_id 가 바뀌었으면 이전 작업의 응답이므로 무시.
            conn.execute(
                "UPDATE ardp.gov_gd_group SET"
                " updated_at = CASE WHEN status <> %s THEN now() ELSE updated_at END,"
                " status = %s, report_uri = COALESCE(%s, report_uri), status_msg = %s,"
                " last_status_checked_at = now()"
                " WHERE id = %s AND gdb_job_id = %s AND status = ANY(%s)",
                (
                    status,
                    status,
                    report_uri,
                    message,
                    row["id"],
                    row["gdb_job_id"],
                    list(_BUILDING),
                ),
            )


async def monitor(app) -> None:
    """서버가 떠 있는 동안 `ARDP_GD_POLL_SECONDS` 마다 `poll_once` 실행. 화면 종료와 무관."""
    settings = GovernanceSettings()
    while True:
        await asyncio.sleep(settings.gd_poll_seconds)
        try:
            await poll_once(app.state.pool, settings.gd_orphan_minutes)
        except Exception:
            log.exception("GD 상태 확인 실패 — 다음 주기에 재시도")
