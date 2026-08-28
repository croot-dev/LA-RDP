# ARDP 아키텍처 — 전체 그림

> **이 문서는 «지금»을 그린다.** 결정의 이유는 [`adr/`](adr/), 컴포넌트별 상세는
> [`guide/`](guide/)(개발 전)와 [`components/`](components/)(개발 후)에 있다.
>
> **범례** — 실선은 실제로 도는 것, **점선은 아직 없는 것**이다.
> 「있다」와 「있어야 한다」를 같은 선으로 그리면 그림이 거짓말을 한다.


---

## 1. 컴포넌트 지도

```mermaid
flowchart TB
    subgraph BROWSER["브라우저"]
        PORTAL["portal :3000<br/>Next.js · 화면만<br/>BFF 없음"]
    end

    subgraph GATE["유일한 문"]
        API["ardp-app-api :8000<br/>리버스 프록시 · 게이트웨이<br/>인증 · 라우팅표 · CORS · 트레이스 뿌리"]
    end

    subgraph OURS["우리 컴포넌트"]
        CONN["ardp-connector :8100<br/>바깥과 파일을 주고받는다<br/>inbound + outbound"]
        GOV["ardp-governance :8103<br/>판정 + 근거 + policy_version"]
        PACK["ardp-packager :8104<br/>팩 봉인"]
        ORCH["ardp-app-orchestrator<br/>:3070 배선(Dagster) · :3071 콜백 수신<br/>순서 · 트리거 · 상태 기계"]
    end

    subgraph VENDOR["프로세서 컨테이너"]
        EXT["ardp-extractor :8101<br/>파싱 · 청크<br/>«벤더링» — 본체는 받은 것"]
        DA["ardp-domain-agent :8102<br/>의미 · 관계<br/>아직 없다"]
    end

    subgraph STATE["상태 있는 것 — 개발서버에 이미 떠 있다"]
        PG[("PostgreSQL<br/>ardp · dagster")]
        S3[("SeaweedFS S3<br/>버킷 ardp")]
    end

    CORE{{"ardp-core<br/>doctor·demo 뼈대 · 로깅 형식 (203줄)<br/>계약은 여기 없다"}}

    PORTAL -- "fetch · 아는 주소는 이것 하나" --> API

    API -- httpx --> CONN
    API -. "아직 중계 없음" .-> GOV
    API -. "아직 중계 없음" .-> PACK
    API -. "Job 지시서 · 아직 없음" .-> ORCH

    ORCH -. "work 아직 없음" .-> CONN
    ORCH -- "POST /{run}/execute" --> EXT
    EXT -- "POST /callback/{run_id}" --> ORCH
    ORCH -. "컨테이너 아직 없음" .-> DA
    ORCH -. "서비스 전환 전" .-> PACK

    ORCH --- PG
    CONN --- PG
    CONN --- S3
    PACK --- S3
    EXT -- "GET · PUT (HTTP 만)" --> S3
    DA -.-> S3

    CORE -.->|import| API
    CORE -.->|import| CONN
    CORE -.->|import| GOV
    CORE -.->|import| PACK
    CORE -.->|import| ORCH

    classDef vendor stroke-dasharray:5 5
    classDef missing stroke-dasharray:5 5,opacity:0.6
    class EXT,DA vendor
```

**세 가지가 이 그림의 전부다.**

1. **화면이 아는 주소는 `ardp-app-api` 하나**다. 컴포넌트가 늘어도 안 는다.
2. **오케스트레이터는 `ardp-app-api` 를 지나지 않는다.** 실행 경로와 화면 경로는 다르다.
3. **`ardp-core` 는 호출되지 않는다.** 화살표가 점선인 이유 — 부르는 관계가 아니라
   **import 하는 관계**다. 그래서 이것만 바꾸면 여섯이 전부 재배포된다.

---

## 2. 인터페이스 담당표 — **클래스 · 메소드 · 테이블 · IF-ID**

> **2026-08-25 에 선 두 컴포넌트다** — `ardp-app-orchestrator`(부르는 쪽)와
> `ardp-extractor`(받는 쪽). 계약의 정본은 [`contracts/interface.md`](../contracts/interface.md)
> §1 · §2.1 · §2.2 이고, 근거는 [ADR 0003](adr/0003-orchestrator.md) 다.
>
> **2026-08-26 개정** — `component_id` 가 컴포넌트 «이름»이 되고, 실행 요청이
> `POST /{run}/execute`(모듈별), 콜백이 `POST /callback/{run_id}`(토큰 없음)로 바뀌었다.
>
> **이 표는 「어느 코드가 그 계약을 지고 있나」를 답한다.** IF-ID 하나로
> 명세 → 지시서 → 계획 → 결과 → 테스트 → **클래스·메소드**까지 이어진다.

