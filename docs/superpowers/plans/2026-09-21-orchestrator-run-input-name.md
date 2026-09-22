# orc_run.input_name Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `ardp.orc_run` 에 `input_name` 컬럼을 추가해, 1단계 run 을 등록할 때 스캔 항목의 표시 이름을 복사하고 화면 API 가 그것을 내려준다.

**Architecture:** 값의 원천은 커넥터의 `ardp.con_scan_items.name` 이고, Job 등록 SQL 한 문장이 복사한다. 재스캔이 그 행을 삭제하므로 읽는 시점에 조인할 수 없어 등록 시점의 사본으로 둔다. 1단계 run 만 값을 갖고, 2단계 이후와 013 적용 이전 run 은 NULL 이다.

**Tech Stack:** PostgreSQL 16, psycopg 3, FastAPI, pydantic, pytest, uv, openapi-typescript

**Spec:** [docs/superpowers/specs/2026-09-21-orchestrator-run-input-name-design.md](../specs/2026-09-21-orchestrator-run-input-name-design.md)

## Global Constraints

- **브랜치를 먼저 만든다.** `main` 에 직접 커밋하지 않는다. 이 작업의 브랜치는 `feat/orchestrator-run-input-name` 이고 `main` 에서 딴다.
- **커밋 직전에 `commit-style` 스킬을 호출한다.** 제목 한 줄에 한 가지만 적고 본문은 명사형 불릿이다. `Co-Authored-By` 꼬리말을 넣지 않는다.
- **한국어 산문 문체.** 주석·docstring·커밋 메시지에 강조 기호 `«»` `「」` 와 줄표 `—` 를 쓰지 않는다. 서술어로 끝나는 완결된 문장으로 쓴다. 종결어미는 API 문서와 라우트 docstring 이 `~합니다`, 구현 주석과 테스트가 `~한다` 다.
- **주석과 docstring 은 1~3줄이다.** 긴 근거는 설계서의 절 번호를 가리킨다.
- **설정의 출처는 루트 `.env` 하나다.** `os.environ` 과 `os.getenv` 를 쓰지 않는다.
- **컴포넌트 안의 import 는 상대경로다.** `import src...` 는 금지다.
- **`uv run` 은 `--no-sync` 로 돈다.** 설치는 한 번만 하고, 그러지 않으면 `uv` 가 extra 를 제거한다.
- **통합 테스트 DB 는 전용 DB 다.** `postgresql://ardp:ardp@127.0.0.1:55434/orchestrator` 이고 픽스처가 `DROP SCHEMA ardp CASCADE` 를 실행한다. 개발서버 DB(`10.240.1.10:5500`)를 가리키면 안 된다.
- **도커는 WSL 안의 것만 쓴다.** Windows PATH 의 `docker` 는 Rancher Desktop 이라 죽는다. 모든 도커 명령을 `wsl -d Ubuntu-24.04 -e bash -lc "..."` 로 감싼다.
- **`run_identity` 를 고치지 않는다.** `run_id = uuid5(NS, "{job_id}:{module_id}:{job_connection_id}:{input_uri}")` 는 그대로다.

---

## File Structure

| 파일 | 책임 | 작업 |
|---|---|---|
| `backend/ardp-app-orchestrator/schema/ddl/013_run_input_name.sql` | 컬럼 1개와 주석 | 생성 (Task 1) |
| `backend/ardp-app-orchestrator/src/adapters/transitions.py` | `register_targets()` 의 등록 SQL, `to_run()` 의 행 매핑 | 수정 (Task 1, Task 2) |
| `backend/ardp-app-orchestrator/src/state.py` | `Run` 데이터클래스 | 수정 (Task 2) |
| `backend/ardp-app-orchestrator/src/api.py` | `DocumentLineageOut` 응답 모델과 `_document_lineage()` | 수정 (Task 3) |
| `backend/ardp-app-orchestrator/integration-tests/test_job_registration.py` | 등록 SQL 검사 | 수정 (Task 1) |
| `backend/ardp-app-orchestrator/tests/unit/test_run_input_name.py` | 행 매핑 검사 | 생성 (Task 2) |
| `backend/ardp-app-orchestrator/tests/unit/test_lineage_for_the_screen.py` | 화면 응답 검사 | 수정 (Task 3) |

