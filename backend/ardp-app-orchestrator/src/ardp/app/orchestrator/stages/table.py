"""파이프라인 표 — `(component_id, run)` 의 순서열

- `state.py` = 「어떤 상태가 있나」, 이 파일 = 「순서와 담당」
- 단계 신원은 **`(component_id, run)` 짝**. `ardp-connector` 가 1번·5번에 두 번 나옴
- `sequence_no` 는 표시·정렬용. PK·FK·`run_id` 재료 어디에도 안 씀
- `component_id`(경로·계보에 남는 이름)와 `component`(`.env` 조회 키 어간)는 다른 값
- 상태 전이표가 없는 이유: 상태를 갖는 게 run 하나라 단계마다 전이가 동일

근거: `docs/guide/ardp-app-orchestrator-sdd.md` D-1 · D-2 · D-4.
"""

from __future__ import annotations

from dataclasses import dataclass

from ardp.app.orchestrator.state import RunType

#: `component_id` 로 쓰이는 값 전부. **kebab-case 로 통일** (`OR-202`).
#:
#: - 값은 컴포넌트 «이름». `CONN` · `EXTR` 같은 축약 코드 아님
#: - 산출물 경로가 `/{job_id}/{component_id}/{run_id}/` 라 축약이면 스토리지를
#:   열어 보고 누가 쓴 것인지 알 수 없음
#: - 다른 파일에서 이 문자열을 리터럴로 쓰지 않음
COMPONENT_IDS: tuple[str, ...] = (
    "ardp-app-api",
    "ardp-app-orchestrator",
    "ardp-connector",
    "ardp-core",
    "ardp-extractor",
    "ardp-domain-agent",
    "ardp-governance",
    "ardp-packager",
)


@dataclass(frozen=True, slots=True)
class Stage:
    """파이프라인 1단계. `(component_id, run)` 이 신원."""

    #: 표시·정렬용 번호. **식별자 아님.**
    sequence_no: int

    #: 컴포넌트 «이름». `pipeline_run.component_id` · 산출물 경로 · `run_id` 재료.
    component_id: str

    #: 컴포넌트가 여는 모듈 이름 → `POST /{run}/execute` 의 경로 세그먼트.
    run: str

    #: `.env` 조회 키 어간. `settings.{component}_url` · `in_flight_limit_{component}`.
    #: 빈 값 = 「아직 담당 없음」. 감추지 않음 — 「없다」와 「깨졌다」는 다른 사건.
    component: str

    #: 이 단계 run 1건의 묶음 단위. 문자열이고 key 아님 (`state.RunType`).
    #: `n-file` 은 배리어 — Job 의 앞단계가 «전부» 끝나야 1건이 생김.
    run_type: str = RunType.ONE_FILE


#: 파이프라인 전부. 여기 없는 단계는 안 일어남.
#:
#: `ardp-connector` 가 두 번 나오는 것이 이 표의 핵심 — 수집(`main`)과
#: 목적지 전송(`deliver`)은 같은 컴포넌트의 다른 모듈이고, `run` 이 둘을 가름.
#: packager 는 번들을 스토리지에 놓는 데서 끝나므로 5번이 없으면 팩이 고객에게 안 감.
PIPELINE: tuple[Stage, ...] = (
    Stage(1, "ardp-connector", "main", "connector", RunType.ONE_FILE),
    Stage(2, "ardp-extractor", "main", "extractor", RunType.ONE_FILE),
    Stage(3, "ardp-domain-agent", "main", "domain_agent", RunType.N_FILE),
    Stage(4, "ardp-packager", "main", "packager", RunType.N_FILE),
    Stage(5, "ardp-connector", "deliver", "connector", RunType.N_FILE),
)

_BY_KEY: dict[tuple[str, str], Stage] = {(s.component_id, s.run): s for s in PIPELINE}


def first_stage() -> Stage:
    """Job 시작 시 이 단계의 run 부터 생성."""
    return PIPELINE[0]


def stage_of(component_id: str, run: str) -> Stage | None:
    """그 짝이 표에 있나. 없으면 `None` — 「내 일 아님」과 「고장」은 별개."""
    return _BY_KEY.get((component_id, run))


def next_stage(component_id: str, run: str) -> Stage | None:
    """이 단계 다음. 없으면 파이프라인 끝."""
    for before, after in zip(PIPELINE, PIPELINE[1:], strict=False):
        if before.component_id == component_id and before.run == run:
            return after
    return None


# ── 결과 ─────────────────────────────────────────────────────────────


@dataclass(slots=True)
class StageResult:
    """단계 런 1회의 성적표. Dagster 가 메타데이터로 기록."""

    stage: str
    claimed: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    note: str = ""

    def __str__(self) -> str:
        parts = [f"claimed={self.claimed}", f"ok={self.succeeded}"]
        if self.failed:
            parts.append(f"failed={self.failed}")
        if self.skipped:
            parts.append(f"skipped={self.skipped}")
        if self.note:
            parts.append(self.note)
        return f"{self.stage}: " + " ".join(parts)


__all__ = [
    "COMPONENT_IDS",
    "PIPELINE",
    "Stage",
    "StageResult",
    "first_stage",
    "next_stage",
    "stage_of",
]
