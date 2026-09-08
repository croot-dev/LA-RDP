# Job 목록 · 상세 조회 API 구현 계획

> **이 문서는 2026-09-07 시점의 계획이고 실제 구현과 다르다.** 응답 모양이 구현 중에
> 바뀌었고(`unit` 삭제 · 항목 이름을 `component_nm_module_nm` 으로 · 단계 `status` 추가 ·
> 목록과 상세를 나눔), 계약 번호도 `OR-IF-008` 에서 `OR-IF-010` 으로 옮겼다 —
> `main` 이 그 사이에 `OR-IF-008` 을 「Job 버전 조회」로 썼다.
> **정본은 [`docs/design/0002`](../../design/0002-job-list-and-detail-query.md) 와
> `contracts/interface.md` 다.**


> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 오케스트레이터에 `GET /jobs` 와 `GET /jobs/{job_id}/details` 를 열어, 화면 Job 목록이 mock 대신 실제 `ardp.orc_run` 집계를 읽게 한다.

**Architecture:** 진행은 저장하지 않고 조회 때 만든다. **계산 전부가 SQL 하나에 있다** — 최신 시도 추리기, 생존 분모, `package` 합성, 퍼센트, 현재 단계까지 질의가 낸다. 파이썬은 `job_id` 로 묶어 JSON 을 만들 뿐이다. 파이프라인 표(`PIPELINE`)는 배열 다섯 개로 질의에 넘기므로 매핑의 정본은 계속 `stages/table.py` 다. DB 스키마도 계약도 안 바꾼다.

**Tech Stack:** Python 3.11 · FastAPI · psycopg 3 · PostgreSQL(창 함수 · `DISTINCT ON` · `FILTER`) · pytest.

**Spec:** `docs/design/0002-job-list-and-detail-query.md`

## Global Constraints

- **조회만 만든다.** `schema/ddl/` 에 파일을 더하지 않고 `contracts/interface.md` §2.2 를 안 고친다.
- **새 파이썬 모듈을 만들지 않는다.** 질의는 `src/adapters/transitions.py` 의 **⑤ 조회** 절(`:582`)에 들어간다. SQL 이 사는 자리가 거기 하나다.
- **run 의 상태는 «최신 시도»의 상태다.** 같은 `run_id` 에 `attempt_seq` 가 1·2·3 으로 쌓여 있고(개발서버 실제 데이터), 안 거르면 파일 한 건이 세 건으로 세인다. 그 규칙을 새로 적지 말고 **기존 `_LATEST`(`transitions.py:103`)를 재사용한다.**
- 컴포넌트 «안»의 import 는 **상대경로**다. `import src…` 금지.
- 설정은 루트 `.env` 하나. `os.environ` · `os.getenv` 금지.
- 주석·docstring 은 `python-docstrings` 스킬을 따른다. 「무엇을 하는가」가 아니라 **「왜 이렇게 했는가」**를 적는다.
- 명령은 컴포넌트 폴더에서 돈다: `cd backend/ardp-app-orchestrator`.
- 통합 테스트는 DB 가 없으면 **실패가 아니라 skip** 이다. 그 동작을 바꾸지 않는다.
- 커밋은 `feat/job-list-api` 브랜치에 쌓는다. **`main` 에 직접 커밋하지 않는다.**
- 커밋 메시지에 `Co-Authored-By` · `Claude-Session` 꼬리말을 **넣지 않는다.**

## 알고 지는 대가

계산이 SQL 로 가면서, 스펙 §5 의 규칙 여덟 개(생존 분모 · 단조 증가 · 100% 도달 · PAIR · `package` 합성 · settled · current_stage · null)의 검사가 전부 `integration-tests/` 로 간다. **DB 가 없으면 그 여덟 개가 통째로 skip 된다.** `make check` 가 초록인데 한 번도 안 돈 상태가 가능하다.

되돌릴 방법은 CI 에서 Postgres 를 반드시 띄우는 것뿐이다. 이 계획은 그것을 전제한다.

## File Structure

| 파일 | 책임 |
|---|---|
| `src/stages/table.py` (수정) | `Stage.stage_id` — 단계 ↔ 화면 칸. `SCREEN_STAGES` · `stages_of` · `as_arrays` |
| `src/adapters/transitions.py` (수정) | **계산 전부.** `job_progress()` 한 질의 + 목록 질의 셋 |
| `src/api.py` (수정) | 라우트 둘. 질의 결과를 JSON 으로 옮기기만 한다 |
| `contracts/interface.md` (수정) | `OR-IF-008` 한 줄 |
| `tests/unit/test_stage_id_maps_the_screen.py` (신규) | 표가 다섯 칸을 덮는가 — **DB 없이** |
| `integration-tests/conftest.py` (수정) | Job·run 씨앗 픽스처 둘 |
| `integration-tests/test_job_progress.py` (신규) | 계산 규칙 여덟 개 |
| `integration-tests/test_job_list_api.py` (신규) | 필터 · 페이지 · 건수 · 라우트 둘 |

---

## Task 1: `Stage.stage_id` — 화면 칸 이름을 파이프라인 표에 적는다

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/stages/table.py:40-79`
- Test: `backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py`

**Interfaces:**
- Consumes: 없음
- Produces:
  - `Stage.stage_id: str`
  - `SCREEN_STAGES: tuple[str, ...]`
  - `stages_of(stage_id: str) -> tuple[Stage, ...]`
  - `as_arrays() -> dict[str, list]` — 키는 `seqs` · `components` · `modules` · `run_types` · `stage_ids`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py` 를 만든다.

```python
"""화면 칸 이름의 정본은 `PIPELINE` 표다

파이프라인은 여섯 단계인데 화면은 다섯 칸이다. 그 짝을 질의에 `VALUES` 로 박으면
단계가 느는 날 SQL 을 고쳐야 하고, 표와 SQL 이 갈렸는지는 돌려 봐야 안다.
그래서 표가 정본이고 질의는 그것을 «받는다».
"""

from __future__ import annotations

from ardp_app_orchestrator.stages.table import (
    PIPELINE,
    SCREEN_STAGES,
    as_arrays,
    stages_of,
)


def test_every_stage_names_a_screen_cell() -> None:
    """빈 `stage_id` 가 하나라도 있으면 그 단계는 화면에서 사라진다."""
    missing = [f"{s.component_nm}/{s.module_nm}" for s in PIPELINE if not s.stage_id]
    assert not missing, f"화면 칸 이름이 없는 단계: {missing}"


def test_the_screen_order_follows_the_pipeline() -> None:
    """칸 순서는 `PIPELINE` 에서 «처음 나온 순서»다.

    따로 적으면 단계를 끼워 넣을 때 두 곳을 고쳐야 하고, 안 고치면 화면의
    칸 순서만 옛 파이프라인으로 남는다.
    """
    seen: list[str] = []
    for stage in PIPELINE:
        if stage.stage_id not in seen:
            seen.append(stage.stage_id)
    assert tuple(seen) == SCREEN_STAGES


def test_the_screen_has_five_cells() -> None:
    """설계서(`docs/design/0002`) §2 가 정한 다섯 칸 그대로."""
    assert SCREEN_STAGES == ("ingest", "extract", "semantic", "relation", "package")


def test_package_is_two_stages_and_publishing_is_last() -> None:
    """봉인과 발행이 한 칸이다.

    순서가 뒤집히면 질의의 `array_agg(... ORDER BY seq DESC)[1]` 이 봉인을 집어
    「봉인이 끝나면 100%」가 된다 — 팩이 목적지에 안 갔는데 끝으로 보인다.
    """
    parts = stages_of("package")
    assert [s.module_nm for s in parts] == ["bundling", "publishing"]
    assert parts[-1].to_destination


def test_the_other_cells_are_one_stage_each() -> None:
    for stage_id in ("ingest", "extract", "semantic", "relation"):
        assert len(stages_of(stage_id)) == 1, f"{stage_id} 가 한 단계가 아니다"


def test_an_unknown_cell_is_empty_not_an_error() -> None:
    """모르는 칸은 빈 튜플이다. 「내 일 아님」과 「고장」은 별개다."""
    assert stages_of("nope") == ()


def test_the_arrays_carry_the_whole_table() -> None:
    """질의에 넘길 배열 다섯 개. 길이가 하나라도 다르면 `unnest` 가 행을 잃는다."""
    arrays = as_arrays()

    assert set(arrays) == {"seqs", "components", "modules", "run_types", "stage_ids"}
    assert all(len(value) == len(PIPELINE) for value in arrays.values())
    assert arrays["seqs"] == [s.sequence_no for s in PIPELINE]
    assert arrays["stage_ids"] == [s.stage_id for s in PIPELINE]


def test_the_arrays_keep_the_pipeline_order() -> None:
    """`seq` 가 오름차순이어야 질의의 누적합(생존 분모)이 파이프라인 순서다."""
    assert as_arrays()["seqs"] == sorted(as_arrays()["seqs"])
```

