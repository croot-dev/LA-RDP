# 0008 — ardp-handler: 상태 정의 · 범위 실행 · standby · 전송 회복력 (통합 작업계획)

> **상태: P0 완료, P1~ 미구현.** 대상은 **`ardp-handler`** (구 `ardp-app-orchestrator`, P0 에서 이름 변경).
> 기준 커밋 `9ea3986`. 회의(2026-10-26) 정리 사항과 앞선 제안(R1~R4 · F1~F6)을 하나로 합쳤다.
> 현재 흐름은 [handler-job-lifecycle.md](../handler-job-lifecycle.md) — **작업이 끝나면 그 문서를
> 새 이름 · 새 상태로 갱신한다**(P9). 작업은 전부 로컬 브랜치에서 하고 원격에 올리지 않는다.
> **`ardp-app-api` 는 설정 필드 이름만 바꾼다**(§2.3, 결정 2026-10-26) — 로직 · 라우팅 · 공개 경로는 그대로다.

---

## 0. 한 장 요약

### 무엇이 바뀌었나 — 앞선 제안 대비

| 앞선 제안 | 결정 (2026-10-26) | 이 계획 |
|---|---|---|
| 「까지만 · 이후 · 만」 세 API | **고정된 세 API 는 두지 않는다.** 이미 수행된 Job 에 대해 **from–to 로 단계 범위를 정해 이어서 다시 수행**. 결과가 있으면 덮어쓴다. 입력이 없으면 에러 | **범위 재수행** `POST /jobs/{job_id}/steps/rerun-range {from, to}` — 값은 retry 와 같은 칸 5개 (§3.1~3.3) |
| standby = 큐에서 빼고 대기 | **standby 는 칸 종류에 따라 둘** — 수집 · 추출 · 의미 분석은 **패스**(기존 결과로 자동 진행), 관계 분석 · 패키징은 **검수 대기**(사용자 승인 시 실행). **Job 별 칸 설정** | 상태 **`STANDBY`(검수 대기)** 하나만 신규. 패스 = `COMPLETED` 새 시도 행(output 복사) (§1 · §3.5) |
| 패스할 결과가 없으면? | **요청 자체를 거절**(409) | standby 를 켤 때 · 범위 재수행 요청 때 검사 (§3.3 · §3.5) |
| 이월 · 입력 업로드 | 하지 않음 | §5 |
| `ardp-app-orchestrator` → `ardp-handler` | — | **P0 완료** (§2) |
| R1~R4 · F6 · 취소 | 유지 | §5A · §6 |

### 단계

```mermaid
flowchart LR
    P0["P0 이름 변경 ✅"] --> P1["P1 상태 정의 (필수)<br/>전이표 · 검사 · 기존 실패 7건 · S"]
    P1 --> P2["P2 버그<br/>R1 한도 단위 · R4 타임아웃 · S"]
    P1 --> P3["P3 범위 재수행 from–to<br/>standby(pass/hold) · 기존 DB · L"]
    P2 --> P6["P6 회복력<br/>R2 백오프 · M"]
    P3 --> P7["P7 공정성 · 우선순위<br/>R3 · F6 · M"]
    P3 --> P8["P8 RUNNING 취소<br/>우리 쪽 취소 · M"]
    P3 --> P9["P9 문서 갱신<br/>handler-job-lifecycle"]
    P6 --> P9
    P7 --> P9
    P8 --> P9
```

| 단계 | 크기 | 계약 변경 | DDL |
|---|---|---|---|
| P0 이름 변경 | ✅ 완료 | 이름만 | `018` 카탈로그 이름 |
| P1 상태 정의 | S | 없음 | — |
| P2 R1 · R4 | S | 없음 | 없음 |
| P3 범위 재수행 · standby · 검수 | L | handler 절에 API | `019` — `orc_job` 컬럼 3개 · 색인 1개 |
| ~~P5 입력 업로드~~ | — | **하지 않음** | — |
| P6 R2 | M | 없음 | `020` (`not_before` · 라운드로빈 색인) |
| P7 R3 · F6 | M | 없음 | `020` 에 색인 |
| P8 취소 | M | 없음 — handler 안에서 끝남 | `021` (`aborted_at`) |
| P9 문서 | S | — | — |

---

## 1. 상태 정의 (필수) — 정본은 전이표, 집행은 테스트

> 결정 2026-10-26 — 상태 값은 **`STANDBY`(검수 대기) 하나만** 더한다. 사용자 검수를 요청하려면 「검수를 기다리는 것」이
> 상태로 따로 보여야 하기 때문이다. 나머지(범위 재수행 · 패스 · 긴급 정지)는 지금 있는 상태 · 컬럼 · 표로 표현한다.

### 1.1 Job 상태

| 상태 | 뜻 | 만드는 곳 | 닫혔나 |
|---|---|---|---|
| `DRAFT` | 등록만. 1단계 run 이 `REGISTERED` | `POST /jobs` | 아니오 |
| `RUNNING` | 열린 run 이 있다 (보낼 것 · 보낸 것 · 긴급 정지로 보류된 것) | start · 범위 재수행 · 승인 · retry · publish | 아니오 |
| **`STANDBY`** (신규) | **검수 대기** — 열린 run 이 전부 `STANDBY`. 사용자가 승인 · 반려해야 움직인다 | **`settle_job` 이 계산해 옮긴다** — 「열린 run 0 → DONE」 옆에 「열린 run 이 전부 STANDBY → STANDBY」 | 아니오 |
| `DONE` | 열린 run 0 | `settle_job` | 예 |
| `FAILED` | 열 수 없어 접음 (대상 0 · 앞단계 전부 실패 · 목적지 없음) | `abort_job` | 예 |
| `CANCELED` | 정의만 있고 쓰지 않는다 | — | — |

- **검수 요청 목록 = `status = STANDBY` 인 Job** — 지금 목록 API 의 `state` 필터로 그대로 걸러진다.
- `STANDBY` Job 은 삭제 409 (결정 5) — `RUNNING` 과 같이 막는다.
- 긴급 정지(`holds`)는 상태를 바꾸지 않는다 — Job 은 `RUNNING`, run 은 보류된 `REQUESTED`. 검수 대기와 섞이지 않는다.

```mermaid
stateDiagram-v2
    [*] --> DRAFT: POST /jobs
    DRAFT --> RUNNING: start
    RUNNING --> STANDBY: 열린 run 이 전부 STANDBY (settle_job)
    STANDBY --> RUNNING: 승인 — STANDBY run → REQUESTED
    STANDBY --> DONE: 반려 — STANDBY run → ABORTED, 열린 run 0
    RUNNING --> DONE: 열린 run 0 (settle_job)
    RUNNING --> FAILED: abort_job
    DONE --> RUNNING: 범위 재수행 · retry · publish (resume_job)
    FAILED --> RUNNING: 범위 재수행 · retry (resume_job)
    DRAFT --> [*]: DELETE
    DONE --> [*]: DELETE
    FAILED --> [*]: DELETE
```

### 1.2 run 상태 (시도 1회 = 행 1개)

| 상태 | 뜻 | 큐(`_CLAIMABLE`) | 열림(`RUN_OPEN`) | 시간 판정 |
|---|---|---|---|---|
| `REGISTERED` | Job 시작 전 대상 | ✗ | ✓ | ✗ |
| `REQUESTED` | 대기열 — 긴급 정지(`orc_job_hold`)가 걸리면 선점되지 않는다 | 보류 없을 때만 ✓ | ✓ | 보류 없을 때만 미전송 타임아웃 |
| **`STANDBY`** (신규) | **검수 대기** — standby 가 걸린 hold 칸에 도착. 큐 밖. 승인되면 `REQUESTED`, 반려되면 `ABORTED` | ✗ | ✓ | ✗ (아무리 오래 기다려도 안 접힘) |
| `RUNNING` | 컴포넌트에 보냄 (202) | ✗ | ✓ | 실행 타임아웃 |
| `COMPLETED` | 성공 — **콜백 성공, 또는 패스(기존 결과 채택)** | ✗ | ✗ | — |
| `FAILED` | 실패 (`retry_limit` · 설정 한도 안이면 다음 시도 행이 열림) | ✗ | ✗ | — |
| `ABORTED` | 반려 · 취소 | ✗ | ✗ | — |