### 2.1 계약 한 줄이 어느 코드인가

| IF-ID | 표면 | **제공하는 쪽** (클래스 · 메소드) | **부르는 쪽** (클래스 · 메소드) | 건드리는 테이블 |
|---|---|---|---|---|
| `EX-IF-001` | `GET /health`<br/>extractor :8101 | `pipeline.service.app` → `health()`<br/>`runner.Runner.accepting` · `.depth` · `MODULES` → `runs` | `adapters.component.ComponentClient.health()` → `HealthReport`<br/>← **제출 «전»** `stages.external.run_submit()`<br/>← `__main__._check_components()` | — |
| `EX-IF-002` | `POST /{run}/execute` → **202**<br/>extractor :8101 | `pipeline.service.app` → `execute(run, ExecuteBody)`<br/>→ `runner.MODULES` 조회 (모르면 **404**)<br/>→ `runner.Runner.submit(Job)`<br/>→ `Runner._run()` → `storage.fetch()` ·<br/>  `pipeline.DocumentPipeline.parse()` · `storage.put_dir()`<br/>→ `callback.notify()` | `adapters.component.ComponentClient.execute(ExecuteRequest, run=…)`<br/>← `stages.external._sender()` | `pipeline_run` `REQUESTED→RUNNING`<br/>`pipeline_run_event` `STARTED` |
| `OR-IF-001` | `POST /callback/{run_id}?t={token}`<br/>orchestrator :3071 | `ardp.app.orchestrator.api` → `callback()`<br/>→ `uri.from_http()` · `uri.under()`<br/>→ `Transitions.settle()` (`note`→`extra`)<br/>→ **`stages.external.open_next()`** — 다음 단계 run 생성<br/>→ 끝이면 **`Transitions.settle_job()`** | `pipeline.service.callback.notify()` | `pipeline_run` `→COMPLETED\|FAILED`<br/>**다음 단계의 `pipeline_run` `REQUESTED` 신설**<br/>`pipeline_run_event` `SUCCEEDED\|FAILED`<br/>`job` `→DONE` |
| `OR-IF-002` | `GET /health`<br/>orchestrator :3071 | `ardp.app.orchestrator.api` → `health()` | 배포(`readiness`) · 운영 | — |

**계약에 «없는» 자리 — 우리 안에서만 도는 것**

| 무엇 | 클래스 · 메소드 | 건드리는 테이블 |
|---|---|---|
| **Job 을 시작한다** — 첫 단계 run 들 | `stages.external.start_jobs()` → `plan_job()`<br/>← `Transitions.jobs_to_plan()` | `job` 읽기 · `job_file` 읽기 · `pipeline_run` `REQUESTED` |
| 보낼 run 을 고르고 보낸다 | `stages.external.run_submit()` → `stages.runner.run_stage()` → `_sender()` | `pipeline_run`(선점 · `→RUNNING`) |
| **만료 회수** — 콜백 유실의 유일한 그물 | `stages.external.run_sweep()` → `Transitions.expired()` · `.fail()` | `pipeline_run` `→REQUESTED` 또는 `→FAILED` |
| **신원을 «계산»한다** | `identity.run_id(job_id, component_id, run, ordinal)` — 재료 «넷» | — |
| 컨테이너에 줄 주소를 만든다 | `uri.run_prefix()` · `uri.to_http()` | — |
| 순서와 담당·모듈 | `stages.table.PIPELINE` · `first_stage()` · `next_stage(component_id, run)` · `COMPONENT_IDS` | — |
| **관측** — 살아 있는 run 의 수 | `__main__.status()` → `Transitions.queue_depth()` | — |
| 배선 (엔진을 아는 유일한 곳) | `definitions.activate_jobs` · `dispatch_*`(단계마다 하나) · `sweep_runs`<br/>센서 6 · 스케줄 1. 전부 기본 `STOPPED` | — |

> **`ComponentClient` 하나가 넷을 부른다.** connector · extractor · domain-agent · packager 가
> 같은 표면을 열기 때문이다. 컴포넌트마다 클라이언트를 두면 타임아웃 · 재시도 ·
> 백프레셔 처리가 넷으로 갈린다.

### 2.2 한 번의 실행이 지나는 자리

