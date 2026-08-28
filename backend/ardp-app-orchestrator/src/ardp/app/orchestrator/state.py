"""상태 기계 — 오케스트레이터가 소유하는 상태와 행

- 관리 ID 3개: `job_id` · `component_id` · `run_id` (interface.md §1)
- 상태를 갖는 것은 `pipeline_run` 하나. 두 곳이면 갈리고, 갈리면 실행해 봐야 판별 가능
- 다음 단계 = 행 INSERT. 앞 run 이 COMPLETED 되는 같은 트랜잭션에서 처리
- `REQUESTED` 가 곧 대기열. 제출 실패해도 되돌릴 것 없음
- `file_id` 는 축이 아님. 파일은 run 의 «대상»이고 상태 없음
- `parse_or_none()` 은 모르는 값에 `None`. 롤링 중 구·신 컴포넌트가 같이 뜸

단계 순서·담당은 `stages/table.py`, 근거는 `docs/adr/0003-orchestrator.md`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TypeVar

_E = TypeVar("_E", bound=StrEnum)


def parse_or_none(enum: type[_E], raw: str | None) -> _E | None:
    """모르는 값이면 `None`. 예외 없음 — 담당이 아닌 것과 고장은 별개."""
    if raw is None:
        return None
    try:
        return enum(raw)
    except ValueError:
        return None


class RunStatus(StrEnum):
    """`pipeline_run.status` — 상태를 갖는 유일한 축

    | interface.md 용어 | 값 | 전이 주체 |
    |---|---|---|
    | 작업등록 | `REQUESTED` | `plan_job()` · 앞 run 의 콜백(`open_next`) |
    | 작업요청 | `RUNNING` | `run_submit()` — 202 수신 후 |
    | 작업완료 | `COMPLETED` · `FAILED` · `ABORTED` | 콜백 · 타임아웃 스윕 |
    """

    #: 보내기 «전». 이것이 곧 대기열. 제출이 일시 실패해도 되돌릴 것 없음.
    REQUESTED = "REQUESTED"

    #: 202 수신. 컨테이너가 처리 중.
    RUNNING = "RUNNING"

    COMPLETED = "COMPLETED"

    #: 실패 «확정». `Permanent` 1회 · 재시도 한계 초과 · 타임아웃 한계 초과.
    FAILED = "FAILED"

    #: 우리가 접음 — Job 취소. 컨테이너 실패 아님.
    ABORTED = "ABORTED"

    @classmethod
    def parse(cls, raw: str | None) -> RunStatus | None:
        return parse_or_none(cls, raw)


#: 아직 답 대기 중. 스윕 대상이자 in-flight 예산의 분모.
RUN_OPEN: frozenset[RunStatus] = frozenset({RunStatus.REQUESTED, RunStatus.RUNNING})

#: 더 안 움직이는 상태.
RUN_TERMINAL: frozenset[RunStatus] = frozenset(
    {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.ABORTED}
)


class RunType:
    """`pipeline_run.run_type` — run 1건의 묶음 단위

    - interface.md §1: 「`1-file, n-file, api, block, section` 등 다양한 값」·「key 아님」
    - enum 아님. 그냥 `str`. 검증 안 함
    - 아래 상수는 «지금 쓰는 값»이지 허용 목록 아님
    - enum 이던 시절 사고: 미등록 값 1개에 `RunLevel(row[...])` 가 터져 프로세스 정지
    """

    ONE_FILE = "1-file"  # 파일 1개 — connector/main · extractor/main
    N_FILE = "n-file"  # Job 전체 묶음 — domain-agent · packager · connector/deliver
    API = "api"  # 호출 1건
    BLOCK = "block"  # 파일 «안»의 블록. 위치는 locator 가 지정
    SECTION = "section"  # 파일 «안»의 절

    #: `demo` 출력용. 검증에 미사용.
    KNOWN: tuple[str, ...] = (ONE_FILE, N_FILE, API, BLOCK, SECTION)


class EventStatus(StrEnum):
    STARTED = "STARTED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class JobStatus(StrEnum):
    """지시서 생애

    - `DRAFT → RUNNING` 은 사용자가 「시작」을 누를 때. 자동 승격 없음
    - `RUNNING → DONE` 은 `settle_job()`. Job 의 run 이 전부 terminal 인 순간
    - `RUNNING → FAILED` 는 `abort_job()`. 대상 0건 · 목적지 없음
    """

    #: 등록만 된 상태. 화면의 「저장」이 여기서 멈춤.
    DRAFT = "DRAFT"

    #: 실행 중. `activate_jobs` 센서가 이 상태의 Job 을 집어 첫 단계 run 생성.
    RUNNING = "RUNNING"

    #: 배리어 선점 표시. 지금 코드는 쓰지 않음 — `n-file` 배리어를 run 행의
    #: `ON CONFLICT` 로 막으므로 Job 을 잠글 이유가 없음 (`OR-204`).
    FINALIZING = "FINALIZING"

    DONE = "DONE"

    #: 열어 둘 이유가 없어 우리가 닫음. 사유는 `job.error`.
    FAILED = "FAILED"

    CANCELED = "CANCELED"

    @classmethod
    def parse(cls, raw: str | None) -> JobStatus | None:
        return parse_or_none(cls, raw)


class Direction(StrEnum):
    """connection 의 흐름 방향

    source 와 destination 은 같은 드라이버의 두 방향. 다른 건 화살표뿐 (ADR 0014).
    """

    INBOUND = "inbound"  # 원천 — 옛 source
    OUTBOUND = "outbound"  # 목적지 — 옛 destination

    @classmethod
    def parse(cls, raw: str | None) -> Direction | None:
        return parse_or_none(cls, raw)


# ── 행 ───────────────────────────────────────────────────────────────
# DB 행 전체가 아니라 «코드가 실제로 읽는 필드»만 담음.
#
# ⚠️ 새 필드는 기본값 필수. 롤링 중 구 컴포넌트가 보낸 값에 그 필드가 없어도
#    신 컴포넌트가 읽을 수 있어야 함.


@dataclass(slots=True)
class Connection:
    """바깥과 맺은 연결. `ardp-connector` 소유, 나머지는 읽기만."""

    connection_id: int
    name: str
    connection_type: str  # ftp · sftp · nas · s3 · db · file
    direction: Direction
    config: dict = field(default_factory=dict)
    is_enabled: bool = True


@dataclass(slots=True)
class Job:
    """배포 지시서. `ardp-app-orchestrator` 소유."""

    job_id: int
    title: str
    status: JobStatus
    #: 우리가 Job 을 닫은 사유. 대상 0건 · 목적지 없음 (`abort_job`).
    error: str | None = None
    #: **사용자가 고른 실행 옵션.** 컴포넌트의 `parameters` 로 그대로 넘어감.
    #: 우리는 해석하지 않고 전달만 함 — 안에 든 것은 «남의» 어휘.
    parameters: dict = field(default_factory=dict)
    #: ── 아래 둘은 «컬럼이 아니라 계산값»이다 ──────────────────────
    #: 조회 때 질의로 채워짐. `job` 에 복사해 두면 원본이 바뀌는 순간 갈림.
    #: `file_count`    = `job_file` 을 센 값
    #: `delivered_uri` = `deliver` run 의 `result_uri`
    file_count: int = 0
    delivered_uri: str | None = None
    created_at: datetime | None = None

    @property
    def destination_connection_id(self) -> int | None:
        """`parameters` 안의 목적지. 없으면 `deliver` 를 시작할 수 없음."""
        value = self.parameters.get("destination_connection_id")
        return int(value) if value is not None else None


@dataclass(slots=True)
class JobFile:
    """Job 의 대상 원장 1줄. 스캔 결과 스냅샷.

    - 상태 없음. `status` 가 생기면 원장이 두 번째 상태 축이 됨 → 두 층 부활
    - `ordinal` 은 `run_id` 재료. job 안에서 고정된 순번이라 같은 대상 → 같은 run_id
    - **남의 개념을 복사하지 않음** — 크기·수정시각·커넥션은 `ardp-connector` 의
      scan 결과이고, 여기는 `scan_file_id` 포인터만 갖는다
    """

    job_file_id: int
    job_id: int
    ordinal: int
    source_uri: str
    source_version: str
    scan_file_id: int | None = None


@dataclass(slots=True)
class RunTarget:
    """run 의 **구성** — 「무엇을 대상으로 하는가」. 상태 없음.

    **대상의 «종류»는 `run_type` 이 정한다** — 물리 모양은 종류를 안 박는다.

    | `run_type` | `target_uri` | `locator` |
    |---|---|---|
    | `1-file` · `n-file` | 원천 파일 | `None` (파일 전체) |
    | `block` · `section` | 그 파일 | 블록·절 위치 |
    | `api` | 호출 대상 | `None` |

    `pipeline_run_event`(이력)와 **대등하지 않다** — 이쪽은 「무엇을」(명사),
    저쪽은 「언제 무엇이」(동사). 축이 달라 합치면 곱이 된다.
    """

    run_id: str
    #: 묶음 «안»의 자리. `job_file.ordinal`·`pipeline_run.ordinal` 과 다른 값.
    member_no: int
    target_uri: str
    locator: str | None = None


@dataclass(slots=True)
class PipelineRun:
    """컴포넌트 호출 1건. 파이프라인에서 상태를 갖는 유일한 축.

    - `run_id = uuid5(NS, "{job_id}:{component_id}:{run}:{ordinal}")` — 계산됨
    - 결정론이라 산출물 자리가 재시도마다 같고, 중복 제출 방지가 PK 자체
    - 신원 검사는 `callback_token`. `run_id` 는 계산 가능하므로 비밀값이 그 자리를 지킴
    """

    run_id: str
    job_id: int
    #: 컴포넌트 «이름» (`ardp-extractor`). 산출물 경로 한 칸이자 `run_id` 재료.
    component_id: str
    #: 컴포넌트가 외부에 여는 모듈 이름 → `POST /{run}/execute` 의 경로 세그먼트.
    #: `component_id` 와 «짝»으로 단계를 가름 — `ardp-connector` 가 두 번 나오므로.
    run: str
    status: RunStatus
    #: 묶음 단위. 문자열이고 key 아님 (`RunType`).
    run_type: str
    input_uri: str
    #: 프리픽스. 우리가 정해 넘긴 위치. 콜백이 이 밑인지 검사.
    output_uri: str
    #: 표시·정렬용 단계 번호. **식별자 아님** — PK·FK·`run_id` 재료 어디에도 안 씀.
    sequence_no: int = 0
    #: `job_file.ordinal` 을 그대로 이어받음. `n-file` 은 0.
    #: 행에 적어 두므로 콜백이 순번을 «조회 없이» 안다 (`OR-104`).
    ordinal: int = 0
    #: 콜백 주소의 `?t=` 값. `uuid5(NS, "{secret}:{run_id}")`.
    callback_token: str = ""
    #: 콜백이 돌려준 «대표 산출물» 주소. 다음 단계의 `input_uri` 가 됨.
    result_uri: str | None = None
    #: 이 run 에 대해 «진짜 시도»한 횟수 — 202 를 받았거나(`mark_running`)
    #: 보내려다 진짜로 실패한(`fail`) 횟수. **`Transient` 는 세지 않음.**
    #: 한계(`ARDP_MAX_ATTEMPT_COUNT`) 초과 시 `FAILED` 확정.
    attempt: int = 0
    component_version: str | None = None
    model_version: str | None = None
    error: str | None = None
    requested_at: datetime | None = None
    created_at: datetime | None = None
    settled_at: datetime | None = None

    @property
    def is_open(self) -> bool:
        return self.status in RUN_OPEN


@dataclass(slots=True)
class RunEvent:
    """계보 1행. 계보 정본 = 이 행이 쌓인 `pipeline_run_event` 테이블

    - Dagster asset 그래프는 컴포넌트 단위 «창». 정본 아님
    - 엔진을 지워도 계보는 남아야 함 — 그게 이 제품이 파는 것
    - 파일 단위 계보는 `pipeline_run_target` 조인으로 산출
    """

    run_id: str
    status: EventStatus
    attempt: int = 0
    input_uri: list[str] = field(default_factory=list)
    output_uri: list[str] = field(default_factory=list)
    #: 「어떤 코드가 이 결과를 냈나」의 답. 외주 계약의 협상 조건.
    component_version: str | None = None
    #: 어떤 기준으로 판정받았나.
    policy_version: str | None = None
    #: 어느 «엔진 런»이 이 전이를 했나 — 디버깅 참조. 계보 축 아님.
    #: 엔진 «제품 이름»을 쓰지 않는다 — Dagster 는 교체 가능한 라이브러리다.
    engine_run_ref: str | None = None
    error: str | None = None
    #: 콜백의 `note` 가 여기 들어감. 계약에 없는 부가 정보 보관소.
    extra: dict = field(default_factory=dict)
    occurred_at: datetime | None = None


__all__ = [
    "RUN_OPEN",
    "RUN_TERMINAL",
    "Connection",
    "Direction",
    "EventStatus",
    "Job",
    "JobFile",
    "JobStatus",
    "PipelineRun",
    "RunEvent",
    "RunStatus",
    "RunTarget",
    "RunType",
    "parse_or_none",
]
