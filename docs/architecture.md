# ARDP 아키텍처 — 전체 그림

> **이 문서는 «지금»을 그린다.** 마지막으로 현실과 맞춘 날은 **2026-09-07** 이다
> (개발서버 `docker compose` 기준). 결정의 이유는 [`adr/`](adr/), 계약의 정본은
> [`../contracts/interface.md`](../contracts/interface.md), 횡단 규칙은 [`../CLAUDE.md`](../CLAUDE.md) 다.
>
> **범례** — 실선은 실제로 도는 것, **점선은 아직 없는 것**이다.
> 「있다」와 「있어야 한다」를 같은 선으로 그리면 그림이 거짓말을 한다.
>
> 오늘 시점의 세부 목록(열려 있는 API · 테이블 · 카탈로그 · 화면)은
> [`current-state-2026-09-07.md`](current-state-2026-09-07.md) 에 따로 있다. 그 문서는 스냅샷이고
> 이 문서는 구조다.
>
> **구조 그림의 정본은 [`architecture/`](architecture/README.md) 의 LikeC4 모델이다** (파일럿, 2026-09-07).
> 아래 mermaid 지도는 그 모델과 같은 것을 말해야 하고, 모델은 `tests/architecture/test_20` 이
> 코드와 대조한다. 그림을 보려면 `make arch-dev`, PNG 는 `make arch-png`.

---

## 1. 컴포넌트 지도

```mermaid
flowchart TB
    subgraph BROWSER["브라우저"]
        PORTAL["portal :3000<br/>Next.js · 화면만 · BFF 없음"]
    end

    subgraph GATE["유일한 문"]
        API["ardp-app-api :8000<br/>리버스 프록시 · 라우팅표 · CORS · Swagger 취합<br/>/api/v1"]
    end

    subgraph OURS["우리 컴포넌트"]
        CONN["ardp-connector :8110<br/>커넥션 · 스캔 · 수집(main)"]
        ORCH["ardp-app-orchestrator<br/>:3071 콜백 + Job REST · :3070 Dagster<br/>순서 · 상태 기계"]
        GOV["ardp-governance :8103<br/>판정 + policy_version<br/>라이브러리 — 서비스 아직 없음"]
        PACK["ardp-packager :8104<br/>팩 봉인<br/>라이브러리 — 서비스 아직 없음"]
    end

    subgraph VENDOR["프로세서 컨테이너 (외주)"]
        EXT["ardp-extractor :8101<br/>파싱 · 청크<br/>개발서버에 안 떠 있음"]
        DA["ardp-domain-agent :8102<br/>의미 · 관계<br/>아직 없다"]
    end

    subgraph STATE["상태 있는 것 — 개발서버에 이미 떠 있다"]
        PG[("PostgreSQL<br/>ardp (orc_ · con_ · gov_) · dagster")]
        S3[("SeaweedFS S3<br/>버킷 ardp")]
    end

    PORTAL -- "fetch · 아는 주소는 이것 하나" --> API

    API -- "/data-connector/*" --> CONN
    API -- "/jobs/definitions/*" --> ORCH
    API -. "/governance/* → 502" .-> GOV
    API -. "/packager/* → 502" .-> PACK

    ORCH -- "POST /main/execute" --> CONN
    ORCH -. "POST /main/execute" .-> EXT
    ORCH -. "POST /semantic_analysis · /relation_extraction /execute" .-> DA
    ORCH -. "POST /bundling · /publishing /execute" .-> PACK
    CONN -- "POST /callback/{run_id}?t=" --> ORCH

    ORCH --- PG
    CONN --- PG
    CONN --- S3
    GOV -. "gov_ 표는 있다" .- PG

    classDef vendor stroke-dasharray:5 5
    class EXT,DA vendor
```

**세 가지가 이 그림의 전부다.**

1. **화면이 아는 주소는 `ardp-app-api` 하나**다. 컴포넌트가 늘어도 안 는다.
2. **실행 경로와 화면 경로는 다르다.** 화면은 `app-api` 를 지나 오케스트레이터의 REST(`/jobs`)를
   보고, 컴포넌트 사이의 실행(`/execute` · `/callback`)은 `app-api` 를 지나지 않는다.