```mermaid
sequenceDiagram
    autonumber
    participant W as definitions<br/>(배선)
    participant E as stages.external
    participant T as Transitions
    participant C as ComponentClient
    participant X as pipeline.service<br/>(extractor)
    participant A as orchestrator.api<br/>:3071

    Note over W,T: Job 이 RUNNING 인데 run 이 0건 — activate_jobs 센서
    W->>E: start_jobs()
    E->>T: jobs_to_plan()
    E->>E: identity.run_id(job, ardp-connector, main, ordinal)
    E->>T: open_run() — REQUESTED + 대상 목록

    W->>E: run_submit("ardp-extractor", "main")
    E->>C: health() — **보내기 «전»에 1회** (ADR 0003)
    C->>X: GET /health
    X-->>C: 200 {…, runs: [main]}
    E->>T: claim() — SKIP LOCKED + 즉시 커밋
    E->>E: uri.to_http(input) · uri.to_http(output)
    E->>C: execute(ExecuteRequest, run=main)
    C->>X: POST /main/execute
    X-->>C: 202 {accepted, component_version}
    E->>T: mark_running() — attempt+1 · STARTED

    X->>X: storage.fetch() → DocumentPipeline.parse() → storage.put_dir()
    X->>A: POST {callback_url} · callback.notify()
    A->>A: uri.from_http() · uri.under() — 우리가 준 자리 밑인가
    A->>T: settle() — COMPLETED + SUCCEEDED (note→extra)
    A->>E: open_next() — **다음 단계의 run 을 REQUESTED 로**
    A->>T: settle_job() — 컨베이어 끝이면 job → DONE
    Note over A,E: 셋이 «같은 트랜잭션»이다. 나뉘면 앞 run 은 끝났는데<br/>다음 run 이 없는 자리가 생기고, 그 대상은 조용히 멈춘다
    A-->>X: 200 {ok, outcome}

    Note over W,T: 콜백이 안 오면 — sweep_schedule(10분)<br/>→ run_sweep() → expired() → fail() → REQUESTED 로 되돌림
```

**`ComponentClient.execute()` 가 202 를 «확인»한다.** 200 을 주는 컴포넌트는
「기다렸다」는 뜻이고, 그러면 우리 실행 슬롯이 그만큼 묶인다 → `ContractViolation`.

**`REQUESTED` 가 곧 대기열이라 제출이 실패해도 되돌릴 것이 없다.** 옛 모델은 파일
상태를 앞으로 옮겨 놓고 실패 시 보상 트랜잭션으로 되돌려야 했다 — 그 자리가 사라졌다.

### 2.3 ERD — 오케스트레이터가 소유하는 다섯 테이블

**DDL 정본은 [`schema/001_init.sql`](../backend/ardp-app-orchestrator/src/ardp/app/orchestrator/schema/001_init.sql)**
이고, 이 그림은 그것의 요약이다. 어긋나면 `.sql` 이 옳다.

```mermaid
erDiagram
    component ||--o{ pipeline_run : "축② 누가 하는 일인가"
    run_type ||--o{ pipeline_run : "축④ 무엇을 묶었나"
    job ||--o{ job_file : "대상 원장 (상태 없음)"
    job ||--o{ pipeline_run : "축① 어느 지시서인가"
    pipeline_run ||--o{ pipeline_run_target : "무엇을 묶었나 (입력 · 상태 없음)"
    pipeline_run ||--o{ pipeline_run_event : "무슨 일이 있었나 (시간 · append-only)"
    job_file ||--o{ pipeline_run_target : "원장으로 가는 참조"

    component {
        text component_id PK "축② 컴포넌트 «이름». kebab-case"
        text owner "ours | outsourced"
        text description
        boolean is_enabled
    }

    run_type {
        text run_type PK "축④ 1-file | n-file | api | block | section"
        text grouping "one | many — many 가 배리어다"
        text description "값은 «는다». 늘리는 법은 여기 INSERT 한 줄"
    }

    job {
        bigserial job_id PK "축①"
        text title
        text status "DRAFT RUNNING FINALIZING DONE FAILED CANCELED"
        text error "우리가 닫았다면 그 사유"
        text domain_code
        bigint destination_connection_id "outbound connection"
        text delivered_uri "팩이 «실제로» 놓인 자리"
        timestamptz claimed_at "Job 단위 선점 자리. 지금은 안 쓴다"
    }

    job_file {
        bigserial job_file_id PK
        bigint job_id FK
        integer ordinal "«run_id 의 재료». job 안에서 고정된 순번"
        bigint connection_id
        text source_uri
        text source_version
        bigint scan_file_id "connector 의 scan 결과 — 출처 기록"
    }

    pipeline_run {
        uuid run_id PK "«계산된다» uuid5(job:component:run:ordinal)"
        bigint job_id FK
        text component_id FK "축② 카탈로그(component)의 행"
        text run "컴포넌트가 여는 모듈. component_id 와 «짝»이 단계 신원"
        integer sequence_no "표시·정렬용 단계 번호 — 식별자 아님"
        integer ordinal "job_file.ordinal 을 이어받는다. n-file 은 0"
        text callback_token "콜백 주소의 ?t= 값"
        text run_type FK "축④ 카탈로그(run_type)의 행. 신원에는 안 쓴다"
        text status "REQUESTED RUNNING COMPLETED FAILED ABORTED"
        text input_uri
        text output_uri "«프리픽스». 콜백이 이 밑인지 검사한다"
        text result_uri "콜백이 준 대표 산출물 — 다음 단계의 input"
        integer attempt "실제로 «보낸» 횟수. 한계를 넘으면 FAILED"
        text component_version "협상 조건"
        text model_version
        timestamptz claimed_at "선점. 만료가 곧 회수다"
        timestamptz requested_at "스윕의 기준"
        timestamptz settled_at
    }

    pipeline_run_target {
        uuid run_id PK
        integer ordinal PK "run 안에서의 순번"
        bigint job_file_id FK "원장 행의 번호 — «실행 축이 아니다»"
        text source_uri
        text source_version
        text locator "block run 이 파일 안의 어디를 가리키나"
    }

    pipeline_run_event {
        bigserial event_id PK
        uuid run_id FK
        integer attempt "몇 번째 시도의 사건인가"
        text status "STARTED SUCCEEDED FAILED"
        jsonb input_uri
        jsonb output_uri
        text component_version
        text policy_version
        text engine_run_ref "디버깅 참조. 계보의 축이 아니다"
        jsonb extra
        timestamptz occurred_at
    }
```

