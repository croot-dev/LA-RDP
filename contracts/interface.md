# ARDP 인터페이스 지침
- 관리 ID 는 `job_id` · `component_id` · `module_id` · `run_id`

## 인터페이스 전제
- FrontOffice(FO)와의 통신 **`ardp-app-api` 컴포넌트에서 담당 함** 
- BackOffice(BO)중 오케스트레이터(파이프라인관리 담당) 컴포넌트는 **`ardp-handler`임**
- FrontOffice에서 등록된 작업은 `ardp-app-api` -> `ardp-handler` -> BO 


## 0. 컴포넌트 담당별 문서 읽는 관점 

| 담당 | 관점 |
|---|---|
| 프론트엔드 | `ardp-app-api` 가 여는 경로와 응답 모양. |
| 백엔드-orchestrator | 등록된 job에 해당하는 컴포넌트별 모듈별 상태 (등록/요청/완료) 관리 |
| 백엔드-그외 | 외부 컴포넌트와의 협의(요구사항, 인터페이스규격)된 내용에 대한 api 개발 담당 |

---

## 1. 인터페이스 전제
**컴포넌트는 각자 독립적으로 가동. 컴포넌트간 통신은 HTTPx**

```
브라우저 ──▶ ardp-app-api(:8000) ─▶ 오케스트레이터──▶ 각 컴포넌트
```
| 컴포넌트 | 주소 변수 | 기본 포트 | 소유 |
|---|---|---|---|
| `ardp-handler` | — (프론트가 부르지 않는다) | 3070 | LIG |
| `ardp-app-api` | `ARDP_APP_API_URL` (브라우저: `NEXT_PUBLIC_ARDP_APP_API_URL`) | 8000 | LIG |
| `ardp-connector` | `ARDP_CONNECTOR_URL` | 8100 | LIG |
| `ardp-extractor` | `ARDP_EXTRACTOR_URL` | 8101 | 로렌 |
| `ardp-domain-context` | `ARDP_DCE_URL` | 8102 | 로렌 |
| `ardp-governance` | `ARDP_GOVERNANCE_URL` | 8103 | LIG |
| `ardp-packager` | `ARDP_PACKAGER_URL` | 8104 | LIG |


### 핵심 관리 ID 

| 항목 | 내용 |
|---|---|
| `job_id` | 사용자가 UI 의 등록한 job 구분 |
| `component_id` | 백엔드 컴포넌트 구분 |
| `module_id` | 한 컨테이너(=컴포넌트)에서 api로 수행되는 모듈| 
| `run_id` |  실행 구분 ID |
| `run_type` | 실행에 필요한 파일 구분 (1-file, n-file, api, block, section 등..)| 

`run_type = (1-file, n-file, api, block, section, chunk..) 등 다양한 값을 가질 수 있다.`
값을 **늘리는 방법은 `ardp.orc_run_type` 에 INSERT**

### 공통 페이지네이션

**목록을 반환하는 API 는 컴포넌트가 달라도 같은 봉투를 쓴다.** 이 절이 정본이다.
전에는 커넥터 계약 문서에만 이 선언이 있어서, 그 문서를 읽지 않는 컴포넌트가 제각각
다른 모양을 냈다. 봉투가 갈리면 화면이 목록마다 다른 처리를 갖게 된다.

요청:

| 파라미터 | 타입 | 기본값 | 설명 |
|---|---|---|---|
| `page` | integer | 1 | 1부터 세는 페이지 번호 |
| `size` | integer | 10 | 한 쪽의 건수. 상한을 넘기면 422 |

응답은 아래 다섯 필드를 **반드시** 가진다. 목록에만 있는 값(예: Job 목록의 `counts`)은
여기에 더해서 낸다.

| 필드 | 타입 | 설명 |
|---|---|---|
| `items` | array | 이번 쪽의 항목 |
| `page` | integer | 실제로 적용된 페이지 번호 |
| `size` | integer | 실제로 적용된 쪽 크기. 서버가 상한으로 깎았으면 깎인 값 |
| `total` | integer | 필터를 적용한 전체 건수 |
| `total_pages` | integer | 전체 쪽 수. `max(1, ceil(total / size))` — **빈 목록도 1쪽이다** |

`page` 와 `size` 를 돌려주는 이유는 서버가 값을 바꿀 수 있기 때문이다. 안 돌려주면
화면은 자기가 보낸 값이 그대로 쓰였다고 믿는다.

한 Job 의 커넥션 목록(`OR-IF-012`)처럼 건수가 본래 작아 페이지를 나누지 않는 목록은
이 규칙 밖이다. 그런 목록은 `page` · `size` 를 **받지도 않는다** — 받으면서 무시하는
것이 제일 나쁘다.

---

## 2. 인터페이스 계약 — 헬스 체크 & 작업 등록 및 콜백
```
오케스트레이터                                        백엔드 컨테이너
     │                                                      │
     │  ①  GET /health                                      │  "지금 일 받을 수 있나?"
     │ ────────────────────────────────────────────────────▶│
     │ ◀────────────────────────────────────────────────────│  200 "받을 수 있다"
     │                                                      │
     │  ②  POST [/v1]/main/execute  (§2.2)                  │  "작업수행 요청.
     │     { input_uri, output_uri, callback_url }          │   callback_url 안내"
     │ ────────────────────────────────────────────────────▶│
     │ ◀────────────────────────────────────────────────────│  202 "OK" 
     │                                                      │
     │        ▓▓▓  여기서 HTTP 연결이 끊긴다  ▓▓▓              │ 
     │                                                      │
     │        (오케스트레이터는 다음 건을 보낸다)            │  ▓▓▓ 모듈작업 수행 ▓▓▓
     │                                                      │
     │  ③  POST {callback_url}                              │  "작업했다. 결과 안내"
     │     { status, status_msg,                            |
     |        output_uri, component_version }                │
     │ ◀────────────────────────────────────────────────────│  ← **결과확인 해라**
     │ ────────────────────────────────────────────────────▶│  결과 "확인"
```

### 2.1 `GET /health`
컴포넌트는 독립적으로 실행가능. 내부 health 만 체크.
| 코드 | 뜻 | 오케스트레이터가 하는 일 |
|---|---|---|
| **200** | 서비스가 떠잇다 + 작업 요청을 받을 수 있다 | orchestrator가 컴포넌트에 작업 보냄 |

응답 본문 (모든 컴포넌트 공통, status, component, component_version):

```json
{ "status": "ok", "component": "ardp-connector", "component_version": "0.4.1" }
```

**컴포넌트의 큐는 짧은 버퍼다** (2026-09-18, [`docs/design/0003`](../docs/design/0003-dispatch-control.md) §2.2).
「무엇을 다음에 보낼까」(우선순위 · 보류 · 재실행)는 오케스트레이터의 큐(`orc_run` 의 `REQUESTED` 행)가
정하고, 컴포넌트는 「지금 몇 개 더 받을 수 있나」만 답한다 — 받은 것은 FIFO 로 처리하고 정책을 두지 않는다.
컴포넌트 큐에 들어간 건은 오케스트레이터의 제어가 닿지 않으므로 `queue_max` 는 워커 수의 소수 배로 둔다.
큐가 차면 `execute` 는 429, `health` 는 503 이다.

### 2.2 작업 등록 및 콜백 

**실행 경로는 두 형태를 모두 허용한다** (2026-10-06). 컴포넌트는 둘 중 하나만 열면 된다.

| 형태 | 예 | 쓰는 곳 |
|---|---|---|
| `POST /v1/{module_id}/execute` | `/v1/main/execute` | 외주 `ardp-extractor` (Data Extractor 이미지) · 외주 `ardp-domain-context-*` |
| `POST /{module_id}/execute` | `/main/execute` | `ardp-connector` · `ardp-packager` · stub |

- 오케스트레이터는 `/v1/…` 을 먼저 부르고, 404 면 `/{module_id}/execute` 를 한 번 더 부른다.
  **둘 다 404 일 때만** 「그 모듈을 열지 않는다」로 판정한다 (`ContractViolation`).