3. **공유 계층이 없다.** `ardp-core` 는 사라졌다. 컴포넌트는 `import` 로 만나지 않고
   HTTP 로만 만난다. `doctor` · `demo` 뼈대는 컴포넌트마다 한 벌씩 갖는다 (`console.py`).

### 컴포넌트가 어디서 뜨나 (개발서버 10.240.1.10)

| 컴포넌트 | 뜨는 방식 | 빌드 | 상태 |
|---|---|---|---|
| portal | 루트 `docker-compose.yml` · `node:22-slim` + 소스 bind | 없음 (`next dev`) | 떠 있음 |
| ardp-app-api | 루트 compose | `build/Dockerfile.api` | 떠 있음 |
| ardp-connector | 루트 compose | `backend/ardp-connector/Dockerfile` (자기 락) | 떠 있음 |
| ardp-app-orchestrator | 루트 compose · `orchestrator-api` + `orchestrator-ui` | `build/Dockerfile.orchestrator` | 떠 있음 |
| ardp-governance | 없음. `.env` 는 호스트 `:8103` 을 가리킨다 | 없음 | **안 떠 있음** |
| ardp-packager | 없음. `.env` 는 호스트 `:8104` | 없음 | **안 떠 있음** |
| ardp-extractor | 없음. `.env` 는 호스트 `:8101` | `backend/ardp-extractor/Dockerfile` | **안 떠 있음** |
| ardp-domain-agent | 없음 | 없음 | 계약만 |
| PostgreSQL · SeaweedFS · FTP | `infra/compose/docker-compose.yml` (같은 프로젝트 이름 `ardp-dev`, `make infra-up`) | 공식 이미지 | 떠 있음 |

> 앱 compose 와 인프라 compose 가 프로젝트 이름을 공유하는 것은 「`postgres` 라는 호스트명이
> 앱에서 보이게」 하려는 임시 결정이다. 그 대가로 `docker compose up` 이 서로를 orphan
> 으로 경고한다. **`--remove-orphans` 를 주면 DB 가 내려간다.** `include:` 로 묶을지,
> 프로젝트를 나누고 네트워크만 external 로 붙일지 **미정.**

---

## 2. 두 개의 경로 — 화면 경로와 실행 경로

### 2.1 화면 경로 — `ardp-app-api` 의 라우팅표

`app-api` 는 컴포넌트마다 프리픽스 하나를 열고 그 밑을 통째로 중계한다. 표는 코드가 아니라
`.env` 다 — `ARDP_<이름>_URL` · `ARDP_<이름>_PREFIX` 한 쌍이 한 줄이고, **컴포넌트 교체는
그 한 줄**이다 (`gateway/config.py` 의 `_COMPONENT_FIELDS`).

| 브라우저가 부르는 것 | 가는 곳 | 지금 |
|---|---|---|
| `/api/v1/health` | app-api 자신 | 200 |
| `/api/v1/data-connector/*` | `ARDP_CONNECTOR_URL` = `http://connector:8110` | 200 |
| `/api/v1/jobs/definitions/*` | `ARDP_ORCHESTRATOR_CALLBACK_URL` = `http://orchestrator-api:3071` | 200 |
| `/api/v1/governance/*` | `ARDP_GOVERNANCE_URL` = `http://10.240.1.10:8103` | **502** — 서비스 없음 |
| `/api/v1/packager/*` | `ARDP_PACKAGER_URL` = `http://10.240.1.10:8104` | **502** — 서비스 없음 |
| `/docs` · `/docs/specs/{component}` | Swagger UI 취합. 컴포넌트의 `/openapi.json` 을 1.5초 타임아웃으로 가져와 60초 캐시 | 떠 있는 것만 보인다 |

- 중계하는 메서드는 GET · POST · PUT · PATCH · DELETE 다. 브라우저가 쓰는 것만.
- 중계 라우트는 OpenAPI 에서 **숨긴다** (`include_in_schema=False`). 컴포넌트가 자기 스키마를
  내고, app-api 는 그것을 `/docs/specs/{component}` 로 보여 줄 뿐이다.
