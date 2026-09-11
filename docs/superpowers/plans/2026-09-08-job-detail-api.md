# Job 상세 화면 API 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Job 상세 화면의 세 판(수집 Pipeline 상태 · Connections · STEP 산출물)에 답할 API 셋을 `ardp-app-orchestrator` 에 만든다.

**Architecture:** 세 엔드포인트를 더한다. 집계는 이미 있는 `Transitions.job_progress()` 를 재사용하고, 커넥션·산출물만 새 질의 둘을 더한다. 그에 앞서 단계 식별자를 `cell_id`(`ardp-connector_main`)에서 `stage_id`(`ingest`)로 바꾼다 — 어휘를 먼저 하나로 만들어 두면 새 API 가 그 위에 얹힌다.

**범위는 `backend/ardp-app-orchestrator/` 하나다.** 프론트 · `.env` · `ardp-app-api` · `ardp-connector` · DDL 은 **한 줄도 안 건드린다.** 화면 전환은 이 계획 다음의 별도 작업이다 (맨 아래 「다음에 할 것」).

**Tech Stack:** Python 3.11 · FastAPI · psycopg3 · pytest

**Spec:** [`docs/superpowers/specs/2026-09-08-job-detail-api-design.md`](../specs/2026-09-08-job-detail-api-design.md)

## Global Constraints

- **소스 루트는 `src`.** 컴포넌트 «안»의 import 는 상대경로다. `import src…` 는 금지 (`tests/architecture/test_06`).
- **설정은 루트 `.env` 하나.** `os.environ` · `os.getenv` 금지. `pydantic-settings` 의 `BaseSettings` 를 쓴다. 키를 더하면 `.env.example` 에도 적는다.
- **DDL 은 이 계획에서 하나도 안 바뀐다.** 마이그레이션 파일을 만들지 않는다.
- **`ardp-connector` 는 코드도 DDL 도 계약도 안 건드린다.**
- 주석·문서·커밋 메시지는 한국어. 비유 어휘를 쓰지 않고 서술어로 끝나는 문장으로 쓴다. 강조는 `«»` 를 쓴다.
- **커밋 메시지에 `Co-Authored-By` · `Claude-Session` 꼬리말을 붙이지 않는다.** 제목 한 줄에 한 가지, 본문은 명사형 불릿.
- **`main` 에 직접 커밋하지 않는다.** 작업 전 `git switch -c feat/job-detail-api` 로 브랜치를 만든다.
- 테스트 명령은 전부 리포 루트에서 돈다.
  - 오케스트레이터: `make test-orchestrator`
  - 단위만: `UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" uv run --no-sync --package ardp-app-orchestrator --with pytest pytest backend/ardp-app-orchestrator/tests -q`
  - 통합만: 위 명령의 마지막 경로를 `backend/ardp-app-orchestrator/integration-tests` 로 바꾼다
- **통합 테스트는 WSL 도커의 전용 DB(포트 55434)를 쓴다.** `ARDP_TEST_PG_DSN` 이 없으면 통째로 skip 이다. skip 을 실패로 바꾸지 않는다.
- `uv run` 에 `--no-sync` 를 붙인다. 안 붙이면 extra 가 지워진다.

---

## 파일 구조

| 파일 | 책임 | 변경 |
|---|---|---|
| `backend/ardp-app-orchestrator/src/stages/table.py` | 파이프라인 표. 화면 칸 이름의 정본 | `cell_id` 계열 삭제 |
| `backend/ardp-app-orchestrator/src/adapters/transitions.py` | 저장소 질의 전부 | 진행 질의를 `stage_id` 로. 커넥션·산출물 질의 둘 추가 |
| `backend/ardp-app-orchestrator/src/views.py` | **신규.** 조회 응답 모델과 행 → dict 변환 | 신규 |
| `backend/ardp-app-orchestrator/src/api.py` | 라우트 | 라우트 셋 추가 |
| `backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py` | 표의 값 고정 | `cell_id` 검사 삭제 |
| `backend/ardp-app-orchestrator/integration-tests/conftest.py` | 픽스처 | `make_runs` 확장 · `make_connection` 추가 |
| `backend/ardp-app-orchestrator/integration-tests/test_job_list_api.py` | 목록·상세 라우트 | `id` 기대값 교체 |
| `backend/ardp-app-orchestrator/integration-tests/test_job_progress.py` | 진행 계산 | 상수 다섯 교체 |
| `backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py` | **신규.** 새 라우트 셋 | 신규 |

**이 표에 없는 파일은 건드리지 않는다.** 프론트 · `.env` · `ardp-app-api` · `ardp-connector` ·
`schema/ddl/` 은 전부 범위 밖이다.

---

## Task 1: `cell_id` 를 없애고 `stage_id` 를 응답 식별자로 쓴다

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/stages/table.py:112-140, 171-188`
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py:818-945`
- Test: `backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py`
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_progress.py`
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_list_api.py`

**Interfaces:**
- Consumes: 없음 (첫 작업)
- Produces:
  - `SCREEN_STAGES: tuple[str, ...]` = `("ingest", "extract", "semantic", "relation", "package")` — 이후 모든 작업이 `stage_id` 검증에 쓴다
  - `stages_of(stage_id: str) -> tuple[Stage, ...]` — 이미 있다. Task 3·4 가 쓴다
  - `Transitions.job_progress(job_ids)` 의 `stages[]` 항목이 `{"id": <stage_id>, "status", "percent", "counts"}` — Task 2 가 쓴다
  - `JobProgress.current_stage` 가 `stage_id`

- [ ] **Step 1: 브랜치를 만든다**

```bash
git switch -c feat/job-detail-api
```

- [ ] **Step 2: 단위 테스트를 고쳐 실패시킨다**

`backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py` 에서
`CELL_IDS` · `cell_id_of` import 와 그것을 쓰는 세 테스트(`test_a_cell_id_names_the_component_and_the_module` ·
`test_the_modules_of_one_cell_share_a_cell_id` · `test_the_cell_ids_are_five_in_pipeline_order`)를 지우고
아래 하나를 더한다. import 줄에서도 `CELL_IDS` 와 `cell_id_of` 를 뺀다.

```python
def test_the_screen_stages_are_five_in_pipeline_order() -> None:
    """단계는 여섯인데 화면 칸은 다섯이다. 패키저 둘이 한 칸으로 합쳐진다."""
    assert SCREEN_STAGES == ("ingest", "extract", "semantic", "relation", "package")
    assert [s.stage_id for s in stages_of("package")] == ["package", "package"]
    assert [s.module_nm for s in stages_of("package")] == ["bundling", "publishing"]


def test_the_query_arrays_no_longer_carry_cell_ids() -> None:
    """조회 질의는 `stage_id` 로 접는다. `cell_id` 는 없앴다."""
    arrays = as_arrays()
    assert "cell_ids" not in arrays
    assert arrays["stage_ids"] == [s.stage_id for s in PIPELINE]
```

