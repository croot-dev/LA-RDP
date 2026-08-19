"""전이표 — **어느 상태에서 어느 상태로, 누가 옮기는가.**

`ardp.core.contract` 가 「어떤 상태가 있는가」를 정하고, 이 표가 「그 사이를
누가 잇는가」를 정한다. 둘을 나눈 이유는 **아는 범위가 다르기** 때문이다 —
상태 이름은 여섯 컴포넌트가 전부 알아야 하지만, 전이표는 오케스트레이터
혼자 안다. core 에 두면 core 가 실행을 알게 되고 규칙 1·3 이 깨진다.

── 세 표가 한 곳에 접힌다 ──────────────────────────────────────────
상태 머신 · 전이표 · 선점 규칙. 흩어져 있으면 서로 어긋나도 아무도 실패하지 않는다.

⚠️ **한 곳만 원칙을 어긴다 — 배리어.** 파일 단위 컨베이어는 `ANALYZED` 에서
멈추고, 그 뒤는 Job 전체를 보고 한 번에 한다. 「Job 하나 = 배포 단위 하나」가
명시적으로 요청받은 요구라서다. 대가도 그대로다 — Job 의 파일 하나가 타임아웃까지
버티면 나머지 전체의 배포가 그만큼 늦어진다 (ADR 0012 §1).
"""

from __future__ import annotations

from dataclasses import dataclass

from ardp.core.contract import Status, Step


@dataclass(frozen=True, slots=True)
class Stage:
    """단계 하나. Dagster job 하나와 1:1 로 대응한다.

    `consumes` → `produces` 가 곧 상태 전이이고, 이 dataclass 의 목록이
    파이프라인 전체다. **순서는 코드가 아니라 이 표가 정한다.**
    """

    name: str
    step: Step
    consumes: Status
    produces: Status

    #: 처리가 길거나 «중복 실행이 비싼» 단계만 선점한다.
    claims: bool

    #: 소스 세션 상한이 걸리는 단계는 커넥션 단위로 런을 나눈다.
    per_connection: bool = False

    #: 우리 시스템 밖과 통신하는가.
    external: bool = False

    #: 컴포넌트 in-flight 예산을 소비하는 제출 단계인가.
    consumes_budget: bool = False

    #: 어느 컴포넌트가 담당하는가. 빈 값은 **「아직 담당이 없다」**를 뜻한다 —
    #: 감추면 「구현됐는데 안 도는 것」처럼 보인다 (ADR 0005 §4 의 연장).
    component: str = ""


#: **파일 단위 컨베이어의 전부.** 여기 없는 전이는 일어나지 않는다.
#: `package` · `deliver` 는 여기 없다 — Job 전체를 보고 한 번에 하는 배리어로 갔다.
STAGES: tuple[Stage, ...] = (
    Stage(
        name="discover",
        step=Step.DISCOVER,
        consumes=Status.DISCOVERED,  # job_file 을 소비한다 — 아래 CREATES_ROWS 참고
        produces=Status.DISCOVERED,
        claims=False,  # DB 안에서만 움직인다. 트랜잭션 잠금으로 충분
    ),
    Stage(
        name="ingest",
        step=Step.INGEST,
        consumes=Status.DISCOVERED,
        produces=Status.INGESTED,
        claims=True,  # 중복 다운로드 방지
        per_connection=True,  # 소스 동시 접속 상한
        external=True,
        component="connector",
    ),
    Stage(
        name="extract_submit",
        step=Step.EXTRACT,
        consumes=Status.INGESTED,
        produces=Status.EXTRACT_SUBMITTED,
        claims=True,  # 중복 제출 = 외주 비용 2배
        external=True,
        consumes_budget=True,
        component="extractor",
    ),
    Stage(
        name="extract_poll",
        step=Step.EXTRACT,
        consumes=Status.EXTRACT_SUBMITTED,
        produces=Status.EXTRACTED,
        claims=False,  # 벌크 조회라 수 초에 끝난다
        external=True,
        component="extractor",
    ),
    Stage(
        name="analyze_submit",
        step=Step.ANALYZE,
        consumes=Status.EXTRACTED,
        produces=Status.ANALYZE_SUBMITTED,
        claims=True,
        external=True,
        consumes_budget=True,
        component="domain_agent",
    ),
    Stage(
        name="analyze_poll",
        step=Step.ANALYZE,
        consumes=Status.ANALYZE_SUBMITTED,
        produces=Status.ANALYZED,
        claims=False,
        external=True,
        component="domain_agent",
    ),
)

STAGE_BY_NAME: dict[str, Stage] = {s.name: s for s in STAGES}

#: `discover` 는 `pipeline_file` 을 «만드는» 단계라 `consumes` 가 다른 뜻이다.
#: 상태를 소비하지 않고 `job_file.registered_at IS NULL` 을 소비한다.
#: 체인 검사에서 뺀다.
CREATES_ROWS = "discover"


def conveyor() -> tuple[Stage, ...]:
    """`discover` 를 뺀 «전이 사슬». 앞 단계의 produces 가 뒤 단계의 consumes 다."""
    return tuple(s for s in STAGES if s.name != CREATES_ROWS)


def stage_consuming(status: Status) -> Stage | None:
    """이 상태의 파일을 집어갈 단계. 없으면 그 상태는 대기열이 아니다."""
    for stage in conveyor():
        if stage.consumes is status:
            return stage
    return None


# ── 결과 ─────────────────────────────────────────────────────────────


@dataclass(slots=True)
class StageResult:
    """단계 런 하나의 성적표. Dagster 가 이것을 메타데이터로 찍는다."""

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
    "CREATES_ROWS",
    "STAGE_BY_NAME",
    "STAGES",
    "Stage",
    "StageResult",
    "conveyor",
    "stage_consuming",
]
