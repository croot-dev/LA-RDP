"""규칙 3 — ardp-app-orchestrator 를 지워도 파이프라인이 돈다.

**이 리포에서 가장 중요한 테스트다.** 워크플로우 엔진 종속은 말이 아니라
이 검사로만 막힌다. 두 겹으로 확인한다.

  (a) 정적: 엔진 import 가 ardp-app-orchestrator 밖에 있으면 실패
  (b) 동적: 엔진이 «설치조차 안 된» 인터프리터에서 파이프라인이 서는지

── (b) 가 «끝까지 한 번 돌리기»가 아닌 이유 ────────────────────────
ADR 0004 이전에는 `ardp-app-cli` 를 서브프로세스로 띄워 팩이 나오는 것까지
봤다. 그 모듈이 사라졌고 대체 진입점(`ardp-engine`)은 아직 없다 —
ADR 0004 의 「규칙 3 이 비는 문제」가 그것이고, 별도 ADR 로 정리한다.

그동안 비워 두지 않는다. import 는 «가장 흔한 종속 경로»다. core 가
엔진 심볼을 타입힌트나 데코레이터로 슬쩍 끌어 쓰면 여기서 걸린다.
진입점이 생기면 이 테스트에 끝까지 돌리는 겹을 «되돌린다», 지우지 않는다.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tests.architecture.test_01_boundary import python_sources, top_level_imports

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

#: 엔진을 «없는 것으로» 만든 뒤 파이프라인 표면을 세워 본다.
#: 조립된 컨텍스트는 필요 없다 — 여기서 묻는 것은 「엔진 없이 서는가」뿐이다.
PROBE = """
import sys

BLOCKED = %r


class _Missing:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError(name + " 은 이 프로세스에 없는 것으로 친다")
        return None


sys.meta_path.insert(0, _Missing())

from ardp.core.contract.step import StepName
from ardp.core.pipeline import STEP_INPUTS, execute, new_run_id, run

steps = list(StepName.sequence())
assert steps, "단계 목록이 비었다"
assert all(step in STEP_INPUTS for step in steps), "입력 표에 빠진 단계가 있다"
assert new_run_id().startswith("run-")
assert callable(run) and callable(execute)
print("steps=%%d" %% len(steps))
""" % (sorted(ENGINES),)


def test_engine_imports_are_confined_to_the_orchestrator_module() -> None:
    offenders = [
        f"{p.relative_to(REPO)} → {sorted(top_level_imports(p) & ENGINES)}"
        for p in python_sources(BACKEND)
        if ORCHESTRATOR not in p.parents and (top_level_imports(p) & ENGINES)
    ]
    assert not offenders, "워크플로우 엔진은 ardp-app-orchestrator 안에서만 쓴다:\n" + "\n".join(
        offenders
    )


def test_pipeline_stands_up_without_any_engine_installed() -> None:
    proc = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, (
        "엔진을 뺀 인터프리터에서 파이프라인이 서지 않는다 — "
        "로직이 엔진 안으로 새어 나갔다.\n"
        f"{proc.stdout}\n{proc.stderr}"
    )
    assert "steps=" in proc.stdout, f"probe 가 끝까지 가지 않았다:\n{proc.stdout}\n{proc.stderr}"
