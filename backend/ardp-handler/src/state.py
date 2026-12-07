"""handler 가 소유하는 상태 기계와 행 모델.

- 관리 ID 는 `job_id` · `component_id` · `module_id` · `run_id` (contracts/interface.md §1)
- 상태와 이력 모두 `ardp.orc_run` 하나에 보관. 재시도가 새 행이라 시도별 결과가 별도
  테이블 없이 남음 (schema/ddl/001_init.sql)
- 다음 단계 진입은 행 INSERT. 앞 run 이 COMPLETED 되는 트랜잭션에서 계보 간선(`RunEdge`)과
  함께 기록 (schema/ddl/007)
- `REQUESTED` 가 곧 대기열. 제출이 실패해도 되돌릴 것 없음
- `parse_or_none()` 은 모르는 값에 `None`. 롤링 배포 중 구 · 신 버전이 공존하기 때문

단계 순서 · 담당은 `stages/table.py`, 행의 정본은 `schema/ddl/`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TypeVar

_E = TypeVar("_E", bound=StrEnum)


def parse_or_none(enum: type[_E], raw: str | None) -> _E | None:
    """`raw` 를 `enum` 으로 변환. 모르는 값이나 `None` 이면 예외 없이 `None`."""
    if raw is None:
        return None
    try:
        return enum(raw)
    except ValueError:
        return None


class RunStatus(StrEnum):
    """`run.status` — 상태를 갖는 유일한 축

    | interface.md 용어 | 값 | 전이 주체 |
    |---|---|---|
    | 등록 | `REGISTERED` | Job 생성 — 아직 보낼 때가 아니다 |
    | 작업등록 | `REQUESTED` | Job 시작 · 앞 run 의 콜백(`open_next`) |
    | 작업요청 | `RUNNING` | `run_submit()` — 202 수신 후 |
    | 검수 대기 | `STANDBY` | standby 가 걸린 hold 칸에 도착 (019) |
    | 작업완료 | `COMPLETED` · `FAILED` · `ABORTED` | 콜백 · 타임아웃 스윕 · 패스 · 반려 |
    """

    #: 등록만 됨 — Job 이 `DRAFT` 인 동안 1단계 run 이 여기 머문다.
    #: **이 행들이 곧 대상 목록이다** — 별도 원장 테이블이 없는 이유.
    REGISTERED = "REGISTERED"

    #: 전송 전. 이 상태가 곧 대기열. 제출이 일시 실패해도 되돌릴 것 없음.
    REQUESTED = "REQUESTED"

    #: 검수 대기(019 · 023). hold 칸이나 검토 칸에 도착한 run.
    #: 대기열 밖이라 선점 · 타임아웃 대상이 아님. 승인하면 `REQUESTED`, 반려하면 `ABORTED`.
    #: 그 외의 경로로는 상태 변경 불가.
    STANDBY = "STANDBY"

    #: 202 수신 후 컴포넌트가 처리 중.
    RUNNING = "RUNNING"

    COMPLETED = "COMPLETED"

    #: 실패 확정. `Permanent` 1회 · 재시도 한계 도달 · 타임아웃 한계 도달.
    FAILED = "FAILED"

    #: handler 가 종료(Job 취소 · 반려). 컴포넌트 실패 아님.
    ABORTED = "ABORTED"

    @classmethod
    def parse(cls, raw: str | None) -> RunStatus | None:
        return parse_or_none(cls, raw)


#: 끝나지 않은 시도. `run_one_open_attempt_idx` 가 run 당 최대 1개를 보장.
#: `STANDBY` 도 포함. 검수 전에 Job 이 `DONE` 으로 닫히면 안 되기 때문.
RUN_OPEN: frozenset[RunStatus] = frozenset(
    {RunStatus.REGISTERED, RunStatus.REQUESTED, RunStatus.STANDBY, RunStatus.RUNNING}
)

#: 열린 시도 중 전송 대기 · 전송 완료 상태. `fail()` · 콜백이 닫을 수 있는 상태.
#: `REGISTERED` 는 아직 파이프라인 진입 전이라 실패 대상 아님.
RUN_ACTIVE: frozenset[RunStatus] = frozenset({RunStatus.REQUESTED, RunStatus.RUNNING})

#: 종료 상태.
RUN_TERMINAL: frozenset[RunStatus] = frozenset(
    {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.ABORTED}
)

#: run 상태 전이표. 이 표가 정본(docs/design/0008 §1.3).
#:
#: `(전, 후)` 짝. `None` 은 새 행(INSERT). 시도가 행이라 새 시도도 INSERT.
#: `integration-tests/test_state_transitions.py` 가 DB 트리거로 실제 전이를 기록해
#: 코드가 만든 전이가 이 표 안에 있는지, 표의 전이가 모두 실제로 발생하는지 검사.
#: 전이를 추가하면 이 표와 그 검사의 시나리오를 함께 수정 필요.
RUN_TRANSITIONS: frozenset[tuple[RunStatus | None, RunStatus]] = frozenset(
    {
        #: 새 행 — 등록 · 다음 단계 열기 · 재시도 · 재수행 · 검수 대기로 열기 · 패스(채택/결과 없음)
        (None, RunStatus.REGISTERED),
        (None, RunStatus.REQUESTED),
        (None, RunStatus.STANDBY),
        (None, RunStatus.COMPLETED),
        (None, RunStatus.FAILED),
        #: Job 시작 — `activate`
        (RunStatus.REGISTERED, RunStatus.REQUESTED),
        #: 대기열에서 — 전송 · 검수 대기로 뺌 · 패스 · 실패(4xx · 미전송) · 취소
        (RunStatus.REQUESTED, RunStatus.RUNNING),
        (RunStatus.REQUESTED, RunStatus.STANDBY),
        (RunStatus.REQUESTED, RunStatus.COMPLETED),
        (RunStatus.REQUESTED, RunStatus.FAILED),
        (RunStatus.REQUESTED, RunStatus.ABORTED),
        #: 검수 대기에서 — 승인 · 반려(· 취소)
        (RunStatus.STANDBY, RunStatus.REQUESTED),
        (RunStatus.STANDBY, RunStatus.ABORTED),
        #: 보낸 것에서 — 콜백 성공 · 콜백 실패 · 실행 타임아웃 · 취소
        (RunStatus.RUNNING, RunStatus.COMPLETED),
        (RunStatus.RUNNING, RunStatus.FAILED),
        (RunStatus.RUNNING, RunStatus.ABORTED),
    }
)


class RunType:
    """`run.run_type`. run 1건의 묶음 단위.

    - 값은 다양하고 key 가 아님(contracts/interface.md §1)
    - enum 이 아닌 `str`. 값 추가는 `ardp.orc_run_type` 에 INSERT
    - 아래 상수는 현재 쓰는 값이지 허용 목록이 아님
    - enum 이던 시기에 미등록 값 하나로 파싱이 실패해 프로세스가 멈춘 사례가 있음
    """

    ONE_FILE = "1-file"  # 파일 1개 — connector/main · extractor/main · semantic_analysis
    N_FILE = "n-file"  # Job 전체 묶음 — relation_analysis · packager 두 단계 · governance 두 단계
    API = "api"  # 호출 1건
    BLOCK = "block"  # 파일 안의 블록
    SECTION = "section"  # 파일 안의 절

    #: 현재 쓰는 값 목록. 입력 검증에는 미사용(테스트가 참조).
    KNOWN: tuple[str, ...] = (ONE_FILE, N_FILE, API, BLOCK, SECTION)


class JobStatus(StrEnum):
    """지시서 생애

    - `DRAFT → RUNNING` 은 사용자가 「시작」을 누를 때. 자동 승격 없음
    - `RUNNING → DONE` 은 `settle_job()`. Job 의 run 이 전부 terminal 인 순간
    - `RUNNING → FAILED` 는 `abort_job()`. 대상 0건 · 목적지 없음
    - `RUNNING → STANDBY` 는 `settle_job()`. 열린 run 이 전부 검수 대기일 때 (019)
    """

    #: 등록만 된 상태. 화면의 「저장」이 여기서 멈춤.
    DRAFT = "DRAFT"

    #: 실행 중. `activate_jobs` 센서가 이 Job 의 `REGISTERED` run 을 `REQUESTED`(대기열)로 옮김.
    RUNNING = "RUNNING"

    #: 검수 대기(019). 열린 run 이 모두 `STANDBY`. 검수 요청 목록은 이 상태의 Job.
    #: 승인하면 `RUNNING`, 반려로 열린 run 이 없어지면 `DONE`. 삭제 불가.
    STANDBY = "STANDBY"

    DONE = "DONE"

    #: 진행할 수 없어 handler 가 닫음. 사유는 `job.status_msg`.
    FAILED = "FAILED"

    CANCELED = "CANCELED"

    @classmethod
    def parse(cls, raw: str | None) -> JobStatus | None:
        return parse_or_none(cls, raw)


#: Job 상태 전이표. `RUN_TRANSITIONS` 와 같은 규칙(docs/design/0008 §1.3).
JOB_TRANSITIONS: frozenset[tuple[JobStatus | None, JobStatus]] = frozenset(
    {
        (None, JobStatus.DRAFT),
        #: 시작
        (JobStatus.DRAFT, JobStatus.RUNNING),
        #: `settle_job` — 열린 run 0 / 열린 run 이 전부 검수 대기
        (JobStatus.RUNNING, JobStatus.DONE),
        (JobStatus.RUNNING, JobStatus.STANDBY),
        #: `abort_job` — 대상 0 · 앞단계 전부 실패 · 목적지 없음
        (JobStatus.RUNNING, JobStatus.FAILED),
        #: 검수 — 승인(`wake_job`) · 반려 · 취소로 열린 run 이 없어짐(`settle_job`)
        (JobStatus.STANDBY, JobStatus.RUNNING),
        (JobStatus.STANDBY, JobStatus.DONE),
        #: 닫힌 Job 을 다시 — 범위 재수행 · 단계 재실행 · 재발행
        (JobStatus.DONE, JobStatus.RUNNING),
        (JobStatus.FAILED, JobStatus.RUNNING),
    }
)


# ── 행 ───────────────────────────────────────────────────────────────
# DB 행 전체가 아니라 코드가 실제로 읽는 필드만 보유.
#
# 새 필드는 기본값 필수. 롤링 배포 중 구 버전이 만든 값에 그 필드가 없어도 읽을 수
# 있어야 하기 때문.


@dataclass(slots=True)
class Job:
    """Job 한 행(`ardp.orc_job`)."""

    job_id: int
    title: str
    status: JobStatus
    #: 현재 status 의 사유. 대상 0건 · 목적지 없음 등(`abort_job`).
    status_msg: str | None = None
    #: 사용자가 고른 실행 옵션. 컴포넌트 `parameters` 로 전달.
    #: 내용은 각 컴포넌트의 어휘라 handler 는 해석하지 않음.
    #:
    #: 접속 정보는 담지 않음(`ardp.orc_job_connection` 담당). 여기 두면 비밀번호가
    #: `GET /jobs` 응답과 로그로 노출되기 때문.
    parameters: dict = field(default_factory=dict)
    created_at: datetime | None = None
    #: 이 Job 이 대체하는 이전 Job. 데이터 버전 사슬(ddl/009). `None` 이면 최초 버전.
    supersedes_job_id: int | None = None
    #: 012. 선점 우선순위. 클수록 먼저. `claim()` 의 ORDER BY 가 사용하고 다음 선점부터 반영.
    priority: int = 0
    #: 019. 진행 중인 범위 재수행의 끝 칸. `None` 이면 끝까지.
    rerun_to_stage: str | None = None
    #: 019. 그 재수행의 시작 시각. 이보다 먼저 만든 시도는 지난 결과로 보고 다시 엶.
    rerun_started_at: datetime | None = None
    #: 019. standby 가 걸린 화면 칸. 동작은 칸의 종류(`Stage.standby`)가 결정.
    standby_stages: tuple[str, ...] = ()
    #: 023. 검토가 걸린 화면 칸. 그 칸에 도착한 run 은 `STANDBY`(검수 대기)로 열림.
    review_stages: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class JobVersion:
    """버전 사슬의 한 칸. `Transitions.job_versions` 한 행. 현재 버전 판정은 API 담당."""

    job_id: int
    title: str
    status: JobStatus
    supersedes_job_id: int | None
    created_at: datetime | None
    #: publishing run 이 마지막으로 `COMPLETED` 된 시각. 발행된 적 없으면 None.
    published_at: datetime | None
    #: 목적지 사본의 표시 이름(`orc_job_connection.connection_nm`). 같은 목적지 판정 기준.
    destination: str | None


@dataclass(frozen=True, slots=True)
class JobConnection:
    """Job 등록 시점에 고정한 접속 정보 사본. `ardp.orc_job_connection` 한 행.

    생성 후 불변. 사용자가 커넥션 원본을 고치거나 지워도 진행 중인 Job 이 끝까지
    돌게 하기 위함.

    `config` 와 `secret` 은 해석하지 않고 전달만 함. 유형별 구조는 커넥터 드라이버만 앎.
    """

    job_connection_id: int
    job_id: int
    #: `source` | `destination`. run 은 `job_connection_id` 로 직접 가리키므로 미사용.
    #: 등록 시 목적지 유무 확인에만 사용.
    direction_type: str
    #: 표시용 등록 시점 이름. 원본 변경을 따라가지 않음.
    #: 커넥션 이름에 형식 제약이 없어 조회 키로 사용 불가.
    connection_nm: str
    connection_type: str
    config: dict
    secret: str | None = None
    #: source 일 때만 값. 커넥터 `ardp.con_connections` 의 PK. 중복 사본 방지 키.
    origin_connection_id: int | None = None


@dataclass(slots=True)
class Run:
    """시도 한 행(`ardp.orc_run`). 재시도는 새 행.

    - `run_id` 는 재료로 계산한 결정론적 값(identity.py). 산출물 자리가 재시도마다
      같고 중복 제출 방지는 PK 자체
    - 콜백 신원 검사는 토큰. 저장하지 않고 검증 때 다시 계산(identity.py)
    - `component_id` · `component_nm` · `module_nm` 은 컬럼이 아니라 조인 결과.
      run 은 `module_id` 만 보유
    """

    run_id: str
    job_id: int
    #: 실행할 모듈(`orc_component_module` 한 행). 컴포넌트 · API · 허용 파라미터가 이것으로 결정.
    module_id: int
    status: RunStatus
    #: 묶음 단위. 문자열이고 key 아님(`RunType`).
    run_type: str
    #: 이 run 이 읽을 대상. `run_id` 재료.
    #:
    #: 뜻은 단계마다 상이. `job_connection_id` 가 있으면 그 커넥션 안의 경로
    #: (`/upload/a.pdf` · `ardp.con_scans`), 없으면 스토리지의 완전한 URI(`s3://…`).
    #: 원천 경로를 URI 로 감싸지 않는 이유는 유형마다 형태가 다르기 때문
    #: (FTP 는 경로, PostgreSQL 은 `schema.table`).
    input_uri: str
    #: 대상의 표시 이름. 등록 시점에 `con_scan_items.name` 을 복사한 값이다.
    #: 1단계 run 만 값을 갖고 `None` 은 해당 없음을 뜻한다 (ddl/013).
    input_name: str | None = None
    #: 컴포넌트가 실제로 쓴 대표 산출물 주소. 콜백이 채움. 다음 단계 run 의 `input_uri`.
    #: 컴포넌트에 넘긴 프리픽스는 `run_id` 로 계산 가능해 저장하지 않음(`uri.run_prefix`).
    output_uri: str | None = None
    #: 현재 status 의 사유. 실패 사유에 한정되지 않음.
    status_msg: str | None = None
    #: 시도 번호. 1부터 시작. 재시도 한계는 `attempt_seq >= max_attempt_count` 로 판정.
    attempt_seq: int = 1
    #: 등록 시점에 고정한 접속 정보 사본(`ardp.orc_job_connection`). `run_id` 재료.
    #: 수집(원천)과 발행(목적지) 단계만 값을 가지며 그 외는 `None`.
    job_connection_id: int | None = None
    #: 이하 세 필드는 `orc_component_module` × `orc_component` 조인 결과.
    #: 산출물 경로의 한 부분(`/{job_id}/{component_id}/{run_id}/`).
    component_id: int = 0
    component_nm: str = ""
    module_nm: str = ""
    #: 상태에 따라 뜻이 다른 시각. REQUESTED 면 선점 시각, RUNNING 이면 전송 시각.
    requested_at: datetime | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
    #: 007. 이 시도를 처리한 컴포넌트 버전. 성공 콜백이 보낸 값이며 `None` 은 미전달.
    component_version: str | None = None
    #: 007. 백필이 부여한 이 run 의 재시도 한계. `None` 이면 설정값.
    retry_limit: int | None = None
    #: 사람이 UI 백필로 이 시도를 열었을 때의 Dagster 런 ID. 콜백 · 스윕이 연 시도는 `None`.
    #: 007 의 `engine_run_id` 를 011 에서 개명. 기록 시점이 이름에 드러나게 하기 위함.
    backfill_engine_run_id: str | None = None
    #: 010. 이 시도를 보낸 Dagster 런 ID. `claim()` 이 기록. run 과 Dagster 런의 연결 고리.
    dispatch_engine_run_id: str | None = None
    #: 012. 재실행 API 로 이 시도를 연 요청자. 콜백 · 스윕 · 백필이 연 시도는 `None`.
    reopened_by: str | None = None
    #: 017. 이 run 이 다루는 문서. 값은 수집(커넥터) run 의 `run_id` 이고 1-file 단계만 보유.
    #: 뒤 단계는 자기를 연 앞 run 에서 물려받음. 판 스냅샷 간선에서는 물려받지 않음.
    doc_id: str | None = None
    #: 020. 이 시각 전에는 선점하지 않음. 429 Retry-After · 재시도 백오프용. `None` 이면 즉시.
    not_before: datetime | None = None

    @property
    def is_open(self) -> bool:
        return self.status in RUN_OPEN


@dataclass(frozen=True, slots=True)
class Hold:
    """보류 한 행(`ardp.orc_job_hold`, ddl/012). 추가 전송만 막고 상태는 바꾸지 않음.

    `module_id` 가 `None` 이면 Job 전체. `claim()` · `pending()` 이 `NOT EXISTS` 로 제외.
    화면 칸(`stage_id`)과의 변환은 API 담당이라 여기는 모듈만 다룸.
    """

    job_id: int
    module_id: int | None
    held_at: datetime | None = None
    held_by: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class RunEdge:
    """계보 간선 한 행(`ardp.orc_run_edge`). 부모 시도의 산출물을 자식 시도가 입력으로 사용.

    관계 하나가 행 하나. 배리어 단계는 부모 n 개가 자식 하나를 가리키고 분할 단계는
    그 반대라 컬럼 하나(`next_run_id`)로는 표현 불가.
    """

    job_id: int
    parent_run_id: str
    parent_attempt_seq: int
    child_run_id: str
    child_attempt_seq: int
    #: 자식에게 실제로 전달한 객체. 부모 시도의 `output_uri`.
    input_uri: str


__all__ = [
    "RUN_ACTIVE",
    "RUN_OPEN",
    "RUN_TERMINAL",
    "RUN_TRANSITIONS",
    "JOB_TRANSITIONS",
    "Job",
    "JobConnection",
    "JobStatus",
    "Run",
    "Hold",
    "RunEdge",
    "RunStatus",
    "RunType",
    "parse_or_none",
]