**상태를 갖는 것은 `pipeline_run` 하나다.**

| 테이블 | 답하는 질문 | 상태 | 인덱스 |
|---|---|---|---|
| `job_file` | Job 이 무엇을 대상으로 하나 (원장) | **없다** | `(job_id, ordinal)` 유니크 — 순번이 겹치면 두 대상이 같은 run_id 를 갖는다 |
| **`pipeline_run`** | 이 호출은 어디까지 왔나 | **여기만** | `(status, created_at)` 대기열 · `(status, requested_at)` 스윕 · `(component_id, status)` 예산 |
| `pipeline_run_target` | run 이 무엇을 묶었나 | **없다** | `(job_file_id)` — 파일 단위 계보를 조인으로 낼 때 |
| `pipeline_run_event` | 실제로 무슨 일이 있었나 (계보의 정본) | append-only | `(run_id, occurred_at, event_id)` |

> **중복 제출 방지가 «PK 자체»다.** `run_id` 가 결정론적이라 두 번째 INSERT 는
> `ON CONFLICT DO NOTHING` 으로 조용히 넘어간다 — 부분 유니크 인덱스도, 별도 잠금도 없다.
>
> **`file_id` 라는 컬럼이 어디에도 없다.** 파일은 run 의 대상이고 상태를 갖지 않는다.
> 「이 파일이 지금 어디까지 왔나」는 테이블이 아니라 질의다:
> `pipeline_run ⋈ pipeline_run_target WHERE job_file_id = …`.

### 2.4 파일이 어디에 있나

| | `ardp-app-orchestrator` | `ardp-extractor` |
|---|---|---|
| 표면 | `api.py` — `create_app()` · `callback()` · `health()` | `service/app.py` — `create_app()` · `execute(run, …)` · `health()` |
| 계약(파이썬) | `adapters/protocol.py` — `ExecuteRequest` · `ExecuteAccepted` · `CallbackResult` | 없다 — **우리 파이썬을 import 할 수 없다.** 계약은 `interface.md` 하나 |
| 바깥 호출 | `adapters/component.py` — `ComponentClient` · `Transient` · `Overloaded` · `ComponentUnreachable` | `service/callback.py` — `notify()`<br/>`service/storage.py` — `fetch()` · `put_dir()` |
| 신원 | `identity.py` — **`run_id` 를 «계산»한다** (재료 5개) | 없다 — 신원은 `callback_url` 이 진다 |
| 상태 | `state.py` · `adapters/transitions.py` · `schema/001_init.sql` | **없다** — 무상태다. `run_id` 도 `job_id` 도 모른다 |
| 단계 | `stages/table.py`(순서·담당·모듈) · `runner.py`(선점 골격) · `external.py`(시작·보내기·잇기·스윕) | `service/runner.py` — `MODULES` · 큐 · 워커 |
| 배선 | `definitions.py` — **`dagster` 를 아는 유일한 곳** | 없다 |
| 진입점 | `__main__.py` — `doctor` · `demo` · **`status`** · `migrate` · `serve` | `service/__main__.py` — `doctor` · `demo` · `serve` |
| 검사 | `tests/unit/test_ardp_app_orchestrator.py`(`or_if_001` · `or_if_002`) | `tests/test_service_contract.py`(`ex_if_001` · `ex_if_002`) |

