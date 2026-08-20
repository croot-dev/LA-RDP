"""규칙 7 — 오케스트레이터는 «얇다». 컴파일 경계가 여기서 무너진다.

`ardp-app-orchestrator` 이미지는 **컴파일되지 않은 파이썬**으로 배포된다.
배선이 파이프라인 로직이나 컴포넌트 구현을 import 하면 그 소스가 이 이미지로
따라 들어온다.

── 「얇다」의 대상이 바뀌었다 (2026-08-20, ADR 0012) ─────────────────
전에는 `@op`·`@asset`·`io_manager` 의 «줄 수»를 셌다. `run_id × partition` 모델을
지우면서 그 파일들이 전부 사라졌고, 그 검사들은 **빈 집합 위에서 초록**이 됐다.
이 리포에서 네 번째다.

그래서 대상을 옮긴다. 지금 오케스트레이터가 가진 것은 셋이다.

    definitions.py   배선   — 엔진을 아는 유일한 곳 (규칙 3, test_03 이 집행)
    stages/          전이   — 엔진 없이 도는 평범한 함수
    adapters/        바깥   — 컴포넌트 HTTP · Postgres

「얇다」는 이제 **셋의 «경계»가 지켜지는가**로 묻는다.

  (a) 배선은 로직을 담지 않는다 — `@op`·`@asset` 이 생기면 줄 수를 다시 센다
  (b) **단계가 다음 단계에 값을 넘기지 않는다** — 봉투 대신 포인터와 DB status
  (c) 자리마다 파일이 있다 — 없는 것을 「있는 척」 하지 않는다

(b) 가 옛 `io_manager` 검사(봉투 크기 상한)를 이어받는다. 걱정은 같다 —
**아티팩트가 오케스트레이터를 통과하면 저장소가 둘이 되고 엔진 교체가 막힌다.**
새 모델에는 봉투 자체가 없으므로, 상한을 재는 대신 **「봉투가 돌아오지 않았는가」**를
본다.

배선이 아직 없는 검사는 통과가 아니라 **skip** 으로 표시한다. 초록으로 두면
「검사했다」와 「검사할 것이 없었다」가 구분되지 않는다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from tests.architecture.test_01_boundary import python_sources

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
ORCHESTRATOR = BACKEND / "ardp-app-orchestrator"
MODULE = ORCHESTRATOR / "src" / "ardp" / "app" / "orchestrator"

#: 오케스트레이터 이미지에 들어오면 «안 되는» 것. 셋 다 ADR 0012 로 사라졌지만
#: 이름은 남긴다 — 되살아나면 여기서 걸린다.
FORBIDDEN_PREFIXES = ("ardp.core.pipeline", "ardp.core.contract", "ardp.core.domain")

#: 컴포넌트 목록의 출처는 `pyproject.toml` 이다. 예전에는 `component.yaml` 이었는데
#: ADR 0004 로 그 파일들이 전부 사라져 **이 집합이 빈 채로 통과하고 있었다** —
#: 즉 「오케스트레이터가 컴포넌트를 import 하지 않는다」를 아무도 검사하지 않았다.
COMPONENT_PACKAGES = {
    f"ardp.{p.parent.name.removeprefix('ardp-').replace('-', '.')}"
    for p in BACKEND.glob("ardp-*/pyproject.toml")
    #: core 는 공용 뼈대이므로 누구나 의존한다. 오케스트레이터 자신도 뺀다.
    if p.parent.name not in ("ardp-core", "ardp-app-orchestrator")
}

#: 자산 하나의 본문 상한. 넘으면 로직이 새고 있다는 신호다.
MAX_ASSET_LINES = 20
#: op 본문 상한. 컴포넌트 호출 한 번이면 이 안에 들어온다.
MAX_OP_LINES = 12


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


def sources() -> list[Path]:
    """오케스트레이터의 소스. 테스트는 뺀다 — 검사 대상은 배포되는 것뿐이다."""
    return [p for p in python_sources(ORCHESTRATOR) if "tests" not in p.parts]


def wiring_sources() -> list[Path]:
    """배선 — 엔진을 아는 파일들.

    지금은 `definitions.py` 하나이고, `dagster/` 폴더로 나뉘면 그때도 여기 잡힌다
    (경로가 아니라 «import» 로 찾으므로). test_03 이 「이 목록이 새지 않는가」를
    보고, 여기서는 「그 안의 내용이 얇은가」를 본다.
    """
    return [p for p in sources() if "dagster" in imports_of(p)]


def decorated(kind: str) -> list[tuple[Path, ast.FunctionDef]]:
    """배선 안의 `@dg.<kind>` 함수 전부. 파일이 늘어도 따라간다."""
    found: list[tuple[Path, ast.FunctionDef]] = []
    for path in wiring_sources():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.FunctionDef):
                continue
            if any(kind in ast.dump(d) for d in node.decorator_list):
                found.append((path, node))
    return found


def _require(items, what: str):
    """**빈 집합은 통과가 아니다.** 없으면 초록 대신 skip 을 남긴다."""
    if not items:
        pytest.skip(f"{what} 가 아직 없다 — drift O-1 (배선 미작성). 생기면 이 검사가 산다")
    return items


# ── 컴파일 경계 ──────────────────────────────────────────────────────


def test_orchestrator_does_not_import_pipeline_logic() -> None:
    offenders = [
        f"{path.relative_to(REPO)} -> {imported}"
        for path in sources()
        for imported in imports_of(path)
        if imported.startswith(FORBIDDEN_PREFIXES)
    ]
    assert not offenders, (
        "오케스트레이터가 파이프라인 로직을 import 한다 — 컴파일하지 않은 이미지로 소스가 샌다.\n"
        "단계 실행은 담당 컴포넌트의 일이고, 오케스트레이터는 «요청»만 한다:\n"
        + "\n".join(offenders)
    )


def test_the_component_list_is_not_empty() -> None:
    """**빈 집합 위에서 통과하는 검사는 통과가 아니다.**

    목록의 출처(`component.yaml`)가 사라진 뒤로 아래 검사가 오래 공회전했다.
    """
    assert COMPONENT_PACKAGES, "컴포넌트를 찾지 못했다 — 목록의 출처를 확인한다"


def test_orchestrator_does_not_import_component_implementations() -> None:
    offenders = [
        f"{path.relative_to(REPO)} -> {imported}"
        for path in sources()
        for imported in imports_of(path)
        if any(imported.startswith(pkg) for pkg in COMPONENT_PACKAGES)
    ]
    assert not offenders, (
        "오케스트레이터가 컴포넌트 구현을 import 한다 — HTTP 로만 만난다 (규칙 4):\n"
        + "\n".join(offenders)
    )


# ── (a) 배선은 로직을 담지 않는다 ────────────────────────────────────


def test_the_wiring_is_findable() -> None:
    """배선을 «import 로» 찾는다. 이 목록이 비면 아래 검사들이 전부 공회전한다."""
    assert wiring_sources(), (
        "dagster 를 import 하는 파일이 하나도 없다 — 배선이 사라졌거나 검사가 대상을 못 찾고 있다"
    )


def test_assets_stay_thin() -> None:
    """자산 본문이 길어지는 것이 종속의 첫 징후다."""
    offenders = [
        f"{path.name}:{node.name} ({node.end_lineno - node.lineno}줄)"
        for path, node in _require(decorated("asset"), "자산")
        if node.end_lineno - node.lineno > MAX_ASSET_LINES
    ]
    assert not offenders, (
        f"자산 본문이 {MAX_ASSET_LINES}줄을 넘는다 — 로직이 새고 있다: {offenders}"
    )


def test_ops_stay_thin() -> None:
    """op 는 «기능»이 아니라 «호출»이다. 본문에 로직이 들어오면 소스가 샌다."""
    offenders = [
        f"{path.name}:{node.name} ({node.end_lineno - node.lineno}줄)"
        for path, node in _require(decorated("op"), "op")
        if node.end_lineno - node.lineno > MAX_OP_LINES
    ]
    assert not offenders, f"op 본문이 {MAX_OP_LINES}줄을 넘는다 — 기능이 새고 있다: {offenders}"


def test_wiring_has_no_control_flow() -> None:
    """**분기는 배선의 일이 아니다.**

    `if` 가 배선에 생기면 「무엇을 언제 부르는가」가 표가 아니라 코드에 흩어진다.
    순서를 정하는 것은 `stages/table.py` 의 `STAGES` 이고, 배선은 그것을 읽는다.
    """
    offenders = []
    for path, node in _require(decorated("op") + decorated("asset"), "배선 함수"):
        if any(
            isinstance(inner, (ast.If, ast.For, ast.While, ast.Try)) for inner in ast.walk(node)
        ):
            offenders.append(f"{path.name}:{node.name}")
    assert not offenders, f"배선 함수에 제어 흐름이 있다 — 순서는 STAGES 가 정한다: {offenders}"


def test_every_wired_unit_declares_a_pool() -> None:
    """풀 미지정 단위는 동시성 상한 «밖에서» 돈다 — 단일 볼륨에서 서로를 굶긴다."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in _require(wiring_sources(), "배선"))
    decorators = re.findall(r"@dg\.(?:op|asset)\((.*?)\)\s*\ndef", text, re.DOTALL)
    _require(decorators, "인자 있는 @op·@asset")
    offenders = [d.strip()[:50] for d in decorators if "pool=" not in d]
    assert not offenders, f"pool= 이 없는 단위: {offenders}"


