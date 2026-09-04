"""엔진 없이 서는가 — 루트 아키텍처 검사에서 «이사 온» 행동 검사들

원래 `tests/architecture/test_03` · `test_09` 에 있었다. 이 컴포넌트의 import
패키지명이 `src` 가 되면서(2026-09-04, pyproject 참고) 루트 검사용 .venv 에는
설치되지 않으므로, **import 가 필요한 검사는 컴포넌트 자기 테스트로 온다.**
파일만 읽는 검사(배선 두께 · 엔진 import 경계)는 루트에 남아 있다.
"""

from __future__ import annotations

import sys
from dataclasses import fields
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

SRC = Path(__file__).resolve().parents[2] / "src"


def test_the_transition_logic_is_not_empty() -> None:
    """**빈 집합 위에서 통과하는 검사는 통과가 아니다.** (test_03 에서 이사)

    루트의 엔진 경계 검사는 `stages/` 가 통째로 비어도 초록이다. 그래서
    「무엇이 엔진 없이 도는가」를 여기서 같이 못 박는다.
    """
    from src.stages.external import open_next, run_submit, run_sweep
    from src.stages.runner import run_stage
    from src.stages.table import PIPELINE, next_stage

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
    assert all(s.component_nm and s.module_nm for s in PIPELINE), "담당이나 모듈이 빈 단계가 있다"


def test_the_component_protocol_carries_pointers_not_payloads() -> None:
    """옛 `io_manager` 의 「봉투 크기 상한」을 이어받는 검사다. (test_09 에서 이사)

    걱정은 같다 — **아티팩트가 오케스트레이터를 통과하면 저장소가 둘이 되고
    엔진 교체가 막힌다.** 새 모델에는 봉투가 아예 없으므로 상한을 재는 대신
    **「봉투가 돌아오지 않았는가」**를 본다 (CLAUDE.md §3 「응답에 데이터를 싣지 않는다」).

    산출물의 자리는 «우리가» 정해 넘긴 `output_uri` 하나다.
    """
    from src.adapters.protocol import CallbackResult, ExecuteRequest

    #: 산출물 위치를 우리가 정해 넘긴다 — 재실행이 같은 자리에 쓰이게 하는 장치다.
    #: **타임아웃 스윕이 되돌려 다시 보내도 안전한 근거가 이것이다** (ADR 0015 §4).
    assert "output_uri" in {f.name for f in fields(ExecuteRequest)}, (
        "요청에 output_uri 가 없다 — 산출물 위치를 외주가 정하면 멱등이 깨진다"
    )

    #: 응답에 실려 오면 안 되는 이름들. 「데이터를 받는 필드」의 흔한 얼굴이다.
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
    ours = {"job_id", "run_id", "component_id", "run_level", "asset_key", "status", "state"}
    leaked = sorted(ours & {f.name for f in fields(ExecuteRequest)})
    assert not leaked, (
        f"요청이 우리 실행 어휘를 나른다: {leaked} — 컨테이너는 그 낱말을 모른다. "
        "신원은 callback_url 의 경로가 진다 (ADR 0015 §2)"
    )


def test_transitions_are_carried_by_rows_not_by_return_values() -> None:
    """**전이는 DB 안에서 이어진다.** 단계가 다음 단계에 값을 넘기지 않는다.
    (test_09 에서 이사)

    옛 모델에서는 `Stage.consumes → produces` 가 그 형태였다. 상태를 갖는 것이
    run 하나가 된 뒤(ADR 0016 §3)에는 **`Stage` 가 상태를 아예 안 든다.**
    """
    from src.stages.table import PIPELINE, Stage

    assert PIPELINE, "파이프라인 표가 비었다"
    names = {f.name for f in fields(Stage)}

    #: 순서와 담당 — 이 표가 갖는 전부다.
    assert {"sequence_no", "component_nm", "module_nm"} <= names, (
        "단계가 순서·담당으로 정의되지 않았다"
    )

    carried = sorted({"input", "output", "result", "artifact", "payload"} & names)
    assert not carried, f"단계가 값을 들고 다닌다: {carried} — 전이는 행이 바뀌는 것이다"

    revived = sorted({"consumes", "produces", "status"} & names)
    assert not revived, (
        f"단계표에 상태가 돌아왔다: {revived} — 상태를 갖는 것은 run 하나다 (ADR 0016 §3)"
    )