> **`ardp-extractor` 는 워크스페이스 «밖»이다.** 파이프라인 본체(`src/pipeline/**`)는
> 받은 것이고 한 줄도 고치지 않는다 — 우리가 얹은 것은 `src/pipeline/service/` 뿐이다.
> 그 폴더가 검사에서 빠지는 근거는 `tests/architecture/test_01_boundary.VENDORED` 이고,
> 그것이 규칙과 어긋나는 지점은 [orchestrator result.md O-16](components/ardp-app-orchestrator/result.md) 에 적혀 있다.

### 2.5 나머지 컴포넌트

`ardp-connector` 는 [`contracts/interface.md`](../contracts/interface.md) §3~§5 (`CN-IF-001`~`006`),
나머지 셋(`domain-agent` · `governance` · `packager`)은 §8 에서 **「미정」**이다.
**「미정」은 빈 칸이 아니다** — 이름이 있고 상태가 미정이라는 것은 「아직 안 정했다」이지
「그런 게 없다」가 아니다.

---
## 3. 거버넌스의 방향 — 판정은 «조건»이지 «단계»가 아니다

```mermaid
flowchart LR
    CONN["ardp-connector"]
    EXT["ardp-extractor"]
    DA["ardp-domain-agent"]
    PACK["ardp-packager"]
    GOV["ardp-governance :8103<br/>정책 번들 · policy_version"]
    UI["화면"]
    API["ardp-app-api"]

    CONN -- "일하기 «전» 판정 요청" --> GOV
    EXT  -- "판정 요청" --> GOV
    PACK -- "판정 요청" --> GOV
    DA   -- "판정 요청" --> GOV

    DA -- "신규 «후보» 규칙 생성" --> GOV
    UI -- "승인 · 반려" --> API
    API -- "중계" --> GOV

    GOV -- "Decision + reason + policy_version" --> CONN
```

| | |
|---|---|
| **넷이 판정을 «받는다»** | connector · extractor · domain-agent · packager |
| **규칙을 «제안»하는 것은 domain-agent 하나** | 직접 바꾸지 않는다 — 후보를 만든다 |
| **승인은 사람이 한다** | 화면 → `ardp-app-api` → governance |

> **컨베이어에 `GOVERNED` 상태를 끼우지 않는다.** 판정은 일이 아니라 **일의 조건**이다.
> 단계로 만들면 「판정만 통과하고 아무 일도 안 한」 파일이 생긴다.
>
> **거버넌스가 안 뜨면 멈춘다.** 판정 없이 통과한 데이터는 판정받은 적 없는 데이터다.
> 이것이 대전제(독립 가동)에 **의도적으로 양보하는 유일한 지점**이다.

---

## 4. 상태 기계 — **상태를 갖는 것은 run 하나다**

```mermaid
stateDiagram-v2
    [*] --> REQUESTED : activate_jobs 센서 또는 앞 run 의 «콜백»<br/>run_id 를 계산해 행을 만든다

    REQUESTED --> RUNNING : run_submit<br/>health 200 → POST /{run}/execute → 202 · attempt+1
    RUNNING --> COMPLETED : «콜백»이 옮긴다<br/>같은 트랜잭션에서 다음 단계의 run 생성

    RUNNING --> REQUESTED : 실패 콜백 · 타임아웃 스윕<br/>한계 «안»이면 대기열로
    RUNNING --> FAILED : 한계를 넘었다
    REQUESTED --> ABORTED : Job 취소

    COMPLETED --> [*]
    FAILED --> [*]
    ABORTED --> [*]

    note right of REQUESTED
        **이것이 곧 대기열이다.**
        429 · 연결 거부 · health
        비정상으로 못 보내도
        되돌릴 것이 없다 — 행이
        여기 그대로 있기 때문이다
    end note

    note right of RUNNING
        컨테이너가 물고 있다.
        콜백이 안 오면 120분 뒤
        스윕이 되돌린다 — 그때는
        «고장»으로 센다
    end note
```

**단계가 다음 단계에 값을 넘기지 않는다.** 앞 run 이 `COMPLETED` 되는 트랜잭션에서
다음 단계의 run 을 `REQUESTED` 로 **넣는다** — 호출이 아니라 행 생성이고,
그 행을 누가 언제 집어가는지는 여전히 아무도 모른다.