# ── (b) 단계가 다음 단계에 값을 넘기지 않는다 ────────────────────────


def test_the_component_protocol_carries_pointers_not_payloads() -> None:
    """옛 `io_manager` 의 「봉투 크기 상한」을 이어받는 검사다.

    걱정은 같다 — **아티팩트가 오케스트레이터를 통과하면 저장소가 둘이 되고
    엔진 교체가 막힌다.** 새 모델에는 봉투가 아예 없으므로 상한을 재는 대신
    **「봉투가 돌아오지 않았는가」**를 본다 (CLAUDE.md §3 「응답에 데이터를 싣지 않는다」).

    산출물의 자리는 «우리가» 정해 넘긴 `output_uri` 하나다.
    """
    from dataclasses import fields

    from ardp.app.orchestrator.adapters.protocol import JobReport, JobSubmission

    #: 산출물 위치를 우리가 정해 넘긴다 — 중복 제출이 같은 자리에 쓰이게 하는 장치다.
    assert "output_uri" in {f.name for f in fields(JobSubmission)}, (
        "제출에 output_uri 가 없다 — 산출물 위치를 외주가 정하면 멱등이 깨진다"
    )

    #: 응답에 실려 오면 안 되는 이름들. 「데이터를 받는 필드」의 흔한 얼굴이다.
    payload_names = {"data", "payload", "content", "body", "records", "rows", "text", "bytes"}
    carried = sorted(payload_names & {f.name for f in fields(JobReport)})
    assert not carried, (
        f"응답이 데이터를 싣는다: {carried} — 산출물은 오브젝트 스토리지에 쓰고 "
        "주소만 돌려받는다 (ADR 0012)"
    )

    #: 계보가 「기록」이 되려면 응답이 버전을 실어야 한다. 이것이 협상 조건이다.
    assert "component_version" in {f.name for f in fields(JobReport)}, (
        "component_version 이 없다 — 계보가 「기록」이 아니라 「사후 추정」이 된다"
    )


