"""거버넌스 계약 — **묻는 법만 여기 있다. 답은 서비스가 낸다** (ADR 0013).

넷(`connector` · `extractor` · `domain-agent` · `packager`)이 같은 모양으로 묻고 받는다.
그 «모양»은 계약이므로 core 의 자리다.

**「무엇이 통과인가」는 계약이 아니라 값이고, 값은 하나여야 한다.**
정책 번들과 규칙 엔진은 `ardp-governance` (:8103) 에 있다 — 여기 두면
라이브러리가 복제되면서 롤링 중에 컴포넌트마다 다른 판정이 나온다.

    core 에 두어도 되는 것은 «모두가 같은 모양으로 쓰는 것»이지
    «모두가 같은 답을 받아야 하는 것»이 아니다.
    앞엣것은 복제해도 같고, 뒤엣것은 복제하는 순간 갈린다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypeVar

_E = TypeVar("_E", bound=StrEnum)


def parse_or_none(enum: type[_E], raw: str | None) -> _E | None:
    """모르는 값이면 `None`. **던지지 않는다** (ADR 0011 §2).

    각 컴포넌트가 «자기» 계약에 이것을 갖는다 — 공유하면 core 가 다시 커진다.
    다섯 줄을 복사하는 값이 여섯 모듈의 공통 의존을 만드는 값보다 싸다.
    """
    if raw is None:
        return None
    try:
        return enum(raw)
    except ValueError:
        return None


class Verdict(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    #: 조건부 — `Decision.conditions` 에 사용 조건이 실린다. 통과이지만
    #: 그 조건이 팩의 governance 구획에 같이 봉인되어야 한다.
    CONDITIONAL = "conditional"

    @classmethod
    def parse(cls, raw: str | None) -> Verdict | None:
        return parse_or_none(cls, raw)


@dataclass(frozen=True, slots=True)
class GovernanceRequest:
    """`POST /governance/decide` 의 본문.

    **자기 일을 하기 «전»에 묻는다.** 거버넌스는 단계가 아니라 각 단계의 조건이다 —
    단계로 만들면 「판정만 통과하고 아무 일도 안 한」 파일이 생긴다.
    """

    #: 누가 묻는가. 판정 기준이 컴포넌트마다 다를 수 있다.
    component: str
    job_id: int
    file_id: int
    #: 판정 대상의 사실들 — 원천 · 분류 · 크기 · 추출된 메타데이터 등.
    #: 정책이 무엇을 볼지는 정책의 몫이라 모양을 고정하지 않는다.
    facts: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.component:
            raise ValueError("component 가 없다 — 누가 묻는지 모르면 기준을 고를 수 없다")


@dataclass(frozen=True, slots=True)
class Decision:
    """판정 하나. **판정과 «근거»가 같이 나온다.**

    판정만 돌려주면 팩의 governance 구획을 채울 수 없고,
    「왜 이렇게 됐어?」에 답할 수 없다.

    ── 「무엇에 대한 판정인가」를 싣는 이유 ─────────────────────────
    `subject_id` 가 없으면 판정 결과를 파일과 다시 잇지 못한다. 벌크로 물으면
    응답 순서에 기대게 되고, 그것은 언젠가 어긋난다.
    """

    #: 무엇에 대한 판정인가. 부르는 쪽이 준 값을 그대로 돌려준다.
    subject_id: str
    subject_kind: str

    verdict: Verdict
    #: 사람이 읽는 근거. 어떤 규칙이 왜 걸렸는가.
    reason: str
    #: **어떤 기준으로 판정됐나.** 이것이 없으면 판정은 기록이 아니라 의견이다.
    policy_version: str

    #: 분류(`internal` · `confidential` …). 팩의 governance 구획에 들어간다.
    classification: str = "internal"
    #: 걸린 규칙의 식별자 — 감사에서 「어느 조항인가」를 되짚는 자리.
    rule_id: str = ""
    #: `CONDITIONAL` 일 때의 사용 조건. 팩에 같이 봉인된다.
    conditions: tuple[str, ...] = ()
    #: 언제 판정했나 (ISO8601). 정책이 바뀌면 같은 입력에 다른 답이 나온다.
    decided_at: str = ""

    def __post_init__(self) -> None:
        if not self.policy_version:
            raise ValueError(
                "policy_version 이 없다 — 어떤 기준으로 판정됐는지 모르면 "
                "그것은 기록이 아니라 의견이다"
            )

    @property
    def passed(self) -> bool:
        """진행해도 되는가. **`CONDITIONAL` 은 통과다** — 조건이 붙을 뿐이다."""
        return self.verdict is not Verdict.DENIED


@dataclass(frozen=True, slots=True)
class PolicyBundle:
    """`GET /governance/bundle` 의 응답.

    컴포넌트가 이것을 «캐시»해도 된다 — 갖는 것은 **값**이지 판정 로직이 아니다.
    버전이 다르면 응답에서 즉시 드러나므로 갈린 상태가 조용히 유지되지 않는다.

    `PUT /governance/bundle` 으로 바꾸는 것은 **`domain-agent` 하나뿐**이다.
    다른 컴포넌트가 쓰기 시작하면 판정 기준의 출처가 여럿이 되고,
    「왜 이렇게 판정됐나」가 다시 답할 수 없는 질문이 된다.
    """

    policy_version: str
    rules: tuple[dict, ...] = ()
    #: 이 번들을 캐시해도 되는 시간(초). 0 이면 매번 묻는다.
    cache_seconds: int = 0


class GovernanceUnavailable(RuntimeError):
    """거버넌스에 닿지 못했다. **판정 없이 진행하지 않는다** (ADR 0013).

    판정 없이 통과한 데이터는 판정받은 적 없는 데이터다. 조용히 통과시키면
    그 사실은 팩을 열어 봐야 알고, 그때는 이미 고객에게 갔다.
    """


__all__ = [
    "Decision",
    "GovernanceRequest",
    "GovernanceUnavailable",
    "PolicyBundle",
    "Verdict",
]