- [ ] **Step 3: 실패를 확인한다**

Run:
```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" uv run --no-sync \
  --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py -q
```
Expected: FAIL — `test_the_query_arrays_no_longer_carry_cell_ids` 가 `"cell_ids" not in arrays` 에서 깨진다.

- [ ] **Step 4: `table.py` 에서 `cell_id` 계열을 지운다**

`SCREEN_STAGES`(`:112`) 는 그대로 둔다. 그 아래 `_SHARED_STAGE_IDS`(`:118`) · `cell_id_of`(`:125`) ·
`CELL_IDS`(`:140`) 를 통째로 지우고, `as_arrays()` 의 `"cell_ids"` 줄과 `__all__` 의
`"CELL_IDS"` · `"cell_id_of"` 도 지운다.

`as_arrays()` 는 이렇게 남는다.

```python
def as_arrays() -> dict[str, list]:
    """`PIPELINE` 을 조회 질의에 넘길 배열로 푼다.

    질의가 표를 «받는» 이유 — SQL 안에 `VALUES` 로 박으면 단계가 느는 날
    고칠 자리가 둘이 되고, 갈렸는지는 돌려 봐야 안다. 파라미터로 넘기면
    표가 곧 질의가 보는 것이다.

    배열의 길이가 하나라도 다르면 `unnest` 가 조용히 행을 잃는다 —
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

- [ ] **Step 5: 단위 테스트를 통과시킨다**

Run: Step 3 과 같은 명령
Expected: PASS

- [ ] **Step 6: 진행 질의를 `stage_id` 로 접는다**

`backend/ardp-app-orchestrator/src/adapters/transitions.py` 의 `job_progress()` 안에서
`cell_id` 를 전부 `stage_id` 로 바꾼다. 고칠 자리는 여섯이다.

1. `:818-819` — `unnest` 인자에서 `%(cell_ids)s::text[]` 와 컬럼 이름 `cell_id` 를 뺀다

```sql
            WITH stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(run_types)s::text[], %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, run_type, stage_id)
            ),
```

2. `:827` · `:844` — `counted` 의 `SELECT` 와 `GROUP BY` 에서 `s.cell_id,` 를 뺀다
3. `:869` — `cells` 의 `SELECT job_id, cell_id,` → `SELECT job_id, stage_id,`
4. `:885` — `GROUP BY job_id, cell_id` → `GROUP BY job_id, stage_id`
5. `:914` — `current` 의 `SELECT DISTINCT ON (job_id) job_id, cell_id` → `… job_id, stage_id`
6. `:923` · `:931` — 마지막 `SELECT` 의 `s.cell_id` → `s.stage_id`, `cur.cell_id AS current_stage` → `cur.stage_id AS current_stage`

그리고 결과를 담는 `:945` 를 고친다.

```python
                    "id": row["stage_id"],
```

- [ ] **Step 7: 통합 테스트의 기대값을 고친다**

`integration-tests/test_job_progress.py` 의 상수 다섯(`:25-29`)만 바꾼다. `s["id"]` 를 읽는
15곳은 키가 그대로라 따라온다.

```python
INGEST = "ingest"
EXTRACT = "extract"
SEM = "semantic"
REL = "relation"
PACKAGE = "package"
```

`:53` 의 인자 이름 `cell_id` 도 `stage_id` 로 바꾼다.

```python
def cell(view: JobProgress, stage_id: str) -> dict:
    return next(s for s in view.stages if s["id"] == stage_id)
```

`:307` 의 키 집합은 `{"id", "status", "percent", "counts"}` 그대로다 — 필드가 늘지 않는다.

`integration-tests/test_job_list_api.py` 는 `:19-23` 의 목록과 `:61` 의 값을 바꾼다.

```python
STAGE_IDS = ["ingest", "extract", "semantic", "relation", "package"]
```

`:58` · `:201` · `:216` 의 `CELL_IDS` 를 `STAGE_IDS` 로 바꾸고, `:61` 은 이렇게 된다.

```python
    assert item["stages"][1] == {
        "id": "extract",
        "status": "FAILED",
        "failed": 2,
    }
```

- [ ] **Step 8: 통합 테스트를 통과시킨다**

Run:
```bash
make test-orchestrator
```
Expected: PASS. `ARDP_TEST_PG_DSN` 이 없으면 통합분이 skip 인데, 그때는 WSL 도커의 전용 DB(55434)를 띄우고 다시 돌린다. skip 인 채로 다음 작업에 넘어가지 않는다.

- [ ] **Step 9: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/stages/table.py \
        backend/ardp-app-orchestrator/src/adapters/transitions.py \
        backend/ardp-app-orchestrator/tests/unit/test_stage_id_maps_the_screen.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_progress.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_list_api.py
git commit -m "♻️ refactor : 단계 식별자를 stage_id 로 교체

- cell_id_of · CELL_IDS · _SHARED_STAGE_IDS 삭제
- 진행 질의를 stage_id 로 접음
- ardp-packager_package 는 카탈로그에 없는 짝이었음"
```

---

## Task 2: `GET /jobs/{job_id}/steps/{stage_id}/pipeline`

**Files:**
- Create: `backend/ardp-app-orchestrator/src/views.py`
- Modify: `backend/ardp-app-orchestrator/src/api.py` (`create_app` 안, `read_job_details` 다음)
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py` (신규)

**Interfaces:**
- Consumes: `SCREEN_STAGES` · `Transitions.job_progress()` (Task 1)
- Produces:
  - `views.StageCounts` · `views.StagePipelineOut` — pydantic 모델
  - 라우트 `GET /jobs/{job_id}/steps/{stage_id}/pipeline`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

Create `backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py`:

```python
"""Job 상세 화면의 세 판 — 라우트 셋.

계산 규칙은 `test_job_progress.py` 가 덮는다. 여기서 보는 것은 그 위에 얹힌
응답 모양과 단계 범위, 페이지다.
"""

from __future__ import annotations

import pytest
from ardp_app_orchestrator.api import _postgres_repo, create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    """실제 라우터. 저장소가 자기 연결을 여므로 씨앗을 «커밋»해야 보인다."""
    settings = OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator:3071",
        callback_secret="테스트용",
    )
    return TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))


