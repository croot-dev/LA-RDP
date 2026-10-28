"""규칙 7 — 오케스트레이터는 «얇다». 컴파일 경계가 여기서 무너진다.

`ardp-handler` 이미지는 **컴파일되지 않은 파이썬**으로 배포된다.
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

from tests.architecture.test_01_boundary import load, package_dir, python_sources

#: 내부를 볼 때의 지목 — `load()` 는 컴포넌트를 «배포 이름»으로 받는다.
ORCHESTRATOR_PKG = "ardp-handler"

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
ORCHESTRATOR = BACKEND / "ardp-handler"
#: 자리를 «계산하지» 않고 그 컴포넌트의 선언을 읽는다.
MODULE = package_dir(ORCHESTRATOR)

#: 오케스트레이터 이미지에 들어오면 «안 되는» 것. 셋 다 ADR 0012 로 사라졌지만
#: 이름은 남긴다 — 되살아나면 여기서 걸린다.
#: 오케스트레이터가 «남의 구현»을 끌어오는 것을 막는다. 부르는 방법은 HTTP 뿐이다.
FORBIDDEN_PREFIXES = ("governance", "packager", "connector")

#: 컴포넌트 목록의 출처는 `pyproject.toml` 이다. 예전에는 `component.yaml` 이었는데
#: 구조 축소로 그 파일들이 전부 사라져 **이 집합이 빈 채로 통과하고 있었다** —
#: 즉 「오케스트레이터가 컴포넌트를 import 하지 않는다」를 아무도 검사하지 않았다.
COMPONENT_PACKAGES = {
    f"ardp.{p.parent.name.removeprefix('ardp-').replace('-', '.')}"
    for p in BACKEND.glob("ardp-*/pyproject.toml")
    #: core 는 공용 뼈대이므로 누구나 의존한다. 오케스트레이터 자신도 뺀다.
    if p.parent.name != "ardp-handler"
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
    return [
        p for p in python_sources(ORCHESTRATOR) if not {"tests", "integration-tests"} & set(p.parts)
    ]


def wiring_sources() -> list[Path]:
    """배선 — 엔진을 아는 파일들.

    지금은 `definitions.py` 하나이고, `dagster/` 폴더로 나뉘면 그때도 여기 잡힌다
    (경로가 아니라 «import» 로 찾으므로). test_03 이 「이 목록이 새지 않는가」를
    보고, 여기서는 「그 안의 내용이 얇은가」를 본다.
    """
    return [p for p in sources() if "dagster" in imports_of(p)]


def decorated(kind: str) -> list[tuple[Path, ast.FunctionDef]]:
    """배선 안의 `@dg.<kind>` 함수 전부. 파일이 늘어도 따라간다.

    데코레이터의 «이름»을 비교한다. 덤프 문자열에서 찾으면 인자의 이름에 걸린다 —
    `job=dispatch_governance_proposal_import_job` 의 `proposal` 이 `op` 를 품는다.
    """
    found: list[tuple[Path, ast.FunctionDef]] = []
    for path in wiring_sources():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.FunctionDef):
                continue
            if any(_decorator_name(d) == kind for d in node.decorator_list):
                found.append((path, node))
    return found


def _decorator_name(decorator: ast.expr) -> str | None:
    """`@dg.op(...)` · `@dg.op` · `@op` → `op`."""
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Attribute):
        return target.attr
    return target.id if isinstance(target, ast.Name) else None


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
    순서를 정하는 것은 `stages/table.py` 의 `PIPELINE` 이고, 배선은 그것을 읽는다.
    """
    offenders = []
    for path, node in _require(decorated("op") + decorated("asset"), "배선 함수"):
        if any(
            isinstance(inner, (ast.If, ast.For, ast.While, ast.Try)) for inner in ast.walk(node)
        ):
            offenders.append(f"{path.name}:{node.name}")
    assert not offenders, f"배선 함수에 제어 흐름이 있다 — 순서는 PIPELINE 이 정한다: {offenders}"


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

    protocol = load(ORCHESTRATOR_PKG, "adapters.protocol")
    CallbackResult, ExecuteRequest = protocol.CallbackResult, protocol.ExecuteRequest

    #: 산출물 위치를 우리가 정해 넘긴다 — 재실행이 같은 자리에 쓰이게 하는 장치다.
    #: **타임아웃 스윕이 되돌려 다시 보내도 안전한 근거가 이것이다** (ADR 0015 §4).
    assert "output_uri" in {f.name for f in fields(ExecuteRequest)}, (
        "요청에 output_uri 가 없다 — 산출물 위치를 외주가 정하면 멱등이 깨진다"
    )

    #: 응답에 실려 오면 안 되는 이름들. 「데이터를 받는 필드」의 흔한 얼굴이다.
    #: 0.4 의 `JobReport` 자리를 콜백 본문이 이어받았다 — 걱정은 같다.
    payload_names = {"data", "payload", "content", "body", "records", "rows", "text", "bytes"}
    carried = sorted(payload_names & {f.name for f in fields(CallbackResult)})
    assert not carried, (
        f"콜백이 데이터를 싣는다: {carried} — 산출물은 오브젝트 스토리지에 쓰고 "
        "주소만 돌려받는다 (ADR 0012 · 0015)"
    )

    #: 계보가 「기록」이 되려면 콜백이 버전을 실어야 한다. 이것이 협상 조건이다.
    assert "component_version" in {f.name for f in fields(CallbackResult)}, (
        "component_version 이 없다 — 계보가 「기록」이 아니라 「사후 추정」이 된다"
    )

    #: **컨테이너에 우리 실행 어휘를 넘기지 않는다** (ADR 0015 §1).
    #: 이것이 들어오면 실행의 «의미»가 다시 컨테이너로 새고 있는 것이다.
    ours = {"job_id", "run_id", "component_id", "run_level", "asset_key", "status", "state"}
    leaked = sorted(ours & {f.name for f in fields(ExecuteRequest)})
    assert not leaked, (
        f"요청이 우리 실행 어휘를 나른다: {leaked} — 컨테이너는 그 낱말을 모른다. "
        "신원은 callback_url 의 경로가 진다 (ADR 0015 §2)"
    )


