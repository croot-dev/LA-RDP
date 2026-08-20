"""`python -m ardp.app.orchestrator` — 상태 기계가 설 수 있는가, 담당이 누구인가.

Dagster UI 를 띄우지 않고도 「정의가 로드되는가」와 「어느 단계가 아직 담당이
없는가」를 알 수 있어야 한다. UI 를 띄워야만 알 수 있으면 그 확인은 배포 뒤로 밀린다.
"""

from __future__ import annotations

import psycopg
from ardp.app.orchestrator.adapters.transitions import ConnectionSettings
from ardp.app.orchestrator.stages.table import STAGES, conveyor
from ardp.core.cli import line, run


def doctor() -> int:
    """의존하는 것에 하나씩 닿아 본다. **항목을 개별로 표시한다** (ADR 0010 §2)."""
    ok = True

    try:
        from ardp.app.orchestrator.definitions import defs

        jobs = len(list(defs.jobs or []))
        sensors = len(list(defs.sensors or []))
        #: 지금은 0/0 이 «정상»이다 — 새 배선이 아직 없다 (drift O-1).
        #: 실패로 세면 「아직 없다」와 「깨졌다」가 섞인다.
        line("정의 로드", f"잡 {jobs}개 · 센서 {sensors}개", True)
    except Exception as exc:  # noqa: BLE001 — 무엇이든 «로드 실패»로 보고한다
        line("정의 로드", f"{type(exc).__name__}: {exc}", False)
        ok = False

    try:
        dsn = ConnectionSettings().pg_dsn
        psycopg.connect(dsn, connect_timeout=3).close()
        line("Postgres", "진행 상태 보관소에 닿는다", True)
    except Exception as exc:  # noqa: BLE001
        line("Postgres", f"{type(exc).__name__}: {exc}", False)
        ok = False

    wired = [s.name for s in STAGES if s.component]
    unwired = [s.name for s in STAGES if not s.component and s.external]
    line("담당 있음", ", ".join(wired) or "없음", bool(wired))
    #: **빈 자리를 실패로 세지 않는다.** 외주 컨테이너가 아직 안 붙은 것은
    #: 사실이지 고장이 아니다. 다만 «보이게» 둔다.
    line("담당 없음", ", ".join(unwired) or "없음", None)

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def demo() -> int:
    """**컨베이어 한 장.** 어느 상태에서 어느 상태로, 누가 옮기는가."""
    print("  단계                consumes            produces            담당")
    for stage in STAGES:
        print(
            f"  {stage.name:<18} {stage.consumes.value:<19} "
            f"{stage.produces.value:<19} {stage.component or '(없음)'}"
        )
    print()
    chain = " → ".join(s.produces.value for s in conveyor())
    print(f"  전이 사슬  {chain}")
    print("  ANALYZED 는 «끝»이 아니라 Job 전체를 기다리는 자리다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-app-orchestrator", {"doctor": doctor, "demo": demo}))
