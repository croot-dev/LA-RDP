"""리니지.

**리니지는 Dagster 밖에 있다.** `ardp.pipeline_file_event` 가 정본이다.
엔진의 이벤트 로그에 기대지 않는 이유는 둘이다 — retention(90일)에 지워지고,
외부로 내보낼 포맷이 아니다.

파일 단위 행이므로 **런이 어떻게 묶이든 무관하다.** 실행 모델을 바꿔도
리니지는 그대로다.

DB 값을 그대로 옮기면 된다. URI 에 버킷이 이미 들어 있어 조립할 것이 없다 —
그것이 버킷을 URI 에 포함시킨 이유 중 하나다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from .state import FileEvent, Job, PipelineFile

SCHEMA_VERSION = 1


def _stamp(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z") if value else None


def _step_entry(event: FileEvent) -> dict:
    """빈 값을 넣지 않는다. `"error": null` 이 줄줄이 붙으면 읽는 쪽이 지친다."""
    entry: dict = {"step": event.step.value, "status": event.status.value}
    if event.input_uri:
        entry["input_uri"] = event.input_uri
    if event.output_uri:
        entry["output_uri"] = event.output_uri
    if event.external_job_ref:
        entry["external_job_ref"] = event.external_job_ref
    if event.component_version:
        entry["component_version"] = event.component_version
    if event.dagster_run_ref:
        entry["dagster_run_ref"] = event.dagster_run_ref
    if event.error:
        entry["error"] = event.error
    entry["occurred_at"] = _stamp(event.occurred_at)
    return entry


def build(
    *,
    file: PipelineFile,
    job: Job | None,
    events: list[FileEvent],
    generated_at: datetime,
) -> dict:
    """번들에 담길 `lineage.json` 한 건.

    `generated_at` 을 인자로 받는 이유는 이 함수를 시계에 묶지 않기 위해서다 —
    같은 입력이면 같은 출력이어야 테스트가 값을 비교할 수 있다.
    """
    document: dict = {
        "schema_version": SCHEMA_VERSION,
        "file": {
            "source": file.source,
            "source_uri": file.source_uri,
            "size_bytes": file.size_bytes,
        },
        "artifact": {
            name: value
            for name, value in (
                ("raw", file.raw_uri),
                ("extract", file.extract_uri),
                ("analyze", file.analyze_uri),
            )
            if value
        },
        "step": [_step_entry(e) for e in events],
        "generated_at": _stamp(generated_at),
    }

    #: Job 정보는 「어느 지시서로 온 것인지」를 받는 쪽이 알아야 해서 넣는다.
    if job is not None:
        document["job"] = {
            "job_id": job.job_id,
            "title": job.title,
            "dest_type": job.dest_type,
        }
    return document


def dumps(document: dict) -> bytes:
    """번들에 넣을 바이트. 정렬하지 «않는다» — `step[]` 의 순서가 곧 시간 순서다."""
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")


__all__ = ["SCHEMA_VERSION", "build", "dumps"]