- 뒤가 죽으면 **502 만 내고 자기는 안 죽는다.** `ARDP_OUTSOURCED_TIMEOUT_S` 가 상한이다.
- 도메인 로직은 없다. `if provider == …` 가 생기는 순간 app-api 는 또 하나의 백엔드다 (규칙 6).

### 2.2 실행 경로 — 오케스트레이터와 컨테이너

```mermaid
sequenceDiagram
    autonumber
    participant UI as portal → app-api
    participant OA as orchestrator-api :3071
    participant D as Dagster :3070<br/>(센서 · 잡)
    participant C as 컨테이너<br/>(connector 등)

    UI->>OA: POST /jobs {job_name, scan_ids, destination…}
    OA->>OA: orc_job DRAFT · orc_job_connection 사본 · 1단계 run REGISTERED
    UI->>OA: POST /jobs/{id}/start
    OA->>OA: orc_job RUNNING

    Note over D: activate_jobs 센서 — RUNNING 인데 REQUESTED 가 없는 Job
    D->>D: REGISTERED → REQUESTED

    Note over D,C: dispatch_<component>_<module> 잡 — 대기열이 비지 않았을 때만
    D->>C: GET /health  (보내기 «전» 1회)
    C-->>D: 200 {status, component, component_version, runs}
    D->>D: claim — SKIP LOCKED · 즉시 커밋 · REQUESTED → RUNNING
    D->>C: POST /{module}/execute {input_uri, output_uri, callback_url, parameters}
    C-->>D: 202 {accepted, component_version}

    C->>C: 일한다 (1분~1시간)
    C->>OA: POST /callback/{run_id}?t={token} {status, status_msg, output_uri, component_version}
    OA->>OA: RUNNING → COMPLETED|FAILED · 같은 트랜잭션에서 다음 단계 run 생성 · 끝이면 Job DONE
    OA-->>C: 200 {ok}

    Note over D: sweep_runs (10분 스케줄) — 콜백이 안 온 run 을 REQUESTED 로 되돌린다
```

**왜 이렇게 나뉘는가**는 [ADR 0003](adr/0003-orchestrator.md) 과
[`contracts/interface.md`](../contracts/interface.md) §2 에 있다. 여기서는 셋만 다시 적는다.

| | |
|---|---|
| **보내고 기다리지 않는다** | 202 를 받으면 연결을 끊는다. 200 을 주는 컨테이너는 「기다렸다」는 뜻이라 `ContractViolation` 이다 |
| **신원은 우리가 만든다** | `run_id` 는 오케스트레이터가 계산해 `callback_url` 경로에 실어 보낸다. 컨테이너는 작업번호를 발급하지도 보관하지도 않는다 |
| **`output_uri` 를 우리가 정한다** | 재실행이 같은 자리에 같은 결과를 쓴다. 타임아웃 스윕이 되돌려 다시 보내도 안전한 근거가 이것이다 |

---

## 3. 오케스트레이터 — 순서 · 상태 · 표

### 3.1 파이프라인 표

순서와 담당은 코드의 표 하나가 정한다 (`stages/table.py` 의 `PIPELINE`). 단계의 신원은
`(component_nm, module_nm)` 짝이고, `sequence_no` 는 표시용이다.

| # | component_nm | module_nm | run_type | 지금 |
|---|---|---|---|---|
| 1 | ardp-connector | main | 1-file | 연다 (`runs: ["main"]`) |
| 2 | ardp-extractor | main | 1-file | 컨테이너가 개발서버에 없다 |
| 3 | ardp-domain-agent | semantic_analysis | 1-file | 추출 결과 파일당 1건 |
| 4 | ardp-domain-agent | relation_extraction | n-file | 컨테이너가 없다 |
| 5 | ardp-packager | bundling | n-file | 서비스가 없다 |
| 6 | ardp-packager | publishing | n-file | 서비스가 없다. 목적지 사본을 받는 유일한 단계 |

run 이 실제로 가리키는 것은 카탈로그 `orc_component_module` 의 `module_id` 다. 이름 짝으로
찾는다. 카탈로그에 없으면 Job 등록이 503 이다 — 「migrate 가 안 돌았다」는 뜻이다.

