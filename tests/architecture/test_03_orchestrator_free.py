"""규칙 3 — ardp-app-orchestrator 를 지워도 파이프라인이 돈다.

**이 리포에서 가장 중요한 테스트다.** 워크플로우 엔진 종속은 말이 아니라
이 검사로만 막힌다. 두 겹으로 확인한다.

  (a) 엔진 import 가 ardp-app-orchestrator 밖에 있으면 실패
  (b) 오케스트레이터 «안»에서도 엔진을 아는 곳이 `definitions.py` 하나여야 한다

── (b) 가 규칙 3 의 실체가 된 이유 (2026-08-20) ────────────────────
전에는 「엔진이 설치조차 안 된 인터프리터에서 `ardp.core.pipeline` 이 서는가」를
물었다. ADR 0012 로 그 모듈이 사라졌다 — 파이프라인을 관장하는 것은 core 가
아니라 오케스트레이터다.

그래서 질문을 옮긴다. **전이 로직은 `stages/` 와 `adapters/` 의 평범한 함수에
있고, 엔진을 아는 것은 배선뿐이다.** 배선을 걷어내도 그 함수들은 그대로 돈다 —
「엔진 없이 선다」의 실제 모습이 그것이다.

`dagster` 를 import 하는 곳이 «한 파일로 보이는 것»이 이 규칙의 눈에 보이는 형태다.
그 파일이 늘어나면 (`dagster/` 폴더가 되면) 이 테스트의 목록도 같이 늘린다 —
**늘리는 것은 되지만, 그 목록 밖에서 import 하는 것은 안 된다.**
"""

from __future__ import annotations

from pathlib import Path

from tests.architecture.test_01_boundary import load, python_sources, top_level_imports

#: 내부를 볼 때의 지목 — `load()` 는 컴포넌트를 «배포 이름»으로 받는다.
ORCHESTRATOR_PKG = "ardp-app-orchestrator"

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
ORCHESTRATOR = BACKEND / "ardp-app-orchestrator"
#: `dagster_pipes` 도 포함한다 — 의존성이 없는 작은 패키지라도 «출력 계약»이 묶인다.
#: 근거: docs/adr/0003-dagster-pipes.md
ENGINES = {
    "dagster",
    "dagster_graphql",
    "dagster_pipes",
    "dagster_k8s",
    "airflow",
    "prefect",
    "argo_workflows",
}

#: 오케스트레이터 «안»에서 엔진을 알아도 되는 파일. 여기 없는 곳에서
#: `import dagster` 가 보이면 배선이 새고 있는 것이다.
#:
#: 지금은 진입점 하나다. `dagster/` 폴더로 나뉘면 이 목록을 늘린다 —
#: 늘리는 것은 결정이고, 늘리지 «않은» 채로 새는 것이 사고다.
WIRING = {"definitions.py"}


def test_engine_imports_are_confined_to_the_orchestrator_module() -> None:
    offenders = [
        f"{p.relative_to(REPO)} → {sorted(top_level_imports(p) & ENGINES)}"
        for p in python_sources(BACKEND)
        if ORCHESTRATOR not in p.parents and (top_level_imports(p) & ENGINES)
    ]
    assert not offenders, "워크플로우 엔진은 ardp-app-orchestrator 안에서만 쓴다:\n" + "\n".join(
        offenders
    )


def test_the_engine_is_known_only_by_the_wiring() -> None:
    """**전이 로직은 엔진을 모른다.** 배선만 안다.

    `stages/` 와 `adapters/` 에 `import dagster` 가 들어오는 순간, 그 함수를
    부르려면 엔진이 있어야 한다 — 그때 규칙 3 은 문장으로만 남는다.
    """
    sources = [q for q in python_sources(ORCHESTRATOR) if "tests" not in q.parts]
    assert sources, "오케스트레이터에 소스가 없다 — 빈 집합 위에서 통과하는 검사다"

    offenders = [
        f"{q.relative_to(REPO)} -> {sorted(top_level_imports(q) & ENGINES)}"
        for q in sources
        if q.name not in WIRING and (top_level_imports(q) & ENGINES)
    ]
    assert not offenders, (
        f"엔진을 아는 곳은 {sorted(WIRING)} 뿐이어야 한다 — 전이 로직이 엔진에 묶였다:\n"
        + "\n".join(offenders)
    )


def test_the_transition_logic_is_not_empty() -> None:
    """**빈 집합 위에서 통과하는 검사는 통과가 아니다.**

    위 검사는 `stages/` 가 통째로 비어도 초록이다. 그래서 「무엇이 엔진 없이
    도는가」를 여기서 같이 못 박는다.
    """
    external = load(ORCHESTRATOR_PKG, "stages.external")
    open_next, run_submit, run_sweep = external.open_next, external.run_submit, external.run_sweep
    run_stage = load(ORCHESTRATOR_PKG, "stages.runner").run_stage
    table = load(ORCHESTRATOR_PKG, "stages.table")
    PIPELINE, next_stage = table.PIPELINE, table.next_stage

    #: 엔진 없이 부를 수 있어야 하는 셋 — 보내기 · 잇기 · 만료 회수.
    assert callable(run_stage)
    assert callable(run_submit) and callable(open_next) and callable(run_sweep)

    assert PIPELINE, "파이프라인 표가 비었다"

    #: **사슬이 이어진다.** 마지막을 뺀 모든 단계에 다음이 있어야 한다 —
    #: 중간이 끊기면 그 지점의 대상은 조용히 멈춘다.
    #: 단계 신원은 `(component_nm, module_nm)` 짝이다.
    for stage in PIPELINE[:-1]:
        assert next_stage(stage.component_nm, stage.module_nm) is not None, (
            f"사슬이 끊겼다: {stage.component_nm}/{stage.module_nm} 다음이 없다"
        )
    last = PIPELINE[-1]
    assert next_stage(last.component_nm, last.module_nm) is None, (
        "마지막 단계에 다음이 있다 — 파이프라인의 끝은 목적지 전송이다"
    )

    #: **담당이 없는 단계를 감추지 않는다.**
    #: 빈 값은 「아직 없다」이고, 그것은 「깨졌다」와 다른 사건이다.
    assert all(s.component_nm and s.module_nm for s in PIPELINE), "담당이나 모듈이 빈 단계가 있다"
