"""Read step timing measurements from completed run lineage."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def duration_ms(step: dict[str, Any]) -> float | None:
    value = step.get("duration_ms")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        start = datetime.fromisoformat(step["started_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(step["ended_at"].replace("Z", "+00:00"))
        return round((end - start).total_seconds() * 1000, 3)
    except (KeyError, AttributeError, TypeError, ValueError):
        return None


def model_names(step: dict[str, Any]) -> str:
    models = step.get("models")
    if isinstance(models, list):
        names = [name for name in models if isinstance(name, str) and name]
        if names:
            return " | ".join(names)
    return "UNRECORDED"


def chunk_run_for_run(run: dict[str, Any]) -> dict[str, Any] | None:
    """One semantic document run: chunk count versus total processing time."""
    info = run.get("info")
    if run.get("stage") != "semantic" or not isinstance(info, dict):
        return None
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
    elapsed = duration_ms(info)
    if not isinstance(chunks, list) or elapsed is None or elapsed < 0:
        return None
    names = {
        name
        for chunk in chunks
        if isinstance(chunk, dict)
        for step in (chunk.get("steps") or [])
        if isinstance(step, dict)
        for name in (step.get("models") or [])
        if isinstance(name, str) and name
    }
    return {
        "job_id": run["job_id"],
        "run_id": str(run["run_id"]),
        "attempt_seq": run["attempt_seq"],
        "doc_id": str(run["doc_id"] or ""),
        "chunk_count": len(chunks),
        "duration_ms": elapsed,
        "models": sorted(names),
    }


def points_for_run(run: dict[str, Any]) -> list[dict[str, Any]]:
    info = run.get("info")
    if not isinstance(info, dict):
        return []
    stage = run["stage"]
    result: list[dict[str, Any]] = []
    if stage == "extract":
        steps = info.get("steps")
        if not isinstance(steps, list):
            return []
        for step in steps:
            if not isinstance(step, dict) or not step.get("name"):
                continue
            elapsed = duration_ms(step)
            if elapsed is None or elapsed < 0:
                continue
            result.append(
                {
                    "stage": stage,
                    "job_id": run["job_id"],
                    "run_id": str(run["run_id"]),
                    "attempt_seq": run["attempt_seq"],
                    "doc_id": str(run["doc_id"] or ""),
                    "chunk_no": None,
                    "section_id": None,
                    "section_piece": None,
                    "step": step["name"],
                    "models": model_names(step),
                    "duration_ms": elapsed,
                }
            )
        return result

    steps = info.get("steps")
    if not isinstance(steps, list):
        return []
    chunks = next(
        (
            step.get("chunks")
            for step in steps
            if isinstance(step, dict) and step.get("name") == "chunks"
        ),
        None,
    )
    if not isinstance(chunks, list):
        return []
    pieces: dict[str, int] = {}
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        section_id = str(chunk.get("sec_id") or "")
        pieces[section_id] = pieces.get(section_id, 0) + 1
        nested = chunk.get("steps")
        if not isinstance(nested, list):
            continue
        for step in nested:
            if not isinstance(step, dict) or not step.get("name"):
                continue
            elapsed = duration_ms(step)
            if elapsed is None or elapsed < 0:
                continue
            result.append(
                {
                    "stage": stage,
                    "job_id": run["job_id"],
                    "run_id": str(run["run_id"]),
                    "attempt_seq": run["attempt_seq"],
                    "doc_id": str(run["doc_id"] or ""),
                    "chunk_no": chunk.get("chunk"),
                    "section_id": section_id,
                    "section_piece": pieces[section_id],
                    "step": step["name"],
                    "models": model_names(step),
                    "duration_ms": elapsed,
                }
            )
    return result