- `GET /health` 는 어느 형태든 **루트**다. `/v1/health` 가 아니다.
- 한 형태로 묶지 않는 이유: `ardp-connector` 는 「경로에 버전을 붙이지 않는다」를 자기 규칙으로
  갖는다(버전은 게이트웨이의 일). 외주 extractor 는 `/v1` 로 왔다. 어느 쪽도 상대에 맞출
  이유가 없고, 오케스트레이터가 두 번 부르는 비용은 404 응답 하나다.
- 세 번째 형태(`/v2/…` 등)는 이 표에 적기 전까지 허용하지 않는다.

```
① 작업등록   POST [/v1]/module_id(전체작업(main), 개별작업1(main에 포함한 개별실행모듈), 개별작업2,...)/execute
           { "input_uri": "s3://ardp/job/{job_id}/{component_id}/{run_id}/2146252.pdf", 또는 "s3://ardp/job/{job_id}/{component_id}/{run_id}/"
             "output_uri": "s3://ardp/job/{job_id}/{component_id}/{run_id}/",
             "callback_url": "http://orchestrator:3071/callback/{run_id}?a={attempt_seq}&t={token}",
             "parameters": {run 실행시 필요한 옵션 조정} }
        →  202 Accepted   { "accepted": true, "component_version": "0.1.0" }
```

**`callback_url` 은 받은 그대로 부른다 — 쿼리까지.** `a` 는 이 요청이 몇 번째 시도인지이고
토큰 `t` 는 그 시도에 묶여 있다 (2026-09-07). 컴포넌트는 두 값을 해석하지 않는다.
경로의 마지막 세그먼트가 `run_id` 라는 점만 안다 (커넥터의 멱등 판정이 그것을 쓴다).
`a` 없는 옛 주소도 오케스트레이터가 받는다 — 롤링 중 이미 나간 요청을 위해서다.

**`input_uri` · `output_uri` 의 스킴은 `s3` 다.** 컴포넌트는 다른 서버에 있을 수 있어
자격증명 없는 filer HTTP 읽기를 전제할 수 없다 (2026-09-03 결정). 각 컴포넌트가
`ARDP_S3_ENDPOINT` · `ARDP_S3_ACCESS_KEY` · `ARDP_S3_SECRET_KEY` · `ARDP_S3_REGION` 을
환경으로 받아 S3 게이트웨이에 직접 읽고 쓴다. `output_uri` 는 슬래시로 끝나는 프리픽스이고
그 안의 파일 이름은 컴포넌트가 정한다. 예외는 커넥터 1단계의 `input_uri` 하나로, 원천
경로(`/upload/a.pdf` · `ardp.con_scans`)를 그대로 받는다 (`CN-IF-002`).

**본문 4개 필드는 모든 컴포넌트가 공통으로 받는다.** 여기에 필드를 더하는 것은
컴포넌트 1개의 사정이므로, 이 공통 본문이 아니라 그 컴포넌트의 명세(§3, §4)에 적는다.
지금 해당하는 것은 둘이다. `ardp-connector` 의 `job_connection_id`(`CN-IF-002`)는 어느 접속
정보로 원천에 접속할지를 뜻하고, 다른 컴포넌트는 원천에 접속하지 않으므로 받지 않는다.
`ardp-domain-context-*` 의 `documents`(`DC-IF-001` · `DC-IF-002`)는 읽을 문서와 그 신원이다.
```
② 콜백   POST {callback_url}          ← 작업이 «끝났을 때» 컨테이너가 부른다
           { "status": (COMPLETED, FAILED),
             "status_msg": {LINEAGE_INFO, FAILED_MSG}
             "output_uri": "s3://ardp/job/{job_id}/{component_id}/{run_id}/result_2146252.pdf",
             "component_version": "0.1.0"
            }
        →  200   { "ok": true }                    
```
`status_msg` 의 LINEAGE_INFO 는 성공이면 **JSON 객체 문자열**이다 — `outputs[]`(uri · name · bytes ·
sha256 · role) · `inputs[]` · `steps[]`(컴포넌트 안의 과정). 규격은 [`component-surface.md` §4.1](component-surface.md)
이 정본이다. 최상위 `output_uri` 는 `outputs` 중 `role: primary` 의 `uri` 와 같다.

콜백URL 예시:
  http://orchestrator:3071/callback/018f-b7c2-...?a=1&t=9c1e4a...

같은 run 의 «옛 시도»가 늦게 보낸 콜백(시도 1 이 타임아웃으로 접히고 시도 2 가 나간 뒤
시도 1 의 결과가 도착)은 **200 `{"ok": true, "outcome": "already"}`** 이고 아무것도 옮기지
않는다. 컨테이너는 그 응답으로 멈추면 된다.

### 3. 인터페이스 목록 (예시)