def test_the_management_ids_are_four() -> None:
    """**관리 ID 는 `job_id` · `component_id` · `module_id` · `run_id` 넷이다**
    (interface.md §1 · test_09 에서 이사).
    """
    from src.state import Run

    run_fields = {f.name for f in fields(Run)}
    #: run 행이 «가리키는» 것은 module_id 하나 — component 는 조인 결과다.
    assert {"job_id", "module_id", "run_id", "run_type"} <= run_fields
    for gone in ("file_id", "ordinal", "sequence_no"):
        assert gone not in run_fields, (
            f"`{gone}` 가 돌아왔다 — 대상의 신원은 input_uri 다 (schema 규칙 ①)"
        )


def test_the_run_id_is_computed_not_drawn() -> None:
    """**`run_id` 는 계산된다** (interface.md §1 · ADR 0003 · test_09 에서 이사).

    난수면 재시도마다 산출물 자리가 달라지고, 「같은 `output_uri` 에 두 번 써도
    안전하다」가 깨진다.

    (이사하면서 고침 — 원본은 `run_id` 를 3인자로 불렀는데, `job_connection_id`
    가 재료에 들어간 뒤로 4인자다.)
    """
    from src import identity

    #: 재료 넷 — job_id · module_id · job_connection_id · input_uri.
    first = identity.run_id(1, 2, 7, "nas://a/x.pdf")
    assert first == identity.run_id(1, 2, 7, "nas://a/x.pdf")
    assert first != identity.run_id(1, 2, 7, "nas://a/y.pdf")
    #: 같은 컴포넌트의 «다른 모듈»은 다른 run 이다 (interface.md §2.2).
    assert first != identity.run_id(1, 5, 7, "nas://a/x.pdf")

    source = (SRC / "stages" / "external.py").read_text(encoding="utf-8")
    assert "uuid4" not in source, "run_id 를 뽑고 있다 — 경로 멱등이 깨진다"


def test_the_component_id_is_a_component_name() -> None:
    """`component_nm` 값은 **컴포넌트 이름**이다 (interface.md §1 · test_09 에서 이사).

    산출물 경로가 `/{job_id}/{component_id}/{run_id}/` 라, 축약 코드(`EXTR`)를
    쓰면 스토리지를 열어 보고 어느 컴포넌트가 쓴 것인지 알 수 없다.
    """
    from src.stages.table import COMPONENT_NAMES, PIPELINE

    assert PIPELINE, "파이프라인 표가 비었다 — 빈 집합 위에서 통과하는 검사다"
    assert COMPONENT_NAMES, "component_nm 목록이 비었다"
    for stage in PIPELINE:
        assert stage.component_nm in COMPONENT_NAMES, (
            f"{stage.sequence_no}번 단계의 component_nm 이 목록에 없다: {stage.component_nm}"
        )
    camel = [c for c in COMPONENT_NAMES if c != c.lower()]
    assert not camel, f"component_nm 에 camelCase 가 남았다 (OR-202): {camel}"


def test_the_pipeline_stage_is_a_pair() -> None:
    """**단계 신원은 `(component_nm, module_nm)` 짝이다.** (test_09 에서 이사)

    `ardp-connector` 가 수집(`main`)과 목적지 전송(`deliver`)으로 표에 두 번 나온다.
    `component_id` 하나로 단계를 찾으면 그 둘이 섞인다.
    """
    from src.stages.table import PIPELINE, next_stage, stage_of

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
