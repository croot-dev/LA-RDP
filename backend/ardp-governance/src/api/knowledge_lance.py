"""Knowledge uploads, persisted build history and paginated Lance previews."""

from __future__ import annotations

import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from ..settings import GovernanceSettings
from ..storage import create_s3_client

router = APIRouter(prefix="/v1/knowledge_lance", tags=["knowledge_lance"])


@router.post("/upload")
async def upload(
    request: Request,
    batch: str = Query(..., pattern=r"^\d{14}_[a-f0-9]{8}$"),
    filename: str = Query(..., min_length=1, max_length=255),
):
    if "/" in filename or "\\" in filename or filename in {".", ".."}:
        raise HTTPException(400, "Invalid filename")
    if not filename.lower().endswith((".md", ".txt", ".docx", ".pptx")):
        raise HTTPException(400, "Supported formats: .md, .txt, .docx, .pptx")
    settings = GovernanceSettings()
    key = f"component/governance-builder/upload/{batch}/{filename}"
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as file:
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 100 * 1024 * 1024:
                raise HTTPException(413, "Maximum file size is 100 MB")
            file.write(chunk)
        if not size:
            raise HTTPException(400, "Empty file")
        file.seek(0)

        def store():
            client = create_s3_client(settings)
            client.upload_fileobj(file, "ardp", key)

        try:
            await run_in_threadpool(store)
        except Exception as exc:
            raise HTTPException(502, "S3 upload failed") from exc
    return {"input_uri": f"s3://ardp/component/governance-builder/upload/{batch}"}


@router.get("/jobs")
def jobs():
    """Read persisted build reports, excluding extracted document payloads."""
    settings = GovernanceSettings()
    location = urlparse(settings.dce_governance_path)
    if location.scheme != "s3" or not location.netloc:
        raise HTTPException(503, "ARDP_DCE_GOVERNANCE_PATH must be an S3 path")
    client = create_s3_client(settings)
    prefix = location.path.strip("/") + "/_knowledge_build/"
    try:
        keys = [
            item["Key"]
            for page in client.get_paginator("list_objects_v2").paginate(
                Bucket=location.netloc, Prefix=prefix
            )
            for item in page.get("Contents", [])
            if item["Key"][len(prefix) :].count("/") == 1 and item["Key"].endswith("/report.json")
        ]

        def read(key):
            response = client.get_object(Bucket=location.netloc, Key=key)
            with response["Body"] as body:
                job = json.load(body)["job"]
            # The report's rows/sections can be large; only job metadata is returned.
            return job

        with ThreadPoolExecutor(max_workers=8) as pool:
            items = list(pool.map(read, keys))
        items.sort(key=lambda job: job.get("started_at") or "", reverse=True)
        return {"items": items, "total": len(items)}
    except Exception as exc:
        raise HTTPException(502, "지식 생성 작업 기록을 읽을 수 없습니다") from exc


def _database():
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


@router.get("/tables")
def tables():
    try:
        db = _database()
        return {"path": GovernanceSettings().dce_governance_path, "tables": db.table_names()}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "Lance 저장소를 읽을 수 없습니다") from exc


@router.get("/tables/{name}")
def rows(
    name: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    id: str | None = Query(None, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$"),
):
    try:
        db = _database()
        if name not in db.table_names():
            raise HTTPException(404, "Lance 테이블을 찾을 수 없습니다")
        table = db.open_table(name)
        # Embedding vectors and binary payloads are unsuitable for a tabular preview.
        columns = [
            field.name
            for field in table.schema
            if field.name.lower() not in {"vector", "embedding", "embeddings"}
            and not str(field.type).startswith(("fixed_size_list", "list", "binary"))
        ]
        id_column = {
            "domain_knowledge": "knowledge_id",
            "domain_term": "term_id",
            "knowledge_source": "knowledge_id",
        }.get(name)
        if id and (not id_column or id_column not in table.schema.names):
            raise HTTPException(400, "이 테이블에서는 ID 검색을 지원하지 않습니다")
        condition = f"{id_column} LIKE '{id}%'" if id else None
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