| 장치 | 왜 |
|---|---|
| **`run_id` 가 결정론적이다** | 산출물 자리가 `{run_id}` 라 난수면 재시도마다 자리가 달라진다. 덤으로 중복 제출 방지가 **PK 자체**가 된다 |
| **보내기 «전» `/health`** | 배치당 1회. 200 이 아니면 아무것도 안 집는다 — 집어서 되돌리는 것보다 싸다 (ADR 0003) |
| **`settle_job()`** | run 이 전부 terminal 이면 Job 을 `DONE` 으로. 없으면 Job 이 영원히 `RUNNING` 이고 그 사실을 아무도 모른다 |
| `FOR UPDATE SKIP LOCKED` + **즉시 커밋** | 잠금을 처리 내내 쥐면 490번째에서 죽었을 때 앞의 489건이 롤백된다 |
| `stale_claim_minutes` 만료 회수 | 죽은 런이 물고 있던 run 을 **별도 청소 작업 없이** 되찾는다 |
| 전이는 **조건부 UPDATE** 하나 | 같은 콜백이 두 번 와도 두 번째는 0행이라 아무것도 안 바뀌고 **200 을 준다** — 4xx 를 주면 컨테이너가 무한히 두드린다 |
| `attempt` 는 **run 의 것** | 단계 하나짜리라 빚이 다음 단계로 넘어가지 않는다. 옛 모델이 「전진하면 0 으로」로 풀던 문제가 **구조로** 사라졌다 |
| in-flight 예산 | `RUNNING` 인 run 의 수가 곧 「컴포넌트가 물고 있는 작업 수」 |
| **타임아웃 스윕** | 콜백 유실의 «유일한» 그물. 되돌리기만 하고 재제출하지 않는다 — 되돌아간 run 이 그 자체로 대기열이다 |

---

## 5. 실행 요청과 콜백 — 왜 나뉘는가

**메커니즘은 §2.2 의 시퀀스가 그린다.** 여기는 «왜»만 적는다 — 같은 그림을 두 벌로
두면 한쪽이 낡는 날 어느 쪽이 옳은지 실행해 봐야 안다.

| 왜 | |
|---|---|
| **보내고 기다리지 않는다** | 처리가 1분~1시간이고 예측 불가라, 붙잡고 있으면 런이 실행 슬롯을 그만큼 점유한다 |
| **끝을 «묻지» 않고 «듣는다»** | 벌크 폴링도 10만 건 × 2분이면 초당 1.6 요청이다. 알리는 쪽이 한 번 부르면 그 트래픽 자체가 없다 |
| **컨테이너가 작업번호를 발급하지 않는다** | 발급하면 그것이 재시작을 견뎌야 하고, 그 순간 컨테이너가 무상태가 아니게 된다. 신원은 우리가 만들어 `callback_url` 경로에 실어 보낸다 |
| **`output_uri` 를 우리가 정해 넘긴다** | 재실행이 생겨도 같은 자리에 같은 결과가 쓰인다 → 멱등키를 요구하지 않는다. **타임아웃 스윕이 되돌려 다시 보내도 안전한 근거가 이것이다** |
| **컨테이너에 `s3://` 를 주지 않는다** | 주는 순간 엔드포인트 · 액세스키 · 리전 · SDK 를 알아야 하고, 지금 자격증명은 **버킷 전부**를 여는 열쇠다. HTTP URL 만 준다 |
| **모듈을 «경로»가 정한다** | `POST /{run}/execute`. 본문에 넣으면 컴포넌트가 우리 실행 어휘를 파싱해야 하고, 경로면 라우팅이 곧 검증이다 |

**대신 낸 것 두 가지를 적어 둔다.**

| 잃는 것 | 어떻게 다루나 |
|---|---|
| 컨테이너에 「지금 어디까지 됐나」를 물을 수단이 없다 | 진행률이 필요해지면 `/execute/{id}` 를 여는 것이 아니라 **콜백을 여러 번 보내게** 한다 — 물어보는 쪽이 늘면 컨테이너가 다시 상태를 갖는다 |
| 유실된 run 을 **최대 120분 뒤에** 안다 | 폴링이면 2분이었다. 값이 비싸지면 타임아웃을 줄이는 것이 아니라 heartbeat 콜백을 더한다. **관측 대상은 「살아 있는 run 의 수」다** — 그 수가 안 줄면 그것이 유일한 신호다 |

---

## 6. 소유 — 「누가 쓰는가」보다 「누가 소유하는가」

```mermaid
flowchart LR
    subgraph C["ardp-connector"]
        T1["connection<br/>(+ direction)"]
        T2["scan"]
        T3["spec"]
        T4["spec_file"]
    end

    subgraph O["ardp-app-orchestrator"]
        T5["job"]
        T6["job_file<br/>대상 원장 · 상태 없음"]
        T9b["pipeline_run<br/>**상태를 갖는 유일한 것**"]
        T7["pipeline_run_target<br/>무엇을 묶었나 · 상태 없음"]
        T8["pipeline_run_event<br/>«계보의 정본»"]
    end

    subgraph G["ardp-governance"]
        T9["정책 번들"]
    end

    O -. "읽기만" .-> T1
```

**컬럼 정의는 §2.3 의 ERD 와 [`schema/001_init.sql`](../backend/ardp-app-orchestrator/src/ardp/app/orchestrator/schema/001_init.sql) 에 있다.**