| ModuleID | ModuleNM | ComponentNM | Purpose | Protocol | Method | DESC |
|---|---|---|---|---|---|---|
| `CN-IF-001` | 커넥션 목록 조회 | `ardp-connector` | **연결 테스트** | HTTP | POST/GET | **상세설명** |
| `OR-IF-001` | 작업 완료 콜백 | `ardp-handler` | 컨테이너가 「끝났다」를 알리는 자리 | HTTP | POST | `POST /callback/{run_id}?a={attempt_seq}&t={token}` (:3071). §2.2 참조. 이미 끝난 run · 옛 시도의 늦은 콜백도 **200** |
| `OR-IF-002` | 헬스 체크 | `ardp-handler` | 자기 자신만 말한다 | HTTP | GET | `GET /health` (:3071). 뒤쪽 컴포넌트의 건강을 모아 보여주지 않는다 |
| `OR-IF-003` | Job 생성 | `ardp-handler` | 배포 지시서 등록 (`DRAFT`) | HTTP | POST | `POST /jobs`. 대상은 `scan_ids[]` 로 받는다. 커넥터의 스캔에서 선택된 항목이 1단계 run 으로 생성되고, **그 행들이 대상 목록이다.** 접속 정보는 등록 시점에 사본으로 고정한다. §4 참조 |
| `CN-IF-002` | 수집 요청 | `ardp-connector` | 원천에서 1건을 가져와 스토리지에 적재한다 | HTTP | POST | `POST /main/execute`. §2.2 의 공통 본문 그대로이고 `parameters.job_connection_id` 가 필수다. 어느 접속 정보로 접속할지를 뜻한다 (설계: [`docs/design/0001`](../docs/design/0001-job-registration-and-collection.md)) |
| `OR-IF-004` | Job 시작 | `ardp-handler` | `DRAFT` → `RUNNING` | HTTP | POST | `POST /jobs/{job_id}/start`. 상태만 옮긴다. run 생성은 센서가 한다 |
| `OR-IF-005` | Job 진행 조회 | `ardp-handler` | Job 1건 + **5단계 진행** · run 목록 | HTTP | GET | `GET /jobs/{job_id}` · `GET /jobs/{job_id}/runs`. 진행은 **저장하지 않고 조회 때 만든다** — 표 × run 집계 |
| `OR-IF-006` | run 조회 | `ardp-handler` | run 1건 + 시도 이력 | HTTP | GET | `GET /runs/{run_id}`. 시도 이력의 정본은 `ardp.orc_run` 의 시도 행 자체 — 재시도가 «새 행»이라(`attempt_seq`) 별도 이력 테이블이 없다. 시도마다 `component_version` · `backfill_engine_run_id`(사람이 UI 백필로 «연» 시도만 값, 그 밖은 null) · `dispatch_engine_run_id`(이 시도를 «보낸» 엔진 실행 — 엔진 UI 의 run 로그로 가는 열쇠, 010) 가 있다 |
| `OR-IF-007` | 실행 계보 조회 | `ardp-handler` | 「이 run 다음은 어느 run 인가」 | HTTP | GET | `GET /runs/{run_id}/lineage` · `GET /jobs/{job_id}/lineage?limit=`. 정본은 `ardp.orc_run_edge` — **다음 run 을 만드는 그 트랜잭션에서 쓴 행**이지 추정이 아니다. 관계 하나가 행 하나(n:m)이고 부모의 «성공한 시도 번호»를 고정한다. 응답의 `next_runs_state` 는 `CREATED` · `NOT_CREATED`(배리어가 형제를 기다리는 중) · `TERMINAL`(마지막 단계) 셋이다. 007 이전의 run 은 `lineage_coverage=UNRECORDED` — 같은 경로·시각으로 관계를 «확정»하지 않는다 |
| `OR-IF-008` | Job 버전 조회 | `ardp-handler` | 「이 데이터의 버전들」 — 같은 계열의 Job 사슬 | HTTP | GET | `GET /jobs/{job_id}/versions`. 계열은 `orc_job.supersedes_job_id` 사슬이고 뿌리가 곧 데이터셋의 신원이다. Job 마다 `published_at`(마지막 성공한 publishing 시도)이 있고, 같은 목적지로 나간 것 중 가장 늦게 발행된 것이 `is_current` 다. **현재는 저장하지 않고 계산한다** |
| `OR-IF-009` | 재발행 (복원) | `ardp-handler` | 옛 버전의 팩을 목적지로 다시 보낸다 | HTTP | POST | `POST /jobs/{job_id}/publish`. 그 Job 의 publishing run 에 **새 시도**를 연다 — run_id 는 그대로, `attempt_seq + 1`. 팩은 다시 만들지 않는다 (재계산은 새 Job). Job 이 `DONE` 이 아니거나 publishing 이 성공한 적 없거나 시도가 열려 있으면 409 |
| `OR-IF-010` | Job 목록 조회 | `ardp-handler` | 화면 Job 목록 — 검색 · 상태 필터 · 페이지 · 상태별 건수 | HTTP | GET | `GET /jobs?q=&state=&page=&size=` · `GET /jobs/{job_id}/details`. `state` 는 `orc_job.status` 값을 **콤마로 여럿** 받는다(`DRAFT,RUNNING`), 대문자 그대로이고 모르는 값은 0건이다. 행마다 **항목 다섯**을 싣는다 — `id` 는 화면 칸 이름이다: `ingest` · `extract` · `semantic` · `relation` · `package`. 봉인·발행은 `package` 한 칸으로 합친다. 목록은 `id`·`status`·`failed`, 상세는 거기에 `percent`·`counts` 를 더한다. `status` 는 `DRAFT`(0%) · `RUNNING`(1~99%) · `DONE`(100%) · `FAILED`(끝났는데 성공이 0건) 넷이고 **퍼센트에서 파생시킨 임시값**이다 — 단계 상태 컬럼이 생기면 그 표를 읽는다. `counts.total` 은 여섯의 합이 아니라 「그 항목이 최종적으로 가질 수」다 — `1-file` 은 그 단계까지 살아온 파일 수, `relation` 은 1(Job 당 run 한 행, 2026-10-26), `package` 는 2. 행의 `file_count` 는 1단계 run 수(= 대상 파일 수)다. 진행은 **저장하지 않고 조회 때 만든다** — `ardp.orc_run` «최신 시도»의 집계다. 쪽 형식은 `page`·`size`·`total`·`total_pages` 로 커넥터 `ConnectionPage` 와 같다 (2026-09-18) — `counts` 는 이 조회에만 있고 필터와 «무관한» 상태별 Job 수다. 설계: [`docs/design/0002`](../docs/design/0002-job-list-and-detail-query.md) |
| `OR-IF-011` | 단계 진행 조회 | `ardp-handler` | 화면 칸 하나의 상태별 run 수 | HTTP | GET | `GET /jobs/{job_id}/steps/{stage_id}/pipeline`. `stage_id` 는 화면 칸 다섯(`ingest`·`extract`·`semantic`·`relation`·`package`) 중 하나이고 그 밖의 값은 404 다. `OR-IF-010` 의 `/details` 가 내는 같은 칸과 값이 «언제나» 같다 — 집계가 한 자리에서 나온다. 칸 하나만 짧은 주기로 갱신할 때 쓴다. `counts.total` 이 `null` 이면 그 칸에 run 이 아직 하나도 없다는 뜻이고, `0` 과 다른 사건이다 |
| `OR-IF-012` | Job 커넥션 조회 | `ardp-handler` | Job 의 원천 커넥션별 수집 결과 | HTTP | GET | `GET /jobs/{job_id}/connections`. 단계가 아니라 **Job 범위**다 — 커넥션은 Job 에 딸린 것이다. `orc_job_connection` 의 `direction_type = 'source'` 만 내고 목적지 사본은 안 낸다. 수치는 1단계 run 을 `job_connection_id` 로 접은 것(«최신 시도» 기준)이고, run 이 없는 커넥션도 0 으로 나온다 — 빠지면 화면에서 사라진다. **`secret` 은 내보내지 않는다** (평문이다). `config` 는 해석하지 않고 그대로 낸다 — 모양은 유형이 정하고 유형별 분기는 커넥터의 `drivers/` 안에서 끝난다 (ddl/003). 「제외」 수치는 커넥터의 스캔 선택 정보라 여기 없다 |
| `OR-IF-013` | 단계 산출물 조회 | `ardp-handler` | 화면 칸 하나가 «만들어 낸» 것 — 이름 검색 · 상태 필터 · 페이지 | HTTP | GET | `GET /jobs/{job_id}/steps/{stage_id}/outputs?q=&status=&page=&size=`. **기본은 전체 상태다** — `status` 는 `orc_run.status` 값을 **콤마로 여럿** 받는다(`COMPLETED,FAILED`), 비어 있으면 좁히지 않고 모르는 값은 0건이다. 1행이 run 한 건의 «최신 시도»이고 시도 이력은 `OR-IF-006` 이 낸다. `name` 은 `input_uri` 의 마지막 세그먼트이고, `input_uri` 는 URI 가 아니라 원천 «안»의 경로다(FTP 는 `/download/…`, PostgreSQL 은 `schema.table` 처럼 유형마다 다르다). `size_text` 는 `orc_run.status_msg` 에서 읽은 크기를 사람이 읽는 문구로 바꾼 값이다 — 그 칸은 `text` 이고 JSON 이라는 보장이 없어 못 읽으면 `null` 이다(실패·중단이라 산출물이 없으면 `output_uri` 도 없다). `total` 은 거른 뒤의 건수이고 쪽이 범위를 넘어도 실제 건수다. **`OR-IF-011` 의 `counts.total` 과 다른 수다** — 저쪽은 그 단계의 분모이고 이쪽은 (필터를 적용한) 실제로 나온 산출물 수다. 쪽 형식에 `total_pages` 가 같이 나간다 (2026-09-18, 커넥터 `ConnectionPage` 와 한 규칙) |
| `OR-IF-015` | 큐 조회 | `ardp-handler` | 컴포넌트 축 — 모듈마다 대기 · 선점 · 보류 · 처리 중 · 한도 | HTTP | GET | `GET /queues`. 파이프라인 여섯 단계 한 줄씩(`package` 칸은 봉인 · 발행이 다른 큐라 합치지 않는다). `counts.waiting` 은 **지금 집힐 수 있는 수**이고 `claim()` 과 같은 조건이다 — `waiting + claimed + held` 가 그 모듈의 `REQUESTED` 수. `next` 는 지금 순서대로 집힐 Job 상위 5개(우선순위가 보이는 자리). `limit` 은 in-flight 한도(`.env`). 마지막 health 는 저장하지 않으므로 없다. 설계: [`docs/design/0003`](../docs/design/0003-dispatch-control.md) |
| `OR-IF-016` | Job 우선순위 | `ardp-handler` | 선점 순서 — 클수록 먼저 | HTTP | PUT | `PUT /jobs/{job_id}/priority` `{priority}` (−100~100). `orc_job.priority` 하나이고 `claim()` 이 `ORDER BY priority DESC, created_at` 으로 집는다. **다음 선점부터** 반영 — `RUNNING` 에는 영향 없음. Job 의 모든 단계 run 에 같이 적용된다. `DRAFT` · `RUNNING` 만 받고 끝난 Job 은 409. 등록(`OR-IF-003`)에서도 선택 필드로 받는다. `GET /jobs` 행 · `GET /jobs/{id}` 에 `priority` 가 실린다 |
| `OR-IF-017` | 보류 · 해제 | `ardp-handler` | Job × 단계의 큐를 세운다 — **더 보내지 않는다** | HTTP | POST · DELETE | `POST /jobs/{job_id}/holds` `{stage_id, reason}`(`stage_id` 가 `null` 이면 Job 전체) · `DELETE /jobs/{job_id}/holds/{stage_id}`(`all` 이면 전체 보류만). 보류는 Job 상태가 아니라 표(`orc_job_hold`)다 — Job `status` 는 `RUNNING` 그대로이고 `GET /jobs` 행의 `held` · `/details` 칸의 `held` · `GET /jobs/{id}` 의 `holds[]` 가 그것을 말한다. `claim()` 이 `NOT EXISTS` 로 건너뛰고, 선점된 뒤 걸린 보류는 전송 직전에 한 번 더 봐서 보내지 않는다(선점만 풀고 시도로 안 센다). **이미 `RUNNING` 인 run 은 세우지 않는다** — 컴포넌트 계약에 취소가 없다(미정). 끝나면 콜백이 다음 단계 run 을 열고, 그 단계가 보류면 거기서 멈춘다. `package` 는 봉인 · 발행을 함께. `RUNNING` Job 만 받는다(409). 요청자는 `X-Ardp-User` 헤더 |
| `OR-IF-018` | 단계 재실행 | `ardp-handler` | `FAILED` run 에 새 시도 · 빠진 run 을 연다 | HTTP | POST | `POST /jobs/{job_id}/steps/{stage_id}/retry`. 엔진 백필(Job × 단계)과 **같은 본체**(`external.reopen_stage`)다 — 성공한 run 은 다시 계산하지 않고(재계산은 새 Job, `OR-IF-008`), `ABORTED`(정지 · 취소로 접은 run)는 건너뛰고(되살리는 것은 `OR-IF-019` 와 범위 재수행), `DRAFT` · `CANCELED` 는 409. 재개한 run 이 있으면 닫힌 Job(`DONE` · `FAILED`)은 다시 `RUNNING`. 응답은 `reopened` · `opened` · `skipped` · `held`(그 단계가 보류라 열렸어도 안 집힌다) · `job_status`. API 가 연 시도는 `orc_run.reopened_by`(헤더 `X-Ardp-User`, 없으면 `api`)가 있고 `backfill_engine_run_id` 는 `null` — 백필이 연 시도는 그 반대 |
| `OR-IF-019` | run 정지 · 재시도 | `ardp-handler` | 문서 하나(run 한 건)를 접고, 접었거나 실패한 run 에 새 시도를 연다 | HTTP | POST | `POST /runs/{run_id}/cancel` · `POST /runs/{run_id}/retry`. **문서 하나가 run 하나인 단계(`1-file` — 수집 · 추출 · 의미 분석)만 받는다.** Job 당 1건인 단계(`n-file`)의 run 은 409 — run 이 곧 단계라 보류 · 검수 · 단계 재실행(`OR-IF-018`) · 범위 재수행이 같은 일을 한다. **정지**는 열린 시도(`REQUESTED` · `STANDBY` · `RUNNING`)를 `ABORTED` 로 접는다. Job 취소와 같은 규칙이라 **컴포넌트에는 아무것도 보내지 않는다** — 이미 보낸 run 은 컴포넌트가 끝까지 처리하고, 그 콜백은 200 `already` 로 받고 결과는 버린다(응답 `in_flight: true`). 그 문서는 «빼고 간다»: 실패 확정과 같은 뒤처리라, 그 run 이 단계의 마지막 열린 run 이었으면 뒤의 첫 묶음 단계가 나머지 문서로 열리고, 살아남은 문서가 없으면 Job 은 `FAILED`, 열린 run 이 없으면 `DONE` 으로 닫힌다. `RUNNING` · `STANDBY` Job 만 받는다(409). **재시도**는 `FAILED` · `ABORTED` run 에 같은 `run_id` 의 새 시도(`attempt_seq + 1`, 재시도 횟수는 새로 센다)를 `REQUESTED` 로 연다. 보낸 뒤 접은 시도는 그 콜백이 오거나 실행 타임아웃(`ARDP_EXECUTE_TIMEOUT_MINUTES…`)이 지나기 전에는 409 — 옛 시도와 새 시도가 같은 산출물 자리에 함께 쓰기 때문이다. 닫힌 Job(`DONE` · `FAILED`)과 검수 대기 Job 은 다시 `RUNNING`, `DRAFT` · `CANCELED` 는 409. **이미 열린 묶음 단계(관계 분석 · 패키징)는 다시 돌지 않는다** — 그 문서를 거기까지 넣으려면 범위 재수행이다. 응답은 정지 `{run_id, job_id, status, in_flight, job_status}` · 재시도 `{run_id, job_id, attempt_seq, status, held, job_status}`. 요청자는 `X-Ardp-User` 헤더(`status_msg` · `reopened_by` 에 남는다) |
| `OR-IF-020` | 컴포넌트별 KPI | `ardp-handler` | 대시보드의 컴포넌트 카드 — Job 전체에 걸친 누적 수치 | HTTP | GET | `GET /kpis/components`. **재료는 handler 의 run 기록뿐이다** — 다른 컴포넌트에 묻지 않는다(외주 이미지에 통계 조회가 없고, 형제가 죽어 있어도 대시보드는 답해야 한다). 카드는 컨테이너 하나에 한 장(`connector` · `extractor` · `dce` · `packager`)이고, 의미 분석 · 관계 분석은 `dce` 한 장으로 합친다. 카드마다 `completed` · `failed` · `running` · `waiting`(run 의 «최신 시도» 기준 — 재시도 끝에 성공한 run 은 성공 1건) · `component_version` · `kpis[]{key, value, unit}` 를 준다. `unit` 은 `count` · `bytes` · `percent` · `seconds` · `ratio`. 내용 수치(수집 용량 · 산출 파일 수 · Claim 수 · 관계 쌍 · 팩 크기)는 성공 콜백의 `status_msg`(계보 정보)에서 꺼낸다. **그 모양은 컴포넌트의 것이라 계약이 아니다** — JSON 이 아니거나 그 칸이 없으면 그 run 은 합에서 빠지고, 한 건도 못 셌으면 `value` 는 `null` 이다(0 이 아니다 — 0 은 「세어 보니 없다」). 지표 목록은 Swagger 의 그 경로 설명에 있다. 기간 필터는 없다(누적). `GET /kpis/jobs?days=7&tz=Asia/Seoul` 은 처리 추이다 — `days[]{date, done, failed}`(날마다 한 줄, 닫힌 Job 이 없는 날도 0 으로. 날짜는 `tz` 의 달력이고 닫힌 날은 Job 이 마지막으로 `DONE` · `FAILED` 가 된 날이다) · `retry_rate`(«실패 뒤» 다시 시도된 run 의 비율. 범위 재수행이 연 새 시도는 세지 않는다) · `policy_version`(가장 최근 판 스냅샷의 판 번호). 모르는 `tz` 는 422 |
| `OR-IF-021` | 칸별 사용자 검토 | `ardp-handler` | 고른 칸 앞에서 멈춰 사람이 앞 칸 결과를 검토한다 | HTTP | PUT · POST | `PUT /jobs/{job_id}/steps/{stage_id}/review` `{on}` · `POST /jobs/{job_id}/steps/{stage_id}/approve` · `POST …/reject` (본문 선택 `{run_ids[]}`). **검토 칸은 Job 등록(`OR-IF-003`)의 `review_stages` 로 고르고**, `PUT …/review` 는 그것을 뒤에 바꾸는 자리다. 걸 수 있는 칸은 `extract` · `semantic` · `relation` · `package` — `ingest` 는 첫 칸이라 검토할 앞 결과가 없어 422. 검토가 걸린 칸에 도착한 run 은 `STANDBY`(검수 대기)로 열리고 승인해야 큐(`REQUESTED`)에 들어간다. **검토 대상은 그 칸의 입력, 즉 앞 칸의 결과다** (`semantic` 이면 추출 결과). `package` 는 봉인 앞에서만 멈추고 발행은 이어서 돈다. 열린 run 이 전부 `STANDBY` 면 Job 도 `STANDBY` 다. **승인 · 반려는 칸 전체와 run 단위 둘 다 받는다** — 본문이 없으면 그 칸의 `STANDBY` run 전부, `run_ids` 를 주면 그 run 만이다. 그 칸의 검수 대기가 아닌 run 이 섞이면 409 이고 아무것도 옮기지 않는다. run 단위 반려는 문서마다 run 이 따로인 칸(`extract` · `semantic`)에서 **그 문서만 빼고 나머지로 계속 간다** (`OR-IF-019` 의 정지와 같은 뒤처리). 칸 전체 반려는 다음 칸을 열지 않는다. 응답은 `{moved, remaining, job_status}` — `remaining` 은 그 칸에 남은 검수 대기 수다. 실행 중에 켜면 그 칸 대기열에 바로 적용되고(보낸 run 은 끝까지 돈다), 끄면 이후 도착분부터 그냥 실행한다 — 이미 검수 대기인 run 은 승인 · 반려로만 움직인다. 설정이 켜져 있는 동안 늦게 도착한 문서도 다시 멈춘다. `orc_job.review_stages`(ddl/023)에 둔다. 범위 재수행의 standby(pass — 지난 결과 채택, `orc_job.standby_stages`)와 다른 설정이고, 같은 칸에 둘 다 걸리면 pass 가 우선이다. `GET /jobs/{id}` 에 `review_stages`, `GET /jobs/{id}/details` 의 칸마다 `review` 가 실린다. Job 재시작(`rerun`)은 옛 Job 의 `review_stages` 를 물려준다 |
| `OR-IF-014` | 화면용 계보 조회 | `ardp-handler` | 문서 하나의 흐름 · 단계 그래프 — run «객체» 로 | HTTP | GET | `GET /jobs/{job_id}/lineage/documents?run_id=&q=&component=&module=&status=&page=&size=` · `GET /jobs/{job_id}/lineage/graph`. **문서 조회는 문이 하나다** (2026-09-18) — 문서 하나(`run_id`)와 컴포넌트가 한 일(`component`)은 경로가 아니라 «옵션»이다. 셋 다 답하는 것이 같기 때문이고(「어느 문서가 어느 run 을 거쳤나」), 경로를 나누면 화면이 세 모양을 읽고 쪽 · 필터 · 사슬 계산이 세 벌이 된다. 옛 경로 `…/documents/{document_nm}` · `…/lineage/components/{component_nm}` 는 없앴다. `run_id` 는 목록의 `source_id`(뿌리 = 1단계 run)를 그대로 되주는 것이고, 뿌리가 아닌 run 을 주면 404 다 — 그 run 의 앞뒤는 `OR-IF-007` 이 낸다. `q` 는 `source_path` 부분일치이고 **여러 건이면 여러 건을 그대로 낸다** — 하나를 «고르지» 않으므로 모호함으로 거절하는 일이 없다(그 약속을 버리면서 옛 409 가 사라졌다). `component` 는 그 run 이 사슬에 «있는» 문서를 «고르는» 것이지 사슬을 «자르는» 것이 아니다 — 자르면 그 run 이 무엇을 먹고 무엇을 낳았는지가 같이 사라지고, 사슬은 파이프라인 순서라 앞뒤가 곧 그 답이다. 넷은 함께 줄 수 있고 `total` 은 모두 적용한 뒤의 수다. **쪽은 `page`·`size`·`total`·`total_pages` 하나뿐이다** — 커넥터 `ConnectionPage` 와 같은 규칙이고, 옛 `cursor`·`limit`·`next_cursor` 키셋은 없앴다(패키저 `service.py` 와 `tools/lineage_check.py` 를 같이 옮겼다). 007 은 id 와 간선만 줘서 화면이 run 마다 `GET /runs/{run_id}` 를 다시 불러야 했다 — 그 왕복을 접은 것. `documents` 는 1단계 run(뿌리)마다 `orc_run_edge` 를 따라 내려간 run 사슬(`chain`)이고, 커넥터 콜백의 `source_hash` 가 문서에 붙는다 — 추출 산출물 `document.source.sha256` 과 같아야 잡 계보와 컴포넌트 안 계보가 이어진다. 배리어 run 은 문서 여럿이 공유한다. **간선이 하나도 없는 run 은 어느 문서의 사슬에도 없어 여기 나오지 않는다** — 단계별 run 전부는 `graph` 가 낸다. 간선이 상한(10000)을 넘으면 `edges_truncated`(사슬이 짧게 보일 수 있다), 문서가 상한(5000)을 넘으면 `documents_truncated`(`total` 이 그 상한까지만 센 것이다) — 둘 다 «조용히 틀리지 않기» 위한 신호다. `graph` 는 파이프라인 단계를 마디로, 단계 사이 간선 수(run 짝)를 선으로 접고 `pack_uri` · `published_uri` 를 준다. run 객체의 `lineage_info` 는 `status_msg` 가 JSON 객체일 때만 푼 것 — 문자열은 해석하지 않는다. `GET /runs/{run_id}/lineage` 도 `run` · `upstream_runs` · `downstream_runs` 를 같이 준다 (필드 추가, 옛 필드 그대로) |
| `EX-IF-001` | 헬스 체크 | `ardp-extractor` | 받을 수 있는가 | HTTP | GET | `GET /health` (:8101). 명세: [`extractor-interface.md`](extractor-interface.md) §2 |
| `EX-IF-002` | 추출 요청 | `ardp-extractor` | 원본 문서 1건 → 산출물 6종(`document.json` 대표) | HTTP | POST | `POST /main/execute` 또는 `POST /v1/main/execute` (§2.2 의 두 형태. 외주 이미지는 `/v1`). §2.2 공통 본문, `run_type = 1-file`. 산출물 · LINEAGE_INFO · LLM(ollama) 사용은 [`extractor-interface.md`](extractor-interface.md) §3~§6 |
| `EX-IF-003` | API 명세 | `ardp-extractor` | Swagger 탭 | HTTP | GET | `GET /openapi.json`. [`component-surface.md`](component-surface.md) §5 |
| `GV-IF-001` | 판 스냅샷 요청 | `ardp-governance` | Job 의 판(gov.json)을 고정한다 | HTTP | POST | `POST /v1/policy_snapshot/execute` (:8103). §2.2 공통 본문, Job 당 1건(사슬 밖). §4 참조 |
| `GV-IF-002` | 제안 가져오기 요청 | `ardp-governance` | 의미 분석의 `candidates.json` 을 후보로 등록한다 | HTTP | POST | `POST /v1/proposal_import/execute` (:8103). §2.2 공통 본문, Job 당 1건(사슬 밖). 관계 분석은 이것이 끝나야 열린다. §4 참조 |
| `DC-IF-001` | 의미 분석 요청 | `ardp-domain-context` (카탈로그 `ardp-domain-context-semantic`) | 추출 결과 1문서 → 의미 분석 | HTTP | POST | `POST /v1/semantic_analysis/execute` (:8102). `1-file`. `parameters.documents` 필수, `gov.json` 은 `output_uri` 밑. §4 참조 |
| `DC-IF-002` | 관계 분석 요청 | `ardp-domain-context` (카탈로그 `ardp-domain-context-relation`) | Job 의 의미 분석 결과 전부 → 문서 사이 관계 | HTTP | POST | `POST /v1/relation_analysis/execute` (:8102). `n-file`(배리어), `input_uri` 는 의미 분석(카탈로그 5)의 프리픽스. `parameters.documents` 필수. §4 참조 |