### 3.2 상태 기계 — 상태를 갖는 것은 run 하나다

```mermaid
stateDiagram-v2
    [*] --> REGISTERED : POST /jobs — 1단계 run. 대기열이 «아니다»
    REGISTERED --> REQUESTED : activate_jobs 센서 (Job 이 RUNNING 일 때)
    [*] --> REQUESTED : 앞 단계의 «콜백»이 다음 단계 run 을 만든다
    REQUESTED --> RUNNING : dispatch — health 200 → POST /execute → 202
    RUNNING --> COMPLETED : 콜백 COMPLETED
    RUNNING --> REQUESTED : 콜백 FAILED · 스윕 — 한계 «안»이면 대기열로
    RUNNING --> FAILED : 한계를 넘었다
    REQUESTED --> ABORTED : Job 취소
    COMPLETED --> [*]
    FAILED --> [*]
    ABORTED --> [*]
```

| Job | 뜻 |
|---|---|
| `DRAFT` | 등록만 했다. 밤사이 돌지 않는다 |
| `RUNNING` | `start` 를 눌렀다. 센서가 첫 run 을 대기열에 올린다 |
| `DONE` · `FAILED` · `CANCELED` | 끝 |

- **`REQUESTED` 가 곧 대기열이다.** 제출이 실패해도 되돌릴 것이 없다.
- **재시도는 `attempt_seq` 다.** 같은 `run_id` 에 시도 행이 쌓인다. **행이 곧 계보다** —
  별도 이벤트 테이블이 없다.
- 전이는 조건부 UPDATE 하나다. 같은 콜백이 두 번 와도 두 번째는 0행이고 **200 을 준다.**

### 3.3 ERD — 오케스트레이터가 소유하는 여섯 표

DDL 정본은 [`schema/ddl/`](../backend/ardp-app-orchestrator/schema/ddl/) 의 `001`~`006` 이고
적용 기록은 `orc_migrations` 다. 이 그림은 요약이다. 어긋나면 `.sql` 이 옳다.

```mermaid
erDiagram
    orc_component ||--o{ orc_component_module : "컴포넌트가 여는 모듈"
    orc_component_module ||--o{ orc_run : "module_id — run 이 가리키는 «단계»"
    orc_run_type ||--o{ orc_run : "1-file · n-file · api · block · section"
    orc_job ||--o{ orc_run : "축① 어느 지시서인가"
    orc_job ||--o{ orc_job_connection : "접속 정보 «사본»"
    orc_job_connection ||--o{ orc_run : "어느 사본으로 접속할지"

    orc_component {
        bigint component_id PK
        text component_nm UK "kebab-case. 경로·계보에 남는 이름"
        text version
        text owner "ours | outsourced"
        boolean is_enabled
    }
    orc_component_module {
        bigint module_id PK
        bigint component_id FK
        text module_nm "main · semantic_analysis · bundling …"
        jsonb parameters "execute 의 parameters 스키마"
        boolean is_enabled
    }
    orc_run_type {
        text run_type PK
        text description "값을 늘리는 법은 INSERT 한 줄"
    }
    orc_job {
        bigint job_id PK
        text title
        text status "DRAFT RUNNING DONE FAILED CANCELED"
        text status_msg
        jsonb parameters
        timestamptz status_changed_at
    }
    orc_job_connection {
        bigint job_connection_id PK
        bigint job_id FK
        text role "source | destination"
        bigint origin_connection_id "connector 의 원본 — 참조만"
        text connection_nm
        text connection_type
        jsonb config
        text secret
    }
    orc_run {
        uuid run_id PK "결정론적 — 재시도가 같은 자리에 쓴다"
        integer attempt_seq PK "시도. 행이 곧 계보"
        bigint job_id FK
        bigint module_id FK
        text run_type FK
        bigint job_connection_id FK
        text input_uri
        text output_uri "프리픽스. 콜백이 이 밑인지 검사한다"
        text status "REGISTERED REQUESTED RUNNING COMPLETED FAILED ABORTED"
        text status_msg
        timestamptz requested_at
        timestamptz completed_at
    }
```

