# ARDP 인터페이스 명세서
- 관리 ID 는 `job_id` · `component_id` · `run_id`

## 개요 및 의미
- FrontOffice 가 부르는 것은 **전부 `ardp-app-api` 를 지난다.** 화면은 컴포넌트 주소를 모른다.
- BackOffice(컴포넌트) 의 작업 등록·상태 조회는 **`ardp-app-orchestrator` 가 직접** 부른다.
  `ardp-app-api` 를 지나지 않는다.

## 이 문서의 활용 — 문서 체인

```
contracts/interface.md                  ← 이 문서. FRONT ↔ BACKEND 계약의 정본
        │
        ▼
docs/guide/<컴포넌트>.md                작업지시서(=가이드) — 「무엇을 하라」
        │
        ▼
docs/components/<컴포넌트>/plan.md      작업계획서 — 「어떻게 할 것인가」 (코드 «전»)
        │
        ▼
docs/components/<컴포넌트>/result.md    작업결과서 — 「실제로 어떻게 됐나」 (코드 «후»)
                                        └─ 「어긋남」 절 → 회의 안건 → ADR 수정
```

| 규칙 | 왜 |
|---|---|
| **delete 는 없다. insert 로 버전을 올린다** |

---

## 0. 이 문서를 누가 읽는가

| 읽는 사람 | 무엇을 위해 |
|---|---|
| 컴포넌트 개발사 | `ardp-app-api` 와 오케스트레이터가 부를 API 를 만들기 위해. **컴포넌트는 형제 모듈을 import 할 수 없다** — 이 문서가 유일한 계약이다 |
| 프론트엔드 | `ardp-app-api` 가 여는 경로와 응답 모양. 타입은 `contracts/openapi.json` 에서 생성한다 |
| 우리 백엔드 | 컴포넌트별 기능 구현. 프론트와의 중계는 `ardp-app-api` 가 한다 |

---

## 1. 인터페이스 전제
**컴포넌트는 각자 독립적으로 가동되고 서로는 오직 HTTPx**

```
브라우저 ──▶ ardp-app-api(:8000) ──▶ 각 컴포넌트
오케스트레이터 ──────────────────▶ 각 컴포넌트   (ardp-app-api 를 지나지 않는다)
```
| 컴포넌트 | 주소 설정 키 | 기본 포트 | 소유 |
|---|---|---|---|
| `ardp-app-orchestrator` | — (프론트가 부르지 않는다) | 3070 | 우리 |
| `ardp-app-api` | `ARDP_APP_API_URL` (브라우저: `NEXT_PUBLIC_ARDP_APP_API_URL`) | 8000 | 우리 |
| `ardp-connector` | `ARDP_CONNECTOR_URL` | 8100 | 우리 |
| `ardp-extractor` | `ARDP_EXTRACTOR_URL` | 8101 | 외주 |
| `ardp-domain-agent` | `ARDP_DOMAIN_AGENT_URL` | 8102 | 외주 |
| `ardp-governance` | `ARDP_GOVERNANCE_URL` | 8103 | 우리 |
| `ardp-packager` | `ARDP_PACKAGER_URL` | 8104 | 우리 |

> 키 이름은 **컴포넌트 이름과 같다** (`ARDP_<이름>_URL`, CLAUDE.md 5장).

### 핵심 축은 **넷이다** — ERD 는 [§5.1](#51-실행-모델--핵심-축-넷이-여기-다-있다)

| 축 | 무엇 | 성격 | 어디에 있나 |
|---|---|---|---|
| `job_id` | 사용자가 UI 의 LNB → Job 에서 생성한 배포 지시서 | **발급**된다 | `ardp.job` |
| `component_id` | 어느 컴포넌트의 일인가. **값은 컴포넌트 이름** | **등록**된다 | `ardp.component` |
| `run_id` | 한 컨테이너(=컴포넌트)에서 수행하는 작업 1건 | **발급**된다 | `ardp.pipeline_run` |
| `run_type` | 그 작업이 «무엇을 묶었나» | **등록**된다 | `ardp.run_type` |

발급되는 둘은 오케스트레이터가 만든다. 등록되는 둘은 **카탈로그의 행**이다 —
값이 문자열 컬럼으로만 있으면 컴포넌트를 만드는 쪽이 「어떤 값이 오는가」를
ERD 에서 알 수 없다.

