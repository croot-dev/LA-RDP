"""governance.bundle — GovernancePort 의 한 구현. **정책 번들을 읽어 판정한다.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 판정과 «근거»를 같이 내는 이유 ──────────────────────────────────
판정만 남기면 6개월 뒤 감사에서 「왜 이 문서가 대외비죠?」에 답할 수 없다.
그때 답하려면 (a) 어떤 규칙이 (b) 어떤 정책 버전에서 (c) 무엇을 보고 걸렸는지가
판정과 «같은 레코드»에 있어야 한다. 나중에 재구성하면 그건 추정이다.

── 정책이 코드가 아니라 데이터인 이유 ──────────────────────────────
규칙은 `product/governance/policy.yaml` 에 있고 고객 오버레이가 덮을 수 있다.
규칙을 코드에 두면 고객사마다 브랜치가 갈리고, 그 순간 «하나의 제품»이 아니게 된다.
다만 등급 «목록» 자체는 제품이 고정한다 — 새 등급이 생기면 DataPack 을 받는
쪽의 해석이 깨지기 때문이다.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from ardp.governance.contract import Decision, Verdict

#: 등급의 «세기» 순서. 여러 규칙에 걸리면 가장 강한 것이 이긴다.
SEVERITY = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}
ACTION_RANK = {"allow": 0, "redact": 1, "deny": 2}


class BundleGovernance:
    """규칙 번들 하나를 들고 항목마다 판정을 낸다."""

    name = "bundle"

    def __init__(self, strict: bool) -> None:
        self._strict = strict
        self._bundle: dict[str, Any] = {}
        self._rules: list[dict[str, Any]] = []
        self.policy_version = "unloaded"

    def bind(self, context: Any) -> None:
        """2단계 조립 — 제품 정의가 만들어진 «뒤에» 번들을 받는다."""
        product = getattr(context, "product", None)
        self._bundle = dict((product.governance if product else {}).get("policy", {}))
        self._rules = list(self._bundle.get("rules", []))
        self.policy_version = str(self._bundle.get("version", "0"))
        if self._strict and not self._rules:
            raise GovernanceBundleMissing(
                "정책 번들이 비어 있다 — product/governance/policy.yaml 을 확인한다. "
                "규칙 없는 거버넌스는 «전부 통과»와 같고, 그것은 판정이 아니다"
            )

    def load_bundle(self) -> dict[str, Any]:
        return dict(self._bundle)

    def decide(self, item: dict[str, Any]) -> Decision:
        subject_id, subject_kind, text = _subject_of(item)
        hits = [rule for rule in self._rules if _matches(rule.get("when", {}), text)]

        if not hits:
            fallback = self._bundle.get("default", {})
            return self._decision(subject_id, subject_kind, fallback)

        strongest = max(
            hits,
            key=lambda r: (
                SEVERITY.get(str(r.get("classification", "internal")), 1),
                ACTION_RANK.get(str(r.get("action", "allow")), 0),
            ),
        )
        return self._decision(subject_id, subject_kind, strongest)

    def _decision(self, subject_id: str, subject_kind: str, rule: dict[str, Any]) -> Decision:
        #: `action` 문자열을 `Verdict` 로 접는다. 모르는 값이면 **거절이 아니라**
        #: 조건부다 — 정책이 새 동작을 추가했는데 옛 컴포넌트가 그것 때문에
        #: 데이터를 막으면, 규칙을 하나 더하는 일이 곧 장애가 된다 (ADR 0011 §2).
        action = str(rule.get("action", "allow"))
        verdict = {
            "allow": Verdict.ALLOWED,
            "deny": Verdict.DENIED,
            "redact": Verdict.CONDITIONAL,
        }.get(action, Verdict.CONDITIONAL)

        return Decision(
            subject_id=subject_id,
            subject_kind=subject_kind,
            verdict=verdict,
            reason=str(rule.get("rationale", "")),
            policy_version=self.policy_version,
            classification=str(rule.get("classification", "internal")),
            rule_id=str(rule.get("id", rule.get("rule_id", "default.allow"))),
            conditions=(action,) if verdict is Verdict.CONDITIONAL else (),
            decided_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )


class GovernanceBundleMissing(RuntimeError):
    """정책 번들이 없다. 조용히 «전부 허용»으로 넘어가지 않는다."""


def _subject_of(item: dict[str, Any]) -> tuple[str, str, str]:
    """청크와 엔티티가 같은 판정을 받는다 — 판정 대상은 «텍스트»이기 때문이다."""
    if "chunk_id" in item:
        return str(item["chunk_id"]), "chunk", str(item.get("text", ""))
    if "entity_id" in item:
        return str(item["entity_id"]), "entity", str(item.get("name", ""))
    return str(item.get("id", "?")), "unknown", str(item)


def _matches(when: dict[str, Any], text: str) -> bool:
    if "matches" in when and re.search(str(when["matches"]), text):
        return True
    lowered = text.lower()
    return any(str(token).lower() in lowered for token in when.get("any_of", []))