- [ ] **Step 2: 실패를 확인한다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync pytest tests/unit/test_stage_id_maps_the_screen.py -v
```

Expected: FAIL — `ImportError: cannot import name 'SCREEN_STAGES'`

- [ ] **Step 3: 표에 `stage_id` 를 더한다**

`src/stages/table.py` 의 `Stage` 에서 `run_type` 바로 아래, `to_destination` 위에 넣는다. 기본값이 있으므로 기존 위치 인자를 안 밀어낸다.

```python
    #: 이 단계 run 1건의 묶음 단위. 문자열이고 key 아님 (`state.RunType`).
    #: `n-file` 은 배리어 — Job 의 앞단계가 «전부» 끝나야 1건이 생김.
    run_type: str = RunType.ONE_FILE
    #: **화면 카드의 칸 이름.** 여럿이 같은 값을 가지면 한 칸으로 합쳐 보인다
    #: (`bundling` · `publishing` 이 둘 다 `package`).
    #:
    #: 화면 어휘를 여기 두는 이유 — 조회 질의가 이 짝을 배열로 «받는다».
    #: 질의에 `VALUES` 로 박으면 단계가 느는 날 SQL 을 고쳐야 하고, 표와 SQL 이
    #: 갈렸는지는 돌려 봐야 안다.
    stage_id: str = ""
```

`PIPELINE` 을 고친다.

```python
PIPELINE: tuple[Stage, ...] = (
    Stage(1, "ardp-connector", "main", "connector", RunType.ONE_FILE, stage_id="ingest"),
    Stage(2, "ardp-extractor", "main", "extractor", RunType.ONE_FILE, stage_id="extract"),
    Stage(
        3, "ardp-domain-agent", "semantic_analysis", "domain_agent", RunType.N_FILE,
        stage_id="semantic",
    ),
    Stage(
        4, "ardp-domain-agent", "relation_extraction", "domain_agent", RunType.N_FILE,
        stage_id="relation",
    ),
    Stage(5, "ardp-packager", "bundling", "packager", RunType.N_FILE, stage_id="package"),
    Stage(
        6, "ardp-packager", "publishing", "packager", RunType.N_FILE,
        stage_id="package", to_destination=True,
    ),
)
```

`_BY_KEY` 아래에 셋을 더한다.

```python
#: 화면 카드의 칸 순서. `PIPELINE` 에서 «처음 나온 순서»를 그대로 따른다 —
#: 따로 적으면 단계를 끼워 넣을 때 두 곳을 고쳐야 한다.
SCREEN_STAGES: tuple[str, ...] = tuple(
    dict.fromkeys(stage.stage_id for stage in PIPELINE if stage.stage_id)
)


def stages_of(stage_id: str) -> tuple[Stage, ...]:
    """그 칸을 이루는 단계들. `PIPELINE` 순서를 유지한다.

    **마지막 원소가 그 칸의 «끝»이다** — `package` 는 봉인이 아니라 발행이
    끝나야 끝난 것이고, 질의의 `ORDER BY seq DESC` 가 그것을 집는다.
    """
    return tuple(stage for stage in PIPELINE if stage.stage_id == stage_id)


def as_arrays() -> dict[str, list]:
    """`PIPELINE` 을 조회 질의에 넘길 배열 다섯 개로 푼다.

    질의가 표를 «받는» 이유 — SQL 안에 `VALUES` 로 박으면 단계가 느는 날
    고칠 자리가 둘이 되고, 갈렸는지는 돌려 봐야 안다. 파라미터로 넘기면
    표가 곧 질의가 보는 것이다.

    다섯 배열의 길이가 하나라도 다르면 `unnest` 가 조용히 행을 잃는다 —
    한 자리에서 만들어 그 사고를 막는다.
    """
    return {
        "seqs": [stage.sequence_no for stage in PIPELINE],
        "components": [stage.component_nm for stage in PIPELINE],
        "modules": [stage.module_nm for stage in PIPELINE],
        "run_types": [stage.run_type for stage in PIPELINE],
        "stage_ids": [stage.stage_id for stage in PIPELINE],
    }
```

`__all__` 에 `SCREEN_STAGES` · `as_arrays` · `stages_of` 를 더한다.

- [ ] **Step 4: 통과를 확인한다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync pytest tests/unit/test_stage_id_maps_the_screen.py -v
uv run --no-sync pytest tests/unit -q
uv run --no-sync ruff check src tests && uv run --no-sync ruff format --check src tests
```

Expected: 전부 PASS. 기존 단위 테스트도 안 깨져야 한다.

- [ ] **Step 5: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/stages/table.py \
        backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py
git commit -m "feat : 파이프라인 표가 화면 칸 이름을 안다 — Stage.stage_id"
```

---

## Task 2: `job_progress()` — 질의 하나가 다섯 칸을 만든다

이 태스크가 스펙 §5 전부다.

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py` — ⑤ 조회 절, `stage_counts()` 아래
- Modify: `backend/ardp-app-orchestrator/integration-tests/conftest.py` — 씨앗 픽스처 둘
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_progress.py`

**Interfaces:**
- Consumes: `as_arrays()` (Task 1), `_LATEST` (`transitions.py:103`)
- Produces:
  - `JobProgress(file_count: int, percent: int, current_stage: str | None, failed_files: int, stages: list[dict[str, Any]])`
  - `Transitions.job_progress(job_ids: Sequence[int]) -> dict[int, JobProgress]`
  - `stages` 원소의 키: `id` · `unit` · `done` · `total` · `in_flight` · `queued` · `failed`

- [ ] **Step 1: 씨앗 픽스처를 더한다**

`integration-tests/conftest.py` 맨 아래에 넣는다. 두 테스트 파일이 같이 쓴다.

```python
@pytest.fixture()
def make_job(db):
    """Job 한 줄. 조회 검사는 등록 API 를 안 거친다 — 대상 스캔까지 놓아야 해서
    「무엇을 보는 검사인가」가 흐려진다. 여기서는 행만 있으면 된다.
    """

    def _make(title: str, *, status: str = "RUNNING", msg: str | None = None) -> int:
        from psycopg.types.json import Json

        row = db.execute(
            "INSERT INTO ardp.orc_job (title, status, status_msg, parameters)"
            " VALUES (%s, %s, %s, %s) RETURNING job_id",
            (title, status, msg, Json({})),
        ).fetchone()
        return int(row["job_id"])

    return _make


