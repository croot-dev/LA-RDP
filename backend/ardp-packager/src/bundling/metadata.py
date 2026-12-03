"""봉인 메타 파일의 내용. `metadata/job.json` · `manifest.json` · `checksums.txt`를 만든다.

파일을 tar에 쓰는 순서와 시점은 `workflow.seal`이 정한다. 이 모듈은 내용의 형식만 정의한다.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from .contents import EXTRACT, RAW, RELATION, SEMANTIC, JobRow
from .target import Target


def build_job(target: Target, job: JobRow, completed_at: datetime) -> dict[str, Any]:
    """`metadata/job.json`. `parameters`는 `orc_job.parameters`를 그대로 옮긴다."""
    return {
        "job_id": target.job_id,
        "title": job.title,
        "parameters": job.parameters,
        "created_at": job.created_at.isoformat(timespec="seconds"),
        "completed_at": completed_at.isoformat(timespec="seconds"),
    }


def build_manifest(
    target: Target,
    title: str,
    created_at: datetime,
    files: list[dict[str, Any]],
    *,
    include_raw: bool = False,
    relation_status: str | None = "not_run",
) -> dict[str, Any]:
    """`relation_status`가 None 이면 관계 분석을 넣은 것이고, 아니면 그 값을 그대로 적는다."""

    def component(folder: str) -> dict[str, int]:
        mine = [f for f in files if f["path"].startswith(f"data/{folder}/")]
        return {"runs": len({f["run_id"] for f in mine}), "files": len(mine)}

    return {
        "dataset_id": target.job_id,
        "dataset_name": title,
        "version": target.run_id,
        "job_id": target.job_id,
        "created_at": created_at.isoformat(timespec="seconds"),
        "components": {
            RAW: component(RAW) if include_raw else "not_included",
            EXTRACT: component(EXTRACT),
            SEMANTIC: component(SEMANTIC),
            RELATION: component(RELATION) if relation_status is None else relation_status,
            "ground_truth": "not_run",
            "splits": "not_run",
        },
        "dependencies": [],
        "files": files,
    }


def checksums_text(entries: Iterable[tuple[str, str]]) -> bytes:
    """`sha256sum -c` 형식. 해시는 접두사 없이 64자, 공백 2칸, 경로 순서다."""
    return "".join(f"{sha.removeprefix('sha256:')}  {path}\n" for sha, path in entries).encode(
        "utf-8"
    )


def file_entry(
    path: str,
    role: str | None,
    component: str,
    run_id: str,
    doc_id: str | None,
    size: int,
    sha: str,
) -> dict[str, Any]:
    """`manifest.json`의 `files[]` 항목. 해시는 다른 manifest 처럼 접두사 없는 hex 다."""
    return {
        "path": path,
        "role": role,
        "component": component,
        "run_id": run_id,
        "doc_id": doc_id,
        "bytes": size,
        "sha256": sha.removeprefix("sha256:"),
    }


__all__ = ["build_job", "build_manifest", "checksums_text", "file_entry"]