> **옛 그림과 다른 점.** `job_file` · `pipeline_run_target` · `pipeline_run_event` 가 없다.
> 대상 원장은 **1단계 run 자체**이고(`POST /jobs` 가 `scan_ids` 마다 run 을 만든다),
> 계보는 `attempt_seq` 행이다. 접속 정보는 `orc_job_connection` 에 **사본으로 굳는다** —
> 사용자가 커넥션을 고치거나 지워도 Job 은 등록할 때의 정보로 끝까지 돈다.

### 3.4 배선 — Dagster 를 아는 유일한 곳

`definitions.py` 하나가 엔진을 안다. `stages/` · `adapters/` 는 dagster 를 import 하지
않는다 (규칙 5). 잡은 얇고, 일은 `stages/external.py` 의 평범한 함수가 한다.

| 잡 | 센서 / 스케줄 | 하는 일 |
|---|---|---|
| `activate_jobs` | `activate_jobs_sensor` | RUNNING 인 Job 의 `REGISTERED` → `REQUESTED` |
| `dispatch_connector_main` | `connector_main_sensor` | 대기열이 비지 않았을 때만 보낸다 |
| `dispatch_extractor_main` | `extractor_main_sensor` | 〃 |
| `dispatch_domain_agent_semantic_analysis` | `domain_agent_semantic_analysis_sensor` | 〃 |
| `dispatch_domain_agent_relation_extraction` | `domain_agent_relation_extraction_sensor` | 〃 |
| `dispatch_packager_bundling` | `packager_bundling_sensor` | 〃 |
| `dispatch_packager_publishing` | `packager_publishing_sensor` | 〃 |
| `sweep_runs` | `sweep_schedule` (10분) | 콜백이 안 온 run 을 되돌린다 |

**전부 기본 `STOPPED` 다.** 개발서버도 지금 STOPPED 다 — 켜기 전에는 Job 을 `start` 해도
아무것도 움직이지 않는다. 켜는 것은 Dagster UI(:3070) 또는 `dagster sensor start` 다.
인스턴스 설정은 `deploy/dagster/dagster-local.yaml` (Postgres 저장소 · 동시 런 2).

### 3.5 마이그레이션의 규약 — 컴포넌트마다 다르다

| 컴포넌트 | 기록 표 | 재실행 |
|---|---|---|
| orchestrator | `orc_migrations` | 안 돈 파일만. 기록 표 이전 DB 는 `_baseline` 이 001~005 를 기록만 한다 |
| connector | `con_migrations` | 안 돈 파일만 |
| governance | **없다** | 매번 전부. 파일이 재실행을 견디게 쓰여 있다 |

셋을 하나로 맞출지 **미정.** 배포 전에 각 이미지로 `python -m src migrate` 를 돌린다는 것만 같다.

---

## 4. 커넥터 — 커넥션 · 스캔 · 수집

커넥터는 워크스페이스 **밖**이다. 자기 `uv.lock` · 자기 Dockerfile · 자기 테스트 DB 를 갖는다.
설정 접두사는 `CONNECTOR_` 지만 공용 값(`ARDP_PG_DSN` · `ARDP_S3_*`)은 루트 `.env` 의 키를
그대로 읽는다.

| 표면 | 누가 부르나 | 무엇 |
|---|---|---|
| `/connection-types` · `/connections/*` | 화면 (app-api 경유) | 등록 폼 · 등록 · 테스트 · 수정 · 삭제 |
| `/scans/*` | 화면 | 원천의 **목록만** 만든다. 내용은 안 옮긴다 |
| `POST /main/execute` | 오케스트레이터 | 항목 1건을 원천에서 읽어 스토리지에 놓고 콜백 |
| `/health` · `/ready` | 오케스트레이터 · 배포 | `runs: ["main"]` — 여는 모듈을 말한다 |

- 오류는 RFC 9457 형식이다. 화면은 `code` 로 분기한다. **루트 `/` 는 404 다** — 문서는 `/docs`.
- 오브젝트 스토리지 설정이 없으면 `/main/execute` 만 503 이다. 커넥션 · 스캔은 그대로 돈다.
- 소유하는 표는 `con_connections` · `con_scans` · `con_scan_items` · `con_collect_runs` 다.
  오케스트레이터는 이 표를 읽지 않는다 — `POST /jobs` 가 `scan_ids` 를 받아 **HTTP 로** 확인한다.