`run_type = 1-file, n-file, api, block, section 등 다양한 값을 가질 수 있다.`
값을 **늘리는 방법은 `ardp.run_type` 에 INSERT 한 줄**이다.

> **개정 (2026-08-26)** — 옛 문장은 「관리 ID 는 셋」이고
> 「`run_type` 은 PK, FK, UK와 같은 key 로 사용되지 않음」이었다. 그 문장이 막으려던 것은
> **신원**이고, 그것은 그대로 지킨다:
>
> | | `run_type` 을 |
> |---|---|
> | **신원 — 금지** | PK · UK · `run_id` 재료에 **안 쓴다.** 넣으면 묶는 규칙을 바꾸는 순간 기존 run 의 신원과 산출물 자리가 전부 달라진다 |
> | **유효성 — 둔다** | 카탈로그로 가는 **FK 는 있다.** 오타를 시끄럽게 막고, 허용 값이 행으로 보인다 |
>
> `component_id` 도 같다 — 카탈로그 FK 가 유령 컴포넌트를 막는다.
> 유령이 생기면 산출물이 `/{job_id}/{component_id}/{run_id}/` 의 아무도 안 보는
> 자리에 쌓인다. **이 개정은 컴포넌트 개발사와 확인이 필요하다**
> ([result.md `OR-D14`](../docs/components/ardp-app-orchestrator/result.md)).
> **컨테이너(컴포넌트)는 orcastrator에서 관리하는 규칙을 알 필요가 없음** 
> input_url, output_url, callback_url, parameter(run에대한 옵션)은 oracstrator 가 component에 요청. 
> input_url, output_url은 다음과 같은 내용을 포함해야함 `/{job_id}/{component_id}/{run_id}/`

---

## 2. 공통 계약 — 헬스 체크와 작업 등록

### 2.1 `GET /health` — **자기 자신만 말한다**
컴포넌트는 독립적으로 실행가능해야 한다. health 체크에 남의 건강은 고려하지 않는다.
| 코드 | 뜻 | 오케스트레이터가 하는 일 |
|---|---|---|
| **200** | 서비스가 떠잇다 + 작업 요청을 받을 수 있다 | orchestrator가 작업을 보낸다 |

응답 본문 (모든 컴포넌트 공통, status, component, component_version):

```json
{ "status": "ok", "component": "ardp-connector", "component_version": "0.4.1" }
```

### 2.2 작업 등록과 콜백 
```
① 보내기   POST /run(전체작업(main), 개별작업1(main에 포함한 개별실행모듈), 개별작업2,...)/execute
           { "input_uri": "http:/.../{job_id}/{component_id}/{run_id}/2146252.pdf", 또는 "http:/.../{job_id}/{component_id}/{run_id}/"
             "output_uri": "http:/.../{job_id}/{component_id}/{run_id}/result_2146252.pdf", 또는 "http:/.../{job_id}/{component_id}/{run_id}/"
             "callback_url": "http://orchestrator:3071/callback/{run_id}?t={token}",
             "parameters": {run 실행시 필요한 옵션 조정} }
        →  202 Accepted   { "accepted": true, "component_version": "0.1.0" }

② 알리기   POST {callback_url}          ← 작업이 «끝났을 때» 컨테이너가 부른다
           { "success": true,
             "output_uri": "http:/.../{job_id}/{component_id}/{run_id}/result_2146252.pdf", 또는 "http:/.../{job_id}/{component_id}/{run_id}/",
             "component_version": "0.1.0", 
             "note": {필요정보 기록} }
        →  200   { "ok": true }
```

- `POST /run/execute` 의 `run` 은 **컴포넌트가 외부 호출용으로 여는 독립 모듈 이름**이다.
  전체 실행은 `main`, 개별 모듈은 그 모듈 이름. **등록 안 된 이름은 404** —
  조용히 전체 실행으로 돌려 주면 부르는 쪽 표가 틀렸다는 사실이 안 드러난다.
- `note` 는 **계보에 그대로 보관된다** (`pipeline_run_event.extra`). 모양을 정하지
  않았으므로 오케스트레이터는 검증하지 않는다 — 타입을 강제하면 「메모 한 줄」이
  곧 다운타임이 된다.
- `callback_url` 은 **오케스트레이터가 통째로 만들어 넘긴다.** 컨테이너는 그 문자열을
  그대로 POST 할 뿐, 경로 규칙을 모른다.
