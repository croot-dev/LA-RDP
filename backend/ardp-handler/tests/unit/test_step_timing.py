from datetime import UTC, datetime, timedelta
from typing import Any

from ardp_handler.stages.timing import points_for_run, stage_timings

T0 = datetime(2026, 11, 20, 1, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def attempt(stage_id: str, run_id: str, seq: int, status: str, **times: Any) -> dict:
    row = {
        "stage_id": stage_id,
        "run_id": run_id,
        "attempt_seq": seq,
        "status": status,
        "created_at": at(times.get("created", 0)),
        "requested_at": None,
        "completed_at": None,
        "info": times.pop("info", None),
    }
    if times.get("requested") is not None:
        row["requested_at"] = at(times["requested"])
    if times.get("completed") is not None:
        row["completed_at"] = at(times["completed"])
    return row


def by_stage(rows: list[dict]) -> dict[str, dict]:
    return {row["stage_id"]: row for row in rows}


def test_semantic_chunk_pieces_keep_step_order_and_models() -> None:
    run = {
        "stage": "semantic",
        "job_id": 7,
        "run_id": "semantic-run",
        "attempt_seq": 1,
        "doc_id": "doc",
        "input_name": "a.pdf",
        "info": {
            "steps": [
                {
                    "name": "chunks",
                    "chunks": [
                        {
                            "chunk": 1,
                            "sec_id": "sec-1",
                            "steps": [
                                {"name": "analyze", "duration_ms": 1200, "models": ["model-a"]},
                                {"name": "judge", "duration_ms": 300},
                            ],
                        },
                        {
                            "chunk": 2,
                            "sec_id": "sec-1",
                            "steps": [
                                {"name": "analyze", "duration_ms": 2400, "models": ["model-b"]},
                            ],
                        },
                    ],
                }
            ],
        },
    }

    points = points_for_run(run)

    assert [
        (p["chunk_no"], p["section_piece"], p["step"], p["step_seq"], p["models"]) for p in points
    ] == [
        (1, 1, "analyze", 0, "model-a"),
        (1, 1, "judge", 1, "UNRECORDED"),
        (2, 2, "analyze", 0, "model-b"),
    ]
    assert {p["doc_name"] for p in points} == {"a.pdf"}


def test_extract_steps_are_document_level() -> None:
    run = {
        "stage": "extract",
        "job_id": 7,
        "run_id": "extract-run",
        "attempt_seq": 2,
        "doc_id": "doc",
        "info": {
            "steps": [
                {
                    "name": "parse",
                    "started_at": "2026-11-20T01:00:00Z",
                    "ended_at": "2026-11-20T01:00:02Z",
                },
                {"name": "export"},
            ]
        },
    }

    (point,) = points_for_run(run)

    assert point["chunk_no"] is None
    assert point["duration_ms"] == 2000
    assert (point["started_at"], point["ended_at"]) == (
        "2026-11-20T01:00:00Z",
        "2026-11-20T01:00:02Z",
    )


def test_parallel_runs_are_counted_once_not_summed() -> None:
    # 두 문서가 병렬로 돈 추출(1~5분, 2~6분): 합은 8분이지만 처리 시간은 5분이다.
    rows = stage_timings(
        [
            attempt("ingest", "i1", 1, "COMPLETED", requested=0, completed=1),
            attempt("extract", "e1", 1, "COMPLETED", created=1, requested=1, completed=5),
            attempt("extract", "e2", 1, "COMPLETED", created=1, requested=2, completed=6),
        ],
        now=at(60),
    )

    extract = by_stage(rows)["extract"]
    assert extract["status"] == "completed"
    assert extract["processing_ms"] == 5 * 60_000
    assert extract["runs"] == 2
    assert extract["chunk_count"] is None
    assert [row["stage_id"] for row in rows] == [
        "ingest",
        "extract",
        "semantic",
        "relation",
        "package",
    ]
    assert by_stage(rows)["relation"]["status"] == "not_run"
    assert by_stage(rows)["relation"]["processing_ms"] is None


def test_processing_time_excludes_queue_wait_and_counts_overlap_once() -> None:
    # 대기열 진입 0분. e1 은 2~5분, e2 는 4~6분 처리(겹침 1분), e3 는 9~10분 처리.
    # 실제 처리는 2~6분(4분) + 9~10분(1분) = 5분. 대기열 대기(0~2분)와 공백(6~9분)은 제외.
    rows = stage_timings(
        [
            attempt("extract", "e1", 1, "COMPLETED", created=0, requested=2, completed=5),
            attempt("extract", "e2", 1, "COMPLETED", created=0, requested=4, completed=6),
            attempt("extract", "e3", 1, "COMPLETED", created=0, requested=9, completed=10),
            attempt("extract", "e4", 1, "REQUESTED", created=0, requested=9),
        ],
        now=at(12),
    )

    extract = by_stage(rows)["extract"]
    assert extract["processing_ms"] == 5 * 60_000, "선점만 된 REQUESTED 를 처리로 셌다"
    assert by_stage(rows)["relation"]["processing_ms"] is None


def test_running_attempt_counts_until_now() -> None:
    rows = stage_timings(
        [attempt("extract", "e1", 1, "RUNNING", created=0, requested=3)],
        now=at(10),
    )

    assert by_stage(rows)["extract"]["processing_ms"] == 7 * 60_000


def test_retry_success_is_completed_and_counts_attempts() -> None:
    rows = stage_timings(
        [
            attempt("extract", "e1", 1, "FAILED", created=0, requested=0, completed=2),
            attempt("extract", "e1", 2, "COMPLETED", created=3, requested=3, completed=4),
        ],
        now=at(60),
    )

    extract = by_stage(rows)["extract"]
    assert extract["status"] == "completed"
    assert (extract["runs"], extract["attempts"], extract["failed_runs"]) == (1, 2, 0)
    assert extract["processing_ms"] == 3 * 60_000, "재시도 사이 공백(2~3분)을 처리로 셌다"


def test_open_attempt_is_running_and_not_final() -> None:
    rows = stage_timings(
        [
            attempt("extract", "e1", 1, "COMPLETED", created=0, requested=0, completed=2),
            attempt("extract", "e2", 1, "RUNNING", created=0, requested=1),
            attempt("relation", "r1", 1, "STANDBY", created=3),
        ],
        now=at(10),
    )

    extract = by_stage(rows)["extract"]
    assert extract["status"] == "running"
    assert extract["ended_at"] is None
    assert extract["processing_ms"] == 10 * 60_000
    relation = by_stage(rows)["relation"]
    assert relation["status"] == "standby"
    assert relation["processing_ms"] is None, "검수 대기를 처리 시간으로 셌다"


def test_adopted_stage_has_no_time() -> None:
    # 패스는 컴포넌트를 부르지 않아 requested_at 이 없다 — 처리 시간이 아니다.
    rows = stage_timings(
        [attempt("extract", "e1", 2, "COMPLETED", created=30, completed=30)],
        now=at(60),
    )

    extract = by_stage(rows)["extract"]
    assert extract["status"] == "adopted"
    assert extract["processing_ms"] is None


def test_semantic_chunk_count_sums_completed_runs() -> None:
    info = {"steps": [{"name": "chunks", "chunks": [{"chunk": 1}, {"chunk": 2}]}]}
    rows = stage_timings(
        [
            attempt("semantic", "s1", 1, "COMPLETED", requested=0, completed=1, info=info),
            attempt("semantic", "s2", 1, "COMPLETED", requested=0, completed=2, info=info),
            attempt("semantic", "s3", 1, "FAILED", requested=0, completed=2),
        ],
        now=at(60),
    )

    semantic = by_stage(rows)["semantic"]
    assert semantic["chunk_count"] == 4
    assert semantic["failed_runs"] == 1
