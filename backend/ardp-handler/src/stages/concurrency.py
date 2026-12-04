"""step 실행 중 동시 처리 수. 컴포넌트가 콜백 계보에 남긴 step 시작 · 끝 시각으로 계산.

같은 단계의 처리 단위(수집 · 추출 · 관계 분석은 run, 의미 분석은 Chunk)마다 처리 구간
[첫 step 시작, 마지막 step 끝]을 만들고, step 하나가 실행되는 동안 동시에 처리 중이던
단위의 최대 수(자신 포함)를 산출. 다른 Job 도 같은 컨테이너를 쓰므로 선택한 Job 이 아니라
그 시간대의 모든 run 을 집계.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any


def parse_stamp(value: str | None) -> datetime | None:
    """계보 시각 문자열. 형식이 틀리면 `None`."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    # 시간대 없는 시각은 UTC. DB 의 timestamptz 와 비교하려면 시간대가 있어야 함.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class Timeline:
    """처리 구간들의 동시 실행 수 계단 함수와 구간 최대 조회.

    구간 최대는 sparse table 로 O(1) 조회. 화면 한 페이지의 기록 수만큼 조회하기 때문.
    """

    def __init__(self, intervals: Iterable[tuple[datetime, datetime]]) -> None:
        events: list[tuple[datetime, int]] = []
        for start, end in intervals:
            if end < start:
                continue
            events += [(start, 1), (end, -1)]
        # 같은 시각이면 끝(-1)을 먼저. 하나가 끝난 자리에 다음이 들어간 것은 겹침이 아님.
        events.sort()
        self._times = [at for at, _ in events]
        values: list[int] = []
        live = 0
        for _, delta in events:
            live += delta
            values.append(live)
        self._table = [values]
        span = 1
        while span * 2 <= len(values):
            last = self._table[-1]
            self._table.append(
                [max(last[i], last[i + span]) for i in range(len(values) - span * 2 + 1)]
            )
            span *= 2

    def _range_max(self, low: int, high: int) -> int:
        """`values[low:high]` 의 최대. 비어 있으면 0."""
        if low >= high:
            return 0
        level = (high - low).bit_length() - 1
        row = self._table[level]
        return max(row[low], row[high - (1 << level)])

    def peak(self, start: datetime, end: datetime) -> int:
        """[start, end) 동안의 최대 동시 실행 수."""
        first = bisect_right(self._times, start)
        at_start = self._table[0][first - 1] if first else 0
        inside = self._range_max(first, bisect_left(self._times, end))
        return max(at_start, inside)


def attach(points: list[dict[str, Any]], intervals: Iterable[dict[str, Any]]) -> None:
    """`points` 의 `concurrent_count` 를 제자리에서 채움. 시각이나 구간이 없는 기록은 미변경.

    Args:
        points: `timing.iter_points_for_run` 의 기록. `stage` · `started_at` · `ended_at` 을 가짐.
        intervals: 같은 시간대의 처리 구간. `stage_id` · `started_at` · `ended_at`.
    """
    grouped: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    for row in intervals:
        grouped[row["stage_id"]].append((row["started_at"], row["ended_at"]))
    timelines = {stage: Timeline(items) for stage, items in grouped.items()}
    for point in points:
        timeline = timelines.get(point["stage"])
        start = parse_stamp(point.get("started_at"))
        end = parse_stamp(point.get("ended_at"))
        if timeline is None or start is None or end is None:
            continue
        # 자기 처리 구간이 들어 있으므로 최소 1. 조회 창 경계에서 잘린 경우의 0 을 막음.
        point["concurrent_count"] = max(1, timeline.peak(start, end))


def span_of(points: Iterable[dict[str, Any]]) -> dict[str, tuple[datetime, datetime]]:
    """단계별로 기록들이 걸친 시간 [가장 이른 시작, 가장 늦은 끝]."""
    spans: dict[str, tuple[datetime, datetime]] = {}
    for point in points:
        start = parse_stamp(point.get("started_at"))
        end = parse_stamp(point.get("ended_at"))
        if start is None or end is None:
            continue
        stage = point["stage"]
        if stage in spans:
            low, high = spans[stage]
            spans[stage] = (min(low, start), max(high, end))
        else:
            spans[stage] = (start, end)
    return spans