- **응답 코드가 컨테이너에게 지시다** — 2xx: 끝. 4xx: 재시도 금지(이미 닫힌 run).
  5xx·무응답: 재시도(3회). 이미 끝난 run 도 **200** 이다 — 4xx 를 주면 무한히 두드린다.

> **콜백 주소에 토큰이 «있다»** (2026-08-26 개정 · `OR-105`). `run_id` 는 `uuid5` 로
> 계산 가능하고 네임스페이스가 소스에 있어서, `job_id` 하나만 알면 그 Job 의 모든
> `run_id` 를 계산할 수 있다. **:3071 이 내부망 전용이라는 전제에만 기대지 않는다.**
>
> | | |
> |---|---|
> | 경로 | `/callback/{run_id}` — **안 바뀐다.** 토큰은 «쿼리 파라미터» `?t=` |
> | 컨테이너가 하는 일 | 받은 `callback_url` 문자열을 **그대로** POST. 경로 규칙도 토큰도 모른다 |
> | 토큰 계산 | 오케스트레이터 내부. `uuid5(NAMESPACE, "{ARDP_CALLBACK_SECRET}:{run_id}")` |
> | 토큰이 틀리거나 없으면 | **404** — 「없다」와 「틀렸다」의 응답이 **바이트까지 같다.** 구분하면 맞혀 볼 수 있다 |
>
> **컴포넌트 코드 변경은 0이다.** 바뀐 것은 우리가 만들어 넘기는 문자열뿐이다.

---
## 3. 인터페이스 목록

| IF-ID | IF-NM | Component| Purpose | Protocol | Method | DESC |
|---|---|---|---|---|---|---|
| `CN-IF-001` | 커넥션 목록 조회 | `ardp-connector` | **연결 테스트** | HTTP | POST/GET | **상세설명** |
| `OR-IF-001` | 작업 완료 콜백 | `ardp-app-orchestrator` | 컨테이너가 「끝났다」를 알리는 자리 | HTTP | POST | `POST /callback/{run_id}?t={token}` (:3071). §2.2 참조. 이미 끝난 run 도 **200** |
| `OR-IF-002` | 헬스 체크 | `ardp-app-orchestrator` | 자기 자신만 말한다 | HTTP | GET | `GET /health` (:3071). 뒤쪽 컴포넌트의 건강을 모아 보여주지 않는다 |
| `OR-IF-003` | Job 생성 | `ardp-app-orchestrator` | 배포 지시서 등록 (`DRAFT`) | HTTP | POST | `POST /jobs`. 대상 원장(`files[]`)을 같이 받는다. `ordinal` 은 부르는 쪽이 정한다 — `run_id` 재료라 고정이어야 한다 |
| `OR-IF-004` | Job 시작 | `ardp-app-orchestrator` | `DRAFT` → `RUNNING` | HTTP | POST | `POST /jobs/{job_id}/start`. 상태만 옮긴다. run 생성은 센서가 한다 |
| `OR-IF-005` | Job 진행 조회 | `ardp-app-orchestrator` | Job 1건 + **5단계 진행** · run 목록 | HTTP | GET | `GET /jobs/{job_id}` · `GET /jobs/{job_id}/runs`. 진행은 **저장하지 않고 조회 때 만든다** — 표 × run 집계 |
| `OR-IF-006` | run 계보 조회 | `ardp-app-orchestrator` | run 1건 + 시도 이력 | HTTP | GET | `GET /runs/{run_id}`. 계보 정본은 `pipeline_run_event` |

> **`OR-IF-*` 는 프론트가 부르지 않는다.** 오케스트레이터는 `ardp-app-api` 의 중계
> 대상이 아니고(§1 표), 화면에서 Job 을 다루게 되는 날 그때 중계 경로를 연다.
> 지금 부르는 것은 컨테이너(`OR-IF-001`)와 운영·검증 손잡이뿐이다.

### 작업 계획 및 결과 관리

**`IF-ID` 는 계약의 키.**  `IF-ID` 에 대한 작업계획은 `plan.md` 결과는 `result.md`로 관리

**작업 항목의 제목 형식은 고정이다:**

```
### `<작업 ID>` · `<IF-ID>` — <작업내용>
## CN-02 · `CN-IF-001` — 연결 테스트에서 어떤 작업을 어떻게 구현하겠다
```

