from datetime import UTC, datetime, timedelta
from typing import Any

from ardp_handler.stages.timing import job_summary, points_for_run, stage_timings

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


def test_semantic_points_are_chunk_by_step() -> None:
    run = {
        "stage": "semantic",
        "job_id": 7,
        "run_id": "semantic-run",
        "attempt_seq": 1,
        "doc_id": "doc",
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
                        {"chunk": 2, "sec_id": "sec-1", "steps": [{"name": "analyze"}]},
                    ],
                }
            ],
        },
    }

    assert [(p["chunk_no"], p["section_piece"], p["step"]) for p in points_for_run(run)] == [
        (1, 1, "analyze"),
        (1, 1, "judge"),
    ], "시간이 없는 step 은 0 이 아니라 빠져야 한다"


def test_processing_time_excludes_queue_wait_and_counts_overlap_once() -> None:
    # 대기열 진입 0분. e1 은 2~5분, e2 는 4~6분 처리(겹침 1분), e3 는 9~10분 처리.
    rows = stage_timings(
        [
            attempt("extract", "e1", 1, "COMPLETED", created=0, requested=2, completed=5),
            attempt("extract", "e2", 1, "COMPLETED", created=0, requested=4, completed=6),
            attempt("extract", "e3", 1, "COMPLETED", created=0, requested=9, completed=10),
        ],
        now=at(12),
    )

    assert by_stage(rows)["extract"]["processing_ms"] == 5 * 60_000


def test_open_attempt_is_not_final() -> None:
    rows = stage_timings(
        [
            attempt("extract", "e1", 1, "COMPLETED", created=0, requested=0, completed=2),
            attempt("extract", "e2", 1, "RUNNING", created=0, requested=1),
            attempt("relation", "r1", 1, "STANDBY", created=3),
        ],
        now=at(10),
    )

    assert (by_stage(rows)["extract"]["status"], by_stage(rows)["extract"]["processing_ms"]) == (
        "running",
        None,
    )
    assert by_stage(rows)["relation"]["processing_ms"] is None, "검수 대기를 처리 시간으로 셌다"


def test_job_total_uses_latest_attempts() -> None:
    info = {"steps": [{"name": "chunks", "chunks": [{"chunk": 1}]}]}
    attempts = [
        attempt("extract", "e", 1, "FAILED", requested=0, completed=2),
        attempt("extract", "e", 2, "COMPLETED", requested=3, completed=4),
        attempt("semantic", "s", 1, "COMPLETED", requested=4, completed=6, info=info),
    ]
    for row in attempts:
        row["doc_id"] = "doc"

    assert job_summary(attempts, status="DONE", now=at(10)) == {
        "file_count": 1,
        "failed_file_count": 0,
        "chunk_count": 1,
        "processing_ms": 180_000,
    }
    assert job_summary(attempts, status="STANDBY", now=at(10))["processing_ms"] is None
