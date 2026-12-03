"""오케스트레이터가 «듣는» 문 (:3071)

    POST /callback/{run_id}?a=…&t=…  OR-IF-001   POST /jobs                  OR-IF-003
    GET  /health                     OR-IF-002   POST /jobs/{job_id}/start   OR-IF-004
    GET  /jobs/{job_id}              OR-IF-005   GET  /runs/{run_id}         OR-IF-006
    GET  /runs/{run_id}/lineage      OR-IF-007   GET  /jobs/{job_id}/lineage OR-IF-007
    GET  /jobs/{job_id}/runs/{run_id}/download?filename=…   run 산출물 다운로드 URL
    GET  /storage/download?uri=s3://…                       S3 URI 다운로드 URL
    GET  /jobs/{job_id}/lineage/documents · …/lineage/documents/{document_nm} ·
         …/lineage/components/{component_nm} ·
         …/lineage/graph                                    OR-IF-014 (화면용 · run 객체)

- `/execute` 는 열지 않음 — 오케스트레이터가 «보내는» 자리이지 받는 자리가 아님
- Dagster 와 다른 프로세스. 이 파일은 `dagster` 를 import 안 함 (`test_03`)
- 응답 코드가 컨테이너에게 지시 — 200: 끝(이미 끝난 run 도 200) · 404: 재시도 금지 ·
  422: 요청이 틀림 · 5xx: 재시도. **이미 끝난 run 에 4xx 를 주면 무한히 두드림**
"""

from __future__ import annotations

import json
import math
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg
from fastapi import FastAPI, Header, HTTPException, Path, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import identity, uri
from .adapters.protocol import (
    CALLBACK_COMPLETED,
    CALLBACK_FAILED,
    CallbackResult,
)
from .adapters.transitions import JobProgress, Transitions, connect, elapsed_seconds
from .settings import OrchestratorSettings
from .stages import concurrency, external, kpi, timeline, timing
from .stages.table import (
    PIPELINE,
    POLICY,
    REVIEW_STAGES,
    SCREEN_STAGES,
    SIDE_STAGES,
    first_stage,
    next_stage,
    stage_of,
    stages_of,
    standby_kind,
)
from .state import RUN_OPEN, Hold, Job, JobStatus, Run, RunEdge, RunStatus, RunType
from .storage import ObjectStore, Store
from .uri import MalformedUri, under

COMPONENT = "ardp-handler"

#: `/docs` 첫 화면에 뜨는 글. **여기 처음 온 사람이 읽는 유일한 문서다** —
#: 「누가 누구를 부르는가」를 모르면 `/callback` 이 왜 있는지부터 안 보인다.
API_DESCRIPTION = """
`ardp-handler` 가 **듣는** 문입니다 (:3071).

### 오케스트레이터는 보내고 기다리지 않습니다

실제 처리는 1분~1시간이고 예측할 수 없습니다. 끝날 때까지 HTTP 를 붙잡고 있으면
런 하나가 실행 슬롯을 그만큼 점유합니다. 그래서 **요청과 결과가 다른 연결입니다.**

```
오케스트레이터                                   컴포넌트 컨테이너
     │  ① GET /health                                │
     │ ─────────────────────────────────────────────▶│
     │  ② POST /{module_id}/execute                  │
     │     { input_uri, output_uri, callback_url }   │
     │ ─────────────────────────────────────────────▶│  202 Accepted
     │        ▓▓▓ 여기서 연결이 끊긴다 ▓▓▓            │  ▓▓▓ 작업 수행 ▓▓▓
     │  ③ POST {callback_url}                        │
     │ ◀─────────────────────────────────────────────│  ← 이 스펙의 `/callback`
```

①②는 **여기 없습니다** — 오케스트레이터가 «보내는» 쪽이라 각 컴포넌트의 스펙에 있습니다.
이 문서에 있는 것은 ③ 콜백과, 화면이 쓰는 조회·등록입니다.

### 읽는 순서

| 무엇을 하려는가 | 볼 곳 |
|---|---|
| 컴포넌트를 만든다 | `callback` — 응답 코드가 곧 지시입니다 |
| Job 화면을 만든다 | `job` — 등록 → 시작 → 목록 → 상세 순 |
| 「이 파일이 어디서 왔나」를 답한다 | `lineage` |

### 두 가지 어휘가 있습니다 — 섞으면 안 됩니다

- **실행 단계**(`component_nm`/`module_nm`) — `PIPELINE` 표 그대로.
  `GET /jobs/{job_id}` 의 `pipeline`
- **화면 칸**(`stage_id`) — `ingest` · `extract` · `semantic` · `relation` · `package` 다섯.
  `GET /jobs/{job_id}/details` 의 `stages`

컴포넌트 하나가 여러 단계를 맡을 수 있어서 둘의 수가 다릅니다.

### 에러 본문

2xx 가 아닌 답은 **전부** `{ "ok": false, "error": "…" }` 입니다 (`ErrorOut`).
FastAPI 기본값인 `{"detail": …}` 이 아닙니다. 예외는 요청 본문이 스키마에 안 맞을
때(422)뿐이고 그것은 FastAPI 가 직접 냅니다.
"""

#: 태그 순서가 `/docs` 의 묶음 순서다. 설명을 달아 두지 않으면 이름만 나온다.
API_TAGS = [
    {"name": "system", "description": "이 컨테이너가 떠 있는가."},
    {
        "name": "callback",
        "description": "**컴포넌트가 부르는 자리.** 작업이 끝났다는 사실은 여기로만 들어온다. "
        "화면은 쓰지 않는다.",
    },
    {
        "name": "job",
        "description": "**화면이 부르는 자리.** Job 의 등록 · 시작 · 조회 · 재발행.",
    },
    {
        "name": "kpi",
        "description": "**대시보드의 수치.** 재료는 전부 이 컴포넌트의 run 기록이다 — "
        "다른 컴포넌트에 묻지 않는다.",
    },
    {
        "name": "lineage",
        "description": "**무엇이 무엇에서 나왔는가.** 간선은 추정이 아니라 다음 run 을 연 "
        "트랜잭션이 남긴 행이다.",
    },
]

#: 요청 1건이 쓰는 저장소를 여는 자리.
#: **테스트가 «DB 없이» 규약을 확인하는 자리**이기도 함 —
#: 중복 콜백이 두 번 전이하지 않는지는 Postgres 없이도 검사 가능해야 함.
RepoFactory = Callable[[], Any]

#: 아직 run 이 하나도 없는 단계의 표시. 저장하지 않고 조회 때 만듦 (`OR-206`).
PENDING = "PENDING"

#: 커넥터 `ardp.con_scans.status` 의 「다 훑었다」. **남의 어휘라 여기 한 곳에만 적는다** —
#: 저쪽이 값을 바꾸면 고칠 자리가 하나여야 한다.
SCAN_DONE = "done"

#: `GET /jobs` 의 `counts` 가 세는 상태. 순서가 응답 필드 순서다.
#:
#: `JobStatus` 전부가 아니다 — `CANCELED` 는 응답에 넣지 않는다. 넣게 되면 여기
#: 더한다. 빠뜨리면 `counts.total` 이 전체 Job 수보다 적어진다.
COUNTED_STATUSES: tuple[JobStatus, ...] = (
    JobStatus.DRAFT,
    JobStatus.RUNNING,
    JobStatus.STANDBY,
    JobStatus.DONE,
    JobStatus.FAILED,
)


class CallbackBody(BaseModel):
    """§2.2 의 콜백 본문.

        { "status": COMPLETED | FAILED, "status_msg": …,
          "output_uri": …, "component_version": … }

    - **모르는 필드는 통과** (`extra="allow"`). 필드를 더하는 일이 곧 다운타임이면 안 됨
    - `status_msg` 의 타입을 강제하지 않음 — 계약이 모양을 안 정했다
    """

    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "examples": [
                {
                    "status": "COMPLETED",
                    "status_msg": {"size_bytes": 20480, "pages": 12},
                    "output_uri": "s3://ardp/job/7/2/1f3c…/result_2146252.pdf",
                    "component_version": "0.4.1",
                },
                {
                    "status": "FAILED",
                    "status_msg": "timeout while parsing page 3",
                    "output_uri": None,
                    "component_version": "0.4.1",
                },
            ]
        },
    )

    status: str = Field(
        description="`COMPLETED` 또는 `FAILED`. **이 둘뿐이다** — 다른 값은 422 로 거절한다"
    )
    #: **스펙에 `any` 로 나가는 자리다.** 좁히지 않는 것이 규칙이다 —
    #: 컴포넌트마다 담는 것이 다르고(크기·페이지 수·실패 사유), 계약(§2.2)이
    #: 모양을 안 정했다. 여기서 모델을 만들면 컴포넌트가 필드를 하나 더할 때마다
    #: 오케스트레이터가 422 를 뱉는다. 읽는 쪽이 필요한 키만 꺼내 쓴다.
    status_msg: Any = Field(
        default=None,
        description='자유 형식. 성공이면 산출물 메타(`{"size_bytes": 20480}` 등), '
        "실패면 사유 문자열. **타입을 강제하지 않는다** — 계약이 모양을 안 정했고 "
        "오케스트레이터는 해석하지 않고 `orc_run.status_msg` 에 그대로 넣는다",
    )
    output_uri: str | None = Field(
        default=None,
        description="컴포넌트가 산출물을 실제로 쓴 자리. **우리가 준 `output_uri` «밑»이어야 "
        "한다** — 벗어나면 422. `COMPLETED` 인데 비면 422",
    )
    component_version: str | None = Field(
        default=None, description="일한 컨테이너의 버전. 시도 행에 그대로 남는다"
    )


#: 우선순위의 범위. 밖이면 422. 정수만 — 「조금 더 먼저」는 사람이 숫자로 말한다.
PRIORITY_MIN, PRIORITY_MAX = -100, 100


class JobIn(BaseModel):
    """`POST /jobs` 본문 (`OR-IF-003`).

    - 대상은 **`scan_ids` 로 받는다.** 선택의 정본이 커넥터의
      `scan_items.is_selected` 라, 화면이 그것을 내려받아 되올릴 이유가 없다.
      수만 줄짜리 요청 본문도 사라진다
    - `parameters` 는 컴포넌트의 `parameters` 로 **그대로** 넘어감 (§2.2).
      `domain_code` 같은 «남의» 어휘가 여기 담긴다
    """

    job_name: str = Field(description="화면에 보이는 Job 이름", examples=["2026-09 VOC 적재"])
    scan_ids: list[int] = Field(
        min_length=1,
        description="커넥터 `ardp.con_scans.scan_id` 목록. 훑기가 «끝난»(`done`) 스캔만 "
        "받는다 — 진행 중이면 400. 선택 항목이 0건이어도 400",
        examples=[[12, 13]],
    )
    destination_connection_id: int = Field(
        description="목적지로 쓸 Connection 의 번호. 커넥터 `ardp.con_connections."
        "connection_id` 이고 `direction_type='destination'` 으로 등록된 것이어야 한다",
        examples=[7],
    )
    #: **스펙에 `any` 로 나가는 자리다.** 여기 담기는 어휘는 «남의» 것이라
    #: 오케스트레이터가 모델을 가질 수 없다.
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="컴포넌트의 `parameters` 로 **그대로** 넘어가는 실행 옵션 (§2.2). "
        "`domain_code` 처럼 뒤쪽 컴포넌트만 아는 키가 담긴다 — 오케스트레이터는 읽지 않는다",
        examples=[{"domain_code": "VOC", "ocr": True}],
    )
    #: 이 Job 이 «대체하는» 이전 Job — 데이터의 버전 사슬 (`OR-IF-008`). 없으면 새 계열.
    supersedes_job_id: int | None = Field(
        default=None,
        description="이 Job 이 대체하는 이전 Job. 버전 사슬의 부모다. 새 계열이면 `null`",
    )
    #: 012 — 선점 순서. 시작하기 전에 정해 두는 것이 자연스러워 등록에서도 받는다.
    priority: int = Field(
        default=0,
        ge=PRIORITY_MIN,
        le=PRIORITY_MAX,
        description="선점 순서. 클수록 먼저. 뒤에 `PUT /jobs/{job_id}/priority` 로 바꿀 수 있다",
    )
    #: 023 — `parameters` 안이 아니라 본문 최상위. 멈출지 말지는 오케스트레이터의 판단이고
    #: `parameters` 는 읽지 않고 컴포넌트로 넘기는 자리이기 때문.
    review_stages: list[str] = Field(
        default_factory=list,
        description="사용자 검토를 걸 칸. `extract` · `semantic` · `relation` · `package` 중에서 "
        "고른다. 그 칸의 run 은 검수 대기(`STANDBY`)로 열리고 승인해야 실행된다 — 검토 대상은 "
        "앞 칸의 결과다(`semantic` 이면 추출 결과). 모르는 칸이거나 `ingest` 면 422. "
        "뒤에 `PUT /jobs/{job_id}/steps/{stage_id}/review` 로 바꿀 수 있다",
        examples=[["semantic", "package"]],
    )

    @field_validator("review_stages")
    @classmethod
    def _known_review_stages(cls, value: list[str]) -> list[str]:
        unknown = [stage for stage in value if stage not in REVIEW_STAGES]
        if unknown:
            raise ValueError(
                f"검토를 걸 수 없는 칸: {', '.join(unknown)} — {', '.join(REVIEW_STAGES)} 중에서"
            )
        #: 저장 순서는 칸 순서. 요청 순서를 따르면 같은 설정이 Job 마다 다르게 보인다.
        return [stage for stage in REVIEW_STAGES if stage in value]


# ── 조회 응답의 모양 ──────────────────────────────────────────────
#
# **모델을 선언하는 이유** — `ardp-app-api` 는 컴포넌트의 `openapi.json` 을 그대로
# 중계하고(`swagger.py`), 프론트는 거기서 타입을 만든다. 라우트가 `-> Any` 면
# 스펙이 비고 화면은 `any` 를 쓴다.
#
# 모양을 새로 만들지 않는다. `counts` 는 `GET /jobs/{job_id}/details` 가 이미
# 내보내는 객체이고, 같은 여섯 수를 배열로 다시 내면 화면 한 곳이 같은 값을 두
# 방식으로 읽는다.


class StageCounts(BaseModel):
    """단계 한 칸의 상태별 run 수. 키는 `ardp.orc_run.status` 를 소문자로 한 것이다.

    `total` 은 상태의 합이 아니라 «분모»다 — 그 단계까지 살아온 대상 수. 그 단계에
    run 이 하나도 없으면 `None` 이고, 그것이 「없다」와 「0건이다」를 가른다.
    """

    total: int | None = Field(
        description="상태의 합이 아니라 «분모»다. 그 단계에 run 이 하나도 없으면 "
        "`null` 이고, 그것이 「없다」와 「0건이다」를 가른다"
    )
    registered: int
    requested: int
    standby: int = Field(
        default=0, description="검수 대기(`STANDBY`) — 승인해야 큐에 들어간다 (019)"
    )
    running: int
    completed: int
    failed: int
    aborted: int


class JobProgressOut(BaseModel):
    percent: int
    at: str | None


class JobStageSummaryOut(BaseModel):
    id: str
    status: JobStatus
    failed: int


class JobListRowOut(BaseModel):
    job_id: int
    title: str
    status: JobStatus
    created_at: str | None
    file_count: int
    progress: JobProgressOut
    stages: list[JobStageSummaryOut]
    priority: int = Field(default=0, description="선점 순서. 클수록 먼저 (012)")
    held: bool = Field(default=False, description="보류 행이 하나라도 있으면 `true` (012)")


def _total_pages(total: int, size: int) -> int:
    """**0 페이지짜리 화면은 없다.** 빈 목록도 1페이지로 센다.

    커넥터의 `Page.total_pages` 와 같은 규칙이다. 두 컴포넌트가 같은 목록 봉투를
    내기로 했으므로 (contracts/interface.md 공통 페이지네이션) 계산도 같아야 한다.
    """
    return max(1, math.ceil(total / size)) if size else 1


class JobCountsOut(BaseModel):
    total: int = Field(description="아래 상태의 합. 취소된 Job 은 세지 않는다")
    draft: int
    running: int
    standby: int = Field(default=0, description="검수 대기 Job — 검수 요청 목록의 수 (019)")
    done: int
    failed: int


class JobPageOut(BaseModel):
    """`GET /jobs` 의 응답.

    쪽 형식(`page` · `size` · `total` · `total_pages`)은 커넥터 `ConnectionPage` ·
    `OR-IF-013` · `OR-IF-014` 와 같다 — 목록마다 모양이 다르면 화면이 쪽 계산을 여러 벌 쓴다.
    `counts` 는 이 조회에만 있다 (필터와 «무관한» 상태별 Job 수).
    """

    total: int = Field(description="필터를 적용한 건수. `counts` 와 달리 검색 · 상태에 따라 변한다")
    counts: JobCountsOut
    items: list[JobListRowOut]
    page: int = Field(default=1, description="1부터")
    size: int = Field(default=10, description="한 쪽에 담은 건수")
    total_pages: int = Field(default=0, description="`total` 이 0 이면 0")


class JobStageDetailOut(BaseModel):
    id: str
    status: JobStatus
    percent: int
    counts: StageCounts
    held: bool = Field(
        default=False,
        description="이 칸이 보류 중인가 — Job 전체 보류이거나 이 칸의 모듈에 보류가 있다 (012)",
    )
    standby: bool = Field(default=False, description="이 칸에 standby 가 걸려 있나 (019)")
    standby_kind: str = Field(
        default="",
        description="standby 를 걸면 어떻게 되나 — `pass`(기존 결과 채택) · `hold`(검수 대기)",
    )
    review: bool = Field(
        default=False,
        description="이 칸에 사용자 검토가 걸려 있나 — 도착한 run 이 검수 대기로 열린다 (023)",
    )
    started_at: datetime | None = Field(
        default=None,
        description="이 칸의 run 이 처음 생성된 시각입니다. 1단계는 첫 run 을 요청한 시각입니다. "
        "해당 run 이 없으면 `null` 입니다",
    )
    finished_at: datetime | None = Field(
        default=None,
        description="처리 중이거나 요청 대기 중인 run 이 있으면 조회 시각입니다. "
        "보류로 요청이 멈췄으면 보류 시각, 그 외에는 마지막 run 이 끝난 시각입니다. "
        "`started_at` 이 `null` 이면 `null` 입니다",
    )
    elapsed_seconds: int | None = Field(
        default=None, description="`finished_at` 과 `started_at` 의 차이입니다. 초 단위로 버립니다"
    )


class JobDetailsOut(BaseModel):
    job_id: int
    stages: list[JobStageDetailOut]


class StagePipelineOut(BaseModel):
    """`GET /jobs/{job_id}/steps/{stage_id}/pipeline` 의 응답.

    `/details` 의 `stages[]` 한 칸에 `job_id` 와 `stage_id` 를 앞에 붙인 것이다.
    """

    job_id: int
    stage_id: str
    status: str = Field(
        description="`DRAFT` · `RUNNING` · `DONE` · `FAILED`. 퍼센트에서 파생시킨 "
        "«칸»의 표시 상태이고 `orc_run.status` 어휘가 아니다"
    )
    percent: int
    counts: StageCounts
    held: bool = Field(default=False, description="이 칸이 보류 중인가 (012)")


class JobConnectionRow(BaseModel):
    """Job 의 원천 커넥션 한 줄과 1단계 결과.

    `config` 는 해석하지 않고 그대로 낸다 — 모양은 유형이 정한다 (`ddl/003`).
    `secret` 은 여기 없다. 평문이라 나가면 그대로 샌다.
    """

    job_connection_id: int
    connection_nm: str = Field(description="표시용 이름. 등록 시점 Connection 의 이름이다")
    connection_type: str
    #: **스펙에 `any` 로 나가는 자리다.** 유형마다 키가 달라서 좁힐 수 없고,
    #: 좁히면 커넥터에 드라이버가 하나 늘 때마다 여기도 고쳐야 한다.
    config: dict[str, Any] = Field(
        description="등록 때 굳힌 접속 정보 사본. 유형이 모양을 정한다. "
        "`secret` 은 여기 없다 — 평문이라 나가면 그대로 샌다"
    )
    total: int = Field(description="이 커넥션에서 온 1단계 run 수")
    completed: int
    failed: int
    aborted: int


class JobConnectionsOut(BaseModel):
    """`GET /jobs/{job_id}/connections` 의 응답."""

    job_id: int
    items: list[JobConnectionRow]


class StageOutputRow(BaseModel):
    """산출물 한 줄 = run 한 건의 «최신 시도».

    `input_uri` 는 URI 가 아니라 원천 «안»의 경로다. FTP 는 `/archive/…`,
    PostgreSQL 은 `voc.consult_log` 처럼 유형마다 모양이 다르다. 어느 서버인지는
    `orc_run.job_connection_id` 가 안다.
    """

    run_id: str
    attempt_seq: int
    name: str = Field(description="`input_uri` 의 마지막 세그먼트")
    input_uri: str = Field(
        description="원천 «안»의 경로다. URI 가 아니고 유형마다 모양이 다르다 — "
        "FTP 는 `/download/manual_en.pdf`, PostgreSQL 은 `voc.consult_log`"
    )
    output_uri: str | None
    status: str = Field(
        description="`ardp.orc_run.status` 그대로. 단계 칸의 표시 상태와 낱말이 "
        "겹치지만 가리키는 것이 다르다 — 이쪽은 run 한 건이다"
    )
    size_text: str | None = Field(
        description="산출물 크기입니다. 컴포넌트가 알려 준 값이 없거나 읽을 수 없으면 `null` 입니다"
    )
    completed_at: datetime | None


class JobOutputStageOut(BaseModel):
    """파일 한 건의 단계 한 칸. 그 파일이 도달하지 않은 단계는 모든 값이 `null` 입니다."""

    id: str = Field(description="화면 칸 이름")
    status: str | None = Field(description="`ardp.orc_run.status` 그대로입니다")
    run_id: str | None = Field(
        description="이 칸의 run 입니다. `package` 는 발행 run 이 있으면 발행 run 입니다. "
        "n-file 단계는 같은 run 을 여러 파일이 공유합니다"
    )
    started_at: datetime | None = Field(description="run 을 보낸 시각입니다. 보내기 전이면 `null`")
    finished_at: datetime | None = Field(
        description="run 이 끝난 시각입니다. 진행 중이면 조회 시각입니다"
    )
    elapsed_seconds: int | None = Field(description="초 단위로 버립니다")


class JobOutputRow(BaseModel):
    """수집 run 한 건과 그 파일이 거친 단계."""

    run_id: str = Field(description="수집 run 입니다. 이 줄의 대표 식별자입니다")
    input_name: str = Field(
        description="`orc_run.input_name` 입니다. 없으면 `input_uri` 의 마지막 조각입니다"
    )
    connection_nm: str | None
    stages: list[JobOutputStageOut] = Field(description="다섯 칸이 화면 순서로 항상 옵니다")


class JobOutputsOut(BaseModel):
    """`GET /jobs/{job_id}/outputs` 의 응답."""

    job_id: int
    items: list[JobOutputRow]
    total: int = Field(description="검색 뒤의 수집 run 수입니다")
    page: int
    size: int
    total_pages: int


class StageOutputsOut(BaseModel):
    """`GET /jobs/{job_id}/steps/{stage_id}/outputs` 의 응답.

    `total` 은 «거른 뒤»의 건수다. 실패·중단 행도 들어 있고 그 행의 `output_uri` 는
    `None` 이다.
    """

    items: list[StageOutputRow]
    total: int
    page: int
    size: int
    total_pages: int = Field(
        default=1, description="`total` 이 0 이어도 1. 커넥터 `ConnectionPage` 와 같은 규칙"
    )