@pytest.fixture()
def make_runs(db):
    """run 을 놓는다. `run_id` 는 «내용과 무관한» 일련번호로 만든다.

    실제 `run_id` 는 `uuid5` 로 계산되지만(identity.py), 조회 검사는 그 계산을
    보지 않는다. 진짜 값을 만들려면 module_id 와 input_uri 를 맞춰야 하고
    그러면 검사가 신원 계산까지 같이 지게 된다 — 그것은 `test_run_identity…`
    의 일이다.

    `attempt_seq` 를 주면 «같은» run 의 다른 시도가 된다 — `run_id` 가 같다.
    """
    made = {"next": 0}

    def _make(
        job_id: int,
        component_nm: str,
        module_nm: str,
        *,
        status: str,
        count: int = 1,
        run_type: str = "1-file",
        attempt_seq: int = 1,
        run_id: str | None = None,
    ) -> str:
        row = db.execute(
            "SELECT m.module_id FROM ardp.orc_component_module m"
            "  JOIN ardp.orc_component c ON c.component_id = m.component_id"
            " WHERE c.component_nm = %s AND m.module_nm = %s",
            (component_nm, module_nm),
        ).fetchone()
        assert row, f"카탈로그에 {component_nm}/{module_nm} 이 없다 — ddl/008 이 안 돌았다"

        last = run_id or ""
        for _ in range(count):
            if run_id is None:
                made["next"] += 1
                last = f"00000000-0000-0000-0000-{made['next']:012d}"
            db.execute(
                "INSERT INTO ardp.orc_run"
                " (run_id, attempt_seq, job_id, module_id, run_type, input_uri, status)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (last, attempt_seq, job_id, int(row["module_id"]), run_type,
                 f"/upload/{last}.pdf", status),
            )
        return last

    return _make
```

- [ ] **Step 2: 실패하는 테스트를 쓴다**

`integration-tests/test_job_progress.py` 를 만든다.

```python
"""진행 다섯 칸 — 질의 «하나»가 만든다

스펙 `docs/design/0002-job-list-and-detail-query.md` §5 의 규칙 전부가 SQL 안에
있으므로, 그 규칙의 검사도 실제 Postgres 위에서 돈다. 여기서 못 박는 것은 다섯이다.

    ① 최신 시도만 센다 — 시도가 셋이어도 파일은 한 건이다
    ② 분모는 «생존 분모» — 앞 단계에서 죽은 파일은 분모에서 빠진다
    ③ 퍼센트는 «내려가지 않고» 100 에 «닿는다»
    ④ `relation` 은 파일이 아니라 Pair 를 센다
    ⑤ `package` 는 봉인이 아니라 «발행»이 끝나야 끝난다
"""

from __future__ import annotations

from ardp_app_orchestrator.adapters.transitions import Transitions

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-agent", "semantic_analysis")
RELATION = ("ardp-domain-agent", "relation_extraction")
BUNDLING = ("ardp-packager", "bundling")
PUBLISHING = ("ardp-packager", "publishing")


def progress_of(db, job_id: int):
    db.commit()
    return Transitions(db).job_progress([job_id])[job_id]


def cell(view, stage_id: str) -> dict:
    return next(s for s in view.stages if s["id"] == stage_id)


#: 칸 퍼센트를 여기서 다시 계산하지 않는다. 분자가 `done`(성공)이 아니라
#: `settled`(끝난 것 전부)인데 `settled` 는 응답에 안 나가므로, 손으로 만들면
#: 「실패가 있어도 100% 에 닿는다」를 검사가 반대로 확인하게 된다.
#: 퍼센트는 `view.percent`(다섯 칸 평균)로만 본다.


# ── ① 최신 시도만 센다 ──────────────────────────────────────────────


def test_a_run_is_counted_once_no_matter_how_many_attempts(db, make_job, make_runs) -> None:
    """같은 `run_id` 에 시도가 셋 — 개발서버에 실제로 있는 모양이다.

    1·2차가 `FAILED` 로 남아 있으므로 안 거르면 「완료 1 · 실패 2」가 되고
    파일 한 건이 세 건으로 세인다.
    """
    job_id = make_job("세 번 만에 된 Job")
    run_id = make_runs(job_id, *CONNECTOR, status="FAILED", attempt_seq=1)
    make_runs(job_id, *CONNECTOR, status="FAILED", attempt_seq=2, run_id=run_id)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", attempt_seq=3, run_id=run_id)

    view = progress_of(db, job_id)

    assert view.file_count == 1, "시도 셋이 파일 세 건으로 세였다"
    assert cell(view, "ingest") == {
        "id": "ingest", "unit": "FILE", "done": 1, "total": 1,
        "in_flight": 0, "queued": 0, "failed": 0,
    }
    assert view.failed_files == 0, "닫힌 옛 시도가 실패로 남았다"


# ── ② 생존 분모 ─────────────────────────────────────────────────────


def test_a_fresh_job_shows_one_started_cell(db, make_job, make_runs) -> None:
    """등록만 된 Job — 1단계 run 이 `REGISTERED` 로만 있다.

    그 칸은 `done: 0` 이고 나머지 넷은 `null` 이다. 「아직 안 왔다」와
    「0건 처리했다」는 다른 사건이다.
    """
    job_id = make_job("저장만 한 Job", status="DRAFT")
    make_runs(job_id, *CONNECTOR, status="REGISTERED", count=74)

    view = progress_of(db, job_id)

    assert view.file_count == 74
    assert cell(view, "ingest")["done"] == 0
    assert cell(view, "ingest")["total"] == 74
    assert cell(view, "extract")["done"] is None
    assert cell(view, "extract")["total"] is None
    assert view.percent == 0


def test_the_denominator_is_the_file_count_while_nothing_died(db, make_job, make_runs) -> None:
    """앞 단계에 실패가 없으면 뒤 단계 분모는 전체 파일 수 그대로다.

    그 단계의 run 수를 분모로 쓰면 안 된다 — run 은 앞 단계가 끝난 건에만
    생기므로 분모가 계속 늘고, 그러면 퍼센트가 «내려간다».
    """
    job_id = make_job("수집 중")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=21)
    make_runs(job_id, *CONNECTOR, status="RUNNING", count=4)
    make_runs(job_id, *CONNECTOR, status="REQUESTED", count=71)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=18)
    make_runs(job_id, *EXTRACTOR, status="RUNNING", count=2)
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", count=1)

    view = progress_of(db, job_id)

    assert view.file_count == 96
    assert cell(view, "extract")["total"] == 96, "도착한 21건이 아니라 전체 96건이 분모다"
    assert cell(view, "extract")["done"] == 18
    assert cell(view, "ingest")["queued"] == 71


def test_the_denominator_drops_by_what_died_upstream(db, make_job, make_runs) -> None:
    """수집에서 2건이 죽으면 추출의 분모는 148 이다.

    150 으로 고정하면 추출이 다 끝나도 `148/150` 에서 멈춘다 — 그 2건은
    애초에 추출로 오지 않는다.
    """
    job_id = make_job("2건이 죽은 Job")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=120)
    make_runs(job_id, *EXTRACTOR, status="RUNNING", count=6)
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", count=22)

    assert cell(progress_of(db, job_id), "extract")["total"] == 148


def test_aborted_files_also_leave_the_denominator(db, make_job, make_runs) -> None:
    """취소로 닫힌 run 도 다음 단계에 안 온다. `FAILED` 와 같이 뺀다."""
    job_id = make_job("취소된 Job", status="CANCELED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=100)
    make_runs(job_id, *CONNECTOR, status="ABORTED", count=50)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=100)

    assert cell(progress_of(db, job_id), "extract")["total"] == 100