def test_the_pipeline_of_one_stage_is_the_details_cell(db, client, make_job, make_runs) -> None:
    """단계 한 칸의 상태별 run 수. `/details` 의 같은 칸과 값이 같아야 한다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=8)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/pipeline").json()

    assert body["job_id"] == job_id
    assert body["stage_id"] == "ingest"
    #: 8 완료 + 2 실패 = 10/10 이라 퍼센트는 100 인데 실패가 그것보다 앞선다.
    assert body["status"] == "FAILED"
    assert body["percent"] == 100
    assert body["counts"] == {
        "total": 10,
        "registered": 0,
        "requested": 0,
        "running": 0,
        "completed": 8,
        "failed": 2,
        "aborted": 0,
    }

    cell = next(
        s for s in client.get(f"/jobs/{job_id}/details").json()["stages"] if s["id"] == "ingest"
    )
    assert body["counts"] == cell["counts"]
    assert body["status"] == cell["status"]
    assert body["percent"] == cell["percent"]


def test_a_stage_without_runs_says_total_is_null(db, client, make_job, make_runs) -> None:
    """run 이 하나도 없으면 `total` 은 `null` 이다.

    0 으로 내면 화면이 0% 로 그리고, 사람은 「돌았는데 하나도 안 됐다」로 읽는다.
    「없다」와 「0건이다」는 다른 사건이다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/semantic/pipeline").json()

    assert body["status"] == "DRAFT"
    assert body["percent"] == 0
    assert body["counts"]["total"] is None
    assert body["counts"]["completed"] == 0


def test_an_unknown_stage_id_is_404(db, client, make_job) -> None:
    """모르는 칸 이름은 404 다. 빈 값을 주면 오타가 조용히 0 으로 보인다."""
    job_id = make_job("고객 상담 데이터 분석")
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/ardp-connector_main/pipeline").status_code == 404
    assert client.get(f"/jobs/{job_id}/steps/collect/pipeline").status_code == 404


def test_an_unknown_job_is_404(db, client) -> None:
    assert client.get("/jobs/999999/steps/ingest/pipeline").status_code == 404
```

- [ ] **Step 2: 실패를 확인한다**

Run:
```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" uv run --no-sync \
  --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py -q
```
Expected: FAIL — 네 테스트가 404 아닌 404(라우트 없음)로 깨진다. `test_an_unknown_stage_id_is_404` 는 우연히 통과할 수 있는데, 그것도 라우트가 없어서지 검사가 맞아서가 아니다.

- [ ] **Step 3: 응답 모델을 만든다**

Create `backend/ardp-app-orchestrator/src/views.py`:

```python
"""조회 응답의 모양.

**모델을 선언하는 이유** — `ardp-app-api` 는 컴포넌트의 `openapi.json` 을 그대로
중계하고(`swagger.py`), 프론트는 거기서 타입을 만든다. 라우트가 `-> Any` 면
스펙이 비고 화면은 `any` 를 쓴다.

모양을 새로 만들지 않는다. `counts` 는 `GET /jobs/{job_id}/details` 가 이미
내보내는 객체이고, 같은 여섯 수를 배열로 다시 내면 화면 한 곳이 같은 값을 두
방식으로 읽는다.
"""

from __future__ import annotations

from pydantic import BaseModel


class StageCounts(BaseModel):
    """단계 한 칸의 상태별 run 수. 키는 `ardp.orc_run.status` 를 소문자로 한 것이다.

    `total` 은 상태의 합이 아니라 «분모»다 — 그 단계까지 살아온 대상 수. 그 단계에
    run 이 하나도 없으면 `None` 이고, 그것이 「없다」와 「0건이다」를 가른다.
    """

    total: int | None
    registered: int
    requested: int
    running: int
    completed: int
    failed: int
    aborted: int


class StagePipelineOut(BaseModel):
    """`GET /jobs/{job_id}/steps/{stage_id}/pipeline` 의 응답.

    `/details` 의 `stages[]` 한 칸에 `job_id` 와 `stage_id` 를 앞에 붙인 것이다.
    """

    job_id: int
    stage_id: str
    #: `FAILED` · `DONE` · `RUNNING` · `DRAFT`. 퍼센트에서 파생시킨 «칸»의 표시
    #: 상태이고 `orc_run.status` 어휘가 아니다.
    status: str
    percent: int
    counts: StageCounts
```

- [ ] **Step 4: 라우트를 더한다**

`backend/ardp-app-orchestrator/src/api.py` 의 `read_job_details` 바로 아래에 넣는다.
import 는 파일 위쪽 기존 import 자리에 더한다.

**`response_model=` 을 반드시 준다.** 반환 애노테이션이 `-> Any` 라 그것 없이는 FastAPI 가
모양을 못 잡고 `openapi.json` 이 빈 채로 나간다 — 그러면 프론트는 계속 `any` 를 쓴다.
`-> Any` 를 유지하는 이유는 `_refuse()` 가 `JSONResponse` 를 돌려주기 때문이고, FastAPI 는
`Response` 를 그대로 받으면 검증을 건너뛴다.

`api.py:35` 에 `from .stages.table import PIPELINE, first_stage, next_stage` 가 이미 있다.
**그 줄에 더한다** — 같은 모듈을 새 줄로 다시 import 하면 lint 가 잡는다.

```python
from .stages.table import PIPELINE, SCREEN_STAGES, first_stage, next_stage
from .views import StagePipelineOut
```

```python
    @app.get(
        "/jobs/{job_id}/steps/{stage_id}/pipeline",
        tags=["job"],
        response_model=StagePipelineOut,
    )
    def read_stage_pipeline(job_id: int, stage_id: str) -> Any:
        """화면 칸 한 개의 상태별 run 수.

        `/details` 의 같은 칸과 값이 언제나 같습니다 — 집계가 한 자리에서 나옵니다.
        칸 하나만 짧은 주기로 갱신할 때 씁니다.

        모르는 `job_id` 나 `stage_id` 면 404 를 반환합니다. 빈 값을 주면 오타가
        조용히 0 으로 보입니다.
        """
        if stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            progress = repo.job_progress([job_id])

        found = progress.get(job_id)
        cell = next((s for s in found.stages if s["id"] == stage_id), None) if found else None
        if cell is None:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        return StagePipelineOut(
            job_id=job_id,
            stage_id=stage_id,
            status=cell["status"],
            percent=cell["percent"],
            counts=cell["counts"],
        )
```

- [ ] **Step 5: 통과를 확인한다**

Run: Step 2 와 같은 명령
Expected: PASS (4 passed)

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/views.py \
        backend/ardp-app-orchestrator/src/api.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py
git commit -m "✨ feat : 단계 한 칸의 파이프라인 상태 조회

- GET /jobs/{job_id}/steps/{stage_id}/pipeline
- 집계는 job_progress 재사용 — /details 와 값이 갈리지 않음
- 응답 모델 선언으로 openapi 에 모양이 실림"
```