def test_transitions_are_carried_by_rows_not_by_return_values() -> None:
    """**전이는 DB 안에서 이어진다.** 단계가 다음 단계에 값을 넘기지 않는다.

    옛 모델에서는 `Stage.consumes → produces` 가 그 형태였다. 상태를 갖는 것이
    run 하나가 된 뒤(ADR 0016 §3)에는 **`Stage` 가 상태를 아예 안 든다** —
    순서와 담당만 있고, 「어느 상태에서 어느 상태로」는 단계마다 같기 때문이다.

    여기에 「앞 단계의 산출물」을 담는 필드가 생기면 봉투가 돌아온 것이다.
    """
    from dataclasses import fields

    table = load(ORCHESTRATOR_PKG, "stages.table")
    PIPELINE, Stage = table.PIPELINE, table.Stage

    assert PIPELINE, "파이프라인 표가 비었다"
    names = {f.name for f in fields(Stage)}

    #: 순서와 담당 — 이 표가 갖는 전부다.
    #: 단계 신원은 `(component_nm, module_nm)` 짝이고, `sequence_no` 는 표시·정렬용이다.
    #: 짝이어야 하는 이유는 `ardp-packager` 가
    #: 모듈 둘로 표에 두 번 나오기 때문이다.
    assert {"sequence_no", "component_nm", "module_nm"} <= names, (
        "단계가 순서·담당으로 정의되지 않았다"
    )

    carried = sorted({"input", "output", "result", "artifact", "payload"} & names)
    assert not carried, f"단계가 값을 들고 다닌다: {carried} — 전이는 행이 바뀌는 것이다"

    #: **상태가 표로 돌아오지 않았는가.** `consumes`/`produces` 가 다시 생기면
    #: 상태가 두 곳(run · 표)에 있게 되고, ADR 0016 이 지우려던 것이 돌아온다.
    revived = sorted({"consumes", "produces", "status"} & names)
    assert not revived, (
        f"단계표에 상태가 돌아왔다: {revived} — 상태를 갖는 것은 run 하나다 (ADR 0016 §3)"
    )


def test_the_management_ids_are_four() -> None:
    """**관리 ID 는 `job_id` · `component_id` · `module_id` · `run_id` 넷이다**
    (interface.md §1).

    `file_id` 가 축으로 돌아오면 「파일이 상태를 갖는」 두 번째 층이 같이 돌아온다.
    실제로 그렇게 됐던 적이 있다 — 옛 `pipeline_run.file_id NOT NULL` 이
    `run_level` 을 말없이 `1-file` 로 못 박았다. 대상이 무엇인지는 `input_uri`
    하나가 말하고, 읽는 법은 `run_type` 이 정한다 (schema 규칙 ①).
    """
    from dataclasses import fields

    Run = load(ORCHESTRATOR_PKG, "state").Run

    run_fields = {f.name for f in fields(Run)}
    #: run 행이 «가리키는» 것은 module_id 하나 — component 는 조인 결과다.
    assert {"job_id", "module_id", "run_id", "run_type"} <= run_fields
    for gone in ("file_id", "ordinal", "sequence_no"):
        assert gone not in run_fields, (
            f"`{gone}` 가 돌아왔다 — 대상의 신원은 input_uri 다 (schema 규칙 ①)"
        )


