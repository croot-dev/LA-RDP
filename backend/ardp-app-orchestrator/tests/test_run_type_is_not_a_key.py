"""`run_type` 은 «축»이지만 key 가 아니다

`contracts/interface.md` §1:

> `run_type = 1-file, n-file, api, block, section 등 다양한 값을 가질 수 있다.`
> **`run_type` 은 PK, FK, UK와 같은 key 로 사용되지 않음.**

「축이다」와 「key 다」는 다른 말이다. 여기서 넷을 못 박는다.

1. **모르는 값에 안 죽음.** enum 이던 시절 `RunLevel(row[...])` 가 미등록 값
   1개에 터져 프로세스가 섰다. 값이 계속 느는 컬럼이므로 그 사고는 재발한다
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ardp.app.orchestrator import identity  # noqa: E402
from ardp.app.orchestrator.adapters.transitions import RUN_FIELDS, to_run  # noqa: E402
from ardp.app.orchestrator.state import RunType  # noqa: E402


def _row(**over) -> dict:
    base = {
        "run_id": "018f-run",
        "job_id": 12,
        "component_id": "ardp-extractor",
        "status": "REQUESTED",
        "run": "main",
        "run_type": RunType.ONE_FILE,
        "sequence_no": 2,
        "ordinal": 3,
        "callback_token": "deadbeef",
        "input_uri": "s3://ardp/job/12/ardp-connector/x/a.pdf",
        "output_uri": "s3://ardp/job/12/ardp-extractor/018f-run/",
        "result_uri": None,
        "attempt": 0,
        "component_version": None,
        "model_version": None,
        "error": None,
        "requested_at": datetime(2026, 8, 26, 9, 0),
        "created_at": datetime(2026, 8, 26, 8, 59),
        "settled_at": None,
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
    one = identity.run_id(12, "ardp-extractor", "main", 3)
    #: 묶음 방식을 바꿔도 신원은 그대로 — `run_id()` 가 애초에 안 받는다.
    assert one == identity.run_id(12, "ardp-extractor", "main", 3)
    assert "run_type" not in identity.run_id.__code__.co_varnames


def test_the_module_name_is_a_field_of_the_identity() -> None:
    """반대로 `run`(모듈)은 재료. 같은 컴포넌트의 다른 모듈은 다른 run."""
    main = identity.run_id(12, "ardp-extractor", "main", 3)
    parse = identity.run_id(12, "ardp-extractor", "parse", 3)
    assert main != parse


def test_the_table_carries_both_columns() -> None:
    """읽는 컬럼 목록에 `run` 과 `run_type` 이 둘 다 있음.

    빠지면 실행 요청이 어느 모듈로 갈지 모르고(`run`),
    계보에 「무엇을 묶었나」가 안 남는다(`run_type`).
    """
    assert "run" in RUN_FIELDS
    assert "run_type" in RUN_FIELDS


def test_the_ordinal_travels_on_the_run_row() -> None:
    """순번이 run 행에 있음 (`OR-104`).

    없으면 콜백마다 `job_files()` 로 Job 원장 전체를 읽어 dict 를 만들고 1건만 쓴다 —
    10만 파일 Job 이면 콜백 1건에 10만 행이다.
    """
    assert "ordinal" in RUN_FIELDS
    assert to_run(_row(ordinal=41)).ordinal == 41


def test_the_callback_never_reads_the_ledger() -> None:
    """`open_next()` 경로에서 원장을 안 읽음 — `_ordinal_of()` 가 사라진 자리.

    소스를 보는 검사인 이유: 「조회 수가 파일 수와 무관한가」는 호출 «지점»의
    문제라 반환값으로는 안 드러난다.
    """
    import inspect

    from ardp.app.orchestrator.stages import external

    source = inspect.getsource(external)
    assert "_ordinal_of" not in source, "순번을 다시 조회로 구하고 있다 (OR-104)"
    assert source.count("job_files(") == 1, (
        "job_files() 를 부르는 곳이 plan_job 말고 또 있다 — 콜백 경로에서 부르면 O(n²)"
    )


# ── 핵심 축 넷이 DDL 에 «있는» 모양 ─────────────────────────────────

SCHEMA = Path(__file__).resolve().parents[1] / "src" / "ardp" / "app" / "orchestrator" / "schema"


def _ddl() -> str:
    files = sorted(SCHEMA.glob("*.sql"))
    assert files, "DDL 이 하나도 없다 — 빈 집합 위에서 통과하는 검사다"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_the_four_axes_are_not_nullable() -> None:
    """핵심 축 넷은 전부 `NOT NULL` — 축이 빈 행은 「무엇인지 모르는 작업」이다."""
    ddl = _ddl()
    #: `run_id` 는 PK 라 NOT NULL 이 암묵적. 나머지 셋은 명시돼야 한다.
    assert re.search(r"^    run_id\s+uuid\s+PRIMARY KEY", ddl, re.MULTILINE), (
        "run_id 가 PK 가 아니다"
    )
    for axis in ("job_id", "component_id", "run_type"):
        assert re.search(rf"^    {axis}\s+\S+\s+NOT NULL", ddl, re.MULTILINE), (
            f"축인데 NULL 을 허용한다: {axis}"
        )


def test_run_type_has_no_default() -> None:
    """`run_type` 에 기본값이 없다 — 「무엇을 묶었나」를 안 적고 넘어갈 수 없다.

    기본값을 주면 그 값이 조용히 사실이 아니게 된다. `1-file` 로 깔아 두면
    `n-file` 묶음이 `1-file` 로 기록되고, 계보를 봐도 그것을 알 수 없다.
    """
    line = re.search(r"^    run_type\s+text\s+NOT NULL.*$", _ddl(), re.MULTILINE)
    assert line, "run_type 컬럼 선언을 못 찾았다"
    assert "DEFAULT" not in line.group(0), (
        f"run_type 에 기본값이 있다 — 안 적고 넘어갈 수 있게 된다: {line.group(0).strip()}"
    )


def test_run_type_is_never_part_of_an_identity() -> None:
    """`run_type` 이 **신원**에 안 들어간다 (`contracts/interface.md` §1 개정).

    막는 것과 두는 것을 가른다.

    - **신원(금지)** — `pipeline_run` 의 PK · UNIQUE. 넣으면 묶는 규칙을 바꾸는
      순간 기존 run 의 신원과 산출물 자리가 전부 달라진다
    - **유효성(허용)** — 카탈로그(`ardp.run_type`)로 가는 FK. 오타를 막을 뿐
      run 을 «가리키지» 않는다
    """
    ddl = _ddl()
    run_block = re.search(
        r"CREATE TABLE IF NOT EXISTS ardp\.pipeline_run \((.*?)\n\);", ddl, re.DOTALL
    )
    assert run_block, "pipeline_run 정의를 못 찾았다"
    body = run_block.group(1)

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
    for table in ("ardp.component", "ardp.run_type"):
        assert f"CREATE TABLE IF NOT EXISTS {table} (" in ddl, f"카탈로그가 없다: {table}"

    #: **빈 카탈로그는 카탈로그가 아니다.** 씨앗 값이 같이 실려야 한다.
    for table in ("ardp.component", "ardp.run_type"):
        assert f"INSERT INTO {table} (" in ddl, f"카탈로그가 비어 있다: {table}"

    #: 그리고 그 FK 가 실제로 걸려 있어야 오타가 막힌다.
    assert "REFERENCES ardp.component(component_id)" in ddl
    assert "REFERENCES ardp.run_type(run_type)" in ddl


def test_the_catalog_covers_the_pipeline() -> None:
    """코드의 `PIPELINE` 이 쓰는 값이 전부 카탈로그에 씨앗으로 있다.

    없으면 첫 run 을 만드는 순간 FK 위반으로 죽는다 — 배포 뒤에 알 일이 아니다.
    """
    from ardp.app.orchestrator.stages.table import PIPELINE

    ddl = _ddl()
    for stage in PIPELINE:
        assert f"('{stage.component_id}'," in ddl, (
            f"PIPELINE 이 쓰는 component_id 가 카탈로그에 없다: {stage.component_id}"
        )
        assert f"('{stage.run_type}'," in ddl, (
            f"PIPELINE 이 쓰는 run_type 이 카탈로그에 없다: {stage.run_type}"
        )


def test_run_type_is_still_queryable() -> None:
    """**축이면 그것으로 조회할 수 있어야 한다.** key 가 아닌 것과 안 쓰는 것은 다르다."""
    assert re.search(r"ON ardp\.pipeline_run \(run_type", _ddl()), (
        "run_type 인덱스가 없다 — 「n-file 인 run 이 몇 건인가」에 못 답한다"
    )


def test_the_file_count_column_does_not_come_back() -> None:
    """`job.file_count` 는 지웠다 (`OR-D11`).

    축이 아닌 것(파일)의 집계만 저장돼 있고 축(component·run)의 집계는 질의였다 —
    규칙이 요구하는 것의 정확히 반대였다. 건수는 `job_file` 을 세서 만든다.
    """
    declarations = re.findall(r"^    (\w+)\s+\S+", _ddl(), re.MULTILINE)
    assert "file_count" not in declarations, (
        "job.file_count 가 돌아왔다 — 원장이 바뀌는 순간 조용히 거짓이 된다"
    )


def test_the_engine_name_is_not_in_the_schema() -> None:
    """**엔진 제품 이름이 컬럼명에 없다** (`OR-D13`).

    Dagster 는 교체 가능한 라이브러리다(규칙 3). 그 이름이 스키마에 박히면
    교체가 곧 마이그레이션이 되고, 계보를 읽는 모든 쪽이 벤더 이름을 본다.
    「엔진을 지워도 계보는 남는다」가 이 테이블의 존재 이유다.
    """
    declarations = re.findall(r"^    (\w+)\s+\S+", _ddl(), re.MULTILINE)
    offenders = [
        name
        for name in declarations
        for engine in ("dagster", "airflow", "prefect", "argo")
        if engine in name.lower()
    ]
    assert not offenders, f"엔진 이름이 컬럼명에 있다: {offenders}"
    assert "engine_run_ref" in declarations, "「어느 엔진 런이 이 전이를 했나」를 못 적는다"