def test_an_n_file_failure_does_not_shrink_the_denominator(db, make_job, make_runs) -> None:
    """`n-file` run 하나가 실패한 것은 «파일 하나»가 죽은 것이 아니다.

    행 수를 파일 수로 착각해 빼면 뒤 단계 분모가 이유 없이 1 씩 줄어든다.
    """
    job_id = make_job("의미분석이 실패한 Job", status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=150)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=150)
    make_runs(job_id, *SEMANTIC, status="FAILED", run_type="n-file")
    make_runs(job_id, *RELATION, status="REQUESTED", run_type="n-file")

    assert cell(progress_of(db, job_id), "relation")["total"] == 150 * 149 // 2


# ── ③ 단조 증가와 100% ──────────────────────────────────────────────


def test_a_stage_reaches_a_hundred_even_with_failures(db, make_job, make_runs) -> None:
    """추출에서 3건이 실패해도 그 칸은 100% 다 — 148건이 전부 끝났다.

    실패한 파일도 그 단계에서 더 안 움직이므로 처리로 친다. 성공만 세면
    실패가 한 건이라도 있는 Job 은 어떤 칸도 100% 에 못 간다.
    """
    job_id = make_job("추출에서 3건 실패")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=145)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=3)
    make_runs(job_id, *SEMANTIC, status="REQUESTED", run_type="n-file")

    view = progress_of(db, job_id)

    #: 145 완료 + 3 실패 = 148, 분모 148 → 칸은 끝났다. `done` 은 성공만 센다.
    assert cell(view, "extract")["done"] == 145
    assert cell(view, "extract")["total"] == 148
    assert cell(view, "extract")["failed"] == 3
    assert view.percent == (100 + 100 + 0 + 0 + 0) // 5


def test_the_progress_never_goes_down_as_files_die(db, make_job, make_runs) -> None:
    """분모가 줄어드는 순간에도 진행률은 오르는 방향이다.

    이것이 무너지면 사람은 「일했는데 뒤로 갔다」를 본다.
    """
    early = make_job("이른 시점")
    make_runs(early, *CONNECTOR, status="COMPLETED", count=60)
    make_runs(early, *CONNECTOR, status="RUNNING", count=8)
    make_runs(early, *CONNECTOR, status="REQUESTED", count=82)
    make_runs(early, *EXTRACTOR, status="COMPLETED", count=45)
    make_runs(early, *EXTRACTOR, status="RUNNING", count=5)
    make_runs(early, *EXTRACTOR, status="REQUESTED", count=10)

    late = make_job("늦은 시점")
    make_runs(late, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(late, *CONNECTOR, status="FAILED", count=2)
    make_runs(late, *EXTRACTOR, status="COMPLETED", count=120)
    make_runs(late, *EXTRACTOR, status="RUNNING", count=6)
    make_runs(late, *EXTRACTOR, status="REQUESTED", count=22)

    db.commit()
    views = Transitions(db).job_progress([early, late])

    assert views[late].percent > views[early].percent


def test_a_finished_job_is_a_hundred(db, make_job, make_runs) -> None:
    job_id = make_job("끝난 Job", status="DONE")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=145)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=5)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=145)
    for stage in (SEMANTIC, RELATION, BUNDLING, PUBLISHING):
        make_runs(job_id, *stage, status="COMPLETED", run_type="n-file")

    assert progress_of(db, job_id).percent == 100


# ── ④ 관계분석은 Pair 를 센다 ───────────────────────────────────────


def test_relation_counts_pairs_not_files(db, make_job, make_runs) -> None:
    """살아온 파일이 145 면 분모는 `145×144/2` 다."""
    job_id = make_job("관계분석 중")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=145)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=3)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *RELATION, status="RUNNING", run_type="n-file")

    view = progress_of(db, job_id)

    assert cell(view, "relation")["unit"] == "PAIR"
    assert cell(view, "relation")["total"] == 145 * 144 // 2
    assert cell(view, "relation")["done"] == 0, "도는 중이면 0 — 중간값을 아는 길이 없다"
    assert cell(view, "relation")["in_flight"] == 1


def test_relation_is_full_when_the_run_completes(db, make_job, make_runs) -> None:
    """끝나면 분모 전부다. `n-file` 은 0 아니면 전부다."""
    job_id = make_job("관계분석 끝")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=10)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")

    assert cell(progress_of(db, job_id), "relation")["done"] == 45


def test_the_other_cells_count_files(db, make_job, make_runs) -> None:
    job_id = make_job("자 확인")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)

    view = progress_of(db, job_id)
    for stage_id in ("ingest", "extract", "semantic", "package"):
        assert cell(view, stage_id)["unit"] == "FILE"


# ── ⑤ package 는 발행이 끝나야 끝난다 ──────────────────────────────


def test_package_is_not_done_while_publishing_runs(db, make_job, make_runs) -> None:
    """봉인이 끝났다고 100% 로 올리면, 팩이 목적지로 안 갔는데 화면의
    마지막 칸이 끝을 가리킨다. 보내는 중이라는 것은 `in_flight` 가 말한다.
    """
    job_id = make_job("발행 중")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=420)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=420)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *BUNDLING, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *PUBLISHING, status="RUNNING", run_type="n-file")

    view = progress_of(db, job_id)

    assert cell(view, "package")["done"] == 0
    assert cell(view, "package")["total"] == 420
    assert cell(view, "package")["in_flight"] == 1
    assert view.percent == 80, "네 칸이 100, package 가 0 이면 80 이다"


def test_package_sums_the_badges_of_both_stages(db, make_job, make_runs) -> None:
    """봉인이 실패해도 그 칸이 빨개져야 한다 — 배지는 둘을 더한다."""
    job_id = make_job("봉인 실패", status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=10)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *BUNDLING, status="FAILED", run_type="n-file")

    view = progress_of(db, job_id)

    assert cell(view, "package")["failed"] == 1
    assert view.failed_files == 0, "n-file 실패는 파일 수가 아니다"


def test_package_is_null_only_when_neither_stage_started(db, make_job, make_runs) -> None:
    idle = make_job("봉인 전")
    make_runs(idle, *CONNECTOR, status="COMPLETED", count=10)

    started = make_job("봉인 중")
    make_runs(started, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(started, *BUNDLING, status="RUNNING", run_type="n-file")

    db.commit()
    views = Transitions(db).job_progress([idle, started])

    assert cell(views[idle], "package")["done"] is None
    assert cell(views[started], "package")["done"] == 0


# ── 현재 단계 · 실패 파일 수 · 가장자리 ─────────────────────────────


def test_current_stage_prefers_what_is_running(db, make_job, make_runs) -> None:
    """추출에서 3건이 실패했어도 Job 이 의미분석에서 돌고 있으면
    사람이 봐야 할 곳은 의미분석이다. 실패는 `failed_files` 가 따로 말한다.
    """
    job_id = make_job("병목은 앞이 아니다")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=150)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=147)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=3)
    make_runs(job_id, *SEMANTIC, status="RUNNING", run_type="n-file")

    view = progress_of(db, job_id)

    assert view.current_stage == "semantic"
    assert view.failed_files == 3


def test_current_stage_falls_back_to_the_failed_cell(db, make_job, make_runs) -> None:
    """도는 것이 없으면 멈춘 자리를 가리킨다."""
    job_id = make_job("추출에서 멈춤", status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=100)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=47)

    assert progress_of(db, job_id).current_stage == "extract"