**connection 은 방향을 갖는다.** 원천에서 받는 것은 connector 의 `main` 이고, 목적지로
보내는 것은 **packager 의 `publishing`** 이다 (2026-09-07, 옛 `connector/deliver` 는 내렸다).
목적지 사본(`role = 'destination'`)은 `publishing` run 만 가리킨다. **packager 서비스는 아직 없다.**

---

## 5. 거버넌스의 방향 — 판정은 «조건»이지 «단계»가 아니다

```mermaid
flowchart LR
    CONN["ardp-connector"]
    EXT["ardp-extractor"]
    DA["ardp-domain-agent"]
    PACK["ardp-packager"]
    GOV["ardp-governance :8103<br/>정책 번들 · policy_version"]
    UI["화면"]
    API["ardp-app-api"]

    CONN -. "판정 요청" .-> GOV
    EXT  -. "판정 요청" .-> GOV
    PACK -. "판정 요청" .-> GOV
    DA   -. "판정 요청" .-> GOV
    DA   -. "신규 «후보» 규칙" .-> GOV
    UI -- "승인 · 반려" --> API
    API -. "중계 (502)" .-> GOV
```

| | |
|---|---|
| **넷이 판정을 «받는다»** | connector · extractor · domain-agent · packager |
| **규칙을 «제안»하는 것은 domain-agent 하나** | 직접 바꾸지 않는다 — 후보를 만든다 |
| **승인은 사람이 한다** | 화면 → app-api → governance |

컨베이어에 `GOVERNED` 상태를 끼우지 않는다. 판정은 일이 아니라 **일의 조건**이다.
**거버넌스가 안 뜨면 멈춘다** — 대전제(독립 가동)에 의도적으로 양보하는 유일한 지점이다.

**지금.** 거버넌스는 라이브러리다 (`BundleGovernance` · `PolicyBundle` · `Decision`).
`python -m src` 에 `doctor` · `demo` · `migrate` · `seed` · `release` 가 있고, 표
`ardp.gov_*` 14개는 2026-09-07 에 개발서버 DB 에 만들었다. **HTTP 표면이 없어서** 화면의
거버넌스 메뉴와 컴포넌트의 판정 요청은 아직 닿을 곳이 없다. 옛 `governance.*` 스키마가 DB 에
남아 있다 (데이터 없음, 정리 대상).

---

## 6. 소유 — 「누가 쓰는가」보다 「누가 소유하는가」

스키마는 `ardp` 하나이고 **소유는 접두사가 말한다.**

| 접두사 | 소유 | 표 |
|---|---|---|
| `orc_` | ardp-app-orchestrator | component · component_module · run_type · job · job_connection · run · migrations |
| `con_` | ardp-connector | connections · scans · scan_items · collect_runs · migrations |
| `gov_` | ardp-governance | domain · term · term_expression · rule · rule_type · rule_policy · policy_version · policy_rule · policy_expression · expression_type · origin · ref_type · evidence · change_log |

컴포넌트는 남의 접두사를 읽지 않는다. 필요하면 HTTP 로 묻는다 (`POST /jobs` 의 `scan_ids` 검증).
**DDL 정본은 컴포넌트 안**이고, `infra/compose/postgres/init/` 는 로컬 콜드스타트에서 그것을
부르는 얇은 진입점일 뿐이다.

### 스토리지 경로

```
s3://ardp/job/{job_id}/{component_id}/{run_id}/    ← run 의 산출물 자리 (프리픽스)
s3://ardp/job/{job_id}/bundle.tar.gz               ← Job 단위 번들 (packager · 아직 없음)
```

경로가 곧 관리 ID 셋이다. 컨테이너에는 `s3://` 가 아니라 **HTTP URL** 을 준다 — 주는 순간
엔드포인트 · 자격증명 · SDK 를 알아야 하고 지금 자격증명은 버킷 전부를 여는 열쇠다.

---

## 7. 빌드와 설정 — 무엇이 어디서 정해지나