Task 1 이 DB 와 등록 SQL 을 끝내고, Task 2 가 그 값을 파이썬 객체로 올리고, Task 3 이 화면 응답에 싣는다. 순서대로만 진행할 수 있다.

프론트 생성 타입(`frontend/packages/api-client/generated/orchestrator.schema.d.ts`)은 재생성하지 않는다. 이 엔드포인트를 읽는 화면이 아직 없고, `codegen:check` 가 `make check` 에 걸려 있지 않아 검사도 깨지지 않는다. 그 화면을 만드는 쪽이 `pnpm --filter @ardp/api-client codegen` 으로 같이 갱신한다.

---

## Task 0: 브랜치와 환경 준비

**Files:** 없음

- [ ] **Step 1: `main` 에서 브랜치를 만든다**

```bash
cd /d/workspace_py/AIRDP
git checkout main
git pull
git checkout -b feat/orchestrator-run-input-name
git branch --show-current
```

Expected: `feat/orchestrator-run-input-name`

- [ ] **Step 2: 통합 테스트 DB 를 띄운다**

```bash
wsl -d Ubuntu-24.04 -e bash -lc "cd /mnt/d/workspace_py/AIRDP/backend/ardp-app-orchestrator && docker compose up -d postgres"
wsl -d Ubuntu-24.04 -e bash -lc "docker ps --format '{{.Names}}\t{{.Ports}}' | grep 55434"
```

Expected: `0.0.0.0:55434->5432/tcp` 를 가진 컨테이너 1개가 보인다. 이름은 컴포즈가 폴더 이름에서 만든다.

> 이 WSL 세션을 붙잡아 두지 않으면 테스트 도중 컨테이너가 죽는다. 죽으면 같은 명령으로 다시 띄운다.

- [ ] **Step 3: 기준선을 확인한다**

```bash
cd /d/workspace_py/AIRDP
make test-orchestrator
```

Expected: 전부 통과한다. 여기서 이미 실패하는 것이 있으면 이 작업과 무관한 것이므로, 그 목록을 적어 두고 넘어간다. 마지막에 다시 비교한다.

---

## Task 1: DDL 013 과 등록 SQL 의 이름 복사

**Files:**
- Create: `backend/ardp-app-orchestrator/schema/ddl/013_run_input_name.sql`
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py:1444-1499` (`register_targets`)
- Test: `backend/ardp-app-orchestrator/integration-tests/test_job_registration.py`

**Interfaces:**
- Consumes: `ardp.con_scan_items.name` (커넥터 소유, NOT NULL text), `ardp.run_identity(uuid, bigint, bigint, bigint, text)`
- Produces: `ardp.orc_run.input_name` (nullable text). Task 2 의 `to_run()` 이 이 컬럼을 읽는다. `register_targets()` 의 시그니처와 반환값(`int`, 만든 run 수)은 바뀌지 않는다.

- [ ] **Step 1: 테스트 헬퍼 2개를 고친다**

`integration-tests/test_job_registration.py` 의 `_items()` 에 이름을 직접 주는 길을 낸다. 지금은 경로의 마지막 조각을 이름으로 쓰는데, Jira 는 경로에서 이름이 나오지 않는 경우를 검사해야 한다.

기존 `_items()` 전체를 아래로 교체한다.

```python
def _items(
    db,
    scan_id: int,
    paths: list[str],
    *,
    selected: bool = True,
    names: list[str] | None = None,
) -> None:
    """`names` 를 안 주면 경로의 마지막 조각이 이름이다. FTP 와 PostgreSQL 이 그렇다."""
    for index, path in enumerate(paths):
        name = names[index] if names else path.rsplit("/", 1)[-1]
        db.execute(
            "INSERT INTO ardp.con_scan_items (scan_id, source_path, name, is_selected)"
            " VALUES (%s, %s, %s, %s)",
            (scan_id, path, name, selected),
        )
```

기존 `_runs()` 의 SELECT 에 `input_name` 을 넣는다.

```python
def _runs(db, job_id: int) -> list[dict[str, Any]]:
    return db.execute(
        "SELECT input_uri, input_name, job_connection_id, run_id, status, run_type"
        "  FROM ardp.orc_run WHERE job_id = %s ORDER BY input_uri",
        (job_id,),
    ).fetchall()