def test_current_stage_falls_back_to_the_last_started_cell(db, make_job, make_runs) -> None:
    """전부 끝난 Job 은 마지막 칸이다."""
    job_id = make_job("끝난 Job", status="DONE")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=10)
    for stage in (SEMANTIC, RELATION, BUNDLING, PUBLISHING):
        make_runs(job_id, *stage, status="COMPLETED", run_type="n-file")

    assert progress_of(db, job_id).current_stage == "package"


def test_a_job_without_runs_still_answers(db, make_job) -> None:
    """run 이 하나도 없는 Job 도 다섯 칸이 나와야 한다.

    빈 배열을 주면 화면이 칸을 못 그리고, 사람은 기능이 고장 난 것으로 읽는다.
    """
    job_id = make_job("아직 아무것도 없는 Job", status="DRAFT")

    view = progress_of(db, job_id)

    assert view.file_count == 0
    assert view.percent == 0
    assert view.current_stage is None
    assert [s["id"] for s in view.stages] == [
        "ingest", "extract", "semantic", "relation", "package"
    ]
    assert all(s["done"] is None for s in view.stages)


def test_a_retired_module_does_not_break_the_answer(db, make_job, make_runs) -> None:
    """`is_enabled = false` 로 내려간 옛 모듈의 run 이 남아 있다 (`ddl/008`).

    표에 없는 짝에서 죽으면 그 시절 Job 이 목록에서 통째로 사라진다.
    """
    job_id = make_job("옛 모듈만 있는 Job", status="DONE")
    make_runs(job_id, "ardp-connector", "deliver", status="COMPLETED", run_type="n-file")

    view = progress_of(db, job_id)

    assert view.file_count == 0
    assert len(view.stages) == 5


def test_many_jobs_come_back_from_one_call(db, make_job, make_runs) -> None:
    """호출 «한 번»이 Job 20건의 진행을 다 준다.

    Job 마다 부르면 목록 한 쪽이 20 질의가 되고, 그 자리는 목록이 커질수록
    느려진다.

    ⚠️ 이 검사는 «호출 횟수»를 볼 뿐 SQL 실행 횟수를 세지 않는다. 지금
    `job_progress` 안에 `execute` 가 하나뿐이라 그 둘이 같지만, 그 안에서
    반복을 돌면 이 검사는 그대로 초록이다.
    """
    ids = [make_job(f"Job {index}") for index in range(20)]
    for job_id in ids:
        make_runs(job_id, *CONNECTOR, status="COMPLETED", count=1)

    db.commit()
    views = Transitions(db).job_progress(ids)

    assert set(views) == set(ids)
    assert all(views[job_id].file_count == 1 for job_id in ids)


def test_no_job_ids_is_an_empty_answer(db) -> None:
    """빈 목록에 질의를 보내지 않는다 — `ANY('{}')` 는 전체 스캔의 입구다."""
    assert Transitions(db).job_progress([]) == {}
```

- [ ] **Step 3: 실패를 확인한다**

```bash
cd backend/ardp-app-orchestrator
docker compose up -d postgres
uv run --no-sync pytest integration-tests/test_job_progress.py -v
```

Expected: FAIL — `AttributeError: 'Transitions' object has no attribute 'job_progress'`

skip 이 뜨면 DB 를 못 찾은 것이다. `.env.test` 의 `ARDP_TEST_PG_DSN` 이 **로컬 전용 DB** 를 가리켜야 한다 — 픽스처가 `DROP SCHEMA ardp CASCADE` 를 돌린다.

- [ ] **Step 4: `JobProgress` 와 질의를 더한다**

`src/adapters/transitions.py` 의 import 에 더한다.

```python
from ..stages.table import as_arrays
```

`ScanRef` 같은 다른 데이터클래스 옆(파일 위쪽 `# ── 이름 붙은 행` 영역)에 넣는다.

```python
@dataclass(frozen=True, slots=True)
class JobProgress:
    """Job 하나의 진행. **질의가 만든 것을 그대로 담는다 — 계산이 여기 없다.**

    `stages` 원소는 응답 JSON 의 모양 그대로다(`id`·`unit`·`done`·`total`·
    `in_flight`·`queued`·`failed`). 파이썬에서 한 번 더 접으면 규칙이 두 곳에
    생기고, 어느 쪽이 화면에 나가는지 읽는 사람이 알 수 없게 된다.
    """

    file_count: int
    percent: int
    current_stage: str | None
    failed_files: int
    stages: list[dict[str, Any]]
```

⑤ 조회 절의 `stage_counts()` 아래에 질의를 넣는다.