| 표현할 것 | 쓰는 것 |
|---|---|
| **검수 대기 (hold 칸 standby)** | run 상태 **`STANDBY`** |
| **패스 (pass 칸 standby)** | 새 시도 행을 **`COMPLETED`** 로 넣고 `output_uri` 를 채택한 시도에서 복사, `status_msg = 'PASSED ← {run_id}#{attempt}'` — 검수 대상이 아니다 |
| **긴급 정지 (화면 「작업 중지」)** | 지금의 `orc_job_hold` + 보류된 `REQUESTED` — 그대로 |
| **재수행으로 연 시도** | 같은 `run_id`, `attempt_seq + 1`, **`retry_limit = 새 시도 + MAX_ATTEMPT − 1`** |
| **이번 재수행에서 이미 연 것인가** | 그 run 최신 시도의 `created_at ≥ orc_job.rerun_started_at` |

```mermaid
stateDiagram-v2
    [*] --> REGISTERED: 1단계 · Job 등록
    [*] --> REQUESTED: 다음 단계 열기 · 재수행 새 시도 · 재시도
    [*] --> STANDBY: 다음 단계 열기 — hold 칸 standby (검수 대기)
    [*] --> COMPLETED: 패스 — 새 시도 행을 COMPLETED 로 (output 복사)
    REGISTERED --> REQUESTED: activate
    STANDBY --> REQUESTED: 승인 (approve)
    STANDBY --> ABORTED: 반려 (reject)
    REQUESTED --> STANDBY: 실행 중 hold 칸 standby 켜기
    REQUESTED --> COMPLETED: 실행 중 pass 칸 standby 켜기 — 채택
    REQUESTED --> RUNNING: 202 · mark_running
    REQUESTED --> FAILED: 4xx · 5xx · 미전송 타임아웃
    RUNNING --> COMPLETED: 콜백 COMPLETED
    RUNNING --> FAILED: 콜백 FAILED · 실행 타임아웃
    RUNNING --> ABORTED: 취소 (P8)
    COMPLETED --> [*]
    FAILED --> [*]
    ABORTED --> [*]
```

### 1.3 전이 함수 표 — 이 표가 정본이다

| 전이 | 함수 | 조건부 UPDATE 의 `WHERE status` |
|---|---|---|
| Job DRAFT→RUNNING | `start_job` | `DRAFT` |
| Job RUNNING→DONE · →STANDBY | `settle_job` (열린 run 0 / 열린 run 이 전부 STANDBY) | `RUNNING` |
| Job STANDBY→RUNNING · →DONE | `approve_step` · `reject_step` (신규) 뒤 `settle_job` | `STANDBY` |
| Job RUNNING→FAILED | `abort_job` | `RUNNING` |
| Job DONE/FAILED→RUNNING | `resume_job` (범위 재수행 · retry · publish) | `DONE, FAILED` |
| run REGISTERED→REQUESTED | `activate` | `REGISTERED` |
| run 신규→STANDBY · REQUESTED→STANDBY | `_open`(hold 칸 standby) · `standby_runs` (신규) | 신규 INSERT / `REQUESTED` |
| run STANDBY→REQUESTED | `approve_step` (신규) | `STANDBY` |
| run STANDBY→ABORTED | `reject_step` (신규) | `STANDBY` |
| run 신규→COMPLETED · REQUESTED→COMPLETED | `pass_run` (신규 — 패스) | 신규 INSERT / `REQUESTED` |
| run REQUESTED→RUNNING | `mark_running` | `REQUESTED` ∧ 시도 |
| run →COMPLETED | `settle` (콜백) | `RUN_ACTIVE` ∧ 시도 |
| run →FAILED (+다음 시도) | `fail` | `RUN_ACTIVE` ∧ 시도 |
| run REQUESTED/RUNNING→ABORTED | `abort_runs` (P8) | `REQUESTED, RUNNING` |
| 닫힌 run 에 새 시도 (`attempt_seq + 1`) | `reopen_for_rerun`(신규, `retry_limit` 설정) · `retry_failed` · `republish` | 최신 시도가 terminal |

**집행** — `tests/unit/test_state_transitions.py`(신규): `transitions.py` 의 모든 `UPDATE … SET status` · `INSERT … status`
를 모아 `(from, to)` 짝이 위 표에 있는지 검사한다. 표에 없는 전이가 생기면 깨진다.
**P1 에서 같이 고칠 것** — P0 때 확인한, main 에서도 실패하는 통합 테스트 7건(카탈로그 7↔8 · 진행률 3 · 보류 1 · 계보 1).

---

## 2. P0 — 이름 변경 `ardp-app-orchestrator` → `ardp-handler`

### 2.1 바뀌는 것 (526곳 · 108 파일)

| 묶음 | 내용 |
|---|---|
| 폴더 · 패키지 | `git mv backend/ardp-app-orchestrator backend/ardp-handler` · `pyproject.toml` `name` · 루트 `pyproject.toml` 워크스페이스 멤버(3) · `uv lock` 재생성 |
| Makefile | `MODULES` · `PKG_ardp-handler` · `test-orchestrator` → `test-handler` · `ui` 타겟의 venv 경로 |
| 빌드 · 배포 | `build/Dockerfile.orchestrator` → `Dockerfile.handler` · `.gitea/workflows/{ci,deploy}.yml` · `deploy/dagster/README.md` · `deploy/values/*` |
| compose | 서비스 `orchestrator-api` · `orchestrator-ui` · `orchestrator-migrate` → `handler-api` · `handler-ui` · `handler-migrate`, build context |
| 카탈로그 | `schema/ddl/018_handler_rename.sql`: `UPDATE ardp.orc_component SET component_nm='ardp-handler' WHERE component_nm='ardp-app-orchestrator'` — **경로와 `run_id` 는 숫자 id 라 데이터 영향 없음** |
| 코드 | `stages/table.py` `COMPONENT_NAMES` · `__main__.py` · `/health` 의 `component` 값 · `console.py` |
| 검사 | `tests/architecture`(`test_01` · `test_13` 의 컴포넌트 목록) · `backend/ardp-packager/tests/integration/conftest.py` · handler 자기 tests 의 경로 문자열 |
| 문서 | `CLAUDE.md`(1장 지도 · 표) · `contracts/interface.md`(21) · `README.md` · `docs/architecture.md` · `docs/architecture/meaning.toml` → `make arch-gen` |
| **안 바꾸는 것** | `docs/adr/*` · `docs/superpowers/*` · `docs/current-state-*` — 그날의 기록이다. 맨 위에 「2026-10-26 이후 `ardp-handler`」 한 줄만 |

### 2.2 테이블 접두사 `orc_` 는 유지한다

`ardp.orc_job` · `orc_run` … 을 `hdl_` 로 바꾸는 것은 **이번 범위 밖**이다. 접두사는 「소유 모듈」 표시(db-naming 스킬)라
바꾸는 것이 맞지만, 테이블 이름 변경은 006 처럼 큰 마이그레이션이고 다른 컴포넌트(packager 가 DB 를 직접 조회)가
같이 바뀌어야 한다. → §9 질문 1.

### 2.3 `.env` 키 — `ARDP_ORCHESTRATOR_*` → `ARDP_HANDLER_*` (결정 2026-10-26)