---

## Task 3: `GET /jobs/{job_id}/connections`

**Files:**
- Modify: `backend/ardp-app-orchestrator/integration-tests/conftest.py` (픽스처 둘)
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py` (`job_progress` 다음에 메서드 추가)
- Modify: `backend/ardp-app-orchestrator/src/views.py`
- Modify: `backend/ardp-app-orchestrator/src/api.py`
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py`

**Interfaces:**
- Consumes: `first_stage()` (`stages/table.py`) · `_LATEST` 의 조인 방식 (`transitions.py:106`)
- Produces:
  - `Transitions.connection_progress(job_id: int) -> list[dict]` — 키는 `job_connection_id` · `connection_nm` · `connection_type` · `config` · `total` · `completed` · `failed` · `aborted`
  - `views.JobConnectionRow` · `views.JobConnectionsOut`
  - 픽스처 `make_connection(job_id, *, nm, connection_type, config, role="source") -> int`
  - `make_runs(..., job_connection_id=None)` 인자 추가

- [ ] **Step 1: 픽스처를 확장한다**

`backend/ardp-app-orchestrator/integration-tests/conftest.py` 의 `make_runs` 에
`job_connection_id` 인자를 더한다. 시그니처와 `INSERT` 만 바뀐다.

```python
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
        job_connection_id: int | None = None,
    ) -> str:
```

`INSERT` 를 이렇게 바꾼다.

```python
            db.execute(
                "INSERT INTO ardp.orc_run"
                " (run_id, attempt_seq, job_id, module_id, run_type, input_uri, status,"
                "  job_connection_id)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    last,
                    attempt_seq,
                    job_id,
                    int(row["module_id"]),
                    run_type,
                    f"/upload/{last}.pdf",
                    status,
                    job_connection_id,
                ),
            )
```

그리고 파일 끝에 픽스처 하나를 더한다.

```python
@pytest.fixture()
def make_connection(db):
    """Job 의 접속 정보 사본 한 줄을 놓는다.

    등록 API 를 거치지 않는다. 커넥터의 스캔까지 놓아야 해서 무엇을 보는 검사인지
    흐려진다. 조회 검사에는 행만 있으면 된다.
    """

    def _make(
        job_id: int,
        *,
        nm: str,
        connection_type: str = "ftp",
        config: dict | None = None,
        role: str = "source",
    ) -> int:
        from psycopg.types.json import Json

        row = db.execute(
            "INSERT INTO ardp.orc_job_connection"
            " (job_id, role, connection_nm, connection_type, config, secret)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING job_connection_id",
            (job_id, role, nm, connection_type, Json(config or {}), "비밀번호"),
        ).fetchone()
        return int(row["job_connection_id"])

    return _make
```

- [ ] **Step 2: 실패하는 테스트를 쓴다**

`integration-tests/test_job_detail_api.py` 끝에 더한다.

```python
def test_connections_count_the_first_stage_runs(
    db, client, make_job, make_runs, make_connection
) -> None:
    """커넥션별 수집 결과. 1단계 run 을 `job_connection_id` 로 접는다."""
    job_id = make_job("고객 상담 데이터 분석")
    nas = make_connection(
        job_id,
        nm="상담 NAS",
        connection_type="ftp",
        config={"host": "nas.company.internal", "port": 21, "base_path": "/ardp"},
    )
    voc = make_connection(
        job_id,
        nm="VOC PostgreSQL",
        connection_type="postgres",
        config={"host": "10.240.1.10", "port": 5432, "database": "voc"},
    )
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=7, job_connection_id=nas)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2, job_connection_id=nas)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=4, job_connection_id=voc)
    db.commit()

    items = client.get(f"/jobs/{job_id}/connections").json()["items"]

    assert items == [
        {
            "job_connection_id": nas,
            "connection_nm": "상담 NAS",
            "connection_type": "ftp",
            "config": {"host": "nas.company.internal", "port": 21, "base_path": "/ardp"},
            "total": 9,
            "completed": 7,
            "failed": 2,
            "aborted": 0,
        },
        {
            "job_connection_id": voc,
            "connection_nm": "VOC PostgreSQL",
            "connection_type": "postgres",
            "config": {"host": "10.240.1.10", "port": 5432, "database": "voc"},
            "total": 4,
            "completed": 4,
            "failed": 0,
            "aborted": 0,
        },
    ]


def test_connections_never_carry_the_secret(
    db, client, make_job, make_connection
) -> None:
    """비밀번호는 평문으로 저장돼 있다. 브라우저로 나가면 안 된다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_connection(job_id, nm="상담 NAS")
    db.commit()

    assert "비밀번호" not in client.get(f"/jobs/{job_id}/connections").text
    assert "secret" not in client.get(f"/jobs/{job_id}/connections").text


def test_connections_leave_out_the_destination(
    db, client, make_job, make_connection
) -> None:
    """목적지 사본은 이 카드가 아니다. 원천만 낸다."""
    job_id = make_job("고객 상담 데이터 분석")
    source = make_connection(job_id, nm="상담 NAS", role="source")
    make_connection(job_id, nm="배포 FTP", role="destination")
    db.commit()

    items = client.get(f"/jobs/{job_id}/connections").json()["items"]

    assert [i["job_connection_id"] for i in items] == [source]


def test_a_connection_without_runs_is_all_zero(
    db, client, make_job, make_connection
) -> None:
    """아직 안 돈 커넥션도 행으로 나온다. 빠지면 화면에서 사라진다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_connection(job_id, nm="상담 NAS")
    db.commit()

    item = client.get(f"/jobs/{job_id}/connections").json()["items"][0]

    assert (item["total"], item["completed"], item["failed"], item["aborted"]) == (0, 0, 0, 0)


def test_connections_of_an_unknown_job_is_404(db, client) -> None:
    assert client.get("/jobs/999999/connections").status_code == 404
```

- [ ] **Step 3: 실패를 확인한다**

Run:
```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" uv run --no-sync \
  --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py -q
```
Expected: FAIL — 다섯 중 넷이 404(라우트 없음)로 깨진다.

- [ ] **Step 4: 저장소 메서드를 더한다**

`backend/ardp-app-orchestrator/src/adapters/transitions.py` 의 `job_progress()` 다음에 넣는다.

