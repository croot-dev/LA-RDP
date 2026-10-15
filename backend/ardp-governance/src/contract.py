"""거버넌스 판정의 «모양» — **답은 이 컴포넌트가 낸다** (ADR 0013).

정책 번들과 규칙 엔진이 여기 있는 이유 — 라이브러리로 복제하면 롤링 중에
컴포넌트마다 다른 판정이 나온다. 「무엇이 통과인가」는 계약이 아니라 값이고,
값은 하나여야 한다.

부르는 쪽(`connector` · `extractor` · `domain-context-semantic` · `packager`)은 이것을
import 하지 않는다 — 경계를 넘는 것은 HTTP 뿐이다 (규칙 2). 여기 있는 것은
`bundle.py` 가 판정을 «만들 때» 쓰는 내부 표현이다.

HTTP 표면의 요청·응답 모델은 `api/schemas.py` 가 pydantic 으로 선언한다.
`POST /decide` · `GET /bundle` 은 아직 계약 미확정이라 라우터가 없다
(`api/app.py`) — 여는 날 그 모델도 pydantic 으로 선언한다. 여기에 dataclass 로
미리 적어 두면 확정 전부터 두 벌이 된다.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Verdict(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    #: 조건부 — `Decision.conditions` 에 사용 조건이 실린다. 통과이지만
    #: 그 조건이 팩의 governance 구획에 같이 봉인되어야 한다.
    CONDITIONAL = "conditional"

    @classmethod
    def parse(cls, raw: str | None) -> Verdict | None:
        """모르는 값이면 `None`. **던지지 않는다** (ADR 0011 §2).

        롤링 중에는 구·신 컴포넌트가 같이 떠 있어서, 아직 모르는 어휘가 온다.
        """
        if raw is None:
            return None
        try:
            return cls(raw)
        except ValueError:
            return None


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


__all__ = ["Decision", "Verdict"]
