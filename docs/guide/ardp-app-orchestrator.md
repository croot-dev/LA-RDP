# `ardp-app-orchestrator` (:3070) — 개발 가이드

> 만들기 «전»에 정한 것. 사실은
> [`../components/ardp-app-orchestrator/`](../components/ardp-app-orchestrator/),
> 어긋남은 [`result.md`](../components/ardp-app-orchestrator/result.md).

## 1. 맡는 것

**순서와 트리거만 정하고, 일은 각 컴포넌트 API 를 불러 시킨다.**

그리고 **파이프라인의 진행 상태를 소유한다** — 그것이 이 컴포넌트가 얇으면서도
지워지면 안 되는 이유다.

### 경계

| 여기가 한다 | 여기가 안 한다 |
|---|---|
| 상태 전이 · 선점 · 재시도 판정 | 파일을 받거나 보내는 일 (connector) |
| 컴포넌트에 제출하고 폴링 | 파싱·분석 (외주) |
| Job 지시서 관리 (`job` · `job_file`) | 번들 봉인 (packager) |
| 배리어 판정 — 「Job 의 파일이 전부 끝났나」 | 판정 규칙 (governance) |
| Dagster 배선 (`@op` · `@job` · `@sensor`) | 단계의 «본문» |

## 2. 규칙이 여기서 뜻하는 것

| 규칙 | 여기서는 |
|---|---|
| **3** — 지워도 파이프라인이 선다 | 전이 로직은 `stages/` 의 **평범한 함수**에 있고 `dagster/` 는 얇은 배선이다. **`dagster` 를 import 하는 곳이 폴더 하나로 보이는 것**이 이 규칙의 실체다 |
| **4** — 형제 import 금지 | 컴포넌트를 `import` 하지 않는다. `httpx` 로 부른다. 그래서 컴파일되지 않은 이 이미지로 엔진 소스가 새지 않는다 |
| **7** — 얇다 | op ≤ 12줄, 자산 ≤ 20줄. **본문이 길어지는 것은 기능이 여기로 새고 있다는 신호다** — op 는 「컴포넌트 호출 한 번」이다 |
| **9** — 관측 SDK 는 조립하는 곳에만 | 여기는 조립하는 곳이므로 SDK 를 가져도 된다 |
| **10** — 교체해도 제품은 선다 | **여기가 그것을 «집행»하는 자리다.** 아래 §3 |

## 3. 계약이 요구하는 것

정본은 [`contracts/interface.md`](../../contracts/interface.md) §1 · §2.1 · §2.2 이고,
근거는 [ADR 0003](../adr/0003-orchestrator.md) 이다.

### 관리 ID 는 3개

- `job_id` · `component_id` · `run_id`. **`file_id` 는 축이 아니다**
- `component_id` 값은 **컴포넌트 이름** (`ardp-extractor`). 축약 코드가 아니다 —
  산출물 경로 `/{job_id}/{component_id}/{run_id}/` 에 그대로 들어간다
- **`run_id` 를 «계산»한다** — `uuid5(job_id : component_id : step : run : ordinal)`.
  난수면 재시도마다 산출물 자리가 달라져 「두 번 써도 안전」이 깨진다
- **`run_type` 은 축이 아니다** — `1-file` · `n-file` · `api` · `block` · `section` **등**.
  문자열이고 PK/FK/UK 어디에도 안 쓴다. enum 으로 두면 새 값 1개에 프로세스가 선다

### 실행 요청은 «모듈»로 간다

- `POST /{run}/execute` — `run` 은 그 컴포넌트가 외부 호출용으로 여는 독립 모듈
- 전체 실행이면 `main`. 어느 모듈을 부를지는 `stages/table.py` 의 `Stage.run` 이 정한다
- **404 는 재시도하지 않는다** — 우리 표가 없는 모듈을 가리키는 중이고, 다시 보내도 같다

### 보내기 «전»에 `/health` 를 본다

ADR 0003: 「작업 요청 전 component 의 healty 체크를 하고 요청함」.

- **배치당 1회.** run 마다 부르면 500건에 500번이다
- 200 이 아니면 **아무것도 집지 않고** 돌아간다 — 집어서 되돌리는 것보다 싸다
- `/health` 의 `runs`(선택 필드)가 표의 모듈을 안 열면 **시끄럽게 멈춘다**