```python
    def connection_progress(self, job_id: int) -> list[dict[str, Any]]:
        """Job 의 «원천» 커넥션별 1단계 결과.

        run 이 하나도 없는 커넥션도 0 으로 나옵니다 — `LEFT JOIN` 인 이유입니다.
        빠지면 화면에서 그 커넥션이 통째로 사라지고, 사람은 등록이 안 된 줄 압니다.

        `secret` 은 «내보내지 않습니다». 평문이라 나가면 그대로 샙니다.
        `config` 는 해석하지 않고 그대로 냅니다 — 모양은 유형이 정하고 유형별
        분기는 커넥터의 `drivers/` 안에서 끝납니다 (`ddl/003`).
        """
        first = first_stage()
        rows = self._conn.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (r.run_id) r.run_id, r.job_connection_id, r.status
                  FROM ardp.orc_run r
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                 WHERE r.job_id = %(job_id)s
                   AND c.component_nm = %(component_nm)s
                   AND m.module_nm = %(module_nm)s
                 ORDER BY r.run_id, r.attempt_seq DESC
            )
            SELECT jc.job_connection_id, jc.connection_nm, jc.connection_type, jc.config,
                   count(l.run_id)                                    AS total,
                   count(*) FILTER (WHERE l.status = 'COMPLETED')     AS completed,
                   count(*) FILTER (WHERE l.status = 'FAILED')        AS failed,
                   count(*) FILTER (WHERE l.status = 'ABORTED')       AS aborted
              FROM ardp.orc_job_connection jc
              LEFT JOIN latest l ON l.job_connection_id = jc.job_connection_id
             WHERE jc.job_id = %(job_id)s AND jc.role = 'source'
             GROUP BY jc.job_connection_id, jc.connection_nm, jc.connection_type, jc.config
             ORDER BY jc.job_connection_id
            """,
            {
                "job_id": job_id,
                "component_nm": first.component_nm,
                "module_nm": first.module_nm,
            },
        ).fetchall()
        return [
            {
                "job_connection_id": int(row["job_connection_id"]),
                "connection_nm": row["connection_nm"],
                "connection_type": row["connection_type"],
                "config": row["config"],
                "total": int(row["total"]),
                "completed": int(row["completed"]),
                "failed": int(row["failed"]),
                "aborted": int(row["aborted"]),
            }
            for row in rows
        ]
```

`first_stage` 를 파일 위쪽 `from ..stages.table import …` 에 더한다.

- [ ] **Step 5: 응답 모델과 라우트를 더한다**

`src/views.py` 에 더한다.

```python
class JobConnectionRow(BaseModel):
    """Job 의 원천 커넥션 한 줄과 1단계 결과.

    `config` 는 해석하지 않고 그대로 낸다 — 모양은 유형이 정한다 (`ddl/003`).
    `secret` 은 여기 없다. 평문이라 나가면 그대로 샌다.
    """

    job_connection_id: int
    connection_nm: str
    connection_type: str
    config: dict
    total: int
    completed: int
    failed: int
    aborted: int


class JobConnectionsOut(BaseModel):
    """`GET /jobs/{job_id}/connections` 의 응답."""

    job_id: int
    items: list[JobConnectionRow]
```

`src/api.py` 의 `read_stage_pipeline` 다음에 넣는다.

```python
    @app.get("/jobs/{job_id}/connections", tags=["job"], response_model=JobConnectionsOut)
    def read_job_connections(job_id: int) -> Any:
        """Job 의 «원천» 커넥션과 그 커넥션이 수집한 결과.

        단계 범위가 아니라 Job 범위입니다 — 커넥션은 Job 에 딸린 것이고, 다른
        단계에서 부르면 늘 빈 배열이 나올 경로를 둘 이유가 없습니다.

        run 이 없는 커넥션도 0 으로 나옵니다. 빠지면 화면에서 사라집니다.

        모르는 `job_id` 면 404 를 반환합니다.
        """
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            rows = repo.connection_progress(job_id)
        return JobConnectionsOut(job_id=job_id, items=rows)
```

import 에 `JobConnectionsOut` 을 더한다.

- [ ] **Step 6: 통과를 확인한다**

Run: Step 3 과 같은 명령
Expected: PASS (9 passed)

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-app-orchestrator/src/adapters/transitions.py \
        backend/ardp-app-orchestrator/src/views.py \
        backend/ardp-app-orchestrator/src/api.py \
        backend/ardp-app-orchestrator/integration-tests/conftest.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py
git commit -m "✨ feat : Job 의 원천 커넥션별 수집 결과 조회

- GET /jobs/{job_id}/connections
- 1단계 run 을 job_connection_id 로 접음, run 없는 커넥션도 0 으로 나옴
- secret 미포함, config 는 해석하지 않고 그대로"
```

---

## Task 4: `GET /jobs/{job_id}/steps/{stage_id}/outputs`

**Files:**
- Modify: `backend/ardp-app-orchestrator/integration-tests/conftest.py` (`make_runs` 인자 셋 추가)
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py`
- Modify: `backend/ardp-app-orchestrator/src/views.py`
- Modify: `backend/ardp-app-orchestrator/src/api.py`
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py`

**Interfaces:**
- Consumes: `SCREEN_STAGES` · `stages_of(stage_id)` (Task 1)
- Produces:
  - `Transitions.stage_outputs(job_id, stage_id, *, q, page, size) -> tuple[list[dict], int]`
  - `views.StageOutputRow` · `views.StageOutputsOut`
  - `make_runs(..., input_uri=None, output_uri=None, status_msg=None, completed_at=None)`

- [ ] **Step 1: 픽스처에 인자 넷을 더한다**

`integration-tests/conftest.py` 의 `make_runs` 를 이렇게 만든다. 앞 작업에서 더한
`job_connection_id` 는 그대로 둔다.

```python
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
        job_connection_id: int | None = None,
        input_uri: str | None = None,
        output_uri: str | None = None,
        status_msg: str | None = None,
        completed_at: str | None = None,
    ) -> str:
```

`INSERT` 를 이렇게 바꾼다.

```python
            db.execute(
                "INSERT INTO ardp.orc_run"
                " (run_id, attempt_seq, job_id, module_id, run_type, input_uri, status,"
                "  job_connection_id, output_uri, status_msg, completed_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    last,
                    attempt_seq,
                    job_id,
                    int(row["module_id"]),
                    run_type,
                    input_uri or f"/upload/{last}.pdf",
                    status,
                    job_connection_id,
                    output_uri,
                    status_msg,
                    completed_at,
                ),
            )