**DDL 정본은 컴포넌트 «안»**(패키지 안 `schema/`)이다.
컴포넌트를 교체하면 스키마 변경이 **같이** 와야 하기 때문이다.
`infra/compose/postgres/init/` 는 로컬 콜드스타트에서 그것을 «부르는» 얇은 진입점일 뿐이다 —
거기에만 두면 **데이터 디렉터리가 비어 있을 때만** 돌아서 운영에는 영원히 안 간다.
배포 전에 그 이미지로 `python -m ardp.app.orchestrator migrate` 를 돌린다.

### 스토리지 경로

```
s3://ardp/job/{job_id}/{component_id}/{run_id}/    ← run 의 산출물 자리 (프리픽스)
                       └ 컴포넌트 «이름». ardp-extractor 처럼 그대로 들어간다
s3://ardp/job/{job_id}/bundle.tar.gz               ← Job 단위 번들
```

**경로가 곧 관리 ID 셋이다** (`contracts/interface.md` §1).
`{run}` 도 `{file_id}` 도 쓰지 않는다 — **축이 아닌 것을 신원 자리에 두지 않는다.**
`run`(모듈)은 이미 `run_id` 안에 재료로 들어가 있다.

**「같은 자리에 두 번 써도 안전하다」를 지탱하는 것은 `run_id` 가 «결정론적»이라는 사실
하나뿐이다** — `uuid5(job_id : component_id : run : ordinal)`. 난수였다면 타임아웃 스윕이
되돌려 다시 보낼 때마다 스토리지에 고아 산출물이 하나씩 쌓인다.
내용 해시를 계산하지 않으므로 **잃는 것 — 파일 변조·손상을 감지할 수단이 없다.**

---

## 7. connection 은 방향을 갖는다

```mermaid
flowchart LR
    SRC[("원천<br/>FTP · NAS · S3 · DB")]
    DST[("목적지")]
    CONN["ardp-connector"]
    S3[("s3://ardp/job/…")]
    PACK["ardp-packager"]

    SRC -- "direction: inbound<br/>read()" --> CONN
    CONN -- "raw/" --> S3
    S3 -- "bundle.tar.gz" --> CONN
    CONN -- "direction: outbound<br/>write()" --> DST
    PACK -- "번들을 놓는다" --> S3
```

**source 와 destination 은 같은 것이다.** FTP 에서 받는 것과 FTP 로 보내는 것은
같은 드라이버의 두 방향이고, 접속 정보·인증·실패 처리가 전부 같다. 다른 것은 화살표뿐이다.

그래서 **배포도 connector 가 한다** — packager 는 번들을 스토리지에 놓는 데서 끝난다.
connection 을 소유하지 않은 컴포넌트가 거기 쓰려면 형제 DB 공유나 import 가 필요하고,
둘 다 대전제 위반이다.

---

## 8. 교체 — 무엇이 무중단이고 무엇이 아닌가

```mermaid
flowchart TB
    subgraph OK["무중단 교체 가능"]
        A1["ardp-connector"]
        A2["ardp-extractor"]
        A3["ardp-domain-agent"]
        A4["ardp-governance"]
        A5["ardp-packager"]
        A6["ardp-app-orchestrator"]
    end

    subgraph CAREFUL["단일 장애점 — 여러 벌로 떠야 한다"]
        B1["ardp-app-api<br/>replicaCount ≥ 2"]
        B2["portal<br/>replicaCount ≥ 2"]
    end

    subgraph NEVER["무중단이 «불가능»한 자리"]
        C1["ardp-core<br/>바뀌면 여섯이 전부 재배포"]
    end

    C1 -- "그래서 앞뒤 호환으로만 바꾼다" --> OK
```

| 층 | 지킬 것 |
|---|---|
| **컴포넌트** | 무상태 — **작업번호를 발급하지도 보관하지도 않는다.** 죽으면 콜백이 유실될 뿐이고 그것은 우리 스윕이 되돌린다 · SIGTERM 에 진행 중 응답은 끝낸다 · 같은 `output_uri` 에 두 번 써도 안전 |
| **`ardp-core`** | 필드 추가는 optional + 기본값 · 삭제·의미변경 금지 · **모르는 enum 값에 죽지 않는다** |
| **오케스트레이터** | 진행 상태는 DB 에 · 선점은 만료로 회수 · **연결 거부는 `attempt_count` 를 올리지 않는다** · 성공하면 리셋 |
| **`ardp-app-api`** | 무상태 · `replicaCount ≥ 2` · 뒤가 죽어도 502 만 내고 자기는 안 죽는다 |
| **배포** | `readiness` ≠ `liveness` · `maxUnavailable: 0` · PDB · `terminationGracePeriod` |