### 끝은 «듣는다»

- `POST /callback/{run_id}` — **토큰 세그먼트가 없다.** :3071 이 내부망 전용이라는
  전제가 이 결정을 지탱한다 ([result.md O-17](../components/ardp-app-orchestrator/result.md))
- 콜백의 `note` 는 계보(`pipeline_run_event.extra`)에 **그대로** 넣는다. 검증하지 않는다
- **이미 끝난 run 도 200** 이다 — 4xx 를 주면 컨테이너가 무한히 두드린다
- `RUNNING → COMPLETED` 되는 **같은 트랜잭션**에서 다음 step 의 run 을 `REQUESTED` 로 넣는다.
  호출이 아니라 행 생성이다

### 상태 어휘를 못 박는다

| ADR 0003 용어 | `RunStatus` 값 | 전이 주체 |
|---|---|---|
| 작업등록 | `REQUESTED` | `plan_job()` · 앞 run 의 콜백 |
| 작업요청 | `RUNNING` | `run_submit()` — 202 수신 후 |
| 작업완료 | `COMPLETED` · `FAILED` · `ABORTED` | 콜백 · 타임아웃 스윕 |

Job 은 `DRAFT → RUNNING → DONE`. `RUNNING` 으로 올리는 것은 **사용자**이고,
`DONE` 으로 닫는 것은 `settle_job()` 이다 — 없으면 Job 이 영원히 `RUNNING` 이다.

### 「나쁜 순간」을 «아직»으로 다룬다

| 신호 | 처리 |
|---|---|
| 429 · 연결 거부 · 타임아웃 · **health 비정상** (`Transient`) | 선점만 놓고 **재시도 횟수를 안 올린다** |
| 5xx | 실패 — 있는데 깨졌다 |
| 4xx | 실패 — 요청이 틀렸다. 404 는 「우리 표가 틀렸다」 |

> 연결이 안 되는 것과 연결됐는데 500 을 받는 것은 **다른 사건**이다.
> 안 가르면 컴포넌트가 90초만 안 떠도 (센서 30초 × 한계 3회) 그 배치가 영구 `FAILED` 다.

**`attempt` 는 run 의 컬럼이고 run 은 단계 1개짜리다.** 그래서 리셋할 일이 없다 —
3월 ingest run 과 7월 analyze run 은 다른 행이라 빚이 안 넘어간다.

### ADR 0003 의 7개 역할이 코드 어디인가

| 역할 | 어디 |
|---|---|
| Scheduling | `definitions.py` — `plan_jobs` 센서 · 대기열 센서 · 스윕 스케줄 |
| Dependency Management | `stages/external.open_next()` — 콜백과 «같은 트랜잭션» |
| Execution Coordination | `stages/external.run_submit()` → `ComponentClient.execute(run=…)` |
| State Management | `adapters/transitions.py` + `schema/` |
| Retry / Failure | `Transitions.fail()` + `Transient` 분류 + 타임아웃 스윕 |
| Monitoring | `python -m ardp.app.orchestrator status` |
| Resource Coordination | `definitions._executor` · `pool=` · in-flight 예산. **k8s 는 미정** |

## 4. 만들 때 순서

1. **계약을 먼저** — `state.py` 의 `Status` · `Step` · `PipelineFile` · `FileEvent`.
   **이것은 core 가 아니라 여기의 것이다** — 쓰는 것이 오케스트레이터 하나이므로
   core 에 올리면 여섯이 같이 재배포되는 비용만 생긴다 (drift C-8).
2. **전이표** (`stages/table.py`) — 상태 이름과 「누가 잇는가」가 한 자리에 있다.
3. **선점 골격** (`stages/runner.py`) — 커밋 시점이 설계의 전부다.
4. **컴포넌트 클라이언트** (`adapters/component.py`) — `Transient` 분류를 여기서 정한다.
5. **상태 기계** (`adapters/transitions.py`) + `schema/` DDL + `migrate` 명령.
6. **콜백 표면** (`api.py`, :3071) — `POST /callback/{run_id}` · `GET /health`.
   **`dagster` 를 import 하지 않는다.**