```

- [ ] **Step 2: 실패하는 검사 3개를 쓴다**

같은 파일의 `# ── ① 선택된 항목만, 정확히 그만큼 ──` 절 끝, `test_unselected_items_do_not_become_runs` 다음에 붙인다.

```python
def test_the_item_name_is_copied_into_the_run(db) -> None:
    """화면이 표시할 이름을 등록 시점에 복사한다. 재스캔이 원본을 지우므로 조인할 수 없다."""
    scan_id = _scan(db, _connection(db, "ftp-dev"))
    _items(db, scan_id, ["/upload/2026/보고서.pdf"])

    made = _runs(db, _register(db, [scan_id]))
    assert [r["input_name"] for r in made] == ["보고서.pdf"]


def test_a_name_the_path_does_not_contain_survives(db) -> None:
    """Jira 는 source_path 가 이슈 키라 제목이 경로 어디에도 없다. 이 검사가 이번 변경의 이유다."""
    scan_id = _scan(db, _connection(db, "jira-dev"), source_path="XM")
    _items(db, scan_id, ["XM-1452"], names=["로그인 실패 시 재시도 정책"])

    made = _runs(db, _register(db, [scan_id]))
    assert [(r["input_uri"], r["input_name"]) for r in made] == [
        ("XM-1452", "로그인 실패 시 재시도 정책")
    ]


def test_two_scans_with_different_names_stay_one_run(db) -> None:
    """두 스캔 사이에 원천에서 제목이 바뀐 경우다. run 은 1건이고 나중 스캔의 이름이 남는다.

    이름을 SELECT 목록에 넣으면 DISTINCT 가 안 접어 행이 2개가 되고, 어느 쪽이
    남는지가 실행마다 달라진다. DISTINCT ON 이 그것을 막는다 (설계서 4.1).
    """
    connection_id = _connection(db, "jira-dev")
    first = _scan(db, connection_id, source_path="XM")
    second = _scan(db, connection_id, source_path="XM")
    _items(db, first, ["XM-1452"], names=["옛 제목"])
    _items(db, second, ["XM-1452"], names=["새 제목"])

    made = _runs(db, _register(db, [first, second]))
    assert len(made) == 1, "같은 커넥션의 같은 대상이 두 run 으로 갈라졌다"
    assert made[0]["input_name"] == "새 제목"
```

- [ ] **Step 3: 실패를 확인한다**

```bash
cd /d/workspace_py/AIRDP
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
  uv run --no-sync --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/integration-tests/test_job_registration.py -q \n  -k "item_name_is_copied or path_does_not_contain or different_names"
```

Expected: FAIL. `psycopg.errors.UndefinedColumn: column "input_name" does not exist` 가 나온다.

> 검사가 skip 으로 끝나면 DB 가 안 떠 있는 것이다. Task 0 의 Step 2 로 돌아간다.

- [ ] **Step 4: DDL 013 을 만든다**

`backend/ardp-app-orchestrator/schema/ddl/013_run_input_name.sql` 을 새로 만든다.

```sql
-- ══════════════════════════════════════════════════════════════════════
-- 013 — orc_run.input_name, 이 run 이 다루는 대상의 표시 이름
-- ══════════════════════════════════════════════════════════════════════
-- 화면은 원천 문서의 이름을 1단계 run 의 input_uri 로 표시해 왔다. FTP 는 경로의
-- 마지막 조각이 곧 이름이라 그것으로 충분했지만, Jira 는 input_uri 가 이슈 키
-- (XM-1452)여서 제목이 어디에도 없다.
--
-- 값의 원천은 con_scan_items.name 이고 등록 시점에 복사한다. 읽는 시점에 조인하지
-- 않는 이유는 재스캔과 스캔 삭제와 커넥션 삭제가 그 행을 지우기 때문이다. run 은
-- 남는데 이름만 사라지므로 조인은 답이 될 수 없다. 접속 정보를 orc_job_connection
-- 으로 복사한 것과 같은 판단이다.
--
-- 계산되는 값을 저장하지 않는다는 001 의 규칙 ②에 걸리지 않는다. 이 값은 나중에
-- 계산되지 않는다.
--
-- 1단계 run 만 값을 갖는다. 2단계 이후는 콜백이 만들고 스캔 항목이 없다.
-- 인덱스를 만들지 않는다. 표시 전용이라 조건으로 쓰이지 않는다.
--
-- 정본 설계는 docs/superpowers/specs/2026-09-21-orchestrator-run-input-name-design.md 다.
ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS input_name text;

COMMENT ON COLUMN ardp.orc_run.input_name IS
    '이 run 이 다루는 대상의 표시 이름이다. 등록 시점의 사본이라 원천이 바뀌어도 따라가지 않는다. 1단계 run 만 값을 갖고 NULL 은 해당 없음을 뜻한다.';
```