---

## 4. 인터페이스 명세

### `CN-IF-001` — 연결 테스트  request

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `conn_type` | `enum` | ✅ | `filesystem` · `ftp` · `s3` · **`postgres`** |
| `direction` | `enum` | ✅ | `inbound` · `outbound` |
| `config` | `object` | ✅ | 드라이버별 접속 정보. `conn_type` 마다 모양이 다르다 |
| `config.root_path` | `string` | `filesystem` 일 때 ✅ | 허용 루트 검사 대상 |
| `config.host` · `port` · `username` | — | `ftp`·`s3`·`postgres` 일 때 ✅ | `postgres` 기본 포트 5432 |
| `config.database` | `string` | `postgres` 일 때 ✅ | 접속할 데이터베이스 이름 |
| `config.schema` | `string` | | `postgres`. 없으면 `public` |
| `config.sslmode` | `enum` | | `postgres`. `disable`·`require`·`verify-full`. 없으면 `require` |
| `config.secret` | `string` | 조건부 | 비밀번호·액세스 키. **응답에 절대 되돌려주지 않는다** |


response `200`

```json
{ "reachable": true, "checked_at": "2026-08-24T02:11:00Z",
  "detail": "root_path 아래 12개 항목을 읽었다", "component_version": "0.4.1" }
```

---

## 5. ERD

### 5.1 실행 모델 — **핵심 축 넷이 여기 다 있다**

`ardp-app-orchestrator` 가 소유한다. **다른 컴포넌트는 이 테이블을 읽지 않는다** —
컴포넌트가 아는 것은 `/execute` 와 `callback_url` 둘뿐이다(§2.2).
그럼에도 이 그림을 계약에 두는 이유는, 컴포넌트를 만드는 쪽이
**`job_id` · `component_id` · `run_id` · `run_type` 이 각각 무엇인지**를 알아야
자기가 받은 `input_uri`/`output_uri`/`callback_url` 의 뜻을 알기 때문이다.

```mermaid
erDiagram
    component    ||--o{ pipeline_run : "축② 누가 하는 일인가"
    run_type     ||--o{ pipeline_run : "축④ 무엇을 묶었나"
    job          ||--o{ pipeline_run : "축① 어느 지시서인가"
    job          ||--o{ job_file : "대상 원장"
    pipeline_run ||--o{ pipeline_run_target : "무엇을 묶었나 (입력)"
    pipeline_run ||--o{ pipeline_run_event : "무슨 일이 있었나 (시간)"
    job_file     ||--o{ pipeline_run_target : "어느 원장 줄인가"

    component {
        text    component_id PK "축② 컴포넌트 «이름». kebab-case"
        text    owner           "ours | outsourced"
        text    description
        boolean is_enabled
    }
    run_type {
        text    run_type PK     "축④ 1-file | n-file | api | block | section"
        text    grouping        "one | many — many 가 배리어다"
        text    description     "값은 «는다». 늘리는 법은 여기 INSERT 한 줄"
    }
    job {
        bigserial   job_id PK           "축① 사용자가 UI 에서 만든 배포 지시서"
        text        title
        text        status              "DRAFT RUNNING DONE FAILED CANCELED"
        text        error               "우리가 닫았다면 그 사유"
        text        domain_code
        bigint      destination_connection_id "outbound connection (§5.2)"
        text        delivered_uri       "팩이 «실제로» 놓인 자리"
        timestamptz created_at
    }
    job_file {
        bigserial   job_file_id PK
        bigint      job_id FK
        integer     ordinal        "원장 순번. **run_id 재료** — job 안에서 고정"
        bigint      connection_id  "출처 기록 (조인 아님)"
        text        source_uri     "1단계 run 의 input_uri 가 된다"
        text        source_version "그때 그 파일이었다는 증거"
        bigint      size_bytes
    }
    pipeline_run {
        uuid        run_id PK      "축③ **계산된다** uuid5(job:component:run:ordinal)"
        bigint      job_id FK
        text        component_id FK
        text        run            "POST /{run}/execute 의 모듈. component 와 «짝»이 단계"
        text        run_type FK
        integer     sequence_no    "표시·정렬용. 식별자 아님"
        integer     ordinal        "job_file.ordinal 을 이어받는다. n-file 은 0"
        text        callback_token "콜백 주소의 ?t= 값"
        text        status         "REQUESTED RUNNING COMPLETED FAILED ABORTED"
        text        input_uri      "이 run 이 읽을 자리"
        text        output_uri     "«우리가» 정해 넘긴 프리픽스"
        text        result_uri     "콜백이 준 대표 산출물 → 다음 단계의 input"
        integer     attempt        "«진짜 시도» 횟수. Transient 는 안 센다"
        text        component_version "콜백이 실어 준다 — 계보의 협상 조건"
    }
    pipeline_run_target {
        uuid    run_id PK "FK"
        integer ordinal PK  "**묶음 «안»의 자리**. 1-file 은 0 하나, n-file 은 0..N-1"
        bigint  job_file_id FK "원장으로 가는 참조. 실행 축이 아니다"
        text    source_uri
        text    locator     "block run 이 파일 «안»의 어디를 가리키나"
    }
    pipeline_run_event {
        bigserial   event_id PK
        uuid        run_id FK
        integer     attempt     "몇 번째 시도의 사건인가"
        text        status      "STARTED SUCCEEDED FAILED"
        jsonb       output_uri
        text        component_version
        text        policy_version
        text        engine_run_ref "어느 «엔진 런»이 전이했나. 엔진 제품명 안 씀"
        jsonb       extra          "콜백의 note 가 그대로 들어온다 (§2.2)"
        timestamptz occurred_at
    }
```