7. **실행 요청·스윕 단계** (`stages/external.py`) · `discover.py`.
8. **Dagster 배선** (`definitions.py`) — job 하나 = 단계 하나, 센서는 대기열 + 스윕.
9. **Job API** (`/jobs/definitions/*`) → `ardp-app-api` 중계.
10. `make check` · `make test-orchestrator`.

## 5. 하면 안 되는 것

- **컴포넌트를 import 한다** — 규칙 4. `httpx` 로만 만난다.
- **단계를 직접 실행하는 코드를 둔다** — 실행은 담당 컴포넌트의 일이고,
  여기는 HTTP 로 «요청»만 한다. (`ardp.core.pipeline` 은 구조 축소로 사라졌다)
- **`stages/` 나 `adapters/` 에서 `dagster` 를 import 한다** — 그 순간 규칙 3 이
  문장으로만 남는다. 엔진을 아는 것은 `definitions.py` 뿐이다.
- **op 본문이 12줄, 자산이 20줄을 넘는다** — 기능이 여기로 새고 있다.
- **단계가 다음 단계에 값을 넘긴다** — 전이는 DB `status` 가 바뀌는 것이다.
  봉투를 되살리면 저장소가 둘이 된다.
- **연결 거부를 실패로 센다** — 무중단 교체가 즉시 불가능해진다.
- **`attempt` 를 run 이 아니라 파일에 매단다** — 그 순간 수명 제한이 된다.
- **진행 상태를 메모리에 둔다** — 재시작 = 유실이다.
- **Dagster asset 에 파티션을 붙인다** — 창이 금고가 되려는 중이다.
- **단계가 다음 단계를 «호출»한다** — 연결은 DB `status` 안에 있다.
- **콜백 레이스를 막으려 별도 잠금을 만든다** — 조건부 UPDATE 하나면 된다.
- **중복 콜백에 4xx 를 준다** — 컨테이너가 재시도한다. 이미 끝난 run 은 **200** 이다.
- **`run_type` 을 enum 으로 만든다** — 값이 계속 느는 컬럼이다. 새 값 1개에 프로세스가 선다.
- **모르는 모듈을 조용히 `main` 으로 돌린다** — 표가 틀렸다는 사실이 영영 안 드러난다.
- **형제가 안 떴다고 `doctor` 를 빨갛게 만든다** — 그 순간 우리 건강이 남의 건강에 묶인다.
- **콜백 수신을 `ardp-app-api` 에 연다** — 규칙 8(저장소 접근)과 「화면이 부르는 것만 연다」를
  동시에 어긴다.
- **컨테이너에 `s3://` 나 자격증명을 넘긴다** — HTTP URL 만 준다.

## 6. 완료 판정

| 무엇이 초록이면 | |
|---|---|
| `tests/architecture/test_03_orchestrator_free.py` | 지워도 파이프라인이 선다 |
| `tests/architecture/test_09_orchestrator_thinness.py` | 얇다 · `dagster/` 경계가 보인다 |
| `test_transient_is_not_failure.py` | 일시 신호(429·연결거부·health 비정상)를 실패로 안 센다 · **5xx 는 여전히 실패** |
| `test_attempt_is_scoped_to_the_run.py` | 누가 `attempt` 를 올리고 누가 안 올리는가 |
| `test_run_type_is_not_a_key.py` | 모르는 `run_type` 에 안 죽는다 · 신원 재료가 아니다 |
| `tests/unit/test_ardp_app_orchestrator.py` | `OR-IF-001` · `OR-IF-002` (규칙 11) |
| `python -m ardp.app.orchestrator doctor` | 자기 환경에서 선다 · 컴포넌트를 개별로 본다 |
| `python -m ardp.app.orchestrator status` | 살아 있는 run 의 수 — 콜백 유실의 유일한 신호 |
| `tools/fake_processor.py` 로 한 바퀴 | 컴포넌트 없이 `DONE` 까지 간다 |

> **계약 테스트는 아직 없다** — `tests/contract/` 에 실제 Postgres 로 조건부 UPDATE 를
> 확인하는 자리가 비어 있다. 지금은 `tools/fake_processor.py` 로 손으로 돈다.