def test_the_run_id_is_computed_not_drawn() -> None:
    """**`run_id` 는 계산된다** (interface.md §1 · ADR 0003).

    난수면 재시도마다 산출물 자리가 달라지고, 계약 §2.2 의 「같은 `output_uri` 에
    두 번 써도 안전하다」가 깨진다 — 스윕이 되돌려 다시 보낼 때마다 스토리지에
    고아 산출물이 하나씩 쌓인다.
    """
    identity = load(ORCHESTRATOR_PKG, "identity")

    #: 재료 넷 — job_id · module_id · job_connection_id · input_uri.
    #: 전부 run 을 만들기 «전»에 정해져 있다.
    first = identity.run_id(1, 2, 7, "nas://a/x.pdf")
    assert first == identity.run_id(1, 2, 7, "nas://a/x.pdf")
    assert first != identity.run_id(1, 2, 7, "nas://a/y.pdf")
    #: 같은 컴포넌트의 «다른 모듈»은 다른 run 이다 (interface.md §2.2) —
    #: 모듈이 다르면 `module_id` 가 다르다. 이것이 `ardp-packager` 를
    #: 5번(`bundling`)과 6번(`publishing`)에 두 번 두는 근거다.
    assert first != identity.run_id(1, 5, 7, "nas://a/x.pdf")

    source = (MODULE / "stages" / "external.py").read_text(encoding="utf-8")
    assert "uuid4" not in source, "run_id 를 뽑고 있다 — 경로 멱등이 깨진다"


def test_the_component_id_is_a_component_name() -> None:
    """`component_nm` 값은 **컴포넌트 이름**이다 (interface.md §1).

    산출물 경로가 `/{job_id}/{component_id}/{run_id}/` 라, 축약 코드(`EXTR`)를
    쓰면 스토리지를 열어 보고 어느 컴포넌트가 쓴 것인지 알 수 없다.

    **kebab-case 로 통일** (`OR-202`) — 표기가 갈리면 같은 컴포넌트의 산출물이
    두 자리에 쌓인다.
    """
    table = load(ORCHESTRATOR_PKG, "stages.table")
    COMPONENT_NAMES, PIPELINE = table.COMPONENT_NAMES, table.PIPELINE

    assert PIPELINE, "파이프라인 표가 비었다 — 빈 집합 위에서 통과하는 검사다"
    assert COMPONENT_NAMES, "component_nm 목록이 비었다"
    for stage in PIPELINE:
        assert stage.component_nm in COMPONENT_NAMES, (
            f"{stage.sequence_no}번 단계의 component_nm 이 목록에 없다: {stage.component_nm}"
        )
    camel = [c for c in COMPONENT_NAMES if c != c.lower()]
    assert not camel, f"component_nm 에 camelCase 가 남았다 (OR-202): {camel}"


def test_the_pipeline_stage_is_a_pair() -> None:
    """**단계 신원은 `(component_nm, module_nm)` 짝이다.**

    `ardp-packager` 가 봉인(`bundling`)과 발행(`publishing`)으로 표에 두 번 나온다.
    `component_id` 하나로 단계를 찾으면 그 둘이 섞이고, 섞이면 수집 대기열이
    전송 대기열을 집어간다.
    """
    table = load(ORCHESTRATOR_PKG, "stages.table")
    PIPELINE, next_stage, stage_of = table.PIPELINE, table.next_stage, table.stage_of

    keys = [(s.component_nm, s.module_nm) for s in PIPELINE]
    assert len(keys) == len(set(keys)), f"짝이 겹친다 — 신원이 안 갈린다: {keys}"
    assert len({c for c, _ in keys}) < len(keys), (
        "컴포넌트가 한 번씩만 나온다 — 그러면 짝일 필요가 없다. 표가 줄었는지 확인한다"
    )

    for stage in PIPELINE:
        assert stage_of(stage.component_nm, stage.module_nm) is stage

    #: 마지막 단계만 다음이 없다. 중간이 끊기면 그 대상은 조용히 멈춘다.
    endings = [s for s in PIPELINE if next_stage(s.component_nm, s.module_nm) is None]
    assert endings == [PIPELINE[-1]], f"파이프라인이 중간에서 끊긴다: {endings}"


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
    #:
    #: **「파이썬이 없다」가 아니라 「아무것도 없다」를 본다.** DDL 은 컴포넌트
    #: 루트 `schema/ddl/` 로 나갔고(폴더 규약) 휠에는 force-include 로 실린다
    #: (ADR 0011 · 컴포넌트 pyproject 참고).
    #: **`__pycache__` 만 든 폴더도 비어 있는 것으로 친다.** 캐시가 하나
    #: 생겼다고 「파일이 있다」가 되면, 테스트를 돌린 뒤에만 초록이 된다.
    def has_source(d: Path) -> bool:
        return any(p.is_file() for p in d.rglob("*") if "__pycache__" not in p.parts)

    empty = [
        str(d.relative_to(MODULE))
        for d in MODULE.rglob("*")
        if d.is_dir() and "__pycache__" not in d.parts and not has_source(d)
    ]
    assert not empty, f"빈 패키지가 남아 있다 — 지운 자리는 지운 채로 둔다: {empty}"
