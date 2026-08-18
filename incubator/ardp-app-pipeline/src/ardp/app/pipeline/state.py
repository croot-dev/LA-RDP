"""상태 머신 — 이 모듈의 «단일 진실».

파일명이 `domain.py`가 아니라 `state.py`인 이유: ARDP 안에서 "domain"은
`DomainAgentPort`(의미·관계를 추출하는 AI 에이전트, `ardp-domain-agent`)를
가리키는 실제 컴포넌트 이름으로 이미 쓰인다. 이 모듈은 그것과 무관한, DDD의
"Domain Layer"(인프라에 안 얽힌 순수 상태·전이 로직) 개념일 뿐이라 이름이
겹치지 않게 `state.py`로 뒀다.

상태 머신·전이표·선점 규칙, 세 표가 여기 한 곳으로 접힌다. 세 표가 각각
코드 다른 곳에 흩어져 있으면 서로 어긋나도 아무도 실패하지 않는다.

  · 상태 하나가 두 뜻을 겸한다 — 「앞 단계의 완료」이자 「다음 단계의 대기」
  · 「진행중」 상태를 만들지 않는다. 그 정보는 `claimed_at` 컬럼이 담는다
  · 단계는 다음 단계를 «호출하지 않는다». 연결은 DB 의 status 안에 있다

⚠️ **한 곳만 이 원칙을 어긴다 — `job_finalize`.** 원래는 「배리어 없음」을
못박았다(파일 하나가 나머지 전체를 막지 않는다. Job 하나에 파일이
1만~100만 건이라, 가장 느린 파일 하나가 전체 배포를 막는 것을 피하려고 파일
단위로 갔다). 그런데 실제 요구는 「Job 하나 = 배포 단위 하나」였다 — Job 의
모든 파일이 끝나야 하나로 묶어 보낸다.

그래서 파일 단위 컨베이어는 `ANALYZED`(또는 `FAILED`)에서 멈춘다. 그 뒤는
`stages/finalize.py` 가 **Job 단위로** 다시 집어서, 성공한 파일들만 하나의
번들에 담고 실패한 파일은 사유만 manifest 에 적어 배포한다.

대가는 그대로 남는다 — Job 의 파일 하나가 3시간 타임아웃까지 버티면 나머지
999건의 배포도 그만큼 늦어진다. 이건 실수가 아니라 명시적으로 요청받은
트레이드오프다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Status(StrEnum):
    """`ardp.pipeline_file.status`."""

    DISCOVERED = "DISCOVERED"  # 등록됨 · 수집 대기
    INGESTED = "INGESTED"  # 원본 확보 · 추출제출 대기
    EXTRACT_SUBMITTED = "EXTRACT_SUBMITTED"  # 외주에 맡김 · 응답 대기
    EXTRACTED = "EXTRACTED"  # 정형 산출물 확보 · 분석제출 대기
    ANALYZE_SUBMITTED = "ANALYZE_SUBMITTED"  # 분석 의뢰함 · 응답 대기
    ANALYZED = "ANALYZED"  # 분석 산출물 확보 · Job 전체 완료 대기
    DELIVERED = "DELIVERED"  # Job 단위 번들에 실려 배포됨
    FAILED = "FAILED"  # 재시도 한계 초과


#: 파일 단위 컨베이어가 멈추는 상태. ANALYZED 는 «끝났다»가 아니라 «Job 의
#: 나머지 파일들을 기다린다»는 뜻이다 — ANALYZED → DELIVERED 전이는 파일 단위
#: Stage 가 아니라 `job_finalize` 가 Job 전체를 보고 한 번에 한다.
TERMINAL: frozenset[Status] = frozenset({Status.ANALYZED, Status.DELIVERED, Status.FAILED})


class Step(StrEnum):
    """`ardp.pipeline_file_event.step` — 리니지의 단위.

    상태(9개)보다 적다. 제출과 폴링은 «같은 단계의 시작과 끝»이라
    이벤트에서는 하나로 접힌다 — `extract` 하나에 STARTED · SUCCEEDED 두 행.
    """

    DISCOVER = "discover"
    INGEST = "ingest"
    EXTRACT = "extract"
    ANALYZE = "analyze"
    PACKAGE = "package"
    DELIVER = "deliver"


class EventStatus(StrEnum):
    STARTED = "STARTED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class JobStatus(StrEnum):
    #: 등록만 됐고 아직 실행되지 않았다. UI 의 "apply" 가 여기서 멈춘다 —
    #: discover 의 대기열 쿼리가 이 상태의 Job 은 집어가지 않는다.
    #: 사용자의 "start" 가 RUNNING 으로 전이시킨다.
    DRAFT = "DRAFT"

    RUNNING = "RUNNING"

    #: `job_finalize` 가 이 Job 을 «집었다»는 표시. 선점과 같은 역할이다 —
    #: 짧게 커밋해 두 런이 같은 Job 을 동시에 묶지 못하게 막는다. 크래시로
    #: 여기 갇히면 stale_claim_minutes 가 지난 뒤 다시 후보가 된다.
    FINALIZING = "FINALIZING"

    DONE = "DONE"
    CANCELED = "CANCELED"


# ── 단계 표 ──────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Stage:
    """단계 하나. Dagster job 하나와 1:1 로 대응한다.

    `consumes` → `produces` 가 곧 상태 전이이고, 이 dataclass 의 목록이
    파이프라인 전체다. 순서는 코드가 아니라 이 표가 정한다.
    """

    name: str
    step: Step
    consumes: Status
    produces: Status

    #: 처리가 길거나 «중복 실행이 비싼» 단계만 선점한다.
    claims: bool

    #: 소스 세션 상한이 걸리는 단계는 커넥션 단위로 런을 나눈다.
    per_connection: bool = False

    #: 우리 시스템 밖과 통신하는가. 8개 중 6개가 그렇다.
    external: bool = False

    #: 외주 in-flight 예산을 소비하는 제출 단계인가.
    consumes_budget: bool = False


#: **파일 단위 컨베이어의 전부.** 여기 없는 전이는 일어나지 않는다.
#: `package` · `deliver` 는 여기 없다 — Job 전체를 보고 한 번에 하는
#: `stages/finalize.py: job_finalize()` 로 옮겨갔다 (파일 단위 Stage 가 아니다).
STAGES: tuple[Stage, ...] = (
    Stage(
        name="discover",
        step=Step.DISCOVER,
        consumes=Status.DISCOVERED,  # job_file 을 소비한다 — 아래 주석 참고
        produces=Status.DISCOVERED,
        claims=False,  # DB 안에서만 움직인다. 트랜잭션 잠금으로 충분
    ),
    Stage(
        name="ingest",
        step=Step.INGEST,
        consumes=Status.DISCOVERED,
        produces=Status.INGESTED,
        claims=True,  # 중복 다운로드 방지
        per_connection=True,  # FTP 동시 접속 상한
        external=True,
    ),
    Stage(
        name="extract_submit",
        step=Step.EXTRACT,
        consumes=Status.INGESTED,
        produces=Status.EXTRACT_SUBMITTED,
        claims=True,  # 중복 제출 = 외주 비용 2배
        external=True,
        consumes_budget=True,
    ),
    Stage(
        name="extract_poll",
        step=Step.EXTRACT,
        consumes=Status.EXTRACT_SUBMITTED,
        produces=Status.EXTRACTED,
        claims=False,  # 벌크 조회라 수 초에 끝난다
        external=True,
    ),
    Stage(
        name="analyze_submit",
        step=Step.ANALYZE,
        consumes=Status.EXTRACTED,
        produces=Status.ANALYZE_SUBMITTED,
        claims=True,
        external=True,
        consumes_budget=True,
    ),
    Stage(
        name="analyze_poll",
        step=Step.ANALYZE,
        consumes=Status.ANALYZE_SUBMITTED,
        produces=Status.ANALYZED,
        claims=False,
        external=True,
    ),
)

STAGE_BY_NAME: dict[str, Stage] = {s.name: s for s in STAGES}

#: `discover` 는 pipeline_file 을 «만드는» 단계라 consumes 가 다른 뜻이다.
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


# ── 행 ───────────────────────────────────────────────────────────────
# DB 행을 그대로 옮긴 것이 아니라 «단계가 실제로 읽는 필드»만 담는다.


@dataclass(slots=True)
class Connection:
    """`ardp.source_connection` 의 읽기 전용 투영.

    Data Connector 소유이므로 이 모듈은 «읽기만» 한다. 컬럼이 바뀌면 여기도
    함께 고쳐야 한다 — 사실상 API 계약이다.
    """

    connection_id: int
    name: str
    source_type: str
    config: dict
    is_enabled: bool = True


@dataclass(slots=True)
class Job:
    job_id: int
    title: str
    status: JobStatus
    dest_type: str
    dest_config: dict
    file_count: int
    #: `job_finalize` 가 채운다. Job 전체 번들이 실제로 놓인 목적지 위치.
    delivered_uri: str | None = None


@dataclass(slots=True)
class JobFile:
    """등록 대기열의 한 줄. 스캔 결과의 스냅샷이다."""

    job_file_id: int
    job_id: int
    connection_id: int
    source: str
    source_uri: str
    source_version: str
    size_bytes: int | None = None
    modified_at: datetime | None = None
    scan_file_id: int | None = None


@dataclass(slots=True)
class PipelineFile:
    """파일의 현재 상태. 파이프라인의 단일 진실 원천."""

    file_id: int
    job_id: int | None
    connection_id: int | None
    source: str
    source_uri: str
    status: Status

    source_version: str | None = None
    size_bytes: int | None = None

    raw_uri: str | None = None
    extract_uri: str | None = None
    analyze_uri: str | None = None
    bundle_uri: str | None = None
    delivered_uri: str | None = None

    extract_job_ref: str | None = None
    analyze_job_ref: str | None = None

    attempt_count: int = 0
    error: str | None = None


@dataclass(slots=True)
class FileEvent:
    """리니지 한 행. `lineage.json` 의 `step[]` 원소가 된다."""

    file_id: int
    step: Step
    status: EventStatus
    input_uri: list[str] = field(default_factory=list)
    output_uri: list[str] = field(default_factory=list)
    external_job_ref: str | None = None
    component_version: str | None = None
    dagster_run_ref: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)
    occurred_at: datetime | None = None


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


@dataclass(slots=True)
class JobFinalizeResult:
    """`job_finalize` 한 건의 성적표. `StageResult` 와 다른 이유는 단위가
    파일이 아니라 Job 이라서다 — claimed 가 아니라 job_id 하나를 가리킨다.
    """

    job_id: int
    delivered_count: int = 0
    failed_count: int = 0
    bundle_uri: str | None = None

    def __str__(self) -> str:
        return (
            f"job_finalize: job_id={self.job_id} "
            f"delivered={self.delivered_count} failed={self.failed_count}"
            + (f" bundle={self.bundle_uri}" if self.bundle_uri else "")
        )