### 7.1 설정은 루트 `.env` 하나

각 컴포넌트가 `pydantic-settings` 로 직접 읽는다. 컨테이너는 파일이 아니라 `env_file` 로 같은
값을 받는다. **컴포넌트 주소는 `ARDP_<이름>_URL` 한 줄**이고 그것이 교체 지점이다.

| 값 | 개발서버 | 뜻 |
|---|---|---|
| `ARDP_CONNECTOR_URL` | `http://connector:8110` | compose 안 이름 |
| `ARDP_ORCHESTRATOR_CALLBACK_URL` | `http://orchestrator-api:3071` | 콜백 «과» Job REST 둘 다 이 문이다 |
| `ARDP_ORCHESTRATOR_URL` | `http://orchestrator-ui:3070` | Dagster UI. 지금 아무도 안 읽는다 |
| `ARDP_GOVERNANCE_URL` · `ARDP_PACKAGER_URL` · `ARDP_EXTRACTOR_URL` | `http://10.240.1.10:810x` | 호스트에서 뜬다는 전제. 지금 안 떠 있다 |
| `ARDP_API_HOST` · `ARDP_API_PORT` | `10.240.1.10` · `8000` | **브라우저가** app-api 를 부를 주소. 포털이 빌드 시점에 굽는다 |

### 7.2 import 이름 `src` — 지금 가장 큰 구조 부채

네 컴포넌트(app-api · orchestrator · governance · packager)가 전부 import 이름을 `src` 로
쓴다 (규칙 9). 한 파이썬 환경에 둘 이상 깔리면 `.pth` 순서로 하나만 보이고 나머지는 조용히
가려진다. 이것이 낳는 것:

- **루트 `.venv`(검사용)에서 `src` 는 app-api 다.** governance · orchestrator 는 깔려 있어도
  `src` 로 닿을 수 없다. 그래서 `tools/export_api_schema.py` 는 컴포넌트마다 그 컴포넌트의
  `.venv` 로 «따로» 불린다 (`frontend/packages/api-client/scripts/generate-api-schema.mjs`).
- **이미지 안에서 `uv run` 을 쓰면 안 된다.** 워크스페이스 루트에서 `uv run` 은 기동 때마다
  루트 프로젝트를 sync 해 형제를 끼워 넣는다. 그래서 `Dockerfile.api` 와 compose 는 venv 의
  실행 파일을 직접 부른다. `Dockerfile.orchestrator` 의 ENTRYPOINT 를 어느 쪽으로 고정할지
  (`PATH` 직접 실행 vs `uv run --no-sync`) **미정.**
- 모듈별 `.venv`(`make install-modules`)는 `--package` 로 하나만 깔아서 문제가 없다.

「루트 .venv 가 전부를 덮는다」(6장)와 「import 이름은 `src`」(1장)는 양립하지 않는다.
둘 중 하나를 골라야 한다. **미정.**

### 7.3 이미지

| 이미지 | 파일 | 특징 |
|---|---|---|
| app-api | `build/Dockerfile.api` | 컨텍스트 루트. `uv sync --package ardp-app-api`. venv 를 PATH 에 |
| orchestrator | `build/Dockerfile.orchestrator` | 〃 + `engine` extra (dagster-postgres · webserver). ENTRYPOINT 미정 |
| connector | `backend/ardp-connector/Dockerfile` | 자기 락. 멀티스테이지. `USER connector` |
| portal (운영) | `build/Dockerfile.web` | `next build` standalone. 개발 compose 는 안 쓴다 |
| engine | `build/Dockerfile.engine` | **죽은 것.** `ardp-engine` CLI 가 없다. `Makefile` 의 `images` 도 같이 낡았다 |

---

## 8. 교체 — 무엇이 무중단이고 무엇이 아닌가

| 층 | 지킬 것 |
|---|---|
| **컴포넌트** | 무상태 — 작업번호를 발급하지도 보관하지도 않는다. 죽으면 콜백이 유실될 뿐이고 스윕이 되돌린다. 같은 `output_uri` 에 두 번 써도 안전 |
| **오케스트레이터** | 진행 상태는 DB 에. 선점은 만료로 회수. 연결 거부는 시도 횟수를 올리지 않는다 |
| **`ardp-app-api`** | 무상태. 뒤가 죽어도 502 만 내고 자기는 안 죽는다 |
| **배포** | `deploy/chart/` 가 **없다.** `deploy/values/` 만 남아 있다. 무중단 설정이 놓일 자리가 아직 없다 |

