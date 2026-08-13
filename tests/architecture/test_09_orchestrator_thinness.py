"""규칙 7 — 오케스트레이터는 «얇다». 컴파일 경계가 여기서 무너진다.

`ardp-orchestrator` 이미지는 **컴파일되지 않은 파이썬**으로 배포된다.
자산이 파이프라인 로직이나 컴포넌트 구현을 import 하면 그 소스가 이 이미지로
따라 들어오고, 엔진을 Nuitka 로 컴파일해 감춘 의미가 사라진다.

그래서 오케스트레이터가 알아도 되는 것은 셋뿐이다.

    dagster · ardp.autoconfigure · JobRunnerPort

실행은 항상 러너를 통한다 — inprocess 든 K8s Job 이든 자산 코드는 같다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from tests.architecture.test_01_boundary import python_sources

REPO = Path(__file__).resolve().parents[2]
ORCHESTRATOR = REPO / "backend" / "ardp-app-orchestrator"
BACKEND = REPO / "backend"

#: 오케스트레이터 이미지에 들어오면 «안 되는» 것.
FORBIDDEN_PREFIXES = ("ardp.core.pipeline",)

#: 컴포넌트 목록의 출처는 `pyproject.toml` 이다. 예전에는 `component.yaml` 이었는데
#: ADR 0004 로 그 파일들이 전부 사라져 **이 집합이 빈 채로 통과하고 있었다** —
#: 즉 「오케스트레이터가 컴포넌트를 import 하지 않는다」를 아무도 검사하지 않았다.
COMPONENT_PACKAGES = {
    f"ardp.{p.parent.name.removeprefix('ardp-').replace('-', '.')}"
    for p in BACKEND.glob("ardp-*/pyproject.toml")
    #: core 는 계약이므로 누구나 의존한다. 오케스트레이터 자신도 뺀다.
    if p.parent.name not in ("ardp-core", "ardp-app-orchestrator")
}

#: 자산 하나의 본문 상한. 넘으면 로직이 새고 있다는 신호다.
MAX_ASSET_LINES = 20


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


ASSETS_DIR = ORCHESTRATOR / "src" / "ardp" / "app" / "orchestrator" / "assets"


def sources():
    yield from python_sources(ORCHESTRATOR)


def _assets_source() -> str:
    """도메인이 늘면 파일이 는다. 전부를 한 덩어리로 검사한다."""
    return "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(ASSETS_DIR.glob("*.py"))
    )


def test_orchestrator_does_not_import_pipeline_logic() -> None:
    offenders: list[str] = []
    for path in sources():
        for imported in imports_of(path):
            if imported.startswith(FORBIDDEN_PREFIXES):
                offenders.append(f"{path.relative_to(REPO)} → {imported}")
    assert not offenders, (
        "오케스트레이터가 파이프라인 로직을 import 한다 — 컴파일하지 않은 이미지로 소스가 샌다.\n"
        "자산은 JobRunnerPort 를 통해 «실행을 요청»만 한다:\n" + "\n".join(offenders)
    )


def test_the_component_list_is_not_empty() -> None:
    """**빈 집합 위에서 통과하는 검사는 통과가 아니다.**

    목록의 출처(`component.yaml`)가 사라진 뒤로 아래 검사가 오래 공회전했다.
    """
    assert COMPONENT_PACKAGES, "컴포넌트를 찾지 못했다 — 목록의 출처를 확인한다"


def test_orchestrator_does_not_import_component_implementations() -> None:
    offenders: list[str] = []
    for path in sources():
        for imported in imports_of(path):
            if any(imported.startswith(pkg) for pkg in COMPONENT_PACKAGES):
                offenders.append(f"{path.relative_to(REPO)} → {imported}")
    assert not offenders, (
        "오케스트레이터가 컴포넌트 구현을 import 한다 — 엔진의 일이다:\n" + "\n".join(offenders)
    )


def test_assets_stay_thin() -> None:
    """자산 본문이 길어지는 것이 종속의 첫 징후다.

    `@graph_asset` 은 op 를 «잇기만» 하므로 오히려 더 짧아야 한다.
    """
    tree = ast.parse(_assets_source())
    offenders = [
        f"{node.name} ({node.end_lineno - node.lineno}줄)"
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.end_lineno - node.lineno > MAX_ASSET_LINES
    ]
    assert not offenders, (
        f"자산 본문이 {MAX_ASSET_LINES}줄을 넘는다 — 로직이 새고 있다: {offenders}"
    )


def test_every_asset_declares_a_pool() -> None:
    """풀 미지정 자산은 동시성 상한 밖에서 돈다 — 단일 볼륨에서 서로를 굶긴다.

    `@graph_asset` 은 예외다. 풀은 그 안의 op 가 각자 건다.
    """
    text = _assets_source()
    decorators = re.findall(r"@dg\.asset\((.*?)\)\s*\ndef", text, re.DOTALL)
    offenders = [d.strip()[:40] for d in decorators if "pool=" not in d]
    assert not offenders, f"pool= 이 없는 자산: {offenders}"


def test_graph_assets_only_wire_ops() -> None:
    """graph_asset 본문은 op 호출의 «연결»뿐이어야 한다. 조건문·반복문이 들어오면 로직이다."""
    tree = ast.parse(_assets_source())
    offenders = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        if not any("graph_asset" in ast.dump(d) for d in node.decorator_list):
            continue
        if any(
            isinstance(inner, (ast.If, ast.For, ast.While, ast.Try))
            for inner in ast.walk(node)
        ):
            offenders.append(node.name)
    assert not offenders, (
        f"graph_asset 에 제어 흐름이 있다 — 분기는 엔진 안에서 한다: {offenders}"
    )


def test_dagster_instance_config_is_not_mixed_into_app_config() -> None:
    """dagster.yaml 은 Dagster 제품의 스키마다. 우리 설정과 섞지 않는다."""
    for path in (REPO / "config").glob("*.yaml"):
        body = path.read_text(encoding="utf-8")
        assert "run_launcher" not in body and "dagster" not in body.lower(), (
            f"{path.relative_to(REPO)} 에 Dagster 설정이 섞였다 — deploy/dagster/ 로 옮긴다"
        )


# ── Dagster 개념별 분리가 «필요한 만큼만» 되어 있는가 ────────────────
MODULE = ORCHESTRATOR / "src" / "ardp" / "app" / "orchestrator"


#: op 본문 상한. 엔진 호출 한 번이면 이 안에 들어온다.
MAX_OP_LINES = 12


def test_ops_live_only_in_the_ops_module() -> None:
    """op 가 자산 파일에 흩어지면 «자산 = 상태»라는 규칙이 흐려진다."""
    offenders = [
        str(p.relative_to(REPO))
        for p in sources()
        if p.name != "ops.py" and re.search(r"@dg\.op\b", p.read_text(encoding="utf-8"))
    ]
    assert not offenders, "@op 는 ops.py 에만 둔다:\n" + "\n".join(offenders)


def test_ops_only_invoke_the_engine() -> None:
    """op 는 «기능»이 아니라 «호출»이다.

    본문에 로직이 들어오면 그 소스가 컴파일되지 않은 오케스트레이터 이미지로 샌다.
    모든 op 는 러너를 통해 엔진에 요청하고 포인터를 돌려주는 형태여야 한다.
    """
    ops_file = MODULE / "ops.py"
    if not ops_file.exists():
        return
    tree = ast.parse(ops_file.read_text(encoding="utf-8"))

    too_long, no_invoke = [], []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        decorated = any("op" in ast.dump(d) for d in node.decorator_list)
        if not decorated:
            continue
        if node.end_lineno - node.lineno > MAX_OP_LINES:
            too_long.append(f"{node.name} ({node.end_lineno - node.lineno}줄)")
        body = ast.dump(node)
        if "_invoke" not in body and "submit" not in body:
            no_invoke.append(node.name)

    assert not too_long, f"op 본문이 {MAX_OP_LINES}줄을 넘는다 — 기능이 새고 있다: {too_long}"
    assert not no_invoke, (
        f"엔진을 호출하지 않는 op — 기능을 직접 수행하려는 것이다: {no_invoke}"
    )


def test_every_op_declares_pool_and_retry() -> None:
    """op 로 나눈 «이유»가 재시도·풀 분리라면, 둘 다 선언되어 있어야 한다."""
    ops_file = MODULE / "ops.py"
    if not ops_file.exists():
        return
    text = ops_file.read_text(encoding="utf-8")
    decorators = re.findall(r"@dg\.op\((.*?)\)\s*\ndef", text, re.DOTALL)
    offenders = [
        d.strip()[:50]
        for d in decorators
        if "pool=" not in d or "retry_policy=" not in d
    ]
    assert not offenders, f"pool= 또는 retry_policy= 가 없는 op: {offenders}"


def test_default_io_manager_is_overridden() -> None:
    """기본 fs_io_manager 는 파드가 갈리면 깨진다. 로컬에서만 되고 운영에서 터진다."""
    definitions = (MODULE / "definitions.py").read_text(encoding="utf-8")
    assert '"io_manager"' in definitions, (
        "io_manager 를 덮지 않았다 — K8sRunLauncher 에서 앞 단계의 로컬 파일을 읽지 못한다"
    )


def test_io_manager_guards_envelope_size() -> None:
    """봉투에 실제 데이터를 태우면 저장소가 둘이 되고 엔진 교체가 막힌다."""
    io_manager = (MODULE / "io_manager.py").read_text(encoding="utf-8")
    assert "MAX_ENVELOPE_BYTES" in io_manager, "봉투 크기 상한이 없다"
    assert "raise" in io_manager, "상한을 넘겨도 «조용히» 지나간다 — 시끄럽게 실패해야 한다"


def test_module_layout_is_split_by_dagster_concept() -> None:
    """개념이 파일을 «얻을 만큼» 자랐을 때만 나눈다. 빈 폴더를 만들지 않는다."""
    required = ["definitions.py", "resources.py", "io_manager.py", "jobs.py", "schedules.py"]
    missing = [f for f in required if not (MODULE / f).exists()]
    assert not missing, f"없는 파일: {missing}"
    assert (MODULE / "assets").is_dir(), "자산은 도메인별로 늘어나므로 패키지여야 한다"