---

### 4. 인터페이스 명세 (예시) (예시 아래 목록 input parameter)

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

---

### `OR-IF-003` — Job 생성  request

`POST /jobs`

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `job_name` | `string` | ✅ | 지시서 이름. 화면에 그대로 보인다 |
| `scan_ids` | `integer[]` | ✅ | 커넥터의 스캔 번호. **선택된 항목**만 대상이 된다 |
| `destination_connection_id` | `integer` | ✅ | 목적지로 쓸 Connection 의 번호. 커넥터의 `ardp.con_connections.connection_id` 이고 `direction_type='destination'` 으로 등록된 것이어야 한다. 모르는 값이면 404, destination 방향이 아니면 400. 접속 정보와 비밀번호는 그 행에서 그대로 복사하므로 요청에 싣지 않는다 |
| `parameters` | `object` | | 컴포넌트로 그대로 넘어가는 실행 옵션. `domain_code` 등 |
| `supersedes_job_id` | `integer` | | 이 Job 이 «대체하는» 이전 Job. 같은 데이터를 새 코드·새 옵션으로 다시 만들 때 적는다 — 이것이 데이터의 버전 사슬이다 (`OR-IF-008`). 없는 Job 이면 404 |
| `priority` | `integer` | | 선점 순서 (−100~100). 기본 0 (`OR-IF-016`) |
| `review_stages` | `string[]` | | 사용자 검토를 걸 칸. `extract` · `semantic` · `relation` · `package` 중에서 고른다. 그 칸의 run 은 `STANDBY`(검수 대기)로 열리고 승인해야 실행된다 — 검토 대상은 앞 칸의 결과다 (`OR-IF-021`). 기본은 빈 배열(멈추지 않는다). **`parameters` 안이 아니라 본문 최상위다** — `parameters` 는 오케스트레이터가 읽지 않고 컴포넌트로 넘기는 자리이고, 멈출지 말지는 오케스트레이터가 판단한다 |

