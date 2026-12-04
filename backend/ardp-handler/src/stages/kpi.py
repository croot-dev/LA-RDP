"""컴포넌트별 KPI. 대시보드 카드 한 장이 컴포넌트 하나.

재료는 전부 handler DB. 컴포넌트에 묻지 않음. 외주 이미지에 통계 조회가 없고, 형제
컴포넌트가 다운됐을 때 대시보드까지 비면 안 되기 때문.

- 건수(완료 · 실패 · 처리 중 · 대기)와 처리 시간은 `orc_run` 의 상태와 시각
- 내용 수치(용량 · 파일 수 · Claim 수 등)는 콜백이 `status_msg` 에 실은 계보 정보. 형식이
  컴포넌트 소관이라 없을 수 있음. 없으면 0 이 아니라 `None`. 0 은 집계 결과가 없음, `None` 은
  집계 불가

카드 단위는 `Stage.component`(`.env` 조회 키 어간, 컨테이너 하나). 의미 분석과 관계 분석은
카탈로그에 둘이지만 컨테이너가 하나라 카드도 하나.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .table import PIPELINE, Stage

#: 값의 단위. 화면이 서식을 고르는 기준.
COUNT = "count"
BYTES = "bytes"
PERCENT = "percent"
SECONDS = "seconds"
RATIO = "ratio"

#: 모듈 하나의 집계 한 줄. `Transitions.module_stats()` 의 값.
Stats = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Kpi:
    """지표 하나. `value` 가 `None` 이면 재료가 없어 집계 불가."""

    key: str
    value: float | None
    unit: str


@dataclass(frozen=True, slots=True)
class Card:
    """컴포넌트 하나의 카드."""

    component: str
    component_nms: tuple[str, ...]
    completed: int
    failed: int
    running: int
    waiting: int
    kpis: tuple[Kpi, ...] = field(default_factory=tuple)


def cards(
    stats: Mapping[tuple[str, str], Stats], *, last_pack: Mapping[str, Any] | None = None
) -> list[Card]:
    """파이프라인 표 순서대로 컴포넌트마다 카드 한 장.

    `stats` 에 없는 모듈은 run 이 없는 것으로 간주. 건수는 0, 내용 수치는 `None`.

    Args:
        stats: `(component_nm, module_nm)` 별 집계 (`Transitions.module_stats()`).
        last_pack: 마지막 봉인 콜백의 계보 정보. 패키저 카드의 팩 크기 · 문서 수 재료.
    """
    made: list[Card] = []
    for component in dict.fromkeys(stage.component for stage in PIPELINE):
        stages = [stage for stage in PIPELINE if stage.component == component]
        rows = [stats.get((stage.component_nm, stage.module_nm), {}) for stage in stages]
        build = _BUILDERS.get(component)
        made.append(
            Card(
                component=component,
                component_nms=tuple(dict.fromkeys(stage.component_nm for stage in stages)),
                completed=_total(rows, "completed"),
                failed=_total(rows, "failed"),
                running=_total(rows, "running"),
                waiting=_total(rows, "waiting"),
                kpis=tuple(build(_by_module(stages, rows), last_pack)) if build else (),
            )
        )
    return made


def _by_module(stages: Sequence[Stage], rows: Sequence[Stats]) -> dict[str, Stats]:
    return {stage.module_nm: row for stage, row in zip(stages, rows, strict=True)}


def _total(rows: Sequence[Stats], key: str) -> int:
    return sum(int(row.get(key) or 0) for row in rows)


def _count(row: Stats, key: str) -> float:
    return float(row.get(key) or 0)


def _reported(row: Stats, key: str) -> float | None:
    """콜백이 실어 보낸 값의 합. 한 건도 안 실었으면 `None`."""
    value = row.get(key)
    return None if value is None else float(value)


def _seconds(row: Stats, key: str) -> float | None:
    value = _reported(row, key)
    return None if value is None else round(value, 1)


def _percent(part: float, whole: float) -> float | None:
    return None if whole <= 0 else round(part * 100 / whole, 1)


def _per(total: float | None, count: float) -> float | None:
    return None if total is None or count <= 0 else round(total / count, 2)


def _success_rate(row: Stats) -> float | None:
    done = _count(row, "completed")
    return _percent(done, done + _count(row, "failed"))


def _connector(modules: Mapping[str, Stats], _: Mapping[str, Any] | None) -> list[Kpi]:
    row = modules.get("main", {})
    return [
        Kpi("documents_collected", _count(row, "completed"), COUNT),
        Kpi("collect_failed", _count(row, "failed"), COUNT),
        Kpi("bytes_collected", _reported(row, "size_bytes"), BYTES),
        Kpi("success_rate", _success_rate(row), PERCENT),
    ]


def _extractor(modules: Mapping[str, Stats], _: Mapping[str, Any] | None) -> list[Kpi]:
    row = modules.get("main", {})
    return [
        Kpi("documents_extracted", _count(row, "completed"), COUNT),
        Kpi("extract_failed", _count(row, "failed"), COUNT),
        Kpi("files_produced", _reported(row, "file_count"), COUNT),
        Kpi("bytes_produced", _reported(row, "total_size"), BYTES),
        Kpi("avg_seconds", _seconds(row, "avg_seconds"), SECONDS),
        Kpi("success_rate", _success_rate(row), PERCENT),
    ]


def _dce(modules: Mapping[str, Stats], _: Mapping[str, Any] | None) -> list[Kpi]:
    semantic = modules.get("semantic_analysis", {})
    relation = modules.get("relation_analysis", {})
    analyzed = _count(semantic, "completed")
    claims = _reported(semantic, "claims")
    return [
        Kpi("documents_analyzed", analyzed, COUNT),
        Kpi("claims", claims, COUNT),
        Kpi("claims_per_document", _per(claims, analyzed), RATIO),
        Kpi("terms", _reported(semantic, "terms"), COUNT),
        Kpi("entities", _reported(semantic, "entities"), COUNT),
        Kpi("fields", _reported(semantic, "fields"), COUNT),
        Kpi("relation_pairs", _reported(relation, "pairs_total"), COUNT),
        Kpi("relation_pairs_judged", _reported(relation, "pairs_judged"), COUNT),
        Kpi("avg_seconds", _seconds(semantic, "avg_seconds"), SECONDS),
        Kpi("success_rate", _success_rate(semantic), PERCENT),
    ]


def _packager(modules: Mapping[str, Stats], last_pack: Mapping[str, Any] | None) -> list[Kpi]:
    sealed = modules.get("bundling", {})
    published = modules.get("publishing", {})
    return [
        Kpi("packs_sealed", _count(sealed, "completed"), COUNT),
        Kpi("packs_published", _count(published, "completed"), COUNT),
        Kpi("publish_failed", _count(published, "failed"), COUNT),
        Kpi("delivery_success_rate", _success_rate(published), PERCENT),
        Kpi("last_pack_bytes", _pack_bytes(last_pack), BYTES),
        Kpi("last_pack_documents", _pack_documents(last_pack), COUNT),
    ]


def _number(value: Any) -> float | None:
    """수이면 `float`, 아니면 `None`. JSON 의 `true` 가 1 로 집계되지 않게 `bool` 은 제외."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _pack_bytes(info: Mapping[str, Any] | None) -> float | None:
    """봉인 콜백의 대표 산출물(팩 파일) 크기."""
    outputs = (info or {}).get("outputs")
    if not isinstance(outputs, list):
        return None
    for output in outputs:
        if isinstance(output, dict) and output.get("role") == "primary":
            return _number(output.get("bytes"))
    return None


def _pack_documents(info: Mapping[str, Any] | None) -> float | None:
    """봉인이 팩에 담은 문서 수. 콜백의 `inputs[0].documents`."""
    inputs = (info or {}).get("inputs")
    if not isinstance(inputs, list) or not inputs or not isinstance(inputs[0], dict):
        return None
    return _number(inputs[0].get("documents"))


_BUILDERS: dict[str, Callable[[Mapping[str, Stats], Mapping[str, Any] | None], list[Kpi]]] = {
    "connector": _connector,
    "extractor": _extractor,
    "dce": _dce,
    "packager": _packager,
}

__all__ = ["BYTES", "COUNT", "PERCENT", "RATIO", "SECONDS", "Card", "Kpi", "cards"]
