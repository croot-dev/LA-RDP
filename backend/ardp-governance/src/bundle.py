"""정책 번들 기반 판정(`BundleGovernance`).

현재 미연결. `bind` 호출부가 없어 번들은 항상 비어 있고, `doctor` 만 `load_bundle`
로 그 상태를 표시함. 판정 라우트도 계약 미확정으로 없음(`api/app.py`).

판정과 근거를 한 레코드로 내는 이유: 감사 시점에 어떤 규칙이 어떤 정책 버전에서
무엇을 보고 걸렸는지 답해야 하기 때문. 사후 재구성은 추정에 불과.

규칙은 코드가 아니라 번들의 데이터(`rules`). 고객사별 규칙 차이를 코드 분기 없이
수용하기 위함. 등급 목록(`SEVERITY`)만 제품이 고정. 새 등급이 생기면 DataPack
수신 측 해석이 깨지기 때문.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from .contract import Decision, Verdict

#: 등급 세기 순서. 여러 규칙이 걸리면 가장 강한 등급이 우선.
SEVERITY = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}
#: 같은 등급끼리 비교할 때의 동작 세기 순서.
ACTION_RANK = {"allow": 0, "redact": 1, "deny": 2}


class BundleGovernance:
    """규칙 번들 하나로 항목별 판정."""

    name = "bundle"

    def __init__(self, strict: bool) -> None:
        self._strict = strict
        self._bundle: dict[str, Any] = {}
        self._rules: list[dict[str, Any]] = []
        self.policy_version = "unloaded"

    def bind(self, context: Any) -> None:
        """제품 정의(`context.product.governance["policy"]`)에서 번들 적재. 현재 호출부 없음.

        `strict` 이고 규칙이 비면 `GovernanceBundleMissing`. 규칙 없는 판정은 전부
        통과와 같기 때문.
        """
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
        # 모르는 `action` 은 거절이 아니라 조건부. 정책에 새 동작이 추가됐을 때 이전
        # 버전이 데이터를 막으면 규칙 추가가 곧 장애가 되기 때문.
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
    """정책 번들 없음. 규칙 없이 전부 허용으로 넘어가지 않기 위한 예외."""


def _subject_of(item: dict[str, Any]) -> tuple[str, str, str]:
    """판정 대상의 `(id, 종류, 텍스트)`. 청크와 엔티티 모두 텍스트로 판정하므로 같은 규칙 적용."""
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