응답은 `201 { "job_id": …, "status": "DRAFT", "file_count": …, "review_stages": […] }` 이고,
`file_count` 는 방금 등록한 대상 수, `review_stages` 는 저장된 검토 칸(칸 순서로 정렬 · 중복 제거)이다.

거절하는 경우다.

| 상황 | 코드 |
|---|---|
| 없는 `scan_ids` 가 섞여 있다 | 404 |
| 스캔이 아직 끝나지 않았다 (`status` 가 `done` 이 아니다) | 400 |
| 스캔이 본 커넥션이 `direction_type='source'` 가 아니다 | 400 |
| 선택된 항목이 0건이다 | 400 |
| 없는 `destination_connection_id` | 404 |
| `destination_connection_id` 가 `direction_type='destination'` 이 아니다 | 400 |
| `review_stages` 에 모르는 칸이나 `ingest` 가 있다 | 422 |

**접속 정보는 이때 사본으로 고정한다.** 사용자가 나중에 커넥션을 수정하거나
삭제해도 이 Job 은 등록할 때 선택한 그 정보로 끝까지 실행된다. **원천과 목적지
둘 다 등록된 Connection 을 참조한다** — 목적지를 Job 마다 입력하던 방식은 없앴다.

**`run_id` 는 계산한다.** `uuid5(NS, "{job_id}:{module_id}:{job_connection_id}:{input_uri}")`
이다. `job_connection_id` 가 재료인 이유는, 커넥터 단계의 `input_uri` 가 원천 경로라서
그것이 없으면 **서로 다른 서버의 같은 경로가 같은 run 이 되기 때문**이다.
커넥션이 없는 단계(extractor 이후)는 그 자리에 0 이 들어간다.