class JobErrorRow(BaseModel):
    """최신 시도가 실패한 run 한 건."""

    run_id: str
    stage_id: str = Field(description="화면 칸 이름")
    retry_count: int = Field(description="재시도 횟수입니다. 첫 시도에서 실패했으면 0")
    file_name: str = Field(
        description="그 run 이 처리한 원본 파일명입니다. Jira 는 이슈 제목이고, 제목이 비어 "
        '있으면 이슈 키입니다. 원본이 여럿이면(n-file 단계) `""` 입니다'
    )
    error_msg: str = Field(
        description="`status_msg` 가 `error` 키를 가진 JSON 이면 그 값, 아니면 원문입니다"
    )
    completed_at: datetime | None = Field(description="실패한 시각입니다")


class JobErrorsOut(BaseModel):
    """`GET /jobs/{job_id}/errors` 의 응답."""

    items: list[JobErrorRow]
    total: int = Field(description="검색 뒤의 실패 run 수입니다")
    page: int
    size: int
    total_pages: int


class ErrorOut(BaseModel):
    """**2xx 가 아닌 답은 전부 이 모양이다** (`_refuse`).

    FastAPI 기본값인 `{"detail": …}` 이 **아니다.** 화면이 `detail` 을 읽으면
    언제나 `undefined` 다. 예외는 요청 본문이 스키마에 안 맞을 때(422)뿐이고,
    그것은 FastAPI 가 직접 낸다.
    """

    ok: bool = Field(default=False, description="거절이라 언제나 `false`")
    error: str = Field(
        description="사유. 사람이 읽는 한국어 문장이고 화면에 그대로 띄워도 된다",
        examples=["모르는 job"],
    )


#: 라우트가 `_refuse` 로 내는 코드를 스펙에 «적는» 자리.
#:
#: 적지 않으면 스펙에 200 과 422 만 남고, 화면은 404 · 409 본문의 모양을 모른 채 짠다.
#: 생성된 타입에 없는 것을 화면이 읽으면 그것이 곧 `any` 다.
def _errors(*codes: tuple[int, str]) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorOut, "description": why} for code, why in codes}


class HealthOut(BaseModel):
    """`GET /health` 의 응답."""

    status: str
    component: str
    component_version: str


class CallbackAckOut(BaseModel):
    """`POST /callback/{run_id}` 의 응답."""

    ok: bool
    outcome: str = Field(
        description="`completed`(전진) · `failed`(실패 기록) · "
        "`already`(이미 끝난 run 이라 아무것도 안 옮겼다)"
    )


class JobCreatedOut(BaseModel):
    """`POST /jobs` 의 응답."""

    job_id: int
    status: JobStatus
    file_count: int = Field(description="방금 등록한 대상 수. 컬럼을 읽은 값이 아니다")
    review_stages: list[str] = Field(
        default_factory=list, description="저장된 검토 칸. 칸 순서로 정렬된다 (023)"
    )


class RerunIn(BaseModel):
    """`POST /jobs/{job_id}/rerun` 본문. 이름만 바꿀 수 있다.

    실행 옵션(`parameters`)과 우선순위는 옛 Job 의 값을 그대로 쓴다. 옵션을 받으려면
    키를 검증할 스키마가 먼저 있어야 하는데, 아직 없다 — 모르는 키가 조용히 실린다.
    """

    #: Swagger 는 본문 칸을 예시로 미리 채운다. 이름 예시를 두면 그대로 실행돼 그 이름의
    #: Job 이 생기므로, 기본 예시는 빈 본문(옛 이름 그대로)이다.
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{}]})

    job_name: str | None = Field(
        default=None,
        min_length=1,
        description="새 Job 이름. 없으면 옛 Job 이름을 그대로 쓴다",
    )


class RerunOut(BaseModel):
    """`POST /jobs/{job_id}/rerun` 의 응답."""

    job_id: int = Field(description="새로 만든 Job 번호")
    status: JobStatus = Field(description="늘 `RUNNING` — 만들면서 바로 시작한다")
    file_count: int = Field(description="새 Job 에 등록한 대상 수")
    supersedes_job_id: int = Field(description="이 Job 이 대체하는 옛 Job — 요청 경로의 번호")


class JobStartedOut(BaseModel):
    """`POST /jobs/{job_id}/start` 의 응답."""

    job_id: int
    status: JobStatus


class GdGroupJobOut(BaseModel):
    """GD 그룹을 쓰는 Job 한 건."""

    job_id: int
    name: str = Field(description="Job 제목")
    status: str


class GdGroupJobsOut(BaseModel):
    """`GET /gd_groups/{gdb_job_id}/jobs` 의 응답."""

    jobs: list[GdGroupJobOut]


# ── 배치 제어 (ddl/012 · docs/design/0003) ─────────────────────────────


class HoldOut(BaseModel):
    """보류 한 줄. `stage_id` 가 `null` 이면 Job 전체."""

    stage_id: str | None = Field(
        description="화면 칸 이름. `null` 이면 Job 전체 보류. `package` 는 봉인·발행 둘을 접은 것"
    )
    held_at: datetime | None
    held_by: str | None = Field(description="요청 헤더 `X-Ardp-User`. 없으면 `null`")
    reason: str | None


class HoldIn(BaseModel):
    """`POST /jobs/{job_id}/holds` 본문."""

    stage_id: str | None = Field(
        default=None,
        description="보류할 화면 칸. `null` 이면 Job 전체. `ingest` · `extract` · `semantic` · "
        "`relation` · `package` 중 하나",
    )
    reason: str | None = Field(default=None, max_length=4000)


class HoldsOut(BaseModel):
    """`POST` · `DELETE /jobs/{job_id}/holds…` 의 응답 — 남은 보류 전부."""

    job_id: int
    holds: list[HoldOut]


class PriorityIn(BaseModel):
    priority: int = Field(ge=PRIORITY_MIN, le=PRIORITY_MAX, description="클수록 먼저")


class PriorityOut(BaseModel):
    job_id: int
    priority: int
    previous: int


class RetryOut(BaseModel):
    """`POST /jobs/{job_id}/steps/{stage_id}/retry` 의 응답 — 한 일의 수."""

    job_id: int
    stage_id: str
    reopened: int = Field(description="`FAILED` → 새 시도 `REQUESTED`")
    opened: int = Field(description="앞 단계는 끝났는데 자식이 없던 자리를 새로 열었다")
    skipped: int = Field(description="`COMPLETED` · 열린 시도가 있는 run — 손대지 않았다")
    held: bool = Field(description="재개한 run 이 보류에 걸려 있어 열렸어도 집히지 않는다")
    job_status: JobStatus


class QueueNextOut(BaseModel):
    job_id: int
    title: str
    priority: int
    waiting: int


class QueueCountsOut(BaseModel):
    waiting: int = Field(description="`REQUESTED` · 미선점 · 보류 아님 — 지금 집을 수 있는 것")
    claimed: int = Field(description="`REQUESTED` · 선점됨(requested_at 최근) · 미전송")
    held: int = Field(description="`REQUESTED` · 보류로 집히지 않는 것")
    running: int = Field(description="`RUNNING` — in-flight")
    failed_1h: int = Field(description="최근 1시간 `FAILED` 확정")


class QueueRowOut(BaseModel):
    """모듈 하나의 큐 — 컴포넌트 축. `package` 칸은 여기서 합치지 않는다 (봉인·발행은 다른 큐)."""

    sequence_no: int
    stage_id: str
    component_nm: str
    module_nm: str
    run_type: str
    component_version: str | None = Field(description="카탈로그가 마지막으로 들은 판")
    limit: int = Field(description="in-flight 한도 (`settings.limit_for`)")
    counts: QueueCountsOut
    next: list[QueueNextOut] = Field(description="지금 순서대로 집힐 Job — 우선순위가 보이는 자리")


class QueuesOut(BaseModel):
    """`GET /queues` 의 응답."""

    at: datetime
    queues: list[QueueRowOut]


class KpiOut(BaseModel):
    """지표 하나."""

    key: str = Field(description="지표 이름. 화면이 이 값으로 라벨을 고른다")
    value: float | None = Field(
        description="값. `null` 은 0 이 아니다 — 컴포넌트가 그 수치를 콜백에 싣지 않아 못 셌다"
    )
    unit: str = Field(description="`count` · `bytes` · `percent` · `seconds` · `ratio`")


class ComponentKpiOut(BaseModel):
    """컴포넌트 하나의 카드 — 컨테이너 하나가 카드 한 장이다."""

    component: str = Field(description="`connector` · `extractor` · `dce` · `packager`")
    component_nms: list[str] = Field(
        description="이 카드에 합친 카탈로그 컴포넌트 이름. `dce` 는 의미 분석 · 관계 분석 둘이다"
    )
    component_version: str | None = Field(description="카탈로그가 마지막으로 들은 판")
    completed: int = Field(description="성공으로 끝난 run 수 (최신 시도 기준)")
    failed: int = Field(description="실패로 확정된 run 수 (최신 시도 기준)")
    running: int = Field(description="지금 컴포넌트가 처리 중인 run 수")
    waiting: int = Field(description="대기열의 run 수")
    kpis: list[KpiOut]


class ComponentKpisOut(BaseModel):
    """`GET /kpis/components` 의 응답."""

    at: datetime
    components: list[ComponentKpiOut]


class ThroughputDayOut(BaseModel):
    """하루치 닫힌 Job 수."""

    date: date
    done: int = Field(description="그날 `DONE` 으로 닫힌 Job 수")
    failed: int = Field(description="그날 `FAILED` 로 닫힌 Job 수")


class JobKpisOut(BaseModel):
    """`GET /kpis/jobs` 의 응답."""

    at: datetime
    tz: str
    days: list[ThroughputDayOut] = Field(description="오래된 날부터. 마지막이 오늘이다")
    retry_rate: float | None = Field(
        description="실패 뒤 다시 시도된 run 의 비율(%). run 이 한 건도 없으면 `null`"
    )
    policy_version: str | None = Field(
        description="가장 최근 판 스냅샷의 판 번호. 스냅샷이 없거나 콜백에 없으면 `null`"
    )


class TimingJobOut(BaseModel):
    started_at: datetime
    parameters: dict[str, Any] = Field(default_factory=dict)
    file_count: int = 0
    failed_file_count: int = 0
    chunk_count: int | None = None
    processing_ms: float | None = None
    job_id: int
    title: str
    status: str
    completed_at: datetime = Field(description="기간 안에서 마지막으로 끝난 단계 시도의 시각입니다")


class TimingJobsOut(BaseModel):
    jobs: list[TimingJobOut]


class StageTimingOut(BaseModel):
    file_count: int = 0
    stage_id: str
    run_type: str
    status: str = Field(
        description="`completed` · `failed` · `running` · `standby`(검수 대기) · "
        "`adopted`(실행 없이 기존 결과 채택) · `not_run`(시도 없음)"
    )
    started_at: datetime | None = Field(description="컴포넌트에 처음 보낸 시각입니다")
    ended_at: datetime | None = Field(description="열린 시도가 있으면 `null` 입니다")
    processing_ms: float | None = Field(
        description="대기를 뺀 실제 처리 시간입니다. 컴포넌트에 보낸 시각~콜백 시각 구간들의 "
        "합집합이라 병렬 run 은 한 번만 셉니다. 대기열 · 배리어 · 검수 대기는 빠지고 컴포넌트 "
        "내부 대기는 포함될 수 있습니다. `running` 이면 지금까지의 시간이라 확정값이 아닙니다. "
        "보낸 시도가 없으면 `null` 입니다"
    )
    runs: int = Field(description="run 수입니다. `1-file` 칸은 문서 수와 같습니다")
    attempts: int = Field(description="재시도를 포함한 시도 수입니다")
    completed_runs: int
    failed_runs: int
    open_runs: int
    chunk_count: int | None = Field(
        description="의미 분석 칸만 값이 있습니다. 성공한 run 의 Chunk 수 합입니다. "
        "다른 칸 또는 계보에 Chunk 기록이 없으면 `null` 입니다"
    )


class TimelineSegmentsOut(BaseModel):
    """시도의 구간 길이(ms). 해당 없는 구간은 `null` 입니다 (`stages/timeline.py`)."""

    queue_ms: float | None = Field(
        description="보내기 전 대기입니다. 대기열 · 판 스냅샷 대기 · 재시도 백오프와, "
        "`reviewable` run 이면 검수 대기도 포함됩니다"
    )
    inner_ms: float | None = Field(description="컴포넌트가 받은 뒤 첫 step 까지의 대기입니다")
    steps_ms: float | None = Field(description="계보의 첫 step 시작 ~ 마지막 step 끝입니다")
    tail_ms: float | None = Field(
        description="마지막 step 뒤 콜백까지, 또는 step 시각이 없는 시도의 전체입니다"
    )
    failed_ms: float | None = Field(description="실패 · 취소 시도가 컴포넌트에 가 있던 시간입니다")


class TimelineAttemptOut(BaseModel):
    attempt_seq: int
    status: str
    reason: str | None = Field(description="성공이 아닌 시도의 사유(앞 500자)입니다")
    ready_at: datetime | None = Field(
        description="보낼 수 있게 된 시각입니다. 첫 칸은 Job 의 첫 전송보다 이르지 않습니다"
    )
    sent_at: datetime | None
    first_step_at: datetime | None
    last_step_at: datetime | None
    completed_at: datetime | None
    component_version: str | None
    segments: TimelineSegmentsOut


class TimelineRunOut(BaseModel):
    run_id: str
    lane: str = Field(
        description="사슬의 칸이면 `stage_id`, 사슬 밖이면 모듈 이름(`policy_snapshot` 등)입니다"
    )
    component_nm: str
    module_nm: str
    reviewable: bool = Field(
        description="STANDBY(검수 대기)로 열렸을 수 있는 run 입니다. 승인 시각이 기록되지 않아 "
        "`queue_ms` 에 검수 대기가 섞였을 수 있습니다"
    )
    attempts: list[TimelineAttemptOut]


class TimelineDocumentOut(TimelineSegmentsOut):
    """문서 하나의 전 단계. 구간은 그 문서의 모든 시도에 대한 합입니다."""

    doc_id: str
    doc_name: str | None
    file_size: int | None
    chunk_count: int | None
    elapsed_ms: float | None = Field(description="첫 준비 ~ 마지막 끝입니다")
    failed_attempts: int
    runs: list[TimelineRunOut]


class JobTimelineOut(BaseModel):
    job_id: int
    title: str
    status: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    documents: list[TimelineDocumentOut] = Field(description="경과가 긴 순서입니다")
    job_runs: list[TimelineRunOut] = Field(
        description="문서 없는 Job 단위 run 입니다 (판 스냅샷 · 제안 가져오기 · 관계 분석 · 패키지)"
    )


class TimelineStepOut(BaseModel):
    run_id: str
    attempt_seq: int
    lane: str
    step: str
    count: int
    sum_ms: float
    wall_ms: float | None = Field(
        description="같은 step 실행 구간의 합집합입니다. `sum_ms / wall_ms` 가 평균 동시 수입니다"
    )
    started_at: datetime | None
    ended_at: datetime | None
    models: list[str] = Field(description="계보에 적힌 모델 이름입니다. 미기록이면 빈 목록입니다")


class TimingDocumentOut(BaseModel):
    job_id: int
    title: str
    status: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    doc_id: str = Field(description="문서(수집 run) 번호입니다")
    doc_name: str | None
    file_size: int | None
    started_at: datetime | None = Field(description="그 문서 run 들의 첫 전송입니다")
    ended_at: datetime | None = Field(description="그 문서 run 들의 마지막 끝입니다")
    failed_attempts: int


class TimingDocumentsOut(BaseModel):
    documents: list[TimingDocumentOut] = Field(description="문서 이름 · 작업 번호 역순입니다")
    truncated: bool = Field(description="한도에서 잘렸으면 참입니다. 검색어로 좁힙니다")


class TimelineOverlapOut(BaseModel):
    """그 시도가 컴포넌트에 가 있던 동안 같은 모듈에 보내져 있던 다른 시도입니다."""

    run_id: str
    attempt_seq: int
    job_id: int
    doc_name: str | None
    status: str
    sent_at: datetime | None
    first_step_at: datetime | None
    last_step_at: datetime | None
    completed_at: datetime | None


class TimelineContentionOut(BaseModel):
    run_id: str
    attempt_seq: int
    total: int = Field(description="겹친 시도 수입니다. `overlaps` 는 앞 30건만입니다")
    overlaps: list[TimelineOverlapOut]


class DocumentTimelineOut(BaseModel):
    job_id: int
    title: str
    status: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    document: TimelineDocumentOut
    job_runs: list[TimelineRunOut]
    block_count: int | None = Field(description="추출 결과의 block 수입니다. 없으면 `null`")
    steps: list[TimelineStepOut] = Field(description="성공 시도의 step 요약입니다")
    contention: list[TimelineContentionOut]


class TimingPointOut(BaseModel):
    file_length: int | None = None
    file_size: int | None = Field(
        default=None,
        description="원본 파일 바이트 수입니다. 수집 run 이 보고한 값이고 없으면 `null` 입니다",
    )
    chunk_length: int | None = None
    chunk_retry_count: int | None = None
    concurrent_count: int | None = Field(
        default=None,
        description="이 step 이 실행되는 동안 같은 단계에서 동시에 처리 중이던 단위의 최대 수"
        "(자신 포함)입니다. 단위는 의미 분석이 Chunk, 나머지가 문서(run)이고 다른 Job 도 셉니다. "
        "계보에 시각이 없으면 `null` 입니다",
    )
    stage: str = Field(
        description="`ingest` · `extract`(문서 단위), `semantic`(Chunk 단위), "
        "`relation`(Job 단위) 중 하나입니다"
    )
    job_id: int
    run_id: str
    attempt_seq: int
    doc_id: str = Field(
        description="문서의 수집 run 입니다. Job 단위인 `relation` 은 빈 문자열입니다"
    )
    doc_name: str | None
    chunk_no: int | None
    section_id: str | None
    section_piece: int | None
    step: str
    step_seq: int = Field(description="계보에 적힌 step 순서입니다. 실행 순서 정렬 기준입니다")
    models: str
    duration_ms: float
    started_at: str | None = Field(description="계보의 step 시작 시각입니다. 없으면 `null` 입니다")
    ended_at: str | None = Field(description="계보의 step 종료 시각입니다. 없으면 `null` 입니다")


class JobStageTimingsOut(BaseModel):
    parameters: dict[str, Any] = Field(default_factory=dict)
    job_id: int
    title: str
    status: str
    stages: list[StageTimingOut]


class JobTimingsOut(BaseModel):
    next_offset: int | None = None
    jobs: list[JobStageTimingsOut] = Field(
        description="요청한 Job 중 있는 것만, `job_id` 순서입니다"
    )
    points: list[TimingPointOut] = Field(
        description="성공한 시도의 step 실행 기록입니다. "
        "한 점이 문서 또는 Chunk × step 실행 한 건입니다"
    )
    truncated: bool = Field(description="`points` 가 한도에서 잘렸으면 참입니다")


class JobPipelineRowOut(BaseModel):
    """`GET /jobs/{job_id}` 의 `pipeline` 한 줄 — `PIPELINE` 표의 단계 하나.

    화면 칸이 아니라 실행 단계라 `bundling` 과 `publishing` 이 각각 한 줄이다.
    """

    sequence_no: int = Field(description="표시·정렬용 번호. 식별자가 아니다")
    component_nm: str
    module_nm: str
    run_type: str
    status: str = Field(
        description="`ardp.orc_run.status` 값 또는 `PENDING`. run 이 하나도 없으면 `PENDING` 이고, "
        "그것이 「아직 안 왔다」와 「없다」를 가른다"
    )
    total: int
    completed: int
    failed: int


class JobDestinationOut(BaseModel):
    """Job 의 목적지 사본. `secret` 은 평문이라 내보내지 않습니다."""

    job_connection_id: int
    connection_nm: str
    connection_type: str
    config: dict[str, Any] = Field(
        description="등록 때 굳힌 접속 정보 사본입니다. 유형이 모양을 정합니다"
    )


class RerunStateOut(BaseModel):
    """마지막 범위 재수행 — `orc_job.rerun_to_stage` · `rerun_started_at` (019)."""

    to: str = Field(description="범위의 끝 칸. 이 칸을 마치면 다음 칸을 열지 않는다")
    started_at: datetime | None


class RerunRangeIn(BaseModel):
    """`POST /jobs/{job_id}/steps/rerun-range` 본문. 값은 retry 와 같은 화면 칸 이름이다."""

    model_config = ConfigDict(populate_by_name=True)

    from_: str = Field(
        default="ingest",
        alias="from",
        description="다시 시작할 칸. `ingest` · `extract` · `semantic` · `relation` · `package`",
    )
    to: str = Field(
        default="package", description="여기까지 다시 하고 멈춘다. `from` 보다 앞이면 422"
    )


class RerunRangeOut(BaseModel):
    """범위 재수행을 «열었다». 보내는 것은 센서다 — 202."""

    job_id: int
    from_: str = Field(alias="from", serialization_alias="from")
    to: str
    reopened: int = Field(
        description="from 칸에서 새 시도를 연(덮어쓰기) · 새로 연 · 패스한 run 수"
    )
    skipped: int = Field(description="앞 칸 결과가 없어 이번에 돌지 않는 run 수")
    started_at: datetime | None
    job_status: JobStatus

    model_config = ConfigDict(populate_by_name=True)


class StandbyIn(BaseModel):
    on: bool = Field(description="`true` 면 켜고 `false` 면 끈다")


class StandbyOut(BaseModel):
    job_id: int
    stage_id: str
    kind: str = Field(description="`pass`(기존 결과 채택) · `hold`(검수 대기)")
    on: bool
    standby_stages: list[str]
    job_status: JobStatus


class ReviewSetOut(BaseModel):
    """`PUT /jobs/{job_id}/steps/{stage_id}/review` 의 응답."""

    job_id: int
    stage_id: str
    on: bool
    review_stages: list[str]
    job_status: JobStatus


