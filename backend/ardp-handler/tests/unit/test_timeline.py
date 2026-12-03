from datetime import UTC, datetime, timedelta

from ardp_handler.stages.timeline import segments, step_summary

T0 = datetime(2026, 11, 26, 6, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def attempt(status: str, **times: float) -> dict:
    keys = ("created_at", "requested_at", "first_step_at", "last_step_at", "completed_at")
    return {"status": status, **{key: at(times[key]) if key in times else None for key in keys}}


def test_attempt_is_split_into_wait_and_processing() -> None:
    # 추출기가 앞 문서를 처리하는 동안 40분 기다린 뒤 24분 처리 (Job 451 farm_08 의 모양).
    done = attempt(
        "COMPLETED",
        created_at=0,
        requested_at=1,
        first_step_at=41,
        last_step_at=65,
        completed_at=66,
    )
    minutes = {k: v / 60_000 for k, v in segments(done, origin=None, now=at(99)).items() if v}
    assert minutes == {"queue_ms": 1, "inner_ms": 40, "steps_ms": 24, "tail_ms": 1}

    # 첫 칸은 Job 등록 때 생겨 created_at 이 이르다. Job 의 첫 전송부터 센다.
    early = attempt("COMPLETED", created_at=0, requested_at=30, completed_at=31)
    assert segments(early, origin=at(29), now=at(99))["queue_ms"] == 60_000

    # 실패 시도는 계보가 없어 안을 모른다. 보낸 뒤 전부가 실패 시간.
    failed = attempt("FAILED", created_at=0, requested_at=2, completed_at=122)
    assert segments(failed, origin=None, now=at(999))["failed_ms"] == 120 * 60_000


def test_step_wall_time_counts_parallel_runs_once() -> None:
    points = [
        {
            "step": "enrich",
            "step_seq": 0,
            "duration_ms": 600_000,
            "started_at": "2026-11-26T06:00:00Z",
            "ended_at": "2026-11-26T06:10:00Z",
        },
        {
            "step": "enrich",
            "step_seq": 0,
            "duration_ms": 600_000,
            "started_at": "2026-11-26T06:00:00Z",
            "ended_at": "2026-11-26T06:10:00Z",
        },
    ]
    (row,) = step_summary(points)
    assert (row["count"], row["sum_ms"], row["wall_ms"]) == (2, 1_200_000, 600_000)