---

### `OR-IF-008` · `OR-IF-009` — 데이터의 버전과 복원

**데이터의 버전 단위는 Job 이다.** 완료된 산출물은 덮어써지지 않는다 — 재시도는 `FAILED`
에만 열리고 성공 결과의 재계산은 새 Job 이며 경로에 `job_id` 가 들어간다. 그래서
「Job 42 를 extractor 0.3.0 으로 다시 만든 Job 57」이 곧 두 번째 버전이고, 둘은 나란히 있다.

`GET /jobs/{job_id}/versions`

```json
{ "job_id": 57, "root_job_id": 42, "current_job_id": 57,
  "versions": [
    { "job_id": 42, "title": "…", "status": "DONE", "supersedes_job_id": null,
      "destination": "ftp.example:21", "created_at": "…", "published_at": "…", "is_current": false },
    { "job_id": 57, "title": "…", "status": "DONE", "supersedes_job_id": 42,
      "destination": "ftp.example:21", "created_at": "…", "published_at": "…", "is_current": true }
  ] }
```

- 계열 = `supersedes_job_id` 사슬 전체(위로 뿌리까지, 아래로 자손 전부). `root_job_id` 가 데이터셋의 신원이다
- `published_at` = 그 Job 의 publishing run 이 마지막으로 `COMPLETED` 된 시각. 없으면 `null`
- `is_current` = 같은 `destination`(목적지 사본의 표시 이름) 으로 나간 것 중 `published_at` 이 가장 늦다.
  **포인터 표를 두지 않는다** — 실제 발행 기록과 어긋날 수 없게 계산한다
- 사슬이 끊기면(옛 Job 삭제 → `supersedes_job_id` 가 NULL) 그 뒤 Job 이 새 뿌리다

`POST /jobs/{job_id}/publish`

옛 버전으로 «되돌리기»의 실체다. 그 Job 의 publishing run 에 새 시도를 연다 — run_id 는
그대로, `attempt_seq + 1`, 입력은 이전 시도와 같은 번들, 입력 간선은 새 시도로 복사된다.
dispatch 센서가 여느 시도처럼 보내고 콜백이 정산하며, 그 시도가 끝나면 `published_at`
이 갱신되어 이 Job 이 `is_current` 가 된다. Job 은 `RUNNING` 으로 돌아갔다가 끝나면 다시 `DONE`.

응답은 `202 { "job_id": …, "run_id": "…", "attempt_seq": 2, "status": "REQUESTED" }`.

| 상황 | 코드 |
|---|---|
| 모르는 Job | 404 |
| Job 이 `DONE` 이 아니다 (돌고 있거나 실패·취소) | 409 |
| publishing 이 성공한 적 없다 (run 이 없거나 최신 시도가 `COMPLETED` 가 아니다) | 409 |
| 이미 열린 시도가 있다 | 409 |

패키저의 publishing 은 같은 목적지에 같은 이름의 팩을 **덮어써야** 복원이 성립한다. 그것은
패키저의 계약이지 오케스트레이터가 확인하는 것이 아니다. 패키저는 목적지 FTP 의 `base_path` 밑에
기존 `.sha256` 과 tar.gz 를 지운 뒤 `{job_id}_{run_id}.tar.gz` 를 정식 이름으로 올리고 크기를 확인한 다음
`.sha256` 을 마지막에 올린다. 수신 측은 `.sha256` 이 있을 때만 완성으로 본다 (2026-10-14, `docs/superpowers/specs/2026-10-13-packager-publishing-design.md` §2).

### 패키저 봉인 산출물 (2026-10-13)

bundling 은 run 경로에 **tar.gz 파일 하나만** 쓴다 (2026-11-27). 콜백 `output_uri` 는 그 tar.gz 이고,
publishing 의 `input_uri` 가 된다. 메타 파일은 tar 안에만 있고 run 경로에 사본을 따로 두지 않는다.

| tar 안의 파일 | 내용 |
|---|---|
| `data/…` | semantic 까지 성공한 문서의 raw · extract · semantic 파일과 관계 분석 결과 |
| `manifest.json` | `dataset_id`(=job_id) · `dataset_name` · `version`(=bundling run_id) · `components` · `files[]` |
| `checksums.txt` | `sha256sum -c` 형식 |
| `metadata/lineage.jsonl` | Job 의 모든 run 한 줄씩. `packaged` 가 팩 포함 여부 |
| `metadata/job.json` | Job 제목 · 파라미터 · 생성 시각 · 완료 시각 |

패키저 콜백의 `status_msg` (2026-11-27). 실패는 두 모듈 모두 `{"error_code", "error"}` JSON 이다.

| 모듈 | 성공 `status_msg` 에서 패키저만 싣는 칸 |
|---|---|
| bundling | `inputs[0]` 의 `documents`(팩에 넣은 문서 수) · `documents_excluded`(수집됐지만 넣지 못한 문서 수) · `runs`, 최상위 `relation`(`included` · `failed` · `not_run`), 최상위 `integrity`(무결성 검사 건수 `status` · `verified` · `unchecked` · `mismatched` · `missing` · `unlisted`, 상세는 팩 안 `metadata/quality.json`. 이상이 있어도 `COMPLETED` 다). `steps` 는 `select_documents` · `build_bundle` |
| publishing | `destination`(`type` · `connection_info` · `path`, 자격증명 없음). `steps` 는 `connect_destination` · `upload_bundle` |

