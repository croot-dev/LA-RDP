"""동시 실행 수: 계보 처리 구간 겹침으로 기록마다 최대 동시 처리 수를 채움."""

from datetime import UTC, datetime, timedelta

from ardp_handler.stages.concurrency import Timeline, attach, span_of

T0 = datetime(2026, 11, 20, 0, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def stamp(seconds: float) -> str:
    return at(seconds).isoformat().replace("+00:00", "Z")


def test_peak_counts_overlap_and_touching_intervals_do_not_overlap() -> None:
    timeline = Timeline([(at(0), at(10)), (at(5), at(15)), (at(15), at(20))])
    assert timeline.peak(at(0), at(4)) == 1
    assert timeline.peak(at(6), at(8)) == 2
    assert timeline.peak(at(0), at(20)) == 2
    # 15 에 끝난 것과 15 에 시작한 것은 겹치지 않음.
    assert timeline.peak(at(15), at(20)) == 1


def test_attach_fills_points_of_the_same_stage_only() -> None:
    points = [
        {"stage": "extract", "started_at": stamp(1), "ended_at": stamp(2)},
        {"stage": "extract", "started_at": stamp(6), "ended_at": stamp(7)},
        {"stage": "extract", "started_at": None, "ended_at": None},
        {"stage": "semantic", "started_at": stamp(6), "ended_at": stamp(7)},
    ]
    intervals = [
        {"stage_id": "extract", "started_at": at(0), "ended_at": at(10)},
        {"stage_id": "extract", "started_at": at(5), "ended_at": at(15)},
        {"stage_id": "extract", "started_at": at(5), "ended_at": at(8)},
    ]
    attach(points, intervals)
    assert [point.get("concurrent_count") for point in points] == [1, 3, None, None]
    assert span_of(points)["extract"] == (at(1), at(7))