**이 그림이 답하는 것 넷.**

| 물음 | 어디서 | 왜 그 모양인가 |
|---|---|---|
| 「이 파일이 지금 어디까지 왔나」 | `job_file ⋈ pipeline_run_target ⋈ pipeline_run` | **`file_id` 는 축이 아니다.** 파일은 run 의 «대상»이고 상태를 갖지 않는다. 축으로 두면 `run_type` 이 `1-file` 로 못 박혀 `n-file`·`block` 을 표현할 수 없다 |
| 「이 run 이 무엇을 묶었나」 | `pipeline_run_target` (N행) | **입력**이다. run 생성 시 한 번 쓰고 안 바뀐다 |
| 「이 run 에 무슨 일이 있었나」 | `pipeline_run_event` (M행) | **시간축**이다. append-only. run 행은 재시도해도 «하나»라서 「몇 번째 시도가 무엇을 했나」는 여기에만 남는다 |
| 「어떤 값이 오는가」 | `component` · `run_type` (카탈로그) | 파이썬 상수는 다른 컴포넌트를 만드는 쪽이 못 읽는다. 허용 값이 **행으로** 보여야 한다 |

> **`target` 과 `event` 를 합치지 않는 이유** — 축이 다르다. 대상 3건짜리 run 이
> 3번 시도해 실패하면 `target` 3행 · `event` 6행이다. 합치면 18행이 되고
> 「3번 시도했다」와 「파일 3개를 묶었다」를 구분할 수 없게 된다.

> **`ordinal` 이 세 군데 있다** — `job_file.ordinal`(원장 순번, `run_id` 재료) ·
> `pipeline_run.ordinal`(그것을 이어받은 값, `n-file` 은 0) ·
> `pipeline_run_target.ordinal`(묶음 «안»의 자리). 셋은 다른 값이다.

### 5.2 커넥션 모델

`ardp-connector` 가 소유한다.

```mermaid
erDiagram
    connection ||--o{ scan : "스캔한다 (inbound 전용)"
    scan       ||--o{ spec : "확정한다"
    spec       ||--o{ spec_file : "포함한다"

    connection {
        text        connection_id PK
        text        name          "같은 direction 안에서 유일"
        text        conn_type     "filesystem | ftp | s3 | postgres"
        text        direction     "inbound | outbound  (ADR 0014)"
        jsonb       config        "secret 은 응답에 안 실린다"
        text        description
        timestamptz last_tested_at
        timestamptz created_at
        timestamptz updated_at
    }
    scan {
        text        scan_id       PK
        text        connection_id FK
        text        status
        timestamptz created_at
    }
    spec {
        text        spec_id       PK
        text        scan_id       FK
        bool        confirmed     "빈 확정은 거절한다 (ADR 0008 §2)"
        timestamptz confirmed_at
    }
    spec_file {
        text        file_id       PK
        text        spec_id       FK
        text        relative_path "원천 구조는 «키»가 아니라 이 컬럼이 갖는다"
        bigint      size_bytes
    }
```