class ReviewIn(BaseModel):
    """검수 승인 · 반려의 본문. 비우면 그 칸의 검수 대기 run 전부가 대상이다."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{}]})

    run_ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        description="골라서 처리할 run. 없으면 칸 전체다. 그 칸의 검수 대기(`STANDBY`)가 아닌 "
        "run 이 하나라도 섞이면 409 이고 아무것도 옮기지 않는다",
    )


class CancelOut(BaseModel):
    """`POST /jobs/{job_id}/cancel` 의 응답."""

    job_id: int
    aborted: int = Field(description="`ABORTED` 로 접은 run 수 (대기열 · 검수 대기 · 보낸 것)")
    job_status: JobStatus


class RunCancelOut(BaseModel):
    """`POST /runs/{run_id}/cancel` 의 응답."""

    run_id: str
    job_id: int
    status: RunStatus = Field(description="접은 뒤의 run 상태 — `ABORTED`")
    in_flight: bool = Field(
        description="이미 컴포넌트에 보낸 run 이었다 — 컴포넌트는 끝까지 처리하고 결과는 버린다. "
        "그 콜백이 오거나 실행 타임아웃이 지나야 재시도할 수 있다"
    )
    job_status: JobStatus


class RunRetryOut(BaseModel):
    """`POST /runs/{run_id}/retry` 의 응답."""

    run_id: str
    job_id: int
    attempt_seq: int = Field(description="새로 연 시도 번호")
    status: RunStatus = Field(description="새 시도의 상태 — `REQUESTED`")
    held: bool = Field(description="그 단계가 보류 중이라 열렸어도 집히지 않는다")
    job_status: JobStatus


class ReviewOut(BaseModel):
    """검수 승인 · 반려의 응답."""

    job_id: int
    stage_id: str
    moved: int = Field(description="승인이면 큐로 보낸 수, 반려면 접은 수")
    remaining: int = Field(default=0, description="그 칸에 아직 남은 검수 대기 run 수 (023)")
    job_status: JobStatus


class JobOut(BaseModel):
    """`GET /jobs/{job_id}` 의 응답."""

    job_id: int
    title: str
    status: JobStatus
    file_count: int = Field(description="1단계 run 의 수. 세면 나오는 값이라 저장하지 않는다")
    #: **스펙에 `any` 로 나가는 자리다** — `JobIn.parameters` 를 그대로 되돌려 준다.
    parameters: dict[str, Any] = Field(
        description="등록 때 받은 실행 옵션 그대로. 오케스트레이터는 해석하지 않고 "
        "컴포넌트에 그대로 넘긴다 — 키의 목록을 아는 곳은 받는 컴포넌트뿐이다",
        examples=[{"domain_code": "VOC", "ocr": True}],
    )
    delivered_uri: str | None = Field(
        description="발행 run 이 실제로 쓴 산출물 주소. 발행 전이면 `null`"
    )
    package_artifact_uri: str | None = Field(
        description="봉인(bundling) run 이 만든 팩(tar.gz) 주소. 봉인 전이면 `null`"
    )
    status_msg: str | None = Field(description="Job 을 닫은 사유. 대상 0건 · 목적지 없음")
    supersedes_job_id: int | None = Field(description="이 Job 이 대체하는 이전 Job. 뿌리면 `null`")
    pipeline: list[JobPipelineRowOut] = Field(
        description="`PIPELINE` 표 그대로 6줄. 화면 칸 5개를 내는 "
        "`GET /jobs/{job_id}/details` 의 `stages` 와 다른 목록이다"
    )
    priority: int = Field(default=0, description="선점 순서. 클수록 먼저 (012)")
    holds: list[HoldOut] = Field(
        default_factory=list, description="걸려 있는 보류. 없으면 빈 목록 — 그것이 기본이다 (012)"
    )
    created_at: datetime | None = Field(default=None, description="Job 을 등록한 시각입니다")
    started_at: datetime | None = Field(
        default=None,
        description="1단계 run 을 처음 보낸 시각입니다. 보낸 run 이 없으면 `null` 입니다",
    )
    finished_at: datetime | None = Field(
        default=None,
        description="Job 이 닫힌 시각입니다. 진행 중이거나 재실행 중이면 `null` 입니다",
    )
    destination: JobDestinationOut | None = Field(
        default=None, description="목적지 사본입니다. 없으면 `null` 입니다"
    )
    standby_stages: list[str] = Field(
        default_factory=list,
        description="standby 가 걸린 칸 (019). 동작은 칸의 종류가 정한다 — "
        "수집 · 추출 · 의미 분석은 pass, 관계 분석 · 패키징은 hold(검수 대기)",
    )
    review_stages: list[str] = Field(
        default_factory=list,
        description="사용자 검토가 걸린 칸 (023). 그 칸의 run 은 검수 대기로 열린다",
    )
    rerun: RerunStateOut | None = Field(
        default=None,
        description="마지막 범위 재수행. 다음 재수행이 덮어쓴다. 한 번도 안 했으면 `null` (019)",
    )


class JobVersionRowOut(BaseModel):
    """버전 사슬의 한 칸."""

    job_id: int
    title: str
    status: JobStatus
    supersedes_job_id: int | None
    destination: str | None = Field(description="목적지 사본의 표시 이름. 「같은 목적지」의 기준")
    created_at: str | None
    published_at: str | None = Field(description="발행된 적 없으면 `null`")
    is_current: bool = Field(
        description="같은 목적지로 나간 것 중 `published_at` 이 가장 늦은 Job 인가"
    )


class JobVersionsOut(BaseModel):
    """`GET /jobs/{job_id}/versions` 의 응답."""

    job_id: int
    root_job_id: int
    current_job_id: int | None = Field(description="발행된 버전이 하나도 없으면 `null`")
    versions: list[JobVersionRowOut]


class JobPublishedOut(BaseModel):
    """`POST /jobs/{job_id}/publish` 의 응답 — 새로 연 발행 시도."""

    job_id: int
    run_id: str
    attempt_seq: int
    status: str


class JobRunRowOut(BaseModel):
    """`GET /jobs/{job_id}/runs` 의 한 줄 — run 의 최신 시도."""

    run_id: str
    job_id: int
    component_id: int
    module_id: int
    component_nm: str
    module_nm: str
    run_type: str
    status: RunStatus
    attempt_seq: int
    input_uri: str = Field(
        description="뜻이 단계마다 다르다. 커넥터 단계는 원천 안의 경로이고, "
        "그 밖은 우리 스토리지의 `s3://` URI 다"
    )
    output_uri: str | None
    status_msg: str | None
    component_version: str | None = Field(description="콜백이 안 실어 왔으면 `null`")
    dispatch_engine_run_id: str | None = Field(
        default=None, description="최신 시도를 «보낸» 엔진 실행 ID. 아직 안 집혔으면 `null`"
    )


class JobRunsOut(BaseModel):
    """`GET /jobs/{job_id}/runs` 의 응답."""

    job_id: int
    runs: list[JobRunRowOut]


class RunAttemptRowOut(BaseModel):
    """시도 한 행 — `ardp.orc_run` 의 같은 `run_id` 를 갖는 줄 하나."""

    attempt_seq: int
    status: RunStatus
    status_msg: str | None
    output_uri: str | None
    component_version: str | None
    backfill_engine_run_id: str | None = Field(
        description="사람이 UI 백필로 이 시도를 «열었을 때» 그 엔진 실행 ID. "
        "콜백·스윕이 연 시도는 `null`"
    )
    dispatch_engine_run_id: str | None = Field(
        default=None,
        description="이 시도를 컨테이너로 «보낸» 엔진 실행 ID — 엔진 UI 의 run 로그로 가는 열쇠. "
        "아직 안 집혔으면 `null`",
    )
    requested_at: str | None
    completed_at: str | None


class DownloadUrlOut(BaseModel):
    """`GET /jobs/{job_id}/runs/{run_id}/download` · `GET /storage/download` 의 응답입니다."""

    url: str = Field(description="다운로드용 Presigned URL 입니다")
    expires_in: int = Field(description="`url` 의 유효 시간(초)입니다. 발급 시점부터 계산합니다")


class RunDetailOut(BaseModel):
    """`GET /runs/{run_id}` 의 응답 — run 1건과 시도 이력."""

    run_id: str
    job_id: int
    component_id: int
    module_id: int
    component_nm: str
    module_nm: str
    run_type: str
    status: RunStatus
    attempt_seq: int
    input_uri: str
    output_uri: str | None
    status_msg: str | None
    component_version: str | None
    dispatch_engine_run_id: str | None = Field(
        default=None, description="최신 시도를 «보낸» 엔진 실행 ID. 아직 안 집혔으면 `null`"
    )
    attempts: list[RunAttemptRowOut] = Field(description="재시도는 새 행이다. 시도 번호 순")


class RunNextStageOut(BaseModel):
    """표가 말하는 다음 단계."""

    component_nm: str
    module_nm: str


class RunLineageEdgeOut(BaseModel):
    """`GET /runs/{run_id}/lineage` 의 간선 한 행."""

    job_id: int
    parent_run_id: str
    parent_attempt_seq: int
    child_run_id: str
    child_attempt_seq: int
    input_uri: str = Field(description="자식에게 실제로 준 객체 — 부모 시도의 `output_uri`")


class RunLineageOut(BaseModel):
    """`GET /runs/{run_id}/lineage` 의 응답."""

    run_id: str
    attempt_seq: int
    status: RunStatus
    upstream_run_ids: list[str] = Field(description="간선을 run 단위로 접은 것")
    downstream_run_ids: list[str] = Field(description="간선을 run 단위로 접은 것")
    edges: list[RunLineageEdgeOut] = Field(description="시도 단위 그대로")
    next_stage: RunNextStageOut | None = Field(description="마지막 단계면 `null`")
    next_runs_state: str = Field(
        description="`CREATED` · `NOT_CREATED` · `UNRECORDED` · `TERMINAL`"
    )
    lineage_coverage: str = Field(
        description="`EXPLICIT`(관계가 전부 기록돼 있다) · `UNRECORDED`(기록되지 않은 관계가 있다)"
    )
    run: LineageRunOut | None = Field(default=None, description="이 run 자신 — 최신 시도")
    upstream_runs: list[LineageRunOut] = Field(
        default_factory=list, description="`upstream_run_ids` 의 run 객체. 화면이 다시 부르지 않게"
    )
    downstream_runs: list[LineageRunOut] = Field(
        default_factory=list, description="`downstream_run_ids` 의 run 객체"
    )


class JobLineageEdgeOut(BaseModel):
    """`GET /jobs/{job_id}/lineage` 의 간선 한 행."""

    job_id: int
    parent_run_id: str
    parent_attempt_seq: int
    child_run_id: str
    child_attempt_seq: int
    input_uri: str


class JobLineageOut(BaseModel):
    """`GET /jobs/{job_id}/lineage` 의 응답."""

    job_id: int
    edges: list[JobLineageEdgeOut]
    truncated: bool = Field(description="`limit` 을 넘어 잘렸으면 `true`. 조용히 자르지 않는다")


# ── 화면용 계보 — run «객체» 로 답한다 ────────────────────────────────────
# `/runs/{run_id}/lineage` 와 `/jobs/{job_id}/lineage` 는 id 와 간선만 준다 — 화면이 run 마다
# `GET /runs/{run_id}` 를 다시 불러야 이름 · 상태 · 산출물이 보인다. 문서 하나의 흐름을
# 한 번에 그리려면 그 왕복이 단계 수 × 문서 수가 된다. 아래 셋은 그 왕복을 접은 것이다.


class LineageRunOut(BaseModel):
    """계보 안의 run 하나 — «최신 시도» 한 줄. 화면이 상자 하나를 그리는 데 필요한 전부."""

    run_id: str
    stage_id: str = Field(
        description="화면 칸 이름 (`ingest` · `extract` · …). 표에 없는 짝이면 빈 문자열"
    )
    sequence_no: int = Field(description="파이프라인 표의 순번. 표에 없으면 0")
    component_nm: str
    module_nm: str
    run_type: str
    status: RunStatus
    attempt_seq: int
    input_uri: str
    output_uri: str | None
    component_version: str | None = Field(
        description="콜백이 실어 온 값. `stub+…` 면 대역이 처리한 것"
    )
    status_msg: str | None = Field(description="콜백의 LINEAGE_INFO 또는 실패 사유. 원문 그대로")
    lineage_info: dict[str, Any] | None = Field(
        default=None,
        description="`status_msg` 가 JSON 객체면 그것을 푼 것. 커넥터는 `source_hash` · "
        "`size_bytes`, 대역은 놓은 파일과 sha256 을 싣는다. JSON 이 아니면 `null`",
    )
    dispatch_engine_run_id: str | None = Field(
        description="이 시도를 보낸 엔진 실행 ID. 엔진 UI 로 가는 열쇠"
    )
    requested_at: str | None
    completed_at: str | None


class DocumentLineageOut(BaseModel):
    """원천 문서 하나의 흐름 — 1단계 run(뿌리)에서 간선을 따라 내려간 run 전부."""

    source_id: str = Field(description="뿌리 run 의 `run_id`. 문서의 신원은 이것이다")
    source_path: str = Field(description="원천 안의 경로 — 뿌리 run 의 `input_uri`")
    source_name: str | None = Field(
        default=None,
        description="화면에 표시하는 이름입니다. 뿌리 run 의 `input_name` 이고, "
        "013 이전에 등록된 Job 은 `null` 이라 화면이 `source_path` 로 대체합니다",
    )
    job_connection_id: int | None
    source_hash: str | None = Field(
        description="커넥터 콜백의 `source_hash`. 추출 산출물 `document.source.sha256` 과 "
        "맞아야 한다"
    )
    byte_size: int | None
    status: RunStatus = Field(description="흐름에서 «가장 멀리 간» run 의 상태")
    last_stage_id: str = Field(description="가장 멀리 간 run 의 화면 칸")
    chain: list[LineageRunOut] = Field(
        description="파이프라인 순서. 배리어 단계(n-file)는 여러 문서가 같은 run 을 공유한다"
    )
    lineage_coverage: str = Field(
        description="`EXPLICIT` · `UNRECORDED` — `/runs/{run_id}/lineage` 와 같은 뜻"
    )


class JobDocumentsLineageOut(BaseModel):
    """`GET /jobs/{job_id}/lineage/documents` 의 응답.

    쪽 형식은 다른 목록 조회와 같다 (`page` · `size` · `total` · `total_pages`) — 커넥터의
    `ConnectionPage` · `OR-IF-013` 과 한 규칙이다. `total` 은 **거른 뒤**의 문서 수다.
    """

    job_id: int
    documents: list[DocumentLineageOut]
    page: int = Field(description="1부터")
    size: int = Field(description="한 쪽에 담은 문서 수")
    total: int = Field(description="거른 뒤의 문서 수. `total_pages` 의 분자")
    total_pages: int = Field(description="`total` 이 0 이면 0")
    edges_truncated: bool = Field(
        description="Job 의 간선이 상한(10000)을 넘어 일부 흐름이 짧게 보일 수 있으면 `true`"
    )
    documents_truncated: bool = Field(
        default=False,
        description="문서가 상한(5000)을 넘어 `total` 이 그 상한까지만 센 것이면 `true`",
    )


class LineageStageNodeOut(BaseModel):
    """계보 그래프의 단계 하나 — 파이프라인 표의 한 줄 + 이 Job 의 run 상태 집계."""

    sequence_no: int
    stage_id: str
    component_nm: str
    module_nm: str
    run_type: str
    counts: dict[str, int] = Field(description="`orc_run.status` → run 수 (최신 시도 기준)")
    runs: list[LineageRunOut] = Field(
        description="배리어 단계(n-file)는 run 이 몇 안 되므로 실어 준다. "
        "1-file 단계는 비어 있다 — `lineage/documents` 로"
    )


class LineageStageEdgeOut(BaseModel):
    parent_sequence_no: int
    child_sequence_no: int
    count: int = Field(description="run 짝의 수 — 시도가 아니라 run 으로 센다")


class JobLineageGraphOut(BaseModel):
    """`GET /jobs/{job_id}/lineage/graph` 의 응답 — 단계 단위로 접은 그래프."""

    job_id: int
    job_status: JobStatus
    nodes: list[LineageStageNodeOut]
    edges: list[LineageStageEdgeOut]
    pack_uri: str | None = Field(description="bundling 이 성공했으면 그 `output_uri`. 팩의 자리")
    published_uri: str | None = Field(description="publishing 이 성공했으면 그 `output_uri`")


def create_app(
    settings: OrchestratorSettings | None = None,
    *,
    repo_factory: RepoFactory | None = None,
    object_store: Store | None = None,
) -> FastAPI:
    config = settings or OrchestratorSettings()
    open_repo = repo_factory or _postgres_repo(config.pg_dsn)
    store = object_store or ObjectStore(config)
    app = FastAPI(
        title="ardp-handler",
        version="0.1.0",
        summary="파이프라인 실행을 «관리»하는 문. 일은 각 컴포넌트가 한다",
        description=API_DESCRIPTION,
        openapi_tags=API_TAGS,
    )

    @app.get(
        "/health",
        tags=["system"],
        summary="헬스 체크",
        response_model=HealthOut,
    )
    def health() -> HealthOut:
        """이 컨테이너가 떠 있는지 확인합니다. 언제나 200 입니다.

        - **자기 자신만 말합니다.** 뒤쪽 컴포넌트나 DB 를 대신 확인해 주지 않습니다 —
          모아서 보여주면 우리 건강이 남의 건강에 묶입니다.
        - 그래서 200 은 「프로세스가 살아 있다」까지입니다. DB 가 죽었는지는
          실제 조회가 503 으로 답합니다.
        """
        return HealthOut(status="ok", component=COMPONENT, component_version=app.version)

    # ── 콜백 (`OR-IF-001`) ───────────────────────────────────────────

    @app.post(
        "/callback/{run_id}",
        tags=["callback"],
        summary="작업 완료 콜백 (컴포넌트 → 오케스트레이터)",
        response_model=CallbackAckOut,
        responses=_errors(
            (404, "모르는 run 이거나 토큰이 틀렸다 — **재시도하지 마라**"),
            (422, "요청이 틀렸다(status 어휘 · output_uri 자리) — 그대로 다시 보내도 같다"),
        ),
    )
    def callback(
        body: CallbackBody,
        run_id: str = Path(description="`POST /…/execute` 때 `callback_url` 에 박아 준 run 번호"),
        t: str = Query(
            default="",
            description="`callback_url` 에 함께 온 토큰. 그대로 되돌려 준다. "
            "틀리면 404 다 — 「없다」와 「틀렸다」를 구분해 주지 않는다",
        ),
        a: int | None = Query(
            default=None,
            description="시도 번호. `callback_url` 에 있으면 그대로 되돌려 준다. "
            "이 값이 있으면 **그 시도만** 정산한다 — 늦게 도착한 옛 시도의 콜백이 "
            "새 시도를 덮지 않는다",
        ),
    ) -> CallbackAckOut | JSONResponse:
        """컴포넌트가 «작업을 끝냈을 때» 부르는 자리입니다 (§2.2 · `OR-IF-001`).

        오케스트레이터는 `/execute` 를 보내고 기다리지 않습니다. 끝났다는 사실은
        이 콜백으로만 들어옵니다.

        **응답 코드가 컨테이너에게 주는 지시입니다.**

        | 코드 | 뜻 | 컨테이너가 할 일 |
        |---|---|---|
        | 200 | 받았다 (이미 끝난 run 도 200) | 끝. 다시 안 보낸다 |
        | 404 | 모르는 run · 토큰 불일치 | **재시도 금지** |
        | 422 | 본문이 계약과 다르다 | 고쳐서 보낸다. 그대로면 결과가 같다 |
        | 5xx | 우리 쪽이 문제다 | 잠시 뒤 재시도 |

        **이미 끝난 run 에 4xx 를 주면 컨테이너가 무한히 두드립니다** — 그래서
        중복 콜백도 200(`outcome="already"`)입니다.

        성공(`COMPLETED`)이면 같은 트랜잭션에서 다음 단계 run 까지 엽니다. 나뉘면
        앞 run 은 끝났는데 다음 run 이 없는 대상이 조용히 멈춥니다.
        """
        #: **토큰은 저장돼 있지 않다 — 지금 다시 계산해 비교한다** (identity.py).
        #: `run_id` 는 재료만 알면 계산 가능하므로 비밀값이 그 자리를 지킨다.
        #: 「없다」와 「틀렸다」를 구분해 주지 않음 — 구분하면 존재 여부가 샌다.
        #: `compare_digest` 인 이유는 앞자리부터 맞혀 보는 것을 막기 위함.
        #: `a` 는 시도 번호다. 토큰이 그 시도에 묶여 있어 시도 1 의 URL 로 시도 2 를
        #: 옮길 수 없다. `a` 없는 URL 은 롤링 전에 나간 요청이라 그대로 받는다.
        expected = identity.callback_token(run_id, config.callback_secret, a)
        if not secrets.compare_digest(expected, t):
            return _refuse(404, "모르는 run")

        result = CallbackResult.from_payload(body.model_dump())
        if result.status not in (CALLBACK_COMPLETED, CALLBACK_FAILED):
            #: 계약의 어휘는 둘이다. 다른 값은 재시도해도 같으므로 4xx.
            return _refuse(422, f"status 는 COMPLETED|FAILED 다: {result.status!r}")

        with open_repo() as repo:
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")

            result_uri = result.output_uri
            if result_uri:
                try:
                    #: 컨테이너는 `s3://` 로 답한다. 형식을 확인하고 우리가 준 자리 밑인지
                    #: 검사한다. 프리픽스는 저장돼 있지 않다. `run_id` 로 다시 계산한다.
                    if uri.parse(result_uri).scheme != "s3":
                        raise MalformedUri(f"s3:// 가 아니다: {result_uri!r}")
                except MalformedUri as exc:
                    return _refuse(422, str(exc))
                prefix = uri.run_prefix(config.s3_bucket, run.job_id, run.component_id, run.run_id)
                if not under(prefix, result_uri):
                    return _refuse(422, f"우리가 준 자리 밖: {result_uri} (자리: {prefix})")
            elif result.completed:
                return _refuse(422, "COMPLETED 인데 output_uri 없음 — 산출물 위치를 못 적음")

            #: 019 — 덮어쓰기. 두 번째 이후 시도가 성공하면, 그 run 폴더에서 «이번 시도를 보낸
            #: 시각보다 오래된» 파일을 지운다. 다음 단계를 열기 «전»이라 봉인이 옛 파일을
            #: 볼 틈이 없다. 실패하면 503 — 컴포넌트가 다시 보내고, 콜백은 멱등이다.
            #: S3 주소가 없으면(정리할 곳이 없다) 건너뛴다 — 503 을 주면 콜백이 영원히 되돌아온다.
            if result.completed and _overwrites(run, a) and config.s3_endpoint:
                try:
                    _prune_old_outputs(store, prefix, run)
                except Exception as exc:  # noqa: BLE001 — 스토리지 사정이다. 다시 보내면 된다
                    return _refuse(503, f"옛 산출물 정리 실패 — 잠시 뒤 다시 보낸다: {exc}")

            #: 시도 번호가 있으면 **그 시도만** 정산한다. 시도 1 이 타임아웃으로 접히고
            #: 시도 2 가 나간 뒤 시도 1 의 콜백이 늦게 오면 열린 시도가 아니라 `already` 다.
            outcome, settled = repo.settle(
                run_id,
                completed=result.completed,
                output_uri=result_uri,
                status_msg=result.status_msg,
                component_version=result.component_version,
                max_attempt=config.max_attempt_count,
                attempt_seq=a,
                **_backoff(config),
            )

            #: 021 — 취소로 접은 시도의 늦은 콜백이다. 좀비 셈을 끝내고, 취소 뒤에 쓰인 파일을
            #: 지운다 — 버린 결과가 봉인에 섞이지 않게. 정리가 실패하면 503(다시 보낸다).
            if outcome == "already" and result_uri:
                aborted_at = repo.late_callback_for_abort(run_id, a)
                if aborted_at is not None and config.s3_endpoint:
                    try:
                        _prune_late_outputs(store, prefix, aborted_at)
                    except Exception as exc:  # noqa: BLE001 — 스토리지 사정이다
                        repo.rollback()
                        return _refuse(503, f"취소된 run 의 산출물 정리 실패 — {exc}")

            #: 다음 단계 run 을 같은 트랜잭션에서 생성한다. 나뉘면 앞 run 은 끝났는데
            #: 다음 run 이 없는 자리가 생기고, 그 대상은 조용히 멈춘다.
            #: 실패는 확정됐을 때만 뒤처리한다. 한계 안이면 새 시도 행이 열려 있어
            #: 배리어도 Job 종료도 0행이지만, 잠금을 잡을 이유가 없다.
            if settled is not None and (
                outcome == "completed"
                or (outcome == "failed" and settled.status is RunStatus.FAILED)
            ):
                external.close_run(repo, config, settled, completed=outcome == "completed")
            repo.commit()

        #: `already` 도 200 — 위 모듈 주석 참고.
        return CallbackAckOut(ok=True, outcome=outcome)

    # ── Job (`OR-IF-003` ~ `OR-IF-006`) ──────────────────────────────

    @app.post(
        "/jobs",
        status_code=201,
        tags=["job"],
        summary="Job 등록",
        response_model=JobCreatedOut,
        responses=_errors(
            (400, "아직 끝나지 않은 스캔이거나 선택 항목이 0건"),
            (
                404,
                "모르는 `scan_ids`, 모르는 `destination_connection_id`, 또는 모르는 "
                "`supersedes_job_id`",
            ),
            (400, "`destination_connection_id` 가 destination 으로 등록된 커넥션이 아니다"),
            (503, "모듈 카탈로그가 비었다 — `migrate` 가 안 돌았다"),
        ),
    )
    def create_job(body: JobIn) -> JobCreatedOut | JSONResponse:
        """Job 을 `DRAFT` 로 만들고 1단계 run 을 `REGISTERED` 로 등록합니다.

        **그 run 들이 곧 대상 목록이다** — 별도 원장 테이블이 없다 (schema 참고).
        `REGISTERED` 는 대기열이 아니라서 저장만 하고 닫은 Job 이 밤사이 돌지 않는다.

        접속 정보는 이때 `ardp.orc_job_connection` 에 **사본으로 굳는다.** 원천과
        목적지 둘 다 등록된 Connection 을 참조하며, 사용자가 나중에 그 Connection 을
        고치거나 지워도 이 Job 은 등록할 때의 그 정보로 끝까지 돈다.
        """
        stage = first_stage()
        with open_repo() as repo:
            module = repo.module(stage.component_nm, stage.module_nm)
            if module is None:
                return _refuse(
                    503,
                    f"카탈로그에 {stage.component_nm}/{stage.module_nm} 이 없다 — "
                    "migrate 가 안 돌았다",
                )
            refused = _check_scans(repo, body.scan_ids)
            if refused is not None:
                return refused
            refused = _check_destination_connection(repo, body.destination_connection_id)
            if refused is not None:
                return refused
            if body.supersedes_job_id is not None and repo.job(body.supersedes_job_id) is None:
                return _refuse(404, f"모르는 job: supersedes_job_id={body.supersedes_job_id}")

            #: **순서가 규칙이다.** 사본을 먼저 굳히고 그 사본을 조인해 run 을 만든다.
            #: 뒤집으면 run 이 가리킬 `job_connection_id` 가 아직 없다.
            job_id = repo.create_job(
                title=body.job_name,
                parameters=body.parameters,
                supersedes_job_id=body.supersedes_job_id,
                priority=body.priority,
                review_stages=body.review_stages,
            )
            repo.snapshot_sources(job_id, body.scan_ids)
            repo.snapshot_destination(job_id, body.destination_connection_id)
            made = repo.register_targets(
                job_id=job_id,
                module_id=module.module_id,
                run_type=stage.run_type,
                scan_ids=body.scan_ids,
                namespace=str(identity.NAMESPACE),
            )
            #: **한 트랜잭션이다.** 나뉘면 사본은 있는데 대상이 없는 Job 이 남고,
            #: 사용자는 시작을 누를 수 있다.
            repo.commit()
        return JobCreatedOut(
            job_id=job_id,
            status=JobStatus.DRAFT,
            file_count=made,
            review_stages=body.review_stages,
        )

    @app.post(
        "/jobs/{job_id}/start",
        tags=["job"],
        summary="Job 시작",
        response_model=JobStartedOut,
        responses=_errors(
            (404, "모르는 job"),
            (409, "`DRAFT` 가 아니다 — 이미 돌고 있거나 끝났다"),
        ),
    )
    def start_job(job_id: int = Path(description="Job 번호")) -> JobStartedOut | JSONResponse:
        """`DRAFT` → `RUNNING`. `REGISTERED → REQUESTED` 는 `activate_jobs` 센서가 함.

        여기서 옮기지 않는 이유 — 화면 요청 1건이 10만 행 UPDATE 를
        기다리게 됨. 상태만 옮기고 나머지는 센서가 집어감.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            if not repo.start_job(job_id):
                return _refuse(409, f"시작할 수 없다 — 지금 상태: {job.status.value}")
            repo.commit()
        return JobStartedOut(job_id=job_id, status=JobStatus.RUNNING)

    # 돌고 있는 Job 은 지우지 않는다 — 지우는 «동안»에도 센서가 그 run 을 집어
    # 컴포넌트로 보내고 있고, 콜백은 사라진 run_id 로 돌아온다.
    # 전체 보류가 걸린 Job 은 예외다 — 센서가 더 집지 않으므로 «보내는 중»이 없다.
    # 단계 보류는 다른 단계가 계속 돌므로 예외가 아니다.
    @app.delete(
        "/jobs/{job_id}",
        status_code=204,
        tags=["job"],
        summary="Job 삭제",
        response_class=Response,
    )
    def delete_job(job_id: int = Path(description="Job 번호")):
        """Job 한 건을 삭제합니다.

        - `DRAFT` · `DONE` · `FAILED` · `CANCELED` 를 지울 수 있습니다.
        - `RUNNING` 은 **Job 전체 보류**(`POST /jobs/{job_id}/holds`, `stage_id` 없음)가
          걸려 있을 때만 지웁니다. 단계 보류만 있거나 보류가 없으면 409 입니다.
          이미 컴포넌트에 보낸 run 은 끝까지 처리되고, 그 콜백은 404 로 받습니다.
        - `STANDBY` 는 409 입니다.
        - 딸린 run · 커넥션 · 보류 · 실행 계보가 함께 사라집니다. **되돌릴 수 없습니다.**
        - 이 Job 을 잇던 다음 판(`supersedes_job_id`)은 남고 버전 사슬만 끊깁니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            held_whole = any(h.module_id is None for h in repo.holds(job_id))
            if job.status is JobStatus.STANDBY or (
                job.status is JobStatus.RUNNING and not held_whole
            ):
                return _refuse(409, f"지울 수 없다 — 지금 상태: {job.status.value}")
            if not repo.delete_job(job_id):
                return _refuse(404, "모르는 job")
            repo.commit()
        return Response(status_code=204)

    # 접힌 카드도 단계 항목을 그리므로 따로 받게 하면 목록 한 번에 요청이 열 건 늘어난다.
    # 진행률 계산은 docs/design/0002-job-list-and-detail-query.md 참고.
    # `state` 라는 이름을 쓰는 이유 — 화면이 이미 그 이름으로 부른다. `status` 로 지으면
    # 응답의 `status` 필드와 겹친다.
    # 칸의 상태별 run 수는 `GET /jobs/{job_id}/details` 가 낸다.
    @app.get("/jobs", tags=["job"], summary="Job 목록", response_model=JobPageOut)
    def list_jobs(
        q: str = Query(default="", description="제목 부분일치. 대소문자를 안 가린다"),
        state: str = Query(
            default="",
            description="`orc_job.status` 값. 콤마로 여럿을 준다. 대문자 그대로이고 "
            "모르는 값은 0건이다",
        ),
        page: int = Query(default=1, description="1부터 센다"),
        size: int = Query(default=10, description="한 쪽에 담을 건수"),
    ) -> JobPageOut:
        """등록된 Job 목록을 페이지 단위로 조회합니다. 행마다 단계 다섯의 상태가 함께 옵니다.

        - `q` 로 제목을 검색합니다. 대소문자를 가리지 않습니다.
        - `state` 로 상태를 좁힙니다. 콤마로 여럿을 줍니다.
        - `counts` 는 필터와 무관한 상태별 Job 수이고 `total` 은 필터를 적용한 건수입니다.
        """
        with open_repo() as repo:
            jobs, total = repo.list_jobs(q=q or None, state=state or None, page=page, size=size)
            ids = [job.job_id for job in jobs]
            progress = repo.job_progress(ids)
            activity = repo.job_activity(ids)
            by_status = repo.count_jobs_by_status()
            held = repo.held_job_ids(ids)

        return JobPageOut(
            total=total,
            page=page,
            size=size,
            total_pages=_total_pages(total, size),
            counts=_counts(by_status),
            items=[
                _job_row(
                    job,
                    progress.get(job.job_id),
                    activity.get(job.job_id),
                    held=job.job_id in held,
                )
                for job in jobs
            ],
        )

    @app.get(
        "/gd_groups/{gdb_job_id}/jobs",
        tags=["job"],
        summary="GD 그룹을 쓰는 Job 목록",
        response_model=GdGroupJobsOut,
    )
    def gd_group_jobs(
        gdb_job_id: str = Path(description="GDB `job_id`. 32자 hex"),
    ) -> GdGroupJobsOut:
        """`parameters.gd_job_ids` 에 이 GD 그룹을 가진 Job 을 최근 순으로 조회합니다.

        - governance 가 GD 그룹을 지우기 전에 부릅니다. 하나라도 있으면 삭제를 거절합니다.
        - 작업 상태와 무관합니다. `CANCELED` 도 포함합니다.
        - 없으면 빈 목록입니다. 모르는 그룹이라도 404 가 아닙니다.
        """
        with open_repo() as repo:
            rows = repo.jobs_using_gd_group(gdb_job_id)
        return GdGroupJobsOut(
            jobs=[
                GdGroupJobOut(job_id=r["job_id"], name=r["title"], status=r["status"]) for r in rows
            ]
        )

    @app.get(
        "/jobs/{job_id}",
        tags=["job"],
        summary="Job 1건",
        response_model=JobOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job(job_id: int = Path(description="Job 번호")) -> JobOut | JSONResponse:
        """Job 한 건과 실행 단계별 진행을 조회합니다.

        - `pipeline` 은 `PIPELINE` 표 그대로의 **실행 단계**입니다. 화면 칸 다섯 개를
          내는 `GET /jobs/{job_id}/details` 의 `stages` 와 **다른 목록입니다.**
        - 진행은 저장하지 않고 조회 때 셉니다. 그래서 컬럼과 어긋날 수 없습니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        stage = first_stage()
        last = PIPELINE[-1]
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            counts = repo.stage_counts(job_id)
            #: **컬럼이 아니라 질의 결과** — 마지막 단계(발행) run 의 output_uri 다.
            deliver = repo.module(last.component_nm, last.module_nm)
            delivered = (
                repo.stage_output(job_id, deliver.module_id) if deliver is not None else None
            )
            bundling = repo.module("ardp-packager", "bundling")
            package_artifact = (
                repo.stage_output(job_id, bundling.module_id) if bundling is not None else None
            )
            holds = _holds_out(repo, repo.holds(job_id))
            times = repo.job_times(job_id)
            destination = repo.destination_of(job_id)
        return JobOut(
            job_id=job.job_id,
            title=job.title,
            status=job.status,
            file_count=sum(counts.get((stage.component_nm, stage.module_nm), {}).values()),
            parameters=job.parameters,
            delivered_uri=delivered,
            package_artifact_uri=package_artifact,
            status_msg=job.status_msg,
            supersedes_job_id=job.supersedes_job_id,
            pipeline=[JobPipelineRowOut(**row) for row in _progress(counts)],
            priority=job.priority,
            holds=holds,
            created_at=job.created_at,
            started_at=times["started_at"],
            finished_at=times["finished_at"],
            destination=(
                JobDestinationOut(
                    job_connection_id=destination.job_connection_id,
                    connection_nm=destination.connection_nm,
                    connection_type=destination.connection_type,
                    config=destination.config,
                )
                if destination is not None
                else None
            ),
            standby_stages=list(job.standby_stages),
            review_stages=list(job.review_stages),
            rerun=(
                RerunStateOut(to=job.rerun_to_stage, started_at=job.rerun_started_at)
                if job.rerun_to_stage
                else None
            ),
        )

    # ── 배치 제어 (ddl/012 · docs/design/0003) ────────────────────────────
    #
    # 정책이 «사는» 곳은 `Transitions.claim()` 이다. 여기는 그 정책이 읽는 표와 컬럼을
    # 사람이 고치는 문이고, 컴포넌트 축으로 큐를 보는 창이다. 컴포넌트 계약은 안 바뀐다.

    @app.get(
        "/queues",
        tags=["queue"],
        summary="컴포넌트별 큐",
        response_model=QueuesOut,
    )
    def read_queues() -> QueuesOut:
        """파이프라인 여섯 단계의 큐를 컴포넌트 축으로 조회합니다.

        - `waiting` 은 지금 집힐 수 있는 수입니다 — `claim()` 과 같은 조건입니다.
        - `waiting + claimed + held` 가 그 모듈의 `REQUESTED` 수입니다.
        - `next` 는 지금 순서대로 집힐 Job 상위 5개입니다. 우선순위가 보이는 자리입니다.
        - `package` 칸은 합치지 않습니다 — 봉인과 발행은 다른 큐입니다.
        """
        rows: list[QueueRowOut] = []
        with open_repo() as repo:
            for stage in PIPELINE:
                module = repo.module(stage.component_nm, stage.module_nm)
                if module is None:
                    continue  # migrate 전 — 없는 큐를 0 으로 그리면 「비었다」로 읽힌다
                rows.append(
                    QueueRowOut(
                        sequence_no=stage.sequence_no,
                        stage_id=stage.stage_id,
                        component_nm=stage.component_nm,
                        module_nm=stage.module_nm,
                        run_type=stage.run_type,
                        component_version=repo.component_version(module.component_id),
                        limit=config.limit_for(stage.component),
                        counts=QueueCountsOut(
                            **repo.queue_counts(
                                module.module_id, stale_minutes=config.stale_claim_minutes
                            )
                        ),
                        next=[
                            QueueNextOut(**row)
                            for row in repo.queue_next(
                                module.module_id, stale_minutes=config.stale_claim_minutes
                            )
                        ],
                    )
                )
        return QueuesOut(at=datetime.now().astimezone(), queues=rows)

    @app.get(
        "/kpis/components",
        tags=["kpi"],
        summary="컴포넌트별 KPI",
        response_model=ComponentKpisOut,
    )
    def read_component_kpis() -> ComponentKpisOut:
        """대시보드의 컴포넌트 카드 넷을 한 번에 조회합니다 — Job 전체에 걸친 누적입니다.

        - 재료는 이 컴포넌트가 가진 run 기록뿐입니다. 다른 컴포넌트가 죽어 있어도 답합니다.
        - 건수는 run 의 «최신 시도» 로 셉니다. 재시도 끝에 성공한 run 은 성공 1건입니다.
        - 내용 수치(용량 · 파일 수 · Claim 수 …)는 성공 콜백의 `status_msg` 에서 꺼냅니다.
          컴포넌트가 그 값을 싣지 않았으면 `value` 는 `null` 입니다 — 0 으로 그리지 않습니다.
        - 의미 분석 · 관계 분석은 컨테이너가 하나라 `dce` 카드 한 장입니다.

        카드별 `kpis[].key`:

        - `connector` — `documents_collected` · `collect_failed` · `bytes_collected` ·
          `success_rate`
        - `extractor` — `documents_extracted` · `extract_failed` · `files_produced` ·
          `bytes_produced` · `avg_seconds` · `success_rate`
        - `dce` — `documents_analyzed` · `claims` · `claims_per_document` · `terms` ·
          `entities` · `fields` · `relation_pairs` · `relation_pairs_judged` · `avg_seconds` ·
          `success_rate`
        - `packager` — `packs_sealed` · `packs_published` · `publish_failed` ·
          `delivery_success_rate` · `last_pack_bytes` · `last_pack_documents`
        """
        with open_repo() as repo:
            modules = {
                (stage.component_nm, stage.module_nm): repo.module(
                    stage.component_nm, stage.module_nm
                )
                for stage in PIPELINE
            }
            sealing = next(
                (
                    module
                    for stage in PIPELINE
                    if stage.component == "packager"
                    and not stage.to_destination
                    and (module := modules[stage.component_nm, stage.module_nm]) is not None
                ),
                None,
            )
            made = kpi.cards(
                repo.module_stats(),
                last_pack=repo.last_completed_info(sealing.module_id) if sealing else None,
            )
            versions = {
                stage.component: repo.component_version(module.component_id)
                for stage in PIPELINE
                if (module := modules[stage.component_nm, stage.module_nm]) is not None
            }
        return ComponentKpisOut(
            at=datetime.now().astimezone(),
            components=[
                ComponentKpiOut(
                    component=card.component,
                    component_nms=list(card.component_nms),
                    component_version=versions.get(card.component),
                    completed=card.completed,
                    failed=card.failed,
                    running=card.running,
                    waiting=card.waiting,
                    kpis=[KpiOut(key=k.key, value=k.value, unit=k.unit) for k in card.kpis],
                )
                for card in made
            ],
        )

    @app.get(
        "/kpis/step-timings/jobs",
        tags=["kpi"],
        summary="처리 시간 분석 대상 Job",
        response_model=TimingJobsOut,
        responses=_errors((422, "잘못된 기간")),
    )
    def read_timing_jobs(
        date_from: Annotated[date | None, Query(description="시작일(포함, 한국 시간)")] = None,
        date_to: Annotated[date | None, Query(description="종료일(미포함, 한국 시간)")] = None,
    ) -> TimingJobsOut:
        """기간 안에 시작한 DONE, FAILED, STANDBY, CANCELED Job 을 조회합니다.

        미지정 시 오늘까지 14일입니다. 최초 Stage 시작 시각의 내림차순입니다.
        """
        end = date_to or (datetime.now(ZoneInfo("Asia/Seoul")).date() + timedelta(days=1))
        start = date_from or end - timedelta(days=14)
        if start >= end:
            raise HTTPException(status_code=422, detail="Invalid date range")
        with open_repo() as repo:
            jobs = repo.timing_jobs(date_from=start, date_to=end)
            attempts = (
                repo.timing_attempts([job["job_id"] for job in jobs], include_points=False)
                if jobs
                else []
            )
        grouped: dict[int, list[dict[str, Any]]] = {}
        for attempt in attempts:
            grouped.setdefault(attempt["job_id"], []).append(attempt)
        now = datetime.now().astimezone()
        return TimingJobsOut(
            jobs=[
                TimingJobOut(
                    **job,
                    **timing.job_summary(
                        grouped.get(job["job_id"], []),
                        status=job["status"],
                        now=now,
                    ),
                )
                for job in jobs
            ]
        )

    @app.get(
        "/kpis/step-timings/documents",
        tags=["kpi"],
        summary="처리 시간 분석 대상 문서",
        response_model=TimingDocumentsOut,
        responses=_errors((422, "잘못된 기간")),
    )
    def read_timing_documents(
        date_from: Annotated[date | None, Query(description="시작일(포함, 한국 시간)")] = None,
        date_to: Annotated[date | None, Query(description="종료일(미포함, 한국 시간)")] = None,
        q: Annotated[str | None, Query(description="문서 이름 부분 일치")] = None,
        limit: Annotated[int, Query(ge=1, le=5000)] = 2000,
    ) -> TimingDocumentsOut:
        """`/kpis/step-timings/jobs` 와 같은 기간 · 상태의 Job 이 처리한 문서를 조회합니다.

        같은 문서를 설정을 바꿔 여러 Job 으로 돌린 결과를 비교할 때 고르는 목록입니다.
        같은 문서인지는 사용자가 판단합니다. 미지정 시 기간은 오늘까지 14일입니다.
        """
        end = date_to or (datetime.now(ZoneInfo("Asia/Seoul")).date() + timedelta(days=1))
        start = date_from or end - timedelta(days=14)
        if start >= end:
            raise HTTPException(status_code=422, detail="Invalid date range")
        with open_repo() as repo:
            jobs = repo.timing_jobs(date_from=start, date_to=end)
            rows = repo.timing_documents(
                [job["job_id"] for job in jobs], query=(q or "").strip(), limit=limit + 1
            )
        return TimingDocumentsOut(
            documents=[
                TimingDocumentOut(**row, file_size=size_of(row["doc_msg"])) for row in rows[:limit]
            ],
            truncated=len(rows) > limit,
        )

    @app.get(
        "/kpis/step-timings",
        tags=["kpi"],
        summary="Job 들의 단계별 처리 시간",
        response_model=JobTimingsOut,
        responses=_errors((422, "Job 번호가 없거나 잘못됨")),
    )
    def read_job_timings(
        job_ids: Annotated[list[int], Query(min_length=1, max_length=100)],
        offset: int = Query(0, ge=0),
        limit: int = Query(10000, ge=1, le=50000),
        include_points: bool = Query(True),
        doc_id: str | None = Query(
            None, description="이 문서(수집 run)의 `points` 만 냅니다. 단계 시간은 그대로입니다"
        ),
    ) -> JobTimingsOut | JSONResponse:
        """Job 들의 단계 처리 시간과 step 실행 기록을 조회합니다.

        - 단계 시간은 Job 마다 실제 처리 시간(`processing_ms`)으로 잽니다. 대기열 · 검수 대기는
          빠지고, 병렬 run 은 한 번만 셉니다. step 시간의 합이 아닙니다
        - 시간과 `points` 모두 run별 마지막 시도만 사용합니다. 성공한 실행의 계보를 읽습니다.
        - `offset`과 `limit`으로 points를 분할 조회합니다. 후속 페이지는 `next_offset`입니다.
          Stage 비교만 필요하면 `include_points=false`로 조회합니다.
        - 없는 `job_id` 는 `jobs` 에서 빠집니다. 1 미만의 번호가 있으면 422 를 반환합니다
        - points 의 `concurrent_count` 는 계보 step 시각으로 셉니다. 다른 Job 의 run 도 포함합니다
        """
        if any(job_id < 1 for job_id in job_ids):
            return _refuse(422, "Job 번호는 1 이상")
        selected = sorted(set(job_ids))
        with open_repo() as repo:
            jobs = repo.timing_jobs_by_id(selected)
            attempts = repo.timing_attempts(selected, include_points=include_points)

        points: list[TimingPointOut] = []
        raw: list[dict[str, Any]] = []
        truncated = False
        seen = 0
        if include_points:
            for attempt in timing.latest_attempts(attempts):
                if attempt["info"] is None or not timing.executed(attempt):
                    continue
                if doc_id is not None and str(attempt["doc_id"] or "") != doc_id:
                    continue
                file_size = size_of(attempt.get("doc_msg"))
                for point in timing.iter_points_for_run({**attempt, "stage": attempt["stage_id"]}):
                    if seen >= offset:
                        if len(raw) >= limit:
                            truncated = True
                            break
                        raw.append({**point, "file_size": file_size})
                    seen += 1
                if truncated:
                    break
            # 다른 Job 도 같은 컨테이너를 쓰므로 이 쪽 기록의 시간대에 처리 중이던 모든 run 으로 셈.
            spans = concurrency.span_of(raw)
            if spans:
                with open_repo() as repo:
                    concurrency.attach(raw, repo.processing_intervals(spans))
            points = [TimingPointOut(**point) for point in raw]
        now = datetime.now().astimezone()
        by_job: dict[int, list[dict[str, Any]]] = {}
        for attempt in attempts:
            by_job.setdefault(attempt["job_id"], []).append(attempt)
        return JobTimingsOut(
            jobs=[
                JobStageTimingsOut(
                    **job,
                    stages=[
                        StageTimingOut(**row)
                        for row in timing.stage_timings(by_job.get(job["job_id"], []), now=now)
                    ],
                )
                for job in jobs
            ],
            points=points,
            truncated=truncated,
            next_offset=offset + len(points) if truncated else None,
        )

    def _timeline_runs(
        rows: list[dict[str, Any]], job: dict[str, Any], *, now: datetime
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """시도 행을 run 으로 묶고 구간을 붙인다. `(문서 단위 run, Job 단위 run)`."""
        first = PIPELINE[0]
        sent = [
            row["requested_at"]
            for row in rows
            if (row["component_nm"], row["module_nm"]) == (first.component_nm, first.module_nm)
            and row["requested_at"] is not None
            and row["status"] != RunStatus.REQUESTED.value
        ]
        origin = min(sent) if sent else None
        runs: dict[str, dict[str, Any]] = {}
        for row in rows:
            is_first = (row["component_nm"], row["module_nm"]) == (
                first.component_nm,
                first.module_nm,
            )
            run = runs.setdefault(
                row["run_id"],
                {
                    "run_id": row["run_id"],
                    "doc_id": row["doc_id"],
                    "lane": timeline.lane_of(row["component_nm"], row["module_nm"]),
                    "component_nm": row["component_nm"],
                    "module_nm": row["module_nm"],
                    "module_id": row["module_id"],
                    "reviewable": timeline.reviewable(
                        row["component_nm"],
                        row["module_nm"],
                        job.get("review_stages") or (),
                        job.get("standby_stages") or (),
                    ),
                    "attempts": [],
                },
            )
            ready = row["created_at"]
            if is_first and origin is not None and ready is not None and ready < origin:
                ready = origin
            run["attempts"].append(
                {
                    **row,
                    "ready_at": ready,
                    "sent_at": row["requested_at"]
                    if row["status"] != RunStatus.REQUESTED.value
                    else None,
                    "segments": timeline.segments(
                        row, origin=origin if is_first else None, now=now
                    ),
                }
            )
        documents = [run for run in runs.values() if run["doc_id"]]
        return documents, [run for run in runs.values() if not run["doc_id"]]

    def _timeline_documents(
        rows: list[dict[str, Any]], runs: list[dict[str, Any]], *, now: datetime
    ) -> list[TimelineDocumentOut]:
        by_doc: dict[str, list[dict[str, Any]]] = {}
        for run in runs:
            by_doc.setdefault(run["doc_id"], []).append(run)
        names = {row["doc_id"]: row for row in rows if row["doc_id"]}
        documents = []
        for doc_id, mine in by_doc.items():
            attempts = [a for run in mine for a in run["attempts"]]
            chunks = [a["chunk_count"] for a in attempts if a["chunk_count"] is not None]
            documents.append(
                TimelineDocumentOut(
                    doc_id=doc_id,
                    doc_name=names[doc_id]["doc_name"],
                    file_size=size_of(names[doc_id]["doc_msg"]),
                    chunk_count=chunks[-1] if chunks else None,
                    runs=[TimelineRunOut(**run) for run in mine],
                    **timeline.summarize(attempts, now=now),
                )
            )
        return sorted(documents, key=lambda d: -(d.elapsed_ms or 0))

    @app.get(
        "/kpis/jobs/{job_id}/timeline",
        tags=["kpi"],
        summary="Job 의 문서별 대기 · 처리 구간",
        response_model=JobTimelineOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_timeline(
        job_id: int = Path(description="Job 번호"),
    ) -> JobTimelineOut | JSONResponse:
        """Job 의 모든 run 시도(재시도 포함)를 대기 · 처리 구간으로 나눠 조회합니다.

        - 구간은 `queue_ms`(보내기 전) · `inner_ms`(컴포넌트 안, 첫 step 전) · `steps_ms` ·
          `tail_ms`(기록 없음) · `failed_ms`(실패 시도) 입니다
        - 문서는 경과가 긴 순서입니다. 문서 없는 run 은 `job_runs` 입니다
        """
        with open_repo() as repo:
            jobs = repo.timing_jobs_by_id([job_id])
            if not jobs:
                return _refuse(404, "모르는 job")
            rows = repo.timeline_runs(job_id)
        now = datetime.now().astimezone()
        runs, job_runs = _timeline_runs(rows, jobs[0], now=now)
        return JobTimelineOut(
            **jobs[0],
            documents=_timeline_documents(rows, runs, now=now),
            job_runs=[TimelineRunOut(**run) for run in job_runs],
        )

    @app.get(
        "/kpis/jobs/{job_id}/documents/{doc_id}/timeline",
        tags=["kpi"],
        summary="문서 하나의 대기 · 처리 구간과 경합",
        response_model=DocumentTimelineOut,
        responses=_errors((404, "모르는 job 또는 문서")),
    )
    def read_document_timeline(
        job_id: int = Path(description="Job 번호"),
        doc_id: str = Path(description="문서(수집 run) 번호"),
    ) -> DocumentTimelineOut | JSONResponse:
        """문서 하나의 시도별 구간, step 요약, 같은 컴포넌트를 함께 쓴 다른 시도를 조회합니다.

        - `contention` 은 시도가 컴포넌트에 가 있던 동안 같은 모듈에 보내져 있던 다른
          시도입니다. 다른 Job 도 셉니다. 그들의 step 구간이 이 시도의 첫 step 전에 있으면
          차례를 기다린 것입니다
        - `steps` 의 `sum_ms / wall_ms` 가 평균 동시 수입니다
        """
        try:
            doc_id = str(UUID(doc_id))
        except ValueError:
            return _refuse(404, "모르는 문서")
        with open_repo() as repo:
            jobs = repo.timing_jobs_by_id([job_id])
            if not jobs:
                return _refuse(404, "모르는 job")
            rows = repo.timeline_runs(job_id, doc_id=doc_id)
        now = datetime.now().astimezone()
        runs, job_runs = _timeline_runs(rows, jobs[0], now=now)
        if not runs:
            return _refuse(404, "모르는 문서")
        (document,) = _timeline_documents(rows, runs, now=now)

        windows: list[tuple[int, datetime, datetime]] = []
        owners: list[tuple[str, int]] = []
        steps: list[TimelineStepOut] = []
        block_count = None
        for run in runs:
            for attempt in run["attempts"]:
                if attempt["sent_at"] is not None:
                    windows.append(
                        (run["module_id"], attempt["sent_at"], attempt["completed_at"] or now)
                    )
                    owners.append((run["run_id"], attempt["attempt_seq"]))
        with open_repo() as repo:
            overlaps = repo.overlapping_runs(windows)
            for run in runs:
                done = [a for a in run["attempts"] if a["status"] == RunStatus.COMPLETED.value]
                if not done:
                    continue
                head = repo.run(run["run_id"])
                if head is None or not isinstance(head.status_msg, str):
                    continue
                try:
                    info = json.loads(head.status_msg)
                except ValueError:
                    continue
                points = timing.points_for_run(
                    {
                        "stage": run["lane"],
                        "job_id": job_id,
                        "run_id": run["run_id"],
                        "attempt_seq": head.attempt_seq,
                        "doc_id": run["doc_id"],
                        "info": info,
                    }
                )
                steps += [
                    TimelineStepOut(
                        run_id=run["run_id"], attempt_seq=head.attempt_seq, lane=run["lane"], **row
                    )
                    for row in timeline.step_summary(points)
                ]
                if run["lane"] == "extract":
                    prefix = uri.parse(
                        uri.run_prefix(config.s3_bucket, job_id, head.component_id, run["run_id"])
                    )
                    try:
                        block_count = store.block_count(
                            prefix.bucket, prefix.key + "validation_report.json"
                        )
                    except Exception:
                        # 없는 부가 정보가 타임라인을 가리지 않게.
                        block_count = None

        grouped: dict[int, list[dict[str, Any]]] = {}
        for row in overlaps:
            grouped.setdefault(row["window"], []).append(row)
        contention = []
        for index, (run_id, attempt_seq) in enumerate(owners):
            others = [
                row
                for row in grouped.get(index, [])
                if (row["run_id"], row["attempt_seq"]) != (run_id, attempt_seq)
            ]
            contention.append(
                TimelineContentionOut(
                    run_id=run_id,
                    attempt_seq=attempt_seq,
                    total=len(others),
                    overlaps=[
                        TimelineOverlapOut(**row, sent_at=row["requested_at"])
                        for row in others[:30]
                    ],
                )
            )
        return DocumentTimelineOut(
            **jobs[0],
            document=document,
            job_runs=[TimelineRunOut(**run) for run in job_runs],
            block_count=block_count,
            steps=steps,
            contention=contention,
        )

    @app.get(
        "/kpis/jobs",
        tags=["kpi"],
        summary="Job 처리 추이",
        response_model=JobKpisOut,
        responses=_errors((422, "모르는 시간대")),
    )
    def read_job_kpis(
        days: int = Query(default=7, ge=1, le=90, description="오늘을 포함해 며칠을 볼지"),
        tz: str = Query(
            default="UTC",
            description="날짜를 끊는 시간대(IANA 이름, 예: `Asia/Seoul`). 화면을 보는 사람의 하루",
        ),
    ) -> JobKpisOut | JSONResponse:
        """대시보드의 처리 추이 · 재시도율 · 정책 판을 조회합니다.

        - `days` 는 날마다 한 줄입니다. 닫힌 Job 이 없는 날도 0 으로 들어 있습니다.
        - 닫힌 날은 Job 이 마지막으로 `DONE` · `FAILED` 가 된 날입니다.
        - `retry_rate` 는 «실패한 뒤 다시 시도된» run 의 비율입니다. 범위 재수행이 연 새 시도는
          세지 않습니다.
        """
        try:
            today = datetime.now(ZoneInfo(tz)).date()
        except (ZoneInfoNotFoundError, ValueError):
            return _refuse(422, f"모르는 시간대: {tz!r}")
        since = today - timedelta(days=days - 1)
        with open_repo() as repo:
            closed = repo.job_throughput(since=since, tz=tz)
            retried, total = repo.retried_runs()
            policy = repo.module(POLICY.component_nm, POLICY.module_nm)
            info = repo.last_completed_info(policy.module_id) if policy else None
        version = (info or {}).get("policy_version")
        return JobKpisOut(
            at=datetime.now().astimezone(),
            tz=tz,
            days=[
                ThroughputDayOut(date=day, **closed.get(day, {"done": 0, "failed": 0}))
                for day in (since + timedelta(days=offset) for offset in range(days))
            ],
            retry_rate=round(retried * 100 / total, 1) if total else None,
            policy_version=version if isinstance(version, str) else None,
        )

    @app.put(
        "/jobs/{job_id}/priority",
        tags=["job"],
        summary="Job 우선순위",
        response_model=PriorityOut,
        responses=_errors(
            (404, "모르는 job"),
            (409, "끝난 Job — 바꿔도 아무 일도 안 일어난다"),
        ),
    )
    def set_priority(
        body: PriorityIn, job_id: int = Path(description="Job 번호")
    ) -> PriorityOut | JSONResponse:
        """Job 의 선점 순서를 바꿉니다. 클수록 먼저입니다.

        - 다음 선점부터 반영됩니다. 이미 컴포넌트에 보낸 것(`RUNNING`)에는 영향이 없습니다.
        - `DRAFT` 도 받습니다 — 시작 전에 정해 두는 것이 자연스럽습니다.
        - 끝난 Job(`DONE` · `FAILED` · `CANCELED`)은 409 입니다.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            if job.status not in (JobStatus.DRAFT, JobStatus.RUNNING):
                return _refuse(409, f"끝난 Job 이다 — 지금 상태: {job.status.value}")
            previous = repo.set_priority(job_id, body.priority)
            repo.commit()
        return PriorityOut(job_id=job_id, priority=body.priority, previous=previous or 0)

    @app.post(
        "/jobs/{job_id}/holds",
        status_code=201,
        tags=["job"],
        summary="보류",
        response_model=HoldsOut,
        responses=_errors(
            (404, "모르는 job 이거나 모르는 stage_id"),
            (409, "`RUNNING` 이 아니다 — 보류할 큐가 없다"),
        ),
    )
    def hold_job(
        body: HoldIn,
        job_id: int = Path(description="Job 번호"),
        held_by: str | None = Header(default=None, alias="X-Ardp-User"),
    ) -> HoldsOut | JSONResponse:
        """Job 의 한 단계(또는 전체)를 보류합니다 — **더 보내지 않습니다.**

        - 이미 컴포넌트에 보낸 것(`RUNNING`)은 세우지 않습니다. 끝나면 콜백이 오고 다음 단계
          run 이 열리는데, 그 단계가 보류 대상이면 거기서 멈춥니다.
        - Job `status` 는 `RUNNING` 그대로입니다. 보류는 상태가 아니라 표입니다.
        - 같은 보류를 두 번 걸어도 오류가 아닙니다.
        - `package` 는 봉인·발행 둘을 함께 보류합니다.
        """
        if body.stage_id is not None and body.stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {body.stage_id!r}")
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            if job.status is not JobStatus.RUNNING:
                return _refuse(409, f"보류할 수 없다 — 지금 상태: {job.status.value}")
            for module_id in _module_ids_of(repo, body.stage_id):
                repo.hold(job_id, module_id, held_by=held_by, reason=body.reason)
            holds = _holds_out(repo, repo.holds(job_id))
            repo.commit()
        return HoldsOut(job_id=job_id, holds=holds)

    @app.delete(
        "/jobs/{job_id}/holds/{stage_id}",
        tags=["job"],
        summary="보류 해제",
        response_model=HoldsOut,
        responses=_errors((404, "모르는 job 이거나 모르는 stage_id")),
    )
    def release_job(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(
            description="풀 화면 칸. `all` 이면 Job 전체 보류 «만» 푼다 — 단계 보류는 남는다"
        ),
    ) -> HoldsOut | JSONResponse:
        """보류를 풉니다. 풀린 run 은 다음 센서 주기(약 30초)에 집힙니다.

        여기서 바로 보내지 않습니다 — 보내는 자리는 하나입니다.
        """
        if stage_id != "all" and stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            for module_id in _module_ids_of(repo, None if stage_id == "all" else stage_id):
                repo.release_hold(job_id, module_id)
            holds = _holds_out(repo, repo.holds(job_id))
            repo.commit()
        return HoldsOut(job_id=job_id, holds=holds)

    @app.post(
        "/jobs/{job_id}/steps/{stage_id}/retry",
        tags=["job"],
        summary="단계 재실행",
        response_model=RetryOut,
        responses=_errors(
            (404, "모르는 job 이거나 모르는 stage_id"),
            (409, "`DRAFT` · `CANCELED` Job 이다 — 시작은 `POST /jobs/{job_id}/start`"),
        ),
    )
    def retry_stage(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(description="화면 칸 이름"),
        reopened_by: str | None = Header(default=None, alias="X-Ardp-User"),
    ) -> RetryOut | JSONResponse:
        """그 단계의 `FAILED` run 에 새 시도를 주고, 빠진 run 을 엽니다.

        - 성공한 run 은 다시 계산하지 않습니다 — 재계산은 새 Job 입니다.
        - `ABORTED`(정지 · 취소로 접은 run)는 건너뜁니다. 되살리려면 그 run 을 짚어
          `POST /runs/{run_id}/retry` 를 부르거나 범위 재수행을 씁니다.
        - 닫힌 Job(`DONE` · `FAILED`)은 재개한 run 이 있으면 다시 `RUNNING` 이 됩니다.
        - 그 단계가 보류 중이면 열리되 집히지 않습니다 — 응답의 `held` 가 `true` 입니다.
        - 재개된 run 은 엔진 백필이 아니라 이 API 가 연 것으로 기록됩니다 (`reopened_by`).
        """
        if stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        reopened = opened = skipped = 0
        held = False
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            try:
                #: `package` 는 봉인 → 발행 순서. 발행의 부모는 봉인이라 이 순서가 곧 규칙이다.
                for stage in stages_of(stage_id):
                    done = external.reopen_stage(
                        repo, config, job_id, stage, reopened_by=reopened_by or "api"
                    )
                    reopened += done.reopened
                    opened += done.opened
                    skipped += done.skipped
                    held = held or done.held
            except ValueError as exc:
                repo.rollback()
                return _refuse(409, str(exc))
            repo.commit()
            status = repo.job(job_id).status
        return RetryOut(
            job_id=job_id,
            stage_id=stage_id,
            reopened=reopened,
            opened=opened,
            skipped=skipped,
            held=held,
            job_status=status,
        )

    # ── 범위 재수행 · standby · 검수 (ddl/019 · docs/design/0008 §3) ─────────────
    #
    # retry 와 같은 `steps` 규칙 · 같은 화면 칸 어휘다. 여기서도 상태만 바꾼다 — 보내는 것은
    # 센서, 정산은 콜백이다. 거절(`external.Refused`)이면 아무것도 바뀌지 않는다.

    @app.post(
        "/jobs/{job_id}/steps/rerun-range",
        status_code=202,
        tags=["job"],
        summary="범위 재수행",
        response_model=RerunRangeOut,
        response_model_by_alias=True,
        responses=_errors(
            (404, "모르는 job"),
            (
                409,
                "등록만 된 Job · 실행 중 · 검수 대기 칸에 닿는 범위 · 이전 결과 없음 · "
                "패스할 결과 없음 · 목적지 없음",
            ),
            (422, "모르는 칸이거나 from 이 to 보다 뒤"),
        ),
    )
    def rerun_range(
        body: RerunRangeIn | None = None,
        job_id: int = Path(description="Job 번호"),
        requested_by: str | None = Header(default=None, alias="X-Ardp-User"),
    ) -> RerunRangeOut | JSONResponse:
        """수행된 Job 의 `from` ~ `to` 칸을 **이어서 다시** 수행합니다. 결과가 있으면 덮어씁니다.

        - 값은 retry 와 같은 화면 칸입니다 — `ingest` · `extract` · `semantic` · `relation` ·
          `package`. `package` 는 봉인과 발행을 함께 돕니다. 생략하면 `ingest` ~ `package`.
        - 입력은 이 Job 안의 «from 바로 앞 칸» 결과입니다. 없으면 409, 일부 문서만 있으면
          있는 것만 돌고 `skipped` 로 알립니다.
        - 같은 run_id 에 새 시도를 엽니다(`attempt_seq + 1`). 산출물 자리가 같아 덮어써지고,
          재시도 횟수는 새로 셉니다.
        - `to` 칸을 마치면 다음 칸을 열지 않습니다. 범위 밖 뒤쪽의 지난 결과는 그대로 남습니다.
        - 실행 중인 Job은 `from`과 `to`가 같은 완료 단계만 재실행합니다. 기존 진행 범위는
          유지하며, 후속 단계가 전송·처리 중이면 409입니다.
          대기 중인 후속 작업은 새 결과를 기다립니다.
        - 범위 안의 standby 칸은 pass(기존 결과 채택) · hold(검수 대기)로 동작합니다.
        - 검수 대기(`STANDBY`) Job 은 대기 칸 앞까지만 다시 수행합니다. 대기 칸은 그대로 남습니다.
        """
        body = body or RerunRangeIn()
        with open_repo() as repo:
            try:
                started = external.rerun_range(
                    repo,
                    config,
                    job_id,
                    from_stage=body.from_,
                    to_stage=body.to,
                    requested_by=requested_by,
                )
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            status = repo.job(job_id).status
        return RerunRangeOut(
            job_id=job_id,
            from_=started.from_stage,
            to=started.to_stage,
            reopened=started.reopened,
            skipped=started.skipped,
            started_at=started.started_at,
            job_status=status,
        )

    @app.put(
        "/jobs/{job_id}/steps/{stage_id}/standby",
        tags=["job"],
        summary="단계 standby",
        response_model=StandbyOut,
        responses=_errors(
            (404, "모르는 job 이거나 모르는 stage_id"),
            (409, "pass 칸인데 채택할 기존 결과가 없는 문서가 있다"),
        ),
    )
    def set_standby(
        body: StandbyIn,
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(description="화면 칸 이름"),
    ) -> StandbyOut | JSONResponse:
        """칸의 standby 를 켜거나 끕니다. 동작은 칸의 종류가 정합니다.

        - `ingest` · `extract` · `semantic` 은 **pass** — 컴포넌트를 부르지 않고 그 문서의 기존
          결과를 채택해 다음 칸으로 갑니다. 채택할 결과가 없는 문서가 있으면 409 입니다.
        - `relation` · `package` 는 **hold** — run 이 `STANDBY`(검수 대기)로 열립니다. 승인해야
          큐에 들어갑니다. 열린 run 이 전부 검수 대기면 Job 도 `STANDBY` 입니다.
        - 실행 중에 켜면 대기열의 run 에 바로 적용됩니다. 보낸 run 은 끝까지 돕니다.
        - 끄면 이후 도착분부터 그냥 실행합니다. 이미 검수 대기인 run 은 승인 · 반려로만 움직입니다.
        """
        with open_repo() as repo:
            try:
                stages = external.set_standby(repo, config, job_id, stage_id, on=body.on)
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            status = repo.job(job_id).status
        return StandbyOut(
            job_id=job_id,
            stage_id=stage_id,
            kind=standby_kind(stage_id),
            on=body.on,
            standby_stages=list(stages),
            job_status=status,
        )

    @app.put(
        "/jobs/{job_id}/steps/{stage_id}/review",
        tags=["job"],
        summary="단계 검토 설정",
        response_model=ReviewSetOut,
        responses=_errors(
            (404, "모르는 job 이거나 모르는 stage_id"),
            (422, "검토를 걸 수 없는 칸(`ingest`)"),
        ),
    )
    def set_review(
        body: StandbyIn,
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(
            description="화면 칸 이름. `extract` · `semantic` · `relation` · `package` 중 하나"
        ),
    ) -> ReviewSetOut | JSONResponse:
        """칸의 사용자 검토를 켜거나 끕니다. 등록 때 고른 `review_stages` 를 바꾸는 자리입니다.

        - 켜면 그 칸에 도착하는 run 이 검수 대기(`STANDBY`)로 열립니다. 검토 대상은 앞 칸의
          결과입니다. 승인(`approve`)해야 큐에 들어갑니다.
        - `package` 는 봉인 앞에서만 멈춥니다. 발행은 이어서 돕니다.
        - 실행 중에 켜면 그 칸 대기열의 run 에 바로 적용됩니다. 보낸 run 은 끝까지 돕니다.
        - 끄면 이후 도착분부터 그냥 실행합니다. 이미 검수 대기인 run 은 승인 · 반려로만 움직입니다.
        - 같은 칸에 standby(pass)가 함께 걸려 있으면 pass 가 우선입니다.
        """
        with open_repo() as repo:
            try:
                stages = external.set_review(repo, job_id, stage_id, on=body.on)
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            status = repo.job(job_id).status
        return ReviewSetOut(
            job_id=job_id,
            stage_id=stage_id,
            on=body.on,
            review_stages=list(stages),
            job_status=status,
        )

    @app.post(
        "/jobs/{job_id}/steps/{stage_id}/approve",
        tags=["job"],
        summary="검수 승인",
        response_model=ReviewOut,
        responses=_errors(
            (404, "모르는 job 이거나 모르는 stage_id"),
            (
                409,
                "그 칸에 검수 대기(STANDBY) run 이 없다 · 앞 칸 재수행이 진행 중이다 · "
                "`run_ids` 에 그 칸의 검수 대기가 아닌 run 이 섞였다",
            ),
        ),
    )
    def approve_stage(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(description="화면 칸 이름"),
        body: ReviewIn | None = None,
    ) -> ReviewOut | JSONResponse:
        """그 칸의 검수 대기(`STANDBY`) run 을 승인합니다.

        승인한 run 은 큐(`REQUESTED`)로 들어가 다음 센서 주기에 보내집니다. Job 이 `STANDBY`
        면 `RUNNING` 이 됩니다. 본문을 비우면 칸 전체를 승인합니다. `run_ids` 를 주면 그
        run 만 승인하고 나머지는 검수 대기로 남습니다. 남은 수는 응답의 `remaining` 입니다.
        """
        run_ids = _run_ids(body)
        return _review(
            lambda repo, j, s: external.approve_stage(repo, j, s, run_ids=run_ids),
            job_id,
            stage_id,
        )

    @app.post(
        "/jobs/{job_id}/steps/{stage_id}/reject",
        tags=["job"],
        summary="검수 반려",
        response_model=ReviewOut,
        responses=_errors(
            (404, "모르는 job 이거나 모르는 stage_id"),
            (
                409,
                "그 칸에 검수 대기(STANDBY) run 이 없다 · `run_ids` 에 그 칸의 검수 대기가 "
                "아닌 run 이 섞였다",
            ),
        ),
    )
    def reject_stage(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(description="화면 칸 이름"),
        rejected_by: str | None = Header(default=None, alias="X-Ardp-User"),
        body: ReviewIn | None = None,
    ) -> ReviewOut | JSONResponse:
        """그 칸의 검수 대기(`STANDBY`) run 을 반려합니다.

        반려한 run 은 `ABORTED` 로 접고 다음 칸은 열지 않습니다. 열린 run 이 없어지면 Job 은
        `DONE` 입니다. `run_ids` 를 주면 그 run 만 반려합니다. 추출 · 의미 분석처럼 문서마다
        run 이 따로인 칸에서는 그 문서만 빼고 나머지 문서로 계속 진행합니다. 관계 분석 ·
        패키징은 run 이 하나라 칸 전체 반려와 같습니다.
        """
        run_ids = _run_ids(body)
        return _review(
            lambda repo, j, s: external.reject_stage(
                repo, config, j, s, rejected_by=rejected_by, run_ids=run_ids
            ),
            job_id,
            stage_id,
        )

    @app.post(
        "/jobs/{job_id}/cancel",
        tags=["job"],
        summary="Job 취소",
        response_model=CancelOut,
        responses=_errors((404, "모르는 job"), (409, "진행 중이 아니다")),
    )
    def cancel_job(
        job_id: int = Path(description="Job 번호"),
        cancelled_by: str | None = Header(default=None, alias="X-Ardp-User"),
    ) -> CancelOut | JSONResponse:
        """진행 중인 Job 을 취소합니다 — 열린 run 을 전부 `ABORTED` 로 접습니다.

        - 대기열 · 검수 대기의 run 은 바로 접힙니다.
        - 이미 보낸 run 은 컴포넌트가 끝까지 처리합니다(취소를 전달하지 않습니다). 그 결과는
          버립니다 — 콜백은 200 으로 받고 늦게 쓰인 파일은 지웁니다.
        - 열린 run 이 없어지므로 Job 은 `DONE` 입니다. 다시 돌리려면 범위 재수행을 씁니다.
        """
        with open_repo() as repo:
            try:
                aborted = external.cancel_job(repo, job_id, cancelled_by=cancelled_by)
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            status = repo.job(job_id).status
        return CancelOut(job_id=job_id, aborted=aborted, job_status=status)

    # ── run 한 건 — 정지 · 재시도 ─────────────────────────────────────
    #
    # 문서 하나가 run 하나인 단계(수집 · 추출 · 의미 분석)만이다. Job 당 1건인 단계는 409 —
    # 보류 · 검수 · 단계 재실행 · 범위 재수행이 같은 일을 한다.

    @app.post(
        "/runs/{run_id}/cancel",
        tags=["job"],
        summary="run 정지",
        response_model=RunCancelOut,
        responses=_errors(
            (404, "모르는 run"),
            (409, "열린 run 이 아니다 · Job 이 진행 중이 아니다 · Job 당 1건인 단계의 run 이다"),
        ),
    )
    def cancel_run(
        run_id: str = Path(description="run 번호"),
        cancelled_by: str | None = Header(default=None, alias="X-Ardp-User"),
    ) -> RunCancelOut | JSONResponse:
        """run 한 건을 `ABORTED` 로 접습니다 — 그 문서는 빼고 나머지로 계속 갑니다.

        - 대기열 · 검수 대기의 run 은 바로 접힙니다.
        - 이미 보낸 run 은 컴포넌트가 끝까지 처리합니다(취소를 전달하지 않습니다). 그 결과는
          버립니다 — 응답의 `in_flight` 가 `true` 입니다.
        - 이 run 이 그 단계의 마지막 열린 run 이었으면 다음 묶음 단계(관계 분석)가 나머지
          문서로 열립니다. 열린 run 이 없어지면 Job 은 닫힙니다.
        - 다시 돌리려면 `POST /runs/{run_id}/retry` 입니다.
        """
        with open_repo() as repo:
            try:
                before = external.cancel_run(repo, config, run_id, cancelled_by=cancelled_by)
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            after = repo.run(run_id)
            job_status = repo.job(before.job_id).status
        return RunCancelOut(
            run_id=run_id,
            job_id=before.job_id,
            status=after.status,
            in_flight=before.status is RunStatus.RUNNING,
            job_status=job_status,
        )

    @app.post(
        "/runs/{run_id}/retry",
        tags=["job"],
        summary="run 재시도",
        response_model=RunRetryOut,
        responses=_errors(
            (404, "모르는 run"),
            (
                409,
                "`FAILED` · `ABORTED` 가 아니다 · 접은 시도를 컴포넌트가 아직 처리 중이다 · "
                "`DRAFT` · `CANCELED` Job 이다 · Job 당 1건인 단계의 run 이다",
            ),
        ),
    )
    def retry_run(
        run_id: str = Path(description="run 번호"),
        reopened_by: str | None = Header(default=None, alias="X-Ardp-User"),
    ) -> RunRetryOut | JSONResponse:
        """`FAILED` · `ABORTED` run 한 건에 새 시도를 엽니다.

        - 같은 run_id 에 새 시도(`attempt_seq + 1`)입니다. 재시도 횟수는 새로 셉니다.
        - 보낸 뒤 정지한 run 은 컴포넌트가 아직 처리 중일 수 있습니다. 그 콜백이 오거나 실행
          타임아웃이 지나기 전에는 409 입니다 — 두 시도가 같은 자리에 함께 쓰기 때문입니다.
        - 닫힌 Job(`DONE` · `FAILED`)과 검수 대기 Job 은 다시 `RUNNING` 이 됩니다.
        - 성공하면 뒤 단계가 이 문서로 이어집니다. 다만 이미 열린 묶음 단계(관계 분석 ·
          패키징)는 다시 돌지 않습니다 — 거기까지 넣으려면 범위 재수행을 씁니다.
        """
        with open_repo() as repo:
            try:
                held = external.retry_run(repo, config, run_id, reopened_by=reopened_by)
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            run = repo.run(run_id)
            job_status = repo.job(run.job_id).status
        return RunRetryOut(
            run_id=run_id,
            job_id=run.job_id,
            attempt_seq=run.attempt_seq,
            status=run.status,
            held=held,
            job_status=job_status,
        )

    def _review(action: Callable[[Any, int, str], int], job_id: int, stage_id: str):
        with open_repo() as repo:
            try:
                moved = action(repo, job_id, stage_id)
            except external.Refused as exc:
                repo.rollback()
                return _refused(exc)
            repo.commit()
            status = repo.job(job_id).status
            remaining = external.standby_count(repo, job_id, stage_id)
        return ReviewOut(
            job_id=job_id, stage_id=stage_id, moved=moved, remaining=remaining, job_status=status
        )

    # ── 데이터의 버전 (`OR-IF-008` · `OR-IF-009`) ──────────────────────
    #
    # 버전 단위는 Job 이다 — 완료된 산출물은 덮어써지지 않고 재계산은 새 Job 이다.
    # 여기서 하는 것은 그 Job 들을 «잇고»(사슬) «되돌리는»(재발행) 것뿐이다.

    @app.get(
        "/jobs/{job_id}/versions",
        tags=["job"],
        summary="Job 버전 사슬",
        response_model=JobVersionsOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_versions(
        job_id: int = Path(description="Job 번호. 사슬의 «어느» 칸을 줘도 계열 전체가 온다"),
    ) -> JobVersionsOut | JSONResponse:
        """이 Job 이 속한 버전 계열을 뿌리부터 자손까지, 생성 순으로 조회합니다.

        버전 단위는 **Job** 입니다 — 완료된 산출물은 덮어써지지 않고 재계산은 새 Job 입니다.

        `is_current` 는 **계산한다** — 같은 목적지로 나간 것 중 `published_at` 이 가장 늦은 것.
        포인터 표가 없으므로 실제 발행 기록과 어긋날 수 없다.
        """
        last = PIPELINE[-1]
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            versions = repo.job_versions(
                job_id, component_nm=last.component_nm, module_nm=last.module_nm
            )
        latest: dict[str | None, Any] = {}
        for v in versions:
            if v.published_at is not None and (
                v.destination not in latest or v.published_at > latest[v.destination]
            ):
                latest[v.destination] = v.published_at
        current = [
            v.job_id
            for v in versions
            if v.published_at is not None and latest.get(v.destination) == v.published_at
        ]
        roots = [v.job_id for v in versions if v.supersedes_job_id is None]
        return JobVersionsOut(
            job_id=job_id,
            root_job_id=roots[0] if roots else job_id,
            current_job_id=current[-1] if current else None,
            versions=[
                JobVersionRowOut(
                    job_id=v.job_id,
                    title=v.title,
                    status=v.status,
                    supersedes_job_id=v.supersedes_job_id,
                    destination=v.destination,
                    created_at=v.created_at.isoformat() if v.created_at else None,
                    published_at=v.published_at.isoformat() if v.published_at else None,
                    is_current=v.job_id in current,
                )
                for v in versions
            ],
        )

    @app.post(
        "/jobs/{job_id}/publish",
        status_code=202,
        tags=["job"],
        summary="Job 재발행 (옛 버전으로 되돌리기)",
        response_model=JobPublishedOut,
        responses=_errors(
            (404, "모르는 job"),
            (409, "끝나지 않은 Job · 발행된 적 없는 Job · 이미 열린 발행 시도가 있다"),
            (503, "모듈 카탈로그가 비었다"),
        ),
    )
    def publish_job(
        job_id: int = Path(description="되돌릴 «옛» Job 번호. 그 Job 의 팩이 다시 나간다"),
    ) -> JobPublishedOut | JSONResponse:
        """이 Job 의 팩을 목적지로 다시 보냅니다 — 옛 버전으로 되돌리기입니다.

        **팩을 다시 만들지 않습니다.** 발행 run 에 새 «시도»를 열어 두기만 하고,
        실제로 보내는 것은 dispatch 센서, 정산은 콜백입니다 (3장 「보내고 기다리지
        않는다」). 그래서 202 이고, 이 응답이 「보냈다」는 뜻이 아닙니다.

        Job 은 `RUNNING` 으로 돌아갔다가 콜백이 오면 `settle_job` 이 다시 닫습니다.

        팩은 다시 만들지 않는다. 열어 두기만 하고 보내는 것은 dispatch 센서, 정산은 콜백이다
        (3장 「보내고 기다리지 않는다」). Job 은 `RUNNING` 으로 돌아갔다가 끝나면 `settle_job`
        이 다시 닫는다.
        """
        last = PIPELINE[-1]
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            if job.status is not JobStatus.DONE:
                return _refuse(409, f"끝난 Job 만 재발행한다 — 지금 상태: {job.status.value}")
            module = repo.module(last.component_nm, last.module_nm)
            if module is None:
                return _refuse(503, f"카탈로그에 {last.component_nm}/{last.module_nm} 이 없다")
            runs = repo.stage_runs(job_id, module.module_id)
            if not runs:
                return _refuse(409, "발행된 적 없는 Job 이다 — 재발행할 팩이 없다")
            (run,) = runs  # 발행은 Job 당 1건 — 둘이면 표가 바뀐 것이다
            if run.status is not RunStatus.COMPLETED:
                return _refuse(409, f"발행 run 이 {run.status.value} 다 — 성공한 발행만 되돌린다")
            seq = repo.republish(run)
            if seq is None:
                return _refuse(409, "이미 열린 발행 시도가 있다")
            repo.resume_job(job_id)
            repo.commit()
        return JobPublishedOut(
            job_id=job_id, run_id=run.run_id, attempt_seq=seq, status=RunStatus.REQUESTED.value
        )

    @app.post(
        "/jobs/{job_id}/rerun",
        status_code=201,
        tags=["job"],
        summary="Job 재시작 (새 버전으로 다시 만들어 바로 시작)",
        response_model=RerunOut,
        responses=_errors(
            (404, "모르는 job"),
            (409, "끝나지 않은 Job · 목적지 사본이 없다 · 다시 돌릴 대상이 없다"),
            (503, "모듈 카탈로그가 비었다"),
        ),
    )
    def rerun_job(
        job_id: int = Path(description="다시 만들 «옛» Job 번호"),
        body: RerunIn | None = None,
    ) -> RerunOut | JSONResponse:
        """옛 Job 과 같은 대상으로 새 Job 을 만들고 바로 시작합니다 — 새 버전입니다.

        - 새 Job 은 `RUNNING` 으로 응답합니다. 등록과 시작이 한 트랜잭션이라, 등록만 되고
          시작되지 않은 Job 이 남지 않습니다. 실제 전송은 다음 센서 주기부터입니다.
        - 새 Job 의 `supersedes_job_id` 가 옛 Job 입니다. `GET /jobs/{job_id}/versions`
          사슬에 이어집니다.
        - 대상은 스캔이 아니라 옛 Job 이 실제로 돌린 1단계 run 의 입력 목록입니다.
          접속 정보도 옛 Job 의 사본을 그대로 복사합니다. 그사이 스캔이나 Connection 이
          바뀌었어도 같은 원천을 다시 돌립니다. 원천이 바뀐 것을 반영하려면 스캔부터
          다시 하고 `POST /jobs` 로 등록합니다.
        - 성공한 산출물도 다시 계산합니다. 실패분만 다시 돌리려면 같은 Job 에서
          `POST /jobs/{job_id}/steps/{stage_id}/retry` 를 씁니다.
        - 바꿀 수 있는 것은 이름(`job_name`)뿐입니다. 실행 옵션 · 우선순위 · 검토 칸
          (`review_stages`)은 옛 Job 의 값을 그대로 씁니다. 본문을 비우면 이름도 옛 Job
          그대로입니다.
        - 옛 Job 과 산출물은 그대로 남습니다.
        - 끝난 Job(`DONE` · `FAILED` · `CANCELED`)만 받습니다. 진행 중인 Job 을 대체하면
          같은 데이터의 두 판이 동시에 돕니다.
        """
        body = body or RerunIn()
        stage = first_stage()
        with open_repo() as repo:
            old = repo.job(job_id)
            if old is None:
                return _refuse(404, "모르는 job")
            if old.status not in (JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELED):
                return _refuse(409, f"끝난 Job 만 재실행한다 — 지금 상태: {old.status.value}")
            module = repo.module(stage.component_nm, stage.module_nm)
            if module is None:
                return _refuse(503, f"카탈로그에 {stage.component_nm}/{stage.module_nm} 이 없다")
            if repo.destination_of(job_id) is None:
                return _refuse(409, "옛 Job 에 목적지 사본이 없다 — 새로 등록한다")

            new_job_id = repo.create_job(
                title=body.job_name or old.title,
                parameters=old.parameters,
                supersedes_job_id=job_id,
                priority=old.priority,
                review_stages=old.review_stages,
            )
            connections = repo.copy_connections(job_id, new_job_id)
            made = repo.register_rerun_targets(
                from_job_id=job_id,
                job_id=new_job_id,
                module_id=module.module_id,
                run_type=stage.run_type,
                connection_map=connections,
                namespace=str(identity.NAMESPACE),
            )
            if made == 0:
                #: 대상 없는 Job 을 남기면 시작한 뒤에야 닫힌다 (`start_jobs` 의 OR-103).
                repo.rollback()
                return _refuse(409, "옛 Job 에 다시 돌릴 1단계 대상이 없다")
            started = repo.start_job(new_job_id)
            assert started, f"방금 만든 Job {new_job_id} 이 DRAFT 가 아니다"
            repo.commit()
        return RerunOut(
            job_id=new_job_id, status=JobStatus.RUNNING, file_count=made, supersedes_job_id=job_id
        )

    @app.get(
        "/jobs/{job_id}/runs",
        tags=["job"],
        summary="Job 의 run 목록",
        response_model=JobRunsOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_runs(
        job_id: int = Path(description="Job 번호"),
        component_nm: str | None = Query(
            default=None,
            description="컴포넌트 이름으로 좁힌다. `ardp-connector` 처럼 «컴포넌트» 이름이고 "
            "화면 칸 이름(`ingest` 등)이 아니다",
        ),
        status: str | None = Query(
            default=None,
            description="`ardp.orc_run.status` 값으로 좁힌다. 대문자 그대로다 — "
            "`REGISTERED` · `REQUESTED` · `RUNNING` · `COMPLETED` · `FAILED` · `ABORTED`",
        ),
    ) -> JobRunsOut | JSONResponse:
        """Job 이 가진 run 을 모두 조회합니다. **한 줄이 run 의 «최신 시도»입니다.**

        - 시도 이력은 여기 없습니다. `GET /runs/{run_id}` 가 냅니다.
        - 필터 없이 부르면 전 단계의 run 이 통째로 옵니다. 대상이 10만 건이면
          10만 줄이니 화면은 `component_nm` · `status` 로 좁혀 씁니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            runs = repo.runs_of_job(job_id, component_nm=component_nm, status=status)
        return JobRunsOut(job_id=job_id, runs=[JobRunRowOut(**_run_row(r)) for r in runs])

    # 목록이 percent·counts 까지 실으면 한 쪽이 20건일 때 쓰지 않는 수가 700개 나간다.
    # 목록 전체를 다시 받으면 폴링 한 번이 요청 열 건이 된다.
    # 겹치는 id·status·실패 수는 목록과 언제나 같다.
    # 펼친 카드 하나만 짧은 주기로 갱신할 때 쓴다.
    @app.get(
        "/jobs/{job_id}/details",
        tags=["job"],
        summary="Job 단계 진행",
        response_model=JobDetailsOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_details(
        job_id: int = Path(description="Job 번호"),
    ) -> JobDetailsOut | JSONResponse:
        """Job 한 건의 단계별 진행을 조회합니다. 다섯 단계가 모두 옵니다.

        - 단계마다 진행률과 상태별 처리 건수(`counts`)가 들어 있습니다.
        - 목록에는 없는 수치입니다. 카드를 펼쳤을 때 받습니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            progress = repo.job_progress([job_id])
            held = _held_stage_ids(repo, repo.holds(job_id))

        found = progress.get(job_id)
        return JobDetailsOut(
            job_id=job_id,
            stages=(
                _with_holds(found.stages, held, job.standby_stages, job.review_stages)
                if found
                else []
            ),
        )

    # `/details` 의 같은 칸과 값이 언제나 같다. 집계가 한 자리에서 나온다.
    @app.get(
        "/jobs/{job_id}/steps/{stage_id}/pipeline",
        tags=["job"],
        summary="단계 상태별 run 수",
        response_model=StagePipelineOut,
        responses=_errors((404, "모르는 job 이거나 모르는 stage_id")),
    )
    def read_stage_pipeline(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(
            description="화면 칸 이름. `ingest` · `extract` · `semantic` · `relation` · "
            "`package` 중 하나"
        ),
    ) -> StagePipelineOut | JSONResponse:
        """단계 한 개의 진행을 조회합니다. 상태별 처리 건수를 냅니다.

        - `counts` 는 그 단계가 처리한 건을 상태별로 센 수입니다.
        - `counts.total` 은 처리해야 할 전체 수입니다. `null` 이면 아직 시작 전입니다.
        - 모르는 `job_id` 나 `stage_id` 면 404 를 반환합니다.
        """
        #: 빈 값이면 오타가 조용히 0 으로 보인다 — 그래서 여기서 막는다.
        if stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            progress = repo.job_progress([job_id])
            held = _held_stage_ids(repo, repo.holds(job_id))

        found = progress.get(job_id)
        cell = next((s for s in found.stages if s["id"] == stage_id), None) if found else None
        if cell is None:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        return StagePipelineOut(
            job_id=job_id,
            stage_id=stage_id,
            status=cell["status"],
            percent=cell["percent"],
            counts=cell["counts"],
            held=stage_id in held,
        )

    # 단계 범위가 아니라 Job 범위다 — 커넥션은 Job 에 딸린 것이고, 다른 단계에서
    # 부르면 늘 빈 배열이 나올 경로를 둘 이유가 없다.
    # run 이 없는 커넥션도 0 으로 낸다. 빠지면 화면에서 사라진다.
    # 수치는 1단계 run 을 커넥션별로 센 것이다.
    @app.get(
        "/jobs/{job_id}/connections",
        tags=["job"],
        summary="Job 커넥션별 수집 결과",
        response_model=JobConnectionsOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_connections(
        job_id: int = Path(description="Job 번호"),
    ) -> JobConnectionsOut | JSONResponse:
        """Job 이 어느 원천에서 얼마나 가져왔는지 조회합니다.

        - 커넥션마다 대상 · 완료 · 실패 · 중단 수가 들어 있습니다.
        - 가져온 곳만 냅니다. 보낼 목적지와 비밀번호는 나가지 않습니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            rows = repo.connection_progress(job_id)
        return JobConnectionsOut(job_id=job_id, items=rows)

    # 1행은 run 한 건의 «최신 시도»다. 시도 이력은 `GET /runs/{run_id}` 가 낸다.
    # 기본은 전체 상태다 — `status` 로 좁히지 않으면 실패·중단 run 도 낸다(그
    # 경우 `output_uri` 는 없다). 상태별 건수는 같은 화면의
    # `/steps/{stage_id}/pipeline`(counts) 과 `/connections`(failed) 가 낸다.
    @app.get(
        "/jobs/{job_id}/steps/{stage_id}/outputs",
        tags=["job"],
        summary="단계 산출물 목록",
        response_model=StageOutputsOut,
        responses=_errors((404, "모르는 job 이거나 모르는 stage_id")),
    )
    def read_stage_outputs(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Path(
            description="화면 칸 이름. `ingest` · `extract` · `semantic` · `relation` · "
            "`package` 중 하나"
        ),
        q: str = Query(default="", description="이름 부분일치"),
        status: str = Query(
            default="",
            description="`orc_run.status` 값. 콤마로 여럿을 준다. 없으면 전체 상태",
        ),
        page: int = Query(default=1, ge=1, description="1부터 센다"),
        size: int = Query(default=10, ge=1, le=100, description="한 쪽에 담을 건수"),
    ) -> StageOutputsOut | JSONResponse:
        """단계 한 개가 만들어 낸 파일 목록을 페이지 단위로 조회합니다.

        - `q` 로 파일 이름을 검색합니다. `total` 은 검색으로 거른 뒤의 건수입니다.
        - `status` 로 상태를 좁힙니다. 콤마로 여럿을 줍니다. 없으면 전체 상태입니다.
        - 한 줄이 파일 하나입니다.
        - 모르는 `job_id` 나 `stage_id` 면 404 를 반환합니다.
        """
        #: 빈 값이면 오타가 조용히 0 으로 보인다 — 그래서 여기서 막는다.
        if stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            rows, total = repo.stage_outputs(
                job_id, stage_id, q=q, status=status, page=page, size=size
            )
            #: 쪽이 범위를 넘으면 행이 없어 건수를 못 읽는다. 1쪽으로 다시 세어
            #: 채운다 — 0 으로 두면 화면의 페이지가 통째로 사라진다.
            if not rows and page > 1:
                _, total = repo.stage_outputs(
                    job_id, stage_id, q=q, status=status, page=1, size=size
                )
        return StageOutputsOut(
            items=[
                StageOutputRow(
                    run_id=row["run_id"],
                    attempt_seq=row["attempt_seq"],
                    name=row["name"],
                    input_uri=row["input_uri"],
                    output_uri=row["output_uri"],
                    status=row["status"],
                    size_text=size_text(size_of(row["status_msg"])),
                    completed_at=row["completed_at"],
                )
                for row in rows
            ],
            total=total,
            page=page,
            size=size,
            total_pages=_total_pages(total, size),
        )

    @app.get(
        "/jobs/{job_id}/outputs",
        tags=["job"],
        summary="파일별 단계 진행",
        response_model=JobOutputsOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_outputs(
        job_id: int = Path(description="Job 번호"),
        q: str = Query(
            default="", description="`input_name` 부분일치. 대소문자를 구분하지 않습니다"
        ),
        page: int = Query(default=1, ge=1, description="1부터 셉니다"),
        size: int = Query(default=10, ge=1, le=100, description="한 쪽에 담을 건수"),
    ) -> JobOutputsOut | JSONResponse:
        """수집 run 한 건을 한 줄로, 그 파일이 거친 다섯 단계의 상태와 시간을 조회합니다.

        - 단계별 run 은 `orc_run_edge` 를 따라 찾습니다. 간선이 없는 단계는 `null` 입니다.
        - 상태와 시간은 각 run 의 최신 시도 기준입니다. 시도 이력은 `GET /runs/{run_id}` 가 냅니다.
        - 정렬은 수집 run 의 `run_id` 순입니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            rows, total = repo.job_outputs(job_id, q=q, page=page, size=size)
        return JobOutputsOut(
            job_id=job_id,
            items=_output_rows(rows),
            total=total,
            page=page,
            size=size,
            total_pages=_total_pages(total, size),
        )

    @app.get(
        "/jobs/{job_id}/errors",
        tags=["job"],
        summary="실패 run 목록",
        response_model=JobErrorsOut,
        responses=_errors((404, "존재하지 않는 job 입니다"), (422, "모르는 stage_id")),
    )
    def read_job_errors(
        job_id: int = Path(description="Job 번호"),
        stage_id: str = Query(
            default="",
            description="화면 칸 이름. 콤마로 여럿을 줍니다 (`ingest,extract`). 없으면 전체 단계",
        ),
        file_name: str = Query(
            default="", description="파일명 부분일치. 대소문자를 구분하지 않습니다"
        ),
        run_id: str = Query(default="", description="Run ID 정확 일치. 없으면 전체 run"),
        page: int = Query(default=1, ge=1, description="1부터 셉니다"),
        size: int = Query(default=10, ge=1, le=100, description="한 쪽에 담을 건수"),
    ) -> JobErrorsOut | JSONResponse:
        """현재 실패 상태인 run 을 실패 사유와 함께 조회합니다.

        - 재시도해서 성공한 run 은 제외합니다.
        - `file_name` 은 그 run 이 처리한 원본 파일명입니다.
          Jira 는 파일명 대신 이슈 제목이고, 제목이 비어 있으면 이슈 키입니다.
        - `run_id` 는 정확 일치이며 다른 필터와 AND 조건으로 적용합니다.
        - 일치하는 현재 실패 run 이 없으면 빈 목록을 반환합니다.
        - `completed_at` 오름차순으로 정렬합니다.
        - 모르는 `job_id` 면 404, 모르는 `stage_id` 면 422 를 반환합니다.
        """
        stages = [value.strip() for value in stage_id.split(",") if value.strip()]
        #: 빈 목록으로 내면 오타가 「실패 없음」으로 보인다 — 그래서 여기서 막는다.
        unknown = [value for value in stages if value not in SCREEN_STAGES]
        if unknown:
            return _refuse(422, f"모르는 stage_id: {unknown[0]!r}")
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "존재하지 않는 job 입니다")
            rows, total = repo.failed_runs_of_job(
                job_id, stages=stages, file_name=file_name, run_id=run_id, page=page, size=size
            )
            #: 쪽이 범위를 넘으면 행이 없어 건수를 못 읽는다 (`read_stage_outputs` 와 같다).
            if not rows and page > 1:
                _, total = repo.failed_runs_of_job(
                    job_id, stages=stages, file_name=file_name, run_id=run_id, page=1, size=size
                )
        return JobErrorsOut(
            items=[
                JobErrorRow(
                    run_id=row["run_id"],
                    stage_id=row["stage_id"],
                    retry_count=row["attempt_seq"] - 1,
                    file_name=row["file_name"],
                    error_msg=_error_of(row["status_msg"]),
                    completed_at=row["completed_at"],
                )
                for row in rows
            ],
            total=total,
            page=page,
            size=size,
            total_pages=_total_pages(total, size),
        )

    @app.get(
        "/runs/{run_id}",
        tags=["job"],
        summary="run 1건과 시도 이력",
        response_model=RunDetailOut,
        responses=_errors((404, "모르는 run")),
    )
    def read_run(
        run_id: str = Path(description="run 번호(UUID). 재료가 같으면 언제 계산해도 같은 값이다"),
    ) -> RunDetailOut | JSONResponse:
        """run 한 건과 그 run 의 시도 이력을 조회합니다.

        - **재시도는 새 행입니다.** 바깥 필드는 «최신 시도»이고, `attempts` 에
          시도 1부터 전부 들어 있습니다.
        - 실행 «사이»의 관계(무엇을 먹고 무엇을 낳았나)는 여기 없습니다.
          `GET /runs/{run_id}/lineage` 가 답합니다.
        - 모르는 `run_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")
            attempts = repo.attempts(run_id)
        return RunDetailOut(
            **_run_row(run),
            attempts=[
                RunAttemptRowOut(
                    attempt_seq=a.attempt_seq,
                    status=a.status,
                    status_msg=a.status_msg,
                    output_uri=a.output_uri,
                    component_version=a.component_version,
                    backfill_engine_run_id=a.backfill_engine_run_id,
                    dispatch_engine_run_id=a.dispatch_engine_run_id,
                    requested_at=a.requested_at.isoformat() if a.requested_at else None,
                    completed_at=a.completed_at.isoformat() if a.completed_at else None,
                )
                for a in attempts
            ],
        )

    @app.get(
        "/jobs/{job_id}/runs/{run_id}/download",
        tags=["job"],
        summary="run 산출물 다운로드 URL",
        response_model=DownloadUrlOut,
        responses=_errors(
            (400, "run 폴더를 벗어나는 filename"),
            (404, "모르는 job · 그 job 에 없는 run · 모르는 run · 그 run 에 없는 파일"),
            (503, "`ARDP_S3_PRESIGNED_URL_HOST` 가 없다"),
        ),
    )
    def read_run_download(
        job_id: int = Path(description="Job 번호"),
        run_id: str = Path(description="run 번호(UUID)"),
        filename: str = Query(
            description="run 폴더 기준 상대 경로입니다. 하위 경로(`assets/x.png`)는 허용하고 "
            "`..` 은 거절합니다"
        ),
    ) -> DownloadUrlOut | JSONResponse:
        """run 산출물 한 개의 다운로드용 Presigned URL 을 발급합니다.

        - run 폴더를 벗어나는 `filename` 은 400, 없는 파일은 404 를 반환합니다.
        - URL 은 발급 시점부터 `expires_in` 초 동안 유효합니다.
        """
        parts = filename.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return _refuse(400, f"run 폴더를 벗어나는 filename: {filename}")
        if not config.s3_presigned_url_host:
            return _refuse(503, "ARDP_S3_PRESIGNED_URL_HOST 가 없다 — 브라우저가 열 주소가 없다")

        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")
            if run.job_id != job_id:
                return _refuse(404, "그 job 에 없는 run")

        prefix = uri.parse(uri.run_prefix(config.s3_bucket, job_id, run.component_id, run_id))
        key = prefix.key + filename
        # 서명은 파일이 없어도 성공하므로 존재를 먼저 확인
        if not store.exists(prefix.bucket, key):
            return _refuse(404, f"그 run 에 없는 파일: {filename}")
        expires_in = config.s3_presigned_url_expires_seconds
        return DownloadUrlOut(
            url=store.download_url(prefix.bucket, key, expires_in), expires_in=expires_in
        )

    @app.get(
        "/storage/download",
        tags=["storage"],
        summary="S3 URI 다운로드 URL",
        response_model=DownloadUrlOut,
        responses=_errors(
            (400, "s3:// 가 아니거나 버킷 · 키가 비었거나 `..` 를 포함한 uri"),
            (404, "그 위치에 객체가 없다"),
            (503, "`ARDP_S3_PRESIGNED_URL_HOST` 가 없다"),
        ),
    )
    def read_storage_download(
        value: str = Query(
            alias="uri",
            description="객체의 완전한 S3 URI 입니다. 버킷은 제한하지 않습니다",
            examples=["s3://ardp/job/145/7/f6ff3170-…/145_f6ff3170-….tar.gz"],
        ),
    ) -> DownloadUrlOut | JSONResponse:
        """S3 URI 하나의 다운로드용 Presigned URL 을 발급합니다.

        - `s3://` 가 아니거나 버킷 · 키가 비었으면 400 을 반환합니다.
        - 키에 `..` · `.` · 빈 칸이 있으면 400, 없는 객체는 404 를 반환합니다.
        - URL 은 발급 시점부터 `expires_in` 초 동안 유효합니다.
        """
        try:
            location = uri.parse(value)
        except MalformedUri as exc:
            return _refuse(400, str(exc))
        if location.scheme != "s3":
            return _refuse(400, f"s3:// 가 아니다: {value}")
        if any(part in ("", ".", "..") for part in location.key.split("/")):
            return _refuse(400, f"키가 비었거나 `..` 를 포함한다: {value}")
        if not config.s3_presigned_url_host:
            return _refuse(503, "ARDP_S3_PRESIGNED_URL_HOST 가 없다 — 브라우저가 열 주소가 없다")

        # 서명은 객체가 없어도 성공하므로 존재를 먼저 확인
        if not store.exists(location.bucket, location.key):
            return _refuse(404, f"객체가 없다: {value}")
        expires_in = config.s3_presigned_url_expires_seconds
        return DownloadUrlOut(
            url=store.download_url(location.bucket, location.key, expires_in),
            expires_in=expires_in,
        )

    # ── 계보 (`OR-IF-007`) ────────────────────────────────────────────

    @app.get(
        "/runs/{run_id}/lineage",
        tags=["lineage"],
        summary="run 의 계보 (앞·뒤)",
        response_model=RunLineageOut,
        responses=_errors((404, "모르는 run")),
    )
    def read_run_lineage(
        run_id: str = Path(description="run 번호(UUID)"),
    ) -> RunLineageOut | JSONResponse:
        """이 run 의 앞(부모)과 뒤(자식)를 조회합니다.

        **간선은 행입니다** — 경로와 시각을 보고 «추정»한 것이 아니라, 다음 run 을
        연 그 트랜잭션이 남긴 기록입니다.

        - `upstream_run_ids` · `downstream_run_ids` — run 단위로 접은 것
        - `edges` — 시도 단위 그대로. 부모의 «어느 성공 시도»를 먹었는지가 여기 있다
        - `next_stage` — 표가 말하는 다음 단계. 마지막이면 `None`
        - `next_runs_state` — `CREATED`(자식이 간선으로 있다) · `NOT_CREATED`(다음 단계에
          이 Job 의 run 이 아직 없다 — 배리어는 형제가 남아 있는 동안 이 값이다) ·
          `UNRECORDED`(다음 단계에 run 은 있는데 이 run 에서 나가는 간선이 없다 — 007 이전에
          만들어진 자식이다) · `TERMINAL`(다음 단계가 없다)
        - `lineage_coverage` — `EXPLICIT`(이 run 의 관계가 전부 기록돼 있다) ·
          `UNRECORDED`(기록되지 않은 관계가 있다). 같은 경로·시각을 보고 관계를 «확정»하지
          않는다 — 그것은 추정이다. 어느 run 이 자식인지는 답하지 않고 «모른다»고 답한다
        """
        with open_repo() as repo:
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")
            edges = repo.run_edges(run_id)
            following = next_stage(run.component_nm, run.module_nm)
            next_module = (
                repo.module(following.component_nm, following.module_nm) if following else None
            )
            next_exists = bool(next_module and repo.stage_runs(run.job_id, next_module.module_id))
            downstream = sorted({e.child_run_id for e in edges if e.parent_run_id == run_id})
            upstream = sorted({e.parent_run_id for e in edges if e.child_run_id == run_id})
            neighbours = {
                r.run_id: r for r in repo.runs_by_ids(run.job_id, [*upstream, *downstream])
            }
        first = first_stage()
        is_source = (run.component_nm, run.module_nm) == (first.component_nm, first.module_nm)
        if downstream:
            next_state = "CREATED"
        elif following is None:
            next_state = "TERMINAL"
        elif next_exists and run.status is RunStatus.COMPLETED:
            #: 이 run 은 끝났고 다음 단계에 run 이 있는데 여기서 나가는 간선이 없다 —
            #: 007 이전의 자식이다. 안 끝난 run 의 자식은 «아직 없는» 것이 맞다.
            next_state = "UNRECORDED"
        else:
            next_state = "NOT_CREATED"
        #: 1단계는 부모가 없는 것이 정상이다 — 원천은 run 이 아니다.
        upstream_known = is_source or bool(upstream)
        return {
            "run_id": run_id,
            "attempt_seq": run.attempt_seq,
            "status": run.status.value,
            "upstream_run_ids": upstream,
            "downstream_run_ids": downstream,
            "edges": [_edge_row(e) for e in edges],
            "next_stage": (
                {"component_nm": following.component_nm, "module_nm": following.module_nm}
                if following
                else None
            ),
            "next_runs_state": next_state,
            "lineage_coverage": (
                "EXPLICIT" if upstream_known and next_state != "UNRECORDED" else "UNRECORDED"
            ),
            "run": _lineage_run(run),
            "upstream_runs": [_lineage_run(neighbours[i]) for i in upstream if i in neighbours],
            "downstream_runs": [_lineage_run(neighbours[i]) for i in downstream if i in neighbours],
        }

    @app.get(
        "/jobs/{job_id}/lineage",
        tags=["lineage"],
        summary="Job 의 계보 (간선 전부)",
        response_model=JobLineageOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_lineage(
        job_id: int = Path(description="Job 번호"),
        limit: int = Query(
            default=1000, ge=1, le=10000, description="가져올 간선 수의 상한. 1 ~ 10000"
        ),
    ) -> JobLineageOut | JSONResponse:
        """Job 안의 간선을 모두 조회합니다 — run 들이 어떻게 이어졌는지의 전부입니다.

        - 상한을 넘으면 **`truncated=true` 로 알립니다.** 조용히 자르지 않습니다.
        - 모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            edges = repo.job_edges(job_id, limit=limit + 1)
        return JobLineageOut(
            job_id=job_id,
            edges=[JobLineageEdgeOut(**_edge_row(e)) for e in edges[:limit]],
            truncated=len(edges) > limit,
        )

    # ── 문서 단위 계보 — «문 하나»에 옵션 (OR-IF-014) ──────────────────────
    #
    # 문서 하나만 볼 때(`document`)와 컴포넌트가 한 일을 볼 때(`component`)를 따로 열지
    # 않는다. 셋 다 답하는 것이 같기 때문이다 — 「어느 문서가 어느 run 을 거쳤나」. 경로를
    # 나누면 화면이 세 모양을 읽고, 쪽 · 필터 · 사슬 계산이 세 벌이 된다.
    #
    # **사슬은 어떤 필터에도 온전히 낸다.** `component` 는 사슬을 «자르는» 것이 아니라
    # 그 컴포넌트의 run 이 든 문서를 «고르는» 것이다 — 자르면 그 run 이 무엇을 먹고
    # 무엇을 낳았는지가 같이 사라진다. 사슬은 파이프라인 순서라 앞뒤가 곧 그 답이다.
    @app.get(
        "/jobs/{job_id}/lineage/documents",
        tags=["lineage"],
        summary="Job 의 계보 — 원천 문서 단위",
        response_model=JobDocumentsLineageOut,
        responses=_errors((404, "모르는 job · 표에 없는 컴포넌트 · 모르는 run_id")),
    )
    def read_job_lineage_documents(
        job_id: int = Path(description="Job 번호"),
        run_id: str = Query(
            default="",
            description="문서 하나로 좁힌다 — 목록의 `source_id`(뿌리 = 1단계 run 의 `run_id`)를 "
            "그대로 준다. 이 Job 의 1단계 run 이 아니면 404",
        ),
        q: str = Query(
            default="",
            description="`source_path` 부분일치. 대소문자를 안 가린다. **여러 건이면 여러 건을 "
            "그대로 낸다** — 여기서 하나를 «고르지» 않는다. 하나로 정하는 것은 `run_id` 다",
        ),
        component: str = Query(
            default="",
            description="그 컴포넌트의 run 이 사슬에 «있는» 문서만 (`ardp-extractor` 등). "
            "사슬 자체는 자르지 않는다 — 앞뒤가 그 run 이 먹고 낳은 것이다",
        ),
        module: str = Query(
            default="", description="`component` 와 같이 쓴다 (`semantic_analysis` 등)"
        ),
        status: str = Query(
            default="",
            description="문서 흐름의 상태(`status`)로 좁힌다. 콤마로 여럿. 없으면 전체",
        ),
        page: int = Query(default=1, ge=1, description="1부터 센다"),
        size: int = Query(default=20, ge=1, le=200, description="한 쪽의 문서 수"),
    ) -> JobDocumentsLineageOut | JSONResponse:
        """원천 문서마다 「어느 run 을 거쳐 어디까지 갔나」를 run 객체의 사슬로 답합니다.

        - 뿌리는 1단계(`ardp-connector/main`) run 입니다. 거기서 간선(`orc_run_edge`)을
          따라 내려간 run 이 `chain` 입니다 — 경로를 보고 «추정»하지 않습니다.
        - 배리어 단계(`n-file`)의 run 은 문서 여럿이 공유합니다. 각 문서의 `chain` 에
          같은 `run_id` 가 나타나는 것이 정상입니다.
        - `source_hash` 는 커넥터 콜백이 실어 온 값입니다. 추출 산출물 `document.json` 의
          `source.sha256` 과 같아야 두 계보(잡 단위 · 컴포넌트 안)가 이어집니다.
        - `run_id` · `q` · `component` · `status` 는 **함께** 줄 수 있고, `total` 은 모두
          적용한 뒤의 문서 수입니다.
        - 이름으로 찾을 때는 `q` 로 «좁히기»만 합니다 — 여러 건이면 여러 건을 그대로 냅니다.
          하나로 정하는 것은 화면이 그중 하나의 `source_id` 를 `run_id` 로 다시 주는 일입니다.
        - 간선이 하나도 없는 run(배리어가 홀로 열린 경우 등)은 어느 문서의 사슬에도
          없어 여기 나오지 않습니다. 단계별 run 전부는 `lineage/graph` 가 냅니다.
        """
        wanted = {x.strip() for x in status.split(",") if x.strip()}
        needle = q.strip().casefold()
        if component and not any(st.component_nm == component for st in PIPELINE):
            return _refuse(404, f"표에 없는 컴포넌트: {component!r}")
        first = first_stage()
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            root_module = repo.module(first.component_nm, first.module_nm)
            if root_module is None:
                return _refuse(404, "카탈로그에 1단계 모듈이 없다")

            if run_id:
                #: 뿌리 하나를 «정확히» 고른다 — 이름으로 헤매지 않는다. 화면은 목록에서 받은
                #: `source_id` 를 그대로 준다. 모호함이 없으므로 409 도 없다.
                root = repo.run(run_id)
                if root is None or root.job_id != job_id:
                    return _refuse(404, f"이 Job 의 run 이 아니다: {run_id!r}")
                if root.module_id != root_module.module_id:
                    return _refuse(
                        404,
                        f"뿌리(1단계 run)가 아니다: {run_id!r} — {root.component_nm}/"
                        f"{root.module_nm}. 그 run 의 앞뒤는 GET /runs/{{run_id}}/lineage 가 낸다",
                    )
                roots, roots_truncated = [root], False
            else:
                #: **뿌리를 전부 읽는다.** `status` · `component` 는 사슬을 봐야 판정되므로
                #: 한 쪽만 읽으면 `total` 을 셀 수 없고, 쪽 번호가 맞지 않는다.
                #: 상한을 넘으면 `documents_truncated` 로 말한다 — 조용히 자르지 않는다.
                got = repo.root_runs(
                    job_id, root_module.module_id, after_run_id=None, limit=_DOCUMENT_CAP + 1
                )
                roots, roots_truncated = got[:_DOCUMENT_CAP], len(got) > _DOCUMENT_CAP

            edges = repo.job_edges(job_id, limit=_EDGE_CAP + 1)
            edges_truncated = len(edges) > _EDGE_CAP
            children: dict[str, set[str]] = {}
            for e in edges[:_EDGE_CAP]:
                children.setdefault(e.parent_run_id, set()).add(e.child_run_id)
            counts = repo.stage_counts(job_id)

            reach = {r.run_id: _descendants(r.run_id, children) for r in roots}
            needed = sorted({i for ids in reach.values() for i in ids})
            by_id = {r.run_id: r for r in repo.runs_by_ids(job_id, needed)}

        documents = []
        for root in roots:
            chain = [by_id[i] for i in reach[root.run_id] if i in by_id]
            doc = _document_lineage(root, chain, counts)
            if wanted and doc.status.value not in wanted:
                continue
            if needle and needle not in doc.source_path.casefold():
                continue
            if component and not any(
                r.component_nm == component and (not module or r.module_nm == module)
                for r in doc.chain
            ):
                continue
            documents.append(doc)

        total = len(documents)
        start = (page - 1) * size
        return JobDocumentsLineageOut(
            job_id=job_id,
            documents=documents[start : start + size],
            page=page,
            size=size,
            total=total,
            total_pages=_total_pages(total, size),
            edges_truncated=edges_truncated,
            documents_truncated=roots_truncated,
        )

    @app.get(
        "/jobs/{job_id}/lineage/graph",
        tags=["lineage"],
        summary="Job 의 계보 — 단계 단위로 접은 그래프",
        response_model=JobLineageGraphOut,
        responses=_errors((404, "모르는 job")),
    )
    def read_job_lineage_graph(
        job_id: int = Path(description="Job 번호"),
    ) -> JobLineageGraphOut | JSONResponse:
        """파이프라인 표의 단계를 마디로, 단계 사이의 간선 수를 선으로 답합니다.

        - 마디의 `counts` 는 최신 시도 기준 상태별 run 수입니다.
        - 배리어 단계(`n-file`)는 run 이 몇 건 안 되므로 run 객체를 `runs` 에 싣습니다 —
          팩이 어디 있는지(`pack_uri`)가 여기서 바로 보입니다.
        - 1-file 단계의 run 은 문서 수만큼이라 싣지 않습니다. `lineage/documents` 로 넘기세요.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            counts = repo.stage_counts(job_id)
            edge_counts = repo.stage_edge_counts(job_id)
            barrier_runs: dict[tuple[str, str], list[Run]] = {}
            for stage in PIPELINE:
                if stage.run_type == RunType.ONE_FILE:
                    continue
                module = repo.module(stage.component_nm, stage.module_nm)
                barrier_runs[(stage.component_nm, stage.module_nm)] = (
                    repo.stage_runs(job_id, module.module_id) if module else []
                )
        seq_of = {(st.component_nm, st.module_nm): st.sequence_no for st in PIPELINE}
        nodes = [
            LineageStageNodeOut(
                sequence_no=st.sequence_no,
                stage_id=st.stage_id,
                component_nm=st.component_nm,
                module_nm=st.module_nm,
                run_type=st.run_type,
                counts=counts.get((st.component_nm, st.module_nm), {}),
                runs=[
                    _lineage_run(r) for r in barrier_runs.get((st.component_nm, st.module_nm), [])
                ],
            )
            for st in PIPELINE
        ]
        graph_edges = [
            LineageStageEdgeOut(
                parent_sequence_no=seq_of.get((e["parent_component_nm"], e["parent_module_nm"]), 0),
                child_sequence_no=seq_of.get((e["child_component_nm"], e["child_module_nm"]), 0),
                count=int(e["n"]),
            )
            for e in edge_counts
        ]

        def _done_uri(component_nm: str, module_nm: str) -> str | None:
            for r in barrier_runs.get((component_nm, module_nm), []):
                if r.status is RunStatus.COMPLETED and r.output_uri:
                    return r.output_uri
            return None

        return JobLineageGraphOut(
            job_id=job_id,
            job_status=job.status,
            nodes=nodes,
            edges=sorted(graph_edges, key=lambda e: (e.parent_sequence_no, e.child_sequence_no)),
            pack_uri=_done_uri("ardp-packager", "bundling"),
            published_uri=_done_uri("ardp-packager", "publishing"),
        )

    @app.exception_handler(psycopg.Error)
    def _db_down(_request: Any, exc: Exception) -> JSONResponse:
        """5xx 로 답함 — 그래야 컨테이너가 재시도.

        여기서 200 을 주면 그 결과는 영원히 유실되고, 파일은 타임아웃까지 매달림.
        """
        return JSONResponse(
            status_code=503, content={"ok": False, "error": f"저장소에 못 씀: {exc}"}
        )

    return app


def size_of(status_msg: str | None) -> int | None:
    """`status_msg` 에서 산출물 크기를 읽는다. 못 읽으면 `None`.

    커넥터는 `json.dumps({"size_bytes": …, "source_hash": …})` 를 보낸다
    (`services/collect.py`). 그런데 그 칸은 `text` 이고 JSON 이라는 «보장이 없다» —
    실패 경로는 평문을 넣고, 컴포넌트가 문자열 대신 객체를 보내면
    `_as_text`(`adapters/protocol.py`)가 `repr()` 을 씌워 작은따옴표가 된다.

    그래서 예외를 삼킨다. 여기서 500 을 내면 평문 한 줄이 산출물 목록 전체를
    못 보게 만든다.
    """
    if not status_msg:
        return None
    try:
        found = json.loads(status_msg)
    except (ValueError, TypeError):
        return None
    if not isinstance(found, dict):
        return None
    size = found.get("size_bytes")
    return size if isinstance(size, int) else None


def size_text(size_bytes: int | None) -> str | None:
    """바이트 수를 사람이 읽는 문구로 바꾼다. 모르면 `None`.

    1024 로 나눈다 — 파일 크기를 보는 사람은 OS 의 표기에 익숙하다.
    값이 10 미만이면 소수 첫째 자리까지 보인다. `9.7 MB` 와 `10 MB` 가 그 경계다.
    """
    if size_bytes is None:
        return None
    value = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B" or value >= 10:
                return f"{value:.0f} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return None


def _progress(counts: dict[tuple[str, str], dict[str, int]]) -> list[dict]:
    """`PIPELINE` 표 × run 집계. 행이 없는 단계는 `PENDING` (`OR-206`).

    **Job 생성 직후에도 5개 항목이 나옴** — 「아직 안 왔다」와 「없다」는 다른 사건.
    """
    out: list[dict] = []
    for stage in PIPELINE:
        by_status = counts.get((stage.component_nm, stage.module_nm), {})
        total = sum(by_status.values())
        out.append(
            {
                "sequence_no": stage.sequence_no,
                "component_nm": stage.component_nm,
                "module_nm": stage.module_nm,
                "run_type": stage.run_type,
                "status": _stage_status(by_status, total),
                "total": total,
                "completed": by_status.get(RunStatus.COMPLETED.value, 0),
                "failed": by_status.get(RunStatus.FAILED.value, 0),
            }
        )
    return out


def _stage_status(by_status: dict[str, int], total: int) -> str:
    """단계 1줄의 표시 상태. run 이 없으면 `PENDING`.

    **한 건 실패는 단계 실패가 아니다.** 나머지 run 은 계속 가고 다음 단계도 그것을
    받으므로, 도는 중에 「실패」라고 쓰면 멈춘 것으로 읽힌다. 끝난 뒤에도 성공이 0 일
    때만 `FAILED` 이고, 실패 «건수»는 `counts.failed` 가 따로 답한다.
    """
    if total == 0:
        return PENDING
    completed = by_status.get(RunStatus.COMPLETED.value, 0)
    settled = (
        completed
        + by_status.get(RunStatus.FAILED.value, 0)
        + by_status.get(RunStatus.ABORTED.value, 0)
    )
    if settled >= total:
        return RunStatus.COMPLETED.value if completed else RunStatus.FAILED.value
    if by_status.get(RunStatus.REGISTERED.value, 0) == total:
        return RunStatus.REGISTERED.value
    return RunStatus.RUNNING.value


def _job_row(job: Job, progress: JobProgress | None, at: Any, *, held: bool = False) -> dict:
    """목록 한 행을 만든다.

    진행률의 기준 시각은 run 이 없으면 Job 생성 시각이다. `null` 을 내보내면
    화면이 빈칸을 그리고, 사람은 값이 안 온 것으로 읽는다.

    Args:
        job: `ardp.orc_job` 한 줄.
        progress: 그 Job 의 단계 집계. 조회에서 빠졌으면 `None`.
        at: run 이 마지막으로 움직인 시각. 없으면 `job.created_at` 으로 대체.
        held: 보류 행이 하나라도 있는가 (012).
    """
    moved = at or job.created_at
    return {
        "job_id": job.job_id,
        "title": job.title,
        "status": job.status.value,
        "priority": job.priority,
        "held": held,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        #: 1단계 run 수 = 등록할 때 고른 대상 수. 컬럼이 아니라 집계다.
        "file_count": progress.file_count if progress else 0,
        "progress": {
            "percent": progress.percent if progress else 0,
            "at": moved.isoformat() if moved else None,
        },
        "stages": _brief(progress.stages) if progress else [],
    }


def _brief(stages: list[dict]) -> list[dict]:
    """목록 행이 싣는 단계 셋만 남긴다.

    카드가 그리는 것은 단계 이름과 상태 아이콘, 실패 배지다. `percent` 와
    `counts` 는 한 쪽이 20건이면 쓰지 않는 수가 700개 실려 나가므로 여기서 뗀다.
    상세(`GET /jobs/{job_id}/details`)가 그것을 낸다.
    """
    return [
        {"id": stage["id"], "status": stage["status"], "failed": stage["counts"]["failed"]}
        for stage in stages
    ]


def _counts(by_status: dict[str, int]) -> dict[str, int]:
    """`COUNTED_STATUSES` 의 상태별 Job 수. 없는 상태도 0 으로 채운다.

    키가 빠지면 화면의 칩이 사라지고, 사람은 그 상태의 Job 이 없는 것이 아니라
    기능이 없다고 읽는다.

    키는 소문자다. 항목의 `counts` 가 `orc_run.status` 를 소문자로 내보내므로
    한 응답 안에서 두 규칙이 섞이지 않게 맞춘다. `status` 필드의 값은 대문자
    그대로다 — `state` 필터가 그 값으로 조회하기 때문.

    `total` 은 `COUNTED_STATUSES` 의 합이라 `CANCELED` Job 을 세지 않는다.
    """
    out = {status.value.lower(): by_status.get(status.value, 0) for status in COUNTED_STATUSES}
    return {"total": sum(out.values()), **out}


def _run_row(run: Run) -> dict:
    return {
        "run_id": run.run_id,
        "job_id": run.job_id,
        "component_id": run.component_id,
        "module_id": run.module_id,
        "component_nm": run.component_nm,
        "module_nm": run.module_nm,
        "run_type": run.run_type,
        "status": run.status.value,
        "attempt_seq": run.attempt_seq,
        "input_uri": run.input_uri,
        "output_uri": run.output_uri,
        "status_msg": run.status_msg,
        "component_version": run.component_version,
        "dispatch_engine_run_id": run.dispatch_engine_run_id,
    }


#: 한 Job 에서 한 번에 읽는 간선의 상한. 넘으면 `edges_truncated=true` 로 알린다.
_EDGE_CAP = 10000
#: 한 Job 에서 이 조회가 훑는 문서(1단계 run)의 상한. 넘으면 `documents_truncated=true`.
#: **전부 훑는 이유** — `status` · `component` 는 사슬을 봐야 판정되고, `total` 이 필터 뒤의
#: 수여야 화면의 쪽 번호가 맞는다. 한 쪽만 읽으면 그 수를 셀 수 없다.
_DOCUMENT_CAP = 5000


def _lineage_info(status_msg: str | None) -> dict[str, Any] | None:
    """`status_msg` 가 JSON «객체»면 푼다. 아니면 `None` — 문자열을 해석하지 않는다."""
    if not status_msg:
        return None
    try:
        value = json.loads(status_msg)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _error_of(status_msg: str | None) -> str:
    """실패 `status_msg` 의 `error` 값. 없으면 원문.

    계약상 컴포넌트의 실패는 `{"error_code", "error"}` 지만 오케스트레이터가 직접 쓰는
    실패(콜백 없음 · 전송 못 함)는 평문이다. 그것도 실패라 원문으로 낸다.
    """
    info = _lineage_info(status_msg)
    if info is not None and "error" in info:
        return str(info["error"])
    return status_msg or ""


def _lineage_run(run: Run) -> LineageRunOut:
    stage = stage_of(run.component_nm, run.module_nm)
    return LineageRunOut(
        run_id=run.run_id,
        stage_id=stage.stage_id if stage else "",
        sequence_no=stage.sequence_no if stage else 0,
        component_nm=run.component_nm,
        module_nm=run.module_nm,
        run_type=run.run_type,
        status=run.status,
        attempt_seq=run.attempt_seq,
        input_uri=run.input_uri,
        output_uri=run.output_uri,
        component_version=run.component_version,
        status_msg=run.status_msg,
        lineage_info=_lineage_info(run.status_msg),
        dispatch_engine_run_id=run.dispatch_engine_run_id,
        requested_at=run.requested_at.isoformat() if run.requested_at else None,
        completed_at=run.completed_at.isoformat() if run.completed_at else None,
    )


def _descendants(root: str, children: dict[str, set[str]]) -> list[str]:
    """뿌리에서 간선을 따라 닿는 run 전부 (뿌리 포함). 방문한 것은 다시 세지 않는다."""
    seen: list[str] = []
    stack = [root]
    visited: set[str] = set()
    while stack:
        cur = stack.pop()
        if cur in visited:
            continue
        visited.add(cur)
        seen.append(cur)
        stack.extend(sorted(children.get(cur, ()), reverse=True))
    return seen


def _document_lineage(
    root: Run, runs: list[Run], counts: dict[tuple[str, str], dict[str, int]]
) -> DocumentLineageOut:
    """뿌리 하나의 흐름. `runs` 는 뿌리를 포함한 후손 전부 (순서 무관).

    사슬 밖 단계(판 스냅샷 · 제안 가져오기)는 뺀다. 의미 분석 → 제안 가져오기 간선이 있어
    후손으로 잡히지만, 문서의 단계가 아니라 Job 의 조건이다. 남겨 두면 `sequence_no` 0 으로
    수집보다 앞에 정렬되어 화면에 «수집 전 단계»처럼 그려진다. 그 run 의 앞뒤는
    `/runs/{run_id}/lineage` 가 그대로 낸다.
    """
    side = {(s.component_nm, s.module_nm) for s in SIDE_STAGES}

    def order(r: Run) -> tuple[int, str]:
        st = stage_of(r.component_nm, r.module_nm)
        return (st.sequence_no if st else 99, r.run_id)

    staged = [r for r in runs if (r.component_nm, r.module_nm) not in side]
    chain = sorted(staged, key=order) or [root]
    tail = chain[-1]
    tail_stage = stage_of(tail.component_nm, tail.module_nm)
    following = next_stage(tail.component_nm, tail.module_nm) if tail_stage else None
    #: 꼬리가 끝났고 다음 단계에 이 Job 의 run 이 있는데 여기서 나가는 간선이 없다 —
    #: 007 이전의 자식이거나 간선이 잘린 것. 「모른다」로 답한다.
    next_has_runs = bool(following and counts.get((following.component_nm, following.module_nm)))
    unrecorded = tail.status is RunStatus.COMPLETED and next_has_runs
    info = _lineage_info(root.status_msg) or {}
    size, digest = info.get("size_bytes"), info.get("source_hash")
    return DocumentLineageOut(
        source_id=root.run_id,
        source_path=root.input_uri,
        source_name=root.input_name,
        job_connection_id=root.job_connection_id,
        source_hash=digest if isinstance(digest, str) else None,
        byte_size=size if isinstance(size, int) and not isinstance(size, bool) else None,
        status=tail.status,
        last_stage_id=tail_stage.stage_id if tail_stage else "",
        chain=[_lineage_run(r) for r in chain],
        lineage_coverage="UNRECORDED" if unrecorded else "EXPLICIT",
    )


def _edge_row(edge: RunEdge) -> dict:
    return {
        "job_id": edge.job_id,
        "parent_run_id": edge.parent_run_id,
        "parent_attempt_seq": edge.parent_attempt_seq,
        "child_run_id": edge.child_run_id,
        "child_attempt_seq": edge.child_attempt_seq,
        "input_uri": edge.input_uri,
    }


def _postgres_repo(dsn: str) -> RepoFactory:
    """기본 저장소 — 요청 1건에 연결 1개. 끝나면 닫음."""

    @contextmanager
    def open_repo() -> Iterator[Transitions]:
        with connect(dsn) as conn:
            yield Transitions(conn)

    return open_repo


# ── 배치 제어의 어휘 번역 — 화면 칸(stage_id) ↔ 모듈(module_id) ────────────
#
# 보류 표는 모듈만 안다. 화면은 칸만 안다. 둘 사이의 짝은 `PIPELINE` 이 이미 갖고 있다 (0002 §2).


def _module_ids_of(repo: Any, stage_id: str | None) -> list[int | None]:
    """칸 → 그 칸을 이루는 모듈들. `None` 이면 `[None]` — Job 전체 한 행."""
    if stage_id is None:
        return [None]
    ids: list[int | None] = []
    for stage in stages_of(stage_id):
        module = repo.module(stage.component_nm, stage.module_nm)
        if module is not None:
            ids.append(module.module_id)
    return ids


def _stage_id_by_module(repo: Any) -> dict[int, str]:
    return {
        module.module_id: stage.stage_id
        for stage in PIPELINE
        if (module := repo.module(stage.component_nm, stage.module_nm)) is not None
    }


def _holds_out(repo: Any, holds: list[Hold]) -> list[HoldOut]:
    """보류 행 → 화면 어휘. `package` 의 두 모듈은 한 줄로 접는다 (먼저 걸린 것의 시각·사유)."""
    by_module = _stage_id_by_module(repo)
    seen: dict[str | None, HoldOut] = {}
    for hold in holds:
        stage_id = None if hold.module_id is None else by_module.get(hold.module_id)
        if hold.module_id is not None and stage_id is None:
            continue  # 표에 없는 모듈 — 카탈로그가 바뀐 흔적이고 화면이 그릴 칸이 없다
        if stage_id not in seen:
            seen[stage_id] = HoldOut(
                stage_id=stage_id, held_at=hold.held_at, held_by=hold.held_by, reason=hold.reason
            )
    return list(seen.values())


def _held_stage_ids(repo: Any, holds: list[Hold]) -> set[str]:
    """보류 중인 칸. Job 전체 보류면 칸 전부."""
    if any(h.module_id is None for h in holds):
        return set(SCREEN_STAGES)
    by_module = _stage_id_by_module(repo)
    return {by_module[h.module_id] for h in holds if h.module_id in by_module}


def _output_rows(rows: list[dict[str, Any]]) -> list[JobOutputRow]:
    """`job_outputs` 의 (수집 run, 도달한 run) 행을 파일 한 줄과 다섯 칸으로 묶음."""
    by_root: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_root.setdefault(row["root_id"], []).append(row)
    return [
        JobOutputRow(
            run_id=root_id,
            input_name=runs[0]["name"],
            connection_nm=runs[0]["connection_nm"],
            stages=[
                _output_stage(stage_id, [r for r in runs if r["stage_id"] == stage_id])
                for stage_id in SCREEN_STAGES
            ],
        )
        for root_id, runs in by_root.items()
    ]


def _output_stage(stage_id: str, runs: list[dict[str, Any]]) -> JobOutputStageOut:
    """칸 하나. 상태와 `run_id` 는 칸의 마지막 단계 run, 시간은 칸의 run 전체 범위."""
    if not runs:
        return JobOutputStageOut(
            id=stage_id,
            status=None,
            run_id=None,
            started_at=None,
            finished_at=None,
            elapsed_seconds=None,
        )
    last = max(runs, key=lambda r: r["seq"])
    sent = [r["requested_at"] for r in runs if r["requested_at"] is not None]
    started = min(sent) if sent else None
    if started is None:
        finished = None
    elif any(RunStatus(r["status"]) in RUN_OPEN for r in runs):
        finished = runs[0]["as_of"]
    else:
        finished = max((r["completed_at"] for r in runs if r["completed_at"]), default=None)
    return JobOutputStageOut(
        id=stage_id,
        status=last["status"],
        run_id=last["run_id"],
        started_at=started,
        finished_at=finished,
        elapsed_seconds=elapsed_seconds(started, finished),
    )


def _with_holds(
    stages: list[dict],
    held: set[str],
    standby: tuple[str, ...] = (),
    review: tuple[str, ...] = (),
) -> list[dict]:
    return [
        {
            **stage,
            "held": stage["id"] in held,
            "standby": stage["id"] in standby,
            "standby_kind": standby_kind(stage["id"]),
            "review": stage["id"] in review,
        }
        for stage in stages
    ]


def _refuse(code: int, reason: str) -> JSONResponse:
    return JSONResponse(status_code=code, content={"ok": False, "error": reason})


def _backoff(config: OrchestratorSettings) -> dict[str, float]:
    """실패 콜백이 연 다음 시도의 백오프 (설계 0008 R2). 꺼져 있으면 넘기지 않는다."""
    if not config.retry_backoff_base_seconds:
        return {}
    return {
        "backoff_base_seconds": config.retry_backoff_base_seconds,
        "backoff_max_seconds": config.retry_backoff_max_seconds,
    }


def _overwrites(run: Run, attempt_seq: int | None) -> bool:
    """이 콜백이 «덮어쓰기» 시도의 성공인가 — 두 번째 이후 시도이고, 지금 열린 그 시도다."""
    seq = attempt_seq if attempt_seq is not None else run.attempt_seq
    return (
        seq > 1
        and run.attempt_seq == seq
        and run.status is RunStatus.RUNNING
        and run.requested_at is not None
    )


#: 성공 뒤 정리의 여유. 컴포넌트와 저장소의 시계가 조금 어긋나도 이번 시도의 파일을 지우지 않게.
_PRUNE_MARGIN = timedelta(minutes=1)


def _prune_old_outputs(store: Store, prefix: str, run: Run) -> None:
    """run 폴더에서 «이번 시도를 보낸 시각 − 여유» 보다 오래된 객체를 지운다.

    판(gov.json)은 보내기 «전»에 복사되므로 시각상 옛 파일이라 이름으로 뺀다. 정리할 수
    없는 저장소(테스트 대역)면 아무것도 안 한다.
    """
    prune = getattr(store, "prune_older_than", None)
    if prune is None or run.requested_at is None:
        return
    prune(
        prefix, before=run.requested_at - _PRUNE_MARGIN, keep=frozenset({external.POLICY_FILENAME})
    )


def _prune_late_outputs(store: Store, prefix: str, aborted_at: datetime) -> None:
    """취소한 run 이 «취소 뒤에» 쓴 객체를 지운다. 정리할 수 없는 저장소면 아무것도 안 한다."""
    prune = getattr(store, "prune_newer_than", None)
    if prune is not None:
        prune(prefix, after=aborted_at, keep=frozenset({external.POLICY_FILENAME}))


def _run_ids(body: ReviewIn | None) -> list[str] | None:
    """검수 본문이 고른 run. 본문이 없거나 비었으면 `None`(칸 전체)."""
    if body is None or body.run_ids is None:
        return None
    return [str(run_id) for run_id in body.run_ids]


def _refused(exc: external.Refused) -> JSONResponse:
    """`external.Refused` → 응답. 근거(`extra`)를 본문에 같이 싣는다."""
    return JSONResponse(
        status_code=exc.status,
        content={"ok": False, "error": exc.detail, **exc.extra},
    )


def _check_scans(repo: Any, scan_ids: list[int]) -> JSONResponse | None:
    """등록 «전»에 거절할 것. 통과하면 `None`.

    **여기서 안 거르면 사용자가 이유를 두 번 찾는다.** 저장은 됐는데 시작을 눌러도
    아무 일이 안 일어나고, 사유는 `job.status_msg` 에만 남는다.
    """
    found = {s.scan_id: s for s in repo.scans_for_registration(scan_ids)}
    missing = [i for i in scan_ids if i not in found]
    if missing:
        return _refuse(404, f"모르는 스캔: {missing}")

    unfinished = sorted(s.scan_id for s in found.values() if s.status != SCAN_DONE)
    if unfinished:
        #: 진행 중인 스캔의 목록은 아직 확정이 아니다. 지금 펼치면 그 뒤에 찾은
        #: 파일이 이 Job 에 안 들어가고, 아무도 그것을 모른다.
        return _refuse(400, f"아직 끝나지 않은 스캔: {unfinished}")

    wrong_direction = sorted(
        s.scan_id for s in found.values() if s.connection_direction_type != "source"
    )
    if wrong_direction:
        return _refuse(400, f"source 로 등록된 커넥션이 아닌 스캔: {wrong_direction}")

    if not sum(s.selected_count for s in found.values()):
        return _refuse(400, "선택된 항목이 0건 — 대상 없는 Job 은 만들지 않는다")
    return None


def _check_destination_connection(repo: Any, connection_id: int) -> JSONResponse | None:
    """등록 «전» 거절할 것. 통과하면 `None`.

    `_check_scans` 와 같은 이유로 여기서 안 거르면 사용자가 이유를 두 번 찾는다.
    사본을 뜨는 SQL 이 조건에 안 맞는 행을 그냥 안 넣기 때문에, 여기서 안 막으면
    목적지 없는 Job 이 조용히 만들어진다.
    """
    found = repo.connection_for_destination(connection_id)
    if found is None:
        return _refuse(404, f"모르는 destination_connection_id: {connection_id}")
    if found.direction_type != "destination":
        return _refuse(400, f"destination 으로 등록된 커넥션이 아니다: {connection_id}")
    return None


#: 모듈 수준 `app` 을 두지 않음 — 만들려면 import 시점에 `.env` 를 읽어야 하고,
#: 그러면 설정이 없는 환경에서 **import 만으로** 죽음.
#: 기동은 `python -m src serve` 담당.


__all__ = ["CallbackBody", "ErrorOut", "JobIn", "create_app"]
