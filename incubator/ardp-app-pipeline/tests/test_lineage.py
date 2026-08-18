"""리니지.

**받는 쪽이 우리에게 묻지 않고 확인할 수 있어야 한다.** 그래서 원본 URI ·
외주 작업번호 · 컴포넌트 버전이 전부 들어간다. 버전 값이 없으면
계보가 「기록」이 아니라 「사후 추정」이 된다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from ardp.app.pipeline import lineage
from ardp.app.pipeline.state import (
    EventStatus,
    FileEvent,
    Job,
    JobStatus,
    PipelineFile,
    Status,
    Step,
)

NOW = datetime(2026, 8, 13, 11, 8, 41, tzinfo=UTC)

FILE = PipelineFile(
    file_id=101,
    job_id=7,
    connection_id=3,
    source="ftp-dev",
    source_uri="ftp://ftp-dev/data/a.pdf",
    status=Status.ANALYZED,
    size_bytes=1_048_576,
    raw_uri="s3://ardp-raw/ftp-dev/3f/3f2a9c",
    extract_uri="s3://ardp-extract/extract/3f2a9c.json",
    analyze_uri="s3://ardp-analyze/analyze/3f2a9c.json",
)

JOB = Job(
    job_id=7,
    title="2026 상반기 공공",
    status=JobStatus.RUNNING,
    dest_type="ftp",
    dest_config={},
    file_count=3,
)

EVENTS = [
    FileEvent(file_id=101, step=Step.DISCOVER, status=EventStatus.SUCCEEDED, occurred_at=NOW),
    FileEvent(
        file_id=101,
        step=Step.INGEST,
        status=EventStatus.SUCCEEDED,
        input_uri=["ftp://ftp-dev/data/a.pdf"],
        output_uri=["s3://ardp-raw/ftp-dev/3f/3f2a9c"],
        dagster_run_ref="r008",
        occurred_at=NOW,
    ),
    FileEvent(
        file_id=101,
        step=Step.EXTRACT,
        status=EventStatus.SUCCEEDED,
        output_uri=["s3://ardp-extract/extract/3f2a9c.json"],
        external_job_ref="ext-8f31a",
        component_version="extractor-1.4.2",
        occurred_at=NOW,
    ),
]


def build() -> dict:
    return lineage.build(file=FILE, job=JOB, events=EVENTS, generated_at=NOW)


def test_it_folds_back_to_the_original_source() -> None:
    """**제품의 주장 그 자체.** 원본까지 돌아갈 수 있는가."""
    document = build()
    assert document["file"]["source_uri"] == "ftp://ftp-dev/data/a.pdf"
    assert document["step"][1]["input_uri"] == ["ftp://ftp-dev/data/a.pdf"]


def test_the_outsourced_version_is_carried() -> None:
    """버전 값을 안 실어 주는 이미지는 받지 않는다 — 그게 없으면 사후 추정이다."""
    extract = build()["step"][2]
    assert extract["component_version"] == "extractor-1.4.2"
    assert extract["external_job_ref"] == "ext-8f31a"


def test_the_job_block_says_which_order_this_came_from() -> None:
    """번들 받는 쪽이 어느 지시서로 온 것인지 알아야 한다."""
    assert build()["job"] == {"job_id": 7, "title": "2026 상반기 공공", "dest_type": "ftp"}


def test_a_file_without_a_job_has_no_job_block() -> None:
    """`"job": null` 을 넣지 않는다. 없는 것은 없는 채로 둔다."""
    document = lineage.build(file=FILE, job=None, events=EVENTS, generated_at=NOW)
    assert "job" not in document


def test_uris_are_carried_as_is() -> None:
    """DB 값을 그대로 옮긴다 — 버킷이 이미 들어 있어 조립할 것이 없다."""
    artifact = build()["artifact"]
    assert artifact["raw"].startswith("s3://ardp-raw/")
    assert artifact["extract"].startswith("s3://ardp-extract/")


def test_empty_fields_are_omitted() -> None:
    """`"error": null` 이 줄줄이 붙으면 읽는 쪽이 지친다."""
    discover_step = build()["step"][0]
    assert set(discover_step) == {"step", "status", "occurred_at"}


def test_the_step_order_is_time_order() -> None:
    steps = [entry["step"] for entry in build()["step"]]
    assert steps == ["discover", "ingest", "extract"]


def test_it_serialises_to_readable_utf8() -> None:
    payload = lineage.dumps(build())
    assert "2026 상반기 공공" in payload.decode("utf-8")
    assert json.loads(payload)["schema_version"] == lineage.SCHEMA_VERSION