```python
    def job_progress(self, job_ids: Sequence[int]) -> dict[int, JobProgress]:
        """Job 마다 화면 다섯 칸. **진행은 저장하지 않고 여기서 만든다.**

        계산 전부가 이 한 문장에 있다 — 최신 시도 추리기, 생존 분모, `package`
        합성, 퍼센트, 현재 단계까지. 파이썬으로 나눠 담지 않는 이유는, 나누면
        「어디까지가 SQL 이고 어디부터가 파이썬인가」를 읽는 사람이 매번
        되짚어야 하기 때문이다.

        규칙의 정본은 `docs/design/0002-job-list-and-detail-query.md` §5 다.

        ── 눈여겨볼 곳 넷 ──────────────────────────────────────────────
        - `latest` — run 의 상태는 «최신 시도»의 상태다. 같은 `run_id` 에
          `attempt_seq` 가 1·2·3 으로 쌓이므로, 안 거르면 파일 한 건이 세 건이 된다
        - `CROSS JOIN stage_table` — run 이 없는 단계도 «행으로» 남긴다.
          안 그러면 미착수 칸이 사라져 화면이 다섯 칸을 못 그린다
        - `dead_before` — 생존 분모. 「앞 단계까지 죽은 수」가 파이프라인 순서
          누적합이다. `n-file` 의 실패는 행 하나이지 파일 하나가 아니라 안 뺀다
        - `array_agg(... ORDER BY seq DESC)[1]` — 한 칸이 여러 단계면 «마지막»이
          그 칸의 끝이다. 봉인이 끝났다고 100% 로 올리면 팩이 목적지에 안 갔는데
          화면의 마지막 칸이 끝을 가리킨다
        """
        if not job_ids:
            #: `ANY('{}')` 는 전체 스캔의 입구다. 부를 이유가 없으면 안 부른다.
            return {}

        rows = self._conn.execute(
            f"""
            WITH stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(run_types)s::text[], %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, run_type, stage_id)
            ),
            latest AS (
                {_LATEST}
                 WHERE r.job_id = ANY(%(job_ids)s)
                 ORDER BY r.run_id, r.attempt_seq DESC
            ),
            counted AS (
                SELECT j.job_id, s.seq, s.stage_id, s.run_type,
                       count(l.status) AS rows,
                       count(*) FILTER (WHERE l.status = 'COMPLETED') AS completed,
                       count(*) FILTER (WHERE l.status = 'RUNNING')   AS in_flight,
                       count(*) FILTER (WHERE l.status = 'REQUESTED') AS queued,
                       count(*) FILTER (WHERE l.status = 'FAILED')    AS failed,
                       count(*) FILTER (
                           WHERE l.status IN ('COMPLETED', 'FAILED', 'ABORTED')
                       ) AS settled_rows,
                       count(*) FILTER (WHERE l.status IN ('FAILED', 'ABORTED')) AS dead
                  FROM unnest(%(job_ids)s::bigint[]) AS j(job_id)
                 CROSS JOIN stage_table s
                  LEFT JOIN latest l ON l.job_id = j.job_id
                                    AND l.component_nm = s.component_nm
                                    AND l.module_nm    = s.module_nm
                 GROUP BY j.job_id, s.seq, s.stage_id, s.run_type
            ),
            alive AS (
                SELECT c.*,
                       first_value(c.rows) OVER (
                           PARTITION BY c.job_id ORDER BY c.seq
                       ) AS file_count,
                       coalesce(sum(
                           CASE WHEN c.run_type = '1-file' THEN c.dead ELSE 0 END
                       ) OVER (
                           PARTITION BY c.job_id ORDER BY c.seq
                           ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                       ), 0) AS dead_before
                  FROM counted c
            ),
            scaled AS (
                SELECT a.*,
                       CASE WHEN a.stage_id = 'relation'
                            THEN (a.file_count - a.dead_before)
                                 * (a.file_count - a.dead_before - 1) / 2
                            ELSE  a.file_count - a.dead_before END AS total
                  FROM alive a
            ),
            parts AS (
                SELECT s.*,
                       CASE WHEN s.run_type = '1-file' THEN s.completed
                            WHEN s.completed > 0 THEN s.total ELSE 0 END AS done,
                       CASE WHEN s.run_type = '1-file' THEN s.settled_rows
                            WHEN s.settled_rows > 0 THEN s.total ELSE 0 END AS settled
                  FROM scaled s
            ),
            cells AS (
                SELECT job_id, stage_id,
                       min(seq)         AS seq,
                       sum(rows)        AS rows,
                       sum(in_flight)   AS in_flight,
                       sum(queued)      AS queued,
                       sum(failed)      AS failed,
                       (array_agg(done    ORDER BY seq DESC))[1] AS done,
                       (array_agg(total   ORDER BY seq DESC))[1] AS total,
                       (array_agg(settled ORDER BY seq DESC))[1] AS settled,
                       max(file_count)  AS file_count,
                       coalesce(sum(failed) FILTER (WHERE run_type = '1-file'), 0)
                           AS failed_here
                  FROM parts
                 GROUP BY job_id, stage_id
            ),
            scored AS (
                SELECT c.*,
                       CASE WHEN c.rows = 0 OR c.total = 0 THEN 0
                            ELSE least(100, round(c.settled::numeric * 100 / c.total))::int
                       END AS percent
                  FROM cells c
            ),
            current AS (
                SELECT DISTINCT ON (job_id) job_id, stage_id
                  FROM scored
                 WHERE rows > 0
                 ORDER BY job_id,
                          CASE WHEN in_flight > 0 OR queued > 0 THEN 1
                               WHEN failed > 0 THEN 2 ELSE 3 END,
                          CASE WHEN in_flight > 0 OR queued > 0 OR failed > 0
                               THEN seq ELSE -seq END
            )
            SELECT s.job_id, s.stage_id, s.seq,
                   CASE WHEN s.stage_id = 'relation' THEN 'PAIR' ELSE 'FILE' END AS unit,
                   CASE WHEN s.rows = 0 THEN NULL ELSE s.done  END AS done,
                   CASE WHEN s.rows = 0 THEN NULL ELSE s.total END AS total,
                   s.in_flight, s.queued, s.failed, s.file_count,
                   round(avg(s.percent) OVER (PARTITION BY s.job_id))::int AS job_percent,
                   coalesce(sum(s.failed_here) OVER (PARTITION BY s.job_id), 0)::int
                       AS failed_files,
                   cur.stage_id AS current_stage
              FROM scored s
              LEFT JOIN current cur ON cur.job_id = s.job_id
             ORDER BY s.job_id, s.seq
            """,
            {"job_ids": list(job_ids), **as_arrays()},
        ).fetchall()

        out: dict[int, JobProgress] = {}
        cells: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            job_id = int(row["job_id"])
            cells.setdefault(job_id, []).append(
                {
                    "id": row["stage_id"],
                    "unit": row["unit"],
                    "done": None if row["done"] is None else int(row["done"]),
                    "total": None if row["total"] is None else int(row["total"]),
                    "in_flight": int(row["in_flight"]),
                    "queued": int(row["queued"]),
                    "failed": int(row["failed"]),
                }
            )
            out[job_id] = JobProgress(
                file_count=int(row["file_count"]),
                percent=int(row["job_percent"]),
                current_stage=row["current_stage"],
                failed_files=int(row["failed_files"]),
                stages=cells[job_id],
            )
        return out
```

`__all__` 이 있으면 `JobProgress` 를 더한다.

- [ ] **Step 5: 통과를 확인한다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync pytest integration-tests/test_job_progress.py -v
uv run --no-sync pytest tests/unit integration-tests -q
uv run --no-sync ruff check src integration-tests
uv run --no-sync ruff format --check src integration-tests
```

Expected: 새 검사 전부 PASS, 기존 것도 PASS.

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/adapters/transitions.py \
        backend/ardp-app-orchestrator/integration-tests/conftest.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_progress.py
git commit -m "feat : 진행 다섯 칸을 질의 하나로 만든다 — Transitions.job_progress"
```

---

## Task 3: 목록 질의 셋 — 한 쪽 · 상태별 건수 · 마지막 활동 시각

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py` — `job_progress()` 아래
- Test: Task 4 의 `integration-tests/test_job_list_api.py` 가 함께 덮는다

**Interfaces:**
- Consumes: `to_job` (`transitions.py:201`) · `Job` · `JobStatus`
- Produces:
  - `Transitions.list_jobs(*, q: str | None = None, state: str | None = None, page: int = 1, size: int = 10) -> tuple[list[Job], int]`
  - `Transitions.count_jobs_by_status() -> dict[str, int]`
  - `Transitions.job_activity(job_ids: Sequence[int]) -> dict[int, datetime]`

- [ ] **Step 1: `datetime` import 를 더한다**

`to_job(row) -> Job` 은 이미 모듈 수준에 있다(`transitions.py:201`). 그대로 쓴다. `datetime` 만 없다 — `from __future__ import annotations` 가 있어 런타임에는 안 터지지만 ruff 가 미정의 이름으로 잡는다.

```python
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any
```

- [ ] **Step 2: 질의 셋을 더한다**

```python
    def list_jobs(
        self,
        *,
        q: str | None = None,
        state: str | None = None,
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[Job], int]:
        """목록 한 쪽과 «필터를 적용한» 전체 건수.

        페이지를 서버가 자르는 이유 — 화면이 전부 받아 자르면 Job 수에 비례해
        첫 렌더링이 늦어지고, 그 코드는 목록이 커지는 날 다시 써야 한다.

        `ORDER BY` 에 `job_id` 를 덧붙이는 이유 — `created_at` 이 같은 Job 이
        둘이면 페이지 경계에서 순서가 흔들려 한 건이 두 번 나오거나 빠진다.
        """
        narrow = ""
        if q:
            narrow += " AND title ILIKE %(like)s"
        if state:
            narrow += " AND status = %(state)s"

        args = {
            "like": f"%{q}%" if q else None,
            "state": state,
            "limit": max(1, size),
            "offset": max(0, (max(1, page) - 1) * max(1, size)),
        }
        total = int(
            self._conn.execute(
                f"SELECT count(*) AS n FROM ardp.orc_job WHERE TRUE {narrow}", args
            ).fetchone()["n"]
        )
        rows = self._conn.execute(
            f"""
            SELECT job_id, title, status, status_msg, parameters, created_at
              FROM ardp.orc_job
             WHERE TRUE {narrow}
             ORDER BY created_at DESC, job_id DESC
             LIMIT %(limit)s OFFSET %(offset)s
            """,
            args,
        ).fetchall()
        return [to_job(row) for row in rows], total

    def count_jobs_by_status(self) -> dict[str, int]:
        """상태별 Job 수. **필터와 무관한 전체 집계**다.

        화면 상단 칩에 붙는 건수이고, 필터를 걸어도 안 변해야 사람이 다른
        상태로 옮겨 갈 수 있다.
        """
        rows = self._conn.execute(
            "SELECT status, count(*) AS n FROM ardp.orc_job GROUP BY status"
        ).fetchall()
        return {row["status"]: int(row["n"]) for row in rows}

    def job_activity(self, job_ids: Sequence[int]) -> dict[int, datetime]:
        """Job 마다 run 이 «가장 최근에 움직인» 시각. 진행률의 기준 시각이다.

        **여기만 최신 시도로 안 거른다.** 옛 시도의 시각은 어차피 더 이르므로
        거르나 안 거르나 `max` 가 같고, 안 거르는 쪽이 문장이 짧다.

        세 시각을 접는 이유 — 끝난 run 은 `completed_at`, 보낸 run 은
        `requested_at`, 등록만 된 run 은 `created_at` 밖에 없다. 하나만 보면
        아직 아무것도 안 끝난 Job 의 시각이 통째로 빈다.
        """
        if not job_ids:
            return {}
        rows = self._conn.execute(
            """
            SELECT job_id,
                   max(coalesce(completed_at, requested_at, created_at)) AS at
              FROM ardp.orc_run
             WHERE job_id = ANY(%(job_ids)s)
             GROUP BY job_id
            """,
            {"job_ids": list(job_ids)},
        ).fetchall()
        return {int(row["job_id"]): row["at"] for row in rows if row["at"] is not None}
