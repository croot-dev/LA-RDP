"""컴포넌트 호출 계약 — **제출과 폴링은 나뉜다** (ADR 0012 §2).

    제출  POST /jobs         JobSubmission  → JobTicket   ← 작업번호만 받는다
    조회  POST /jobs/status  {job_ids: […]} → [JobReport] ← 벌크

제출이 완료를 기다리지 않는 이유는 **처리 시간이 1분~1시간이고 예측 불가**해서다.
끝날 때까지 붙잡고 있으면 부르는 쪽의 실행 슬롯이 그만큼 묶인다.

조회가 벌크인 이유는 규모다 — 10만 건을 2분 주기로 «건당» 물으면 초당 800 요청이다.

정본 명세는 `contracts/interface.md` §2 이고, 이 파일은 **부르는 쪽의** 파이썬
표현이다. 받는 쪽(외주 컨테이너)은 우리 파이썬을 import 할 수 없으므로
이것을 공유하지 않는다 — 그래서 core 가 아니라 여기 있다. 어긋나면 명세가 옳다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ardp.app.orchestrator.state import parse_or_none

#: 벌크 조회 한 번의 상한. 이보다 크게 물으면 컴포넌트가 거절해도 된다.
POLL_CHUNK_MAX = 500


class JobState(StrEnum):
    """컴포넌트가 답하는 작업의 상태. **셋뿐이다.**"""

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

    @classmethod
    def parse(cls, raw: str | None) -> JobState | None:
        return parse_or_none(cls, raw)


@dataclass(frozen=True, slots=True)
class JobSubmission:
    """`POST /jobs` 의 본문.

    **`output_uri` 를 부르는 쪽이 정해서 넘긴다.** 중복 제출이 생겨도 같은 자리에
    같은 결과가 쓰이므로, 컴포넌트에 멱등키를 요구하지 않아도 스토리지에
    쓰레기가 남지 않는다.

    **`input_uri` 에 적힌 것만 읽는다.** 저장소를 뒤져 「그럴듯한 이전 결과」를
    찾으면 같은 파일을 두 번 처리했을 때 어느 산출물이 어느 실행의 것인지
    말할 수 없고, 계보가 사후 추정이 된다.
    """

    job_id: int
    file_id: int
    input_uri: str
    output_uri: str
    parameters: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.input_uri:
            raise ValueError("input_uri 가 없다 — 앞 단계가 채우지 않았다")
        if not self.output_uri:
            raise ValueError("output_uri 가 없다 — 산출물을 어디에 쓸지 우리가 정해야 한다")


@dataclass(frozen=True, slots=True)
class JobTicket:
    """`POST /jobs` 의 응답. **작업번호 하나뿐이다.**

    이것이 없으면 폴링할 수 없으므로, 응답에 없으면 「제출됐다」로 넘어가지 않는다.
    """

    job_ref: str

    def __post_init__(self) -> None:
        if not self.job_ref:
            raise ValueError("작업번호가 없다 — 그것이 없으면 폴링할 수 없다")


@dataclass(frozen=True, slots=True)
class JobReport:
    """`POST /jobs/status` 의 항목 하나.

    `component_version` 은 **협상 조건**이다. 없으면 「어떤 코드가 이 결과를
    만들었나」에 답할 수 없고, 그 답이 이 제품이 파는 것이다.
    """

    job_ref: str
    state: JobState
    output_uri: str | None = None
    component_version: str | None = None
    model_version: str | None = None
    prompt_version: str | None = None
    error: str | None = None

    @property
    def is_done(self) -> bool:
        return self.state is not JobState.RUNNING


__all__ = [
    "POLL_CHUNK_MAX",
    "JobReport",
    "JobState",
    "JobSubmission",
    "JobTicket",
]