CLAUDE.md 5장 「키 이름 = 컴포넌트 이름」을 그대로 따른다. 키는 한 벌만 남긴다 — 두 벌(옛 키를 app-api 용으로 유지)은
같은 주소가 두 곳에 있어 한쪽만 고치면 어긋나므로 택하지 않았다.

| 옛 키 | 새 키 | 읽는 곳 |
|---|---|---|
| `ARDP_ORCHESTRATOR_URL` | `ARDP_HANDLER_URL` | `tools/dagsterctl.py` |
| `ARDP_ORCHESTRATOR_PORT` | `ARDP_HANDLER_PORT` | `docker-compose.yml` (handler-ui 공개 포트) |
| `ARDP_ORCHESTRATOR_PREFIX` | `ARDP_HANDLER_PREFIX` | **`ardp-app-api`** (공개 경로) |
| `ARDP_ORCHESTRATOR_CALLBACK_URL` | `ARDP_HANDLER_CALLBACK_URL` | handler(콜백 주소 조립) · **`ardp-app-api`**(중계 대상) |
| `ARDP_ORCHESTRATOR_CALLBACK_PORT` | `ARDP_HANDLER_CALLBACK_PORT` | `docker-compose.yml` (handler-api 공개 포트) |

**`ardp-app-api` 의 최소 수정** — 그 설정은 두 필드를 기본값 없는 필수 값으로 읽으므로, 키만 바꾸면 app-api 가 뜨지 않는다.

```diff
# backend/ardp-app-api/src/gateway/config.py
-    orchestrator_callback_url: str
-    orchestrator_prefix: str
+    handler_callback_url: str
+    handler_prefix: str
 …
-    ("orchestrator", "orchestrator_callback_url", "orchestrator_prefix"),
+    ("handler", "handler_callback_url", "handler_prefix"),
```

함께: `tools/export_api_schema.py`(2줄) · `tools/dagsterctl.py`(1줄) · `.env.example` · 로컬 `.env` · `docker-compose.yml`(포트 2줄) ·
app-api 의 README 표 · `ardp-app-api` 테스트에 같은 키가 있으면 그것도.

| 그대로 두는 것 | 이유 |
|---|---|
| 공개 경로 `/api/v1/jobs/definitions/*` (값) | 프론트가 이 경로를 부른다 — 키 이름만 바뀌고 값은 같다 |
| 프론트 생성 타입의 이름 `orchestrator` · `Orchestrator_` (`frontend/packages/api-client/scripts/generate-api-schema.mjs` 의 `name` · `namespace`) | 포털이 `orchestrator.schema.d.ts` 와 그 네임스페이스로 타입을 쓴다. 바꾸면 포털 소스가 바뀐다 — `dir` 만 `ardp-handler` 로. `pnpm codegen:check` 결과 동일 (P0 확인) |

app-api 라우팅 표의 «표시 이름»은 `handler` 로 바꿨다(Swagger 태그 · `/docs/specs/handler`). `tools/arch_from_code.py` 가
그 이름과 컴포넌트 이름의 어간이 같아야 모델을 그린다.

### 2.4 순서

이름 변경은 **다른 단계보다 먼저, 단독 커밋**으로 한다. 다른 사람이 `backend/ardp-app-orchestrator/` 를 고치는
동안 옮기면 그들의 변경이 충돌한다 — 로컬 작업이라도 main 을 다시 받을 때 같은 문제가 생기므로, P0 직후
`git pull` 로 한 번 맞추고 나머지를 시작한다. 완료 기준: `make install-modules` · `make doctor`(`[자기 환경]`) ·
`make check` · `make ui` 에서 센서 8 · 스케줄 1 이 보임.

---

## 3. P3 — 범위 재수행(from–to) · standby

> 결정 2026-10-26 — Job 안의 모듈을 따로따로 병렬로 돌리지 않는다. **이미 수행된 Job 하나**에 대해
> **from–to 로 단계 범위를 정해 그 범위를 이어서 다시 수행**한다. 범위의 단위는 **화면 칸 5개** — 기존
> `POST /jobs/{job_id}/steps/{stage_id}/retry` 와 같은 `stage_id` 어휘다. `package` 는 봉인 → 발행 둘을 늘 함께 돈다.
> **기존 DB 를 그대로 쓴다** — `run_id` 는 같고 `attempt_seq` 만 올린다. 더하는 것은 `orc_job` 컬럼 2개뿐이다.

### 3.1 모델

| | 파이프라인 실행 (지금) | **범위 재수행** |
|---|---|---|
| 대상 | 등록만 된 Job (`DRAFT`) | **이미 수행된 Job** (`DONE` · `FAILED`) · **검수 대기 Job** (`STANDBY`, 대기 칸 앞까지만 — §3.3) |
| API | `POST /jobs/{job_id}/start` | **`POST /jobs/{job_id}/steps/rerun-range {from, to}`** |
| 시작 | 첫 칸(ingest)의 등록 대상 | **`from` 칸의 첫 모듈** — 입력은 그 앞 모듈의 **이 Job 안** 문서별 최신 성공 결과 |
| 진행 | 끝까지 이어 달림 | `from` 부터 이어 달려 **`to` 칸의 마지막 모듈까지** — 그 뒤는 열지 않는다 |
| 결과가 있으면 | — | **덮어쓴다** — 같은 `run_id` 에 새 시도, 같은 산출물 자리 (§4) |
| standby | 적용 | **적용** — 범위 안의 standby 칸은 pass / hold (§3.4) |

`from` · `to` 는 `ingest · extract · semantic · relation · package` 중 하나이고 `from ≤ to` (칸 순서). 생략하면 `from` = `ingest`, `to` = `package`.
값이 표에 없거나 `from > to` 면 422 — `retry` 의 「모르는 단계」와 같은 규칙.

```text
칸 순서: ingest → extract → semantic → relation → package(봉인 → 발행)

POST /jobs/12/steps/rerun-range {"from": "extract",  "to": "package"}    추출부터 끝까지 다시
POST /jobs/12/steps/rerun-range {"from": "semantic", "to": "semantic"}   의미 분석만 다시
POST /jobs/12/steps/rerun-range {"from": "ingest",   "to": "extract"}    수집 · 추출만 다시 (뒤는 지난 결과 그대로)
POST /jobs/12/steps/rerun-range {"from": "package",  "to": "package"}    봉인 · 발행만 다시
```

범위 밖 뒤쪽 칸의 지난 결과는 **그대로 남는다** — 다시 돌릴지는 사용자가 정한다(따로 상태로 표시하지 않는다).

### 3.2 DB — `schema/ddl/019_rerun_range_standby.sql`

```sql
ALTER TABLE ardp.orc_job
    ADD COLUMN IF NOT EXISTS rerun_to_stage   text        NULL,   -- 범위의 끝 칸. NULL = 범위 없음(끝까지)
    ADD COLUMN IF NOT EXISTS rerun_started_at timestamptz NULL,   -- 이 재수행을 시작한 시각
    ADD COLUMN IF NOT EXISTS standby_stages   text[]      NOT NULL DEFAULT '{}';  -- standby 가 걸린 칸

-- 「열린 시도는 run 당 하나」에 STANDBY 를 넣는다 — 검수 대기 중인 run 에 재시도 · 재수행이 시도를 또 열지 못하게.
DROP INDEX IF EXISTS ardp.orc_run_one_open_attempt_idx;
CREATE UNIQUE INDEX orc_run_one_open_attempt_idx ON ardp.orc_run (run_id)
 WHERE status IN ('REGISTERED', 'REQUESTED', 'RUNNING', 'STANDBY');
```