| 모듈 | 실패 `error_code` |
|---|---|
| bundling | `nothing_to_pack` · `missing_output` · `missing_doc_id` · `unknown_run` · `size_mismatch` · `job_not_found` · `seal_failed`(그 밖) |
| publishing | `pack_not_found` · `connection_not_found` · `unsupported_destination` · `delivery_failed` · `publish_failed`(그 밖) |

상세 규격은 `docs/superpowers/specs/2026-10-13-packager-bundling-design.md` §2 다.

---

### `CN-IF-002` — 수집 요청  request

`POST /main/execute`. 본문은 §2.2 의 공통 4개 필드 그대로이고, `parameters` 안에 아래 키가 더 있다.

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `parameters.job_connection_id` | `integer` | ✅ | 어느 접속 정보로 원천에 접속할지. `ardp.orc_job_connection` 의 PK |

- **비밀번호가 요청에 포함되지 않는다.** 커넥터가 이 번호로 사본을 조회한다.
- `parameters` 의 나머지 키는 `job.parameters` 가 그대로 넘어온 것이다. 오케스트레이터가
  `job_connection_id` 를 그 위에 얹으며, 사용자 `parameters` 에 같은 키가 있으면 오케스트레이터 값이 이긴다.
- `input_uri` 는 그 커넥션 안의 주소다. FTP 는 경로(`/upload/a.pdf`)이고
  PostgreSQL 은 `schema.table`(`ardp.con_scan_items`)이라서 URI 로 감싸지 않는다.
- `output_uri` 는 슬래시로 끝나는 `s3://` **프리픽스**이고, 그 안의 파일명은 커넥터가 정한다.
  FTP 는 원본 이름 그대로, PostgreSQL 은 `schema.table.csv` 다. 콜백의 `output_uri` 는
  실제로 쓴 `s3://` 위치 그대로이고, 오케스트레이터가 준 프리픽스 아래여야 한다.
- 콜백의 `status_msg` 는 JSON 문자열이다. 성공이면 §2.2 의 LINEAGE_INFO,
  실패면 `{"error_code", "error"}` 다.
- 접수 응답의 뜻: 4xx 는 다시 보내도 같다(오케스트레이터가 영구 실패로 닫는다), 503 은
  지금은 못 받는다(다음 주기에 재제출). 사본 조회 자체가 실패하면 503 이고, 조회는 됐는데
  행이 없을 때만 400 이다.
- 팩을 목적지로 보내는 것은 커넥터가 아니라 **`ardp-packager` 의 `publishing`** 이다
  (2026-09-07, 옛 `connector/deliver` 는 카탈로그에서 내렸다). 같은 4개 필드를 받고
  `parameters.job_connection_id` 가 `direction_type = 'destination'` 인 사본을 가리킨다.
  `input_uri` 는 `bundling` 이 실제로 쓴 tar.gz 다.

설계는 [`docs/design/0001-job-registration-and-collection.md`](../docs/design/0001-job-registration-and-collection.md) 에 있다.

---

### `GV-IF-001` — 판 스냅샷 요청  request (2026-10-15)

`ardp-governance` · `POST /v1/policy_snapshot/execute` · Job 당 1건. 파이프라인 사슬 «밖»이다 —
문서의 앞 단계가 아니라 Job 의 조건이다. Job 이 시작될 때 열리고, 의미 분석은 이것이 끝나야 나간다.

```
{
  "input_uri":  "s3://ardp/job/24/",                     ← Job 프리픽스. 읽지 않는다 (run 신원의 재료)
  "output_uri": "s3://ardp/job/24/7/{run_id}/",          ← 자기 run 폴더. gov.json 이 여기 놓인다
  "callback_url": "…",
  "parameters": { …job.parameters, "policy_version": "gov-2026-10-12.2" }   ← 선택. 없으면 지금의 ACTIVE 기준을 봉인
}
→ 202 { "accepted": true, "component_version": "…" }
→ 콜백 { "status": "COMPLETED", "output_uri": "s3://ardp/job/24/7/{run_id}/gov.json",
         "status_msg": "{outputs, inputs, steps, policy_version, digest}" }
```

- **판을 지정하지 않으면 그 순간의 ACTIVE 기준을 봉인한다** (2026-10-15). 내용이 이미 봉인된 판과 같으면
  그 판을 그대로 쓰므로 판은 내용이 바뀔 때만 는다. 화면에서 승인한 것이 다음 Job 부터 반영된다.
- 실패 콜백의 `error_code`: `policy_not_sealable`(ACTIVE 규칙이 0건이라 봉인할 것이 없다) ·
  `policy_not_found`(지정한 판이 없다) · `policy_digest_unverified`(지문이 사본과
  맞지 않는 판 — 쓰지 않는다) · `storage_unconfigured` · `snapshot_failed`.
- **gov.json 을 의미 분석 run 폴더에 놓는 것은 오케스트레이터다.** 의미 분석 run 을 보내기 직전에
  `…/7/{run}/gov.json` 을 `…/5/{의미 분석 run}/gov.json` 으로 서버 쪽 복사하고, 판 스냅샷 run →
  의미 분석 run 간선을 쓴다. 오케스트레이터가 S3 에 쓰는 자리는 이것과 `GV-IF-002` 의 묶음 사본 둘뿐이다.
- 스냅샷이 실패로 끝나면 의미 분석은 판 없이 나간다 (`DC-IF-001` 의 「없으면 정책 없이 진행」).

### `GV-IF-002` — 제안 가져오기 요청  request (2026-10-27)

`ardp-governance` · `POST /v1/proposal_import/execute` · Job 당 1건. 판 스냅샷처럼 사슬 «밖»이다.
의미 분석이 전부 끝나 관계 분석의 배리어가 통과하면 오케스트레이터가 관계 분석 «대신» 이것을 먼저 연다.

```
{
  "input_uri":  "s3://ardp/job/24/5/",                   ← 의미 분석 컴포넌트 프리픽스 (run 신원의 재료)
  "output_uri": "s3://ardp/job/24/7/{run_id}/",          ← 자기 run 폴더. proposal_report.json 이 여기 놓인다
  "callback_url": "…",
  "parameters": { …job.parameters,
                  "documents": [ { "document_id": "63a3b2e4…",
                                   "uri": "s3://ardp/job/24/7/{run_id}/candidates/63a3b2e4….json" } ] }   ← 자기 run 폴더 안의 사본
}
→ 202 { "accepted": true, "component_version": "…" }
→ 콜백 { "status": "COMPLETED", "output_uri": "s3://ardp/job/24/7/{run_id}/proposal_report.json",
         "status_msg": "{\"documents\": 2, \"created\": 4, \"skipped\": 1, \"rejected\": 0}" }
```

- **governance 는 자기 run 폴더만 읽는다.** 다른 컴포넌트의 경로를 뒤지지 않는다. 의미 분석은 문서마다
  산출물 옆에 `candidates.json` 을 남긴다(`output_uri` 가 폴더면 그 밑, 파일이면 같은 폴더). 보내기
  직전에 **오케스트레이터가** 그것을 `{output_uri}candidates/{document_id}.json` 으로 서버 쪽 복사하고
  `documents[].uri` 를 그 사본으로 준다 — 판(gov.json)을 놓는 것과 같은 일이다. 묶음이 없는 문서는
  목록에서 빠진다(낼 제안이 없었다). 복사가 실패하면 보내지 않고 다음 주기에 다시 놓는다.
  형식은 [`governance-policy-exchange.md`](governance-policy-exchange.md) §2 (`ardp.governance.proposals/1`).
- `uri` 가 자기 run 폴더 밖이거나 거기 사본이 없으면 그 문서는 거부(`rejected`)다.
- 묶음마다 따로 등록한다 — 묶음 하나가 거부되어도 다른 문서의 후보는 들어간다. 모든 항목은
  `CANDIDATE` 로 들어가고, 이미 있는 항목은 `skipped` 다(같은 묶음을 다시 넣어도 안전하다).