```

- [ ] **Step 3: 회귀를 확인한다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync ruff check src && uv run --no-sync ruff format --check src
uv run --no-sync pytest tests/unit integration-tests -q
```

Expected: 전부 통과. 이 태스크는 메서드를 «더하기»만 하므로 기존 것이 깨지면 안 된다.

- [ ] **Step 4: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/adapters/transitions.py
git commit -m "feat : Job 목록 질의 — 한 쪽·상태별 건수·마지막 활동 시각"
```

---

## Task 4: 라우트 둘과 계약 한 줄

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/api.py` — `start_job` 아래에 `GET /jobs`, `read_job_runs` 아래에 `details`
- Modify: `contracts/interface.md:141` — `OR-IF-005` 줄 아래
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_list_api.py`

**Interfaces:**
- Consumes: `JobProgress` · `job_progress` (Task 2), `list_jobs` · `count_jobs_by_status` · `job_activity` (Task 3)
- Produces: HTTP `GET /jobs?q=&state=&page=&size=` · `GET /jobs/{job_id}/details`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`integration-tests/test_job_list_api.py` 를 만든다.

```python
"""Job 목록·상세 — 라우트 둘

계산 규칙은 `test_job_progress.py` 가 덮는다. 여기서 보는 것은 그 위에 얹힌
필터·페이지·건수와 응답 모양이다.
"""

from __future__ import annotations

import pytest
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-agent", "semantic_analysis")


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소가 자기 연결을 여므로 씨앗을 **커밋**해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


