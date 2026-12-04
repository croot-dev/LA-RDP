"""처리 시간 분석. 단계 처리 시간과 계보의 step 기록.

단계 처리 시간은 run 시도의 시각(`requested_at` · `completed_at`)으로 측정. step 기록은 성공
콜백의 `status_msg.steps` 에서 추출. 단계 처리 시간을 step · Chunk 시간의 합으로 대신하지
않음. 병렬 실행은 합을 부풀리고 step 사이 대기는 합에 잡히지 않기 때문.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

from .table import PIPELINE, SCREEN_STAGES

#: 아직 끝나지 않은 시도의 상태. 이 시도가 남은 칸의 시간은 미확정.
_OPEN = frozenset({"REGISTERED", "REQUESTED", "RUNNING", "STANDBY"})

#: step 기록을 남기는 칸. 수집 · 추출은 문서 단위, 의미 분석은 Chunk 단위, 관계 분석은
#: `n-file` run 하나라 `doc_id` 없는 Job 단위.
STEP_STAGES = ("ingest", "extract", "semantic", "relation")


def latest_attempts(attempts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`(job_id, stage_id, run_id)` 별 최신 시도(`attempt_seq` 최대)."""
    latest = {}
    for attempt in attempts:
        key = (attempt.get("job_id"), attempt["stage_id"], str(attempt["run_id"]))
        if key not in latest or attempt["attempt_seq"] > latest[key]["attempt_seq"]:
            latest[key] = attempt
    return list(latest.values())


def job_summary(attempts: list[dict[str, Any]], *, status: str, now: datetime) -> dict[str, Any]:
    """Job 하나의 파일 수 · 실패 파일 수 · Chunk 수 · 총 처리 시간.

    총 처리 시간은 실행된 칸(`not_run` · `adopted` 제외)의 `processing_ms` 합. 검수 대기 Job,
    실행된 칸이 없는 Job, 처리 시간이 미확정인 칸이 있는 Job 은 `None`.

    Args:
        attempts: 한 Job 의 시도 행 (`stage_timings` 와 같은 모양).
        status: Job 상태.
        now: 실행 중인 시도의 처리 시간 기준 시각.
    """
    heads = latest_attempts(attempts)
    stages = stage_timings(attempts, now=now)
    documents = {str(a["doc_id"]) for a in heads if a.get("doc_id")}
    failed = {
        str(a["doc_id"]) for a in heads if a.get("doc_id") and a["status"] in {"FAILED", "ABORTED"}
    }
    semantic = next((s for s in stages if s["stage_id"] == "semantic"), None)
    relevant = [s for s in stages if s["status"] not in {"not_run", "adopted"}]
    complete = (
        status != "STANDBY"
        and bool(relevant)
        and all(s["processing_ms"] is not None for s in relevant)
    )
    return {
        "file_count": len(documents),
        "failed_file_count": len(failed),
        "chunk_count": semantic["chunk_count"] if semantic else None,
        "processing_ms": round(sum(s["processing_ms"] for s in relevant), 3) if complete else None,
    }


