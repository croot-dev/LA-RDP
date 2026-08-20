"""상태 기계 — **이 컴포넌트가 소유하는 상태·단계 이름.**

실행 단위는 `job_id × file_id` 다 (ADR 0012).

    job         배포 지시서 — 「무엇을 만들어 어디로 보낼 것인가」
     └ file     처리 단위 — 파일 한 건. 상태를 갖는 것은 이것이다

── 세 가지 원칙 ────────────────────────────────────────────────────
  · 상태 하나가 두 뜻을 겸한다 — 「앞 단계의 완료」이자 「다음 단계의 대기」
  · 「진행중」 상태를 만들지 않는다. 그 정보는 `claimed_at` 컬럼이 담는다
  · 단계는 다음 단계를 «호출하지 않는다». 연결은 DB 의 status 안에 있다

── 왜 core 가 아니라 여기 있는가 ───────────────────────────────────
`pipeline_file` 은 **이 컴포넌트가 소유하는 테이블**이다 (ADR 0012 §4).
남이 그 행을 읽지 않으므로 공유 계약이 아니다 — 실제로 core 에 두었을 때
import 하는 곳이 오케스트레이터뿐이었다.

**컴포넌트끼리는 JSON 으로 만난다.** 파이썬 dataclass 를 공유하는 것은
「보내는 쪽의 편의」이지 계약이 아니다. 계약의 정본은
`contracts/interface.md` 이고, 외주는 애초에 우리 파이썬을 import 할 수 없다.

── 모르는 값을 만나면 «죽지 않는다» ────────────────────────────────
롤링 배포 중에는 옛 컴포넌트와 새 컴포넌트가 같이 떠 있다 (ADR 0011 §2).
새 상태를 추가하는 순간 아직 안 올라간 컴포넌트가 그 값을 받는데, 거기서
`ValueError` 를 던지면 **새 단계를 하나 더하는 일이 곧 다운타임**이 된다.

그래서 `parse()` 는 모르면 `None` 을 준다. 「내 일이 아니다」와 「고장났다」는
다른 문장이고, 앞엣것으로 다루는 것이 옳다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TypeVar

_E = TypeVar("_E", bound=StrEnum)


def parse_or_none(enum: type[_E], raw: str | None) -> _E | None:
    """모르는 값이면 `None`. **던지지 않는다** — 위 모듈 주석 참고."""
    if raw is None:
        return None
    try:
        return enum(raw)
    except ValueError:
        return None


class Status(StrEnum):
    """`pipeline_file.status` — 파일 한 건이 어디까지 왔는가."""

    DISCOVERED = "DISCOVERED"  # 등록됨 · 수집 대기
    INGESTED = "INGESTED"  # 원본 확보 · 추출제출 대기
    EXTRACT_SUBMITTED = "EXTRACT_SUBMITTED"  # extractor 에 맡김 · 응답 대기
    EXTRACTED = "EXTRACTED"  # 정형 산출물 확보 · 분석제출 대기
    ANALYZE_SUBMITTED = "ANALYZE_SUBMITTED"  # domainAgent 에 맡김 · 응답 대기
    ANALYZED = "ANALYZED"  # 분석 산출물 확보 · Job 전체 완료 대기
    DELIVERED = "DELIVERED"  # Job 단위 번들에 실려 배포됨
    FAILED = "FAILED"  # 재시도 한계 초과

    @classmethod
    def parse(cls, raw: str | None) -> Status | None:
        return parse_or_none(cls, raw)


#: 파일 단위 컨베이어가 «멈추는» 상태.
#:
#: `ANALYZED` 가 여기 있는 것이 헷갈리기 쉬운데, 그것은 「끝났다」가 아니라
#: **「Job 의 나머지 파일들을 기다린다」**는 뜻이다. `ANALYZED → DELIVERED` 는
#: 파일 단위 전이가 아니라 Job 전체를 보고 한 번에 하는 배리어다.
TERMINAL: frozenset[Status] = frozenset({Status.ANALYZED, Status.DELIVERED, Status.FAILED})


class Step(StrEnum):
    """`pipeline_file_event.step` — **리니지의 단위.**

    상태보다 적다. 제출과 폴링은 «같은 단계의 시작과 끝»이라 이벤트에서는
    하나로 접힌다 — `extract` 하나에 STARTED · SUCCEEDED 두 행.
    """

    DISCOVER = "discover"
    INGEST = "ingest"
    EXTRACT = "extract"
    ANALYZE = "analyze"
    PACKAGE = "package"
    DELIVER = "deliver"

    @classmethod
    def parse(cls, raw: str | None) -> Step | None:
        return parse_or_none(cls, raw)


class EventStatus(StrEnum):
    STARTED = "STARTED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class JobStatus(StrEnum):
    """지시서의 생애."""

    #: 등록만 됐고 아직 «시작»되지 않았다. 화면의 「저장」이 여기서 멈춘다 —
    #: 저장만 하고 닫은 Job 이 밤사이 혼자 도는 일이 없어야 한다.
    DRAFT = "DRAFT"

    RUNNING = "RUNNING"

    #: 배리어가 이 Job 을 «집었다»는 표시. 선점과 같은 역할이다 — 짧게 커밋해
    #: 두 런이 같은 Job 을 동시에 묶지 못하게 막는다. 크래시로 여기 갇히면
    #: 만료 뒤 다시 후보가 된다.
    FINALIZING = "FINALIZING"

    DONE = "DONE"
    CANCELED = "CANCELED"

    @classmethod
    def parse(cls, raw: str | None) -> JobStatus | None:
        return parse_or_none(cls, raw)


class Direction(StrEnum):
    """connection 이 흐르는 방향 (ADR 0014).

    **source 와 destination 은 같은 것이다.** FTP 에서 받는 것과 FTP 로 보내는
    것은 같은 드라이버의 두 방향이고, 접속 정보·인증·실패 처리가 전부 같다.
    다른 것은 화살표뿐이라 개념을 둘 두지 않는다.
    """

    INBOUND = "inbound"  # 원천 — 예전의 source
    OUTBOUND = "outbound"  # 목적지 — 예전의 destination

    @classmethod
    def parse(cls, raw: str | None) -> Direction | None:
        return parse_or_none(cls, raw)


# ── 행 ───────────────────────────────────────────────────────────────
# DB 행을 그대로 옮긴 것이 아니라 «컴포넌트 사이를 오가는 필드»만 담는다.
#
# ⚠️ 새 필드는 **기본값을 갖는다** (ADR 0011 §2). 롤링 중에 옛 컴포넌트가 보낸
#    값에 그 필드가 없어도 새 컴포넌트가 읽을 수 있어야 한다. 기본값 없는
#    필드를 더하는 것은 「모두를 동시에 올려라」와 같은 말이다.


@dataclass(slots=True)
class Connection:
    """바깥과 맺은 연결. **`ardp-connector` 가 소유하고 나머지는 읽는다.**"""

    connection_id: int
    name: str
    connection_type: str  # ftp · sftp · nas · s3 · db · file
    direction: Direction
    config: dict = field(default_factory=dict)
    is_enabled: bool = True


@dataclass(slots=True)
class Job:
    """배포 지시서. **`ardp-app-orchestrator` 가 소유한다** (ADR 0012 §4)."""

    job_id: int
    title: str
    status: JobStatus
    file_count: int = 0
    #: 어느 outbound connection 으로 내보낼 것인가 (ADR 0014 §2).
    #: 실제 전송은 connector 가 한다 — 여기 있는 것은 «어디로»뿐이다.
    destination_connection_id: int | None = None
    #: 배리어가 채운다. Job 전체 번들이 실제로 놓인 목적지 위치.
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
    """파일의 현재 상태. **파이프라인의 단일 진실 원천.**

    ── 내용 해시가 없는 이유 (ADR 0012 §5(a)) ──────────────────────
    `sha256` 컬럼이 있었고 지웠다. 100만 건을 해싱하는 비용을 내면서 그 값을
    읽는 곳이 없었다.

    **잃는 것을 적어 둔다 — 파일 변조·손상을 감지할 수단이 없다.**
    재시도 안전성은 해시가 아니라 `job_id/file_id` 기준 경로가 대신한다.
    재시도해도 같은 행이라 같은 키에 덮어쓴다.

    팩 «자체»의 봉인(`DataPackManifest.sections`)은 남는다 — 팩 하나당 한 번이라
    비용이 없고, 받은 쪽이 우리에게 묻지 않고 확인할 수 있어야 한다.
    """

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

    #: **「이 단계에서 연속으로 몇 번 실패했나」다** — 「평생 몇 번」이 아니다.
    #: 전진할 때 0 으로 돌아간다. 안 그러면 재시도 한계가 «수명 제한»으로
    #: 작동해서, 오래 살아남은 파일일수록 죽기 쉬워진다 (ADR 0011 §3).
    attempt_count: int = 0
    error: str | None = None


@dataclass(slots=True)
class FileEvent:
    """리니지 한 행. **계보의 정본은 이것이 쌓인 테이블이다** (ADR 0012 §6).

    Dagster 의 asset 그래프는 컴포넌트 단위의 «창»이지 정본이 아니다.
    엔진을 지워도 계보는 남아야 한다 — 그것이 이 제품이 파는 것이기 때문이다.
    """

    file_id: int
    step: Step
    status: EventStatus
    input_uri: list[str] = field(default_factory=list)
    output_uri: list[str] = field(default_factory=list)
    external_job_ref: str | None = None
    #: 「어떤 코드가 이 결과를 만들었나」의 답. 외주 계약의 협상 조건이다.
    component_version: str | None = None
    #: 「어느 런이 이 전이를 했나」 — 디버깅용 참조이지 계보의 축이 아니다.
    #: ADR 0012 로 `run_id` 의 격이 여기까지 내려왔다.
    dagster_run_ref: str | None = None
    #: 판정을 어떤 기준으로 받았나 (ADR 0013 §3).
    policy_version: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)
    occurred_at: datetime | None = None


__all__ = [
    "TERMINAL",
    "Connection",
    "Direction",
    "EventStatus",
    "FileEvent",
    "Job",
    "JobFile",
    "JobStatus",
    "PipelineFile",
    "Status",
    "Step",
    "parse_or_none",
]