- [ ] **Step 5: 등록 SQL 을 고친다**

`src/adapters/transitions.py` 의 `register_targets()` 에서 `self._conn.execute(...)` 에 주는 SQL 문자열 전체를 아래로 교체한다. 파라미터 딕셔너리는 그대로 두고 손대지 않는다.

```sql
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, input_name,
                                  job_connection_id)
            SELECT DISTINCT ON (t.run_id)
                   t.run_id, 1, %(job_id)s, %(module_id)s,
                   %(run_type)s, %(registered)s, t.source_path, t.name,
                   t.job_connection_id
              FROM (
                    SELECT ardp.run_identity(%(ns)s::uuid, %(job_id)s, %(module_id)s,
                                             jc.job_connection_id, i.source_path) AS run_id,
                           i.source_path, i.name, i.scan_id, jc.job_connection_id
                      FROM ardp.con_scan_items i
                      JOIN ardp.con_scans s ON s.scan_id = i.scan_id
                      JOIN ardp.orc_job_connection jc
                        ON jc.job_id = %(job_id)s
                       AND jc.direction_type = 'source'
                       AND jc.origin_connection_id = s.connection_id
                     WHERE i.scan_id = ANY(%(scan_ids)s)
                       AND i.is_selected
                   ) t
             ORDER BY t.run_id, t.scan_id DESC
            ON CONFLICT DO NOTHING
              RETURNING run_id
```

- [ ] **Step 6: docstring 의 `DISTINCT` 설명 1줄을 고친다**

같은 메서드의 docstring 에서 아래 2줄을

```
        - `DISTINCT` 는 두 스캔에 같은 파일이 겹치는 경우다. 같은 `run_id` 가 되므로
          `ON CONFLICT` 도 접지만, 접힌다는 사실을 문장에 드러내 둔다
```

아래로 바꾼다. 나머지 줄은 손대지 않는다.

```
        - `DISTINCT ON (run_id)` 은 두 스캔에 같은 대상이 겹치는 경우다. 이름이 서로
          다를 수 있으므로 접는 기준을 명시하고, 나중 스캔의 이름을 남긴다
        - `input_name` 은 `scan_items.name` 의 사본이다. 재스캔이 원본을 지우므로
          읽는 시점에 조인할 수 없다 (설계서 2절)
```

- [ ] **Step 7: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
  uv run --no-sync --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/integration-tests/test_job_registration.py -q
```

Expected: PASS. 새 검사 3개를 포함해 이 파일 전체가 통과한다. 특히 기존 `test_a_file_in_two_scans_of_one_connection_becomes_one_run` 이 깨지지 않아야 한다. 그것이 `DISTINCT ON` 전환의 안전망이다.

- [ ] **Step 8: 커밋한다**

`commit-style` 스킬을 호출해 형식을 확인한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-app-orchestrator/schema/ddl/013_run_input_name.sql \
        backend/ardp-app-orchestrator/src/adapters/transitions.py \
        backend/ardp-app-orchestrator/integration-tests/test_job_registration.py
git commit
```

---