| 필요한 판단 | 쓰는 것 |
|---|---|
| 어디서 멈추나 | `rerun_to_stage` — 성공한 run 의 칸이 이것이면 다음 칸을 열지 않는다 |
| 이 자식은 이번 재수행에서 이미 열었나 | 그 run 최신 시도의 `created_at ≥ rerun_started_at` → 이미 엶 / 아니면 새 시도로 다시 연다 |
| 재시도 횟수가 재수행 때문에 줄지 않게 | 새 시도의 **`retry_limit = 새 attempt_seq + MAX_ATTEMPT − 1`** (있는 컬럼 — `retry_failed` 와 같은 방식) |
| 어느 칸이 standby 인가 | `standby_stages` — 칸 이름 배열. 긴급 정지 표(`orc_job_hold`)와 섞지 않는다 |
| 검수 대기 | run 상태 `STANDBY` (상태 컬럼은 CHECK 가 없는 `text` 라 값만 늘어난다) |

> **`attempt_seq` 는 언제나 올라간다.** `-1` 같은 음수는 쓰지 않는다 — 「최신 시도 = 가장 큰 attempt_seq」(`run()` · 조회 · 계보)가
> 뒤집히고, 실패 시 `fail()` 이 여는 `attempt_seq + 1` 이 기존 시도와 부딪혀 재시도가 조용히 사라진다.

`rerun_to_stage` · `rerun_started_at` 은 다음 범위 재수행이 덮어쓴다. 파이프라인 실행(start)은 둘을 `NULL` 로 둔다 — 지금 동작 그대로.

### 3.3 요청 검사 — 거절하면 아무것도 바꾸지 않는다

```mermaid
flowchart TD
    REQ["POST /jobs/{job_id}/steps/rerun-range {from, to}"] --> V{"칸 이름이 표에 있나 · from ≤ to"}
    V -- 아니오 --> E422["422"]
    V -- 예 --> S{"Job 상태"}
    S -- DRAFT --> E409a["409 수행된 적 없는 Job — start 를 쓴다"]
    S -- RUNNING --> E409b["409 실행 중 — 끝난 뒤"]
    S -- STANDBY --> SB{"to 가 검수 대기 칸 앞이고<br/>대기 칸에 닿는 범위 재수행이 없나"}
    SB -- 아니오 --> E409f["409 검수 대기 칸과 겹침 — 승인 · 반려 후"]
    SB -- 예 --> PR
    S -- "DONE · FAILED" --> PR{"from 의 앞 모듈에 이 Job 의<br/>문서별 성공 결과(COMPLETED)가 있나<br/>(from = ingest 면 등록 대상)"}
    PR -- 없음 --> E409c["409 이전 컴포넌트 결과 없음 {from, needs}"]
    PR -- 있음 --> PS{"범위 안 pass-standby 칸마다<br/>도착할 문서의 기존 성공 결과가 있나"}
    PS -- 없는 문서 있음 --> E409d["409 패스할 결과 없음 {stage, missing}"]
    PS -- 다 있음 --> DS{"package 가 범위 안인데 목적지 사본이 없나"}
    DS -- 예 --> E409e["409 목적지 없음"]
    DS -- 아니오 --> GO["rerun_to_stage · rerun_started_at 기록 · Job RUNNING<br/>from 칸의 run 새 시도<br/>202 {reopened, opened, skipped}"]
```

- 앞 모듈 결과가 **일부 문서만** 있으면(1-file) 있는 문서만 돈다 — 응답 `skipped`. 결과가 «하나도» 없을 때만 409.
- `from` 이 n-file(relation · package)이면 앞 모듈 run 이 전부 terminal 이어야 한다 — DONE/FAILED Job 이면 이미 그렇다.
- **경합이 없다** — 이어 달리므로 한 모듈이 쓰는 동안 그 결과를 읽는 모듈이 동시에 돌지 않는다. 실행 중 Job 에는 새 요청이 409.
- **검수 대기 중 재수행** (결정 2026-11-09) — 대기 run 은 그대로 두고 그 앞 칸만 다시 돈다. 도는 동안 끝 칸 뒤 칸의 승인은 409. 끝 칸 뒤 칸을 승인하면 `rerun_to_stage` 를 비워 원래 진행을 끝까지 잇는다.
- 판(gov.json): Job 의 첫 판을 계속 쓴다(결정 4). 범위에 semantic 이 있는데 판이 없으면 그때 한 번 연다.

### 3.4 흐름 — 다시 열고, 이어 달리고, `to` 에서 멈춘다

```mermaid
flowchart TD
    EX["rerun-range 트랜잭션"] --> R1["from 칸의 첫 모듈: 앞 모듈의 문서별 최신 성공 시도마다<br/>run 이 있으면 새 시도(attempt_seq+1 · retry_limit) REQUESTED<br/>없으면 새로 연다 · n-file 은 Job 당 1건"]
    R1 --> RJ["resume_job: DONE/FAILED → RUNNING"]
    RJ --> SENS["센서가 보냄 → 컴포넌트가 같은 output 자리에 덮어씀 → 콜백"]
    SENS --> CR["close_run(run, 성공)"]
    CR --> TO{"run 의 칸 = rerun_to_stage 이고<br/>그 칸의 마지막 모듈인가"}
    TO -- 예 --> SJ["다음을 열지 않음 → settle_job → DONE"]
    TO -- 아니오 --> SB{"다음 칸에 standby? (§3.5)"}
    SB -- 아니오 --> EXIST{"자식 run 이 이미 있나"}
    EXIST -- 없음 --> NEW["새로 연다 (REQUESTED)"]
    EXIST -- "있음 · 최신 시도 created_at < rerun_started_at" --> RE["reopen_for_rerun — 새 시도 REQUESTED (덮어쓰기)"]
    EXIST -- "있음 · 이번 재수행에서 엶" --> SKIP["아무것도 (배리어 형제)"]
    NEW --> SJ2["settle_job"]
    RE --> SJ2
    SKIP --> SJ2
```

- `to` 에서 멈추는 자리는 `close_run` 하나다. 실패 확정 뒤 배리어 판정(`_open_barrier_after_failure`)도 `to` 를 넘지 않는다.
- `rerun_started_at` 이 `NULL`(파이프라인 실행 · 옛 Job)이면 「다시 열기」 갈래가 생기지 않는다 — 지금 동작 그대로.
- 범위 밖 «앞쪽» 칸은 손대지 않는다(입력으로만 쓴다).

### 3.5 standby — 칸별 pass / 검수 대기 (Job 별 설정)

> 추가 2026-11-13 (ddl/023) — **사용자 검토는 등록할 때 고른다.** `POST /jobs` 의 `review_stages`
> (`extract` · `semantic` · `relation` · `package`)에 든 칸은 종류와 무관하게 run 이 `STANDBY` 로 열린다.
> 아래 표의 pass / hold 는 `standby_stages` 의 동작이고 그대로다 — pass 는 범위 재수행이 쓴다. 같은 칸에
> 둘 다 걸리면 pass 가 우선이다. 승인 · 반려는 칸 전체와 run 단위(`run_ids`)를 모두 받는다.
> 규격은 `contracts/interface.md` `OR-IF-021`.

| 칸 | standby 를 켜면 |
|---|---|
| `ingest` · `extract` · `semantic` | **pass** — 컴포넌트를 부르지 않고 그 문서의 기존 성공 결과를 채택해 다음 칸으로 자동 진행. 새 시도 행을 `COMPLETED` 로 INSERT, `output_uri` 복사, `status_msg = 'PASSED ← {run_id}#{attempt}'` → 곧바로 `close_run(성공)`. **검수 대상 아님** |
| `relation` · `package` | **검수 대기** — run 이 `STANDBY` 로 열린다. 큐 밖. 사용자가 앞 단계 결과를 검수하고 **승인 → `REQUESTED`(큐 진입) / 반려 → `ABORTED`**. 열린 run 이 전부 STANDBY 면 Job 도 `STANDBY` |

