"""문서 타임라인. run 시도를 대기 · 처리 구간으로 분할.

시도 하나는 준비(`created_at`) → 전송(`requested_at`) → 첫 step → 마지막 step → 콜백
(`completed_at`) 순서. 그 사이를 다음 구간으로 분할.

- `queue_ms` 보내기 전 대기. 대기열 · 판 스냅샷 대기 · 재시도 백오프. STANDBY(검수 대기)로 열린
  run 은 승인 전 시간도 여기 — 승인 시각이 기록되지 않아 나눌 수 없음
- `inner_ms` 컴포넌트 안 대기. 컴포넌트가 받아 두고 첫 step 을 시작하기 전까지
- `steps_ms` step 처리. 계보의 첫 step 시작 ~ 마지막 step 끝
- `tail_ms` 기록 없음. 마지막 step 뒤 콜백까지, 또는 계보에 step 시각이 없는 성공 시도 전체
- `failed_ms` 실패 · 취소 시도가 컴포넌트에 가 있던 시간. 실패 시도는 계보가 없어 안을 모름

step 시간의 합으로 구간을 대신하지 않음. 의미 분석은 Chunk 를 한꺼번에 열어 합이 경과의
수백 배가 되기 때문. 합과 경과의 비(평균 동시 수)는 `step_summary` 가 별도 제공.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from .table import STANDBY_HOLD, stage_of

#: 아직 끝나지 않은 시도의 상태.
OPEN = frozenset({"REGISTERED", "REQUESTED", "RUNNING", "STANDBY"})

#: 구간 키. 모듈 docstring 의 구간 정의와 같은 순서.
SEGMENTS = ("queue_ms", "inner_ms", "steps_ms", "tail_ms", "failed_ms")


def _ms(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return round(max((end - start).total_seconds(), 0.0) * 1000, 3)


def segments(
    attempt: dict[str, Any], *, origin: datetime | None, now: datetime
) -> dict[str, float | None]:
    """시도 하나의 구간 길이(ms). 해당 없는 구간은 `None`.

    Args:
        attempt: `created_at` · `requested_at` · `first_step_at` · `last_step_at` ·
            `completed_at` · `status` 를 가진 시도.
        origin: 준비 시각의 하한. 첫 칸의 run 은 Job 등록 때 미리 생겨 `created_at` 이 실제
            준비가 아니기 때문 — Job 의 첫 전송 시각을 줌. 다른 칸은 `None`.
        now: 끝나지 않은 시도의 끝으로 쓸 시각.
    """
    ready = attempt["created_at"]
    if origin is not None and ready is not None and ready < origin:
        ready = origin
    sent = attempt["requested_at"] if attempt["status"] != "REQUESTED" else None
    done = attempt["completed_at"] or (now if attempt["status"] in OPEN else None)
    result: dict[str, float | None] = dict.fromkeys(SEGMENTS)
    result["queue_ms"] = _ms(ready, sent or done)
    if sent is None:
        return result
    if attempt["status"] != "COMPLETED":
        result["failed_ms" if attempt["status"] not in OPEN else "tail_ms"] = _ms(sent, done)
        return result
    first, last = attempt.get("first_step_at"), attempt.get("last_step_at")
    if first is None or last is None or done is None:
        result["tail_ms"] = _ms(sent, done)
        return result
    # 컴포넌트와 오케스트레이터의 시계가 조금 다를 수 있어 보냄 ~ 콜백 안으로 자름.
    first = min(max(first, sent), done)
    last = min(max(last, first), done)
    result["inner_ms"] = _ms(sent, first)
    result["steps_ms"] = _ms(first, last)
    result["tail_ms"] = _ms(last, done)
    return result


def lane_of(component_nm: str, module_nm: str) -> str:
    """화면 줄 이름. 사슬 단계면 `stage_id`, 사슬 밖 단계면 모듈 이름."""
    stage = stage_of(component_nm, module_nm)
    return stage.stage_id if stage is not None and stage.stage_id else module_nm


def reviewable(
    component_nm: str, module_nm: str, review_stages: Iterable[str], standby_stages: Iterable[str]
) -> bool:
    """`STANDBY`(검수 대기)로 열렸을 수 있는 run 여부. 참이면 `queue_ms` 에 검수 대기 포함."""
    stage = stage_of(component_nm, module_nm)
    if stage is None or not stage.stage_id:
        return False
    return (
        stage.needs_review
        or stage.stage_id in review_stages
        or (stage.stage_id in standby_stages and stage.standby == STANDBY_HOLD)
    )


def summarize(attempts: list[dict[str, Any]], *, now: datetime) -> dict[str, Any]:
    """문서 하나의 전 단계 시도에 대한 구간 합과 경과.

    같은 문서의 구간은 차례로 일어나므로 합산 가능. 경과는 첫 준비 ~ 마지막 끝.

    Args:
        attempts: `segments` 결과를 `segments` 키로, 준비 시각을 `ready_at` 키로 가진 시도.
        now: 끝나지 않은 시도의 끝으로 쓸 시각.
    """
    totals: dict[str, Any] = {
        key: round(sum(a["segments"][key] or 0 for a in attempts), 3) for key in SEGMENTS
    }
    starts = [a["ready_at"] for a in attempts if a["ready_at"] is not None]
    ends = [a["completed_at"] or now for a in attempts]
    totals["elapsed_ms"] = _ms(min(starts), max(ends)) if starts and ends else None
    totals["failed_attempts"] = sum(1 for a in attempts if a["status"] in ("FAILED", "ABORTED"))
    return totals


def _stamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def step_summary(points: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """step 별 건수 · 시간 합 · 실제 경과. 계보 순서(`step_seq`) 기준 정렬.

    실제 경과는 같은 step 실행 구간의 합집합. 합 ÷ 경과가 평균 동시 수. 의미 분석에서 이 값이
    크면 Chunk 들이 동시에 열려 차례를 기다린 것이며, 1건 시간은 처리보다 대기에 가까움.
    """
    groups: dict[str, dict[str, Any]] = {}
    for point in points:
        group = groups.setdefault(
            point["step"],
            {"order": point["step_seq"], "count": 0, "sum": 0.0, "spans": [], "models": set()},
        )
        group["order"] = min(group["order"], point["step_seq"])
        group["count"] += 1
        group["sum"] += point["duration_ms"]
        if point.get("models") and point["models"] != "UNRECORDED":
            group["models"].update(point["models"].split(" | "))
        start, end = _stamp(point.get("started_at")), _stamp(point.get("ended_at"))
        if start is not None and end is not None and end >= start:
            group["spans"].append((start, end))
    rows = []
    for step, group in sorted(groups.items(), key=lambda item: (item[1]["order"], item[0])):
        spans = sorted(group["spans"])
        wall = 0.0
        if spans:
            begin, finish = spans[0]
            for start, end in spans[1:]:
                if start > finish:
                    wall += (finish - begin).total_seconds()
                    begin, finish = start, end
                else:
                    finish = max(finish, end)
            wall += (finish - begin).total_seconds()
        rows.append(
            {
                "step": step,
                "count": group["count"],
                "sum_ms": round(group["sum"], 3),
                "wall_ms": round(wall * 1000, 3) if spans else None,
                "started_at": spans[0][0] if spans else None,
                "ended_at": max(end for _, end in spans) if spans else None,
                "models": sorted(group["models"]),
            }
        )
    return rows