## Task 2: `Run.input_name` 과 행 매핑

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/state.py:223` (`Run.input_uri` 바로 다음)
- Modify: `backend/ardp-app-orchestrator/src/adapters/transitions.py:238` (`to_run()`)
- Test: `backend/ardp-app-orchestrator/tests/unit/test_run_input_name.py` (생성)

**Interfaces:**
- Consumes: Task 1 이 만든 `ardp.orc_run.input_name` 컬럼
- Produces: `Run.input_name: str | None`. Task 3 의 `_document_lineage()` 가 `root.input_name` 으로 읽는다.

- [ ] **Step 1: 실패하는 검사를 쓴다**

`backend/ardp-app-orchestrator/tests/unit/test_run_input_name.py` 를 새로 만든다.

```python
"""orc_run.input_name 이 Run 객체로 올라오는 경로만 본다.

DB 없이 행 매핑 하나를 본다. 실제 SQL 은 integration-tests 가 본다.
"""

from __future__ import annotations

from typing import Any

from ardp_app_orchestrator.adapters.transitions import to_run


def _row(**over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run_id": "11111111-0000-5000-8000-000000000001",
        "attempt_seq": 1,
        "job_id": 7,
        "module_id": 1,
        "status": "REGISTERED",
        "run_type": "1-file",
        "input_uri": "XM-1452",
    }
    row.update(over)
    return row


def test_the_name_comes_through() -> None:
    run = to_run(_row(input_name="로그인 실패 시 재시도 정책"))
    assert run.input_name == "로그인 실패 시 재시도 정책"


def test_a_row_without_a_name_is_none() -> None:
    """2단계 이후 run 과 013 이전에 등록된 run 이 이 모양이다."""
    assert to_run(_row()).input_name is None
```

- [ ] **Step 2: 실패를 확인한다**

```bash
cd /d/workspace_py/AIRDP
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
  uv run --no-sync --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/tests/unit/test_run_input_name.py -q
```

Expected: FAIL. `TypeError: Run.__init__() got an unexpected keyword argument 'input_name'` 이거나 `AttributeError: 'Run' object has no attribute 'input_name'` 이다.

- [ ] **Step 3: `Run` 에 필드를 더한다**

`src/state.py` 의 `Run` 에서 `input_uri: str` 바로 다음 줄에 넣는다. 기본값이 있으므로 이 자리가 가능하다.

```python
    #: 대상의 표시 이름. 등록 시점에 `con_scan_items.name` 을 복사한 값이다.
    #: 1단계 run 만 값을 갖고 `None` 은 해당 없음을 뜻한다 (ddl/013).
    input_name: str | None = None
```

- [ ] **Step 4: `to_run()` 에 매핑을 더한다**

`src/adapters/transitions.py` 의 `to_run()` 에서 `input_uri=row["input_uri"],` 바로 다음 줄에 넣는다.

```python
        input_name=row.get("input_name"),
```

- [ ] **Step 5: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
  uv run --no-sync --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/tests -q
```

Expected: PASS. 새 파일 2건을 포함해 단위 테스트 전체가 통과한다.

- [ ] **Step 6: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-app-orchestrator/src/state.py \
        backend/ardp-app-orchestrator/src/adapters/transitions.py \
        backend/ardp-app-orchestrator/tests/unit/test_run_input_name.py
git commit
```

---

## Task 3: 화면 응답의 `source_name`

**Files:**
- Modify: `backend/ardp-app-orchestrator/src/api.py:2364-2385` (`DocumentLineageOut`, `_document_lineage`)
- Test: `backend/ardp-app-orchestrator/tests/unit/test_lineage_for_the_screen.py`

**Interfaces:**
- Consumes: Task 2 의 `Run.input_name`
- Produces: `DocumentLineageOut.source_name: str | None`. 이 작업의 마지막 산출물이다.

- [ ] **Step 1: 테스트 픽스처에 이름을 넣는다**

`tests/unit/test_lineage_for_the_screen.py` 의 `_run()` 시그니처 마지막에 인자 1개를 더하고 `Run(...)` 에 넘긴다.

```python
def _run(
    run_id, comp, mod, status, input_uri, output_uri=None, msg=None, version=None, input_name=None
):
    return Run(
        run_id=run_id,
        job_id=JOB,
        module_id=MODULES[(comp, mod)],
        status=status,
        run_type=RunType.ONE_FILE if MODULES[(comp, mod)] <= 2 else RunType.N_FILE,
        input_uri=input_uri,
        input_name=input_name,
        output_uri=output_uri,
        status_msg=msg,
        component_id=MODULES[(comp, mod)],
        component_nm=comp,
        module_nm=mod,
        component_version=version,
        job_connection_id=9 if comp == "ardp-connector" else None,
    )