> **「down 된다」는 두 가지다.** 화면이 안 뜨는 것은 즉시 알지만, **처리 중이던 파일이 조용히
> `FAILED` 로 죽는 것은 아무도 모른다.** 컴포넌트 교체는 첫째를 거의 안 건드리고 둘째를 정확히
> 파괴한다.

---

## 9. 지금 «없는» 것 — 그림과 현실의 차이

| 무엇 | 상태 |
|---|---|
| `ardp-governance` · `ardp-packager` 의 HTTP 표면 | 라이브러리다. `serve` 가 없다. app-api 중계는 502 |
| `ardp-extractor` 가 개발서버에 | Dockerfile 은 있다. 떠 있지 않다 |
| `ardp-domain-agent` | 계약만 |
| packager 의 `bundling` · `publishing` | 카탈로그 · 표에는 있고 packager 서비스가 없다 |
| Dagster 센서 · 스케줄 | 전부 `STOPPED`. 켜야 파이프라인이 움직인다 |
| 포털의 Job 목록 · 상세 | `app/api/mock/orchestrator/*` **Next Route Handler 목업**을 부른다. 4장 「BFF 없음」과 어긋난다. 등록(`jobs/new`)만 실제 경로(`/api/v1/jobs/definitions/*`)를 쓴다 |
| `ardp-app-api` 의 응답 모델 | 중계 라우트는 스키마에서 숨겨져 있다. 프론트 타입은 컴포넌트 앱에서 직접 뽑고, 생성물(`packages/api-client/generated/`)은 커밋된다 — `pnpm codegen:check` 가 드리프트를 잡는다 |
| 아키텍처 검사 test_02 | main 에서 빨강. connector 의 `CONNECTOR_*` 키가 루트 `.env.example` 에 없다 |
| 오케스트레이터 `doctor` 의 표 목록 | 아직 옛 이름(`component` · `run` …)을 찾는다. 실동작에는 영향 없음 |
| `deploy/chart/` | 없다. `make deploy` 는 죽는다 |
| ADR | `0003` 하나. CLAUDE.md 가 인용하는 0004 · 0006 · 0015 는 파일이 없다 |
| 옛 스키마 `governance.*` · `ardp_bak.*` | DB 에 남아 있다. 정리 대상 |
| 컴포넌트 주소의 이중성 | CLAUDE.md 지도는 connector 를 `:8100` 이라 적고 서비스는 `:8110` 에서 듣는다. 커넥터는 2026-10-14 부터 `ARDP_CONNECTOR_PORT` 를 읽으므로 `.env` 에 8100 이 남아 있으면 그 포트로 뜬다 |

---

## 10. 더 읽을 것

| 어디 | 무엇 |
|---|---|
| [`../CLAUDE.md`](../CLAUDE.md) | 횡단 규칙과 그것을 집행하는 `tests/architecture/` |
| [`adr/0003-orchestrator.md`](adr/0003-orchestrator.md) | 지휘는 여기, 처리는 컴포넌트. 관리 ID 셋 |
| [`design/0001-job-registration-and-collection.md`](design/0001-job-registration-and-collection.md) | Job 등록부터 수집까지 — 구현됨 |
| [`../contracts/interface.md`](../contracts/interface.md) | 인터페이스 명세 — **정본.** 못 정한 절은 「미정」 |
| [`../backend/ardp-app-orchestrator/docs/schema.md`](../backend/ardp-app-orchestrator/docs/schema.md) | `orc_` 표와 마이그레이션 규약 |
| [`../backend/ardp-connector/README.md`](../backend/ardp-connector/README.md) | 커넥터 사용법 · 로컬 DB · 도커 |
| [`current-state-2026-09-07.md`](current-state-2026-09-07.md) | 오늘 떠 있는 것의 목록 (임시 스냅샷) |