def test_a_row_carries_five_cells_and_the_issues(db, client, make_job, make_runs) -> None:
    job_id = make_job("계약서 조항 의미분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=8)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=2)
    make_runs(job_id, *SEMANTIC, status="RUNNING", run_type="n-file")
    db.commit()

    item = client.get("/jobs").json()["items"][0]

    assert item["job_id"] == job_id
    assert item["title"] == "계약서 조항 의미분석"
    assert item["status"] == "RUNNING"
    assert item["file_count"] == 10
    assert item["current_stage"] == "semantic"
    assert item["issues"] == {"error": None, "failed_files": 2}
    assert [s["id"] for s in item["stages"]] == [
        "ingest", "extract", "semantic", "relation", "package"
    ]
    assert item["stages"][1] == {
        "id": "extract", "unit": "FILE", "done": 8, "total": 10,
        "in_flight": 0, "queued": 0, "failed": 2,
    }
    #: 수집 100% · 추출 100%(8완료+2실패=10) · 나머지 0 → 40
    assert item["progress"] == {"percent": 40, "at": item["progress"]["at"]}
    assert item["progress"]["at"] is not None


def test_the_filters_narrow_the_page(db, client, make_job) -> None:
    make_job("계약서 분석", status="RUNNING")
    make_job("계약 데이터 정리", status="DONE")
    make_job("회의록 색인", status="DONE")
    db.commit()

    assert client.get("/jobs", params={"q": "계약"}).json()["total"] == 2
    assert client.get("/jobs", params={"state": "DONE"}).json()["total"] == 2
    assert client.get("/jobs", params={"q": "계약", "state": "DONE"}).json()["total"] == 1


def test_the_counts_ignore_the_filter(db, client, make_job) -> None:
    """상단 칩의 건수는 필터를 걸어도 안 변해야 다른 상태로 옮겨 갈 수 있다."""
    make_job("가", status="RUNNING")
    make_job("나", status="DONE")
    make_job("다", status="FAILED")
    db.commit()

    body = client.get("/jobs", params={"state": "DONE"}).json()

    assert body["total"] == 1
    assert body["counts"] == {
        "total": 3, "DRAFT": 0, "RUNNING": 1, "DONE": 1, "FAILED": 1, "CANCELED": 0
    }


def test_every_status_is_a_key_even_at_zero(db, client, make_job) -> None:
    """키가 빠지면 화면의 칩이 사라지고, 사람은 그 상태의 Job 이 없는 것이
    아니라 기능이 없다고 읽는다.
    """
    make_job("하나뿐", status="RUNNING")
    db.commit()

    assert set(client.get("/jobs").json()["counts"]) == {
        "total", "DRAFT", "RUNNING", "DONE", "FAILED", "CANCELED"
    }


def test_the_page_is_cut_by_the_server(db, client, make_job) -> None:
    for index in range(5):
        make_job(f"Job {index}")
    db.commit()

    first = client.get("/jobs", params={"page": 1, "size": 2}).json()
    second = client.get("/jobs", params={"page": 2, "size": 2}).json()

    assert len(first["items"]) == 2
    assert len(second["items"]) == 2
    assert first["total"] == 5
    assert not {j["job_id"] for j in first["items"]} & {j["job_id"] for j in second["items"]}


def test_the_default_page_is_ten(db, client, make_job) -> None:
    """화면이 `size=10` 으로 부른다. 기본값이 그것과 달라야 할 이유가 없다."""
    for index in range(12):
        make_job(f"Job {index}")
    db.commit()

    assert len(client.get("/jobs").json()["items"]) == 10


def test_the_error_comes_from_the_job_row(db, client, make_job) -> None:
    """우리가 Job 을 닫은 사유다. 없으면 사용자는 다시 누른다."""
    make_job("닫힌 Job", status="FAILED", msg="ardp-extractor/main 의 run 이 전부 실패했다")
    db.commit()

    item = client.get("/jobs").json()["items"][0]

    assert item["issues"]["error"] == "ardp-extractor/main 의 run 이 전부 실패했다"


def test_the_newest_job_comes_first(db, client, make_job) -> None:
    older = make_job("먼저 만든 것")
    newer = make_job("나중에 만든 것")
    db.commit()

    ids = [item["job_id"] for item in client.get("/jobs").json()["items"]]

    assert ids.index(newer) < ids.index(older)


def test_details_answers_the_same_five_cells(db, client, make_job, make_runs) -> None:
    job_id = make_job("펼친 Job")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    db.commit()

    body = client.get(f"/jobs/{job_id}/details").json()

    assert body["job_id"] == job_id
    assert [s["id"] for s in body["stages"]] == [
        "ingest", "extract", "semantic", "relation", "package"
    ]
    assert body["stages"][0]["done"] == 3


def test_details_of_an_unknown_job_is_404(client) -> None:
    assert client.get("/jobs/999999/details").status_code == 404


def test_a_job_without_runs_still_has_a_progress_time(db, client, make_job) -> None:
    """run 이 없으면 기준 시각이 Job 생성 시각이다. `null` 이면 화면이 빈칸을 그린다."""
    make_job("아직 아무것도 없는 Job", status="DRAFT")
    db.commit()

    item = client.get("/jobs").json()["items"][0]

    assert item["progress"]["at"] is not None
    assert item["progress"]["percent"] == 0
```

- [ ] **Step 2: 실패를 확인한다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync pytest integration-tests/test_job_list_api.py -v
```

Expected: FAIL — `GET /jobs` 가 405 나 404 다 (라우트가 없다).

- [ ] **Step 3: 라우트 둘을 더한다**

`src/api.py:36` 의 import 를 고친다. 지금은 `Run` · `RunEdge` · `RunStatus` 만 읽는다.

```python
from .adapters.transitions import JobProgress, Transitions, connect
...
from .state import Job, JobStatus, Run, RunEdge, RunStatus
```

`start_job` 아래, `read_job` 위에 넣는다.

```python
    @app.get("/jobs", tags=["job"])
    def list_jobs(q: str = "", state: str = "", page: int = 1, size: int = 10) -> Any:
        """목록 — 검색 · 상태 필터 · 페이지 · 상태별 건수.

        행마다 단계 다섯 칸을 함께 싣는다. 접힌 카드도 그 칸을 그리므로 따로
        받게 하면 화면이 목록 한 번에 열 요청을 더 보낸다. 진행은 `job_id` 를
        묶어 «한 질의»로 만든다 (`job_progress`).

        `state` 라는 이름에 `JobStatus` 값이 오는 것은 화면이 이미 그 이름으로
        부르고 있어서다 (`lib/api/jobs.ts`). 어휘를 맞추는 것은 mock 을 걷어낼
        때 같이 한다.
        """
        with open_repo() as repo:
            jobs, total = repo.list_jobs(
                q=q or None, state=state or None, page=page, size=size
            )
            ids = [job.job_id for job in jobs]
            progress = repo.job_progress(ids)
            activity = repo.job_activity(ids)
            by_status = repo.count_jobs_by_status()

        return {
            "total": total,
            "counts": _counts(by_status),
            "items": [
                _job_row(job, progress.get(job.job_id), activity.get(job.job_id))
                for job in jobs
            ],
        }
```

`read_job_runs` 아래에 넣는다.

```python
    @app.get("/jobs/{job_id}/details", tags=["job"])
    def read_job_details(job_id: int) -> Any:
        """펼친 카드 한 건의 단계 다섯 칸. 목록과 «같은» 모양이다.

        목록이 이미 싣는데 따로 두는 이유 — 사람이 펼친 한 건만 짧은 주기로
        갱신하는 자리가 필요하다. 목록 전체를 다시 받으면 그 폴링이 열 건을 만든다.
        """
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            progress = repo.job_progress([job_id])

        found = progress.get(job_id)
        return {"job_id": job_id, "stages": found.stages if found else []}
```

파일 아래쪽 `_run_row` 옆에 헬퍼 둘을 더한다.

```python
def _job_row(job: Job, progress: JobProgress | None, at: Any) -> dict:
    """목록 한 행.

    진행률의 기준 시각은 run 이 없으면 Job 생성 시각이다 — `null` 을 내보내면
    화면이 빈칸을 그리고, 사람은 값이 안 온 것으로 읽는다.
    """
    moved = at or job.created_at
    return {
        "job_id": job.job_id,
        "title": job.title,
        "status": job.status.value,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "file_count": progress.file_count if progress else 0,
        "progress": {
            "percent": progress.percent if progress else 0,
            "at": moved.isoformat() if moved else None,
        },
        "current_stage": progress.current_stage if progress else None,
        "issues": {
            "error": job.status_msg,
            "failed_files": progress.failed_files if progress else 0,
        },
        "stages": progress.stages if progress else [],
    }


def _counts(by_status: dict[str, int]) -> dict[str, int]:
    """상태별 건수. **없는 상태도 0 으로 채운다.**

    키가 빠지면 화면의 칩이 사라지고, 사람은 그 상태의 Job 이 없는 것이 아니라
    기능이 없다고 읽는다.
    """
    out = {status.value: by_status.get(status.value, 0) for status in JobStatus}
    return {"total": sum(out.values()), **out}
```

- [ ] **Step 4: 계약 표에 한 줄을 더한다**

`contracts/interface.md` 의 `OR-IF-005` 줄 바로 아래에 넣는다.

```markdown
| `OR-IF-008` | Job 목록 조회 | `ardp-app-orchestrator` | 화면 Job 목록 — 검색 · 상태 필터 · 페이지 · 상태별 건수 | HTTP | GET | `GET /jobs?q=&state=&page=&size=` · `GET /jobs/{job_id}/details`. 행마다 화면 다섯 칸(`ingest`·`extract`·`semantic`·`relation`·`package`)을 싣는다. 진행은 **저장하지 않고 조회 때 만든다** — `ardp.orc_run` «최신 시도»의 집계다. 단계 분모는 「그 단계까지 살아온 파일 수」이고 `relation` 만 `n(n-1)/2` Pair 다. `n-file` 단계는 도는 «동안»의 값을 받을 자리가 없어 0% 아니면 100% 다. 설계: [`docs/design/0002`](../docs/design/0002-job-list-and-detail-query.md) |
```

- [ ] **Step 5: 통과를 확인한다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync pytest integration-tests/test_job_list_api.py -v
uv run --no-sync pytest tests/unit integration-tests -q
uv run --no-sync ruff check src integration-tests
uv run --no-sync ruff format --check src integration-tests
cd ../..
uv run --no-sync pytest tests/architecture -q
```

Expected: 새 검사 전부 PASS. 루트 아키텍처 검사는 **새로 깨지는 것이 없어야** 한다 — 이미 실패하던 4건은 그대로다. 실패 목록이 달라졌으면 멈추고 확인한다.

- [ ] **Step 6: 손으로 한 번 본다**

```bash
cd backend/ardp-app-orchestrator
uv run --no-sync python -m src serve &
curl -s 'http://localhost:3071/jobs?page=1&size=3' | python -m json.tool
```

칸 다섯 개의 `id` 가 `ingest`·`extract`·`semantic`·`relation`·`package` 순인지, `counts` 에 다섯 상태가 다 있는지 눈으로 본다. 확인 후 프로세스를 내린다.

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/api.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_list_api.py \
        contracts/interface.md
git commit -m "feat : Job 목록·상세 라우트 — GET /jobs · GET /jobs/{job_id}/details"
```

---

## 끝난 뒤

- `ardp-app-api` 중계와 프론트 mock 교체는 **다음 일**이다. 이 계획에 없다.
- `n-file` 세 칸이 0/100 인 것은 결함이 아니라 기록된 결정이다 (설계서 7장).
  그 칸이 움직이게 하려면 진행 보고 통로를 `contracts/interface.md` §2.2 에 더해야 하고,
  그것은 외주 컴포넌트 둘이 걸린 별개의 일이다.
- 계산이 SQL 안에 있으므로 **CI 에 Postgres 가 없으면 스펙 §5 의 규칙 여덟 개가
  한 번도 안 돈다.** 파이프라인을 만들 때 그 DB 를 잊지 않는다.