```

`RUNS` 의 `A_IN` 항목에만 이름을 준다. `B_IN` 은 013 이전 run 을 흉내 내도록 그대로 둔다.

```python
    A_IN: _run(
        A_IN,
        "ardp-connector",
        "main",
        RunStatus.COMPLETED,
        "/in/a.docx",
        "s3://ardp/job/7/3/a/a.docx",
        json.dumps({"size_bytes": 10, "source_hash": "sha256:aa"}),
        input_name="계약서 초안",
    ),
```

- [ ] **Step 2: 실패하는 검사를 쓴다**

같은 파일의 `# ── ① 문서 단위 ──` 절 안, `test_documents_follow_edges_from_the_root` 다음에 붙인다.

```python
def test_the_document_carries_the_display_name() -> None:
    """Jira 는 input_uri 가 이슈 키라 이름이 따로 없으면 화면에서 읽히지 않는다."""
    body = _client().get(f"/jobs/{JOB}/lineage/documents").json()
    docs = {d["source_id"]: d for d in body["documents"]}
    assert docs[A_IN]["source_name"] == "계약서 초안"
    assert docs[B_IN]["source_name"] is None, "013 이전에 등록된 run 은 이름이 없다"
```

- [ ] **Step 3: 실패를 확인한다**

```bash
cd /d/workspace_py/AIRDP
UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
  uv run --no-sync --package ardp-app-orchestrator --with pytest pytest \
  backend/ardp-app-orchestrator/tests/unit/test_lineage_for_the_screen.py -q -k display_name
```

Expected: FAIL. `KeyError: 'source_name'` 이다. 응답 모델에 그 필드가 없어서 직렬화에서 빠진다.

- [ ] **Step 4: 응답 모델에 필드를 더한다**

`src/api.py` 의 `DocumentLineageOut` 에서 `source_path` 필드 바로 다음에 넣는다.

```python
    source_name: str | None = Field(
        default=None,
        description="화면에 표시하는 이름입니다. 뿌리 run 의 `input_name` 이고, "
        "013 이전에 등록된 Job 은 `null` 이라 화면이 `source_path` 로 대체합니다",
    )
```

- [ ] **Step 5: `_document_lineage()` 가 값을 싣게 한다**

같은 파일의 `_document_lineage()` 반환에서 `source_path=root.input_uri,` 바로 다음 줄에 넣는다.

```python
        source_name=root.input_name,
```

- [ ] **Step 6: 통과를 확인한다**

```bash
cd /d/workspace_py/AIRDP
make test-orchestrator
```

Expected: PASS. 단위와 통합을 합쳐 전부 통과한다. Task 0 의 Step 3 에서 적어 둔 기존 실패가 있으면 그것만 남는다.

- [ ] **Step 7: 커밋한다**

`commit-style` 스킬을 호출한 다음 커밋한다.

```bash
cd /d/workspace_py/AIRDP
git add backend/ardp-app-orchestrator/src/api.py \
        backend/ardp-app-orchestrator/tests/unit/test_lineage_for_the_screen.py
git commit
```

- [ ] **Step 8: 전체 검사를 돈다**

```bash
cd /d/workspace_py/AIRDP
make check
```

Expected: Task 0 의 Step 3 에서 적어 둔 기존 실패 외에 새로 깨진 것이 없다.

> 루트 아키텍처 검사 4건은 `main` 에서 이미 실패하고 있을 수 있다. 이 작업이 만든 실패인지 아닌지는 `git stash` 후 다시 돌려 비교한다.

---

## 배포 메모

이 계획은 코드까지다. 개발서버 반영은 별개이고 순서가 있다.

1. `git pull`
2. `python -m src migrate` 로 013 을 적용한다
3. 컨테이너를 재시작한다

DDL 이 코드보다 먼저다. `to_run()` 은 컬럼이 없어도 견디지만 `register_targets()` 의 INSERT 는 컬럼 이름을 적으므로, 코드가 먼저 뜨면 Job 등록이 실패한다.

소스와 DDL 은 bind 마운트라 재빌드가 필요 없다. 의존성이 바뀌지 않는다. `--remove-orphans` 를 쓰지 않는다.
