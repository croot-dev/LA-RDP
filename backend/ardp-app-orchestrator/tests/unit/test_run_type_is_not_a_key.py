"""`run_type` 은 «축»이지만 key 가 아니다

`contracts/interface.md` §1:

> `run_type = (1-file, n-file, api, block, section, chunk..) 등 다양한 값을 가질 수 있다.`
> 값을 **늘리는 방법은 `ardp.orc_run_type` 에 INSERT**

「축이다」와 「key 다」는 다른 말이다. 여기서 넷을 못 박는다.

1. **모르는 값에 안 죽음.** enum 이던 시절 미등록 값 1개에 파싱이 터져
   프로세스가 섰다. 값이 계속 느는 컬럼이므로 그 사고는 재발한다
2. **신원 재료가 아님.** `run_id` 는 `run_type` 을 안 씀 — 쓰면 묶는 규칙을
   바꿀 때마다 산출물 위치가 달라져 「두 번 써도 안전」이 깨진다
3. **그래도 NOT NULL 이고 기본값이 없다.** 안 적고 넘어갈 수 없어야 축이다
4. **그래도 인덱스가 있다.** 그것으로 물어볼 수 있어야 축이다
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import identity  # noqa: E402
from src.adapters.transitions import RUN_FIELDS, to_run  # noqa: E402
from src.state import RunType  # noqa: E402


def _row(**over) -> dict:
    base = {
        "run_id": "018f-run",
        "attempt_seq": 1,
        "job_id": 12,
        "module_id": 3,
        "status": "REQUESTED",
        "run_type": RunType.ONE_FILE,
        "input_uri": "s3://ardp/job/12/3/x/a.pdf",
        "output_uri": None,
        "status_msg": None,
        "component_id": 5,
        "component_nm": "ardp-extractor",
        "module_nm": "main",
        "requested_at": datetime(2026, 8, 26, 9, 0),
        "created_at": datetime(2026, 8, 26, 8, 59),
        "completed_at": None,
    }
    return base | over


def test_an_unknown_run_type_does_not_kill_us() -> None:
    """계약에 「등 다양한 값」이라고 적힌 컬럼이므로 미등록 값이 정상 입력.

    여기서 터지면 새 묶음 방식을 도입하는 날 오케스트레이터 전체가 선다.
    """
    run = to_run(_row(run_type="page-range"))
    assert run.run_type == "page-range"


def test_every_documented_run_type_round_trips() -> None:
    """§1 이 예시로 든 값 5개가 그대로 들어갔다 나옴."""
    assert RunType.KNOWN, "지금 쓰는 값 목록이 비었다 — 검사가 공회전한다"
    for value in RunType.KNOWN:
        assert to_run(_row(run_type=value)).run_type == value


def test_run_type_is_not_a_field_of_the_identity() -> None:
    """`run_id` 재료에 `run_type` 이 없음.

    쓰면 「1-file 로 돌리다 n-file 로 바꾼다」가 곧 산출물 위치 변경이 되고,
    재시도가 같은 자리에 쓰지 못한다.
    """
    one = identity.run_id(12, 3, 7, "/a/x.pdf")
    #: 묶음 방식을 바꿔도 신원은 그대로 — `run_id()` 가 애초에 안 받는다.
    assert one == identity.run_id(12, 3, 7, "/a/x.pdf")
    assert "run_type" not in identity.run_id.__code__.co_varnames


def test_the_module_is_a_field_of_the_identity() -> None:
    """반대로 `module_id` 는 재료. 같은 대상이라도 다른 모듈이면 다른 run."""
    main = identity.run_id(12, 3, 7, "/a/x.pdf")
    other = identity.run_id(12, 4, 7, "/a/x.pdf")
    assert main != other


def test_the_target_is_a_field_of_the_identity() -> None:
    """`input_uri` 도 재료 — 「어느 대상인가」가 신원에 들어 있다.

    옛 모델은 원장 순번(`ordinal`)을 재료로 썼다 — 순번은 원장이 바뀌면 밀리고,
    밀리면 같은 파일의 산출물 자리가 달라졌다. 주소는 안 밀린다.
    """
    a = identity.run_id(12, 3, 7, "/a/x.pdf")
    b = identity.run_id(12, 3, 7, "/a/y.pdf")
    assert a != b
    assert "input_uri" in identity.run_id.__code__.co_varnames


def test_the_connection_is_a_field_of_the_identity() -> None:
    """`job_connection_id` 도 재료 — 「어디에서 가져오나」가 신원에 들어 있다.

    커넥터 단계의 `input_uri` 는 원천 «경로»다. 커넥션이 재료에 없으면 서로 다른
    서버의 같은 경로가 같은 `run_id` 가 되고, `ON CONFLICT DO NOTHING` 이 파일
    하나를 조용히 버린다. 실패도 로그도 없이 사라지는 종류의 사고다.
    """
    one = identity.run_id(12, 3, 7, "/upload/report.pdf")
    other = identity.run_id(12, 3, 8, "/upload/report.pdf")
    assert one != other
    assert "job_connection_id" in identity.run_id.__code__.co_varnames


def test_no_connection_is_a_stable_value() -> None:
    """커넥션이 없는 단계(extractor 이후)도 값이 흔들리지 않는다.

    `None` 을 0 으로 접어 식을 하나로 유지한다. 단계마다 다른 식을 쓰면 나중에
    값만 보고는 어느 식이 쓰였는지 알 수 없다.
    """
    assert identity.run_id(12, 4, None, "s3://ardp/job/12/") == identity.run_id(
        12, 4, 0, "s3://ardp/job/12/"
    )


def test_the_table_carries_both_columns() -> None:
    """읽는 컬럼 목록에 `module_id` 와 `run_type` 이 둘 다 있음.

    빠지면 실행 요청이 어느 모듈로 갈지 모르고(`module_id`),
    계보에 「무엇을 묶었나」가 안 남는다(`run_type`).
    """
    assert "module_id" in RUN_FIELDS
    assert "run_type" in RUN_FIELDS


# ── 핵심 축 넷이 DDL 에 «있는» 모양 ─────────────────────────────────

SCHEMA = Path(__file__).resolve().parents[2] / "schema" / "ddl"


def _ddl() -> str:
    """schema/*.sql 전체를 잇는다.

    ⚠️ 아래 검사들의 테이블 이름은 **rename 전** 이름이다 — 001~005 는 이미
    적용된 파일이라 옛 이름으로 만들고, 최종 이름(`orc_` 프리픽스)은 006 이
    붙인다. 그 rename 은 `test_orc_prefix.py` 가 지킨다.
    """
    files = sorted(SCHEMA.glob("*.sql"))
    assert files, "DDL 이 하나도 없다 — 빈 집합 위에서 통과하는 검사다"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_the_four_axes_are_not_nullable() -> None:
    """핵심 축 넷은 전부 `NOT NULL` — 축이 빈 행은 「무엇인지 모르는 작업」이다."""
    ddl = _ddl()
    run_block = _run_block(ddl)
    for axis in ("run_id", "job_id", "module_id", "run_type"):
        assert re.search(rf"^    {axis}\s+\S+\s+NOT NULL", run_block, re.MULTILINE), (
            f"축인데 NULL 을 허용한다: {axis}"
        )
    #: 신원은 (run_id, attempt_seq) — 시도가 행이라 PK 가 둘이다.
    assert "PRIMARY KEY (run_id, attempt_seq)" in run_block, (
        "PK 가 (run_id, attempt_seq) 가 아니다 — 재시도가 새 행이라는 결정이 무너졌다"
    )


def test_one_open_attempt_per_run() -> None:
    """「한 run 에 열린 시도는 최대 하나」 — 부분 유니크가 지킨다.

    없으면 같은 일이 두 번 나가고, 콜백 하나가 어느 쪽 것인지 알 수 없다.
    """
    assert re.search(r"run_one_open_attempt_idx\s+ON ardp\.run \(run_id\)", _ddl()), (
        "부분 유니크 인덱스가 없다 — 열린 시도 둘을 막을 것이 없다"
    )


def test_run_type_has_no_default() -> None:
    """`run_type` 에 기본값이 없다 — 「무엇을 묶었나」를 안 적고 넘어갈 수 없다.

    기본값을 주면 그 값이 조용히 사실이 아니게 된다. `1-file` 로 깔아 두면
    `n-file` 묶음이 `1-file` 로 기록되고, 계보를 봐도 그것을 알 수 없다.
    """
    line = re.search(r"^    run_type\s+text\s+NOT NULL.*$", _run_block(_ddl()), re.MULTILINE)
    assert line, "run_type 컬럼 선언을 못 찾았다"
    assert "DEFAULT" not in line.group(0), (
        f"run_type 에 기본값이 있다 — 안 적고 넘어갈 수 있게 된다: {line.group(0).strip()}"
    )


def test_run_type_is_never_part_of_an_identity() -> None:
    """`run_type` 이 **신원**에 안 들어간다 (interface.md §1).

    막는 것과 두는 것을 가른다.

    - **신원(금지)** — `run` 의 PK · UNIQUE. 넣으면 묶는 규칙을 바꾸는
      순간 기존 run 의 신원과 산출물 자리가 전부 달라진다
    - **유효성(허용)** — 카탈로그(`ardp.orc_run_type`)로 가는 FK. 오타를 막을 뿐
      run 을 «가리키지» 않는다
    """
    body = _run_block(_ddl())
    for kind in ("PRIMARY KEY", "UNIQUE"):
        offenders = [
            m.group(0).strip()
            for m in re.finditer(rf"^.*{kind}.*$", body, re.MULTILINE)
            if "run_type" in m.group(0)
        ]
        assert not offenders, f"run_type 이 신원({kind})에 쓰였다: {offenders}"

    #: `run_id` 재료도 아니다 — `identity.run_id()` 가 애초에 안 받는다.
    assert "run_type" not in identity.run_id.__code__.co_varnames


def test_the_axis_catalogs_exist() -> None:
    """**축이면 ERD 에 보여야 한다** — `component` · `run_type` 이 테이블로 있다.

    파이썬 상수는 다른 컴포넌트를 만드는 쪽이 못 읽는다 (대전제: API 로만 결합).
    허용 값이 «행»으로 보여야 「어떤 값이 오는가」에 답할 수 있다.
    """
    ddl = _ddl()
    for table in ("ardp.component", "ardp.component_module", "ardp.run_type"):
        assert f"CREATE TABLE IF NOT EXISTS {table} (" in ddl, f"카탈로그가 없다: {table}"

    #: **빈 카탈로그는 카탈로그가 아니다.** 씨앗 값이 같이 실려야 한다.
    for table in ("ardp.component", "ardp.run_type"):
        assert f"INSERT INTO {table} (" in ddl, f"카탈로그가 비어 있다: {table}"

    #: 그리고 그 FK 가 실제로 걸려 있어야 오타가 막힌다.
    assert "REFERENCES ardp.component(component_id)" in ddl
    assert "REFERENCES ardp.component_module(module_id)" in ddl
    assert "REFERENCES ardp.run_type(run_type)" in ddl


def test_the_catalog_covers_the_pipeline() -> None:
    """코드의 `PIPELINE` 이 쓰는 값이 전부 카탈로그에 씨앗으로 있다.

    없으면 첫 run 을 만드는 순간 FK 위반으로 죽는다 — 배포 뒤에 알 일이 아니다.
    """
    from src.stages.table import PIPELINE

    ddl = _ddl()
    for stage in PIPELINE:
        assert f"('{stage.component_nm}'," in ddl, (
            f"PIPELINE 이 쓰는 component_nm 이 카탈로그에 없다: {stage.component_nm}"
        )
        assert f"('{stage.run_type}'," in ddl, (
            f"PIPELINE 이 쓰는 run_type 이 카탈로그에 없다: {stage.run_type}"
        )
        assert f"('{stage.component_nm}', '{stage.module_nm}'," in ddl, (
            f"PIPELINE 이 쓰는 모듈이 카탈로그에 없다: {stage.component_nm}/{stage.module_nm}"
        )


def test_run_type_is_still_queryable() -> None:
    """**축이면 그것으로 조회할 수 있어야 한다.** key 가 아닌 것과 안 쓰는 것은 다르다."""
    assert re.search(r"ON ardp\.run \(run_type", _ddl()), (
        "run_type 인덱스가 없다 — 「n-file 인 run 이 몇 건인가」에 못 답한다"
    )


def test_the_computed_things_are_not_stored() -> None:
    """계산되는 것을 저장하지 않는다 (schema 규칙 ②).

    되살아나면 원본과 갈리기 시작하고, 갈린 것은 실행해 봐야 안다.
    """
    declarations = re.findall(r"^    (\w+)\s+\S+", _ddl(), re.MULTILINE)
    for gone in ("file_count", "delivered_uri", "callback_token", "sequence_no", "claimed_at"):
        assert gone not in declarations, f"`{gone}` 가 돌아왔다 — 계산되는 값이다 (규칙 ②)"


def test_the_engine_name_is_not_in_the_schema() -> None:
    """**엔진 제품 이름이 컬럼명에 없다.**

    Dagster 는 교체 가능한 라이브러리다(규칙 3). 그 이름이 스키마에 박히면
    교체가 곧 마이그레이션이 되고, 계보를 읽는 모든 쪽이 벤더 이름을 본다.
    「엔진을 지워도 계보는 남는다」— 그 계보가 지금은 run 행 자체다.
    """
    declarations = re.findall(r"^    (\w+)\s+\S+", _ddl(), re.MULTILINE)
    offenders = [
        name
        for name in declarations
        for engine in ("dagster", "airflow", "prefect", "argo")
        if engine in name.lower()
    ]
    assert not offenders, f"엔진 이름이 컬럼명에 있다: {offenders}"


def _run_block(ddl: str) -> str:
    match = re.search(r"CREATE TABLE IF NOT EXISTS ardp\.run \((.*?)\n\);", ddl, re.DOTALL)
    assert match, "ardp.run 정의를 못 찾았다"
    return match.group(1)