```mermaid
flowchart TD
    NX["다음 칸에 도착 (범위 안)"] --> M{"그 칸이 standby_stages 에 있나"}
    M -- 아니오 --> RUN["§3.4 그대로 — 열거나 다시 연다 (REQUESTED)"]
    M -- "있음 · hold 칸" --> SB["STANDBY 로 연다 (n-file 은 배리어가 열릴 때)<br/>→ settle_job: 열린 게 STANDBY 뿐이면 Job STANDBY (검수 요청)"]
    SB --> U{"사용자 검수"}
    U -- 승인 --> AP["STANDBY → REQUESTED · Job → RUNNING<br/>다음 센서 틱에 전송"]
    U -- 반려 --> RJ["STANDBY → ABORTED · settle_job<br/>(열린 run 0 이면 DONE)"]
    M -- "있음 · pass 칸" --> PASS["pass_run: 그 문서(doc_id)의 최신 COMPLETED 시도를 찾아<br/>새 시도 행 COMPLETED (output 복사 · status_msg PASSED ← …)"]
    PASS --> REC["곧바로 close_run(성공) — 재귀 · 컴포넌트 호출 없음<br/>(이 칸이 to 면 여기서 멈춘다)"]
```

- **설정** — `PUT /jobs/{job_id}/steps/{stage_id}/standby {on: true|false}` → `orc_job.standby_stages` 에 넣거나 뺀다. 미리 · 실행 중 모두.
- **검사** — pass 칸을 켤 때, 그 칸에 도착할 문서 중 기존 성공 결과가 없는 것이 있으면 **409**. 아무것도 바꾸지 않는다.
- **실행 중에 켜면** — hold 칸: 그 칸의 `REQUESTED` → `STANDBY`. pass 칸: 그 칸의 `REQUESTED` 시도를 `COMPLETED`(채택)로 닫고 다음 칸으로. `RUNNING` 은 끝까지.
- **끄면** — 이후 도착분부터 그냥 실행한다. 이미 `STANDBY` 인 run 은 **승인 · 반려로만** 움직인다(설정을 끈다고 자동 승인되지 않는다).
- **검수 API** — `POST /jobs/{job_id}/steps/{stage_id}/approve` · `/reject` (retry 와 같은 `steps/{stage_id}` 규칙). 그 칸의 `STANDBY` run 전부가 대상이다.
  검수 대상은 «그 칸의 입력», 즉 앞 칸의 결과다 — 조회는 지금의 run · 계보 · 다운로드 API 를 쓴다(`GET /jobs/{job_id}/runs?status=STANDBY` 로 대기 건을 고른다).
- 선점~전송 사이에 STANDBY 로 바뀐 건은 `mark_running` 의 `WHERE status = REQUESTED` 가 0행이라 보내지 않는다 — `_sender` 가 보내기 직전 상태를 한 번 더 본다.
- **범위 + standby** — `{"from": "extract", "to": "package"}` + `semantic` standby(pass) + `package` standby(검수) → 추출을 다시 하고, 의미 분석은 지난 결과를 채택, 관계 분석을 다시, 그 결과를 사용자가 검수한 뒤 봉인 · 발행.
- **긴급 정지** — 지금의 `POST /jobs/{job_id}/holds`(화면 「작업 중지 / 재개」) 그대로. 상태를 바꾸지 않고 `REQUESTED` 를 선점에서만 뺀다 — 검수 대기와 다른 것이다.

### 3.6 API 정리

| API | 하는 일 |
|---|---|
| `POST /jobs/{job_id}/start` | 파이프라인 실행 (DRAFT → RUNNING) — 지금 그대로 |
| **`POST /jobs/{job_id}/steps/rerun-range`** `{from?, to?}` | **범위 재수행** — 수행된 Job 의 from~to 칸을 이어서 다시, 덮어쓰기 |
| `PUT /jobs/{job_id}/steps/{stage_id}/standby` `{on}` | 칸 standby 켜기/끄기 (pass / 검수 대기는 표가 정함) |
| `POST /jobs/{job_id}/steps/{stage_id}/approve` · `/reject` | **검수** — 그 칸의 `STANDBY` run 승인(→ 큐) · 반려(→ ABORTED) |
| `GET /jobs?state=STANDBY` · `GET /jobs/{job_id}/runs?status=STANDBY` | 검수 요청 목록 · 검수 대기 run (지금 API 의 필터에 값만 더함) |
| `POST /jobs/{job_id}/holds` · `DELETE …/holds/{stage_id}` | 지금 그대로 — 긴급 정지(화면 「작업 중지 / 재개」) |
| (조회) `GET /jobs/{job_id}` · 상세 | 칸마다 `standby: {on, kind}` · `rerun: {to, started_at}` 를 싣는다 |

기존 `POST /jobs/{job_id}/steps/{stage_id}/retry`(실패분만 새 시도) · `rerun`(새 Job) · `publish`(재발행)는 그대로 둔다.

### 3.7 변경 자리

| 파일 | 할 일 |
|---|---|
| `schema/ddl/019_rerun_range_standby.sql` | `orc_job` 컬럼 3개 · 부분 유니크 색인에 STANDBY (§3.2) |
| `src/state.py` | `RunStatus.STANDBY` · `JobStatus.STANDBY` · `RUN_OPEN` 에 STANDBY · `Job.rerun_to_stage · rerun_started_at · standby_stages` |
| `src/stages/table.py` | `Stage.standby: "pass" \| "hold"` · 칸 순서 비교(`from ≤ to`) · `stages_of(stage_id)` (이미 있음) |
| `src/adapters/transitions.py` | `start_rerun` · `reopen_for_rerun`(`retry_limit` 설정) · `pass_run` · `standby_runs` · `approve_step` · `reject_step` · `settle_job` 의 STANDBY 갈래 · 문서별 최신 성공 시도 조회(`doc_id`) · 「이번 재수행에서 열었나」(`created_at` 비교) |
| `src/stages/external.py` | `rerun_range()` · `close_run` 이 `to` 에서 멈춤 · `_open` 의 「있으면 다시 연다」 · standby 분기(pass 재귀 / hold → STANDBY) · `_sender` 의 보내기 직전 상태 확인 · `start_jobs` 의 판 조건 |
| `src/stages/assets.py` | 백필이 `rerun_to_stage` 를 넘지 않음 |
| `src/api.py` | §3.6 · 응답 확장 |
| 조회 (0002) | 칸 상태에 `STANDBY`(검수 대기) · 칸 `standby` · `PASSED ←` 시도는 «성공»으로 집계(이미 COMPLETED) |

---

## 4. 덮어쓰기 — 같은 Job 을 다시 돌릴 때

### 4.1 같은 run_id · 새 시도 — 덮어쓰기가 되는 이유

