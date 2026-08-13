"""`python -m ardp.governance` — 판정이 «근거와 함께» 나오는지 눈으로 본다.

판정만 보면 맞는지 알 수 없다. 「어떤 규칙이 · 어떤 정책 버전에서 · 무엇을 보고」가
같이 나와야 감사에 쓸 수 있고, 이 명령은 그것이 실제로 채워지는지 보여준다.
"""

from __future__ import annotations

from ardp.core.cli import line, run
from ardp.governance.bundle import BundleGovernance

#: 눈으로 판정을 확인하기 위한 최소 번들. 운영 정책이 아니다 —
#: 정책은 데이터이고, 그 출처는 ADR 0004 이후 아직 정해지지 않았다.
SAMPLE_BUNDLE = {
    "version": "demo-1",
    "default": {
        "id": "default.allow",
        "classification": "internal",
        "action": "allow",
        "rationale": "규칙에 걸리지 않음",
    },
    "rules": [
        {
            "id": "pii.rrn",
            "when": {"matches": r"\d{6}-\d{7}"},
            "classification": "restricted",
            "action": "deny",
            "rationale": "주민등록번호 형태가 보인다",
        },
        {
            "id": "internal.keyword",
            "when": {"any_of": ["대외비", "internal only"]},
            "classification": "confidential",
            "action": "redact",
            "rationale": "대외비 표기",
        },
    ],
}

SAMPLE_ITEMS = [
    {"chunk_id": "c-1", "text": "분기 매출은 전년 대비 12% 늘었다."},
    {"chunk_id": "c-2", "text": "담당자 주민번호 900101-1234567 확인 요망"},
    {"chunk_id": "c-3", "text": "이 문서는 대외비입니다."},
]


def _loaded() -> BundleGovernance:
    """`bind` 는 제품 정의를 받는다. 그 계층이 사라졌으므로 번들을 직접 얹는다."""
    governance = BundleGovernance(strict=False)
    governance._bundle = dict(SAMPLE_BUNDLE)  # noqa: SLF001 — 데모 전용 주입점
    governance._rules = list(SAMPLE_BUNDLE["rules"])  # noqa: SLF001
    governance.policy_version = str(SAMPLE_BUNDLE["version"])
    return governance


def doctor() -> int:
    """**정책 번들의 출처가 아직 없다.** 그 사실을 숨기지 않는다."""
    governance = BundleGovernance(strict=False)
    empty = not governance.load_bundle()
    line("정책 번들", "출처 없음 — ADR 0004 이후 미정" if empty else "적재됨", not empty)
    line("판정 엔진", "규칙 없이도 default 로 떨어진다", True)
    print("  ─ 번들이 붙으면 설 수 있다" if empty else "  ─ 설 수 있다")
    return 0


def demo() -> int:
    governance = _loaded()
    for item in SAMPLE_ITEMS:
        decision = governance.decide(item)
        print(f"  {decision.subject_id:6} {decision.classification:12} {decision.action:7}")
        print(
            f"         규칙 {decision.rule_id} (v{decision.policy_version}) — {decision.rationale}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-governance", {"doctor": doctor, "demo": demo}))