def test_transitions_are_carried_by_status_not_by_return_values() -> None:
    """**전이는 DB status 로만 이어진다.** 단계가 다음 단계에 값을 넘기지 않는다.

    `Stage` 가 `consumes → produces` 로 상태만 말하는 것이 그 형태다. 여기에
    「앞 단계의 산출물」을 담는 필드가 생기면 봉투가 돌아온 것이다.
    """
    from dataclasses import fields

    from ardp.app.orchestrator.stages.table import STAGES, Stage

    assert STAGES, "전이표가 비었다"
    names = {f.name for f in fields(Stage)}
    assert {"consumes", "produces"} <= names, "단계가 상태 전이로 정의되지 않았다"
    carried = sorted({"input", "output", "result", "artifact", "payload"} & names)
    assert not carried, f"단계가 값을 들고 다닌다: {carried} — 전이는 status 컬럼이 바뀌는 것이다"


# ── (c) 자리마다 파일이 있다 ─────────────────────────────────────────


def test_module_layout_matches_the_three_responsibilities() -> None:
    """개념이 파일을 «얻을 만큼» 자랐을 때만 나눈다. **빈 폴더를 만들지 않는다.**

    옛 목록(`resources.py`·`io_manager.py`·`jobs.py`·`schedules.py`·`assets/`)은
    ADR 0012 로 전부 사라졌다. 지금 있어야 하는 것은 셋이다.
    """
    required = [
        "definitions.py",  # 배선 — 엔진을 아는 유일한 곳
        "state.py",  # 상태·엔티티 — 오케스트레이터가 소유하는 테이블의 파이썬 모양
        "stages/table.py",  # 전이표 — 순서를 정하는 곳
        "stages/runner.py",  # 전이 실행 — 엔진 없이 도는 함수
        "adapters/protocol.py",  # 컴포넌트와의 요청·응답
        "adapters/component.py",  # HTTP 어댑터
        "adapters/transitions.py",  # Postgres 어댑터
    ]
    missing = [f for f in required if not (MODULE / f).exists()]
    assert not missing, f"없는 파일: {missing}"

    #: 지운 것이 «빈 채로» 남아 있지 않은지. 빈 폴더는 「있는데 안 돈다」로 읽힌다.
    empty = [
        str(d.relative_to(MODULE))
        for d in MODULE.rglob("*")
        if d.is_dir() and d.name != "__pycache__" and not any(d.glob("*.py"))
    ]
    assert not empty, f"빈 패키지가 남아 있다 — 지운 자리는 지운 채로 둔다: {empty}"