`run_id` 는 `(job, module, connection, input_uri)` 로 «계산»된다([external.py:543](../../backend/ardp-handler/src/stages/external.py#L543)).
같은 단계를 다시 돌리면 **같은 `run_id` 에 새 시도 행**(`attempt_seq + 1`)이 생기고, 산출물 자리(`run_prefix`)도 같아
S3 에서 **자연스럽게 덮어써진다**. 다음 단계는 `open_run(… ON CONFLICT DO NOTHING)` 이라 자식이 이미 있으면 다시 열지
않으므로, 범위 재수행 중에는 「자식 최신 시도의 `created_at` < `rerun_started_at`」이면 새 시도로 다시 연다(§3.4).

### 4.2 덮어쓰기의 함정

1. **산출물 이름이 실행마다 같아야 덮어써진다.** 우리는 `output_uri`(폴더)만 정하고, 파일 이름은 컴포넌트가 정한다. 이름에 시각 · 난수를 넣으면 옛 파일이 남고, 봉인(Job 프리픽스 전체를 읽음)이 **옛 것과 새 것을 같이 팩에 넣는다.**
   → **「성공 뒤 정리」** (결정 2026-10-26). 미리 비우면 새 시도가 실패했을 때 옛 결과까지 잃는다.

   ```text
   다시 열기      — 아무것도 안 지운다
   전송(202)     — mark_running 이 requested_at = 「이번 시도를 보낸 시각」
   콜백 FAILED   — 아무것도 안 지운다. 옛 결과가 남는다
   콜백 COMPLETED — run 폴더에서 «LastModified < 보낸 시각 − 1분» 인 객체만 지운다 → 그다음 settle · open_next
   ```

   - 지우는 자리가 콜백 안, 다음 단계를 열기 전이라 봉인이 옛 파일을 볼 틈이 없다. S3 오류면 콜백에 503(컴포넌트가 다시 보냄, 콜백은 멱등).
   - `ObjectStore.prune_older_than(prefix, before)` 신규. **gov.json 은 이름으로 제외**(보내기 전에 복사되므로 시각상 «옛 파일»이다).
   - **패스(채택) 시도는 아무것도 지우지 않는다** — 채택한 결과가 곧 그 파일이다.
2. **부모의 `output_uri` 가 바뀌면 자식의 `run_id` 가 바뀐다** — 옛 자식은 지난 결과로 남는다. 조회는 «문서별 최신 성공 시도»만 본다. 다음 단계를 다시 돌릴지는 사용자가 정한다 — 상태로 따로 표시하지 않는다(결정 2026-10-26).
3. **버전 원칙이 바뀐다.** 지금은 「재계산은 새 Job」(ddl/009 · `rerun`)이다. 이 기능은 같은 Job 안에서 덮어쓴다 — 이력은 시도 행 · 실행 행 · 간선에 남지만 파일은 마지막 것만. `rerun` · `publish` 는 그대로 둔다. CLAUDE.md · `contracts/interface.md` 에 구분을 적는다.
4. **동시 실행 금지**(409) — 두 실행이 섞이면 무엇이 덮어썼는지 알 수 없다.

---

## 5. P5 — 입력 업로드: **하지 않는다** (결정 2026-10-26)

앞 단계 결과가 없으면 실행 요청은 409 로 끝난다(§3.3). 업로드 경로(presigned PUT · 업로드 run 을 계보의
뿌리로 인정)는 만들지 않는다. 필요해지면 §4 위에 그대로 얹을 수 있다 — 지금 설계가 그 길을 막지 않는다.

## 5A. P8 — RUNNING 취소: 외주 구현과 무관하게 동작하게 만든다

### 5A.1 두 층으로 나눈다

| 층 | 무엇 | 외주 필요? |
|---|---|---|
| **우리 쪽 취소** (핵심) | handler 가 그 run 을 `ABORTED` 로 닫는다. 이후 그 run 의 콜백이 와도 결과를 쓰지 않고, 다음 단계도 열지 않고, 컴포넌트가 써 둔 파일은 지운다 | **아니오** |
| **컴포넌트에 전달** (선택) | 컴포넌트가 취소 엔드포인트를 열고 있으면 「버려라」를 보낸다 — 컴포넌트의 자원을 실제로 아낀다 | 컴포넌트마다 «있으면 쓴다» — **이번 범위 밖** (결정 2026-10-26: 우리 쪽 취소만 구현) |

**우리 쪽 취소만으로 사용자가 보는 결과는 완전하다** — 그 run 은 끝났고, 그 결과는 어디에도 안 쓰인다.
잃는 것은 «컴포넌트가 헛일을 끝까지 한다»는 자원 낭비뿐이다. 그래서 외주 일정과 무관하게 구현할 수 있다.

### 5A.2 흐름

```mermaid
sequenceDiagram
    autonumber
    actor U as 사용자
    participant A as handler-api
    participant DB as Postgres
    participant C as 컴포넌트

    U->>A: POST /jobs/{id}/cancel {stage_id: null | extract}
    Note over A,DB: 한 트랜잭션 — 상태만 바꾼다
    A->>DB: Job 전체 보류(orc_job_hold, module_id NULL) — REQUESTED 는 큐에서 빠짐
    A->>DB: RUNNING → ABORTED (status_msg = 사용자 취소, aborted_at = now)
    A->>DB: Job 은 RUNNING 그대로 (대기 — 다시 돌리려면 보류 해제 또는 범위 재수행)
    A-->>U: 200 {aborted: N, standby: M}
    Note over C: 컴포넌트는 취소를 모르고 끝까지 처리한다 (이번 범위)
    C->>A: (나중에) 그 run 의 콜백 COMPLETED/FAILED
    A->>DB: settle: 열린 시도 없음 → outcome=already (200 — 재시도 안 하게)
    A->>A: 늦게 온 산출물 정리 — run 폴더에서 취소 시각 이후 파일 삭제
```

### 5A.3 결정과 함정

| 항목 | 설계 |
|---|---|
| 상태 | 정의만 있고 안 쓰던 **`RunStatus.ABORTED` 를 여기서 처음 쓴다.** terminal · `RUN_OPEN` 아님. Job 상태 `CANCELED` 는 계속 쓰지 않는다 — 취소한 Job 은 전체 보류로 대기시키고(남은 RUNNING 이 끝나면 DONE) 범위 재수행으로 다시 돌릴 수 있게 한다 |
| 늦은 콜백 | `settle()` 은 이미 `RUN_ACTIVE` 만 보므로 `ABORTED` 시도에 온 콜백은 `already`(200)가 된다 — **코드 변경 없이** 맞다. 산출물 정리만 추가 |
| **동시 실행 한도 (함정)** | `ABORTED` 로 닫으면 `open_count`(RUNNING 수)에서 빠진다 → handler 는 자리가 났다고 보고 더 보낸다. 하지만 컴포넌트는 그 일을 아직 하고 있다(취소를 모르면). 그대로 두면 **취소할수록 컴포넌트에 과부하.** → `ABORTED` 이고 콜백이 아직 안 왔고 `aborted_at` 이 `EXECUTE_TIMEOUT` 안이면 **in-flight 로 계속 센다**(「좀비」). 컴포넌트가 취소를 확인(`cancelled: true`)했거나 콜백이 오면 셈에서 뺀다 |
| 다시 돌리기 | 지금 `reopen_stage` 는 `ABORTED` 가 있으면 409 다(「접은 Job 은 새 Job」). 범위 재수행(§3.3)은 `ABORTED` 도 다시 여는 대상에 넣는다 — 취소한 모듈을 범위로 다시 돌릴 수 있어야 한다. 단계 재실행(retry)은 지금처럼 거절 |
| 배리어 | 취소된 run 은 «성공 아님»이라 배리어 판정에서 실패와 같다 — `close_run(completed=False)` 와 같은 뒤처리. 단 **전체 취소면 Job 전체 보류가 걸려 있어 다음 단계 run 은 보류된 REQUESTED(대기)로 열린다** — §3.5 와 같은 규칙 |
| 계약 | **이번에는 컴포넌트 계약을 바꾸지 않는다.** handler 절에 「취소는 handler 안의 일이다 — 컴포넌트는 취소를 모르고 끝까지 처리하며, 그 콜백은 200 `already` 로 받고 결과는 버린다」를 적는다. 컴포넌트 전달(취소 엔드포인트 · `capabilities`)은 후속 |
| 우리 컴포넌트 | connector · governance · packager 의 취소 엔드포인트는 우리가 구현할 수 있다 — **별도 작업**으로 남긴다(각 컴포넌트 안의 일, handler 작업과 독립) |

DDL `022_cancel.sql`: `orc_run.aborted_at timestamptz NULL` · `orc_run.cancel_confirmed boolean NOT NULL DEFAULT false`.

---

## 6. P2 · P6 · P7 — 전송 쪽 수정 (앞선 제안 유지)

자세한 근거와 질의 스케치는 앞선 제안에서 그대로 옮긴다. standby 도입으로 바뀐 점만 표시한다.

| | 내용 | standby/실행과의 관계 |
|---|---|---|
| **R1 (P2, 버그)** | 한도는 `limit_for(stage.component)`(`dce` · `packager`)로 읽는데 처리 수는 모듈로 센다 ([external.py:134-137](../../backend/ardp-app-orchestrator/src/stages/external.py#L134-L137)). 같은 한도 키의 모듈을 합산(`open_count_in(module_ids)`). `has_work` · `run_submit` 두 곳. **packager 도 같은 문제** | 없음 |
| **R4 (P2)** | 모듈별 실행 타임아웃. **`.env` 키**: `ARDP_EXECUTE_TIMEOUT_MINUTES[_<KEY>[_<MODULE>]]` → `timeout_for()`, `expired()` 가 모듈별 한계 배열과 조인 | STANDBY · 보류된 REQUESTED 는 판정 대상 아님 |
| **R2 (P6)** | `orc_run.not_before` + `_CLAIMABLE` 조건 · 429 `Retry-After` 존중(지금은 읽는 곳이 없다) · 배치 첫 429 에서 멈춤 · 5xx 재시도에 지수 백오프+지터. ~~컴포넌트 서킷 브레이커 `orc_component_breaker`~~ — **넣었다가 뺐다 (2026-10-27).** 상태를 둘 표가 필요하고, 컴포넌트가 죽은 경우는 health 확인 · 미전송 타임아웃으로 이미 멈춘다. 202 뒤의 좀비 RUNNING 은 브레이커가 보지 못한다 | §3.4 점검 모드 |
| **R3 (P7)** | 같은 우선순위 층 안에서 Job 라운드로빈 — `LATERAL` 로 Job 별 상위 N 을 뽑아 `row_number` 순으로, 잠금은 바깥 CTE 에서 `FOR UPDATE OF r SKIP LOCKED`. 색인 `(module_id, job_id, created_at) WHERE status='REQUESTED'` | standby run 은 `REQUESTED` 가 아니라 자동 제외 — 「다른 큐에 영향 없음」이 여기서 성립 |
| **F6 (P7)** | 우선순위 조정 — **백엔드는 이미 있다**(`PUT /jobs/{id}/priority`). 큐 화면 `queue_next` 를 R3 정렬과 맞춤. 화면 작업은 별도 담당. aging 키만 열어 둠(기본 꺼짐) | — |
| **F4′ (P8)** | 이미 보낸 것(`RUNNING`) 취소 — §5A. 우리 쪽 취소(`ABORTED`)는 외주와 무관, 컴포넌트 전달은 선택 | standby 의 «보낸 것은 끝까지 돈다»를 사용자 관점에서 없앤다 |

---

## 7. 검사 계획 (`backend/ardp-handler/integration-tests/` · `tests/unit/`)

| 단계 | 검사 | 회귀로 지키는 사고 |
|---|---|---|
| P0 | `make check` · `make doctor`(`[자기 환경]`) · `make ui` 센서 8 · 스케줄 1 · `test_migrate_is_idempotent` | 이름이 반쯤 바뀐 채 카탈로그가 `ardp-app-orchestrator` 를 찾음 |
| P1 | `test_state_transitions` — 코드의 전이가 표 밖으로 나가면 실패 | 표에 없는 전이가 조용히 생김 |
| P2 | semantic RUNNING 이 relation 예산을 줄임 / 짧은 타임아웃 모듈만 스윕 | DCE 컨테이너에 한도 2배 |
| P3 | **범위 재수행** — from 칸만 다시 열고 to 에서 멈춤 · from=to (한 칸만) · from=ingest (to 까지만) · to=package (from 이후) · 같은 run_id 새 시도(덮어쓰기) · 다음 모듈 «있으면 다시 엶» · 배리어 형제 중복 없음 · 범위 밖 뒤쪽 결과 보존 / DRAFT 409 · 실행 중 409 · 입력 없음 409 · package 목적지 없음 409 · 일부 문서만 입력 있음 → 있는 것만(skipped) / **standby** — pass: 추출기를 안 부르고 의미 분석까지 감 · 채택 시도(COMPLETED, `PASSED ←`) 뒤 배리어가 열림 · pass 가 to 면 거기서 멈춤 · 결과 없는 문서 있으면 409 · hold: STANDBY 로 열림 · Job 자동 STANDBY · 승인 → 다음 틱 전송 · 반려 → ABORTED · 끄기는 이미 STANDBY 인 run 을 안 움직임 · 미전송 타임아웃 안 걸림 · STANDBY run 에 재시도가 시도를 또 못 엶(색인) / **시도 번호** — 재수행 시도의 `retry_limit` 로 재시도 횟수 보존 · 「이번 재수행에서 엶」= created_at 비교 / **덮어쓰기** — 성공 뒤 정리가 옛 파일만 지움(gov.json 제외) · 실패 시 옛 결과 보존 / STANDBY Job 삭제 409 | 패스 뒤 멈춤 · 대기 직후 재투입 · to 를 넘어 열림 · 팩에 옛 파일 |
| P8 | 취소 → RUNNING 이 ABORTED · 늦은 콜백 200 already · 늦은 산출물 삭제 · 다음 단계 안 열림 / 취소 직후 in-flight 가 줄지 않음(좀비 계산) / `execute` 가 ABORTED 를 다시 엶 | 취소할수록 컴포넌트 과부하 · 버린 결과가 팩에 들어감 |
| P6 | Retry-After 존중 / 재시도 백오프 | 바쁜 컴포넌트를 틱마다 두드림 |
| P7 | 큰 Job + 작은 Job — 작은 Job 이 첫 배치에 / 우선순위 층 유지 / 10만 행 `EXPLAIN` | 기아 |

`definitions.py` 는 손대지 않는다(`test_09`) — 모든 변경은 `stages/` · `adapters/` · `api.py` 안이다.
단계마다 `make check` · `make test-handler` 통과가 완료 조건.

---

## 8. P9 — 문서 갱신 (개발 완료 후)

### 8.1 `docs/handler-job-lifecycle.md` — 「한 장 순서도」 (참고 양식: WINCOS 여신업무순서도)

`docs/orchestrator-job-lifecycle.md` 를 `docs/handler-job-lifecycle.md` 로 옮기고 (완료), 맨 앞에 **화면에서 Dagster run 까지 한눈에 보이는 순서도 한 장**을
둔다. 참고 양식의 장치를 그대로 쓴다.

| 참고 양식의 장치 | 이 문서에서 |
|---|---|
| 위에서 아래로 흐르는 **한 장의 세로 순서도**, 시작 → … → 끝 하나로 모임 | 「등록」에서 시작해 모든 갈래가 「Job 닫힘(DONE · FAILED)」 또는 「검수 대기(STANDBY)」로 모인다 |
| **점선 레인**(모바일 · LENDDO AWS) — 누가 하는 일인지 | `subgraph` 레인 6개: **화면** · **ardp-app-api** · **handler-api** · **Postgres** · **Dagster (센서 · op · 스케줄)** · **컴포넌트** |
| **원통 = DB 상태 기록** (`대출진행상태 = 심사`) | 상태가 바뀌는 자리마다 원통: `orc_job.status = STANDBY` · `orc_run.status = STANDBY` · `orc_run.status = COMPLETED (PASSED ←)` |
| **마름모 = 판단**, YES / NO 갈래 | `has_work?` · `health 200?` · `202?` · `토큰 일치?` · `범위 안?` · `배리어 열림?` · `열린 run 0?` |
| **옆 메모 상자** — 규칙 · 예외 설명 | 그 판단의 코드 위치(`파일:줄`)와 함정 한 줄 |
| 화면 상자(`화면 : 대출신청_분석결과`) | 포털의 버튼 · 표시(`화면 : 작업 중지 → POST /standby`) |

**빠짐없이 그려야 할 경우의 수** — 「화면 동작 × 상태 × 컴포넌트 응답 × Dagster 런 결과」의 곱에서 실제로 갈리는 것.

| 축 | 경우 |
|---|---|
| 화면 동작 | 등록 · 시작(파이프라인) · 범위 재수행(가능 / 409: DRAFT · 실행 중 · 입력 없음 · 패스 결과 없음 · 목적지 없음) · 모듈 standby 켜기/끄기(pass · hold) · Job 전체 대기/해제 · 취소 · 단계 재실행 · rerun · publish · 우선순위 변경 · 삭제(가능/409) |
| Job 상태 | DRAFT · RUNNING · STANDBY(검수 대기) · DONE · FAILED (CANCELED 미사용 표기) |
| run 상태 | REGISTERED · REQUESTED(선점 전/후 · 백오프 중 · 긴급 정지 보류) · **STANDBY(검수 대기)** · RUNNING · COMPLETED(콜백 / **패스 채택**) · FAILED(재시도/확정) · ABORTED(반려 · 취소) |
| 센서 판단 | 대기 런 있음 → Skip · 예산 0 → Skip · 집을 것 없음 → Skip · RunRequest |
| 컴포넌트 응답 | health 실패 · runs 에 모듈 없음 · 202 · 429(Retry-After) · 503 · 404 · 4xx · 200(계약 위반) · 5xx · 연결 끊김 |
| 콜백 | COMPLETED · FAILED · 중복 · 늦은 옛 시도 · 취소된 run 의 콜백 · 토큰 틀림 · output_uri 위반 · 정리 실패(503) |
| 시간 | 선점 만료(STALE_CLAIM) · 미전송 타임아웃 · 모듈별 실행 타임아웃 · 백오프 대기 |
| 잇기 | 파이프라인: 다음 1-file · 배리어 대기/열림 · 앞단계 전부 실패 · 목적지 없음 · standby(pass 채택 후 재귀 / hold → STANDBY 검수 → 승인 · 반려) · **범위의 to 에서 멈춤** |
| **Dagster 런** | 센서 틱 → RunRequest → 런 `QUEUED → STARTED → SUCCESS`(op 정상, 0건 포함) · `FAILURE`(op 예외 — 반영 실패 롤백) · 동시 실행 자리 없음(`QUEUED` 대기 → 센서가 더 안 쌓음) · 데몬 정지(센서 · 스케줄 STOPPED — 아무 일도 안 일어남) · 프로세스 죽음(`STARTED` 고착 → 선점 만료로 회수). **우리 run 상태와 Dagster 런 상태는 다른 것**이고 `dispatch_engine_run_id` 로만 이어진다는 것을 그림에서 구분한다 |

**한 장이 너무 커지면** 참고 양식처럼 페이지를 나눈다: ① 등록 · 시작 · 전송 · 콜백 · 잇기(정상 + 실패 갈래) ②
standby · resume · 취소 · 범위 실행 ③ 시간 판정과 Dagster 런. 각 장은 같은 레인 배치를 쓰고, 장을 넘나드는 선은
연결 기호(◯A · ◯B)로 잇는다.

뒤에는 지금처럼 상태 전이표(§1.3) · 상황표 · 함수 사전을 둔다 — 순서도는 «한눈에», 표는 «정확하게».
mermaid 로 그리고 mermaid 11 파서 검사를 통과시킨다. 렌더 크기 때문에 읽기 어려우면 같은 원본으로 SVG 를 만들어 함께 둔다.

### 8.2 나머지 문서

| 문서 | 할 일 |
|---|---|
| `contracts/interface.md` | handler 절: 범위 재수행 · 모듈 standby · Job 대기 · 취소(handler 안의 일) · 덮어쓰기 원칙 · `ARDP_HANDLER_*` |
| `CLAUDE.md` | 1장 지도 · 표의 이름, 3장 「컨테이너는 프로세서다」 정본 경로, 5장 키 목록에 `ARDP_HANDLER_*` |
| `docs/design/0003-dispatch-control.md` | 맨 위에 「보류는 0008 standby 로 대체」 |

---

## 9. 결정 · 남은 질문

| # | 질문 | 결정 (2026-10-26) |
|---|---|---|
| 1 | 테이블 접두사 `orc_` → `hdl_` | **안 바꾼다** |
| 2 | `.env` 키 | **`ARDP_HANDLER_*` 로 바꾼다.** app-api 는 설정 필드 이름만 최소 수정 (§2.3) |
| 3 | 덮어쓸 때 옛 파일 처리 | **성공 콜백 뒤, 이번 시도 전송 시각보다 오래된 파일만 지운다** (§4.2-1) |
| 4 | 범위 실행마다 판 스냅샷을 새로 받나 | **아니오** — Job 의 첫 판을 계속 쓴다. 없을 때만 연다 (§3.3) |
| 5 | standby 중 삭제 | **삭제하지 않는다** — `STANDBY` Job 은 409 (§1.1) |
| 6 | 입력 업로드(P5) | **하지 않는다** (§5) |
| 7 | P8 취소 | **우리 쪽 취소만 구현** (`ABORTED`) — 컴포넌트 전달은 후속 (§5A) |
| 8 | 「이후 · 만 · 까지만」 · 병렬 | **고정 세 API 도, Job 안 모듈 병렬 실행도 두지 않는다.** 수행된 Job 에 **from–to 범위 재수행**(이어 달림 · 덮어쓰기) (§3.1) |
| 13 | 범위 재수행 API 규격 | **`POST /jobs/{job_id}/steps/rerun-range {from, to}`** — 값은 retry 와 같은 화면 칸 5개, `package` = 봉인 + 발행. standby 도 `PUT /jobs/{job_id}/steps/{stage_id}/standby` (§3.5) |
| 9 | standby 의 동작 | **모듈 종류가 정한다** — 수집 · 추출 · 의미 분석 = **pass**, 관계 분석 · 봉인 · 발행 = **hold**. 파이프라인 실행에 적용 (§3.4) |
| 10 | standby 를 거는 곳 | **Job 별 모듈 설정** — 미리 · 실행 중 모두 (§3.4) |
| 11 | 패스할 결과 · 모듈 입력이 없을 때 | **요청 자체를 거절** (409) (§3.2 · §3.4) |
| 12 | 경합 · 입력 출처(source_job_id · 직접 데이터) | **필요 없음** — 범위 재수행은 이어 달리므로 경합이 없고, 입력은 언제나 이 Job 안의 앞 모듈 결과다 |
| 14 | DB | **기존 DB 그대로** — `run_id` 같고 `attempt_seq` 만 올린다. 재시도 영향은 `retry_limit` 로 막는다(음수 시도 번호는 쓰지 않음). 더하는 것은 `orc_job` 컬럼 3개 · 색인 1개 (§3.2) |
| 15 | 패스 · 대기의 표현 | **`STANDBY`(검수 대기) 상태는 둔다** — 사용자 검수를 요청하려면 상태로 보여야 한다. Job · run 모두. 승인 → REQUESTED, 반려 → ABORTED. 패스 = `COMPLETED` 새 시도 행 + `status_msg`. 긴급 정지는 지금의 `holds` 그대로 (§1 · §3.5) |