```

- [ ] **Step 2: 실패하는 테스트를 쓴다**

`integration-tests/test_job_detail_api.py` 끝에 더한다.

```python
def test_outputs_read_the_size_from_the_status_msg(db, client, make_job, make_runs) -> None:
    """산출물 한 줄. 크기는 커넥터가 콜백에 실어 준 값을 읽는다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(
        job_id,
        *CONNECTOR,
        status="COMPLETED",
        input_uri="/archive/2026/07/2146252.pdf",
        output_uri="s3://ardp/job/1/3/x/2146252.pdf",
        status_msg='{"size_bytes": 11310, "source_hash": "sha256:abc"}',
        completed_at="2026-07-28T21:41:58+09:00",
    )
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()

    assert body["total"] == 1
    assert body["page"] == 1
    item = body["items"][0]
    assert item["name"] == "2146252.pdf"
    assert item["input_uri"] == "/archive/2026/07/2146252.pdf"
    assert item["output_uri"] == "s3://ardp/job/1/3/x/2146252.pdf"
    assert item["status"] == "COMPLETED"
    assert item["size_bytes"] == 11310
    assert item["attempt_seq"] == 1
    assert item["completed_at"].startswith("2026-07-28T21:41:58")


def test_a_plain_status_msg_leaves_the_size_null(db, client, make_job, make_runs) -> None:
    """`status_msg` 는 `text` 이고 JSON 이라는 보장이 없다.

    실패 경로가 평문을 넣고, 컴포넌트가 객체를 보내면 `repr()` 이 씌워져 작은
    따옴표가 된다. SQL 에서 `::jsonb` 로 캐스팅하면 그 한 줄이 조회 전체를 500 으로
    만든다. 못 읽으면 `null` 이다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(
        job_id,
        *CONNECTOR,
        status="FAILED",
        status_msg="컴포넌트가 실패를 알림 (사유 없음)",
    )
    make_runs(
        job_id,
        *CONNECTOR,
        status="FAILED",
        status_msg="{'size_bytes': 11310}",
    )
    db.commit()

    items = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()["items"]

    assert [i["size_bytes"] for i in items] == [None, None]
    assert [i["output_uri"] for i in items] == [None, None]


def test_outputs_carry_every_run_not_only_the_completed(
    db, client, make_job, make_runs
) -> None:
    """실패·중단 행도 목록에 있다. `total` 은 그 단계의 run 전부다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=1)
    make_runs(job_id, *CONNECTOR, status="ABORTED", count=2)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()

    assert body["total"] == 6
    assert sorted(i["status"] for i in body["items"]) == [
        "ABORTED",
        "ABORTED",
        "COMPLETED",
        "COMPLETED",
        "COMPLETED",
        "FAILED",
    ]


def test_outputs_stay_inside_the_stage(db, client, make_job, make_runs) -> None:
    """다른 단계의 run 이 섞이지 않는다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=5)
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()["total"] == 2
    assert client.get(f"/jobs/{job_id}/steps/extract/outputs").json()["total"] == 5


def test_a_cell_of_two_modules_carries_both(db, client, make_job, make_runs) -> None:
    """`package` 한 칸은 봉인과 발행 둘이다. 둘 다 나온다."""
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, "ardp-packager", "bundling", status="COMPLETED", run_type="n-file")
    make_runs(job_id, "ardp-packager", "publishing", status="COMPLETED", run_type="n-file")
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/package/outputs").json()["total"] == 2


def test_outputs_show_only_the_latest_attempt(db, client, make_job, make_runs) -> None:
    """한 run 의 시도가 여럿이어도 한 줄이다. 시도 이력은 `/runs/{run_id}` 가 낸다."""
    job_id = make_job("고객 상담 데이터 분석")
    rid = make_runs(job_id, *CONNECTOR, status="FAILED", attempt_seq=1)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", attempt_seq=2, run_id=rid)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs").json()

    assert body["total"] == 1
    assert body["items"][0]["attempt_seq"] == 2
    assert body["items"][0]["status"] == "COMPLETED"


def test_outputs_filter_by_name_and_page(db, client, make_job, make_runs) -> None:
    """`q` 는 이름 부분일치, `total` 은 «거른 뒤»의 건수다."""
    job_id = make_job("고객 상담 데이터 분석")
    for i in range(1, 8):
        make_runs(
            job_id, *CONNECTOR, status="COMPLETED", input_uri=f"/archive/2146{250 + i}.pdf"
        )
    make_runs(job_id, *CONNECTOR, status="COMPLETED", input_uri="voc.consult_log")
    db.commit()

    page1 = client.get(f"/jobs/{job_id}/steps/ingest/outputs?page=1&size=5").json()
    assert page1["total"] == 8
    assert len(page1["items"]) == 5

    page2 = client.get(f"/jobs/{job_id}/steps/ingest/outputs?page=2&size=5").json()
    assert len(page2["items"]) == 3

    found = client.get(f"/jobs/{job_id}/steps/ingest/outputs?q=consult").json()
    assert found["total"] == 1
    #: 원천 «안»의 경로라 슬래시가 없다. 마지막 세그먼트가 통째로 이름이 된다.
    assert found["items"][0]["name"] == "voc.consult_log"


def test_a_page_past_the_end_still_reports_the_total(db, client, make_job, make_runs) -> None:
    """범위를 넘은 쪽도 `total` 은 실제 건수다.

    건수를 행에서 읽으므로 빈 쪽에서는 셀 것이 없다. 그때 0 을 내면 화면의 페이지가
    통째로 사라지고, 사람은 앞 쪽으로 돌아갈 길을 잃는다.
    """
    job_id = make_job("고객 상담 데이터 분석")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=8)
    db.commit()

    body = client.get(f"/jobs/{job_id}/steps/ingest/outputs?page=9&size=5").json()

    assert body["items"] == []
    assert body["total"] == 8
    assert body["page"] == 9


def test_outputs_of_an_unknown_stage_is_404(db, client, make_job) -> None:
    job_id = make_job("고객 상담 데이터 분석")
    db.commit()

    assert client.get(f"/jobs/{job_id}/steps/collect/outputs").status_code == 404
    assert client.get("/jobs/999999/steps/ingest/outputs").status_code == 404
```

- [ ] **Step 3: 실패를 확인한다**

Run:
```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" uv run --no-sync \
  --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/integration-tests/test_job_detail_api.py -q