- **`status_msg` 는 JSON 이고 `created` 가 새로 만든 후보 수다.** 오케스트레이터는 이것으로 관계 분석을
  어떻게 열지 정한다:

  | 가져오기 결과 | 관계 분석 |
  |---|---|
  | `COMPLETED` · `created = 0` | 바로 대기열(`REQUESTED`) |
  | `COMPLETED` · `created > 0` | **검수 대기(`STANDBY`)** — 사람이 후보를 검토한 뒤 `POST /jobs/{id}/steps/relation/approve` |
  | `FAILED` · `created` 를 읽을 수 없음 | 검수 대기(`STANDBY`) — 무엇이 들어갔는지 사람이 본다 |

- 실패 콜백의 `error_code`: `proposals_rejected`(거부된 묶음이 있다 — 항목별 사유는 보고서) ·
  `storage_unconfigured` · `import_failed`.
- 범위 재수행이 의미 분석을 다시 돌렸으면(의미 분석 run 이 마지막 가져오기보다 나중에 끝났으면)
  같은 run 에 새 시도로 다시 가져온다. 관계 분석부터 다시 돌리면 다시 가져오지 않는다.

### `DC-IF-001` — 의미 분석 요청  request (2026-10-15)

> **DCE 전송 호환 처리 (2026-10-23):** 외주 이미지 0.1.8은 `input_uri`에 현재 실행의
> UUID 폴더를 요구한다. 아래 예시는 저장·계보 기준의 논리 계약이며, 오케스트레이터
> `stages/external.py`의 `_sender()`가 DCE로 전송할 때만 `input_uri = output_uri`로 바꾸고
> `parameters.documents[].uri`를 산출물 파일의 부모 폴더로 변환한다. 이미 `/`로 끝나는
> 폴더는 유지한다. 실제 추출 입력은 `documents`로 전달하며 DB의 입력 URI·계보는 바꾸지 않는다.
> 이 처리는 삭제된 임시 어댑터의 변환 규칙을 전송 경계로 옮긴 것이다.

`ardp-domain-context`(카탈로그 `ardp-domain-context-semantic`, 5) · `POST /v1/semantic_analysis/execute` ·
문서마다 1건(`1-file`).
본문은 §2.2 의 공통 4개 필드이고 `parameters` 에 `documents` 가 더 있다.

```
{
  "input_uri":  "s3://ardp/job/22/4/735e078c…/data/extract/document.json",   ← extractor 가 보고한 output_uri 그대로
  "output_uri": "s3://ardp/job/22/5/{run_id}/",                               ← gov.json 이 미리 놓여 있다
  "callback_url": "…",
  "parameters": { …job.parameters,
                  "documents": [ { "document_id": "e1a421d9…",                 ← 수집 run_id
                                   "uri": "s3://ardp/job/22/4/735e078c…/data/extract/document.json" } ] }
}
```

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `parameters.documents` | `array` | ✅ | `[{document_id, uri}]`. 1-file 이라 언제나 1개이고 `uri` 는 `input_uri` 와 같다 |
| `parameters.documents[].document_id` | `string` | ✅ | 문서의 신원 — 계보의 뿌리인 **수집(1단계) run_id**. 산출물의 `document_id` 로 쓴다 |
| `parameters.documents[].uri` | `string` | ✅ | 앞 run(extractor)이 콜백으로 보고한 `output_uri`. 같은 폴더의 `blocks.jsonl` 도 읽는다 |
| `parameters.enrichment` | `boolean` | | DCE 의미 보강 사용 여부. 기본값 `true`. Job 생성 화면에서 선택하고 `job.parameters` 에 저장해 그대로 전달한다 |
| `parameters.governance` | `boolean` | | DCE 거버넌스 정책 적용 여부. 기본값 `true`. Job 생성 화면에서 다른 옵션과 독립적으로 선택하고 그대로 저장·전달한다 |
| `parameters.domain_expert` | `boolean` | | DCE 도메인 expert 용어·지식 활용 여부. 기본값 `true`. Job 생성 화면에서 다른 옵션과 독립적으로 선택하고 그대로 저장·전달한다 |

- **분석 옵션은 해석하는 단계의 요청에만 싣는다** (`stages/table.py` 의 `own_parameters`).
  `domain_expert` · `governance` · `enrichment` · `generate_candidates` 는 의미 분석,
  `analyze_relations` 는 관계 분석, `thresholds` 는 추출 요청에만 들어간다. 다른 단계의 요청에서는
  오케스트레이터가 뺀다. 여기 없는 키는 전 단계에 그대로 간다.
- UI에서는 세 옵션을 독립적으로 설정한다. 다른 옵션을 끄더라도 선택값을 변경하거나
  비활성화하지 않는다.
- **`enrichment: false` 는 DCE의 의미 보강을 생략한다.** 분석 모델로 원문을 보강하지 않고
  그대로 사용하므로 `enrichment.jsonl` 의 `text` 와 `enrichment` 가 같다.
- 이때 DCE는 요청의 `domain_expert` · `governance` 값에 관계없이 **실행 시 둘 다 `false` 로
  취급**하며, 도메인 expert 용어·지식과 `gov.json` 을 조회하지 않는다.
- **요청값과 실행에 적용하는 값은 구분한다.** Job 저장·오케스트레이터 전송에서는 요청값을
  덮어쓰지 않는다. DCE의 `semantic_manifest.json.parameters` 에도 요청값 그대로 기록한다.
  예를 들어 `enrichment: false, domain_expert: true, governance: true` 로 요청하면 실행 시
  참조 조회는 생략하지만 manifest에는 해당 요청값을 유지한다. 생략한 `enrichment` 의
  기본값 해석 역시 DCE의 책임이다.

- **판정 기준(`gov.json`)은 `output_uri` 바로 밑에 있다.** 보내기 전에 놓이고, 형식은
  [`governance-policy-exchange.md`](governance-policy-exchange.md) §1(`ardp.governance.policy/1`)이다.
  정책을 사용하는 실행에서 파일이 없으면 정책 없이 진행하고 그렇다고 `status_msg` 에 남긴다.
- 제안 묶음(`ardp.governance.proposals/1`)을 내면 `batch_id` 는 이 run 의 `run_id` 다 (같은 문서 §2.1).

### `DC-IF-002` — 관계 분석 요청  request (2026-10-15)

> **DCE 전송 호환 처리:** `documents[].uri`는 의미 분석 산출물의 부모 폴더로 변환한다.
> `input_uri`는 아래의 의미 분석 컴포넌트 프리픽스를 유지한다. 의미 분석 요청과 달리
> 현재 실행의 `output_uri`로 교체하지 않는다.

`ardp-domain-context`(카탈로그 `ardp-domain-context-relation`, 6) · `POST /v1/relation_analysis/execute` ·
Job 당 1건(`n-file`, 배리어 — 의미 분석이 전부 끝나야 열린다).

```
{
  "input_uri":  "s3://ardp/job/22/5/",                              ← 의미 분석(카탈로그 5)의 프리픽스
  "output_uri": "s3://ardp/job/22/6/{run_id}/",
  "callback_url": "…",
  "parameters": { …job.parameters,
                  "documents": [ { "document_id": "63a3b2e4…", "uri": "{그 의미 분석 run 이 보고한 output_uri}" },
                                 { "document_id": "e1a421d9…", "uri": "…" } ] }
}
```

- `documents` 는 **COMPLETED 인 의미 분석 run 만**이고, 읽을 대상의 정본이다. `input_uri`
  프리픽스 안에는 실패하거나 재시도된 run 의 흔적도 있다.
- 호출은 Job 당 1번이다. 문서가 100개면 `documents` 가 100줄이다.
- 관계 분석에는 `gov.json` 을 주지 않는다.
- `run_id` 는 `uuid5(job_id : module_id : 0 : input_uri)` 라 Job 당 하나이고, 문서 목록은 재료가
  아니다. 무엇이 실제로 들어갔는지는 부모 간선(`orc_run_edge`)이 말한다.
