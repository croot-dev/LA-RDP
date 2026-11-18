"""상태 기계 — 오케스트레이터가 소유하는 상태와 행

- 관리 ID: `job_id` · `component_id` · `module_id` · `run_id` (interface.md §1)
- 상태를 갖는 것은 `ardp.orc_run` 하나. **이력도 `run` 하나다** — 재시도가 «새 행»이라
  「몇 번째 시도가 무엇을 했나」가 별도 테이블 없이 남는다 (schema/ddl/001_init.sql)
- 다음 단계 = 행 INSERT. 앞 run 이 COMPLETED 되는 같은 트랜잭션에서 처리 —
  그리고 **같은 트랜잭션에서 계보 간선(`RunEdge`)도 쓴다** (schema/ddl/007)
- `REQUESTED` 가 곧 대기열. 제출이 실패해도 되돌릴 것 없음
- `parse_or_none()` 은 모르는 값에 `None`. 롤링 중 구·신 컴포넌트가 같이 뜸

단계 순서·담당은 `stages/table.py`, 행의 정본은 `schema/ddl/001_init.sql`.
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

    #: 보내기 «전». 이것이 곧 대기열. 제출이 일시 실패해도 되돌릴 것 없음.
    REQUESTED = "REQUESTED"

    #: 019 — **검수 대기.** standby 가 걸린 hold 칸(관계 분석 · 패키징)에 도착한 run.
    #: 큐 밖이라 선점되지 않고 시간 판정에도 걸리지 않는다. 사람이 승인하면 `REQUESTED`,
    #: 반려하면 `ABORTED` 가 된다 — 그 밖의 무엇도 이 상태를 옮기지 않는다.
    STANDBY = "STANDBY"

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


#: 아직 안 끝난 시도. `run_one_open_attempt_idx` 가 「run 당 최대 1개」를 보장.
#: `STANDBY` 도 열린 시도다 — 검수가 끝나기 전에 Job 이 `DONE` 으로 닫히면 안 된다.
RUN_OPEN: frozenset[RunStatus] = frozenset(
    {RunStatus.REGISTERED, RunStatus.REQUESTED, RunStatus.STANDBY, RunStatus.RUNNING}
)

#: 그중 «보낼 수 있거나 보낸» 것 — `fail()`·콜백이 닫을 수 있는 상태.
#: `REGISTERED` 는 아직 파이프라인에 들어가지 않았으므로 실패할 수도 없다.
RUN_ACTIVE: frozenset[RunStatus] = frozenset({RunStatus.REQUESTED, RunStatus.RUNNING})

#: 더 안 움직이는 상태.
RUN_TERMINAL: frozenset[RunStatus] = frozenset(
    {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.ABORTED}
)

#: ── 상태 전이표 — **이 표가 정본이다** (설계 0008 §1.3) ─────────────────────
#:
#: `(전, 후)` 짝. `None` 은 새 행(INSERT)이다 — 시도는 행이라 «새 시도»도 INSERT 다.
#: `integration-tests/test_state_transitions.py` 가 실제 DB 트리거로 상태 변화를 기록해
#: 「코드가 만든 전이 ⊆ 이 표」와 「이 표의 전이가 전부 실제로 일어난다」를 함께 본다.
#: 전이를 더하는 날은 이 표와 그 검사의 시나리오를 같이 고친다.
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
    """`run.run_type` — run 1건의 묶음 단위

    - interface.md §1: 「`1-file, n-file, api, block, section` 등 다양한 값」·「key 아님」
    - enum 아님. 그냥 `str`. 늘리는 방법은 `ardp.orc_run_type` 에 INSERT 한 줄
    - 아래 상수는 «지금 쓰는 값»이지 허용 목록 아님
    - enum 이던 시절 사고: 미등록 값 1개에 파싱이 터져 프로세스 정지
    """

    ONE_FILE = "1-file"  # 파일 1개 — connector/main · extractor/main · semantic_analysis
    N_FILE = "n-file"  # Job 전체 묶음 — relation_analysis · packager 의 세 단계
    API = "api"  # 호출 1건
    BLOCK = "block"  # 파일 «안»의 블록
    SECTION = "section"  # 파일 «안»의 절

    #: `demo` 출력용. 검증에 미사용.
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

    #: 실행 중. `activate_jobs` 센서가 이 상태의 Job 의 `REGISTERED` run 을
    #: `REQUESTED` 로 옮긴다 — 그때부터 대기열이다.
    RUNNING = "RUNNING"

    #: 019 — **검수 대기.** 열린 run 이 전부 `STANDBY` 다. 검수 요청 목록은 이 상태의 Job 이다.
    #: 승인하면 `RUNNING`, 반려로 열린 run 이 없어지면 `DONE`. 삭제할 수 없다.
    STANDBY = "STANDBY"

    DONE = "DONE"

    #: 열어 둘 이유가 없어 우리가 닫음. 사유는 `job.status_msg`.
    FAILED = "FAILED"

    CANCELED = "CANCELED"

    @classmethod
    def parse(cls, raw: str | None) -> JobStatus | None:
        return parse_or_none(cls, raw)


#: Job 의 전이표 — `RUN_TRANSITIONS` 와 같은 규칙이다 (설계 0008 §1.3).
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
# DB 행 전체가 아니라 «코드가 실제로 읽는 필드»만 담음.
#
# ⚠️ 새 필드는 기본값 필수. 롤링 중 구 컴포넌트가 보낸 값에 그 필드가 없어도
#    신 컴포넌트가 읽을 수 있어야 함.


@dataclass(slots=True)
class Job:
    """배포 지시서. `ardp-handler` 소유."""

    job_id: int
    title: str
    status: JobStatus
    #: 우리가 Job 을 닫은 사유. 대상 0건 · 목적지 없음 (`abort_job`).
    status_msg: str | None = None
    #: **사용자가 고른 실행 옵션.** 컴포넌트의 `parameters` 로 그대로 넘어감.
    #: 우리는 해석하지 않고 전달만 함 — 안에 든 것은 «남의» 어휘.
    #:
    #: **접속 정보는 여기 안 담긴다.** `ardp.orc_job_connection` 이 그 자리다 —
    #: 여기 두면 비밀번호가 `GET /jobs` 응답과 로그로 그대로 나간다.
    parameters: dict = field(default_factory=dict)
    created_at: datetime | None = None
    #: 이 Job 이 «대체하는» 이전 Job — 데이터의 버전 사슬 (ddl/009). NULL 이면 뿌리.
    supersedes_job_id: int | None = None
    #: ── 012 — 선점 순서. 클수록 먼저. `claim()` 의 ORDER BY 가 읽는다. 다음 선점부터 반영.
    priority: int = 0
    #: ── 019 — 진행 중인 범위 재수행의 끝 칸. `None` 이면 범위 없음(끝까지).
    rerun_to_stage: str | None = None
    #: ── 019 — 그 재수행을 시작한 시각. 이보다 먼저 만든 시도는 «지난 결과» 라 다시 연다.
    rerun_started_at: datetime | None = None
    #: ── 019 — standby 가 걸린 화면 칸. 동작은 칸의 종류(`Stage.standby`)가 정한다.
    standby_stages: tuple[str, ...] = ()
    #: ── 023 — 검토가 걸린 화면 칸. 그 칸에 도착한 run 은 `STANDBY`(검수 대기)로 열린다.
    review_stages: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class JobVersion:
    """버전 사슬의 한 칸 — `Transitions.job_versions` 한 행. «현재» 판정은 API 가 한다."""

    job_id: int
    title: str
    status: JobStatus
    supersedes_job_id: int | None
    created_at: datetime | None
    #: publishing run 이 마지막으로 `COMPLETED` 된 시각. 발행된 적 없으면 None.
    published_at: datetime | None
    #: 목적지 사본의 표시 이름(`orc_job_connection.connection_nm`). 「같은 목적지」의 기준.
    destination: str | None


@dataclass(frozen=True, slots=True)
class JobConnection:
    """등록 «시점»에 굳힌 접속 정보 사본 — `ardp.orc_job_connection` 한 줄.

    **만들고 나면 바뀌지 않는다.** 사용자가 커넥션 관리에서 원본을 고치거나
    지워도 진행 중인 Job 이 끝까지 도는 것이 이 표가 사는 이유다.

    `config` 와 `secret` 은 **해석하지 않는다** — 유형별 모양을 아는 곳은
    커넥터의 드라이버뿐이다. 우리는 나르기만 한다.
    """

    job_connection_id: int
    job_id: int
    #: `source` | `destination`. run 은 이 값을 안 본다 — `job_connection_id` 로
    #: 바로 가리킨다. 등록할 때 「목적지가 있나」를 묻는 자리에서만 쓴다.
    direction_type: str
    #: 표시용. 등록 시점의 이름이고 원본이 바뀌어도 따라가지 않는다.
    #: **조회에 쓰지 않는다** — 커넥션 이름에 형식 제약이 없다.
    connection_nm: str
    connection_type: str
    config: dict
    secret: str | None = None
    #: source 일 때만. 커넥터 `ardp.con_connections` 의 PK — 중복 사본을 막는 열쇠.
    origin_connection_id: int | None = None


@dataclass(slots=True)
class Run:
    """시도 1행 — `ardp.orc_run` 의 한 줄. **재시도는 «새 행»이다.**

    - `run_id = uuid5(NS, "{job_id}:{module_id}:{job_connection_id}:{input_uri}")` (identity.py)
    - 결정론이라 산출물 자리가 재시도마다 같고, 중복 제출 방지가 PK 자체
    - 신원 검사는 콜백 토큰 — **저장하지 않고 검증할 때 다시 계산** (identity.py)
    - `component_id` · 이름 둘은 컬럼이 아니라 **조인 결과** — run 은 `module_id` 만 가리킴
    """

    run_id: str
    job_id: int
    #: **어느 모듈에 시키나** — `component_module` 한 줄. 이 하나로
    #: 「어느 컴포넌트의, 어느 API 에, 무엇을 줄 수 있나」가 다 정해진다.
    module_id: int
    status: RunStatus
    #: 묶음 단위. 문자열이고 key 아님 (`RunType`).
    run_type: str
    #: 이 run 이 읽을 자리. `run_id` 재료 — 「어느 대상인가」가 여기 들어 있다.
    #:
    #: **뜻이 단계마다 다르다.** `job_connection_id` 가 있으면 그 커넥션 «안»의
    #: 주소(`/upload/a.pdf` · `ardp.con_scans`)이고, 없으면 우리 스토리지의 완전한
    #: URI(`s3://…`)다. 원천 경로를 URI 로 감싸지 않는 이유는 유형마다 모양이
    #: 달라서다 — FTP 는 경로, PostgreSQL 은 `schema.table` 이다.
    input_uri: str
    #: 대상의 표시 이름. 등록 시점에 `con_scan_items.name` 을 복사한 값이다.
    #: 1단계 run 만 값을 갖고 `None` 은 해당 없음을 뜻한다 (ddl/013).
    input_name: str | None = None
    #: 컨테이너가 **실제로 쓴** 대표 산출물 주소. 콜백이 채움.
    #: 다음 단계 run 의 `input_uri` 가 됨. 우리가 «준» 프리픽스는 저장 안 함 —
    #: `run_id` 로부터 계산되므로 (`uri.run_prefix`).
    output_uri: str | None = None
    #: 이 시도가 «지금 status» 가 된 사유. 실패 사유만이 아니다 (schema 참고).
    status_msg: str | None = None
    #: 몇 번째 시도인가. 1부터. 재시도 한계는 `attempt_seq >= max` 로 잰다.
    attempt_seq: int = 1
    #: 등록 시점에 굳힌 접속 정보 사본 (`ardp.orc_job_connection`). `run_id` 재료다.
    #: **커넥터의 두 단계에서만 채워진다** — 그 밖은 `None` 이고 그것이 정상이다.
    job_connection_id: int | None = None
    #: ── 조인 결과 — `component_module` × `component` ────────────────
    #: 산출물 경로 한 칸 (`/{job_id}/{component_id}/{run_id}/`).
    component_id: int = 0
    component_nm: str = ""
    module_nm: str = ""
    #: 한 시계 두 읽기 — REQUESTED+시각 = 「집었다」, RUNNING+시각 = 「보냈다」.
    requested_at: datetime | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
    #: ── 007 — 계보와 재개 ────────────────────────────────────────────
    #: 이 시도를 처리한 컴포넌트 버전. 성공 콜백이 실어 온 값이고 NULL 은 「안 실었다」.
    component_version: str | None = None
    #: 백필이 부여한 «이 run 의» 재시도 한계. `None` 이면 설정값.
    retry_limit: int | None = None
    #: 사람이 UI 백필로 이 시도를 «열었을 때» 그 엔진 실행 ID. 콜백·스윕이 연 시도는 None.
    #: 007 의 `engine_run_id` 를 011 에서 개명 — 이름이 «언제 찍히는가»를 말하게.
    backfill_engine_run_id: str | None = None
    #: ── 010 — 이 시도를 «보낸» 엔진 실행 ID. `claim` 이 찍는다. 우리 run ↔ 엔진 run 의 연결.
    dispatch_engine_run_id: str | None = None
    #: ── 012 — 재실행 API 가 이 시도를 열었을 때 그 요청자. 콜백·스윕·백필이 연 시도는 None.
    reopened_by: str | None = None
    #: ── 017 — 이 run 이 다루는 문서. 수집(커넥터) run_id 이고 1-file 단계만 값을 갖는다.
    #: 뒤 단계는 자기를 연 앞 run 에서 물려받는다 — 판 스냅샷 간선에서는 받지 않는다.
    doc_id: str | None = None
    #: ── 020 — 이 시각 전에는 선점하지 않는다. 429 Retry-After · 재시도 백오프. `None` 이면 바로.
    not_before: datetime | None = None

    @property
    def is_open(self) -> bool:
        return self.status in RUN_OPEN


@dataclass(frozen=True, slots=True)
class Hold:
    """보류 1행 — `ardp.orc_job_hold` (ddl/012). **더 보내지 않는다**, 그것뿐이다.

    `module_id` 가 `None` 이면 Job 전체. `claim()` · `pending()` 이 `NOT EXISTS` 로 건너뛴다.
    화면 어휘(`stage_id`)로 푸는 것은 API 의 일이고 여기는 모듈만 안다.
    """

    job_id: int
    module_id: int | None
    held_at: datetime | None = None
    held_by: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class RunEdge:
    """계보 간선 1행 — `ardp.orc_run_edge`. **부모 시도의 산출물을 자식 시도가 먹었다.**

    관계 하나가 행 하나다. 배리어 단계는 부모 n 개가 자식 하나를 가리키고, 분할
    단계가 생기면 반대가 된다 — 컬럼 하나(`next_run_id`)로는 그것이 안 남는다.
    """

    job_id: int
    parent_run_id: str
    parent_attempt_seq: int
    child_run_id: str
    child_attempt_seq: int
    #: 자식에게 «실제로 준» 객체 — 부모 시도의 `output_uri`.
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
