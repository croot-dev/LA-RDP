"""`python -m ardp.core` — 계약과 파이프라인의 «모양»을 눈으로 본다.

core 는 서비스가 아니다. 여기서 확인하는 것은 **의존 그래프와 계약 코덱**이고,
둘 다 인프라 없이 답할 수 있다 — 그래서 이 명령은 어디서나 돈다.
"""

from __future__ import annotations

from ardp.core.cli import line, run
from ardp.core.contract import StepName, StepRequest, from_dict, to_dict
from ardp.core.pipeline import STEP_INPUTS


def doctor() -> int:
    """계약이 스스로 온전한가. **인프라를 부르지 않는다.**"""
    ok = True

    missing = [s.value for s in StepName.sequence() if s not in STEP_INPUTS]
    line("단계 입력표", missing or "모든 단계가 덮인다", not missing)
    ok = ok and not missing

    # 계약 코덱의 왕복. 나가는 모양과 들어오는 모양이 같은 코드에서 나오는지.
    request = StepRequest(run_id="run-doctor", step=StepName.COLLECT.value, partition="d|s")
    back = from_dict(StepRequest, to_dict(request))
    same = back == request
    line("계약 코덱 왕복", "StepRequest 왕복 일치" if same else "왕복에서 값이 달라졌다", same)
    ok = ok and same

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def demo() -> int:
    """**이 표가 곧 파이프라인의 의존 그래프다.** 자산 그래프와 같은 모양이어야 한다."""
    for step in StepName.sequence():
        sources = STEP_INPUTS.get(step, ())
        arrow = ", ".join(f"{producer.value}:{kind}" for producer, kind in sources) or "(없음)"
        print(f"  {step.value:20} ← {arrow}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-core", {"doctor": doctor, "demo": demo}))