> **「down 된다」는 두 가지다.** 화면이 안 뜨는 것은 즉시 알지만,
> **처리 중이던 파일이 조용히 `FAILED` 로 죽는 것은 아무도 모른다.**
> 컴포넌트 교체는 첫째를 거의 안 건드리고 **둘째를 정확히 파괴한다.**

---

## 9. 지금 «없는» 것 — 그림과 현실의 차이

위 그림의 점선이 여기 대응한다. 상세는 각 컴포넌트의 `result.md` 「어긋남」 절.

| 무엇 | 상태 | 어디 |
|---|---|---|
| `ardp-domain-agent` 컨테이너 | 계약만 있다. 외주 합의 전 | [domain-agent](components/ardp-domain-agent/result.md) |
| `ardp-governance` · `ardp-packager` 서비스 표면 | 라이브러리다. 프로세스로 못 뜬다 | 각 `result.md` |
| `ardp-connector` · `ardp-domain-agent` 의 `/execute` | 배선은 5단계 전부 있다(`OR-207`). 담당이 아직 그 표면을 안 연다 — `doctor` 가 회색으로 표시하고, 뜨는 순간 대기열이 흘러간다 | [orchestrator OR-207](components/ardp-app-orchestrator/result.md) |
| ~~콜백 토큰을 없앤 전제~~ | **해소됨** (`OR-105`) — 토큰을 되살렸다. `?t=` 가 경로 대신 쿼리에 실린다 | [orchestrator OR-105](components/ardp-app-orchestrator/result.md) |
| ~~`ardp-domainAgent` 표기~~ | **해소됨** (`OR-202`) — kebab-case 로 통일 | [orchestrator OR-202](components/ardp-app-orchestrator/result.md) |
| 수집(`connector/main`)의 계약 형태 | connector 는 «우리» 컴포넌트인데 굳이 콜백을 왕복할 이유가 있는지 안 정했다 | [interface.md §2.2](../contracts/interface.md) |
| **콜백 유실을 아는 데 최대 120분** | 스윕은 만들었으나 배선의 스케줄이 기본 `STOPPED` 다. 켜는 것은 `dagsterctl schedule on` | [orchestrator O-14](components/ardp-app-orchestrator/result.md) |
| extractor 의 **임베딩** | 지도는 「파싱·청크·임베딩 셋」인데 산출물에 벡터가 없다. `GET /embedding-contract` 도 미정 | [extractor E-3](components/ardp-extractor/result.md) |
| **벤더링된 컴포넌트가 검사 밖** | `ardp-extractor` 는 워크스페이스 밖이고 자기 `uv.lock` 을 갖는다. 규칙이 그 예외를 아직 «적어 두지» 않았다 | [orchestrator O-16](components/ardp-app-orchestrator/result.md) |
| `contracts/interface.md` §3 인터페이스 목록 | 예시 한 줄(`CN-IF-001`)뿐이다. **컴포넌트 자체가 예시 단계** | [interface.md](../contracts/interface.md) |
| `ardp-app-api` 의 응답 모델 | 없다. **어느 층도 런타임 검증을 안 한다** | [app-api](components/ardp-app-api/result.md) |
| `ardp-app-api` → 오케스트레이터 중계 | `/jobs/definitions/*` 가 404 다. REST 표면이 아직 없다 | [orchestrator O-4](components/ardp-app-orchestrator/result.md) |
| `deploy/chart/` | **존재하지 않는다.** 무중단 설정이 놓일 자리가 없다 | [app-api A-4](components/ardp-app-api/result.md) |
| 규칙 10 집행 테스트 | 9개 중 1개만 존재 | CLAUDE.md 규칙 10 |

**2026-08-25 에 이 표에서 빠진 것** — `ardp-extractor` 컨테이너(있다) · 새 상태 기계의
Dagster 배선(`extract_*` 둘은 섰다) · `pipeline_*` 테이블의 DDL(있다) ·
`.env.example` 의 옛 단계 어휘(`PARSER`·`CHUNKER`·`EMBEDDER`, 지웠다).

---

## 10. 더 읽을 것

| 어디 | 무엇 |
|---|---|
| [`../CLAUDE.md`](../CLAUDE.md) | 횡단 규칙 10개와 그것을 집행하는 테스트 |
| [`adr/`](adr/) | 왜 그렇게 정했는가 |
| [`guide/`](guide/) | 컴포넌트별 개발 «전» 가이드 |
| [`components/`](components/) | 컴포넌트별 `plan.md`(계획) · `result.md`(결과 · 어긋남) |
| [`../contracts/interface.md`](../contracts/interface.md) | 인터페이스 명세 — **정본.** 아직 못 정한 절은 「미정」으로 표시된다 |
