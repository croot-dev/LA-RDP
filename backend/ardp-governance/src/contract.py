"""판정 결과의 내부 표현(`Verdict` · `Decision`).

`bundle.py` 가 판정을 만들 때 사용. 판정을 요청하는 컴포넌트(`connector` ·
`extractor` · `domain-context` · `packager`)는 이 모듈을 import 하지 않고 HTTP 로만
요청(규칙 2).

판정 로직을 이 컴포넌트 하나에 두는 이유: 라이브러리로 복제하면 롤링 배포 중
컴포넌트마다 판정이 달라지기 때문.

HTTP 요청·응답 모델은 `api/` 의 pydantic 스키마가 정본. `POST /decide` ·
`GET /bundle` 은 계약 미확정으로 라우터 없음(`api/app.py`). 확정 시 pydantic 으로
선언하고 여기에 dataclass 로 미리 적지 않음. 모델이 두 벌이 되기 때문.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Verdict(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    #: 조건부 통과. 사용 조건은 `Decision.conditions` 에 실리고 팩의 governance
    #: 구획에 함께 봉인.
    CONDITIONAL = "conditional"

    @classmethod
    def parse(cls, raw: str | None) -> Verdict | None:
        """문자열을 `Verdict` 로 변환. 모르는 값이면 예외 없이 `None`.

        롤링 배포 중에는 신·구 버전이 함께 떠 있어 모르는 어휘가 올 수 있기 때문.
        """
        if raw is None:
            return None
        try:
            return cls(raw)
        except ValueError:
            return None


@dataclass(frozen=True, slots=True)
class Decision:
    """판정 하나와 그 근거.

    근거 없이 판정만 반환하면 팩의 governance 구획을 채울 수 없고 판정 사유에 답할
    수 없음. `subject_id` 는 벌크 판정에서 응답 순서에 기대지 않고 결과를 대상과
    잇기 위해 필요.
    """

    #: 판정 대상 식별자. 호출자가 준 값을 그대로 반환.
    subject_id: str
    subject_kind: str

    verdict: Verdict
    #: 사람이 읽는 판정 사유.
    reason: str
    #: 판정에 쓴 정책 버전. 비어 있으면 생성 시 `ValueError`.
    policy_version: str

    #: 등급(`internal` · `confidential` 등). 팩의 governance 구획에 기록.
    classification: str = "internal"
    #: 적용된 규칙 식별자. 감사 시 근거 조항 추적용.
    rule_id: str = ""
    #: `CONDITIONAL` 일 때의 사용 조건. 팩에 함께 봉인.
    conditions: tuple[str, ...] = ()
    #: 판정 시각(ISO 8601). 정책이 바뀌면 같은 입력도 결과가 달라지기 때문에 필요.
    decided_at: str = ""

    def __post_init__(self) -> None:
        if not self.policy_version:
            raise ValueError(
                "policy_version 이 없다 — 어떤 기준으로 판정됐는지 모르면 "
                "그것은 기록이 아니라 의견이다"
            )

    @property
    def passed(self) -> bool:
        """진행 가능 여부. `CONDITIONAL` 도 통과."""
        return self.verdict is not Verdict.DENIED


__all__ = ["Decision", "Verdict"]