def duration_ms(step: dict[str, Any]) -> float | None:
    """step 소요 시간(ms). `duration_ms` 우선, 없으면 시작 · 끝 시각 차. 계산 불가면 `None`."""
    value = step.get("duration_ms")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        start = datetime.fromisoformat(step["started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(step["ended_at"].replace("Z", "+00:00"))
        return round((end - start).total_seconds() * 1000, 3)
    except (KeyError, AttributeError, TypeError, ValueError):
        return None


def _stamp(step: dict[str, Any], key: str) -> str | None:
    """계보 step 의 시각 문자열. 없거나 문자열이 아니면 `None`."""
    value = step.get(key)
    return value if isinstance(value, str) and value else None


def model_names(step: dict[str, Any]) -> str:
    """step 이 쓴 모델 이름을 ` | ` 로 연결. 기록이 없으면 `UNRECORDED`."""
    models = step.get("models")
    if isinstance(models, list):
        names = [name for name in models if isinstance(name, str) and name]
        if names:
            return " | ".join(names)
    return "UNRECORDED"


def _chunks(info: dict[str, Any]) -> list[Any] | None:
    """의미 분석 계보의 Chunk 목록. `steps` 중 `name == "chunks"` 의 `chunks`."""
    steps = info.get("steps")
    if not isinstance(steps, list):
        return None
    chunks = next(
        (
            step.get("chunks")
            for step in steps
            if isinstance(step, dict) and step.get("name") == "chunks"
        ),
        None,
    )
    return chunks if isinstance(chunks, list) else None


def executed(attempt: dict[str, Any]) -> bool:
    """컴포넌트에 실제로 보낸 뒤 끝난 시도 여부.

    패스(standby `pass`) 등 `insert_closed` 로 만든 시도는 보내지 않고 닫혀 `requested_at`
    이 `NULL`. 처리 시간이 없는 행이라 처리 시간 집계에서 제외.
    """
    return attempt["status"] not in _OPEN and attempt["requested_at"] is not None


def points_for_run(run: dict[str, Any]) -> list[dict[str, Any]]:
    """`iter_points_for_run` 의 목록 형태."""
    return list(iter_points_for_run(run))


def iter_points_for_run(run: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """성공한 시도 하나의 step 실행 기록.

    수집 · 추출은 문서 × step, 관계 분석은 Job × step, 의미 분석은 Chunk × step 한 건이 점 하나.
    `step_seq` 는 계보에 적힌 순서. 화면이 step 을 이름순이 아니라 실행 순서로 정렬하는 기준.
    """
    info = run.get("info")
    if not isinstance(info, dict):
        return
    stage = run["stage"]
    base = {
        "stage": stage,
        "job_id": run["job_id"],
        "run_id": str(run["run_id"]),
        "attempt_seq": run["attempt_seq"],
        "doc_id": str(run["doc_id"] or ""),
        "doc_name": run.get("input_name"),
    }
    if stage != "semantic":
        steps = info.get("steps")
        if not isinstance(steps, list):
            return
        for seq, step in enumerate(steps):
            if not isinstance(step, dict) or not step.get("name"):
                continue
            elapsed = duration_ms(step)
            if elapsed is None or elapsed < 0:
                continue
            yield (
                {
                    **base,
                    "chunk_no": None,
                    "section_id": None,
                    "section_piece": None,
                    "step": step["name"],
                    "step_seq": seq,
                    "models": model_names(step),
                    "duration_ms": elapsed,
                    "started_at": _stamp(step, "started_at"),
                    "ended_at": _stamp(step, "ended_at"),
                }
            )
        return

    chunks = _chunks(info)
    if chunks is None:
        return
    pieces: dict[str, int] = {}
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        section_id = str(chunk.get("sec_id") or "")
        pieces[section_id] = pieces.get(section_id, 0) + 1
        nested = chunk.get("steps")
        if not isinstance(nested, list):
            continue
        for seq, step in enumerate(nested):
            if not isinstance(step, dict) or not step.get("name"):
                continue
            elapsed = duration_ms(step)
            if elapsed is None or elapsed < 0:
                continue
            yield (
                {
                    **base,
                    "chunk_no": chunk.get("chunk"),
                    "chunk_length": (
                        chunk["chunk_length"]
                        if type(chunk.get("chunk_length")) is int and chunk["chunk_length"] >= 0
                        else None
                    ),
                    "section_id": section_id,
                    "section_piece": pieces[section_id],
                    "step": step["name"],
                    "step_seq": seq,
                    "models": model_names(step),
                    "duration_ms": elapsed,
                    "started_at": _stamp(step, "started_at"),
                    "ended_at": _stamp(step, "ended_at"),
                }
            )
    return


def busy_ms(attempts: list[dict[str, Any]], *, now: datetime) -> float | None:
    """컴포넌트가 실제로 처리 중이던 시간. 시도별 `requested_at ~ completed_at` 구간의 합집합.

    - 겹치는 구간은 한 번만 셈. 병렬 run 을 더하면 벽시계보다 길어지기 때문
    - 구간 밖(대기열 대기 · 배리어 대기 · 검수 대기 · 재시도 백오프)은 제외
    - 콜백 시각이 끝이라 컴포넌트 내부 대기는 포함될 수 있음
    - `RUNNING` 시도는 `now` 까지. 아직 안 보낸 시도(`REQUESTED` 의 `requested_at` 은 선점
      시각)와 보내지 않고 닫힌 시도는 제외

    Returns:
        구간이 하나도 없으면 `None`.
    """
    spans = sorted(
        (a["requested_at"], a["completed_at"] or now)
        for a in attempts
        if (executed(a) and a["completed_at"] is not None) or a["status"] == "RUNNING"
        if a["requested_at"] is not None
    )
    if not spans:
        return None
    total = 0.0
    start, end = spans[0]
    for begin, finish in spans[1:]:
        if begin > end:
            total += (end - start).total_seconds()
            start, end = begin, finish
        else:
            end = max(end, finish)
    total += (end - start).total_seconds()
    return round(total * 1000, 3)


def stage_timings(attempts: list[dict[str, Any]], *, now: datetime) -> list[dict[str, Any]]:
    """한 Job 의 칸별 처리 시간. `SCREEN_STAGES` 순서이고 시도가 없는 칸도 한 줄.

    - `processing_ms` 는 대기를 뺀 실제 처리 시간 (`busy_ms`). 시작~종료 벽시계 시간은 두지
      않음. 검수 승인 대기가 섞여 처리 속도 비교에 쓸 수 없기 때문
    - 시작: 컴포넌트에 처음 보낸 시각(`requested_at`). 종료: 열린 시도가 없을 때의 최종
      `completed_at`. 열린 시도가 있으면 `None`
    - 상태는 run 마다 최신 시도로 판정. 재시도 끝에 성공한 run 은 성공
    - 보내지 않고 닫힌 시도(`executed` 가 거짓)는 시각에서 제외. 칸 전체가 그러면 `adopted`
    - `chunk_count` 는 의미 분석 칸만. 최신 시도의 Chunk 수 합. 계보(`info`)가 없는 최신
      시도가 하나라도 있으면 `None`. 다른 칸은 항상 `None`

    Args:
        attempts: 한 Job 의 시도 행. `stage_id` · `run_id` · `attempt_seq` · `status` ·
            `created_at` · `requested_at` · `completed_at` · `info` 를 가진다.
        now: 실행 중인 시도의 처리 시간 기준 시각.
    """
    run_types = {stage.stage_id: stage.run_type for stage in PIPELINE}
    rows: list[dict[str, Any]] = []
    for stage_id in SCREEN_STAGES:
        mine = [a for a in attempts if a["stage_id"] == stage_id]
        latest: dict[str, dict[str, Any]] = {}
        for attempt in mine:
            key = str(attempt["run_id"])
            if key not in latest or attempt["attempt_seq"] > latest[key]["attempt_seq"]:
                latest[key] = attempt
        heads = list(latest.values())
        opened = [a for a in heads if a["status"] in _OPEN]
        completed = [a for a in heads if a["status"] == "COMPLETED"]
        failed = sum(1 for a in heads if a["status"] in ("FAILED", "ABORTED"))

        ran = [a for a in heads if executed(a) or a["status"] in _OPEN]
        starts = [a["requested_at"] for a in ran if a["requested_at"] is not None]
        started_at = min(starts) if starts else None
        ends = [a["completed_at"] for a in ran if a["completed_at"] is not None]
        ended_at = max(ends) if ends and not opened else None

        if not heads:
            status = "not_run"
        elif opened:
            status = "standby" if all(a["status"] == "STANDBY" for a in opened) else "running"
        elif not ran:
            status = "adopted" if completed else "failed"
        elif completed:
            status = "completed"
        else:
            status = "failed"

        processing = None if opened else busy_ms(heads, now=now)

        chunk_count: int | None = None
        if stage_id == "semantic":
            counted = []
            for a in heads:
                info = a.get("info")
                if not isinstance(info, dict):
                    counted.append(None)
                elif "chunk_count" in info:
                    counted.append(info["chunk_count"])
                else:
                    chunks = _chunks(info)
                    counted.append(len(chunks) if chunks is not None else None)
            if counted and all(c is not None for c in counted):
                chunk_count = sum(c for c in counted if c is not None)

        rows.append(
            {
                "stage_id": stage_id,
                "run_type": run_types[stage_id],
                "status": status,
                "started_at": started_at,
                "ended_at": ended_at,
                "processing_ms": processing,
                "runs": len(heads),
                "attempts": sum(a.get("attempt_count", 1) for a in mine),
                "completed_runs": len(completed),
                "failed_runs": failed,
                "open_runs": len(opened),
                "chunk_count": chunk_count,
                "file_count": len({str(a["doc_id"]) for a in heads if a.get("doc_id")}),
            }
        )
    return rows