```
Expected: FAIL — 새 테스트 아홉이 404(라우트 없음)로 깨진다.

- [ ] **Step 4: 저장소 메서드를 더한다**

`src/adapters/transitions.py` 의 `connection_progress()` 다음에 넣는다.

```python
    def stage_outputs(
        self, job_id: int, stage_id: str, *, q: str, page: int, size: int
    ) -> tuple[list[dict[str, Any]], int]:
        """화면 칸 한 개의 산출물 한 쪽. 목록과 «거른 뒤»의 건수를 함께 냅니다.

        1행이 run 한 건의 «최신 시도»입니다. 시도 이력은 `GET /runs/{run_id}` 가
        냅니다. 한 칸이 모듈 둘이면(`package`) 둘 다 섞여 나옵니다.

        `size_bytes` 는 여기서 안 읽습니다 — `status_msg` 는 `text` 이고 JSON 이라는
        보장이 없어 SQL 에서 캐스팅하면 평문 한 줄이 조회 전체를 깨뜨립니다.
        읽는 곳은 파이썬입니다 (`views.size_of`).
        """
        stages = stages_of(stage_id)
        rows = self._conn.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (r.run_id)
                       r.run_id, r.attempt_seq, r.input_uri, r.output_uri,
                       r.status, r.status_msg, r.completed_at, r.created_at
                  FROM ardp.orc_run r
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                 WHERE r.job_id = %(job_id)s
                   AND (c.component_nm, m.module_nm) IN (
                       SELECT * FROM unnest(%(components)s::text[], %(modules)s::text[])
                   )
                 ORDER BY r.run_id, r.attempt_seq DESC
            ),
            named AS (
                SELECT l.*, regexp_replace(l.input_uri, '^.*/', '') AS name FROM latest l
            ),
            hit AS (
                SELECT * FROM named
                 WHERE %(q)s = '' OR name ILIKE '%%' || %(q)s || '%%'
            )
            SELECT *, count(*) OVER () AS matched
              FROM hit
             ORDER BY completed_at DESC NULLS LAST, created_at DESC, run_id
             LIMIT %(size)s OFFSET %(offset)s
            """,
            {
                "job_id": job_id,
                "components": [s.component_nm for s in stages],
                "modules": [s.module_nm for s in stages],
                "q": q,
                "size": size,
                "offset": (page - 1) * size,
            },
        ).fetchall()
        total = int(rows[0]["matched"]) if rows else 0
        return [
            {
                "run_id": str(row["run_id"]),
                "attempt_seq": int(row["attempt_seq"]),
                "name": row["name"],
                "input_uri": row["input_uri"],
                "output_uri": row["output_uri"],
                "status": row["status"],
                "status_msg": row["status_msg"],
                "completed_at": row["completed_at"],
            }
            for row in rows
        ], total
```

`stages_of` 를 파일 위쪽 `from ..stages.table import …` 에 더한다.

**`total` 이 0 이 되는 경우가 하나 있다** — 쪽이 범위를 넘으면 행이 없어 `matched` 를
못 읽는다. Step 6 에서 라우트가 그것을 메운다.

- [ ] **Step 5: 크기 파서와 응답 모델을 더한다**

`src/views.py` 에 더한다. import 에 `json` 과 `datetime` 을 넣는다.

```python
def size_of(status_msg: str | None) -> int | None:
    """`status_msg` 에서 산출물 크기를 읽는다. 못 읽으면 `None`.

    커넥터는 `json.dumps({"size_bytes": …, "source_hash": …})` 를 보낸다
    (`services/collect.py`). 그런데 그 칸은 `text` 이고 JSON 이라는 «보장이 없다» —
    실패 경로는 평문을 넣고, 컴포넌트가 문자열 대신 객체를 보내면
    `_as_text`(`adapters/protocol.py`)가 `repr()` 을 씌워 작은따옴표가 된다.

    그래서 예외를 삼킨다. 여기서 500 을 내면 평문 한 줄이 산출물 목록 전체를
    못 보게 만든다.
    """
    if not status_msg:
        return None
    try:
        found = json.loads(status_msg)
    except (ValueError, TypeError):
        return None
    if not isinstance(found, dict):
        return None
    size = found.get("size_bytes")
    return size if isinstance(size, int) else None


class StageOutputRow(BaseModel):
    """산출물 한 줄 = run 한 건의 «최신 시도».

    `input_uri` 는 URI 가 아니라 원천 «안»의 경로다. FTP 는 `/archive/…`,
    PostgreSQL 은 `voc.consult_log` 처럼 유형마다 모양이 다르다. 어느 서버인지는
    `orc_run.job_connection_id` 가 안다.
    """

    run_id: str
    attempt_seq: int
    #: `input_uri` 의 마지막 세그먼트.
    name: str
    input_uri: str
    output_uri: str | None
    #: `ardp.orc_run.status` 그대로. 단계 칸의 표시 상태와 낱말이 겹치지만
    #: 가리키는 것이 다르다 — 이쪽은 run 한 건이다.
    status: str
    size_bytes: int | None
    completed_at: datetime | None


class StageOutputsOut(BaseModel):
    """`GET /jobs/{job_id}/steps/{stage_id}/outputs` 의 응답.

    `total` 은 «거른 뒤»의 건수다. 실패·중단 행도 들어 있고 그 행의 `output_uri` 는
    `None` 이다.
    """

    items: list[StageOutputRow]
    total: int
    page: int
    size: int
```

- [ ] **Step 6: 라우트를 더한다**

`src/api.py` 의 `read_job_connections` 다음에 넣는다. import 에
`StageOutputRow` · `StageOutputsOut` · `size_of` 를 더한다.

```python
    @app.get(
        "/jobs/{job_id}/steps/{stage_id}/outputs",
        tags=["job"],
        response_model=StageOutputsOut,
    )
    def read_stage_outputs(
        job_id: int,
        stage_id: str,
        q: str = "",
        page: int = Query(default=1, ge=1),
        size: int = Query(default=5, ge=1, le=100),
    ) -> Any:
        """화면 칸 한 개의 산출물 한 쪽.

        1행이 run 한 건의 «최신 시도»입니다. 시도 이력은 `GET /runs/{run_id}` 가
        냅니다.

        **성공만 내지 않습니다** — 실패·중단 행도 있고 그 행의 `output_uri` 는
        `null` 입니다. 「무엇이 안 나왔나」를 이 목록에서 못 보면 사람이 다른 화면을
        찾아 헤맵니다.

        `q` 는 이름 부분일치이고 `total` 은 거른 뒤의 건수입니다.

        모르는 `job_id` 나 `stage_id` 면 404 를 반환합니다.
        """
        if stage_id not in SCREEN_STAGES:
            return _refuse(404, f"모르는 단계: {stage_id!r}")
        with open_repo() as repo:
            if repo.job(job_id) is None:
                return _refuse(404, "모르는 job")
            rows, total = repo.stage_outputs(job_id, stage_id, q=q, page=page, size=size)
            #: 쪽이 범위를 넘으면 행이 없어 건수를 못 읽는다. 1쪽으로 다시 세어
            #: 채운다 — 0 으로 두면 화면의 페이지가 통째로 사라진다.
            if not rows and page > 1:
                _, total = repo.stage_outputs(job_id, stage_id, q=q, page=1, size=size)
        return StageOutputsOut(
            items=[
                StageOutputRow(
                    run_id=row["run_id"],
                    attempt_seq=row["attempt_seq"],
                    name=row["name"],
                    input_uri=row["input_uri"],
                    output_uri=row["output_uri"],
                    status=row["status"],
                    size_bytes=size_of(row["status_msg"]),
                    completed_at=row["completed_at"],
                )
                for row in rows
            ],
            total=total,
            page=page,
            size=size,
        )
```

- [ ] **Step 7: 통과를 확인한다**

Run: Step 3 과 같은 명령
Expected: PASS (18 passed)

- [ ] **Step 8: 오케스트레이터 검사를 통째로 돌린다**

Run: `make test-orchestrator`
Expected: PASS. 실패하면 Task 1 에서 놓친 `cell_id` 잔재를 먼저 찾는다.

- [ ] **Step 9: 커밋**

```bash
git add backend/ardp-app-orchestrator/src backend/ardp-app-orchestrator/integration-tests
git commit -m "✨ feat : 단계별 산출물 목록 조회

- GET /jobs/{job_id}/steps/{stage_id}/outputs — 이름 검색 · 페이지
- 1행은 run 의 최신 시도, 실패·중단 행도 포함
- 크기는 status_msg 를 파이썬에서 파싱, 실패하면 null"
```

---

## Task 5: 오케스트레이터 검사 마무리

**Files:** 없음 (확인만)

- [ ] **Step 1: 오케스트레이터 검사를 통째로 돌린다**

Run: `make test-orchestrator`
Expected: PASS. `ARDP_TEST_PG_DSN` 이 없어 통합분이 skip 이면 WSL 도커의 전용 DB(55434)를
띄우고 다시 돌린다. skip 인 채로 끝내지 않는다.

- [ ] **Step 2: lint 를 돌린다**

Run: `make lint`
Expected: PASS. `views.py` 가 새 파일이라 import 순서·줄 길이에서 걸리기 쉽다.

- [ ] **Step 3: 오케스트레이터 안의 `cell_id` 잔재를 찾는다**

Run:
```bash
grep -rn "cell_id\|ardp-connector_main\|ardp-packager_package"   backend/ardp-app-orchestrator --include=*.py --include=*.sql   | grep -v "\.venv" | grep -v "__pycache__"
```
Expected: 0줄.

- [ ] **Step 4: 밖으로 새는 변경이 없는지 확인한다**

Run: `git diff --stat main...HEAD --name-only`
Expected: 전부 `backend/ardp-app-orchestrator/` 로 시작한다. 다른 경로가 하나라도 있으면
되돌린다 — 이 계획의 범위가 아니다.

- [ ] **Step 5: 새 API 셋을 손으로 한 번 부른다**

오케스트레이터를 띄운다.

```bash
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv"   uv run --no-sync --package ardp-app-orchestrator   uvicorn src.api:create_app --factory --port 3071
```

개발서버 DB 의 실제 `job_id` 로 셋을 부른다 (포트는 5500 이다 — 5432 가 아니다).

```bash
curl -s localhost:3071/jobs/<job_id>/steps/ingest/pipeline | python -m json.tool
curl -s localhost:3071/jobs/<job_id>/connections            | python -m json.tool
curl -s "localhost:3071/jobs/<job_id>/steps/ingest/outputs?page=1&size=5" | python -m json.tool
```

Expected:
- `pipeline` 의 `counts` 가 `/jobs/<job_id>/details` 의 같은 칸과 값이 같다
- `connections` 응답 어디에도 비밀번호 문자열이 없다
- `outputs` 의 `total` 이 `pipeline` 의 `counts.total` 과 같다

- [ ] **Step 6: `openapi.json` 에 모양이 실렸는지 본다**

Run:
```bash
curl -s localhost:3071/openapi.json | grep -o "StagePipelineOut\|JobConnectionsOut\|StageOutputsOut" | sort -u
```
Expected: 셋 다 나온다. 하나라도 없으면 그 라우트의 `response_model=` 이 빠진 것이다.

- [ ] **Step 7: 브랜치를 올린다**

```bash
git push -u origin feat/job-detail-api
```

PR 은 만들지 않는다 — 화면 전환까지 묶을지 따로 갈지는 다음 작업에서 정한다.

---

## 다음에 할 것 — 이번 범위 밖

이 계획을 끝내도 **화면은 여전히 mock 을 본다.** 서버만 준비된 상태이고, 그래서 중간
어느 시점에도 화면이 안 깨진다. 남은 것은 이렇다.

| | 무엇 | 왜 미뤘나 |
|---|---|---|
| 프론트 전환 | `app/api/mock/orchestrator/**` 삭제 · `job-detail.ts` · `job-outputs.ts` 새 경로 · `resources/resources.tsx` 의 `case "collect"` → `case "ingest"` · 실행 상태 한국어 표 신규 | 오케스트레이터만 하기로 정함 |
| `.env` prefix | `ARDP_ORCHESTRATOR_PREFIX` 가 `/jobs/definitions` 라 게이트웨이 경로가 `/api/v1/jobs/definitions/jobs/12/steps/ingest/pipeline` 이 된다. `/orchestrator` 로 바꿔야 한다 | 프론트를 안 붙이므로 지금은 안 부딪힌다 |
| `make codegen` | 프론트 타입 생성. 이번에 선언한 응답 모델이 재료다 | 프론트를 안 건드림 |
| 「대상」 수치 확인 | Connections 의 「대상」이 86(스캔이 찾은 수)에서 72(등록 때 고른 수)로 바뀐다 | 화면에서 볼 때 확인 |

그리고 원래부터 범위 밖인 것들.

- `Run #12` 회차와 `reviewCount` — 정의가 없다
- 「제외」수치 — 커넥터의 스캔 선택 정보다. 필요해지면 등록 시 `orc_job_connection` 에 스냅샷하는 것이 첫 후보다
- 산출물의 «실제 파일» 목록 — `output_uri` 가 디렉터리 프리픽스일 수 있다. 지금은 run 1건을 산출물 1건으로 본다
- `orc_component_module.stage_id` 컬럼 승격 — API 가 똑같아서 나중에 얹어도 계약이 안 바뀐다
- `transitions.py:861-862` 의 `stage_id = 'package'` · `'relation'` 리터럴 — 계산 규칙이라 SQL 안에 있다. 개명하면 조용히 분모만 틀리는데, 이번에 개명하지 않으므로 손대지 않는다
- 실서버 `GET /jobs` 행에 없는 `issues` · `current_stage` · `scan` — 프론트 타입에만 있는 mock 산물이다
- `tools/dagsterctl.py:5` 의 `run ingest` — 실제 잡 이름(`dispatch_connector_main`)과 안 맞는 예시다
