"""`python -m ardp.app.orchestrator` — 자산 그래프와 «담당이 빈 단계»를 본다.

Dagster UI 를 띄우지 않고도 「정의가 로드되는가」와 「어느 단계가 아직 담당이
없는가」를 알 수 있어야 한다. UI 를 띄워야만 알 수 있으면, 그 확인은 배포 뒤로 밀린다.
"""

from __future__ import annotations

from ardp.app.orchestrator.dispatcher import COMPONENT_OF, DispatchSettings
from ardp.app.orchestrator.handoff import HandoffSettings
from ardp.core.cli import line, run
from ardp.core.contract import StepName


def doctor() -> int:
    ok = True

    try:
        from ardp.app.orchestrator.definitions import defs

        assets = len(list(defs.assets or []))
        line("정의 로드", f"자산 {assets}개", True)
    except Exception as exc:  # noqa: BLE001 — 무엇이든 «로드 실패»로 보고한다
        line("정의 로드", f"{type(exc).__name__}: {exc}", False)
        ok = False

    try:
        import psycopg

        dsn = HandoffSettings().dagster_pg_dsn
        psycopg.connect(dsn, connect_timeout=3).close()
        line("dagster DB", "봉투 보관소에 닿는다", True)
    except Exception as exc:  # noqa: BLE001
        line("dagster DB", f"{type(exc).__name__}: {exc}", False)
        ok = False

    wired = [s.value for s, c in COMPONENT_OF.items() if c]
    unwired = [s.value for s, c in COMPONENT_OF.items() if not c]
    line("담당 있음", ", ".join(wired) or "없음", bool(wired))
    # **빈 자리를 실패로 세지 않는다.** 외주 컨테이너가 아직 안 붙은 것은 사실이지
    # 고장이 아니다. 다만 «보이게» 둔다.
    line("담당 없음", ", ".join(unwired) or "없음", None)
    line("연결 대상", DispatchSettings().connector_url, None)

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def demo() -> int:
    """자산 → op 의 모양. **자산 본문은 «요청»뿐이어야 한다** (test_09)."""
    from ardp.app.orchestrator.definitions import defs

    for asset in defs.assets or []:
        keys = getattr(asset, "keys", None) or []
        for key in keys:
            print(f"  자산  {'/'.join(key.path)}")
    print()
    for step in StepName.sequence():
        owner = COMPONENT_OF.get(step, "")
        print(f"  {step.value:20} → {owner or '(담당 없음 — 외주 대기)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-app-orchestrator", {"doctor": doctor, "demo": demo}))
