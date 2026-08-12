"""규칙 3 — ardp-app-orchestrator 를 지워도 파이프라인이 돈다.

**이 리포에서 가장 중요한 테스트다.** 워크플로우 엔진 종속은 말이 아니라
이 검사로만 막힌다. 두 겹으로 확인한다.

  (a) 정적: 엔진 import 가 ardp-app-orchestrator 밖에 있으면 실패
  (b) 동적: 그 모듈을 뺀 사본에서 `ardp run` 이 끝까지 도는지
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.architecture.test_01_boundary import top_level_imports

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
ORCHESTRATOR = BACKEND / "ardp-app-orchestrator"
#: `dagster_pipes` 도 포함한다 — 의존성이 없는 작은 패키지라도 «출력 계약»이 묶인다.
#: 근거: docs/adr/0003-dagster-pipes.md
ENGINES = {
    "dagster", "dagster_graphql", "dagster_pipes", "dagster_k8s",
    "airflow", "prefect", "argo_workflows",
}


def test_engine_imports_are_confined_to_the_orchestrator_module() -> None:
    offenders = [
        f"{p.relative_to(REPO)} → {sorted(top_level_imports(p) & ENGINES)}"
        for p in BACKEND.rglob("*.py")
        if ORCHESTRATOR not in p.parents and (top_level_imports(p) & ENGINES)
    ]
    assert not offenders, (
        "워크플로우 엔진은 ardp-app-orchestrator 안에서만 쓴다:\n" + "\n".join(offenders)
    )


def test_pipeline_runs_without_the_orchestrator() -> None:
    # 스캐폴드 시절의 «CLI 미설치» 가드는 제거했다. 파이프라인이 구현된 지금부터
    # 이 테스트가 워크플로우 엔진 종속을 막는 실제 벽이다.
    assert importlib.util.find_spec("ardp.app.cli") is not None, "ardp-app-cli 가 설치되지 않았다"

    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "ardp"
        shutil.copytree(
            REPO,
            clone,
            ignore=shutil.ignore_patterns(".git", "node_modules", ".venv", ".ardp", "__pycache__"),
        )
        shutil.rmtree(clone / "backend" / "ardp-app-orchestrator")

        env = {**os.environ, "ARDP_PROFILE": "local"}
        proc = subprocess.run(
            [sys.executable, "-m", "ardp.app.cli.main", "run"],
            cwd=clone,
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
        )
    assert proc.returncode == 0, (
        "orchestrator 를 제거하니 파이프라인이 멈췄다 — 로직이 엔진 안으로 새어 나갔다.\n"
        f"{proc.stdout}\n{proc.stderr}"
    )
    assert "datapack=" in proc.stdout, "파이프라인이 끝까지 가지 않았다 — 팩이 나오지 않았다"
